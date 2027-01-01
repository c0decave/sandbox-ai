# Part 13 of 15 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of runtime.py.
# --- the security mode, changed during the run: sandbox-ai mode -------------------------------------------------------
#
# The mode is chosen at the start (the launcher's modes.py). `sandbox-ai mode RUN MODE` changes it while the run goes
# on, as far as this supervisor, its proxy and its firewall hold it (the control op "mode", RunMode.switch):
#
#   the start's own allowances (the mode's network     narrowed here: the firewall's mode chain (mode_rules) and the
#   default, the start's options the new mode refuses)  proxy's allow-list (RuntimeNetwork.set_base); never widened
#   what a laxer mode opens                             an allow request, as `sandbox-ai net allow` sends it
#   what was allowed during the run                     taken back with "reset" (a strict mode: it asks again)
#   the mode's ruleset (HTTP rules, untrusted hosts)    RunRules.set_mode -> the proxy reads it anew
#   package guard, secret guard, canary token leaving   the same file's "settings" (ProxyServer.mode_settings)
#   approval scope, what `net allow` may open           here (the broker's max_scope, the mode record)
#   open connections the new mode does not allow        ended: the proxy's (close_unallowed), the others' packets
#                                                       dropped by the mode chain
#
# Only a restart changes: the rules for MCP tool calls and the agent's own tools in a tainted run (they are in the
# relays and the hook server), read-only workspaces, limits, devices, displays, the canary files planted, the
# telemetry level, whether questions are asked at all (--ask off started no broker) - the launcher says so.
# The administrator's min_mode is held here too (config.json's policy): a request written by hand reaches the socket.
MODE_NAMES = ("open", "lax", "low", "medium", "high", "paranoid")  # as modes.NAMES (a test keeps both the same)
MODE_STRICT = ("high", "paranoid")  # as modes.STRICT: they come with what they refuse, a scope, a ruleset and a base
MODE_BASE_KEYS = ("all", "nets", "https", "tcp", "dns", "loopback")
MODE_PASS = LazyRegex(r"[a-z0-9 .:/,={}-]{1,200}")
MODE_OPTION = LazyRegex(r"--[a-z0-9][a-z0-9-]{0,60}")
MODE_BASE_LIMIT = 4096  # entries of one kind


def mode_base(value):
    """VALUE ({"all", "nets", "https", "tcp", "dns", "loopback"}: what a start's firewall allows of its own - every
    destination, networks, addresses for HTTPS, [address, port] TCP targets, nameservers, the host's ports - and for
    the start's own "passes": the firewall's other accepting matches, "log": it keeps the denied sets) in one form;
    ValueError for what is none."""
    if not isinstance(value, dict):
        raise ValueError("the mode's base is an object")
    lists = {key: value.get(key, []) for key in ("nets", "https", "tcp", "dns", "loopback", "passes", "udp")}
    if any(not isinstance(items, list) or len(items) > MODE_BASE_LIMIT for items in lists.values()):
        raise ValueError(f"the mode's base: lists of at most {MODE_BASE_LIMIT} entries")
    tcp = set()
    for entry in lists["tcp"]:
        address, port = entry if isinstance(entry, (list, tuple)) and len(entry) == 2 else (None, None)
        if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
            raise ValueError(f"the mode's base: bad TCP target {entry!r}")
        tcp.add((str(ipaddress.ip_address(str(address))), port))
    ports = lists["loopback"]
    if any(not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535 for port in ports):
        raise ValueError("the mode's base: loopback is a list of ports")
    passes = [str(rule) for rule in lists["passes"]]
    if any(not MODE_PASS.fullmatch(rule) for rule in passes):
        raise ValueError("the mode's base: not a firewall match")
    try:  # (UDP pairs of the relay, --allow-udp: none in a base of a sandbox-ai before 0.2.84, or of a strict mode)
        udp = udp_pairs(lists["udp"])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"the mode's base: bad UDP target ({exc})") from None
    return {"all": value.get("all") is True,
            "nets": sorted({str(ipaddress.ip_network(str(v), strict=False)) for v in lists["nets"]}),
            "https": sorted({str(ipaddress.ip_network(str(v), strict=False)) for v in lists["https"]}),
            "tcp": [[address, port] for address, port in sorted(tcp)],
            "dns": sorted({str(ipaddress.ip_address(str(v))) for v in lists["dns"]}),
            "loopback": sorted(set(ports)), "passes": passes, "log": value.get("log") is True,
            **({"udp": [[address, port] for address, port in sorted(udp)]} if udp else {})}


def mode_base_within(base, start):
    """BASE (mode_base's form) when it holds nothing the START's base does not: every network inside one of the
    start's, every HTTPS address inside one of its HTTPS addresses or networks, every TCP target, nameserver and
    host port one of the start's (everything, where the start opened every destination). ValueError names the first
    that is more: a change of the mode never opens anything here."""
    base = mode_base(base)
    if start["all"]:
        if any(port not in start["loopback"] for port in base["loopback"]):
            raise ValueError("the mode's base names a host port the start did not open")
        return {**base, "passes": start["passes"], "log": start["log"]}
    if base["all"]:
        raise ValueError("the mode's base opens every destination, the start did not: a laxer mode's network is "
                         "opened as `sandbox-ai net allow` opens it")

    def inside(value, networks):
        net = ipaddress.ip_network(value, strict=False)
        return any(net.version == other.version and net.subnet_of(other)
                   for other in (ipaddress.ip_network(n, strict=False) for n in networks))
    for key, wider in (("nets", start["nets"]), ("https", [*start["https"], *start["nets"]])):
        more = [value for value in base[key] if not inside(value, wider)]
        if more:
            raise ValueError(f"the mode's base names {more[0]}, which the start did not open: a laxer mode's network "
                             "is opened as `sandbox-ai net allow` opens it")
    started = {(address, port) for address, port in start["tcp"]}
    more = [f"{a}:{p}" for a, p in base["tcp"] if (a, p) not in started and not inside(a, start["nets"])] + \
        [f"UDP {a}:{p}" for a, p in base.get("udp", []) if [a, p] not in start.get("udp", [])] + \
        [a for a in base["dns"] if a not in start["dns"]] + \
        [f"host port {p}" for p in base["loopback"] if p not in start["loopback"]]
    if more:
        raise ValueError(f"the mode's base names {more[0]}, which the start did not open")
    return {**base, "passes": start["passes"], "log": start["log"]}


def mode_parts(base, state, start):
    """(rules, sets) of the firewall's mode chain for BASE and STATE (mode_rules)."""
    chain = f"{SET_TABLE} mode"
    rules = [f"flush chain {chain}"]
    if base is None or base["all"]:
        return rules, allow_elements("mode")
    # What the mode leaves reachable through the proxy, by the destination the agent meant (the SYN gate): the passes for
    # the proxy's redirect below return only for those; every other redirected connection meets the final drop. (The
    # nameservers' TCP port 53 is part of it, the DNS stub's questions are not.)
    for rule in start["passes"]:
        if rule.startswith("ct status dnat ip") and " udp dport " in rule:
            # The datagrams redirected to the UDP relay: those to a pair the mode leaves (its "udp" sets, by the
            # destination the agent meant).
            version = 6 if rule.startswith("ct status dnat ip6") else 4
            rules.append(f"add rule {chain} {rule} meta nfproto ipv{version} meta l4proto udp ct original "
                         f"{'ip' if version == 4 else 'ip6'} daddr . meta l4proto . ct original proto-dst "
                         f"@{set_name('mode', 'udp', version)} return")
        elif rule.startswith("ct status dnat ip"):
            version = 6 if rule.startswith("ct status dnat ip6") else 4
            ports = base["loopback"]
            rules += [f"add rule {chain} {rule} {match} return"
                      for match in gate_matches([("mode", True)], False, ports, version)]
        else:
            rules.append(f"add rule {chain} {rule} return")
    # What STATE allows now and what BASE leaves of the start's own, in one set each (every rule returns).
    rules += [f"add rule {chain} {rule}" for rule in set_rules("mode", "return")]
    if start["log"]:  # as the output chain's end: what is dropped is in the denied sets (egress-denied.jsonl)
        if any(rule.startswith("ct status dnat") for rule in start["passes"]):
            # A connection redirected to the proxy that no pass above returned is one the mode took away: it is the
            # destination the agent MEANT that is recorded (ct original) - the packet's own is the proxy's loopback
            # port - and it ends here, as it did when the generic rules below recorded it.
            rules += [f"add rule {chain} ct status dnat {rule}" for rule in gate_record_rules()]
            rules.append(f"add rule {chain} ct status dnat drop")
        rules += [f"add rule {chain} meta nfproto ipv4 meta l4proto {{ tcp, udp }} add @denied4 "
                  "{ ip daddr . meta l4proto . th dport }",
                  f"add rule {chain} meta nfproto ipv6 meta l4proto {{ tcp, udp }} add @denied6 "
                  "{ ip6 daddr . meta l4proto . th dport }"]
    rules.append(f"add rule {chain} drop")
    return rules, allow_elements("mode", nets=[*base["nets"], *state["nets"]], https=[*base["https"], *state["https"]],
                                 tcp=[*base["tcp"], *state["tcp"]], dns=base["dns"], stub=state.get("dns", ()),
                                 udp=[*base.get("udp", []), *state.get("udp", ())])


def mode_rules(base, state, start):
    """nft commands for the firewall's mode chain (jumped to before the output chain accepts an established flow or
    anything of the start's own). BASE None: empty - the start's rules hold as they are. Else an allow-list: what the
    firewall's other parts pass (START's "passes": the redirect to the proxy, neighbour discovery, a VPN's own
    packets), what STATE allows now (the runtime chain's rules) and what BASE leaves of the start's own return to the
    output chain; everything else is dropped here - an open flow to a destination the new mode took away too."""
    return replace_script(*mode_parts(base, state, start))


class RunMode:
    """The run's security mode while it runs: RECORD is the dict the control server holds every run-time change to
    ({"name", "origin", "refuses", "approval_scope"}; empty: a mode that refuses nothing at run time) - changed in
    place by switch(), so that every later request meets the new mode. STARTED: its name at the start. FLOOR: the
    floor of the start ({"mode", "by"}: a preset's mode, --mode-at-least) where RECORD has none - a start in a mode
    that refuses nothing at run time has no record, its floor comes with config.json's "mode_base"."""

    def __init__(self, record, network, broker=None, rules=None, policy=None, ask_max_scope="always",
                 directory=None, started=None, floor=None):
        self.record, self.network, self.broker, self.rules = record, network, broker, rules
        self.decisions = None  # the run's RunDecisions (set by the supervisor): a stricter mode takes its allows back
        self.policy = policy if isinstance(policy, dict) else {}
        self.ask_max_scope, self.directory = ask_max_scope, directory
        # (a start in a mode that refuses nothing at run time has no record: its name comes with the base)
        self.started = record.get("name") if isinstance(record.get("name"), str) else \
            started if started in MODE_NAMES else None
        # The floor the start had (a preset's mode, --mode-at-least: {"mode", "by"}): no laxer mode goes below it.
        floor = record.get("floor") if isinstance(record.get("floor"), dict) else floor
        self.floor = {"mode": floor["mode"], "by": printable_text(str(floor.get("by") or "a floor"), 200)} \
            if isinstance(floor, dict) and floor.get("mode") in MODE_NAMES else None
        self.changed, self.lock, self.serial = None, threading.Lock(), 0

    def shown(self):
        return {"mode": dict(self.record) or {"name": self.started}, "started": self.started,
                "changed": self.changed,
                "live": self.network.start_base is not None and self.rules is not None and self.rules.path is not None,
                "ask": self.broker is not None,
                "narrowed": self.network.mode_base is not None}

    @staticmethod
    def checked(value):
        """VALUE as a mode record ({"name", "origin", "refuses", "approval_scope"}); ValueError says what it is not."""
        if not isinstance(value, dict) or value.get("name") not in MODE_NAMES:
            raise ValueError(f"mode: an object whose \"name\" is one of {', '.join(MODE_NAMES)}")
        refuses = value.get("refuses", [])
        if not isinstance(refuses, list) or len(refuses) > 256 or \
                any(not isinstance(option, str) or not MODE_OPTION.fullmatch(option) for option in refuses):
            raise ValueError("mode: \"refuses\" is a list of start options")
        if value.get("approval_scope", "always") not in SCOPES:
            raise ValueError(f"mode: \"approval_scope\" is one of {', '.join(SCOPES)}")
        return {"name": value["name"], "origin": printable_text(str(value.get("origin") or "sandbox-ai mode"), 300),
                "refuses": list(dict.fromkeys(refuses)), "approval_scope": value.get("approval_scope", "always")}

    def note(self, was, record):
        """The change in the run's approvals history (`sandbox-ai approvals history`): a record answered already."""
        if self.directory is None:
            return
        with contextlib.suppress(OSError):
            directory = Path(self.directory) / "approvals"
            directory.mkdir(mode=0o700, exist_ok=True)
            self.serial += 1
            ident = f"{int(time.time())}-{os.getpid()}-{900000 + self.serial}"
            stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            write_new(directory / f"{ident}.json", json.dumps({"id": ident, "time": stamp, "kind": "mode", "was": was,
                                                               "mode": record["name"], "origin": record["origin"]}),
                      0o600)
            write_new(directory / f"{ident}.done", json.dumps({"id": ident, "decision": "allow", "scope": "run",
                                                               "reason": "set by you (sandbox-ai mode)"}), 0o600)

    def switch(self, request):
        """The control op "mode": {"mode": the new mode's record (the launcher's modes.runtime_record), "ruleset":
        its own ruleset or null, "settings": the guards' decisions as it weighs them, "base": what it leaves of the
        start's own allowances (null: all), "reset": take back what was allowed during the run}. Everything is
        checked before anything changes; the network first (it can fail), then the rules, the scope of answers and
        the record. Without "mode": what holds now (shown)."""
        if "mode" not in request:
            return self.shown()
        record = self.checked(request.get("mode"))
        if record["name"] in MODE_STRICT and (not record["refuses"] or record["approval_scope"] == "always"
                                              or request.get("ruleset") is None or request.get("base") is None):
            # Never a strict mode in name only (a request written by hand): it is what it refuses and holds.
            raise ValueError(f"the security mode {record['name']} comes with what it refuses at run time, its "
                             "approval scope, its ruleset and what it leaves of the start's network (sandbox-ai mode "
                             "sends them)")
        floor = self.policy.get("min_mode")
        if floor in MODE_NAMES and MODE_NAMES.index(record["name"]) < MODE_NAMES.index(floor):
            why = f"the administrator's policy requires at least the security mode {floor} (min_mode)"
            safeguard_event("policy", f"sandbox-ai mode {record['name']}", why, option="--mode")
            raise ValueError(f"{why}: {record['name']} is below it")
        with self.lock:
            was = self.record.get("name") or self.started
            rank = MODE_NAMES.index
            if self.floor and rank(record["name"]) < rank(self.floor["mode"]) and \
                    (was not in MODE_NAMES or rank(record["name"]) < rank(was)):
                why = (f"this start has a floor, the security mode {self.floor['mode']} "
                       f"({printable_text(str(self.floor.get('by') or 'a floor'), 200)})")
                safeguard_event("mode", f"sandbox-ai mode {record['name']}", why, mode=self.floor["mode"],
                                option="--mode")
                raise ValueError(f"{why}: {record['name']} is below it")
            if self.floor:
                record["floor"] = dict(self.floor)
            if self.network.start_base is None or self.rules is None or self.rules.path is None:
                raise ValueError("this sandbox cannot change its security mode while it runs (it runs without the "
                                 "connection proxy): restart it with --mode")
            source, settings = self.rules.mode_checked(record["name"], request.get("ruleset"), request.get("settings"))
            reset = request.get("reset") is True
            base = request.get("base")
            if base is not None:
                mode_base_within(base, self.network.start_base)  # refused before anything changes
            if (reset or narrowest_scope(self.ask_max_scope, record["approval_scope"]) == "once") and \
                    self.decisions is not None:
                # (first: a write that fails leaves the run as it was - not a stricter network and rules with the
                # run's own --decide allows still allowing)
                self.decisions.forget_allows()
            direct = self.network.quic_direct
            self.network.quic_direct = record["name"] == "open"  # (HTTP/3 to any address: udp_relay_parts)
            try:
                shown = self.network.set_base(base, reset=reset)
            except BaseException:
                self.network.quic_direct = direct
                raise
            self.rules.set_mode(source, settings)
            if self.broker is not None:
                scope = narrowest_scope(self.ask_max_scope, record["approval_scope"])
                self.broker.max_scope = scope
                self.broker.capped_by = ("policy" if narrowest_scope(self.ask_max_scope) == scope else "mode",
                                         record["name"])
                if reset or scope == "once":
                    self.broker.forget_allowed()
            self.record.clear()
            self.record.update(record)
            self.changed = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            self.note(was, record)
            return {**self.shown(), "was": was, "network": shown, "reset": reset}


class RuntimeNetwork:
    """What was allowed during the run: the firewall's runtime chain and the proxy's allow-list, changed by
    `sandbox-ai net` and by approvals. A connection allowed "once" is open in the firewall for ONCE_SECONDS, long
    enough to connect (an established connection outlives its rule); the proxy lets only the connections through
    that waited for that answer (once_allowed: its allow-list names such a target under "once", never under "tcp")."""
    ONCE_SECONDS = 30
    ONCE_GATED_SECONDS = 70  # with the SYN gate: a client's SYN comes again after 1, 3, 7 ... 63 s - one at least lands

    def __init__(self, base_allow, allow_file=None, apply=None, within=None):
        def nft(script):
            # Under the lock: an nft that hangs must not hold every later change and approval. One stopped in
            # time changed nothing (nft -f applies all or nothing): the change fails as a refused one does.
            try:
                try:
                    subprocess.run(["nft", "-f", "-"], input=script, text=True, check=True, capture_output=True,
                                   timeout=NFT_SECONDS)
                except subprocess.CalledProcessError:
                    # An nft that refuses the rules that only record a refusal (gate_record_rules) must not stop the
                    # change: once more without them (nft -f applies all or nothing; no verdict differs).
                    less = gate_record_less(script)
                    if less is None:
                        raise
                    subprocess.run(["nft", "-f", "-"], input=less, text=True, check=True, capture_output=True,
                                   timeout=NFT_SECONDS)
                    print(GATE_RECORD_WARNING, file=sys.stderr)
            except subprocess.TimeoutExpired:
                raise OSError(errno.ETIMEDOUT, f"nft did not finish within {NFT_SECONDS} s; nothing was changed") from None
        self.base, self.allow_file, self.apply_rules = base_allow, allow_file, apply or nft
        self.state = {"nets": set(), "https": set(), "tcp": set(), "dns": set()}  # (and "udp": runtime_change)
        # What the firewall's sets hold ({name: frozenset of elements}: every call to nft that changed them was
        # successful) and which groups of chains do anything (commit_plan): the table starts with its run-time sets empty.
        self.loaded, self.active = {}, {"cut": False, "mode": False}
        # The rules of the last change (commit_ops): where a change that fails goes back to. None until the first change,
        # which goes back to the chains as the launcher made them (empty_chains).
        self.rules_applied = None
        self.dns_stub = True  # the supervisor says whether the run has its DNS stub (inner_bootstrap)
        # The security mode open (at the start, or since RunMode.switch): HTTP/3 goes out directly, past the QUIC
        # gateway's redirect (udp_relay_parts QUIC_DIRECT).
        self.quic_direct = False
        # What `net allow --no-inspect HOST` and `--upstream-ca HOST=FILE` gave during the run (the allow file's "tls": the
        # proxy reads them anew). TLS_START: the start's --no-inspect; TLS_WATCHERS: what holds its own copy of the list
        # (the rules, the broker, the names: their no_inspect follows); TLS_CHECK(hosts) refuses a host that cannot pass
        # unopened (a public Git host with the privacy check on, a host with rules or a key).
        self.tls = {"no_inspect": [], "upstream_ca": {}}
        self.tls_start, self.tls_watchers, self.tls_check = [], [], None
        self.tls_notes = None  # hosts -> what an allow of --no-inspect says beside doing it (RunRules.no_inspect_notes)
        self.within = [ipaddress.ip_network(n, strict=False) for n in within] if within is not None else None
        self.once = set()
        self.once_count = {}
        self.no_ssh = set()  # approved destinations: no SSH to them
        # Addresses opened because a name released for the run proved to be served there (address_by_name, NameRelease):
        # {(address, port): {names}}. The firewall opens them for the proxy; the proxy's allow-list names them apart
        # ("by_name", never under "tcp"), so every other connection there must name and prove a released name again.
        self.by_name = {}
        # Of those, the ones a proof opened (NameRelease: allow_by_proof), oldest first: past BY_NAME_TARGETS the oldest
        # of them is closed to make room - its name passes again by proof when it comes back, never asked (the user
        # 2026-12-24: a CDN's rotating addresses filled the cap, and every address after it was asked about). What the
        # human's own answer opened by name is never closed for room.
        self.by_proof = {}
        # Addresses a name the human allowed points to beyond its pins (NameFollow, address_by_name follow):
        # {(address, port): {names}}, open as the name's own (HTTPS on 443, a TCP pair on its --allow-tcp NAME:PORT).
        self.followed, self.follow = {}, None
        self.name_released = None  # name, port -> how it is released or None (NameRelease.released)
        # allow -> {"pinned": {name: [addresses]}, "wildcards": [suffixes]}: the names released now, for the proxy's
        # allow file (NameRelease.names_for) - a claimed name outside them costs no supervisor request
        self.released_names = None
        self.lock = threading.Lock()
        # Host ports relayed during the run ({port: PortRelay}); the supervisor sets RELAY_DIR (the control
        # directory, where the host relays listen) and PROXIED (the agent's TCP goes through the proxy).
        self.relays, self.relay_dir, self.proxied, self.relay_factory = {}, None, False, PortRelay
        # macOS (podman machine): the Mac's address the relays connect to instead of the host relay's socket.
        self.upstream_host = None
        # The kill switch (sandbox-ai net cut): CUT_SETTINGS (cut_settings of config.json "killswitch"; None: this run's
        # firewall has no cut chain), the cuts that hold ({by: mode}: who asked for which; a run shared by several, as
        # an MCP server, holds each one's, the strictest together), the VPN's own packets (they pass the cut) and the
        # relays of the host's ports made at the start (macOS), whose connections a cut closes too.
        self.cut_settings, self.cuts, self.vpn_mark, self.start_relays = None, {}, None, []
        # A start that lends its tunnel to its own MCP servers: the mark of those connections (cut_lend_mark).
        self.lend_mark = None
        # `sandbox-ai mode` (set_base): START_BASE is what the start's firewall allows (mode_base of config.json's
        # "mode_base"; None: this run's firewall has no mode chain), START_ALLOW the proxy's allow-list of the start,
        # MODE_BASE what a stricter mode leaves of it now (None: all of it), MODE_SERIAL counts the narrowings (the
        # proxy ends the connections one no longer allows).
        self.start_base, self.start_allow, self.mode_base, self.mode_serial = None, dict(base_allow), None, 0
        # `sandbox-ai net revoke` (change): counts the revokes, so that the proxy looks at its open connections (as it
        # does after a change of the security mode) and ends those the allow-list no longer holds.
        self.revoke_serial = 0
        # Without the proxy (PROXIED false) a revoke ends the run's open TCP flows to what it took back here: END_FLOWS
        # (the supervisor sets end_tcp_flows - their conntrack entries deleted, the firewall resets their next packet;
        # None: nothing is ended, as in a test's network, which must never touch the conntrack table it runs in).
        self.end_flows = None
        # The SYN gate (GATE_CHAINS): the firewall has the chains "gate" and "refused" (config.json "gate"; the
        # supervisor sets it), kept with every change of what is allowed; REFUSED: [(address, port)] the human denied.
        self.gated, self.refused = False, frozenset()
        # Dial first (the chain "probe"; config.json "dial_first", none before it: on): off behind Tor (see syn_gate).
        self.dial_first = True
        # Peek (the chain "peek", peek_setup: config.json "peek"; None: the firewall has none) - whose HTTPS and HTTP
        # reach the proxy before anything is asked, {part: bool}; ARTEX_UID: ARTEX's user, None without ARTEX.
        self.peek, self.artex_uid = None, None
        # The UDP relay's loopback ports of the pairs allowed during the run ({(address, port): port}: udp_map), kept
        # while a pair stays allowed - its open flows go on when another pair comes or goes.
        self.udp_ports = {}

    def udp_map(self, state):
        """{(address, port): loopback port} of every UDP pair the relay serves for STATE: the start's own (the allow
        list's "udp", their ports as the launcher gave them) and STATE's "udp" (the ports they had, else the lowest
        free)."""
        start = udp_entries(self.base.get("udp"))
        added = sorted(pair for pair in state.get("udp", ()) if pair not in start)
        return udp_relay_map([*start, *added], kept={**self.udp_ports, **start})

    def set_refused(self, refused):
        """The destinations the human denied ([(address, port)]) get a reset at the gate from now on (not a silent
        drop); True if that changed the firewall."""
        refused = frozenset((str(ipaddress.ip_address(a)), int(p)) for a, p in refused)
        with self.lock:
            if refused == self.refused or not self.gated:
                return False
            before, self.refused = self.refused, refused
            followed = {key: set(value) for key, value in self.followed.items()}
            for target in refused:  # (your "deny" holds over a name that follows there: review M1)
                self.followed.pop(target, None)
            try:
                self._commit(self.state, set(self.once))
            except BaseException:
                self.refused, self.followed = before, followed
                raise
        return True

    def set_base(self, base, reset=False):
        """The start's own allowances as the run's security mode holds them now: BASE ({"all", "nets", "https", "tcp",
        "dns", "loopback"}; None: as the run started), never more than the start's (mode_base_within: what a laxer
        mode opens comes as an allow request, checked as `sandbox-ai net allow`). RESET: what was allowed during the
        run (net allow, approvals, relayed host ports) is taken back too. The firewall's mode chain drops what is no
        longer allowed - open flows included -, the proxy's allow-list follows and the proxy ends its open
        connections there. The state shown."""
        if self.start_base is None:
            raise ValueError("this run's firewall cannot narrow what its start opened (an older sandbox-ai, or no "
                             "firewall of its own): restart it with --mode")
        narrowed = mode_base_within(base, self.start_base) if base is not None else None
        if narrowed is not None and all(narrowed.get(key, []) == self.start_base.get(key, [])
                                        for key in (*MODE_BASE_KEYS, "udp")):
            narrowed = None
        with self.lock:
            before = (self.base, self.mode_base, self.mode_serial, dict(self.relays))
            state = {"nets": set(), "https": set(), "tcp": set(), "dns": set()} if reset else self.state
            once = set() if reset else set(self.once)
            by_name, followed = dict(self.by_name), dict(self.followed)
            if reset:  # (what passed or followed by name was opened during the run: taken back with it)
                self.by_name, self.followed = {}, {}
            self.mode_base = narrowed
            self.base = dict(self.start_allow) if narrowed is None else {
                **self.start_allow, "all": narrowed["all"], "nets": list(narrowed["nets"]),
                "https": list(narrowed["https"]),
                "tcp": [*narrowed["tcp"], *([address, 53] for address in narrowed["dns"])],
                "loopback": list(narrowed["loopback"]),
                # (the start's UDP pairs the mode leaves, each on its loopback port of the start)
                "udp": [entry for entry in self.start_allow.get("udp") or []
                        if isinstance(entry, list) and entry[:2] in narrowed.get("udp", [])]}
            self.mode_serial += 1
            if reset:
                for port in list(self.relays):
                    self.relays.pop(port).close()
            try:
                self._commit(state, once)
            except BaseException:
                self.base, self.mode_base, self.mode_serial = before[:3]
                self.by_name, self.followed = by_name, followed
                raise
            if reset:
                self.once_count, self.no_ssh = {}, set()
        self.prune_by_name()  # (a name whose addresses the mode closed passes by name no more)
        if self.follow is not None:  # (a narrowed run follows no name: NameFollow.active)
            with contextlib.suppress(ValueError, OSError, subprocess.CalledProcessError):
                self.follow.prune()
        with self.lock:
            return self.shown()

    @property
    def cut_mode(self):
        """What the kill switch holds now, as cut_label calls it (None: no cut)."""
        return cut_label(set(self.cuts.values()))

    def cut_view(self, cuts=None, current=True):
        """The kill switch as it holds (CURRENT), or as CUTS ({by: mode}) would hold, for cut_allows and cut_rules: the
        run's settings, the modes and every host port the run reaches now (forwarded at the start, relayed during the
        run). None: no cut."""
        modes = cut_modes({"modes": sorted(set((self.cuts if current else cuts or {}).values()))})
        if not modes or self.cut_settings is None:
            return None
        ports = {*self.cut_settings["host_ports"], *self.base.get("loopback", []), *self.relays}
        return {**self.cut_settings, "mode": cut_label(modes), "modes": modes,
                "host_ports": sorted(int(port) for port in ports)}

    def _commit(self, state, once, cuts=None, cutting=False):
        """The firewall and the proxy's allow-list for STATE (and the targets allowed ONCE), with the kill switch as it
        holds, or with CUTS when CUTTING (set_cut)."""
        effective = self.with_followed(dict(state, tcp=state["tcp"] | once | set(self.by_name)))
        cuts = dict(cuts or {}) if cutting else dict(self.cuts)
        # The chains' rules are one call, which changes them at once; the sets they look at change before or after it
        # (commit_plan), in calls of bounded size: a long allow-list never makes one batch too big for nft's socket.
        parts = [(*runtime_parts(effective), True, True)]
        udp = self.udp_map(state)
        if self.proxied:
            parts.append((relay_rules(self.relays).splitlines(), {}, True, True))
            parts.append((*udp_relay_parts(udp, self.quic_direct), True, True))
        if self.gated:
            parts.append((*gate_parts(merged_allow(self.base, effective), list(self.relays), self.refused,
                                      probe=self.dial_first), True, True))
            if self.peek is not None:
                parts.append((*peek_parts(self.peek, self.artex_uid), True, True))
        active = dict(self.active)
        if self.cut_settings is not None:  # the cut chain anew: the host ports it tells apart may have changed
            view = self.cut_view(cuts, current=False)
            active["cut"] = bool(cut_modes(view))
            parts.append((*cut_parts(view, self.vpn_mark, self.lend_mark), self.active["cut"], active["cut"]))
        if self.start_base is not None:  # the mode chain anew: it passes what STATE allows
            active["mode"] = self.mode_base is not None and not self.mode_base["all"]
            parts.append((*mode_parts(self.mode_base, effective, self.start_base), self.active["mode"], active["mode"]))
        before = self.rules_applied if self.rules_applied is not None else \
            empty_chains([line for lines, _, _, _ in parts for line in lines])
        was = (dict(self.loaded), dict(self.active), before)
        done = []
        try:
            for call in pack_calls(commit_ops(parts, self.loaded, before)):
                self.apply_rules(call_text(call))
                for op in call:
                    self._applied(op[2], active)
                done.append(call)
        except BaseException as failure:
            if done:  # (a call that fails changes nothing: the ones before it are walked back)
                self._undo(done, was, failure)
            raise
        prior = (self.active, self.state, self.once, self.cuts, self.udp_ports)
        self.active = active
        self.state, self.once, self.cuts = state, once, cuts
        self.udp_ports = {pair: port for pair, port in udp.items() if pair in state.get("udp", ())}
        if self.allow_file is not None:
            allow = self._allow_list(state, once, cuts)
            try:
                write_new(self.allow_file, json.dumps(allow), 0o644)
            except OSError as failure:
                if cutting:
                    # The kill switch holds in the firewall (its cut chain, the proxy's connections too); the proxy's
                    # own copy of it (which closes what it forbids at once) could not be written: said, not undone.
                    # (A cut lifted: the proxy's old list still cuts - stricter, never more open.)
                    print(f"agent-sandbox: warning: the kill switch holds in the firewall, but the connection proxy's "
                          f"list could not be written ({failure.strerror or failure}): it keeps the one before",
                          file=sys.stderr)
                    return
                # (a full disk: the proxy would go on with the old list - a name revoked in the firewall still
                # allowed there. The firewall is walked back: nothing was changed, said by the error.)
                self.active, self.state, self.once, self.cuts, self.udp_ports = prior
                if done:
                    self._undo(done, was, failure)
                raise
            self.written_names = allow.get("names")

    def _applied(self, effect, active):
        """Keep what a call that nft applied did: the sets' elements in LOADED, the rules (ACTIVE: which chains do
        something with them)."""
        verb, name, value = effect
        if verb == "rules":
            self.active, self.rules_applied = dict(active), value
        elif verb == "add":
            self.loaded[name] = self.loaded.get(name, frozenset()) | set(value)
        else:
            self.loaded[name] = self.loaded.get(name, frozenset()) - set(value)

    def _undo(self, done, was, failure):
        """A call of a change failed (FAILURE) after the calls DONE were applied: walk back through them, the last first,
        each with its inverse (an element added is taken back, one taken back is added, the rules are the ones before),
        so that the firewall is as it was - "nothing was changed" is true - and every step is a state the change passed
        through itself: none lets through more than the old state or the failed one. WAS: (what the sets held, which
        chains did something, the rules: for the first change of a run the launcher's empty chains, empty_chains) before
        the change. When the undoing fails too, or the rules before are not known, OSError says what the firewall holds
        now."""
        loaded, active, rules = was
        inverse, blocked = [], None
        for call in reversed(done):
            for op in reversed(call):
                verb, name, value = op[2]
                if verb == "rules":
                    if rules is None:
                        blocked = "the rules before this change are not kept"
                        break
                    inverse.append((rules, 0, ("rules", None, rules)))
                else:
                    inverse.append(element_op("delete" if verb == "add" else "add", name, list(value)))
            if blocked:
                break
        undone = 0
        try:
            for call in pack_calls(inverse):
                self.apply_rules(call_text(call))
                for op in call:
                    self._applied(op[2], active)
                undone += 1
        except BaseException as again:  # noqa: BLE001 - say what is left, whatever it was
            blocked = f"nft failed again: {nft_words(again)}"
        if blocked is None and all(self.loaded.get(name, frozenset()) == have for name, have in loaded.items()) \
                and all(not found for name, found in self.loaded.items() if name not in loaded):
            return  # as it was
        if blocked is None:  # (cannot be: the inverse of every call was applied)
            blocked = "the sets differ from what they held"
        more = sum(len(found - loaded.get(name, frozenset())) for name, found in self.loaded.items())
        fewer = sum(len(have - self.loaded.get(name, frozenset())) for name, have in loaded.items())
        new_rules = "; the rules of the new state are in place" if self.rules_applied != rules else ""
        raise OSError(errno.EIO, f"the change failed ({nft_words(failure)}) and could not be undone ({blocked}): the "
                                 f"firewall holds {more} entries more and {fewer} fewer than before it{new_rules}; "
                                 "the same change again, once nft answers, finishes it") from failure

    def _allow_list(self, state, once, cuts):
        """The proxy's allow-list for STATE, ONCE and CUTS (under the lock)."""
        # What was allowed once is not the proxy's to let everybody through (once_allowed): told apart.
        allow = merged_allow(self.base, self.with_followed(state), self.no_ssh, udp_ports=self.udp_map(state))
        if self.followed:  # (open as the name's own; listed apart for net show and the connection log)
            allow["followed"] = [[address, port, sorted(names)] for (address, port), names in
                                 sorted(self.followed.items())]
        allow["once"] = [[address, port] for address, port in sorted(once)]
        if self.by_name:  # opened by name: only for a connection that names (and proves) one of its names
            allow["by_name"] = [[address, port, sorted(names)] for (address, port), names in sorted(self.by_name.items())]
        allow["loopback"] = sorted({*self.base.get("loopback", []), *self.relays})
        if cuts:  # the proxy holds it too (allowed_destination), and closes what it forbids
            allow["cut"] = self.cut_view()
        if self.mode_serial:  # a change of the security mode: the proxy ends what the list no longer holds
            allow["mode_serial"] = self.mode_serial
        if self.tls["no_inspect"] or self.tls["upstream_ca"]:  # what the proxy reads anew (no_inspect_hosts, upstream_cas)
            allow["tls"] = {"no_inspect": list(self.tls["no_inspect"]), "upstream_ca": dict(self.tls["upstream_ca"])}
        if self.revoke_serial:  # a revoke: the same, except what was allowed once
            allow["revoke_serial"] = self.revoke_serial
        if callable(self.released_names):
            with contextlib.suppress(Exception):  # (none said: the proxy asks about no name)
                allow["names"] = self.released_names({k: v for k, v in allow.items() if k != "cut"})
        return allow

    def refresh_names(self):
        """Write the allow file anew when the names released changed (/etc/hosts written anew by net allow, a
        wildcard added or taken back): the proxy reads them with the list. True if it was written."""
        if self.allow_file is None or not callable(self.released_names):
            return False
        with self.lock:
            allow = self._allow_list(self.state, set(self.once), self.cuts)
            if allow.get("names") == getattr(self, "written_names", None) and self.allow_file.exists():
                return False
            self.written_names = allow.get("names")
            write_new(self.allow_file, json.dumps(allow), 0o644)
        return True

    def set_cut(self, mode, by="self", clear=False):
        """The kill switch MODE (CUT_MODES; "off" or None lifts it) asked for by BY (a run's name, or a list of them:
        the run itself, the runs it acts for). Each one's cut is kept apart and all hold together (a shared MCP server
        stays cut while one of the runs it serves is); "off" takes back only BY's, CLEAR every one. The firewall's cut
        chain and the proxy's allow-list change at once, then the connections of the supervisor's relays the cut
        forbids are closed. What the run may reach otherwise stays as it is. The new state (shown)."""
        mode = None if mode in (None, "off") else mode
        if mode is not None and mode not in CUT_MODES:
            raise ValueError(f"the kill switch's modes: {', '.join(CUT_MODES)} or off")
        names = [by] if isinstance(by, str) else by
        if not isinstance(names, list) or not 1 <= len(names) <= CUT_BY_LIMIT or \
                not all(isinstance(name, str) and CUT_BY.fullmatch(name) for name in names):
            raise ValueError(f"the kill switch is asked for by 1 to {CUT_BY_LIMIT} run names")
        if self.cut_settings is None:
            raise ValueError("this sandbox has no kill switch (started by a sandbox-ai older than 0.1.94, or with "
                             "more host ports or model API addresses than it tells apart): start it again")
        with self.lock:
            cuts = {} if clear else dict(self.cuts)
            for name in names:
                if mode is None:
                    cuts.pop(name, None)
                else:
                    cuts[name] = mode
            self._commit(self.state, set(self.once), cuts=cuts, cutting=True)
            relays = [*self.relays.values(), *self.start_relays]
        for relay in relays:
            if not self.relay_allowed(relay.port):
                relay.cut()
        return self.shown()

    def relay_allowed(self, port):
        """The kill switch lets the agent reach the host's PORT through a relay of the supervisor's (PortRelay)."""
        view = self.cut_view()
        return view is None or cut_allows(view, "127.0.0.1", port)

    def cut_refusal(self, kind, details):
        """Why the kill switch refuses a question of KIND (DETAILS as ApprovalBroker.ask has them) without asking, or
        None: a connection it forbids, a lookup while it holds anything but "local" (the host would look the name up,
        and a lookup leaves for the internet)."""
        view = self.cut_view()
        if view is None:
            return None
        if kind == "dns" and view["modes"] != ["local"]:
            return cut_reason(view)
        if kind == "connect":
            try:
                if not cut_allows(view, str(details.get("address")), int(details.get("port"))):
                    return cut_reason(view)
            except (TypeError, ValueError):
                return cut_reason(view)
        return None

    def relay(self, op, ports):
        """Start (allow) or stop (revoke) relaying host PORTS; called under the lock, before the commit."""
        if op == "revoke":
            for port in ports:
                relay = self.relays.pop(port, None)
                if relay is not None:
                    relay.close()
            return
        if self.relay_dir is None:
            raise ValueError("this run cannot relay host ports (no control directory)")
        started = []
        try:
            for port in ports:
                if port in self.relays:
                    continue
                if port in self.base.get("loopback", []):
                    raise ValueError(f"host port {port} is forwarded since the start already")
                if len(self.relays) >= RELAY_PORTS:
                    raise ValueError(f"at most {RELAY_PORTS} host ports are relayed at a time")
                self.relays[port] = self.relay_factory(port, self.relay_dir) if self.upstream_host is None else \
                    self.relay_factory(port, self.relay_dir, upstream=(self.upstream_host, port))
                self.relays[port].allowed = self.relay_allowed  # the kill switch: no new connection it forbids
                started.append(port)
        except BaseException:
            for port in started:
                self.relays.pop(port).close()
            raise

    def close_relays(self):
        with self.lock:
            for relay in self.relays.values():
                relay.close()
            self.relays = {}

    def check_within(self, request):
        """Refuse an allow request that reaches outside the administrator's networks (policy allow_within)."""
        if self.within is None or request.get("op") != "allow":
            return
        added = runtime_change({"nets": set(), "https": set(), "tcp": set()}, request)
        networks = [ipaddress.ip_network(n, strict=False) for n in [*added["nets"], *added["https"], *added["dns"]]]
        networks += [ipaddress.ip_network(address) for address, _ in [*added["tcp"], *added.get("udp", ())]]
        for network in networks:
            if not any(network.version == limit.version and network.subnet_of(limit) for limit in self.within):
                raise ValueError(f"{network} lies outside the networks the administrator's policy allows")

    def change(self, request, ssh=True):
        """Apply an allow or revoke request ({"op", "nets", "https", "tcp"}, and the names that follow their addresses:
        "follow_names", "follow_tcp" - NameFollow.change); the new state. SSH=False: the destinations added may not take
        SSH (approvals)."""
        self.check_within(request)
        follows = bool(request.get("follow_names") or request.get("follow_tcp"))
        if follows:  # (checked before anything changes)
            follow_names(request.get("follow_names"))
            follow_ports(request.get("follow_tcp"))
        if request.get("op") == "allow" and request.get("dns") and not self.dns_stub:
            raise ValueError("this run has no DNS stub to forward with (it was started with --no-proxy and without "
                             "--log-dir): start it again with --dns")
        if request.get("op") == "allow" and request.get("udp") and not self.proxied:
            raise ValueError("UDP targets go through the connection proxy's UDP relay, which records them: this run "
                             "has no proxy (--no-proxy) - start it again without --no-proxy")
        ports = relay_ports(request)
        with self.lock:
            before = self.state
            state = runtime_change(self.state, request)
            tls_before, tls = self.tls, self.tls_changed(request)
            previous, no_ssh = dict(self.relays), set(self.no_ssh)
            if ports:
                # (before the TLS settings change: a host port refused - forwarded since the start, past
                # RELAY_PORTS - refuses the whole request, and its --no-inspect never holds later: review r2 F1)
                self.relay(request.get("op"), ports)
            self.tls = tls
            if request.get("op") == "allow":
                requested = runtime_change({"nets": set(), "https": set(), "tcp": set()}, request)["tcp"]
                if ssh:
                    self.no_ssh -= requested  # the human allowed it explicitly (sandbox-ai net)
                else:
                    self.no_ssh |= requested - self.state["tcp"]  # newly approved; explicit ones keep SSH
            self.no_ssh &= state["tcp"]
            serial = self.revoke_serial
            if request.get("op") == "revoke":
                self.revoke_serial += 1  # (written with the allow-list: the proxy ends what it no longer holds)
            try:
                self._commit(state, set(self.once))
            except BaseException:
                self.tls, self.no_ssh = tls_before, no_ssh
                self.revoke_serial = serial
                if ports and request.get("op") == "allow":
                    for port in set(self.relays) - set(previous):
                        self.relays.pop(port).close()
                raise
            for watcher in self.tls_watchers:  # (their own copies of the unopened hosts)
                watcher.no_inspect = [*self.tls_start, *self.tls["no_inspect"]]
        if request.get("op") == "revoke" and self.prune_by_name():  # (what passed by a name taken back: closed with it)
            with self.lock:  # and the proxy looks once more: the names are gone from its list now
                self.revoke_serial += 1
                with contextlib.suppress(OSError, subprocess.CalledProcessError):
                    self._commit(self.state, set(self.once))
        if follows and self.follow is not None:
            self.follow.change(request.get("op"), request)
        kept = self.end_direct(before, state) if request.get("op") == "revoke" and not self.proxied else None
        said = self.tls_said(request)
        with self.lock:
            return {**self.shown(), **({"open_kept": kept} if kept else {}), **({"notes": said} if said else {})}

    def tls_said(self, request):
        """What the answer to REQUEST says of the hosts it passes unopened ("notes": the package guard no longer sees
        a registry among them), [] for anything else."""
        hosts = request.get("no_inspect")
        notes = getattr(self, "tls_notes", None)
        if request.get("op") != "allow" or not isinstance(hosts, list) or not hosts or notes is None:
            return []
        with contextlib.suppress(ValueError, TypeError):
            return [str(note) for note in notes([tls_host(host) for host in hosts])]
        return []

    def end_direct(self, before, after):
        """A revoke without the proxy (BEFORE and AFTER: the run's state around it): the open TCP flows to what it took
        back end too (end_flows). None, or why they stay open - the kernel refused (the firewall is closed for new
        connections all the same)."""
        gone = {key: before[key] - after[key] for key in ("nets", "https", "tcp")}
        if self.end_flows is None or not any(gone.values()):
            return None
        try:
            self.end_flows(gone)
        except OSError as exc:
            return f"the kernel did not let the supervisor end it: {exc.strerror or exc}"
        return None

    def tls_changed(self, request):
        """The run's TLS settings after REQUEST ("no_inspect": hosts, "upstream_ca": {host: PEM} to allow, hosts to revoke), or
        the present ones where it names none; checked before anything changes. ValueError says why not."""
        hosts, authorities = request.get("no_inspect"), request.get("upstream_ca")
        if not hosts and not authorities:
            return self.tls
        allowing = request.get("op") == "allow"
        now = {"no_inspect": list(self.tls["no_inspect"]), "upstream_ca": dict(self.tls["upstream_ca"])}
        if hosts:
            if not isinstance(hosts, list) or len(hosts) > UPSTREAM_CA_ITEMS:
                raise ValueError(f"no_inspect: a list of at most {UPSTREAM_CA_ITEMS} hosts")
            hosts = [tls_host(host) for host in hosts]
            if allowing:
                if self.tls_check is not None:
                    self.tls_check(hosts)
                now["no_inspect"] = list(dict.fromkeys([*now["no_inspect"], *hosts]))
            else:
                missing = [host for host in hosts if host not in now["no_inspect"]]
                if missing:
                    raise ValueError(f"--no-inspect {missing[0]} was not given during this run (the start's own is taken "
                                     "back by a restart without it)")
                now["no_inspect"] = [host for host in now["no_inspect"] if host not in hosts]
        if authorities:
            if allowing:
                if not isinstance(authorities, dict) or len(authorities) > UPSTREAM_CA_ITEMS:
                    raise ValueError(f"upstream_ca: {{HOST: PEM}}, at most {UPSTREAM_CA_ITEMS} hosts")
                import ssl
                for host, pem in authorities.items():
                    host = tls_host(host, "--upstream-ca")
                    if not isinstance(pem, str) or len(pem) > UPSTREAM_CA_LIMIT or not CA_CERTIFICATE.search(pem):
                        raise ValueError(f"--upstream-ca {host}: the CA certificate in PEM form")
                    ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).load_verify_locations(cadata=pem)
                    now["upstream_ca"][host] = pem
            else:
                if not isinstance(authorities, list):
                    raise ValueError("upstream_ca: the hosts to take back")
                gone = [tls_host(host, "--upstream-ca") for host in authorities]
                missing = [host for host in gone if host not in now["upstream_ca"]]
                if missing:
                    raise ValueError(f"--upstream-ca {missing[0]} was not given during this run (the start's own is taken "
                                     "back by a restart without it)")
                for host in gone:
                    del now["upstream_ca"][host]
        if len(now["no_inspect"]) > UPSTREAM_CA_ITEMS or len(now["upstream_ca"]) > UPSTREAM_CA_ITEMS:
            raise ValueError(f"at most {UPSTREAM_CA_ITEMS} hosts of each during one run")
        return now

    def allow_once(self, address, port, timer=threading.Timer):
        target = (str(ipaddress.ip_address(address)), int(port))
        self.check_within({"op": "allow", "tcp": [[target[0], target[1]]]})
        with self.lock:
            # Counted: two overlapping "once" approvals of one target keep it open until the later one ends.
            self.once_count[target] = self.once_count.get(target, 0) + 1
            self._commit(self.state, self.once | {target})

        def expire():
            with self.lock:
                self.once_count[target] -= 1
                if self.once_count[target] <= 0:
                    del self.once_count[target]
                    self._commit(self.state, self.once - {target})
        closing = timer(self.ONCE_GATED_SECONDS if self.gated else self.ONCE_SECONDS, expire)
        closing.daemon = True
        closing.start()

    def allow_by_proof(self, address, port, name):
        """allow_by_name for a connection whose name a proof let through (NameRelease.decide): past BY_NAME_TARGETS the
        oldest address a proof opened is closed to make room (by_proof) instead of refusing - bounded, never asked."""
        return self.allow_by_name(address, port, name, proven=True)

    def allow_by_name(self, address, port, name, proven=False):
        """Open ADDRESS:PORT for connections that name NAME (a name released for the run that proved to be served there:
        NameRelease). The firewall lets the proxy reach it; the proxy's allow-list keeps it apart under "by_name".
        True if it was not open for NAME yet; ValueError past BY_NAME_TARGETS addresses, or outside the
        administrator's networks."""
        target = (str(ipaddress.ip_address(str(address))), int(port))
        if not isinstance(name, str) or not name:
            raise ValueError("a name")
        self.check_within({"op": "allow", "tcp": [[target[0], target[1]]]})
        with self.lock:
            names = self.by_name.get(target)
            if names is not None and name in names:
                return False
            before = {key: set(value) for key, value in self.by_name.items()}
            proofs = dict(self.by_proof)
            while names is None and len(self.by_name) >= BY_NAME_TARGETS and proven and self.by_proof:
                oldest = next(iter(self.by_proof))
                self.by_proof.pop(oldest)
                self.by_name.pop(oldest, None)
            if names is None and len(self.by_name) >= BY_NAME_TARGETS:
                raise ValueError(f"{BY_NAME_TARGETS} addresses were opened by name in this run already")
            self.by_name.setdefault(target, set()).add(name)
            if proven and names is None:
                self.by_proof[target] = True
            try:
                self._commit(self.state, set(self.once))
            except BaseException:
                self.by_name, self.by_proof = before, proofs
                raise
        return True

    def with_followed(self, state):
        """STATE with what names follow to (followed): on port 443 as HTTPS of an allowed name, any other port as its
        TCP pair."""
        if not self.followed:
            return state
        pairs = [target for target in self.followed if target not in self.refused]  # (a denial holds: review M1)
        https = {f"{address}/{32 if ':' not in address else 128}" for address, port in pairs if port == 443}
        tcp = {(address, port) for address, port in pairs if port != 443}
        return {**state, "https": set(state["https"]) | https, "tcp": set(state["tcp"]) | tcp}

    def allow_followed(self, name, pairs, yours=()):
        """Open PAIRS ([(address, port)]) because NAME, which the human allowed, points there (NameFollow.learn). The
        pairs not open for NAME before - within the share of NAME's kind: FOLLOW_TARGETS pairs for the names you gave
        (YOURS), FOLLOW_TARGETS_OTHER for any other, what fits (review L2) -; ValueError when nothing fits, or outside
        the administrator's networks (then nothing is opened)."""
        targets = sorted({(str(ipaddress.ip_address(str(a))), int(p)) for a, p in pairs})
        if not isinstance(name, str) or not name or not targets:
            return []
        self.check_within({"op": "allow", "tcp": [[a, p] for a, p in targets]})
        with self.lock:
            new = [target for target in targets if name not in self.followed.get(target, ()) and
                   target not in self.refused]
            if not new:
                return []
            yours = set(yours)
            mine = name in yours
            used = sum(1 for names in self.followed.values() if bool(names & yours) == mine)
            fresh = [target for target in new if target not in self.followed or
                     mine and not self.followed[target] & yours]
            limit = FOLLOW_TARGETS if mine else FOLLOW_TARGETS_OTHER
            fits = set(fresh[:max(0, limit - used)])
            new = [target for target in new if target in fits or target not in fresh]
            if not new:
                raise ValueError(f"{limit} addresses and ports were opened by following "
                                 f"{'names you gave' if mine else 'other names'} in this run")
            before = {key: set(value) for key, value in self.followed.items()}
            for target in new:
                self.followed.setdefault(target, set()).add(name)
            try:
                self._commit(self.state, set(self.once))
            except BaseException:
                self.followed = before
                raise
        return new

    def drop_followed(self, name, keep_ports=(), only=None):
        """Close what NAME followed to (None: every name), except on KEEP_PORTS (ONLY: a callable, the (address, port)
        pairs it holds alone); the pairs closed (an address another name follows to stays open for that one)."""
        with self.lock:
            before = {key: set(value) for key, value in self.followed.items()}
            gone = []
            for target, names in list(self.followed.items()):
                if target[1] in keep_ports or name is not None and name not in names or \
                        only is not None and not only(target):
                    continue
                if name is None:
                    names.clear()
                else:
                    names.discard(name)
                if not names:
                    del self.followed[target]
                    gone.append(target)
            if before == self.followed:
                return gone
            try:
                self._commit(self.state, set(self.once))
            except BaseException:
                self.followed = before
                raise
        return gone

    def prune_by_name(self):
        """Close the addresses opened by name for every name that is no longer released (name_released): a revoke took
        it back, or a stricter mode closed its addresses. The (address, port, name) closed."""
        check = self.name_released
        if not callable(check):
            return []
        with self.lock:
            entries = [(target, sorted(names)) for target, names in self.by_name.items()]
        gone = []
        for (address, port), names in entries:
            for name in names:
                try:
                    if check(name, port) is None:
                        gone.append((address, port, name))
                except Exception:  # noqa: BLE001 - one it cannot judge is closed, never kept unjudged
                    gone.append((address, port, name))
        for address, port, name in gone:
            with contextlib.suppress(ValueError, OSError, subprocess.CalledProcessError):
                self.drop_by_name(address, port, name)
        return gone

    def set_peek(self, part, on):
        """`sandbox-ai net peek --part PART on|off`: whether PART's ("agent", "artex") HTTPS and HTTP reach the proxy
        before anything is asked (peek_lines). True if that changed; ValueError for a part this run does not have."""
        if part == "mcp":
            raise ValueError("the MCP servers have their own egress gate, which always reads the name first (its TLS "
                             "check): not this setting")
        if part not in PEEK_DEFAULT:
            raise ValueError(f"the parts: {', '.join(PEEK_DEFAULT)}")
        with self.lock:
            if not self.gated or self.peek is None:
                raise ValueError("this run peeks at nothing (started with --address-by-name ask, or without the SYN "
                                 "gate): every connection is asked about by its address")
            if part == "artex" and self.artex_uid is None:
                raise ValueError("this run runs without ARTEX")
            if self.peek.get(part, False) is bool(on):
                return False
            before = dict(self.peek)
            self.peek[part] = bool(on)
            try:
                self._commit(self.state, set(self.once))
            except BaseException:
                self.peek = before
                raise
        return True

    def drop_by_name(self, address, port, name):
        """Close ADDRESS:PORT for NAME again (its certificate did not prove the name there); the address with it once no
        name is left. True if it was open for NAME."""
        try:
            target = (str(ipaddress.ip_address(str(address))), int(port))
        except (ValueError, TypeError):
            return False
        with self.lock:
            names = self.by_name.get(target)
            if not names or name not in names:
                return False
            before = {key: set(value) for key, value in self.by_name.items()}
            names.discard(name)
            proofs = dict(self.by_proof)
            if not names:
                del self.by_name[target]
                self.by_proof.pop(target, None)
            try:
                self._commit(self.state, set(self.once))
            except BaseException:
                self.by_name, self.by_proof = before, proofs
                raise
        return True

    def allows(self, address, port):
        """True if what the run may reach now - its start's allowances and what was allowed during it (a "once" not)
        - holds ADDRESS:PORT, the kill switch aside (it holds over everything and gives it back when lifted)."""
        with self.lock:
            allow = merged_allow(self.base, self.with_followed(self.state))
        try:
            return allowed_destination({k: v for k, v in allow.items() if k != "cut"}, str(address), int(port))
        except (ValueError, TypeError):
            return False

    def allows_directly(self, address, port):
        """True if ADDRESS:PORT is open for any connection, whatever name it asks for: everything outbound, a network
        (--allow, net allow), the address and port themselves (--allow-tcp, a connection the human allowed for the run).
        Not an address open only for names - one of a released name's on 443 (the allow-list's "https"), one a name
        follows to (followed), one opened by name (by_name): there the proxy lets the run's names through and asks about
        any other (approvals reviews 2026-12-20, F1: allows counted those, and a waiting question about another name
        was taken as answered by them). The kill switch aside, as for allows."""
        with self.lock:
            allow = merged_allow(self.base, self.state)
        allow = {k: v for k, v in allow.items() if k not in ("cut", "https")}
        try:
            return allowed_destination(allow, str(address), int(port))
        except (ValueError, TypeError):
            return False

    def nameservers(self):
        """The nameservers DNS was allowed to during the run, for the DNS stub (in the order they were given is
        not kept: sorted); none the kill switch forbids."""
        with self.lock:
            view = self.cut_view()
            return [server for server in sorted(self.state.get("dns", ())) if cut_allows(view, server, 53, "udp")]

    def narrowed(self):
        """What a stricter security mode leaves of the start's own allowances now ({"all", "nets", "https", "tcp"}:
        set_base), or None while they are as the run started. For what goes by the session's reach beside the agent's
        proxy: its MCP servers' gates (mcp_session_egress.session_reader) - the names stay in the hosts file."""
        with self.lock:
            base = self.mode_base
            if base is None:
                return None
            return {"all": base["all"] is True, "nets": list(base["nets"]), "https": list(base["https"]),
                    "tcp": [[address, port] for address, port in base["tcp"]]}

    def shown(self):
        return {"nets": sorted(self.state["nets"]), "https": sorted(self.state["https"]),
                "tcp": [[a, p] for a, p in sorted(self.state["tcp"])], "dns": sorted(self.state.get("dns", ())),
                **({"udp": [[a, p] for a, p in sorted(self.state["udp"])]} if self.state.get("udp") else {}),
                "host_ports": sorted(self.relays), "cut": self.cut_mode, "cuts": dict(self.cuts),
                "killswitch": self.cut_settings is not None,
                **({"peek": dict(self.peek)} if self.peek is not None else {}),  # (net peek)
                **({"tls": {"no_inspect": list(self.tls["no_inspect"]), "upstream_ca": sorted(self.tls["upstream_ca"])}}
                   if self.tls["no_inspect"] or self.tls["upstream_ca"] else {}),
                # opened because a name released for the run proved to be served there - not released by you
                "by_name": [{"address": address, "port": port, "names": sorted(names)}
                            for (address, port), names in sorted(self.by_name.items())],
                # what the names you allowed point to beyond their pins, opened as theirs (NameFollow)
                **({"followed": [{"address": address, "port": port, "names": sorted(names)}
                                 for (address, port), names in sorted(self.followed.items())]} if self.followed else {})}


NET_OPTIONS = (("nets", "--allow"), ("https", "--allow-host"), ("tcp", "--allow-tcp"), ("udp", "--allow-udp"), ("dns", "--dns"),
               ("host_ports", "--allow-host-port"), ("no_inspect", "--no-inspect"), ("upstream_ca", "--upstream-ca"),
               ("follow_tcp", "--allow-tcp"))


def mode_refusal(mode, request, key_hosts=()):
    """Why the run's security MODE ({"name", "refuses": start options, ...} from config.json) refuses the allow
    REQUEST, or None: a run-time change must not open what the mode refuses at the start (a preset is
    --allow-host here: the request carries its addresses). Its HTTPS addresses are no widening when they are all the
    addresses of the hosts of the keys given with it (`net allow --api-key`: "api_key_hosts", "api_key_https") and the
    proxy has a key for each of those hosts (KEY_HOSTS) - as the start's --api-key opens its host (modes.py)."""
    if not mode or request.get("op") != "allow":
        return None
    refuses = mode.get("refuses") or []
    for field, option in NET_OPTIONS:
        if field == "https" and api_key_addresses_only(request, key_hosts):
            continue
        if request.get(field) and option in refuses:
            return (f"{option} widens the security mode {mode.get('name')} of this run; answer its questions "
                    "instead, or start it again with a laxer mode")
    return None


def api_key_addresses_only(request, key_hosts):
    """True when the HTTPS addresses of the allow REQUEST are all addresses of its "api_key_hosts", each a host the
    proxy has a key for (KEY_HOSTS)."""
    hosts, addresses = request.get("api_key_hosts"), request.get("api_key_https")
    if not isinstance(hosts, list) or not hosts or not isinstance(addresses, list) \
            or not isinstance(request.get("https"), list):
        return False
    known = {str(host).lower().rstrip(".") for host in key_hosts}
    return all(isinstance(host, str) and host.lower().rstrip(".") in known for host in hosts) \
        and set(map(str, request["https"])) <= set(map(str, addresses))


# --- the kill switch: sandbox-ai net cut -----------------------------------------------------------------------------
#
# A running sandbox's network cut down by the human (`sandbox-ai net cut RUN MODE`, the app's Kill switch): "remote"
# keeps only the local network and the host's ports the run may reach, "local" only the internet it may reach, "api"
# only its model API (its provider's hosts as the start pinned them, or its --llm server), "all" nothing; "off" lifts
# it. A cut only takes away: it holds on top of what the run may reach (its start options, what was allowed during the
# run, approvals), which stays as it was and is there again once the cut is lifted. It is held outside the agent's
# reach, three times: by the firewall's cut chain, which the output chain jumps to first and which judges every packet
# by the destination its connection was opened to (conntrack's original direction: before the proxy's redirect or
# Tor's), so that what is open already stops too; by the connection proxy, which refuses new connections and closes
# the open ones the cut forbids; and by the supervisor's own relays of host ports and its DNS stub. Only the human
# reaches the control socket; changing the firewall needs CAP_NET_ADMIN, which the agent has not; the proxy's files
# are hidden from it.

CUT_MODES = ("remote", "local", "api", "all")
# ICMP and ICMPv6 by number: nft looks protocol names up in /etc/protocols, which the images (no netbase) lack, and
# it knows "ipv6-icmp" only from there - the firewall did not load (CI 0.2.81). tcp, udp and icmp it knows itself.
ICMP_ERRORS = "meta l4proto { 1, 58 }"
CUT_TEXT = {"remote": "the internet is cut: only the local network and the host's ports it may reach stay reachable",
            "local": "the local network and the host's ports are cut: only the internet it may reach stays reachable",
            "api": "only its model API stays reachable",
            "all": "everything is cut, its model API too"}
# The local network: private, link-local and multicast addresses (a lookup is no part of it, see cut_class).
LOCAL_NETWORKS = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "224.0.0.0/4",
                  "255.255.255.255/32", "fc00::/7", "fe80::/10", "ff00::/8")
LOCAL_NETS = tuple(ipaddress.ip_network(net) for net in LOCAL_NETWORKS)
DNS_STUB = "127.0.0.1"  # the supervisor's DNS stub (dns_logger): the sandbox's own; what it forwards is held apart
CUT_POLL = 0.25         # seconds between the proxy's looks at the cut (its open connections closed within that)
CUT_PORTS = 64          # host ports the kill switch tells apart (forwarded at the start, relayed, an --llm server's)
CUT_API_LIMIT = 512     # addresses and names of a model API
CUT_BY = LazyRegex(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")  # who asked for a cut: a run's name (or "self")
# What the cut does with a packet it forbids: rejected, never only dropped. A dropped TCP SYN leaves connect() waiting
# (the kernel sends it again and again) - the agent would hang, and a check could not tell a cut connection from one
# on its way out; the rejection ends it at once (EHOSTUNREACH), as Tor's kill switch does. UDP: the send fails.
CUT_REJECT = "reject with icmpx type admin-prohibited"
TOR_SOCKS_ADDRESS = "127.0.0.1"  # where Tor's SocksPort listens in the sandbox (vpn_runtime.tor_config)
# Tor's resolver address in the sandbox (vpn_runtime.TOR_DNS): port 53 there is the resolver in front of tor's DNSPort
# (TorDnsFront), another port tor's DNSPort itself (TOR_DNS_PORT) - a lookup through Tor whatever the port.
TOR_DNS_ADDRESS = "127.0.53.1"
CUT_BY_LIMIT = 256      # names in one cut request (sandbox-ai net cut --all-runs: a run and every run it acts for)


def cut_settings(config):
    """What the kill switch knows of the run (config.json "killswitch", from the launcher), checked: the host's ports
    forwarded at the start ("host_ports"); the model API ("api": "https" addresses reached on 443, "tcp" [address,
    port] targets, "loopback" the host's ports of an --llm server, "names" the provider's host names, which TLS to an
    "https" address must name); whether the run goes through Tor ("tor": then only its --vpn-bypass-tcp targets,
    "bypass", count as the local network, everything else lies past Tor; "tor_socks", the port of Tor's SocksPort on
    the sandbox's loopback when the profile has one, which reaches the internet through Tor; "tor_browser_socks", the
    port of Tor Browser's own SocksPort with --browser torbrowser, the same) and the Mac's address in
    podman machine ("machine_host", macOS: where the supervisor's relays reach the host's ports). ValueError for a
    bad value."""
    config = config if isinstance(config, dict) else {}
    api = config.get("api") if isinstance(config.get("api"), dict) else {}

    def listed(value, what):
        if value is None:
            return []
        if not isinstance(value, list) or len(value) > CUT_API_LIMIT:
            raise ValueError(f"killswitch: {what} is a list of at most {CUT_API_LIMIT} entries")
        return value

    def port(value):
        if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 65535:
            raise ValueError(f"killswitch: bad port {value!r}")
        return value

    def address(value):
        text = str(value)
        if "%" in text:
            raise ValueError("killswitch: scope IDs are not accepted")
        return str(ipaddress.ip_address(text))

    def targets(value, what):
        found = set()
        for entry in listed(value, what):
            if not isinstance(entry, (list, tuple)) or len(entry) != 2:
                raise ValueError(f"killswitch: {what} holds [address, port] pairs")
            found.add((address(entry[0]), port(entry[1])))
        return [[a, p] for a, p in sorted(found)]

    def ports(value, what):
        found = sorted({port(entry) for entry in listed(value, what)})
        if len(found) > CUT_PORTS:
            raise ValueError(f"killswitch: at most {CUT_PORTS} host ports")
        return found
    names = sorted({str(name).lower().rstrip(".") for name in listed(api.get("names"), "api names")
                    if isinstance(name, str) and HOST_NAME.fullmatch(name.lower().rstrip("."))})
    machine = config.get("machine_host")
    return {"host_ports": ports(config.get("host_ports"), "host_ports"),
            "api": {"https": sorted({address(a) for a in listed(api.get("https"), "api https")}),
                    "tcp": targets(api.get("tcp"), "api tcp"), "loopback": ports(api.get("loopback"), "api loopback"),
                    "names": names},
            "tor": bool(config.get("tor")), "bypass": targets(config.get("bypass"), "bypass"),
            "tor_socks": port(config["tor_socks"]) if config.get("tor") and config.get("tor_socks") is not None
            else None,
            "tor_browser_socks": port(config["tor_browser_socks"])
            if config.get("tor") and config.get("tor_browser_socks") is not None else None,
            "machine_host": str(ipaddress.IPv4Address(str(machine))) if machine else None}


def cut_local(cut, ip, port=None, protocol="tcp"):
    """IP (PORT) lies in the local network as the kill switch counts it: a private, link-local or multicast address;
    behind Tor only a --vpn-bypass-tcp target (TCP), every other address lies past Tor."""
    if cut.get("tor"):
        return protocol == "tcp" and port is not None and [str(ip), int(port)] in cut.get("bypass", [])
    return any(ip in net for net in LOCAL_NETS)


def cut_class(cut, address, port, protocol="tcp"):
    """Where ADDRESS:PORT (PROTOCOL tcp or udp) lies for the kill switch CUT (cut_settings plus "mode"): "own" (the
    sandbox's own loopback: its services, the DNS stub), "host" (the host's ports: the loopback ports forwarded or
    relayed, the Mac's address in podman machine), "dns" (a nameserver other than the stub: a lookup leaves for the
    internet, whatever the nameserver's address), "local" or "remote" (the internet). Tor's SocksPort on loopback
    is "remote": tor, whose own connections pass the cut, carries what the agent sends there to the internet. Tor's
    resolver address (TOR_DNS_ADDRESS) is "dns" on every port: tor's DNSPort listens beside the resolver in front of
    it, and a question there leaves through Tor as one on port 53 does."""
    ip = ipaddress.ip_address(str(address))
    port = int(port)
    if ip.is_loopback:
        if cut.get("tor") and str(ip) == TOR_DNS_ADDRESS:
            return "dns"
        if protocol == "tcp" and str(ip) == TOR_SOCKS_ADDRESS and port in (cut.get("tor_socks"),
                                                                           cut.get("tor_browser_socks")):
            return "remote"
        if protocol == "tcp" and str(ip) in HOST_LOOPBACK and port in cut.get("host_ports", ()):
            return "host"
        return "dns" if port == 53 and str(ip) != DNS_STUB else "own"
    if cut.get("machine_host") and str(ip) == cut["machine_host"]:
        return "host"
    if port == 53:
        return "dns"
    return "local" if cut_local(cut, ip, port, protocol) else "remote"


# Services (--service, the launcher's services.py): containers of your images in the sandbox's pod. They share its
# network namespace, so they start only once the firewall, the connection proxy and the DNS stub are up: the
# supervisor writes SERVICES_GO into the run's directory, the launcher starts them and answers in SERVICES_STARTED
# ({"ok": true} or {"ok": false, "error": ...}), and the supervisor waits for each one's ready port before the agent
# runs, naming those that are in SERVICES_READY ({"ready": [names]}, as each one gets ready: the launcher names a
# service's console - ARTEX's - only then). A service that does not start or answer in time stops the start.
SERVICES_GO = "services.go"
SERVICES_STARTED = "services.json"
SERVICES_READY = "services-ready.json"
# A service that ended while the supervisor waits for it ({name: {"exit", "log"}}: the launcher's watch of ARTEX,
# artex.watch): the start fails at once, naming its kept output, not after its ready wait.
SERVICES_ENDED = "services-ended.json"
SERVICES_START_SECONDS = 300  # for the launcher's podman run of all of them, at most


def port_open(port, timeout=1.0):
    """True if something accepts TCP connections on PORT of this namespace's loopback (IPv4 or IPv6)."""
    for family, address in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(family, socket.SOCK_STREAM) as probe:
                probe.settimeout(timeout)
                probe.connect((address, int(port)))
                return True
        except OSError:
            continue
    return False


BROWSER_CA = "browser-ca.pem"  # browser.CA_FILE


def share_browser_ca(directory, ca_dir=None):
    """The run's CA certificate (the connection proxy's, CA_DIR/ca.pem: never its key) into the run's DIRECTORY,
    where the launcher reads it for the browser's container (--browser; browser.read_ca). True when it was there to
    share (none without the proxy)."""
    source = Path(ca_dir or CA_DIR) / "ca.pem"
    try:
        data = source.read_bytes()
    except OSError:
        return False
    if b"PRIVATE KEY" in data or b"-----BEGIN CERTIFICATE-----" not in data:
        return False
    target = Path(directory) / BROWSER_CA
    temporary = target.with_name(f".{BROWSER_CA}.{os.getpid()}.tmp")
    try:
        temporary.write_bytes(data)
        temporary.chmod(0o644)
        os.replace(temporary, target)
    except OSError:
        with contextlib.suppress(OSError):
            temporary.unlink()
        return False
    return True


def poll_delays(first, cap, factor=2.0):
    """The waits between looks at something that is not there yet: FIRST seconds, then FACTOR times longer each
    time, never above CAP (an endless iterator). A thing that comes at once is noticed at once, a slow one is not
    asked for more often than CAP."""
    delay = float(first)
    while True:
        yield min(delay, cap)
        delay *= factor


def service_ended(directory, name):
    """{"exit", "log"} of the service NAME when the launcher found it ended (SERVICES_ENDED), else None."""
    try:
        found = json.loads((Path(directory) / SERVICES_ENDED).read_text())
    except (OSError, ValueError, RecursionError):
        return None
    entry = found.get(name) if isinstance(found, dict) else None
    return entry if isinstance(entry, dict) else None


def await_services(services, directory=None, opened=None, clock=time.monotonic, sleep=time.sleep):
    """Before the agent runs: the services SERVICES ([{"name", "ready": PORT or None, "timeout": seconds}], config.json
    "services") started by the launcher and ready (see SERVICES_GO). None when they are, else what went wrong (the
    start stops then)."""
    if not services:
        return None
    directory = Path(directory or CONTROL_DIR)
    opened = opened or port_open
    if any(isinstance(service, dict) and service.get("ca") for service in services):
        share_browser_ca(directory)  # the browser's container trusts the proxy's CA (browser.py)
    try:
        (directory / SERVICES_GO).touch(mode=0o600)
    except OSError as exc:
        return f"the services cannot be started ({exc.strerror or exc})"
    deadline = clock() + SERVICES_START_SECONDS
    answer = None
    delays = poll_delays(0.01, 0.1)
    while answer is None:
        try:
            answer = json.loads((directory / SERVICES_STARTED).read_text())
        except FileNotFoundError:
            if clock() > deadline:
                return f"the services were not started within {SERVICES_START_SECONDS} s"
            sleep(next(delays))
        except (OSError, ValueError, RecursionError):
            return "the launcher's answer about the services cannot be read"
    if not isinstance(answer, dict) or answer.get("ok") is not True:
        error = answer.get("error") if isinstance(answer, dict) else None
        return str(error)[:600] if isinstance(error, str) and error else "the services did not start"
    ready = []
    for service in services:
        port, name = service.get("ready"), str(service.get("name"))[:40]
        if isinstance(port, int) and not isinstance(port, bool) and 0 < port < 65536:
            timeout = service.get("timeout") if isinstance(service.get("timeout"), int) else 60
            until = clock() + max(1, min(timeout, 600))
            delays = poll_delays(0.02, 0.25)
            while not opened(port):
                ended = service_ended(directory, name)
                if ended is not None:
                    status, log = ended.get("exit"), ended.get("log")
                    return (f"the service {name} ended (exit {status if isinstance(status, int) else '?'}) before it "
                            "accepted connections; its output: "
                            + (str(log)[:300] if isinstance(log, str) and log else "not kept"))
                if clock() > until:
                    # (its container goes with the pod: its output is kept by the launcher, which names the file)
                    return (f"the service {name} did not accept connections on port {port} within {timeout} s (its "
                            "output: the file named below as a service's output)")
                sleep(next(delays))
            print(f"agent-sandbox: service {name} is ready at localhost:{port}", file=sys.stderr)
        # Named ready for the launcher (a console it forwards is named only now: before, a browser met a container
        # that did not listen yet - a connection closed without an answer).
        ready.append(name)
        temporary = directory / f".{SERVICES_READY}.{os.getpid()}.tmp"
        try:
            temporary.write_text(json.dumps({"ready": ready}))
            os.replace(temporary, directory / SERVICES_READY)
        except OSError as exc:
            return f"the services' readiness cannot be written ({exc.strerror or exc})"
    return None


def start_cuts(network, cuts):
    """At the start, before the agent runs: the cuts CUTS ({by: mode}, config.json "killswitch" "cuts") of the runs
    this one acts for and that are cut now (its MCP server, helper or team member joins them while they are cut).
    A cut that cannot hold stops the start (RuntimeError): it must not run uncut. The state (shown), or None."""
    if not cuts:
        return None
    if not isinstance(cuts, dict) or not all(isinstance(by, str) and mode in CUT_MODES for by, mode in cuts.items()):
        raise RuntimeError("the cuts this run starts with are not readable; it does not start")
    if network.cut_settings is None:
        raise RuntimeError(f"this run starts while {', '.join(sorted(cuts))} is cut, but it has no kill switch of its "
                           "own; it does not start (lift the cut, or start it again later)")
    try:
        for by, mode in sorted(cuts.items()):
            network.set_cut(mode, by)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"the kill switch of {', '.join(sorted(cuts))} could not be set for this run ({exc}); it "
                           "does not start") from None
    return network.shown()


# A cut asked for a run that starts (its MCP server, helper or team member joining a cut run) before its supervisor
# listens: `sandbox-ai net cut` (net.cut_one) keeps the request in CUT_STARTING in the run's directory unless it finds
# CUT_READY there. The supervisor writes CUT_READY once its control socket listens, then reads CUT_STARTING and sets
# what waits there before the agent runs (starting_cuts). One of the two always sees the other's file: a cut is set
# here at the start or asked of the listening supervisor, never lost in between (and reported "NOT cut").
CUT_READY = "cut.ready"
CUT_STARTING = "cut-starting.json"
CUT_STATE = "cut.json"  # net.CUT_FILE: the cuts the supervisor confirmed, for net list, sandbox-ai list and the app
CUT_START_SECONDS = 30  # how long the control socket's first cut waits for those set at the start, at most


def starting_cuts(network, directory=None):
    """At the start, once the control socket listens and before the agent runs: CUT_READY written, then the cuts
    kept in CUT_STARTING set in their order (see above). Fails the start (RuntimeError) when a cut waits that cannot
    be set (as start_cuts), or CUT_READY cannot be written for a run with a kill switch: it must not run uncut. The
    state (shown) when cuts waited, else None."""
    directory = Path(directory or CONTROL_DIR)
    try:
        (directory / CUT_READY).touch(mode=0o600)
    except OSError as exc:
        if network.cut_settings is not None:
            raise RuntimeError(f"the kill switch cannot say it is ready ({exc.strerror or exc}); this run does not "
                               "start") from None
        # Without a kill switch a cut is refused anyway (set_cut): only the answer waits.
        print(f"agent-sandbox: the kill switch cannot say it is ready ({exc.strerror or exc})", file=sys.stderr)
    try:
        waiting = json.loads((directory / CUT_STARTING).read_text())
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError) as exc:
        raise RuntimeError(f"the cuts asked for while this run started cannot be read ({exc}); it does not "
                           "start") from None
    if not isinstance(waiting, list) or not all(isinstance(request, dict) for request in waiting):
        raise RuntimeError("the cuts asked for while this run started cannot be read; it does not start")
    try:
        for request in waiting:
            mode = request.get("mode")
            if mode is not None and (not isinstance(mode, str) or mode not in (*CUT_MODES, "off")):
                raise ValueError(f"the kill switch's modes: {', '.join(CUT_MODES)} or off")
            network.set_cut(mode, request.get("by", "self"), clear=request.get("clear") is True)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"a cut asked for while this run started could not be set ({exc}); it does not "
                           "start") from None
    shown = network.shown()
    with contextlib.suppress(OSError):  # what net list shows (as net.write_cut_state); the cut holds either way
        if not shown["cut"]:
            (directory / CUT_STATE).unlink(missing_ok=True)
        else:
            write_cut_record(directory, {"mode": shown["cut"], "cuts": shown["cuts"],
                                         "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    return shown


def write_cut_record(directory, value):
    """VALUE into the run's CUT_STATE (what net list shows, and the one word the run's MCP servers given the internet
    read), replaced whole; on a full disk made in place with what fits - one that cannot be read is the strongest
    cut (net.cut_record, mcp_session_egress.cut_reader): never a kill switch that reads as off. Never raises."""
    temporary = directory / f".{CUT_STATE}.{os.getpid()}"
    content = json.dumps(value).encode()
    try:
        temporary.write_bytes(content)
        os.replace(temporary, directory / CUT_STATE)
    except OSError:
        with contextlib.suppress(OSError):
            temporary.unlink()
        with contextlib.suppress(OSError):
            fd = os.open(directory / CUT_STATE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
                         | getattr(os, "O_CLOEXEC", 0), 0o600)
            try:
                os.write(fd, content)
            finally:
                os.close(fd)


# --- the launcher's watch: never a sandbox without its supervisor on the host ------------------------------------
#
# The launcher (the supervisor on the host: approvals, the safeguard, memory and canary watches, `sandbox-ai stop`)
# holds an exclusive lock on SUPERVISOR_LOCK in the run's directory - CONTROL_DIR here - for as long as it runs; the
# kernel lets go of it whatever ends the launcher (its cleanup, a crash, SIGKILL, the OOM killer). When that lock is
# free, or the run's directory is gone (the launcher of 0.1.93 removed it at its end although Podman had not removed
# the pod: the control socket - net allow, approvals, the kill switch - went with it, unseen), nobody on the host can
# reach this sandbox any more. This process then cuts the sandbox's network itself (fail closed: the kill switch "all"
# on behalf of SUPERVISOR_GONE_BY), and ends the run where it has no kill switch; says why on its standard error and
# as a safeguard, and records it in the run's directory (SUPERVISOR_END, which sandbox-ai list and doctor say). The
# agent's terminal stays: the human saves the work, then `sandbox-ai stop NAME` and `sandbox-ai resume NAME`. Only
# where the launcher's kernel is this one (config.json "launcher_lock": a local engine on Linux; a lock does not cross
# podman machine's shared folders).
SUPERVISOR_LOCK = "supervisor.lock"
SUPERVISOR_END = "supervisor-ended.json"  # liveness.SUPERVISOR_END (a test keeps both the same)
SUPERVISOR_GONE_BY = "supervisor-gone"  # agent_sandbox.OUTLIVED_BY
LAUNCHER_WATCH_SECONDS = 2.0


def launcher_gone(directory=None):
    """Why this run's launcher is gone for certain: its lock (SUPERVISOR_LOCK) is free, or the run's directory with it
    was removed; None while it holds the lock, or when that cannot be told (a file system that refuses locks)."""
    directory = Path(directory or CONTROL_DIR)
    try:
        fd = os.open(directory / SUPERVISOR_LOCK, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    except FileNotFoundError:
        return "its run directory on the host was removed (and the control socket with it)"
    except OSError:
        return None
    try:
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except OSError:  # held (EWOULDBLOCK), or no locks here (ENOLCK, EINVAL): nothing is known
        return None
    finally:
        os.close(fd)  # (and with it the lock taken just now)
    return "its launcher, the supervisor on the host, has ended"


def watch_launcher(network, stop, end=None, directory=None, interval=LAUNCHER_WATCH_SECONDS, gone=launcher_gone):
    """Until STOP is set: every INTERVAL seconds whether the launcher is GONE (launcher_gone); once it is, the network
    is cut (NETWORK.set_cut "all", SUPERVISOR_GONE_BY), else - no kill switch, or the cut failed - END(text) ends the
    run (by default SIGTERM to this process, which wait_child hands to the agent). Said on standard error, as a
    safeguard, in the run's directory (SUPERVISOR_END, CUT_STATE) when it is there. The reason, or None (stopped)."""
    directory = Path(directory or CONTROL_DIR)
    while not stop.wait(interval):
        why = gone(directory)
        if why is None:
            continue
        cut, error = None, None
        try:
            shown = network.set_cut("all", SUPERVISOR_GONE_BY)
            cut = shown.get("cut") if isinstance(shown, dict) else None
        except Exception as exc:  # noqa: BLE001 - whatever stops the cut: the run ends instead
            error = printable_text(str(exc), 300) or type(exc).__name__
        text = (f"this sandbox runs on without its supervisor: {why}; "
                + (f"its network is cut (kill switch {cut}): nothing leaves it" if cut else
                   f"its network could not be cut ({error}): the run ends")
                + ". Save your work, then on the host: sandbox-ai stop NAME, then: sandbox-ai resume NAME")
        with contextlib.suppress(Exception):
            print(f"agent-sandbox: error: {text}", file=sys.stderr, flush=True)
        safeguard_event("guard", "the sandbox's network, as its supervisor on the host is gone", text,
                        directory=directory)
        with contextlib.suppress(Exception):
            entry = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "why": why, "by": "sandbox",
                     **({"cut": cut} if cut else {"cut_error": error or "no kill switch"})}
            fd = os.open(directory / SUPERVISOR_END, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                         | os.O_CLOEXEC, 0o600)
            with os.fdopen(fd, "w") as stream:
                stream.write(json.dumps(entry))
        if cut:
            with contextlib.suppress(Exception):  # what net list shows (as starting_cuts)
                write_cut_record(directory, {"mode": cut, "cuts": shown.get("cuts", {}),
                                             "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        else:
            (end or (lambda _text: os.kill(os.getpid(), signal.SIGTERM)))(text)
        return why
    return None


def cut_modes(cut):
    """The modes the kill switch CUT holds at once ([]: none). A run can be cut by several (its own cut, and those of
    the runs it acts for: a shared MCP server): each holds, so only what every one of them keeps stays reachable.
    "all" takes everything, the others with it. An unknown mode is kept: it refuses everything (cut_allows)."""
    if not isinstance(cut, dict):
        return []
    modes = cut.get("modes")
    if not isinstance(modes, list):
        modes = [cut.get("mode")] if cut.get("mode") is not None else []
    modes = list(dict.fromkeys(modes))
    return ["all"] if "all" in modes else modes


def cut_label(modes):
    """What a cut of MODES is called: the mode, "all", or the modes that hold together joined with "+"
    (api+remote); None for no cut."""
    modes = [mode for mode in CUT_MODES if mode in modes] + sorted(str(m) for m in modes if m not in CUT_MODES)
    if not modes:
        return None
    return "all" if "all" in modes else "+".join(modes)


def cut_allows(cut, address, port, protocol="tcp"):
    """True if the kill switch CUT (None: none) lets the sandbox reach ADDRESS:PORT: every mode it holds does
    (cut_modes); it only ever takes away from what the run may reach otherwise. An unknown mode or a bad address:
    refused."""
    return all(cut_allows_one(cut, mode, address, port, protocol) for mode in cut_modes(cut))


def cut_allows_one(cut, mode, address, port, protocol="tcp"):
    """cut_allows for one MODE of the kill switch CUT."""
    if mode not in CUT_MODES:
        return False
    try:
        kind = cut_class(cut, address, port, protocol)
        ip = ipaddress.ip_address(str(address))
        port = int(port)
    except (ValueError, TypeError):
        return False
    if kind == "own":
        return True
    if mode == "all":
        return False
    if mode == "remote":
        return kind in ("host", "local")
    if mode == "local":
        # A lookup goes on unless its nameserver lies in the local network (Tor's DNSPort, on loopback, is Tor's).
        return kind == "remote" or kind == "dns" and (ip.is_loopback or not cut_local(cut, ip, port, protocol))
    api = cut.get("api") or {}
    if kind == "host":
        return protocol == "tcp" and port in api.get("loopback", [])
    if kind == "dns" or protocol != "tcp":
        return False
    return [str(ip), port] in api.get("tcp", []) or port == 443 and str(ip) in api.get("https", [])


def cut_name_allows(cut, address, port, name):
    """With the kill switch at "api" (alone or with others): a connection to an address of the provider's hosts (its
    HTTPS addresses, often shared with other names behind one CDN) must name one of them in its TLS handshake (NAME,
    None when it names none or is no TLS). An --llm server reached by its address and port, or on the host's
    loopback, needs no name."""
    if "api" not in cut_modes(cut):
        return True
    api = cut.get("api") or {}
    try:
        ip = ipaddress.ip_address(str(address))
        port = int(port)
    except (ValueError, TypeError):
        return False
    if ip.is_loopback or str(ip) == cut.get("machine_host") or [str(ip), port] in api.get("tcp", []):
        return True
    return isinstance(name, str) and name.lower().rstrip(".") in api.get("names", [])


def cut_reason(cut):
    """The proxy's and the supervisor's reason for what the kill switch CUT refuses or closes."""
    modes = cut_modes(cut)
    what = "; ".join(CUT_TEXT.get(mode, "unknown mode") for mode in modes) or "unknown mode"
    return f"cut by the kill switch ({cut_label(modes)}: {what}); sandbox-ai net cut RUN off lifts it"


def nft_set(values):
    return "{ " + ", ".join(str(value) for value in values) + " }"


def cut_parts(cut, vpn_mark=None, lend_mark=None):
    """(rules, sets) that replace the firewall's cut chain with the kill switch CUT (None or no mode: empty). The
    output chain jumps to it before anything else (after the VPN container's own checks); it jumps to the chain of
    each mode that holds (cut_<mode>, made here), and a packet one of them forbids is rejected (CUT_REJECT), also one
    of a connection that was open before. Each is judged by its connection's original destination (ct original), so
    the agent's connections redirected to the proxy or to Tor count by where they were meant to go. VPN_MARK (the
    VPN's own packets: its tunnel, which carries only what passed here), IPv6 neighbour discovery and the rejection's
    own ICMP error pass; so does a reset, which carries nothing and lets the agent see a closed connection end at
    once.

    LEND_MARK (a start that lends its tunnel to its own MCP servers, cut_lend_mark): the packets of those connections
    come here like the agent's own - the output chain accepts their mark only after this chain - and are judged by the
    same rules. Where a rule rejects, a TCP packet with that mark is answered with a reset instead (lent_reject): the
    agent's open connections are closed by the connection proxy, which a lent connection never passes, so the reset
    is what ends one that was open before the cut - at the VPN container's socket, and with it at the server's - where
    the ICMP error alone would leave it waiting for minutes. Its lookups (UDP) are rejected as any other."""
    lines = ["flush chain inet agent_sandbox cut"]
    for mode in CUT_MODES:  # every mode's chain, emptied (a chain no longer jumped to keeps nothing)
        lines += [f"add chain inet agent_sandbox cut_{mode}", f"flush chain inet agent_sandbox cut_{mode}"]
    modes = cut_modes(cut)
    if not modes:
        return lines, cut_sets(None)
    for mode in modes:
        if mode not in CUT_MODES:
            raise ValueError(f"no kill switch mode {mode!r}")
    if vpn_mark is not None and not re.fullmatch(r"[a-z0-9 .:/,=&-]{1,200}", str(vpn_mark)):
        raise ValueError(f"not a VPN mark: {vpn_mark!r}")
    if vpn_mark:
        lines.append(f"add rule inet agent_sandbox cut {vpn_mark} return")
    lines.append("add rule inet agent_sandbox cut ip6 hoplimit 255 icmpv6 type { nd-router-solicit, "
                 "nd-neighbor-solicit, nd-neighbor-advert } return")
    lines.append("add rule inet agent_sandbox cut tcp flags & rst == rst return")
    # The rejection's own ICMP error goes back to the sandbox's socket as "related" to the connection it ends, so its
    # original destination is the forbidden one: it must pass, or connect() waits after all. (Only the kernel sends
    # such errors here: the agent has no raw sockets.)
    lines.append(f"add rule inet agent_sandbox cut {ICMP_ERRORS} ct state related return")
    lent = cut_lend_mark({"lend_mark": lend_mark})
    for mode in modes:
        lines.append(f"add rule inet agent_sandbox cut jump cut_{mode}")
        lines += [f"add rule inet agent_sandbox cut_{mode} {rule}"
                  for rule in lent_reject(cut_mode_rules(cut, mode), lent)]
    return lines, cut_sets(cut)


def cut_sets(cut):
    """The sets of the kill switch CUT (cut_mode_rules): the model API's addresses and targets where "api" holds, the
    Tor profile's bypass targets where a mode keeps or cuts them; every other empty."""
    modes = cut_modes(cut) if cut else []
    api = (cut or {}).get("api") or {}
    bypass = (cut or {}).get("bypass", []) if cut and cut.get("tor") and {"remote", "local"} & set(modes) else []
    return {**allow_elements("cut_api", https=api.get("https", []) if "api" in modes else [],
                             tcp=api.get("tcp", []) if "api" in modes else []),
            **allow_elements("cut_bypass", tcp=bypass)}


def cut_rules(cut, vpn_mark=None, lend_mark=None):
    """nft commands that replace the firewall's cut chain with the kill switch CUT (cut_parts) and fill its sets."""
    return replace_script(*cut_parts(cut, vpn_mark, lend_mark))


LEND_RESET = "meta l4proto tcp reject with tcp reset"


def cut_lend_mark(config):
    """The mark of a start's lent connections (config.json "killswitch" "lend_mark": the launcher writes
    vpn_runtime.LEND_MARK for a start that lends its tunnel to its own MCP servers), or None when it lends none.
    ValueError for anything but a positive 32-bit number: it becomes part of a firewall rule."""
    mark = config.get("lend_mark") if isinstance(config, dict) else None
    if mark is None:
        return None
    if not isinstance(mark, int) or isinstance(mark, bool) or not 0 < mark <= 0xffffffff:
        raise ValueError(f"killswitch: bad mark of the lent tunnel {str(mark)[:40]!r}")
    return mark


def lent_reject(rules, mark):
    """RULES (cut_mode_rules) for a start whose lent connections carry MARK (None: as they are): before each rule that
    rejects, the same match for a TCP packet with MARK, answered with a reset (LEND_RESET) - see cut_rules. A lent
    packet is thus judged by exactly the rules that judge the agent's own; only how it is refused differs."""
    if mark is None:
        return list(rules)
    found = []
    for rule in rules:
        if rule == CUT_REJECT or rule.endswith(" " + CUT_REJECT):
            found.append(f"{rule[:-len(CUT_REJECT)]}meta mark {int(mark):#x} {LEND_RESET}")
        found.append(rule)
    return found


def cut_mode_rules(cut, mode):
    """The rules of one MODE's chain (cut_rules): CUT_REJECT for what it forbids, "return" (back to the cut chain, on
    to the next mode's) for what it keeps."""
    rules = []
    add = rules.append
    api = cut.get("api") or {}
    ports = sorted({int(port) for port in cut.get("host_ports", [])})
    kept = set(ports) if mode == "remote" else set(api.get("loopback", [])) if mode == "api" else set()
    closed = [port for port in ports if port not in kept]
    if closed:  # the host's ports (pasta's forwards, the supervisor's relays): TCP on loopback
        add(f"ct original ip daddr 127.0.0.1 meta l4proto tcp ct original proto-dst {nft_set(closed)} drop")
        add(f"ct original ip6 daddr ::1 meta l4proto tcp ct original proto-dst {nft_set(closed)} drop")
    if cut.get("tor_socks") and mode != "local":
        # Tor's SocksPort: the agent reaches it on loopback, and tor (whose own connections pass the cut) carries what
        # it sends there to the internet - the internet is cut, so is the way into Tor.
        add(f"ct original ip daddr {TOR_SOCKS_ADDRESS} meta l4proto tcp ct original proto-dst {int(cut['tor_socks'])} "
            "drop")
    if cut.get("tor_browser_socks") and mode != "local":
        # Tor Browser's SocksPort (--browser torbrowser): it reaches the internet only there, past the connection
        # proxy, and tor carries it out - the internet is cut, so is Tor Browser (its open connections too).
        add(f"ct original ip daddr {TOR_SOCKS_ADDRESS} meta l4proto tcp ct original proto-dst "
            f"{int(cut['tor_browser_socks'])} drop")
    machine = cut.get("machine_host")
    if machine:  # macOS: the supervisor's relays to the Mac's ports
        machine = ipaddress.IPv4Address(machine)
        if mode == "remote":
            add(f"ct original ip daddr {machine} return")
        else:
            reached = sorted(api.get("loopback", [])) if mode == "api" else []
            if reached:
                add(f"ct original ip daddr {machine} meta l4proto tcp ct original proto-dst {nft_set(reached)} return")
            add(f"ct original ip daddr {machine} drop")
    if mode != "local":  # lookups: only the DNS stub, which forwards nothing while the cut holds (nameservers())
        add(f"ct original ip daddr != {DNS_STUB} meta l4proto {{ tcp, udp }} ct original proto-dst 53 drop")
        add("meta nfproto ipv6 meta l4proto { tcp, udp } ct original proto-dst 53 drop")
        if cut.get("tor"):
            # Tor's resolver address, whole: tor's DNSPort listens there on a port of its own (behind the resolver
            # on port 53), and tor, whose own packets pass the cut, would carry a question asked there directly out -
            # every name a message, every answer one back. (The resolver's own questions to tor carry the checks'
            # mark, which the output chain accepts before this chain.)
            add(f"ct original ip daddr {TOR_DNS_ADDRESS} drop")
    add("ct original ip daddr 127.0.0.0/8 return")  # the sandbox's own loopback (the host's ports were dropped above)
    add("ct original ip6 daddr ::1 return")
    v4 = [net for net in LOCAL_NETWORKS if ":" not in net]
    v6 = [net for net in LOCAL_NETWORKS if ":" in net]

    def listed(prefix, kind, verdict):
        """What the set (prefix, kind) holds, by the destination the agent meant: one rule for each family."""
        for version, family in ((4, "ip"), (6, "ip6")):
            name = f"@{set_name(prefix, kind, version)}"
            if kind == "https":
                add(f"ct original {family} daddr {name} meta l4proto tcp ct original proto-dst 443 {verdict}")
            else:
                add(f"meta nfproto ipv{version} meta l4proto tcp ct original {family} daddr . meta l4proto . "
                    f"ct original proto-dst {name} {verdict}")
    if mode == "all":
        add("drop")
    elif mode == "api":
        listed("cut_api", "https", "return")
        listed("cut_api", "tcp", "return")
        add("drop")
    elif mode == "remote":
        if cut.get("tor"):
            listed("cut_bypass", "tcp", "return")
        else:
            add(f"ct original ip daddr {nft_set(v4)} return")
            add(f"ct original ip6 daddr {nft_set(v6)} return")
        add("drop")
    elif cut.get("tor"):  # local, behind Tor: the bypass targets are its local network
        listed("cut_bypass", "tcp", "drop")
    else:
        add(f"ct original ip daddr {nft_set(v4)} drop")
        add(f"ct original ip6 daddr {nft_set(v6)} drop")
    # Written as "drop" above for reading; what the cut forbids is rejected (CUT_REJECT).
    return [CUT_REJECT if rule == "drop" else rule[:-len("drop")] + CUT_REJECT if rule.endswith(" drop") else rule
            for rule in rules]


# --- sandbox-ai rules reload: the HTTP rules of a running sandbox, read anew ---------------------------------------
#
# The human's rulesets (rules.json, --rules files, the trusted project file's "rules") are read again on the host and
# sent over the control socket; the supervisor keeps the start's own (the administrator's policy, the security mode,
# --publish, --telemetry, --allow-http) as they were, puts the new ones between them and writes the result for the
# proxy (RELOADED_RULES in PROXY_RUN, re-read on change). Each ruleset decides on its own and the strictest decision
# wins, so no reload gets past the policy's or the mode's rules. MCP, tool and device rules stay as the run started.

RELOADED_RULES = "rules.json"
RULES_CHECK_SECONDS = 1.0
# A ruleset's name, as the launcher gives it (--rules FILE: the file's name, whatever it is): any printable text.
RULESET_NAME = LazyRegex(r"[^\x00-\x1f\x7f-\x9f]{1,300}")
RELOAD_LIMIT = 64  # rulesets in one reload


def http_sources(sources):
    """The rulesets the proxy holds (as the launcher's proxy_rules writes them): their HTTP part, the ones with HTTP
    rules, a default for HTTP other than allow, or untrusted hosts."""
    return [{"name": source["name"], "version": 1, **({"mode": "audit"} if source.get("mode") == "audit" else {}),
             "defaults": {"http": source["defaults"]["http"]}, "http": source["http"], "untrusted": [entry for entry in source.get("untrusted", []) if "host" in entry]}
            for source in sources
            if source["name"] != "--allow-http" and (source["http"] or source["defaults"]["http"] != "allow"
                                                      or any("host" in entry for entry in source.get("untrusted", [])))]


class RunRules:
    """The rulesets of the run's proxy (proxy.json's "rules" at the start), and their reload. PATH: where the proxy
    reads them anew (None without the proxy); FORBID: the options the administrator's policy forbids."""

    def __init__(self, proxy_config, path=None, forbid=()):
        self.started = list(proxy_config.get("rules", []))
        self.current, self.reloaded = list(self.started), None
        # `sandbox-ai mode` (RunMode.switch): the security mode's own ruleset as it is now (None: the mode has none),
        # the human's rulesets as last reloaded, the names a reload pinned, and the guards' settings the proxy takes
        # over ({"packages", "secrets", "canary_block"}; None: as the start set them).
        self.mode_source = next((s for s in self.started if s["name"].startswith("mode ")), None)
        self.human = [s for s in self.started if not self.own(s["name"])]
        self.extra_pinned, self.settings = {}, None
        self.canary_start = proxy_config.get("canary") if isinstance(proxy_config.get("canary"), dict) else {}
        self.pinned, self.providers = dict(proxy_config.get("pinned", {})), list(proxy_config.get("providers", []))
        self.no_inspect = list(proxy_config.get("no_inspect", []))
        # what `net allow --no-inspect` holds a host to (no_inspect_refusal): the privacy check's pushes, the keys and tokens
        self.push_check = bool(proxy_config.get("push_check"))
        self.public_git = list((proxy_config.get("ssh") or {}).get("public_names", []))
        self.credential_hosts = [str(entry.get("host") or "").lower() for key in ("api_keys", "git_tokens")
                                 for entry in proxy_config.get(key) or [] if isinstance(entry, dict)]
        # the registries the run's package guard reads (none without it): what no_inspect_notes says of them
        guard = proxy_config.get("packages")
        self.package_hosts = package_registry_hosts(guard.get("registries")) if isinstance(guard, dict) else {}
        self.path, self.forbid, self.lock = path, list(forbid), threading.Lock()

    def canary_held(self):
        """A ruleset, the mode or the administrator's policy chose that a canary token on its way out is refused: what
        `sandbox-ai mode` set during the run (settings "canary_block"), else the start's (proxy.json "canary": a block
        with "on_send_by"). canaries=report never loosens it (RunDecisions.canaries_reported)."""
        moded = (self.settings or {}).get("canary_block") if isinstance(self.settings, dict) else None
        if isinstance(moded, bool):
            return moded
        return bool(self.canary_start.get("on_send_by")) and self.canary_start.get("block", True) is not False

    def canary_held_by(self):
        """Who chose the block canary_held holds to: "sandbox-ai mode", the ruleset's name ("policy": the administrator's),
        or None."""
        moded = (self.settings or {}).get("canary_block") if isinstance(self.settings, dict) else None
        if isinstance(moded, bool):
            return "sandbox-ai mode" if moded else None
        return str(self.canary_start["on_send_by"]) if self.canary_held() else None

    def no_inspect_refusal(self, hosts):
        """Why `net allow --no-inspect HOSTS` is refused during the run, or None: as at the start - a public Git host with the
        privacy check on (its pushes must be seen), a host the run holds a key or a Git login for (the proxy adds it on the
        wire: it cannot where the TLS is not opened), a host the run's HTTP rules name (they cannot hold for requests the
        proxy does not open)."""
        known = [*self.credential_hosts, *(str(entry.get("host") or "").lower() for entry in
                                           [*added_api_keys(), *added_git_logins()] if isinstance(entry, dict))]
        for value in hosts:
            bare = value[2:] if value.startswith("*.") else value
            public = sorted(host for host in self.public_git if bare == host or bare.endswith("." + host)
                            or host.endswith("." + bare))
            if public and self.push_check and (self.settings or {}).get("privacy_check") != "off":
                return (f"--no-inspect {value} would let pushes to {', '.join(public)} pass unchecked; the privacy check "
                        "needs to see them (start with --privacy-check off)")
            held = next((host for host in known if host and self.same_server(host, value)), None)
            if held:
                return (f"--no-inspect {value}: the run holds a key or a Git login for {held}, which the proxy adds on the "
                        "wire - it cannot where the TLS is not opened (take the key or login back first)")
            for source in self.current:
                names = [host for rule in source["http"] for host in rule["host"]]
                names += ["*"] if source["defaults"]["http"] != "allow" else []
                if any(host == "*" or self.same_server(host, value) for host in names):
                    return (f"--no-inspect {value}: the HTTP rules of {source['name']} cannot hold for requests the proxy "
                            "does not open")
        return None

    def no_inspect_notes(self, hosts):
        """What `net allow --no-inspect HOSTS` says beside doing it, as the start says it of its own --no-inspect
        (package_guard_notes): the package guard does not see downloads from a registry whose TLS passes unopened.
        Never a refusal - the start refuses it no more, and it is the human's to decide (review 3, B6)."""
        note = package_unseen_note(self.package_hosts, [str(host) for host in hosts]) if self.package_hosts else None
        return [note] if note else []

    @staticmethod
    def own(name):
        """NAME is one of the start's own rulesets, which a reload keeps as they were."""
        return name in ("policy", "publish", "telemetry", "--allow-http") or name.startswith("mode ")

    def shown(self):
        return {"rules": [{"name": source["name"], "defaults": source["defaults"],
                           "http": [rule["id"] for rule in source["http"]],
                           "untrusted": [entry["id"] for entry in source.get("untrusted", [])],
                           "kept": self.own(source["name"])} for source in self.current],
                "reloaded": self.reloaded, "proxy": self.path is not None}

    def reload(self, sources, pinned=None):
        """Put SOURCES ([{"name", ...ruleset}], the human's rulesets read anew) in place of the ones the run started
        with, the start's own kept around them; checked and compiled before anything is written. PINNED: {name:
        [addresses]} of the names allowed during the run (the start's stay), so that a host's rules hold for its
        bare address too."""
        extra = {}
        for name, addresses in (pinned or {}).items() if isinstance(pinned, dict) else ():
            if not (isinstance(name, str) and 0 < len(name) <= 253 and isinstance(addresses, list)):
                continue
            kept = []
            for address in addresses[:64]:  # each on its own: one that is no address drops only itself
                with contextlib.suppress(ValueError, TypeError):
                    kept.append(str(ipaddress.ip_address(address)))
            if kept:
                extra[name.lower()] = kept
        if self.path is None:
            raise ValueError("this sandbox runs without the connection proxy (--no-proxy): it holds no HTTP rules to "
                             "reload")
        if not isinstance(sources, list) or len(sources) > RELOAD_LIMIT:
            raise ValueError(f"rules: a list of at most {RELOAD_LIMIT} rulesets")
        incoming, names = [], set()
        for source in sources:
            name = source.get("name") if isinstance(source, dict) else None
            if not isinstance(name, str) or not RULESET_NAME.fullmatch(name) or name in names:
                raise ValueError("every ruleset has a name of its own (printable, at most 300 characters)")
            names.add(name)
            if self.own(name):
                raise ValueError(f"{name} is the start's own ruleset: a reload keeps it as it was")
            if name.startswith("--rules") and "--rules" in self.forbid:
                safeguard_event("policy", "sandbox-ai rules reload --rules",
                                "--rules is not allowed by the administrator's policy", option="--rules")
                raise ValueError("--rules is not allowed by the administrator's policy")
            incoming.append({"name": name, **Ruleset.validated({k: v for k, v in source.items() if k != "name"},
                                                               name)})
        http = http_sources(incoming)
        started = {source["name"]: json.dumps(source, sort_keys=True) for source in self.started}
        # The policy as it is now joins the start's (it can only narrow), unless it is the same.
        http = [source for source in http if not (source["name"] == "policy (now)" and started.get("policy") ==
                                                  json.dumps({**source, "name": "policy"}, sort_keys=True))]
        for source in http:
            hosts = [host for rule in source["http"] for host in rule["host"]]
            hosts += ["*"] if source["defaults"]["http"] != "allow" else []
            for value in self.no_inspect:
                for host in hosts:
                    if host == "*" or self.same_server(host, value):
                        raise ValueError(f"--no-inspect {value}: the HTTP rules of {source['name']} ({host}) cannot "
                                         "hold for requests the proxy does not open")
        composed = self.composed(http, self.mode_source)
        pins = {**extra, **self.pinned}  # the start's names keep their addresses
        Ruleset(composed, pins, self.providers)  # compiles, or the reload is refused (RuleError)
        with self.lock:
            self.write(composed, extra, self.settings)
            self.human, self.extra_pinned = http, extra
            self.current, self.reloaded = composed, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return {**self.shown(), "not_reloaded": sorted(
            source["name"] for source in incoming
            if source["mcp"] or source["tool"] or source["devices"]
            or source["defaults"]["mcp"] != "allow" or source["defaults"]["tool"] != "allow"
            or source["defaults"]["devices"] != "allow")}

    def composed(self, human, mode_source):
        """The run's rulesets in their order: the policy's, the security mode's (MODE_SOURCE; None: none), the human's
        (HUMAN), then the start's publish and telemetry rules."""
        return [s for s in self.started if s["name"] == "policy"] + ([mode_source] if mode_source else []) + \
            list(human) + [s for s in self.started if s["name"] in ("publish", "telemetry")]

    def write(self, composed, pinned, settings):
        """What the proxy reads anew (ProxyServer.rules): {"rulesets", "pinned"} and, after a change of the security
        mode, "settings" (the guards' decisions as that mode weighs them)."""
        write_new(self.path, json.dumps({"rulesets": composed, "pinned": pinned,
                                         **({"settings": settings} if settings is not None else {})}), 0o644)

    def mode_checked(self, name, ruleset, settings):
        """(source, settings) of a change to the security mode NAME, checked before anything is written: RULESET (the
        mode's own, as the launcher's modes.ruleset gives it; None: the mode has none) validated and compiled with the
        run's other rulesets, held to --no-inspect as a reload is; SETTINGS ({"packages": a "packages" section with
        "by", "secrets": {"on_send", "on_shape"}, "canary_block": bool}) each taken only as what it can be."""
        source = None
        if ruleset is not None:
            if not isinstance(ruleset, dict):
                raise ValueError("ruleset: the mode's ruleset (an object) or null")
            full = Ruleset.validated({k: v for k, v in ruleset.items() if k != "name"}, f"mode {name}")
            # (as the launcher's proxy_rules: what the proxy holds of a ruleset)
            source = {"name": f"mode {name}", "version": 1, "defaults": {"http": full["defaults"]["http"]},
                      "http": full["http"], "untrusted": [e for e in full.get("untrusted", []) if "host" in e]}
            hosts = [host for rule in source["http"] for host in rule["host"]]
            hosts += ["*"] if source["defaults"]["http"] != "allow" else []
            for value in self.no_inspect:
                if any(host == "*" or self.same_server(host, value) for host in hosts):
                    raise ValueError(f"--no-inspect {value}: the HTTP rules of the security mode {name} cannot hold "
                                     "for requests the proxy does not open (a restart without --no-inspect sets it)")
            Ruleset(self.composed(self.human, source), {**self.extra_pinned, **self.pinned}, self.providers)
        kept = {}
        settings = settings if isinstance(settings, dict) else {}
        if isinstance(settings.get("packages"), dict):
            by = settings["packages"].get("by")
            kept["packages"] = {**package_settings({k: v for k, v in settings["packages"].items()
                                                    if k in PACKAGE_KEYS}, report=True),
                                "by": {str(k)[:40]: str(v)[:300] for k, v in by.items()} if isinstance(by, dict)
                                else {}}
        if isinstance(settings.get("secrets"), dict):
            kept["secrets"] = secret_settings({k: v for k, v in settings["secrets"].items()
                                               if k in ("on_send", "on_shape")})
        if isinstance(settings.get("canary_block"), bool):
            kept["canary_block"] = settings["canary_block"]
        if settings.get("privacy_check") in ("on", "off"):  # (off: lifted live - ProxyServer.privacy_lifted)
            kept["privacy_check"] = settings["privacy_check"]
        return source, kept

    def set_mode(self, source, settings):
        """Put the security mode's ruleset SOURCE (None: none) and the guards' SETTINGS in place (both from
        mode_checked) and have the proxy read them; nothing without the proxy (it holds them all)."""
        if self.path is None:
            return
        with self.lock:
            composed = self.composed(self.human, source)
            self.write(composed, self.extra_pinned, settings)
            self.mode_source, self.settings, self.current = source, settings, composed

    @staticmethod
    def same_server(host, pattern):
        """HOST (a name or *.DOMAIN) and PATTERN (the same) can name the same server (the launcher's
        host_matches_any)."""
        host, pattern = host.lower(), pattern.lower()
        bare = lambda value: value[2:] if value.startswith("*.") else value  # noqa: E731
        return host == pattern or bare(host).endswith("." + bare(pattern)) or \
            bare(pattern).endswith("." + bare(host)) or bare(host) == bare(pattern)


MCP_OPS = ("mcp-open", "mcp-close", "mcp-list", "mcp-switch")
CONTROL_FDS = 4  # descriptors a request may carry (SCM_RIGHTS): mcp-open hands over one


def pentest_targets(tcp=(), nets=(), domains=(), protected=()):
    """The run's own targets as scope patterns: the addresses of --allow-tcp (TCP: [(address, port)]), the networks of
    --allow-net (NETS; one address: itself), the domains of --allow-domain (DOMAINS: each with the names below it) -
    none that is a host of PROTECTED (the model provider, an --llm server, a host the proxy holds a key or a login for),
    each once. What `approvals all RUN on` lifts the proxy's restrictions for when no scope is given (review of ARTEX
    r5); [] where there is none."""
    shielded = {str(host).lower().rstrip(".").strip("[]") for host in protected or () if host}
    items = [str(address) for address, _ in tcp or ()]
    for net in nets or ():
        with contextlib.suppress(ValueError):
            network = ipaddress.ip_network(str(net), strict=False)
            items.append(str(network.network_address) if network.num_addresses == 1 else str(network))
    items += [str(name).lower().lstrip("*").lstrip(".").rstrip(".") for name in domains or ()]
    found = []
    for item in items:
        try:
            patterns = scope_patterns([item])
        except ValueError:
            continue
        found += [pattern for pattern in patterns if pattern not in shielded and pattern not in found]
    return found


class RunDecisions:
    """The run's decisions per kind of question (--decide CATEGORY=ask|allow|deny): the start's, and what the human
    changes during the run (control op "decide-kind"). A change is written where the proxy reads it
    (write_decisions: its next request is judged by it, no restart) and answers the open questions of that kind
    at once (ApprovalBroker.answer_kind). PROXY_RUN: the proxy's run directory; BROKER may be None (no questions).
    MAX_SCOPE: the widest answer the administrator's policy allows - below "run", an "allow" for the rest of the
    run is held back (the policy wins); the security mode's own cap is not: you chose to allow it."""

    def __init__(self, start, proxy_run, broker, max_scope="always", forbid=(), profile=None, targets=(), models=()):
        self.decide = decide_settings(start or {})
        # (the hosts of the run's model - the provider's, an --llm server's: a change naming one says so, untrusted_warning)
        self.models = [str(host).lower() for host in models or () if isinstance(host, str)]
        self.profile = profile_check(profile) if profile is not None else None  # (the run's pentest profile)
        # What `approvals all RUN on` takes without a scope (review of ARTEX r5): the last scope a profile of the run
        # had (the start's --pentest-scope first), else the run's own targets (pentest_targets: the launcher's).
        self.kept = list(self.profile["scope"]) if self.profile else []
        self.targets = [str(target) for target in targets or () if isinstance(target, str)]
        self.proxy_run, self.broker, self.max_scope = proxy_run, broker, max_scope
        self.forbid = [kind for kind in forbid or () if isinstance(kind, str)]  # the policy's forbid_decide
        self.lock = threading.Lock()

    def canaries_reported(self, host, held=False, by=None):
        """The setting that lets a canary token on its way to HOST (a DNS lookup's name) pass, reported - canaries=report
        of the run, for HOST, or of its pentest profile where that applies to HOST (the pentest presets) -, else None.
        HELD: a ruleset, the mode or the administrator's policy chose to block (RunRules.canary_held): never loosened -
        but under --pentest-all (the profile's "all" for HOST) only the administrator's policy holds it (BY: who chose)."""
        if not host:
            return None
        host = str(host).lower().rstrip(".")
        if held and (by in ALL_KEEPS_RULESETS or not profile_everything(self.profile, host)):
            return None
        with contextlib.suppress(ValueError, TypeError, KeyError):
            key, value = decide_scope(self.decide, "canaries", host, profile=profile_active(self.profile, host)[0])
            return key if value == "report" else None
        return None

    def forget_allows(self):
        """Every kind the run allows without a question (--decide KIND=allow, or set so during the run) asks again: a
        switch to a stricter security mode (one that approves at most once, or a reset) took back what the run had
        opened, and these opened every push, every young package ... of their kind (review 2026-12-02 r1-3). The
        kinds that ask again."""
        with self.lock:
            taken = sorted(kind for kind, value in self.decide.items()
                           if value == "allow" and decide_split(kind)[0] not in GUARD_VALUES)
            # (the attack patterns open nothing a default holds: nothing is looked for by default - their allow, report
            # and ask let pass what a block or an exception held, and a switch to a stricter mode does not take that back)
            guards = sorted(kind for kind, value in self.decide.items()
                            if decide_split(kind)[0] in (*GUARD_VALUES, "test-actions")
                            and decide_split(kind)[0] not in ATTACK_CATEGORIES and decide_lax(decide_split(kind)[0], value))
            # (the pentest profile's loosening of the URL guard's kinds goes the same way; its attack patterns stay)
            profiled = sorted(kind for kind, value in (self.profile["decide"] if self.profile else {}).items()
                              if kind not in ATTACK_CATEGORIES and decide_lax(kind, value))
            everything = bool(self.profile and self.profile.get("all"))  # (--pentest-all goes the same way)
            if not taken and not guards and not profiled and not everything:
                return []
            changed = {**{k: v for k, v in self.decide.items() if k not in guards},
                       **{kind: "ask" for kind in taken}}
            profile = {**{k: v for k, v in self.profile.items() if k not in ("all", "logins")},
                       "decide": {kind: value for kind, value in self.profile["decide"].items()
                                  if kind not in profiled}} if profiled or everything else self.profile
            if self.proxy_run is not None and Path(self.proxy_run).is_dir():
                write_decisions(self.proxy_run, changed, profile)
            self.decide, self.profile = changed, profile
        return [*taken, *guards, *(PROFILE_KEY + kind for kind in profiled), *([PROFILE_KEY + "all"] if everything else [])]

    def control(self, request):
        """The op: {"action": "list"} gives {"decide"}; {"action": "set", "category", "value"} changes one and gives
        {"decide", "answered", "was"}. ValueError says why a request is none."""
        action = request.get("action", "list")
        if action == "list":
            return {"decide": dict(self.decide), **({"profile": self.profile} if self.profile else {})}
        if action != "set":
            raise ValueError("decide-kind: list or set")
        category, value = request.get("category"), request.get("value")
        # (default: the URL guard's kind back to what it does without a setting - its key is dropped)
        reset = value == "default" and decide_known(category) and decide_split(category)[0] in (*GUARD_VALUES,
                                                                                                 *DECIDE_LIMITS)
        if not decide_known(category) or not (reset or decide_value_ok(decide_split(category)[0], value)):
            raise ValueError(f"decide-kind: a category ({', '.join(DECIDE_CATEGORIES)}, or KIND@HOST with a DNS "
                             f"name in lower case) and a value ({', '.join(DECIDE_VALUES)}; the URL guard's kinds "
                             "and test-actions take their own: "
                             + "; ".join(k + ": " + ", ".join(v) for k, v in GUARD_VALUES.items())
                             + "; " + "; ".join(f"{k}: {v[0]} to {v[1]}" for k, v in DECIDE_LIMITS.items()) + ")")
        held = None if reset else decide_forbidden(self.forbid, category, value)
        if held:
            raise ValueError(f"the administrator's policy forbids loosening {held} (forbid_decide): {category}={value} "
                             "is not set")
        kind_ = decide_split(category)[0]
        # (an attack category's allow lifts something only where it holds one: a block or an exception)
        lifts = kind_ not in ATTACK_CATEGORIES or self.decide.get(category, ATTACK_OFF) != ATTACK_OFF
        if not reset and lifts and decide_lax(kind_, value) and SCOPES.index("run") > SCOPES.index(self.max_scope):
            raise ValueError("the administrator's policy approves at most once: an allow for the rest of the run is "
                             "not given (answer each question instead)")
        with self.lock:
            was = self.decide.get(category, GUARD_DEFAULTS.get(kind_, str(PROXY_CONNECTIONS) if kind_ in DECIDE_LIMITS
                                                               else "ask"))
            changed = {**self.decide, category: value}
            if kind_ in DECIDE_LIMITS and (reset or value == str(PROXY_CONNECTIONS)):
                changed.pop(category, None)  # (the runtime's own limit again)
            if kind_ in (*GUARD_VALUES, "test-actions") and (reset or value in (GUARD_DEFAULTS.get(kind_), "none")):
                # (the default again: the key is dropped - but a host's "none" is what ends the run's wider set for that
                # host (guard_scope), so it stays while the run has one)
                if not (value == "none" and category != kind_ and "test-actions" in changed):
                    changed.pop(category, None)
            if self.proxy_run is not None and Path(self.proxy_run).is_dir():
                write_decisions(self.proxy_run, changed, self.profile)
            self.decide = changed
        answered = 0
        yes = (value.startswith("allow") or value in ("report", "all")) and "+" not in value  # (+except= holds a rule back)
        if self.broker is not None and kind_ != "test-actions" and (yes or value in ("deny", "block")):
            decided, kind = dict(self.decide), kind_
            # (a question whose host a more specific decision holds is that one's: not answered by this one)
            answered = self.broker.answer_kind(category, "allow" if yes else "deny",
                                               held=lambda host: decide_scope(decided, kind, host)[0] == category)
        warned = None if reset else untrusted_warning(category, value, self.models)
        return {"decide": dict(self.decide), "was": was, "answered": answered, **({"warning": warned} if warned else {})}

    def profile_control(self, request):
        """The op pentest-profile: {"action": "list"} gives {"profile", "decide"}; "apply" ("profile": a profile, checked) puts
        a profile on the run - replacing the run's decisions for the kinds it sets -, "adjust" changes the applied profile's
        "scope", "rate" or "window" (those keys; None takes it away) and nothing else, "off" takes the profile off; "apply"
        takes the same three keys beside the profile as its overrides. "dry": only the plan. The answer: {"applied", "profile",
        "decide", "held" (what the administrator's policy or an approval scope below run holds back: {KIND: why}), "diff"}.
        ValueError says why a request is none."""
        action = request.get("action", "list")
        if action == "list":
            return {"profile": self.profile, "decide": dict(self.decide),
                    "derived": {"kept": list(self.kept), "targets": list(self.targets)}}
        if action not in ("apply", "adjust", "off"):
            raise ValueError("pentest-profile: list, apply, adjust or off")
        with self.lock:  # (read, planned and written as one: a decision set at the same moment is not lost)
            return self.profile_changed(request, action)

    def profile_changed(self, request, action):
        """profile_control's apply, adjust and off, under the lock."""
        if action == "off":
            new, adjust = None, False
        else:
            if action == "apply":
                if not isinstance(request.get("profile"), dict):
                    raise ValueError("pentest-profile apply: the profile to apply")
                base, adjust = profile_check(request["profile"]), False
            else:
                if self.profile is None:
                    raise ValueError("no pentest profile is applied to this run: name one to apply (approvals profile RUN NAME)")
                base, adjust = self.profile, True
            new = {**base}
            if "scope" in request:
                new["scope"] = scope_patterns(request["scope"])
            if "rate" in request:
                new["rate"] = request["rate"]
            if "window" in request:
                new["window"] = profile_window(request["window"])
            new = profile_check(new)
        plan = profile_plan(self.decide, self.profile, new, self.forbid, self.max_scope, adjust)
        if request.get("dry"):
            return {**plan, "applied": False}
        if self.proxy_run is not None and Path(self.proxy_run).is_dir():
            write_decisions(self.proxy_run, plan["decide"], plan["profile"])
        self.decide, self.profile = plan["decide"], plan["profile"]
        if self.profile and self.profile["scope"]:
            self.kept = list(self.profile["scope"])
        return {**plan, "applied": True}


def detached_root(fd):
    """The directory descriptor FD is the root of a tree of its own: '..' from it is itself (a detached clone,
    open_tree(OPEN_TREE_CLONE), as `sandbox-ai mcp attach --live` hands over the server's socket directory), so that
    nothing outside it can be reached through it. A host directory's descriptor leads to its parent: False."""
    try:
        here, parent = os.fstat(fd), os.stat("..", dir_fd=fd, follow_symlinks=False)
    except OSError:
        return False
    return (here.st_dev, here.st_ino) == (parent.st_dev, parent.st_ino) and stat.S_ISDIR(here.st_mode)


def mcp_control(request, relays, fds, forbid=(), mode=None):
    """The answer to an MCP request on the control socket (`sandbox-ai mcp attach|detach NAME START --live`):
    mcp-open {"name", "relay": gateway configuration} with the server's socket directory as the one descriptor in
    FDS (taken over), mcp-close {"name"}, mcp-list. RELAYS: the run's McpRelays. FORBID and MODE as for allow: a
    run whose policy forbids --mcp, or whose security mode refuses it, opens none."""
    op = request.get("op")
    if relays is None:
        raise ValueError("this sandbox relays no MCP servers (an MCP server's own sandbox, or an older version)")
    if op == "mcp-list":
        return {"ok": True, "servers": relays.names(), "live": relays.live}
    name = request.get("name")
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", name):
        raise ValueError("an MCP server's name: 1-32 letters, digits, '_' or '-'")
    if op == "mcp-close":
        return {"ok": True, "closed": relays.detach(name), "servers": relays.names()}
    # mcp-switch (`sandbox-ai mcp change`): the start's limits or folders of the server, as its options name them.
    options = ["--mcp", *[o for o in ("--mcp-limits", "--mcp-mount") if o in (request.get("options") or [])]] \
        if op == "mcp-switch" else ["--mcp"]
    for option in options:
        if option in forbid:
            raise ValueError(f"{option} is not allowed by the administrator's policy")
        if option in ((mode or {}).get("refuses") or []):
            raise ValueError(f"{option} widens the security mode {(mode or {}).get('name')} of this run")
    if len(fds) != 1:
        raise ValueError(f"{op} takes the server's socket directory as one descriptor")
    info = os.fstat(fds[0])
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"{op}: the descriptor is no directory")
    if not detached_root(fds[0]):
        raise ValueError(f"{op}: the descriptor is no detached copy of the server's socket directory (its '..' "
                         "leads out of it); nothing outside that folder is taken (sandbox-ai 0.1.76 or later)")
    if op == "mcp-switch":
        fd = fds.pop()  # taken over: the relay's from now on (or closed by switch() when it refuses)
        return {"ok": True, "switched": relays.switch(name, fd), "servers": relays.names()}
    config = request.get("relay")
    if not isinstance(config, dict) or config.get("server") != name or not isinstance(config.get("rules", []), list):
        raise ValueError("mcp-open: the relay's configuration is {\"server\": NAME, \"rules\": [...]}")
    Ruleset(config.get("rules", []))  # checked before anything is opened
    fd = fds.pop()  # taken over: closed with the relay (or by attach() when it refuses)
    # "network": the server reaches the network from a container of its own; the run's kill switch holds for it here.
    opened = relays.attach(name, {"server": name, "rules": config.get("rules", []),
                                  **({"network": True} if config.get("network") is True else {})}, fd)
    return {"ok": True, "opened": opened, "already": not opened, "socket": str(relays.run_dir / name / "server.sock"),
            "servers": relays.names()}


# A component the human adds to the running sandbox (`sandbox-ai browser start`, browser_live.py; `service add`): its
# container is started by the human's command on the host, as a start's launcher starts it, in the same pod. The
# supervisor's part is what only it knows or may decide: the administrator's policy and the run's security mode (as
# for net allow), whether a port the component takes is in use in the sandbox already (a program of the agent may
# listen there: a start has none yet), the run's CA for the component's trust store (share_browser_ca), and whether
# its ready port answers ("ready", one look per request: the socket keeps serving the kill switch meanwhile).
COMPONENT_OPTIONS = {"browser": "--browser", "service": "--service"}


def component_control(request, forbid=(), mode=None, directory=None, opened=None, log=None):
    """The answer to op "component": {"action": "add", "component", "ports": [PORT], "ca": bool} (checked; the CA
    shared when asked and there; with "tor_browser": {"socks_port"} - Tor Browser, `browser start NAME torbrowser` -
    the connection log's record of it, LOG(record), as a start's proxy writes it), {"action": "ready", "port"},
    {"action": "remove", "component"}."""
    opened = opened or port_open
    action, component = request.get("action"), request.get("component")
    if component not in COMPONENT_OPTIONS:
        raise ValueError(f"a component is one of {', '.join(COMPONENT_OPTIONS)}")
    option = COMPONENT_OPTIONS[component]

    def port(value):
        if not isinstance(value, int) or isinstance(value, bool) or not 0 < value < 65536:
            raise ValueError("a port: 1-65535")
        return value
    if action == "ready":
        return {"ok": True, "ready": bool(opened(port(request.get("port")), 0.5))}
    if action == "remove":
        print(f"agent-sandbox: {component} removed by the human while the sandbox runs", file=sys.stderr)
        return {"ok": True}
    if action != "add":
        raise ValueError("a component's action is add, ready or remove")
    if option in forbid:
        safeguard_event("policy", f"sandbox-ai {component} start", f"{option} is not allowed by the administrator's "
                        "policy", option=option)
        raise ValueError(f"{option} is not allowed by the administrator's policy")
    if mode and option in (mode.get("refuses") or []):
        raise ValueError(f"{option} widens the security mode {mode.get('name')} of this run")
    tor_browser = request.get("tor_browser")
    if tor_browser is not None:
        if component != "browser" or not isinstance(tor_browser, dict):
            raise ValueError("tor_browser goes with the browser: {\"socks_port\": PORT}")
        tor_browser = port(tor_browser.get("socks_port"))
    ports = request.get("ports") or []
    if not isinstance(ports, list) or len(ports) > 64:
        raise ValueError("ports: a list of at most 64")
    taken = [port(value) for value in ports if opened(port(value), 0.5)]
    if taken:
        raise ValueError(f"port {', '.join(map(str, taken))} of the sandbox is in use already (a program of the agent "
                         f"listens there); the {component} needs it: end that program, or restart the sandbox with "
                         f"{option}")
    ca = share_browser_ca(directory or CONTROL_DIR) if request.get("ca") is True else False
    print(f"agent-sandbox: {component} added by the human while the sandbox runs", file=sys.stderr)
    if tor_browser is not None and log is not None:  # (as the proxy's at a start: log_tor_browser)
        with contextlib.suppress(OSError):
            log({**tor_browser_record(tor_browser), "added": True})
    return {"ok": True, "ca": ca}


def control_peer_refused(connection, sandboxed=None):
    """Why the peer of CONNECTION on the control socket is refused, or None. Only the human reaches the socket (the
    run's directory on the host, never mounted for the agent): its `sandbox-ai net`, `mcp --live` and `workspace`
    run outside the sandbox's PID namespace, where SO_PEERCRED reports pid 0. A peer whose pid shows in this
    namespace is a process of the sandbox (one that got hold of the socket somehow): refused. The supervisor itself
    (its own pid) is no such peer; no other process inside connects to this socket. SANDBOXED: this supervisor is the
    first process of the sandbox's PID namespace (PID 1, as inner_bootstrap is); elsewhere (tests, a probe) every
    pid shows and nothing is refused."""
    if not (os.getpid() == 1 if sandboxed is None else sandboxed):
        return None
    try:
        pid, _, _ = Attribution.peer(connection)
    except (OSError, struct.error):
        return "the peer of this connection cannot be told"
    if pid in (0, os.getpid()):
        return None
    return f"process {pid} of the sandbox may not use the control socket"


def exec_token(path):
    """The token of the run's directory (EXEC_TOKEN, see VM_CONTROL_DIR), or None when there is none."""
    if path is None:
        return None
    try:
        token = Path(path).read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return token if re.fullmatch(r"[0-9a-f]{32,128}", token) else None


# (control_client, the client of macOS's `podman exec` for the host's commands, is in part 0: it runs from it alone.)


# --- one OAuth login callback, relayed from the human's browser (sandbox-ai's oauth_relay.py) ----------------------
#
# An agent's browser login (claude, codex with SANDBOX_AI_LOGIN_CALLBACK=1, an MCP server's OAuth) sends the browser back
# to a server of the agent on the sandbox's own loopback (redirect_uri=http://127.0.0.1:PORT/PATH), which no browser
# outside the sandbox reaches. When the human allows opening such a URL (approvals, browser question), sandbox-ai's
# one-shot catcher on the machine of the browser takes exactly one request to that port and path and hands it to the
# host's sandbox-ai, which checks it against the question and sends it here (control op "oauth-callback"; only the
# human reaches the control socket). The supervisor sends it to 127.0.0.1:PORT (or [::1]:PORT) in the sandbox - only
# loopback, only that port - follows the agent's redirects to its own port and path there (Codex: /auth/callback
# answers 302 to /success, where its login ends), and returns the agent's answer page. Nothing else is reachable.

OAUTH_METHODS = ("GET", "POST")
# Where the agent's server is: the callback's address; for "localhost" ::1, then 127.0.0.1 (as a browser tries them:
# a Node server listening on "localhost" may have only one of them).
OAUTH_ADDRESSES = {"127.0.0.1": ("127.0.0.1",), "::1": ("::1",), "localhost": ("::1", "127.0.0.1")}
OAUTH_TARGET = LazyRegex(r"/[!-~]{0,8191}")
OAUTH_HOST = LazyRegex(r"(?:127\.0\.0\.1|localhost|\[::1\]):[0-9]{1,5}")
# What of the browser's request goes in: never its cookies (a browser sends 127.0.0.1's cookies to every port) nor its
# authorization, origin or referrer.
OAUTH_HEADERS = ("accept", "accept-language", "content-type", "user-agent")
OAUTH_BODY_LIMIT = 1 << 20
OAUTH_RESPONSE_LIMIT = 1 << 20
OAUTH_SECONDS = 30
OAUTH_REDIRECTS = 3
# Who takes the callback (security review SAI-26). The supervisor reaches the agent's server by its port, and every
# process of the sandbox may listen on a port of its loopback: one that binds [::1]:PORT beside the agent's
# 127.0.0.1:PORT, or takes the port when the agent's server has ended, would be handed the login's code. So the
# supervisor looks who listens before it connects (oauth_listeners: the listening sockets of that port and the
# processes that hold them): two listening sockets of different processes - the callback goes to neither; and the
# host names the socket it saw listening when the human allowed the login (control op "oauth-listener",
# oauth_relay.start) - another one at the callback's time, and the callback is not delivered. The process that takes
# it is in the answer (the host's record of the callback). Not solved by this: a process that listens BEFORE the
# agent does and asks for the login itself - the agent and its commands are one user (docs/reviews/
# security-review-fixes-A.md).
OAUTH_LISTENER_ADDRESSES = ("127.0.0.1", "::1", "0.0.0.0", "::")


_oauth_who = None


def oauth_who():
    """The Attribution the callback's listener is looked up with, made once (each registers with the memory guard)."""
    global _oauth_who
    if _oauth_who is None:
        _oauth_who = Attribution()
    return _oauth_who


def oauth_listeners(port, who=None):
    """The listening TCP sockets of PORT on the sandbox's loopback (or on every address) with the process that holds
    each, as far as it shows here: [{"address", "inode", "pid", "start", "comm", "exe"}] (pid None: a process of
    another PID namespace - a service's or the browser's container, which share the network)."""
    who = who or oauth_who()
    sockets = [entry for entry in who.sockets()
               if entry["protocol"] == "tcp" and entry["state"] == "LISTEN" and entry["local"][1] == port
               and entry["local"][0] in OAUTH_LISTENER_ADDRESSES]
    if not sockets:
        return []
    owners = who.scan()
    found = []
    for entry in sockets:
        pid = (owners.get(entry["inode"]) or (None, None))[0]
        info = who.process(pid) if pid else None
        found.append({"address": entry["local"][0], "inode": entry["inode"], "pid": pid if info else None,
                      **({key: info[key] for key in ("start", "comm", "exe") if key in info} if info else {})})
    return found


def oauth_listener_refusal(listeners, pinned=None):
    """Why the callback is not delivered to LISTENERS (oauth_listeners), or None. PINNED: {"inode": N} of the socket
    that listened when the human allowed the login, as the host kept it."""
    def named(entry):
        return (f"{printable_text(str(entry.get('comm') or 'a process'), 64)} (pid {entry['pid']})" if entry.get("pid")
                else "a process outside the sandbox's own (a service's or the browser's container)")
    holders = {(entry["pid"], entry.get("start")) if entry.get("pid") else ("?", entry["inode"]) for entry in listeners}
    if len(holders) > 1:
        return ("more than one process listens on the callback's port in the sandbox ("
                + ", ".join(sorted({named(entry) for entry in listeners})) + "): the login's answer is handed to "
                "neither. End the one that is not the agent's login, then sign in again")
    if isinstance(pinned, dict) and listeners and isinstance(pinned.get("inode"), int) and \
            not isinstance(pinned.get("inode"), bool) and \
            all(entry["inode"] != pinned["inode"] for entry in listeners):
        return ("another socket listens on the callback's port than when you allowed the login (then: "
                f"{printable_text(str(pinned.get('comm') or 'a process'), 64)}; now: {named(listeners[0])}): the "
                "login's answer is not handed to it. Start the login again")
    return None


def oauth_listeners_changed(before, now, pinned=None):
    """Why the listening sockets NOW (oauth_listeners, looked at again once connected) are not those BEFORE the connection
    was made, or None: another socket, or another set of them, is not what the callback was meant for. PINNED: as
    oauth_listener_refusal takes it."""
    if {entry["inode"] for entry in before} != {entry["inode"] for entry in now}:
        return ("the sockets listening on the callback's port changed while the supervisor connected (another process "
                "took the port): the login's answer is not handed over. Start the login again")
    return oauth_listener_refusal(now, pinned)


def oauth_request(request):
    """The validated fields of an "oauth-callback" REQUEST: (address, port, method, target, host, headers, body)."""
    port = request.get("port")
    if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
        raise ValueError("port: 1-65535")
    address = request.get("address", "127.0.0.1")
    if address not in OAUTH_ADDRESSES:
        raise ValueError("only the sandbox's loopback (127.0.0.1, ::1 or localhost) is reached")
    method = request.get("method")
    if method not in OAUTH_METHODS:
        raise ValueError(f"method: {' or '.join(OAUTH_METHODS)}")
    target = request.get("target")
    if not isinstance(target, str) or not OAUTH_TARGET.fullmatch(target):
        raise ValueError("target: a path (and query) of printable ASCII")
    host = request.get("host")
    if not isinstance(host, str) or not OAUTH_HOST.fullmatch(host) or int(host.rsplit(":", 1)[1]) != port:
        raise ValueError("host: 127.0.0.1, localhost or [::1] with the port")
    headers = request.get("headers") or {}
    if not isinstance(headers, dict):
        raise ValueError("headers: an object")
    kept = {}
    for name, value in headers.items():
        if isinstance(name, str) and name.lower() in OAUTH_HEADERS and isinstance(value, str) and \
                re.fullmatch(r"[ -~]{0,1000}", value):
            kept[name.lower()] = value
    try:
        body = base64.b64decode(request.get("body") or "", validate=True)
    except (binascii.Error, TypeError, ValueError):
        raise ValueError("body: base64") from None
    if len(body) > OAUTH_BODY_LIMIT:
        raise ValueError("body: too long")
    if body and method != "POST":
        raise ValueError("only a POST has a body")
    return address, port, method, target, host, kept, body


def oauth_same_server(location, target, port):
    """The path (and query) LOCATION (a redirect's) leads to when it stays on the agent's own server - relative, or
    http://127.0.0.1|localhost|[::1]:PORT - else None."""
    if not isinstance(location, str) or not re.fullmatch(r"[!-~]{1,8192}", location):
        return None
    joined = urllib.parse.urljoin(f"http://127.0.0.1:{port}{target}", location)
    parts = urllib.parse.urlsplit(joined)
    try:
        same = parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost", "::1") and parts.port == port
    except ValueError:
        return None
    if not same or parts.username or parts.password:
        return None
    return (parts.path or "/") + (f"?{parts.query}" if parts.query else "")


def oauth_callback(request, connection_class=None, listeners=None):
    """Control op "oauth-callback": the one relayed request sent to the agent's server on the sandbox's loopback;
    {"status", "content_type", "body" (base64), "location" (a redirect elsewhere, not followed), "followed"}."""
    import http.client
    address, port, method, target, host, headers, body = oauth_request(request)
    connection_class = connection_class or http.client.HTTPConnection
    look = listeners or oauth_listeners
    listeners = look(port)
    refusal = oauth_listener_refusal(listeners, request.get("listener"))
    if refusal:
        raise ValueError(refusal)
    followed = []
    for hop in range(OAUTH_REDIRECTS + 1):
        connection = None
        try:
            for candidate in OAUTH_ADDRESSES[address]:
                connection = connection_class(candidate, port, timeout=OAUTH_SECONDS)
                try:
                    connection.connect()
                    # Looked at again, now that it is connected and before anything is sent: a process that took the
                    # port between the first look and the connection is not the socket that was looked at (R5, the
                    # user's security check 2026-12-13) - and one that takes it after is not the one connected to.
                    changed = oauth_listeners_changed(listeners, look(port), request.get("listener"))
                    if changed:
                        raise ValueError(changed)
                    break
                except OSError as exc:  # nothing there (or no such loopback): the next address, if any
                    connection.close()
                    nothing = isinstance(exc, ConnectionRefusedError) or \
                        exc.errno in (errno.EADDRNOTAVAIL, errno.EAFNOSUPPORT, errno.ENETUNREACH)
                    if candidate == OAUTH_ADDRESSES[address][-1] or not nothing:
                        raise
            connection.putrequest(method, target, skip_host=True, skip_accept_encoding=True)
            connection.putheader("Host", host)
            for name, value in headers.items():
                connection.putheader(name, value)
            if method == "POST":
                connection.putheader("Content-Length", str(len(body)))
            connection.putheader("Connection", "close")
            connection.endheaders(body if method == "POST" else None)
            response = connection.getresponse()
            data = response.read(OAUTH_RESPONSE_LIMIT + 1)
            status, kind = response.status, response.getheader("Content-Type") or ""
            location = response.getheader("Location")
        except (OSError, http.client.HTTPException) as exc:
            raise ValueError(f"the agent's server on {host} did not answer ({exc.__class__.__name__}: "
                             f"{printable_text(str(exc), 200)})") from None
        finally:
            if connection is not None:
                connection.close()
        if len(data) > OAUTH_RESPONSE_LIMIT:
            raise ValueError("the agent's answer is too long")
        nxt = oauth_same_server(location, target, port) if status in (301, 302, 303, 307, 308) else None
        if nxt is None or hop == OAUTH_REDIRECTS:
            break
        followed.append(printable_text(nxt.split("?", 1)[0], 300))
        method, target, body, headers = "GET", nxt, b"", {k: v for k, v in headers.items() if k != "content-type"}
    return {"status": int(status), "content_type": printable_text(kind, 200),
            "body": base64.b64encode(data).decode("ascii"),
            **({"location": printable_text(location, 2000)} if status in (301, 302, 303, 307, 308) and location
               else {}), "followed": followed,
            # Who took it, for the host's record of the callback.
            **({"listener": {key: listeners[0][key] for key in ("pid", "comm", "exe") if listeners[0].get(key)}}
               if listeners else {})}


def oauth_answer(connection, request):
    """Answer an "oauth-callback" REQUEST on CONNECTION (its own copy, closed here) in a thread of its own: the agent
    may take seconds (Codex exchanges the code first), and the control socket keeps serving meanwhile."""
    try:
        answer = {"ok": True, **oauth_callback(request)}
    except Exception as exc:  # noqa: BLE001 - one request's failure is its answer
        answer = {"ok": False, "error": str(exc)[:500] or type(exc).__name__}
    try:
        connection.settimeout(10)
        connection.sendall((json.dumps(answer) + "\n").encode())
    except OSError:
        pass
    finally:
        with contextlib.suppress(OSError):
            connection.close()


def control_server(path, network, stop=None, forbid=(), mode=None, taint=None, relays=None, sandboxed=None,
                   rules=None, token_file=None, broker=None, listening=None, cuts_ready=None, run_mode=None,
                   proxy_run=None, decisions=None):
    """Serve `sandbox-ai net` requests (allow, revoke, show, untaint, resume-writes; watch: a workspace added during
    the run, for the file log) and `sandbox-ai mcp ... --live` requests (MCP_OPS, see mcp_control; RELAYS: the run's McpRelays)
    on the Unix socket PATH until STOP is set.
    FORBID: the options the administrator's policy forbids, MODE: the run's strict security mode (or None); a
    run-time change must not do what they would. Checked here, not only by `sandbox-ai net`: a request written by
    hand reaches this socket too. TAINT: the run's taint, shown and taken back (untaint) here: only the human
    reaches this socket, and a peer inside the sandbox is refused (control_peer_refused; SANDBOXED as there).
    Descriptors a request carries are taken with close-on-exec, and closed unless taken over. Whatever fails for one
    request (a thread that cannot be started at the sandbox's pids limit, say) refuses that one; the socket keeps
    serving. RULES: the run's RunRules (op "rules": show them, or reload them with the human's rulesets read anew).
    TOKEN_FILE (macOS, see VM_CONTROL_DIR): a peer control_peer_refused refuses is heard when its request carries
    that file's token ("exec_token") and no descriptors. BROKER: the run's ApprovalBroker (op "decide": its remembered
    decisions listed, set or forgotten; see ApprovalBroker.control). LISTENING (an Event) is set once the socket
    listens (or could not); a "cut" waits for CUTS_READY (an Event, at most CUT_START_SECONDS): the cuts asked for
    while the run started are set first (starting_cuts), so a later one is never undone by an earlier one.
    RUN_MODE: the run's RunMode (op "mode": `sandbox-ai mode` shows the security mode or changes it during the run;
    it changes MODE, the same dict, in place). PROXY_RUN (default PROXY_RUN): the proxy's directory, where op
    "resume-writes" lifts the pause of the run's checked writes (PrivacyThrottle) and "show" reads it. DECISIONS: the
    run's RunDecisions (op "decide-kind": the decisions per kind of question, listed or changed)."""
    proxy_run = Path(proxy_run) if proxy_run is not None else PROXY_RUN
    try:
        listener = listen_unix(path)
    finally:
        if listening is not None:
            listening.set()
    listener.settimeout(0.5)
    while stop is None or not stop.is_set():
        try:
            connection, _ = listener.accept()
        except socket.timeout:
            continue
        except OSError as exc:
            if accept_transient(exc):
                continue
            break
        fds = []
        with connection:
            try:
                connection.settimeout(10)
                refused = control_peer_refused(connection, sandboxed)
                token = exec_token(token_file) if refused else None
                if refused and token is None:
                    raise PermissionError(refused)
                data = b""
                while not data.endswith(b"\n") and len(data) < CONTROL_LIMIT:
                    chunk, received, _, _ = socket.recv_fds(connection, 4096, CONTROL_FDS,
                                                            getattr(socket, "MSG_CMSG_CLOEXEC", 0))
                    fds += received
                    if not chunk:
                        break
                    data += chunk
                request = json.loads(data)
                if refused:  # heard only as the host's request through podman exec (macOS)
                    given = request.pop("exec_token", None) if isinstance(request, dict) else None
                    if fds or not isinstance(given, str) or not secrets.compare_digest(given.encode(), token.encode()):
                        raise PermissionError(refused)
                if request.get("op") in MCP_OPS:
                    answer = mcp_control(request, relays, fds, forbid, mode)
                    with contextlib.suppress(OSError):
                        connection.sendall((json.dumps(answer) + "\n").encode())
                    continue
                if request.get("op") == "wildcards":
                    answer = {"ok": True, "wildcards": change_wildcards(request, forbid, mode)}
                    with contextlib.suppress(OSError):
                        connection.sendall((json.dumps(answer) + "\n").encode())
                    continue
                if request.get("op") == "api-keys":
                    # `sandbox-ai net allow|revoke --api-key`: as the start option, within the policy and the mode.
                    if "--api-key" in forbid:
                        safeguard_event("policy", "sandbox-ai net allow --api-key",
                                        "--api-key is not allowed by the administrator's policy", option="--api-key")
                        raise ValueError("--api-key is not allowed by the administrator's policy")
                    if request.get("api_keys") and mode and "--api-key" in (mode.get("refuses") or []):
                        raise ValueError(f"--api-key widens the security mode {mode.get('name')} of this run")
                    answer = {"ok": True, "api_keys": give_api_keys(request.get("api_keys"))}
                    with contextlib.suppress(OSError):
                        connection.sendall((json.dumps(answer) + "\n").encode())
                    continue
                if request.get("op") == "git-logins":
                    # `sandbox-ai git-logins give|revoke` (net allow|revoke --git-token-*): the logins for the proxy,
                    # within the policy (an option the administrator forbids is not done by a request written by
                    # hand either: the kinds the request names, and every kind when all three are forbidden).
                    kinds = ("--git-token-env", "--git-token-file", "--git-token-secret")
                    named = [o for o in request.get("options") or [] if o in kinds] \
                        if isinstance(request.get("options"), list) else []
                    refused = [o for o in named if o in forbid] or ([kinds[0]] if all(o in forbid for o in kinds)
                                                                    else [])
                    if request.get("git_logins") and refused:
                        safeguard_event("policy", f"sandbox-ai net allow {refused[0]}",
                                        f"{refused[0]} is not allowed by the administrator's policy", option=refused[0])
                        raise ValueError(f"{refused[0]} is not allowed by the administrator's policy")
                    widened = [o for o in (named or kinds) if mode and o in (mode.get("refuses") or [])]
                    if request.get("git_logins") and widened and (named or len(widened) == len(kinds)):
                        raise ValueError(f"{widened[0]} widens the security mode {mode.get('name')} of this run")
                    answer = {"ok": True, "git_logins": give_git_logins(request.get("git_logins"))}
                    with contextlib.suppress(OSError):
                        connection.sendall((json.dumps(answer) + "\n").encode())
                    continue
                if request.get("op") == "secret-env":
                    # `sandbox-ai secrets give RUN NAME --env`: the value of a secret for the sandbox's new shells, as
                    # the start option --secret-env, within the policy and the mode; known to every redaction list
                    # here (LIVE_SECRETS) before the host writes it where new shells read it. Never in an answer, an
                    # error or a log.
                    if "--secret-env" in forbid:
                        safeguard_event("policy", "sandbox-ai secrets give --env",
                                        "--secret-env is not allowed by the administrator's policy",
                                        option="--secret-env")
                        raise ValueError("--secret-env is not allowed by the administrator's policy")
                    if mode and "--secret-env" in (mode.get("refuses") or []):
                        raise ValueError(f"--secret-env widens the security mode {mode.get('name')} of this run")
                    values = request.get("values")
                    if not isinstance(values, list) or not 0 < len(values) <= LIVE_SECRET_LIMIT or \
                            not all(isinstance(v, str) and 0 < len(v) <= LIVE_SECRET_SIZE for v in values):
                        raise ValueError(f"secret-env: a list of 1 to {LIVE_SECRET_LIMIT} values")
                    answer = {"ok": True, "new": LIVE_SECRETS.add(values)}
                    with contextlib.suppress(OSError):
                        connection.sendall((json.dumps(answer) + "\n").encode())
                    continue
                if request.get("op") == "secret-values":
                    # A secret the human gave into the running sandbox (a Git login with --in-sandbox): registered
                    # with the proxy's secret guard, which reports or holds it on its way to another host.
                    answer = {"ok": True, "values": give_secret_values(request.get("values"))}
                    with contextlib.suppress(OSError):
                        connection.sendall((json.dumps(answer) + "\n").encode())
                    continue
                if request.get("op") == "spend":
                    # `sandbox-ai spend raise` (only takes the human: a peer inside the sandbox is refused above),
                    # and the launcher's count of what other runs spent of a shared budget.
                    answer = {"ok": True, **give_spend(request)}
                    with contextlib.suppress(OSError):
                        connection.sendall((json.dumps(answer) + "\n").encode())
                    continue
                if request.get("op") == "rules":
                    if rules is None:
                        raise ValueError("this sandbox keeps no rules to show or reload")
                    answer = {"ok": True, **(rules.reload(request.get("rules"), request.get("pinned"))
                                             if request.get("action") == "reload"
                                             else rules.shown())}
                    with contextlib.suppress(OSError):
                        connection.sendall((json.dumps(answer) + "\n").encode())
                    continue
                if request.get("op") == "oauth-listener":  # who listens on a login's callback port now
                    port = request.get("port")
                    if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
                        raise ValueError("port: 1-65535")
                    answer = {"ok": True, "listeners": oauth_listeners(port)}
                    with contextlib.suppress(OSError):
                        connection.sendall((json.dumps(answer) + "\n").encode())
                    continue
                if request.get("op") == "oauth-callback":
                    oauth_request(request)  # refused at once when it is not one
                    handed = connection.dup()
                    try:
                        threading.Thread(target=oauth_answer, args=(handed, request), daemon=True).start()
                    except BaseException:
                        handed.close()
                        raise
                    continue
                if request.get("op") == "resume-writes":
                    # `sandbox-ai net resume-writes`: only takes back a pause the proxy set (it widens nothing the
                    # options, the mode or the policy hold), so neither holds it back.
                    answer = {"ok": True, **resume_writes(proxy_run)}
                    with contextlib.suppress(OSError):
                        connection.sendall((json.dumps(answer) + "\n").encode())
                    continue
                if request.get("op") == "peek":
                    # `sandbox-ai net peek`: whose HTTPS and HTTP the proxy reads the name of before it asks (shown
                    # without a part; a strict mode holds neither: on lets nothing through that is not asked about).
                    changed = network.set_peek(request.get("part"), request.get("on") is True) \
                        if request.get("part") is not None else False
                    answer = {"ok": True, "changed": changed, "peek": network.shown().get("peek")}
                    with contextlib.suppress(OSError):
                        connection.sendall((json.dumps(answer) + "\n").encode())
                    continue
                if request.get("op") == "decide-kind":
                    if decisions is None:
                        raise ValueError("this sandbox keeps no decisions per kind (started without the connection "
                                         "proxy)")
                    answer = {"ok": True, **decisions.control(request)}
                    with contextlib.suppress(OSError):
                        connection.sendall((json.dumps(answer) + "\n").encode())
                    continue
                if request.get("op") == "pentest-profile":
                    if decisions is None:
                        raise ValueError("this sandbox keeps no decisions per kind (started without the connection "
                                         "proxy)")
                    answer = {"ok": True, **decisions.profile_control(request)}
                    with contextlib.suppress(OSError):
                        connection.sendall((json.dumps(answer) + "\n").encode())
                    continue
                if request.get("op") == "decide":
                    if broker is None:
                        raise ValueError("this sandbox asks nothing (started with --ask off or without the connection "
                                         "proxy), so it remembers no decision")
                    answer = {"ok": True, **broker.control(request)}
                    with contextlib.suppress(OSError):
                        connection.sendall((json.dumps(answer) + "\n").encode())
                    continue
                if request.get("op") == "mode":
                    if run_mode is None:
                        raise ValueError("this sandbox cannot change its security mode while it runs: restart it "
                                         "with --mode")
                    answer = {"ok": True, **run_mode.switch(request)}
                    with contextlib.suppress(OSError):
                        connection.sendall((json.dumps(answer) + "\n").encode())
                    continue
                if request.get("op") == "component":
                    answer = component_control(request, forbid, mode,
                                               log=taint.append if taint is not None else None)
                    with contextlib.suppress(OSError):
                        connection.sendall((json.dumps(answer) + "\n").encode())
                    continue
                if request.get("op") == "watch":
                    answer = {"ok": True, "watched": watch_added_workspace(request.get("path"))}
                    with contextlib.suppress(OSError):
                        connection.sendall((json.dumps(answer) + "\n").encode())
                    continue
                if request.get("op") == "cut":
                    # `sandbox-ai net cut`: the kill switch. It only takes away, so neither the policy nor the security
                    # mode holds it back.
                    # (cut, not mode: MODE is the run's security mode, which every later request is held to)
                    cut = request.get("mode")
                    if cut is not None and (not isinstance(cut, str) or cut not in (*CUT_MODES, "off")):
                        raise ValueError(f"the kill switch's modes: {', '.join(CUT_MODES)} or off")
                    if cuts_ready is not None:
                        cuts_ready.wait(CUT_START_SECONDS)
                    answer = {"ok": True, **network.set_cut(cut, request.get("by", "self"),
                                                            clear=request.get("clear") is True)}
                    with contextlib.suppress(OSError):
                        connection.sendall((json.dumps(answer) + "\n").encode())
                    continue
                if request.get("op") == "allow":
                    for field, option in NET_OPTIONS:
                        if request.get(field) and (option in forbid or field == "dns" and "--nameserver" in forbid
                                                   or (field == "nets" and "--egress-all-allow" in forbid
                                                                        and any(ipaddress.ip_network(n, strict=False).prefixlen == 0
                                                                                for n in request[field]))):
                            safeguard_event("policy", f"sandbox-ai net allow {option}",
                                            f"{option} is not allowed by the administrator's policy", option=option)
                            raise ValueError(f"{option} is not allowed by the administrator's policy")
                refused = mode_refusal(mode, request, [entry["host"] for entry in added_api_keys()]
                                       if request.get("api_key_hosts") else ())
                if refused:
                    asked = [option for field, option in NET_OPTIONS if request.get(field)]
                    safeguard_event("mode", f"sandbox-ai net allow {' '.join(asked)}", refused,
                                    mode=(mode or {}).get("name"), option=" ".join(asked))
                    raise ValueError(refused)
                if request.get("op") == "untaint":
                    if taint is None:
                        raise ValueError("this sandbox keeps no taint")
                    answer = {"ok": True, "was": taint.reset(), "taint": taint.shown()}
                else:
                    changed = network.shown() if request.get("op") == "show" else network.change(request)
                    if request.get("op") == "revoke" and broker is not None:
                        broker.revoked()  # what the revoke closed is asked again, no longer remembered as allowed
                    answer = {"ok": True, **changed,
                              # (what a stricter mode leaves of the start's own: the session's MCP servers go by it)
                              **({"mode_base": network.narrowed()} if request.get("op") == "show"
                                 and network.narrowed() is not None else {}),
                              # the start's own allowances as the mode leaves them now (--allow-net, --allow-tcp, the
                              # released names' addresses): the session's MCP servers follow the agent's rules, the
                              # start's as well as what was allowed during the run (user 2026-12-21)
                              **({"start_allow": {"all": started.get("all") is True,
                                                  "nets": [str(n) for n in started.get("nets") or []],
                                                  "https": [str(n) for n in started.get("https") or []],
                                                  "tcp": [[str(a), int(p)] for a, p in started.get("tcp") or []],
                                                  # (this host itself: only a pair named reaches it, launcher.host_hidden)
                                                  **({"hidden": [str(h) for h in started["hidden"]]}
                                                     if isinstance(started.get("hidden"), list) else {})}}
                                 if request.get("op") == "show" and isinstance(
                                     started := getattr(network, "base", None), dict) else {}),
                              **({"taint": taint.shown()} if taint is not None and request.get("op") == "show" else {}),
                              # the names that follow their addresses ("NAME -> addresses, followed"; NameFollow)
                              **({"follow": network.follow.shown()}
                                 if getattr(network, "follow", None) is not None else {}),
                              **({"privacy_pause": privacy_pause_state(proxy_run)}
                                 if request.get("op") == "show" and privacy_pause_state(proxy_run) else {}),
                              # the decisions per kind that pass or refuse without a question (--decide)
                              **({"decide": {k: v for k, v in decisions.decide.items() if v != "ask"}}
                                 if request.get("op") == "show" and decisions is not None
                                 and any(v != "ask" for v in decisions.decide.values()) else {})}
            except Exception as exc:  # noqa: BLE001 - one request's failure never ends the control socket
                answer = {"ok": False, "error": str(exc)[:500] or type(exc).__name__}
            finally:
                for fd in fds:  # not taken over
                    with contextlib.suppress(OSError):
                        os.close(fd)
            with contextlib.suppress(OSError):
                connection.sendall((json.dumps(answer) + "\n").encode())
    listener.close()
