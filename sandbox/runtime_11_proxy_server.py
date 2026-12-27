# Part 11 of 15 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of runtime.py.
class ProxyServer(ProxyServerExchange):
    """Connections of one sandbox run; one thread per connection, PROXY_CONNECTIONS at most."""
    traffic = None  # the LLM traffic log (LlmTraffic), when the run keeps one (proxy_main)
    spend = None  # the run's spending and budgets (SpendMeter), when the launcher gave the proxy its prices
    packages = None  # the package guard (PackageGuard), when the launcher's proxy.json has "packages"
    secret_guard = None  # the secret guard (SecretGuard), when the launcher's proxy.json has "secrets"
    dns_lists = None  # the DNS blocklists (DnsBlocklists), when the launcher's proxy.json has "dns_lists"
    exfil_list = relay_list = None  # the URL guard's lists (GuardList), made in __init__ from proxy.json "url_guard"
    kind_list = None  # what hosts are (GuardList of host_kinds.json: a label in the log, no verdict reads it)
    probe = None  # dial first (SynProbe), when the firewall has the chain "probe" (proxy.json "dial_first")
    connectors = None  # claude.ai's connectors switch (ClaudeConnectors), proxy.json "claude_connectors"

    def __init__(self, config, log_fd, checker=None, run_dir=PROXY_RUN, destination=original_destination,
                 upstream=None, asker=None, who=None, connect=None, package_lists=None, dns_lists=None):
        import ssl
        self.config, self.log_fd, self.checker, self.run_dir = config, log_fd, checker, run_dir
        if "redact_activity" in config:  # (the launcher always says it: defaults redact_activity, --redact-activity)
            set_activity_redaction(config["redact_activity"])
        self.text_checker = None  # the publish check's TextChecker (proxy_main sets it when the privacy check is on)
        # CONNECT ((address, port), timeout) -> socket: how the proxy reaches a destination (tests: somewhere else).
        # LIVE: {connection number: {"sockets", "address", "port", "name"}} of the open connections, which the kill
        # switch closes when it forbids them (watch_cut); the sockets are duplicates, as TLS takes over the originals.
        self.connect, self.live = connect or socket.create_connection, {}
        # STOPPED (close): the accept loops and the kill switch's watch end. The proxy's own process never closes its
        # server (it ends with the run); a process that makes many (the tests) closes each, so that no thread of one
        # keeps polling, or holds a listener, after it.
        self.stopped = threading.Event()
        # ASKER puts questions to the supervisor; WHO (the same channel, also with --ask off) asks it which
        # process a connection belongs to. DEBUG (--log-debug) logs more of what a refused client sent.
        self.asker, self.who, self.debug = asker, who, bool(config.get("debug"))
        self.destination, self.lock, self.check_lock = destination, threading.Lock(), threading.Lock()
        # The checker's answers come in the order of the requests; the late ones to checks that took too long
        # (CHECKER_OWED of them) are read and dropped before the next request (under check_lock).
        self.checker_buffer, self.checker_owed = b"", 0
        self.counter, self.contexts, self.adverts, self.verified = 0, {}, {}, {}
        self.tls_notes = {}  # {connection number: the TLS facts of its debug record} (tls_debug), dropped with it
        # The connections served at once (PROXY_CONNECTIONS: SLOTS for every destination, RESERVE only for the run's
        # named ones, reserved_for), and those refused beyond them since the log last said so. PER_ADDRESS: {address:
        # connections open to it} (PROXY_PER_ADDRESS each); REFUSED_FAR: {address: refused since said} of those.
        # (A limit too small for a reserve - the tests' - keeps none.)
        reserved = PROXY_RESERVED if PROXY_CONNECTIONS > 2 * PROXY_RESERVED else 0
        self.slots, self.refused_many, self.refused_said = \
            threading.BoundedSemaphore(PROXY_CONNECTIONS - reserved), 0, None
        self.reserve = threading.BoundedSemaphore(reserved) if reserved else None
        self.per_address, self.refused_far, self.refused_far_said, self.slots_told = {}, {}, None, False
        self.allow_file = Path(config.get("allow_file", "")) if config.get("allow_file") else None
        self.allow_mtime = None
        system = run_dir / "system.pem"
        self.upstream_cafile = str(system) if system.is_file() and system.stat().st_size else None
        self.upstream = upstream or ssl.create_default_context(cafile=self.upstream_cafile)
        self.upstream.set_alpn_protocols(["http/1.1"])
        # Idle upstream TLS connections of finished client connections: {(address, port, name): [(socket, time)]}
        # (pool_park / pool_take), and the TLS sessions of the servers reached: {(address, port, name): session}.
        self.pool, self.sessions = {}, {}
        # The launcher's rulesets, then --allow-http as one more (an allow-list per host); a rule that does not
        # compile stops the proxy, and with it the sandbox.
        sources, pinned = list(config.get("rules", [])), dict(config.get("pinned", {}))
        legacy = config.get("http_rules", [])
        if legacy:
            sources.append({"name": "--allow-http", "version": 1, "http": [
                {"id": f"allow-http-{index}", "host": rule["host"], "methods": rule["methods"], "path": rule["path"],
                 "decision": "allow"} for index, rule in enumerate(legacy, 1)]})
            for rule in legacy:
                pinned[rule["host"]] = [*pinned.get(rule["host"], []), *rule.get("addresses", [])]
        self.rules = Ruleset(sources, pinned, config.get("providers", []))
        # `sandbox-ai rules reload`: the supervisor writes the run's rulesets anew (rules_file, re-read on change);
        # --allow-http, the addresses and the providers stay as they were at the start.
        self.rules_file = Path(config["rules_file"]) if config.get("rules_file") else None
        self.rules_extra, self.rules_pinned = sources[len(config.get("rules", [])):], pinned
        self.rules_providers, self.rules_mtime, self.rules_checked = config.get("providers", []), None, 0.0
        # The run's taint, as the supervisor keeps it (taint_file, re-read on change); without a supervisor (tests)
        # the proxy keeps its own.
        self.taint_file = Path(config["taint_file"]) if config.get("taint_file") else None
        self.taint_mtime, self.taint_state, self.local_taint = None, {"tainted": False}, None
        # Which MCP servers publish resources, as the supervisor's MCP relay found (resources_file, its mirror, re-read
        # on change): Codex's resource tools are left out of a local model's requests where none does.
        self.resources_file = Path(config["resources_file"]) if config.get("resources_file") else None
        self.resources_mtime, self.resources_state = None, None
        # The package guard (--no-package-guard: no "packages"): PACKAGE_LISTS are the malicious packages, opened
        # by proxy_main while it may still read the launcher's mount.
        if isinstance(config.get("packages"), dict):
            self.packages = PackageGuard(config["packages"], package_lists)
        # The run's decisions per kind (--decide): the start's (proxy.json "decide"), then what the supervisor wrote
        # during the run (DECIDE_FILE, read again when it changes: sandbox-ai approvals ... --all-of-kind).
        self.decide_start, self.decide_stamp, self.decide_live = {}, None, None
        with contextlib.suppress(ValueError):
            self.decide_start = decide_settings(config.get("decide") or {})
        # The pentest profile (proxy.json "profile": --pentest-profile): the start's, then the one in DECIDE_FILE; the
        # rate limit's requests are spaced per target host.
        self.profile_start, self.profile_live, self.rates = None, None, ProfileRate()
        with contextlib.suppress(ValueError):
            self.profile_start = profile_check(config["profile"]) if config.get("profile") is not None else None
        if self.packages is not None:
            self.packages.set_decided(self.decide_start)
        # The human's DNS blocklists (DNS_LISTS: opened by proxy_main while it may read the launcher's mount; tests
        # give them): a name or an address on one is refused before anything is asked.
        self.dns_lists = dns_lists if dns_lists is not None else (
            DnsBlocklists(config["dns_lists"]) if isinstance(config.get("dns_lists"), dict) else None)
        if isinstance(config.get("claude_connectors"), dict):  # (G-05: claude.ai's MCP proxy while they are off)
            self.connectors = ClaudeConnectors(config["claude_connectors"])
        # The URL guard's lists (proxy.json "url_guard", from sandbox/relay_hosts.json and exfil_hosts.json): relay
        # services and exfiltration or tunnel services, refused whoever allowed the host, unless the run's decisions say.
        guard = self.guard_settings()
        self.relay_list, self.exfil_list = GuardList(guard.get("relays") or ()), GuardList(guard.get("exfil") or ())
        self.load_kinds(guard)
        # The secret guard (no "secrets": a start without it): the values the run was given and the token shapes;
        # values registered during the run come through a file in the proxy's own directory.
        if isinstance(config.get("secrets"), dict):
            self.secret_guard = SecretGuard(config["secrets"], added=os.path.join(os.fspath(run_dir), SECRET_ADDED))

    # -- the run's decisions per kind --

    def decisions(self):
        """{CATEGORY: VALUE} the run holds now: the start's --decide, replaced by what the supervisor wrote during the
        run (DECIDE_FILE) while that file is there and readable; the package guard is told when it changed."""
        try:
            info = os.stat(Path(self.run_dir) / DECIDE_FILE)
            stamp = (info.st_mtime_ns, info.st_ino, info.st_size)
        except (OSError, TypeError):
            stamp = None
        if stamp != self.decide_stamp:
            self.decide_stamp = stamp
            decide, profile = read_state(self.run_dir) if stamp is not None else (None, None)
            self.profile_live, self.decide_live = profile, decide  # (one read of the file: never a mixed pair)
            if self.packages is not None:
                self.packages.set_decided(self.decide_live if self.decide_live is not None else self.decide_start)
        return self.decide_live if self.decide_live is not None else self.decide_start

    def decision_for(self, category, host=None, claimed=False):
        """The run's decision for CATEGORY: ask (the default), allow or deny - for a push or a publishing write
        the one of its HOST (pushes@HOST) where there is one."""
        return self.decision_scope(category, host, claimed)[1]

    def decision_scope(self, category, host=None, claimed=False):
        """(KEY, VALUE) of the decision the run holds for CATEGORY and HOST (decide_scope, CLAIMED too): which setting
        decided - the run's pentest profile where it applies to HOST and the run itself decides nothing."""
        decided = self.decisions()
        return decide_scope(decided, category, host, claimed, self.profile_for(host) if category in GUARD_VALUES else None)

    def run_profile(self):
        """The run's pentest profile now: the one the supervisor wrote (DECIDE_FILE: the run's whole state) while that file is
        there and readable, else the start's; None where there is none."""
        self.decisions()
        return self.profile_live if self.decide_live is not None else self.profile_start

    def profile_for(self, host):
        """The run's pentest profile where it applies to HOST now (its scope covers it and its window is open, and HOST is
        not profile_shielded), else None."""
        return None if self.profile_shielded(host) else profile_active(self.run_profile(), host)[0]

    def profile_shielded(self, host):
        """HOST is one no pentest profile applies to, whatever its scope (review of ARTEX r5): the run's model provider, an
        --llm server, a host the proxy holds a key or a login for (strict_upstream), a code host where pushes go (the code
        hosts of EMBED_API_HOSTS, the public Git hosts the privacy check knows) - every restriction stays there."""
        text = str(host or "").strip().lower().rstrip(".").strip("[]")
        if not text:
            return False
        public = (self.config.get("ssh") or {}).get("public_names") or () if isinstance(self.config, dict) else ()
        return text in EMBED_API_HOSTS or any(text == name or text.endswith("." + name) for name in
                                              (*public, *SHIELDED_CODE_HOSTS) if isinstance(name, str)) or \
            self.strict_upstream(text)

    def everything(self, *hosts):
        """The name of the run's pentest profile where it lifts every restriction of the proxy for one of HOSTS now ("all":
        --pentest-all), else None. Never which targets the run reaches: only what the proxy judges a request by."""
        found = []
        for host in hosts:  # (a name, an address, either with its port; [v6]:port)
            text = str(host or "").strip().lower()
            text = text[1:].split("]", 1)[0] if text.startswith("[") else \
                text.rsplit(":", 1)[0] if text.count(":") == 1 else text
            found.append(text.rstrip("."))
        return profile_everything(self.run_profile(), *(host for host in found if not self.profile_shielded(host)))

    def raw_or_denied(self, client, upstream, origin, record, reason, started):
        """A client that sent no HTTP the proxy reads where only that goes (REASON): refused, or relayed raw where parse
        safety is off for ORIGIN (the pentest profiles "everything": the other protocol is the test)."""
        decided = self.parse_safety_off(origin)
        if decided is None:
            self.log({**record, "event": "denied", "reason": reason})
            return
        self.raw_relay(client, upstream, record, reason, decided, started)

    def rule_lifted(self, verdict, origin):
        """The pentest profile that lifts the rule VERDICT (a deny or an ask) of a request to ORIGIN, or None: a rule of what
        the request holds (Ruleset.content_rule) under "all" - never the administrator's policy, never the agents'
        telemetry (a rule of hosts: the run's scope)."""
        if verdict.get("decision") not in ("deny", "ask") or verdict.get("ruleset") in ALL_KEEPS_RULESETS:
            return None
        return self.everything(origin) if self.rules.content_rule(verdict) else None

    def profile_gate(self, entry, origin, scheme, port, path, target, headers):
        """The rate limit and the window of the run's pentest profile for a request to ORIGIN: a request to a host of the
        profile's scope inside its window waits where the host got more than the profile's rate a second (the wait is in
        ENTRY["pentest_profile"], delayed_ms), and one that would wait longer than PROFILE_RATE_WAIT is refused with
        GuardRefused (429) that says so; a request to a host of the scope while the window is closed is recorded
        (inactive: before or after) and judged by the run's own decisions only. The run's own model provider is never
        limited."""
        host = origin_host(origin)
        profile, why = profile_active(self.run_profile(), host)
        if profile is None:
            if why in ("before", "after"):
                profile = self.run_profile()
                entry["pentest_profile"] = {"name": profile["name"], "inactive": why, **profile["window"]}
            return
        if not profile["rate"] or self.provider_request(scheme, origin, port, path, target, headers):
            return
        wait = self.rates.reserve(host, profile["rate"])
        note = {"name": profile["name"], "rate": profile["rate"]}
        if wait is None:
            note["refused"] = True
            raise GuardRefused(
                f"rate limit of the pentest profile {printable_text(profile['name'], 60)}: at most {profile['rate']:g} requests "
                f"a second to {printable_text(host, 253)}, and the queue is longer than {PROFILE_RATE_WAIT:g} seconds - this "
                "request was not sent; slow down and try again. The human changes it with sandbox-ai approvals profile RUN "
                "--rate N (or none), the app's Security test allowances", "rate-limit", pentest_profile=note, status=429)
        if wait > 0.001:
            time.sleep(wait)
            entry["pentest_profile"] = {**note, "delayed_ms": int(wait * 1000)}

    # -- bookkeeping --

    def load_kinds(self, guard):
        """host_kinds.json (GUARD's "kinds"): the name of what a host is, beside a refusal in the log; it decides
        nothing (tests/test_host_kinds_decide_nothing.py lists the only functions that read it)."""
        try:
            self.kind_list = GuardList(guard.get("kinds") or (), KIND_CATEGORIES)
        except ValueError:
            self.kind_list = GuardList()  # (a label is never worth a proxy that does not start)

    def labelled(self, record):
        """RECORD of a refusal ("denied") with what its host is where host_kinds.json knows it: "host_kind" and the short
        tag after its reason ("... [telemetry (Sentry)]"). A label for the human who reads the log: the refusal was decided
        before, by the allow-list, the mode, the kill switch or a guard, and nothing here changes it."""
        reason = record.get("reason")
        host = record.get("host")
        if record.get("event") != "denied" or not isinstance(reason, str) or not self.kind_list \
                or not isinstance(host, str) or record.get("host_claimed"):
            return record
        # Only "host": the name the proxy verified (or took from its own lookup) and the refusal is about. The SNI, the
        # plain HTTP host and the Host header are the agent's claims: a tag after the refusal for a name an agent may
        # send to any address ("api.anthropic.com") would be a trust cue it has not earned, and for the first of several
        # names the tag would not say whose it is.
        try:
            found = host_kind(host, self.kind_list)
            label = printable_text(kind_label(found), 80) if found else ""
        except (KeyError, TypeError, ValueError):
            return record  # (a label is never worth a failure in the connection's thread)
        if not label:
            return record
        tagged = {**record, "host_kind": found}
        tagged["reason"] = f"{reason} [{label}]"  # (the reason as it was, then its tag)
        return tagged

    def log(self, record):
        record = self.labelled(self.resolve({"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **record}))
        if self.config.get("connection_bodies") == "text":  # (the choice of a start: a download by its digest and head)
            record = binary_answer(record)
        if self.config.get("tls_debug") is True and "connection" in record:
            record = self.with_debug(record)
        secrets = self.logged_secrets()

        def line_for(size):
            # Under the file's lock: a body this part of the log holds already is written as a reference to it
            # (logged_once); a size below the last one is a rotation (rotate_held_log): the new part holds none yet.
            bodies = self.__dict__.setdefault("logged_bodies", {})
            if size < getattr(self, "log_size", 0):
                bodies.clear()
            text = json.dumps(logged_once(record, bodies), ensure_ascii=False)
            for value in secrets:
                text = text.replace(value, "[redacted]")
            return gap + (text + "\n").encode("utf-8", "replace")  # (a lone surrogate of a parsed JSON string: "?")
        gap = b""
        with self.lock:
            # A record that cannot be written (the disk of the run's logs full, a quota) is counted and the
            # connection goes on: the log raised into the connection's thread, which then ended with a traceback
            # instead of closing the agent's side (a kept-alive connection hung), every connection while the disk
            # stayed full. The first record written again says how many were lost.
            lost = getattr(self, "lost_records", 0)
            if lost:
                gap = (json.dumps({"time": record["time"], "event": "log-gap", "lost": lost, "reason":
                                   "records not written (the disk was full or not writable)"}) + "\n").encode()
            try:
                # under the file's lock: the run's rotation of this log (rotate_held_log) empties it under it too
                self.log_size = append_locked(self.log_fd, line_for)
                self.lost_records = 0
            except OSError as exc:
                self.lost_records = lost + 1
                self.__dict__.get("logged_bodies", {}).clear()  # (what this record holds was not written)
                if not lost:
                    with contextlib.suppress(Exception):
                        where = filesystem_text(os.path.dirname(os.path.realpath(f"/proc/self/fd/{self.log_fd}"))) \
                            if getattr(exc, "errno", None) in (errno.ENOSPC, errno.EDQUOT) else ""
                        print(f"agent-sandbox: the connection log cannot be written ({exc.strerror or exc}"
                              + (f"; {where}" if where else "") + "); records are counted until it can",
                              file=sys.stderr, flush=True)

    def answer_limit(self):
        """The bytes of an answer's body the log keeps (config "response_limit"; RESPONSE_LIMIT without it)."""
        value = self.config.get("response_limit", RESPONSE_LIMIT)
        low, high = RESPONSE_LIMIT_RANGE[0] << 10, RESPONSE_LIMIT_RANGE[1] << 10
        return min(high, max(low, value)) if isinstance(value, int) and not isinstance(value, bool) else RESPONSE_LIMIT

    def with_debug(self, record):
        """RECORD with the TLS debug record ("tls_proxy"; the setting tls_debug, off by default): the TLS facts of its
        connection (what the proxy negotiated with the real server and with the agent, the certificate chain and how it
        was checked), the proxy's decisions for it, what it changed in the request, the timings (the proxy does not
        resolve names: "dns_ms" is None) and who answered the agent - the server (its answer is "response") or the proxy
        (the exact bytes the agent got). A record that holds one already (a request of this connection written
        again) is as it is."""
        if "tls_proxy" in record:
            return record
        notes = dict(self.tls_notes.get(record.get("connection")) or {})
        tap = getattr(DEBUG_TAP, "tap", None)
        tap = tap if tap is not None and tap.connection == record.get("connection") else None
        debug = {**({"tls": notes} if notes else {}), "decisions": AnswerRecord.decisions(record)}
        request = record.get("request") if isinstance(record.get("request"), dict) else {}
        if request.get("header_changes"):
            debug["request_changes"] = {"headers": request["header_changes"]}
        times = {"dns_ms": None, "connect_ms": notes.get("connect_ms"),
                 "tls_ms": (notes.get("upstream") or {}).get("ms")}
        if tap is not None and tap.first_byte is not None and tap.sent_at is not None:
            times["first_byte_ms"] = int((tap.first_byte - tap.sent_at) * 1000)
        if isinstance(record.get("ms"), int):
            times["total_ms"] = record["ms"]
        debug["timings"] = times
        if isinstance(record.get("response"), dict) and record.get("event") == "http":
            replaced = record.get("llm_credits") or (record.get("llm_loop") or {}).get("ended")
            debug["answered_by"] = "proxy" if replaced else "upstream"
            if replaced:
                debug["note"] = "the proxy replaced the server's answer (the model relay: loop guard or credits notice)"
        elif record.get("event") in ("http", "denied", "error", "tls-upstream-failed"):
            own = tap.answer() if tap is not None else None
            debug["answered_by"] = "proxy"
            debug["answer"] = own if own is not None else {
                "status": None, "text": None, "note": "no HTTP answer: the proxy ended or reset the connection"}
        return {**record, "tls_proxy": debug}

    def own_secrets(self):
        """The credentials the proxy adds itself (--llm keys and header secrets, --token-proxy tokens), longest first,
        also as JSON escapes them: never logged, not even when a server echoes one back."""
        if getattr(self, "_own_secrets", None) is None:
            entries = self.config.get("llm") or []
            values = [entry.get("key") for entry in entries] + [value for entry in entries
                                                                for _, value in entry.get("headers", [])]
            values += [entry.get("token") for entry in self.config.get("git_tokens") or []]
            values += [entry.get("key") for entry in self.config.get("api_keys") or []]
            found = {form for value in values if isinstance(value, str) and len(value) >= 4
                     for form in (value, json.dumps(value, ensure_ascii=False)[1:-1])}
            self._own_secrets = sorted(found, key=len, reverse=True)
        added, logins = added_api_keys(), added_git_logins()
        if not added and not logins:
            return self._own_secrets
        # Given during the run: merged again only when a file changed (added_api_keys and added_git_logins keep
        # their lists until then).
        cached = getattr(self, "_own_with_added", None)
        if cached is None or cached[0] is not added or cached[1] is not logins:
            values = [entry["key"] for entry in added] + [entry["token"] for entry in logins]
            extra = {form for value in values for form in (value, json.dumps(value, ensure_ascii=False)[1:-1])
                     if len(value) >= 4}
            self._own_with_added = cached = (added, logins,
                                             sorted(set(self._own_secrets) | extra, key=len, reverse=True))
        return cached[2]

    def logged_secrets(self):
        """What a log of the proxy masks with redact_activity on: own_secrets(), the canary tokens, the Basic logins
        it built, and every form of the values the run was given and of what the secret guard found
        (SecretGuard.forms_text). Off (the default): nothing - the records are as sent and received (the user,
        2026-12-11: "no matter which creds", the proxy's own keys, the start's secrets and the canaries too)."""
        if not ACTIVITY_REDACTION["on"]:
            return []
        own = self.canary_secrets() + self.own_secrets() + list(self.__dict__.get("login_forms", ()))
        return own if self.secret_guard is None else [*own, *self.secret_guard.forms_text()]

    def remember_logins(self, forms):
        """FORMS (bytes: the base64 of each Basic login the proxy built - a Git token's, a key as the password): taken
        out of every line a log writes from now on (logged_secrets), as a server that echoes its Authorization header
        gives the login back in an answer the log keeps - with redact_activity on (off: nothing is masked). At most 64 are kept."""
        if forms:
            with self.lock:
                known = self.__dict__.setdefault("login_forms", [])
                for form in forms:
                    text = form.decode("latin-1")
                    if text not in known:
                        known.append(text)
                del known[:-64]

    def canary_secrets(self):
        """The canary tokens of the run in every form the launcher listed (proxy.json "canary": the text, base64,
        hex ...), longest first: masked in the proxy's records with redact_activity on (off: kept as sent, the user's
        choice 2026-12-11); a bait the agent used is reported by the canary alarm either way. [] without canaries."""
        found = getattr(self, "_canary_secrets", None)
        if found is None:
            entry = self.config.get("canary") if isinstance(self.config.get("canary"), dict) else {}
            forms = entry.get("forms") if isinstance(entry.get("forms"), list) else []
            found = self._canary_secrets = sorted({form[0] for form in forms if isinstance(form, (list, tuple))
                                                   and form and isinstance(form[0], str) and len(form[0]) >= 8},
                                                  key=len, reverse=True)
        return found

    def attribute(self, client):
        """The supervisor's lookup of the process behind CLIENT (Attribution), started now and read when a
        record is written; None without a channel."""
        if self.who is None:
            return None
        with contextlib.suppress(OSError):
            address, port = client.getpeername()[:2]
            return self.who.request("who", {"peer": [address, port]})
        return None

    @staticmethod
    def resolve(record, timeout=None):
        """RECORD with its pending lookup replaced, in place, by the answer: "process" (or {"unknown": why})
        and "sandbox". A late answer is unknown for this record, never a delay of the connection."""
        pending = record.get("process")
        if isinstance(pending, Pending):
            answer = pending.result(ATTRIBUTION_WAIT if timeout is None else timeout) or {}
            record["process"] = answer["process"] if isinstance(answer.get("process"), dict) else \
                {"unknown": "no answer in time"}
            if isinstance(answer.get("sandbox"), dict):
                record["sandbox"] = answer["sandbox"]
        return record

    def names_of(self, address):
        """{"names": [...]} of the run's pinned host names whose addresses hold ADDRESS (an allowed host's, from its
        start or allowed during the run: the Ruleset's "pinned"), at most 5; {} when none does."""
        try:
            pinned = self.rules.pinned
            found = sorted(name for name, addresses in pinned.items() if address in addresses)[:5]
        except Exception:  # noqa: BLE001 - a record without names is still a record
            found = []
        return {"names": found} if found else {}

    def asked_by(self, record):
        """{"process", "sandbox"} of RECORD's connection, for a question: the human sees who asks."""
        self.resolve(record)
        found = {key: record[key] for key in ("process", "sandbox") if key in record}
        process = found.get("process")
        if isinstance(process, dict):
            # (the record keeps a command line as it was with the setting off; a question never shows one so)
            values = getattr(self.who, "values", ())

            def masked(argv):
                return [redact_text(record_values_always(part, values)) if isinstance(part, str) else part
                        for part in argv] if isinstance(argv, list) else argv
            process = {**process, **({"argv": masked(process["argv"])} if "argv" in process else {})}
            if isinstance(process.get("tree"), list):
                process["tree"] = [{**item, "argv": masked(item["argv"])} if isinstance(item, dict) and "argv" in item
                                   else item for item in process["tree"]]
            found["process"] = process
        return found

    def refuse_said(self, client, first, address, entry):
        """Refuse a connection whose first bytes FIRST were only peeked, and SAY why - never a bare close a tester takes
        for the target's answer: plain HTTP gets "403" and "sandbox-ai: refused: " ENTRY's reason; TLS the same inside
        a handshake of the session CA for the name it asked for (else ADDRESS). Nothing reaches the server. Where the
        client does not take it (another protocol, a CA it does not trust) the connection ends as before. Then ENTRY is
        logged."""
        import ssl
        message = f"sandbox-ai: refused: {printable_text(entry.get('reason'), 600)}\n".encode()
        answer = (b"HTTP/1.1 403 Forbidden\r\nContent-Type: text/plain\r\nConnection: close\r\n"
                  + f"Content-Length: {len(message)}\r\n\r\n".encode() + message)
        self.resolve(entry, REFUSAL_WAIT)
        said = None
        try:
            client.settimeout(PEEK_TIMEOUT * 5)
            if first[:1] == b"\x16":
                kind, name = client_hello_sni(first)
                said = self.server_context(name if kind == "tls" and name else address).wrap_socket(client,
                                                                                                    server_side=True)
            elif HTTP_START.match(LEADING_CRLF.sub(b"", first or b"")):
                said = client
            if said is not None:
                Stream(said).head()  # (the request is read before the answer: unread bytes would reset the close)
                send_all(said, answer)
                self.linger(said, seconds=1.0)
        except (OSError, ValueError, ssl.SSLError):
            pass
        with contextlib.suppress(OSError):
            if said is None:
                client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            client.close()
        self.log(entry)

    def refuse(self, client, entry, reset=False):
        """Close CLIENT (with a reset: no lingering half-open connection), then log ENTRY. The lookup gets a few
        milliseconds first (the kernel forgets the client's socket once it is reset), never more."""
        self.resolve(entry, REFUSAL_WAIT)
        with contextlib.suppress(OSError):
            if reset:
                client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            client.close()
        self.log(entry)

    @staticmethod
    def client_hello(data):
        """What a TLS ClientHello at the start of DATA claims, for the log: {"sni", "alpn", "version",
        "versions", "ciphers", "extensions"}; None for anything else. Never used for a decision."""
        try:
            if len(data) < 5 or data[0] != 0x16:
                return None
            body = data[5:5 + struct.unpack("!H", data[3:5])[0]]
            if len(body) < 40 or body[0] != 1:
                return None
            result = {"sni": None, "alpn": [], "version": "0x" + body[4:6].hex(), "versions": [], "ciphers": 0,
                      "extensions": []}
            pos = 38 + 1 + body[38]                                   # random, session id
            size = struct.unpack("!H", body[pos:pos + 2])[0]
            result["ciphers"], pos = size // 2, pos + 2 + size
            pos += 1 + body[pos]                                      # compression methods
            end = min(len(body), pos + 2 + struct.unpack("!H", body[pos:pos + 2])[0])
            pos += 2
            while pos + 4 <= end and len(result["extensions"]) < 64:
                kind, size = struct.unpack("!HH", body[pos:pos + 4])
                value, pos = body[pos + 4:pos + 4 + size], pos + 4 + size
                result["extensions"].append(kind)
                if kind == 0 and len(value) > 5:
                    result["sni"] = printable_text(value[5:5 + struct.unpack("!H", value[3:5])[0]].decode("latin-1"), 253)
                elif kind == 16 and len(value) > 2:
                    index = 2
                    while index < len(value) and len(result["alpn"]) < 10:
                        result["alpn"].append(printable_text(value[index + 1:index + 1 + value[index]].decode("latin-1"), 50))
                        index += 1 + value[index]
                elif kind == 43 and value:
                    result["versions"] = ["0x" + value[1 + i:3 + i].hex() for i in range(0, min(value[0], 32), 2)]
            return result
        except (IndexError, struct.error):
            return None

    def origin(self, first):
        """What the first bytes of a refused connection tell, for its record: the server name (SNI) and ALPN
        of a ClientHello, or the request line and Host of plain HTTP; the agent's claims, escaped. In debug
        mode also the ClientHello's version, cipher count and extensions."""
        hello = self.client_hello(first or b"")
        if hello:
            details = {"sni": hello["sni"], "alpn": hello["alpn"]} if hello["sni"] else {"alpn": hello["alpn"]}
            if self.debug:
                details["client_hello"] = {key: hello[key] for key in ("version", "versions", "ciphers", "extensions")}
            return details
        if first and self.http_host(first):
            line = LEADING_CRLF.sub(b"", first).split(b"\r\n", 1)[0].decode("latin-1")
            return {"http_host": printable_text(self.http_host(first), 253),
                    "request_line": printable_text(record_text(line), 500)}
        return {}

    def mcp_resources(self):
        """{server: True | False | None} of the MCP relay's mirror (resources_file): whether each server publishes
        resources; None without the file or for one that cannot be read."""
        if self.resources_file is None:
            return None
        try:
            mtime = self.resources_file.stat().st_mtime_ns
            if mtime != self.resources_mtime:
                data = json.loads(self.resources_file.read_bytes()[:1 << 20])
                servers = data.get("servers") if isinstance(data, dict) else None
                self.resources_state = servers if isinstance(servers, dict) else None
                self.resources_mtime = mtime
        except FileNotFoundError:
            self.resources_state, self.resources_mtime = None, None
        except (OSError, ValueError, RecursionError):
            self.resources_state = None
        return self.resources_state

    def taint(self):
        """The run's taint state if it is tainted, else None."""
        if self.taint_file is not None:
            try:
                stamp = written_anew(self.taint_file, self.taint_mtime)  # (also a change within one tick)
                if stamp is not None:
                    self.taint_state, self.taint_mtime = json.loads(self.taint_file.read_text()), stamp
                    mirror = self.local_taint.get("_mirror") if self.local_taint else None
                    if self.local_taint and stamp[:4] != (tuple(mirror[:4]) if mirror else None):
                        self.local_taint = None  # the supervisor's record is newer: it decides (untaint included)
            except FileNotFoundError:
                self.taint_state = {"tainted": False}
            except (OSError, ValueError, RecursionError):
                pass
            state = self.taint_state if isinstance(self.taint_state, dict) else {"tainted": False}
            if self.local_taint and not state.get("tainted"):
                # The supervisor did not answer in time when this proxy saw untrusted content: tainted all the same
                # (the mirror catches up once the supervisor records it).
                state = self.local_taint
        else:
            state = self.local_taint or {"tainted": False}
        return state if state.get("tainted") else None

    def observe(self, facts, any_path=False):
        """Untrusted content arrives (FACTS: of the request whose response comes, or of a connection whose
        content is not seen): the run is tainted before the agent reads it. The supervisor records it and
        answers before the proxy goes on, so the agent's next request already meets the rules for tainted runs."""
        source = self.rules.untrusted_http(facts, any_path)
        if source is None or self.taint() is not None:
            return
        if self.who is not None:
            answer = self.who.request("taint", {"source": source}).result(2.0) or {}
            if isinstance(answer.get("taint"), dict):
                self.taint_state, self.taint_mtime = answer["taint"], None
                return
        self.local_taint = {"tainted": True, "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                            "source": source, "sources": 1, "_mirror": self.taint_mtime}

    @property
    def rules(self):
        """The run's rulesets, re-read (at most every RULES_CHECK_SECONDS) when `sandbox-ai rules reload` had the
        supervisor write them anew; a file that does not compile leaves the rules as they were."""
        path = getattr(self, "rules_file", None)
        if path is not None and time.monotonic() - self.rules_checked >= RULES_CHECK_SECONDS:
            self.rules_checked = time.monotonic()
            try:
                mtime = path.stat().st_mtime_ns
                if mtime != self.rules_mtime:
                    written = json.loads(path.read_text())
                    if not isinstance(written, dict):
                        raise ValueError("not {rulesets, pinned}")
                    sources = written.get("rulesets", [])
                    pinned = dict(self.rules_pinned)
                    if isinstance(written.get("pinned"), dict):
                        for name, addresses in written["pinned"].items():  # names allowed during the run
                            pinned.setdefault(name, addresses)
                    self._rules = Ruleset([*sources, *self.rules_extra], pinned, self.rules_providers)
                    self.rules_mtime = mtime
                    self.mode_settings(written.get("settings"))
            except (OSError, ValueError, TypeError, AttributeError, RecursionError):
                pass
        return self._rules

    @rules.setter
    def rules(self, value):
        self._rules = value

    def mode_settings(self, settings):
        """The guards' decisions after `sandbox-ai mode` changed the run's security mode (RunRules.set_mode wrote
        SETTINGS beside the rulesets): the package guard's, the secret guard's, and whether a canary token on its way
        out is refused. Each is taken only as what it can be; a guard the run started without stays off (a restart
        starts it)."""
        if not isinstance(settings, dict):
            return
        packages, secrets_ = settings.get("packages"), settings.get("secrets")
        if self.packages is not None and isinstance(packages, dict):
            with contextlib.suppress(ValueError):
                checked = package_settings({k: v for k, v in packages.items() if k in PACKAGE_KEYS})
                self.packages.settings = {**PACKAGE_DEFAULTS, **checked}
                self.packages.by = packages.get("by") if isinstance(packages.get("by"), dict) else {}
        if self.secret_guard is not None and isinstance(secrets_, dict):
            with contextlib.suppress(ValueError):
                self.secret_guard.settings = {**self.secret_guard.settings, **secret_settings(secrets_)}
        if isinstance(settings.get("canary_block"), bool) and isinstance(self.config.get("canary"), dict):
            # (the mode chose it: canaries=report does not loosen it - canary_decided)
            self.config["canary"] = {**self.config["canary"], "block": settings["canary_block"],
                                     "on_send_by": "sandbox-ai mode"}
            self._canary = None  # (canary_matchers builds it anew)

    def close_revoked(self, serial):
        """After `sandbox-ai net revoke` took something back (the allow-list's "revoke_serial" changed): end every open
        connection whose destination the allow-list no longer holds, as a stricter security mode ends them
        (close_unallowed) - except one allowed "once", which passed on its own answer and is in no list. Logged as
        "revoked". The number ended. Review 2026-12-10: a revoke changed the firewall's rules at once, but a stream, a
        websocket or a kept-alive connection to the revoked destination went on for as long as its peer wished."""
        return self.close_unallowed(serial, keep_once=True, event="revoked",
                                    reason="the destination was taken back during the run (sandbox-ai net revoke): "
                                           "the allow-list no longer holds it")

    def close_unallowed(self, serial, keep_once=False, event="mode", reason=None):
        """After the run's security mode narrowed what it may reach (the allow-list's "mode_serial" changed): end
        every open connection whose destination the allow-list no longer holds, as the kill switch ends what it
        forbids (both sides, a reset); logged as "mode". KEEP_ONCE: not one allowed "once" (close_revoked). The
        number ended."""
        allow = self.allow()
        self.pool_drop(lambda address, port, name: allowed_destination(allow, address, port))
        with self.lock:
            entries = list(self.live.items())
        ended = 0
        for number, entry in entries:
            try:
                if allowed_destination(allow, entry["address"], entry["port"]) or keep_once and entry.get("once"):
                    continue
                named = entry.get("by_name")
                if isinstance(named, dict) and by_name_allowed(allow, entry["address"], entry["port"], named.get("name")):
                    continue  # (opened by name: as long as the allow-list holds it for that name)
            except (ValueError, TypeError):
                pass
            for sock in list(entry["sockets"]):
                with contextlib.suppress(OSError):
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                with contextlib.suppress(OSError):
                    sock.shutdown(socket.SHUT_RDWR)
            ended += 1
            address, port = entry["address"], entry["port"]
            self.log({"connection": number, "destination": f"[{address}]:{port}" if ":" in address else
                      f"{address}:{port}", **({"host": entry["name"]} if entry["name"] else {}), "event": event,
                      "reason": reason or f"the security mode was changed during the run ({serial}): it no longer "
                                          "allows this destination"})
        return ended

    def allow(self):
        """The allow-list, re-read when `sandbox-ai net`, an approval or the kill switch changed it during the run
        (written_anew: also a second change within one tick of the file system's clock)."""
        if self.allow_file:
            try:
                stamp = written_anew(self.allow_file, self.allow_mtime)
                if stamp is not None:
                    self.config["allow"], self.allow_mtime = json.loads(self.allow_file.read_text()), stamp
            except (OSError, ValueError, RecursionError):
                pass
        return self.config.get("allow", {})

    def server_context(self, host, mirror=None):
        """The TLS context for HOST, kept for the PROXY_CONTEXTS hosts used last (each holds a certificate in
        OpenSSL's memory; names under an allowed wildcard are endless). MIRROR (certificate_facts of a server's untrusted
        certificate): the certificate is the mirror CA's, with that certificate's names (nothing trusts it)."""
        import ssl
        slot = host if mirror is None else (host, mirror.get("sha256"))
        with self.lock:
            context = self.contexts.pop(slot, None)
            if context is not None:
                self.contexts[slot] = context  # the most recently used last
        if context is None:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.set_alpn_protocols(["http/1.1"])
            names = (mirror or {}).get("names") or ([mirror["common_name"]] if (mirror or {}).get("common_name") else [])
            certificate = server_certificate(self.run_dir, host) if mirror is None else mirror_certificate(
                self.run_dir, host, names, mirror.get("common_name"), mirror.get("sha256"))
            context.load_cert_chain(str(certificate), str(self.run_dir / "leaf.key"))
            with self.lock:
                self.contexts[slot] = context
                while len(self.contexts) > PROXY_CONTEXTS:
                    self.contexts.pop(next(iter(self.contexts)))
        return context

    def ssh_refused(self, address, port=None):
        """Why SSH to ADDRESS:PORT is refused, or None: a push over SSH would bypass the privacy check."""
        ssh = self.config.get("ssh", {})
        if not ssh.get("block"):
            return None
        ip = ipaddress.ip_address(address)
        if str(ip) in ssh.get("public_git", []):
            return "SSH to a public Git host would bypass the privacy check of pushes; use HTTPS"
        allow = self.allow()
        public = [ipaddress.ip_address(addr) for addr in ssh.get("public_git", [])]
        allowed = [ipaddress.ip_network(net, strict=False) for net in ssh.get("allowed", []) + allow.get("ssh", [])]
        # A range holding a public Git host (--allow 140.82.112.0/20) gives no SSH: the host has other addresses.
        if any(ip in net and any(addr in net for addr in public) for net in allowed):
            return "SSH into a range with a public Git host would bypass the privacy check of pushes; use HTTPS"
        if any(ip in net for net in allowed):
            return None
        # --allow-tcp IP:PORT (at the start or with `sandbox-ai net allow`): that port only.
        if any(ipaddress.ip_address(addr) == ip and (port is None or int(allowed_port) == port)
               for addr, allowed_port in ssh.get("allowed_tcp", []) + allow.get("ssh_tcp", [])):
            return None
        # (an answer to a question never opens SSH - RuntimeNetwork.change(ssh=False) -: the human's own option does)
        where = f"[{ip}]:{port}" if ip.version == 6 else f"{ip}:{port}"
        return ("SSH reaches only destinations you allowed with --allow or --allow-tcp IP:PORT, because a push "
                "over SSH would bypass the privacy check; use HTTPS. The human allows it (an answer to a question "
                f"does not): --allow-tcp {where if port is not None else 'IP:PORT'} at the start, or sandbox-ai net "
                f"allow RUN --allow-tcp {where if port is not None else 'IP:PORT'} (--keep: for the next starts too)")

    # -- connections --

    def wait(self):
        """Block for good: the proxy ends with the sandbox."""
        threading.Event().wait()

    def serve(self, listeners):
        for listener in listeners:
            thread = threading.Thread(target=self.accept_loop, args=(listener,), daemon=True)
            thread.start()
            with self.lock:
                self.__dict__.setdefault("accepting", []).append((listener, thread))  # (close waits for it)
        threading.Thread(target=self.watch_cut, kwargs={"stop": self.stopped}, name="proxy-cut", daemon=True).start()

    # -- idle upstream connections --

    def pool_park(self, key, server):
        """Keep SERVER (the TLS connection to KEY = (address, port, name), idle after the last answer of a finished
        client connection) for the next connection to the same server. The caller must not close it. Returns
        True if kept."""
        if getattr(server, "unverified", False) or not pool_alive(server):  # (a server nobody verified: never reused)
            return False
        now, dropped = time.monotonic(), []
        with self.lock:
            pool = self.__dict__.setdefault("pool", {})
            for old_key in list(pool):  # the expired first
                for old, since in list(pool[old_key]):
                    if since + PROXY_POOL_IDLE < now:
                        pool[old_key].remove((old, since))
                        dropped.append(old)
                if not pool[old_key]:
                    del pool[old_key]
            entries = pool.setdefault(key, [])
            entries.append((server, now))
            while len(entries) > PROXY_POOL_PER_KEY:
                dropped.append(entries.pop(0)[0])
            while len(pool) > PROXY_POOL_KEYS:
                dropped.extend(old for old, _ in pool.pop(next(iter(pool))))
        for old in dropped:
            with contextlib.suppress(OSError, ValueError):
                old.close()
        return True

    def pool_take(self, key):
        """An idle TLS connection to KEY = (address, port, name) that is still open and quiet, or None. Taken out of
        the pool: it serves one client connection at a time. It was opened for this very name and address and its
        certificate was checked for the name then."""
        while True:
            with self.lock:
                entries = self.__dict__.setdefault("pool", {}).get(key)
                if not entries:
                    return None
                server, since = entries.pop()  # the most recent one
                if not entries:
                    del self.pool[key]
            # (verified against the CAs of --upstream-ca that held when it was opened: taken back, it is not served again)
            if since + PROXY_POOL_IDLE >= time.monotonic() and pool_alive(server) and \
                    getattr(server, "cas", ()) == tuple(self.upstream_cas(key[2])):
                return server
            with contextlib.suppress(OSError, ValueError):
                server.close()

    def pool_expire(self):
        """Close the idle connections kept longer than PROXY_POOL_IDLE (looked at every CUT_POLL by watch_cut, not
        only when another connection is kept or taken: an idle one of a run whose agent connects to no server for a
        while would stay open, with the real server's side of it). The number closed."""
        now, doomed = time.monotonic(), []
        with self.lock:
            pool = self.__dict__.setdefault("pool", {})
            for key in list(pool):
                for entry in list(pool[key]):
                    if entry[1] + PROXY_POOL_IDLE < now:
                        pool[key].remove(entry)
                        doomed.append(entry[0])
                if not pool[key]:
                    del pool[key]
        for old in doomed:
            with contextlib.suppress(OSError, ValueError):
                old.close()
        return len(doomed)

    def pool_drop(self, keeps=None):
        """Close the idle connections KEEPS(address, port, name) does not return True for (all, without KEEPS): after
        the kill switch or the security mode narrowed what the run may reach. The number closed."""
        with self.lock:
            pool = self.__dict__.setdefault("pool", {})
            doomed = []
            for key in list(pool):
                if keeps is None or not keeps(*key):
                    doomed.extend(old for old, _ in pool.pop(key))
        for old in doomed:
            with contextlib.suppress(OSError, ValueError):
                old.shutdown(socket.SHUT_RDWR)
            with contextlib.suppress(OSError, ValueError):
                old.close()
        return len(doomed)

    def remember_session(self, key, server):
        """Keep the TLS session of SERVER for resuming the next handshake to the same KEY (address, port, name)."""
        session = getattr(server, "session", None)
        if session is None or getattr(server, "unverified", False):  # (never resumed: that one was not verified)
            return
        with self.lock:
            sessions = self.__dict__.setdefault("sessions", {})
            sessions.pop(key, None)
            sessions[key] = (server.context, session)  # (a session resumes in the context it came from only)
            while len(sessions) > PROXY_SESSIONS:
                sessions.pop(next(iter(sessions)))

    def close(self, listeners=(), wait=ACCEPT_STOP_WAIT):
        """End what serve started: the kill switch's watch, and the accept loops of LISTENERS, which are shut down
        (an accept() blocked on one returns) - their sockets stay their owner's to close, and may be closed once this
        returns: their accept loops have ended by then (waited for at most WAIT seconds).

        Never close a listener while its accept loop runs: a thread blocked in accept() on it stays blocked on the
        old socket, and when a signal without a handler of the process reaches that thread (the SIGCHLD of any child
        that ends while the other threads block it - CPython blocks every signal around its vfork), the kernel
        restarts that accept() on the same descriptor NUMBER - by then another socket's, whose connections it takes
        (2026-12-21: a test's token server lost its request to the accept loop of a relay closed minutes before, and
        the server's own thread, woken for that request, waited in accept() for good)."""
        self.stopped.set()
        self.pool_drop()
        for listener in listeners:
            with contextlib.suppress(OSError):
                listener.shutdown(socket.SHUT_RDWR)
        with self.lock:
            loops = [thread for listener, thread in self.__dict__.get("accepting", ())
                     if any(listener is given for given in listeners) and thread is not threading.current_thread()]
        deadline = time.monotonic() + wait
        for thread in loops:
            thread.join(0.2)
            if thread.is_alive():  # (a listener shutdown does not wake: macOS) - a connection of its own does
                with contextlib.suppress(OSError, ValueError, TypeError):
                    listener = next(listener for listener, loop in self.__dict__.get("accepting", ())
                                    if loop is thread)
                    address = listener.getsockname()
                    if listener.family in (socket.AF_INET, socket.AF_INET6) and address[0] in ("0.0.0.0", "::"):
                        address = ("127.0.0.1" if listener.family == socket.AF_INET else "::1", *address[1:])
                    with socket.socket(listener.family, socket.SOCK_STREAM) as waking:
                        waking.settimeout(1)
                        waking.connect(address)
            thread.join(max(0.0, deadline - time.monotonic()))
        with self.lock:
            self.__dict__["accepting"] = [(listener, thread) for listener, thread in self.__dict__.get("accepting", ())
                                          if thread.is_alive()]

    # -- the kill switch --

    def track(self, number, client, address, port):
        """List the connection NUMBER (CLIENT, to ADDRESS:PORT) for the kill switch: a duplicate of its socket, which
        stays usable when TLS takes the original over."""
        entry = {"sockets": [], "address": address, "port": port, "name": False}  # name False: not known yet
        with contextlib.suppress(OSError):
            entry["sockets"].append(client.dup())
        with self.lock:
            self.live[number] = entry
        return entry

    def track_upstream(self, entry, upstream):
        with contextlib.suppress(OSError):
            duplicate = upstream.dup()
            with self.lock:
                entry["sockets"].append(duplicate)

    def untrack(self, number):
        with self.lock:
            entry = self.live.pop(number, None)
        for sock in (entry or {}).get("sockets", []):
            with contextlib.suppress(OSError):
                sock.close()

    def close_cut(self, cut):
        """End every open connection the kill switch CUT forbids (both sides, with a reset once the proxy lets go of
        them); logged as "cut". The number ended. The idle connections kept for reuse (pool_drop) that it forbids are
        closed too."""
        self.pool_drop(lambda address, port, name: cut_allows(cut, address, port)
                       and cut_name_allows(cut, address, port, name))
        with self.lock:
            entries = list(self.live.items())
        ended = 0
        for number, entry in entries:
            named = entry["name"] is False or cut_name_allows(cut, entry["address"], entry["port"], entry["name"])
            if cut_allows(cut, entry["address"], entry["port"]) and named:
                continue
            for sock in list(entry["sockets"]):
                with contextlib.suppress(OSError):
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                with contextlib.suppress(OSError):
                    sock.shutdown(socket.SHUT_RDWR)
            ended += 1
            address, port = entry["address"], entry["port"]
            self.log({"connection": number, "destination": f"[{address}]:{port}" if ":" in address else
                      f"{address}:{port}", **({"host": entry["name"]} if entry["name"] else {}), "event": "cut",
                      "reason": cut_reason(cut)})
        return ended

    def watch_cut(self, stop=None, every=None):
        """Look at the kill switch every EVERY seconds (CUT_POLL; the supervisor writes it into the allow-list); once it
        changes, the open connections it forbids end (close_cut). New ones meet it in handle()."""
        every = CUT_POLL if every is None else every
        seen = None
        mode_seen = self.allow().get("mode_serial")
        revoke_seen = self.allow().get("revoke_serial")
        while stop is None or not stop.is_set():
            # `sandbox-ai mode` narrowed what the run may reach: the open connections it no longer allows end, and
            # the guards' settings are read now (not only with the next request).
            # (one look at the allow-list's file per tick: the cut is read again only after a mode change, which
            # may have taken a moment)
            allowed = self.allow()
            serial = allowed.get("mode_serial")
            if serial != mode_seen:
                with contextlib.suppress(Exception):
                    self.rules_checked = 0.0
                    self.rules  # noqa: B018 - read anew (mode_settings)
                    self.close_unallowed(serial)
                    mode_seen = serial
                allowed = self.allow()
            serial = allowed.get("revoke_serial")  # `sandbox-ai net revoke` took something back
            if serial != revoke_seen:
                with contextlib.suppress(Exception):  # (not marked seen when it failed: tried again at the next look)
                    self.close_revoked(serial)
                    revoke_seen = serial
                allowed = self.allow()
            cut = allowed.get("cut")
            if cut != seen:
                try:
                    if cut:
                        self.close_cut(cut)
                    seen = cut  # only once done: a look that failed is tried again at the next one
                except Exception:  # noqa: BLE001 - one look that fails never ends the watch
                    pass
            with contextlib.suppress(Exception):  # (one look that fails never ends the watch)
                self.pool_expire()
            time.sleep(every)

    def accept_loop(self, listener):
        stopped = getattr(self, "stopped", None) or threading.Event()  # (close: see __init__)
        while not stopped.is_set():
            try:
                client, _ = listener.accept()
            except OSError:
                if listener.fileno() < 0:  # closed: it never accepts again
                    return
                stopped.wait(0.1)  # e.g. out of file descriptors: no busy loop (close: at once)
                continue
            if stopped.is_set():  # (closed while it waited: the connection is not taken)
                client.close()
                return
            release = self.take_slot(client)
            if release is None:
                continue  # (refused: take_slot reset it)
            try:
                threading.Thread(target=self.served, args=(client, release), daemon=True).start()
            except RuntimeError:  # no thread to be had (the sandbox's process limit): this connection only
                release()
                client.close()
                time.sleep(0.1)

    def take_slot(self, client):
        """A place for CLIENT, as release() - or None: refused right here (refuse_many), in the accepting thread.
        A place of SLOTS, else - for a named destination (reserved_for) - one of the RESERVE; never more than
        PROXY_PER_ADDRESS connections open to one address that is not named. Where it goes is the firewall's original
        destination (a getsockopt: no lookup, no question is made for it); unknown, it takes a place of SLOTS."""
        try:
            address, port = self.destination(client)
            address = str(ipaddress.ip_address(address))
        except Exception:  # noqa: BLE001 - handle() says why it cannot serve it
            address = port = None
        named = address is not None and self.reserved_for(address, port)
        with self.lock:
            if address is not None and not named and self.per_address.get(address, 0) >= PROXY_PER_ADDRESS:
                pool = None
            elif self.slots.acquire(blocking=False):
                pool = self.slots
            elif named and self.reserve is not None and self.reserve.acquire(blocking=False):
                pool = self.reserve
            else:
                pool = False
            if pool:
                self.per_address[address] = self.per_address.get(address, 0) + 1
        if not pool:
            self.refuse_many(client, far=address if pool is None else None)
            return None

        def release():
            with self.lock:
                left = self.per_address.get(address, 1) - 1
                if left > 0:
                    self.per_address[address] = left
                else:
                    self.per_address.pop(address, None)
            pool.release()
        return release

    def reserved_for(self, address, port):
        """True for a named destination of the run, whose connections may take the places kept for them
        (PROXY_RESERVED): an allowed name's address on 443 (the model provider's), an --allow-tcp address and port, a
        host port, an address and port released for a name. Never an --allow-net range or --allow-all: what a scan
        goes through."""
        try:
            ip, allow = ipaddress.ip_address(address), self.allow()
            if ip.is_loopback:
                return str(ip) in HOST_LOOPBACK and port in allow.get("loopback", [])
            if port == 443 and any(ip in ipaddress.ip_network(net, strict=False) for net in allow.get("https", [])):
                return True
            if any(ip == ipaddress.ip_address(a) and port == p for a, p in allow.get("tcp", [])):
                return True
            return any(isinstance(entry, list) and len(entry) == 3 and ip == ipaddress.ip_address(entry[0])
                       and port == entry[1] for entry in allow.get("by_name", []))
        except (ValueError, TypeError):
            return False

    def served(self, client, release=None):
        """One connection (handle), holding its place (RELEASE, take_slot; else one of SLOTS) until it is over."""
        try:
            self.handle(client)
        finally:
            (release or self.slots.release)()

    def refuse_many(self, client, clock=time.monotonic, far=None):
        """One connection more than PROXY_CONNECTIONS at once (or FAR: more than PROXY_PER_ADDRESS to that address):
        reset right here, in the accepting thread (nothing is allocated for it), and counted; the log says it at most
        every PROXY_REFUSED_SECONDS. The first such record of the run says "notice": the human's one resource warning
        (safeguards.py)."""
        with contextlib.suppress(OSError):
            client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        with contextlib.suppress(OSError):
            client.close()
        now = clock()
        with self.lock:
            if far is not None:
                if far not in self.refused_far and len(self.refused_far) >= PROXY_CONNECTIONS:
                    return  # (counted no further: the record says how many were refused, never what it cannot keep)
                self.refused_far[far] = self.refused_far.get(far, 0) + 1
                if self.refused_far_said is not None and now - self.refused_far_said < PROXY_REFUSED_SECONDS:
                    return
                counts, self.refused_far, self.refused_far_said = self.refused_far, {}, now
            else:
                self.refused_many += 1
                if self.refused_said is not None and now - self.refused_said < PROXY_REFUSED_SECONDS:
                    return
                counts, self.refused_many, self.refused_said = {None: self.refused_many}, 0, now
            notice, self.slots_told = not self.slots_told, True
        for address, count in sorted(counts.items(), key=lambda item: -item[1])[:8]:
            reason = (f"more than {PROXY_PER_ADDRESS} connections to {address} at once: {count} refused (a scan of one "
                      "address; the others are still served)") if address is not None else \
                (f"more than {PROXY_CONNECTIONS} connections through the proxy at once: {count} refused (a process "
                 "of the sandbox opens them faster than they end; the run's named destinations keep "
                 f"{PROXY_RESERVED} of their own)")
            with contextlib.suppress(Exception):  # (never the accept loop's end)
                self.log({"event": "denied", "connections": count, **({"address": address} if address else {}),
                          **({"notice": "proxy-slots"} if notice else {}), "reason": reason})
            notice = False

    def handle(self, client):
        with self.lock:
            self.counter += 1
            number = self.counter
        started = time.monotonic()
        record = {"connection": number}
        upstream = None
        no_delay(client)
        try:
            address, port = self.destination(client)
            record["destination"] = f"[{address}]:{port}" if ":" in address else f"{address}:{port}"
            if self.probe is not None:  # (dial first: a scan's port that answered at once - look for its others)
                self.probe.arrived(address, port)
            with contextlib.suppress(OSError):
                source = client.getpeername()
                record["source"] = f"[{source[0]}]:{source[1]}" if ":" in source[0] else f"{source[0]}:{source[1]}"
            pending = self.attribute(client)  # looked up meanwhile; read when the first record is written
            if pending is not None:
                record["process"] = pending
            # Listed before the kill switch is asked: a cut made meanwhile finds it (close_cut), one made before
            # refuses it here, without a question.
            tracked = self.track(number, client, address, port)
            cut = self.allow().get("cut")
            if not cut_allows(cut, address, port):
                self.refuse(client, {**record, "event": "denied", "reason": cut_reason(cut)}, reset=True)
                return
            listed = self.dns_listed(address=address, way="address")
            if listed:  # an address on a list of the human's: refused before a question, whatever allows it
                self.refuse(client, {**record, "event": "denied", **listed}, reset=True)
                return
            loopback = self.loopback_refusal(address, port)
            if loopback:  # (no answer opens it: asked, it came again after every answer - the user's 2026-12-21, C)
                self.refuse(client, {**record, "event": "denied", "reason": loopback}, reset=True)
                return
            first, stranger = None, None
            if self.named_only(address, port):
                # Open as an address of the run's hosts, not as an address of its own: the server name asked for must
                # be one of them (stranger). Another one is asked about, or refused, as an address nobody released.
                first = self.peek(client)
                stranger = self.stranger(first)
                if stranger and not cut_name_allows(self.allow().get("cut"), address, port, client_hello_sni(first)[1]):
                    stranger = None  # (the kill switch at "api" refuses it below, with its own reason)
                # (exchange: each request's Host header is the same claim - also on a connection whose name the human
                # allowed for this once: that name is the connection's own, another one in its Host is a third site)
                tracked["named"] = True
            if stranger or not allowed_destination(self.allow(), address, port):
                answer = None
                # What the agent wants, for the question and the record: the server name it sends, if any. Without
                # a question (and without a name that may pass by name), only briefly: a refusal is not held up for
                # the log.
                by_name = self.by_name_asks()
                if first is None:
                    first = self.peek(client) if self.asker is not None or by_name else \
                        self.peek(client, wait=0.2, complete=1.0)
                claimed, protocol = self.claimed_name(first)
                listed = self.dns_listed(host=claimed, way="sni" if protocol == "tls" else "host") if claimed else None
                if listed:  # the name the program asks for is on a list of the human's: no question is asked
                    self.refuse(client, {**record, **self.origin(first), "event": "denied", **listed}, reset=True)
                    return
                # SSH while it is blocked: an answer opens the destination without SSH (ssh=False), so a question
                # could only end in this refusal - made at once, with how the human allows SSH (review D, D4).
                ssh_refusal = self.ssh_refused(address, port) if ssh_banner(first) else None
                if ssh_refusal:
                    self.refuse(client, {**record, **self.origin(first), "event": "denied", "protocol": "ssh",
                                         "reason": ssh_refusal})
                    return
                passed = self.by_name_pass(claimed, protocol, address, port, record) if by_name and claimed else None
                if passed:
                    record["by_name"] = tracked["by_name"] = passed
                elif self.asker is not None:
                    # The name is what the agent sends: shown only if it is a plain host name, and never
                    # verified (the human approves the address, which is what the firewall opens) - unless the human
                    # allows the NAME (the question's name offer): then the name must prove itself on this connection.
                    question = {"destination": record["destination"], "address": address, "port": port,
                                "protocol": protocol, **self.asked_by(record)}
                    answer = self.asker("connect", {**question, **({"host": claimed} if claimed else {})})
                    record["approval"] = approval_record(answer)
                    if claimed and isinstance(answer, dict) and answer.get("decision") == "allow" and \
                            answer.get("host") == claimed:
                        # The human saw this name in the question and allowed the connection: on the address it opened
                        # (name_gate), the name is no new one for this connection - a second question about it held
                        # the connection, and with it the certificate that proves the name (S1, review 2026-12-20 F5).
                        # Only an answer to a question that showed THIS name says so ("host"): one that closed the
                        # question because the address was opened meanwhile (covered), or the run's decision for the
                        # address another name's question made, leaves a stranger name to name_gate (round 2, P0).
                        tracked.setdefault("names", set()).add(claimed)
                    named = self.answered_name(answer, claimed)
                    if named:
                        record["by_name"] = tracked["by_name"] = named
                # Allowed for the run (or always): the destination is in the allow-list now. Allowed once: this
                # connection passes on its own answer (once_allowed), and no other does. Its NAME allowed: this
                # connection passes for that name (by_name_allowed, or once) and must prove it.
                if not passed and (not answer or answer.get("decision") != "allow" or not (
                        allowed_destination(self.allow(), address, port)
                        or once_allowed(answer, self.allow(), address, port)
                        or record.get("by_name") and by_name_allowed(self.allow(), address, port, claimed))):
                    self.refuse(client, {**record, **self.origin(first), "event": "denied",
                                         "reason": (self.stranger_reason(address, stranger) if stranger else
                                                    "not allowed by the network options")
                                         if not answer else not_approved(answer)},
                                reset=True)
                    return
                if answer and not passed and not allowed_destination(self.allow(), address, port) and \
                        once_allowed(answer, self.allow(), address, port):
                    tracked["once"] = True  # allowed for this connection alone: a revoke of something else keeps it
                if not passed and not tracked.get("named") and self.named_only(address, port):
                    # Let through as an address open only for the run's hosts now (its name pinned to it while the
                    # question waited - covered): held to that claim as any connection there is - a Host naming another
                    # site in it is refused (exchange), not domain fronting (review round 2 of 0.2.85, P2).
                    tracked["named"] = True
            first = self.peek(client) if first is None else first
            kind, name = client_hello_sni(first)
            listed = self.dns_listed(host=question_name(name), way="sni") if kind == "tls" and name else None
            if listed:  # (before the server is reached, and before a new name on an opened address is asked about)
                self.refuse(client, {**record, "event": "denied", **listed}, reset=True)
                return
            refusal = self.name_gate(first, address, port, record, tracked)
            if refusal:  # a new name on an address the human opened itself, and not allowed (F1b): said to the client
                self.refuse_said(client, first, address, {**record, **self.origin(first), "event": "denied",
                                                          "reason": refusal})
                return
            hello = self.client_hello(first)
            if hello and hello["alpn"]:
                record["alpn"] = hello["alpn"]
            if hello and self.debug:
                record["client_hello"] = {key: hello[key] for key in ("version", "versions", "ciphers", "extensions")}
            if ssh_banner(first) and self.ssh_refused(address, port):
                self.refuse(client, {**record, "event": "denied", "protocol": "ssh",
                                     "reason": self.ssh_refused(address, port)})
                return
            if not self.passthrough_allowed(first, address, port, record):
                return
            try:
                # A TLS connection this run kept idle to the very same address, port and name (verified for it when it
                # was opened) is used again: the handshake to a far server costs round trips. Everything above (the
                # kill switch, the allow-list, the questions) was decided for this connection as for any other.
                pooled = None
                if kind == "tls" and name and first and not host_matches(name, self.no_inspect_hosts()):
                    pooled = self.pool_take((address, port, name.lower()))
                if pooled is not None:
                    upstream = pooled
                    with contextlib.suppress(OSError, ValueError):
                        tracked["sockets"].append(socket.socket(fileno=os.dup(pooled.fileno())))
                else:
                    dialed = time.monotonic()
                    # (dial first: the connection the proxy dialed before the client's SYN passed, if kept - the
                    # destination sees one connection)
                    upstream = self.probe.take(address, port) if self.probe is not None else None
                    if upstream is not None:
                        record["dialed_first"] = True
                    else:
                        upstream = self.connect((address, port), timeout=30)
                    if self.config.get("tls_debug") is True:
                        self.tls_notes.setdefault(number, {})["connect_ms"] = int((time.monotonic() - dialed) * 1000)
                    self.track_upstream(tracked, upstream)
                    no_delay(upstream)
            except OSError as exc:
                # The host could not reach it (refused, timed out, unreachable): not a refusal of the sandbox. Named
                # with the run's pinned names of the address (an allowed host's), as the readers show it.
                refused = getattr(exc, "errno", None) == errno.ECONNREFUSED
                self.log({**record, **self.names_of(address), "event": "error", "error": f"connect: {exc}",
                          "stage": "connect", **upstream_failure(exc),
                          **({"reason": OWN_ADDRESS_REASON.format(address=address)}
                             if refused and sandbox_own_address(address) else {})})
                if self.probe is not None and getattr(exc, "errno", None) == errno.ECONNREFUSED:
                    self.probe.correct(address, port)  # (closed since dial first found it open: the next SYN is reset)
                client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                return
            server_first = b""
            if not first:
                # Nothing yet: either the server speaks first (SMTP, SSH, databases), or the client waits on
                # purpose. Whoever speaks first decides; a late client is classified like a prompt one.
                ready = wait_ready([client, upstream], (), IDLE_TIMEOUT)[0]
                if client in ready:
                    first = self.peek(client, wait=PEEK_TIMEOUT)
                    if not self.passthrough_allowed(first, address, port, record):
                        return
                    claimed, spoken_as = self.claimed_name(first)
                    listed = self.dns_listed(host=claimed, way="sni" if spoken_as == "tls" else "host") \
                        if claimed else None
                    if listed:  # (a name on a list of the human's: refused before a new name is asked about)
                        self.refuse(client, {**record, **self.origin(first), "event": "denied", **listed}, reset=True)
                        return
                    late = self.late_name(first, address, port, record, tracked)
                    if late and not tracked.get("named"):  # (judged as that of a client that spoke at once: said)
                        self.refuse_said(client, first, address, {**record, **self.origin(first), "event": "denied",
                                                                  "reason": late})
                        return
                    if late:  # (a name that is none of the run's hosts on an address open for them: as at once)
                        with contextlib.suppress(OSError):
                            client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                        self.log({**record, **self.origin(first), "event": "denied", "reason": late})
                        return
                elif upstream in ready:
                    upstream.settimeout(PEEK_TIMEOUT)
                    with contextlib.suppress(socket.timeout, OSError):
                        server_first = upstream.recv(256, socket.MSG_PEEK)
                else:
                    return
            spoken = LEADING_CRLF.sub(b"", first)
            if first and not server_first and first[:1] != b"\x16" and not HTTP_START.match(spoken) \
                    and self.ssh_refused(address, port) and wait_ready([upstream], (), PEEK_TIMEOUT)[0]:
                # Where SSH is refused, the server's first bytes count too: an SSH server sends its banner at once,
                # whatever the client sent first (a junk line before its own banner, which some servers skip).
                upstream.settimeout(PEEK_TIMEOUT)
                with contextlib.suppress(socket.timeout, OSError):
                    server_first = upstream.recv(256, socket.MSG_PEEK)
            if ssh_banner(first) or ssh_banner(server_first):
                reason = self.ssh_refused(address, port)
                if reason:
                    self.log({**record, "event": "denied", "protocol": "ssh", "reason": reason})
                    return
            kind, name = client_hello_sni(first)
            tracked["name"] = name if kind == "tls" else None
            listed = self.dns_listed(host=question_name(name), way="sni") if kind == "tls" and name else None
            if listed:
                with contextlib.suppress(OSError):
                    client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                self.log({**record, "event": "denied", **listed})
                return
            cut = self.allow().get("cut")
            if not cut_name_allows(cut, address, port, tracked["name"]):  # "api": the provider's name, not its CDN's
                with contextlib.suppress(OSError):
                    client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                self.log({**record, **({"host": name, "host_claimed": True} if kind == "tls" else {}), "event": "denied",
                          "reason": cut_reason(cut) + " (it names none of the model API's hosts)"})
                return
            if kind == "tls" and canary_sni(self, client, name, record):
                return
            upstream.settimeout(IDLE_TIMEOUT)
            client.settimeout(IDLE_TIMEOUT)
            plain = f"[{address}]:{port}" if ":" in address else f"{address}:{port}"
            if first and first_bytes_state(first) == "more":
                self.raw_or_denied(client, upstream, plain, record, "an incomplete TLS ClientHello, HTTP request line or "
                                   "SSH banner", started)
                return
            if kind == "tls":
                record["host"] = name
                # (by its name; a client that sends none - a target known by its address - by the address it dialled)
                if host_matches(name, self.no_inspect_hosts()) if name else \
                        address_matches(address, self.no_inspect_hosts()):
                    self.observe(Ruleset.request(name or f"{address}:{port}", "GET", "/", [], address), any_path=True)
                    counts = [0, 0]
                    relay(client, upstream, counts)
                    guard = self.__dict__.get("packages")
                    ecosystem = guard.ecosystem([name]) if guard is not None and name else None
                    if ecosystem:
                        # A registry's TLS passes unopened (--no-inspect, the start's or net allow's): the package
                        # guard sees none of its downloads - said in the record, once per run and host as a safeguard.
                        record["package"] = {"ecosystem": ecosystem, "unseen": True, "registry": name,
                                             **({"unseen_first": True} if guard.first(("unseen", name)) else {})}
                    self.log({**record, "event": "tls-passthrough", "bytes_out": counts[0], "bytes_in": counts[1],
                              "ms": int((time.monotonic() - started) * 1000)})
                    return
                self.intercept(client, upstream, name, address, record, started, port)
            elif HTTP_START.match(LEADING_CRLF.sub(b"", first)) and \
                    not LEADING_CRLF.sub(b"", first).startswith(b"PRI * HTTP/2"):
                origin = f"[{address}]:{port}" if ":" in address else f"{address}:{port}"
                self.exchange(Stream(client), client, upstream, "http", origin, record)
            elif LEADING_CRLF.sub(b"", first).startswith(b"PRI * HTTP/2"):
                self.raw_or_denied(client, upstream, plain, record, "HTTP/2 without TLS is not supported", started)
            elif server_first and not first and (port in HTTP_PORTS or self.has_http_rules(address)):
                # (relayed unread, the request after it passed the checks: now as parse safety for the server says)
                self.spoke_first(Stream(client), upstream, f"[{address}]:{port}" if ":" in address else f"{address}:{port}",
                                 record, port, started=started)
            elif first and (port in HTTP_PORTS or self.has_http_rules(address)):
                self.raw_or_denied(client, upstream, plain, record, f"neither HTTP nor TLS on port {port}", started)
            else:
                self.observe(Ruleset.request(f"[{address}]:{port}" if ":" in address else f"{address}:{port}", "GET",
                                             "/", [], address), any_path=True)
                counts, captured = [0, 0], CapturedRelay(self, port, capture_limit_of(self.config))
                relay(client, upstream, counts, **captured.hooks())  # (the bytes kept as they pass: runtime_16)
                self.log({**record, "event": "tcp", **captured.fields(record, first, server_first),
                          "bytes_out": counts[0], "bytes_in": counts[1], "ms": int((time.monotonic() - started) * 1000)})
        except Exception as exc:  # noqa: BLE001 - one broken connection must not stop the proxy
            self.log({**record, "event": "error", "error": f"{type(exc).__name__}: {exc}",
                      **(upstream_failure(exc) if isinstance(exc, OSError) else {})})
        finally:
            for sock in (client, upstream):
                if sock is not None and not getattr(sock, "parked", False):  # (parked: kept idle for reuse)
                    with contextlib.suppress(OSError):
                        sock.close()
            self.tls_notes.pop(number, None)
            self.untrack(number)  # its duplicates last: a reset the kill switch asked for goes out with them

    # -- the URL guard (proxy requests, URLs inside a request, relays, exfiltration services) --

    def guard_settings(self):
        """proxy.json's "url_guard": {"relays": [...], "exfil": [...], "strict": bool, "names": [...], "wildcards": [...]}."""
        found = self.config.get("url_guard")
        return found if isinstance(found, dict) else {}

    hosts_file = Path("/etc/hosts")  # the sandbox's pins, written by the host alone (read-only here): HostsPins

    def loopback_refusal(self, address, port):
        """Why a connection to ADDRESS:PORT is refused without a question, or None: the proxy's own port (15001) on the
        sandbox's loopback, which a client dialled directly - the firewall sends the proxy no other loopback
        destination than the host ports forwarded to the run, and an answer opens loopback only by those (the
        allow-list's "loopback"), so the question came again after every answer (the user's history, 2026-12-21)."""
        try:
            if not ipaddress.ip_address(address).is_loopback or int(port) != int(self.config.get("port", PROXY_PORT)) \
                    or allowed_destination(self.allow(), address, port):
                return None
        except (ValueError, TypeError):
            return None
        return (f"{printable_text(str(address), 60)}:{int(port)} is the connection proxy itself, on the sandbox's own "
                "loopback (a client dialled it directly): no answer opens it, so nobody is asked; a port of the host "
                "computer is reached with sandbox-ai net allow RUN --allow-host-port PORT")

    def named_only(self, address, port):
        """ADDRESS:PORT is open only as an address of the run's hosts - the allow-list's "https": what the released names
        resolved to, port 443 - and not as an address the human opened itself (--allow, --allow-tcp, a connection they
        allowed for the run, a forwarded port of the host, --egress-all-allow). Such an address is open for those
        NAMES: one address of a content delivery network serves thousands of sites, each with a certificate that
        verifies (the user's security check 2026-12-13, F1: `curl --resolve other.example:443:ADDRESS` reached any of
        them through an allowed host's address)."""
        allow = self.allow()
        try:
            ip = ipaddress.ip_address(address)
            if port != 443 or ip.is_loopback or allow.get("all"):
                return False
            if any(ip in ipaddress.ip_network(net, strict=False) for net in allow.get("nets", [])) or \
                    any(ip == ipaddress.ip_address(a) and port == p for a, p in allow.get("tcp", [])):
                return False
            return any(ip in ipaddress.ip_network(net, strict=False) for net in allow.get("https", []))
        except (ValueError, TypeError):
            return False

    def directly_open(self, address, port):
        """ADDRESS:PORT is an address the human opened itself (--allow-tcp, --allow-net, a connection they approved for
        the run or always; the complement of named_only) and not everything outbound (--egress-all-allow, a network of
        the whole internet), the host's loopback or one the human's single answer holds open: one where any server name
        asked for is a site of the address's own choosing (the user's security check 2026-12-13, F1b)."""
        allow = self.allow()
        try:
            ip = ipaddress.ip_address(address)
            if ip.is_loopback or allow.get("all"):
                return False
            nets = [ipaddress.ip_network(net, strict=False) for net in allow.get("nets", [])]
            if any(net.prefixlen == 0 for net in nets):
                return False
            return any(ip in net for net in nets) or \
                any(ip == ipaddress.ip_address(a) and port == p for a, p in allow.get("tcp", []))
        except (ValueError, TypeError):
            return False

    def name_gate(self, first, address, port, record, tracked, name=None):
        """The reason a connection (or, with NAME, a request's Host on it) to ADDRESS:PORT is refused, else None - the
        name a connection to an address the human opened itself asks for (the server name of TLS, the Host of plain HTTP,
        FIRST the bytes it began with): the address is theirs, but one address serves many sites, so a name that is no
        host of the run (released_name) and was not allowed on this connection is ASKED about once, as a question of
        its own (kind "name": once, run or always; the run's answers are the broker's). Where nothing asks (--ask off,
        everything outbound allowed) it passes - and RECORD names it ("address_name"), as for every connection of such an
        address. A connection without a name (raw TCP, SSH, TLS without SNI) is no concern of this."""
        if name is None:
            claimed, protocol = self.claimed_name(first)
            if protocol not in ("tls", "http"):
                return None
            name = claimed
        name = str(name or "").lower().rstrip(".")
        # (a connection the human allowed once is this connection, for the name its question showed: its address is
        # in no list, but another name in a later request's Host is a third site there all the same - asked about, as
        # on an address open for the run; review R4 of 0.2.85, P1)
        if not name or maybe_address(name) or not (self.directly_open(address, port) or tracked.get("once")):
            return None
        record.setdefault("address_name", printable_text(name, 253))
        if self.released_name(name) or name in tracked.setdefault("names", set()):
            return None
        key, value = self.decision_scope("address-names", address)
        if value == "allow":  # (address-names@ADDRESS=allow, the pentest profiles "everything": any name, recorded)
            record["address_name_decided"] = key
            return None
        if self.asker is None or self.config.get("ask_names") is False:
            return None
        # (of the kind address-names: an answer for the whole kind allows every new name on ADDRESS for the run)
        question = {"destination": record.get("destination") or f"{address}:{port}", "address": address, "port": port,
                    "name": printable_text(name, 253), "protocol": "tls" if first[:1] == b"\x16" else "http",
                    "category": "address-names", **self.asked_by(record),
                    # (on a connection allowed once, its address in no list: an answer holds for it alone - r2 L4)
                    **({"once_connection": True} if not self.directly_open(address, port) else {})}
        answer = self.asker("name", question)
        record["approval"] = approval_record(answer)
        if isinstance(answer, dict) and answer.get("decision") == "allow":
            tracked["names"].add(name)
            return None
        return (f"{address} is open because you opened it, and the name {printable_text(name, 253)} is new on it (one "
                f"address serves many sites): {not_approved(answer or {'reason': 'no answer'})}; every name there: "
                f"sandbox-ai approvals kinds RUN address-names@{address}=allow")

    @staticmethod
    def stranger_reason(address, name):
        """Why a connection to ADDRESS that asks for the server NAME (stranger) is refused."""
        return (f"{address} is open for the hosts this run allows, and {name} is none of them (one address serves many "
                "sites: a content delivery network's); the human allows it: sandbox-ai net allow RUN --allow-host "
                f"{name}")

    def late_name(self, first, address, port, record, tracked):
        """The reason a connection to ADDRESS:PORT whose client said nothing at first and names its server only now
        (FIRST: its bytes, read once the proxy had taken the server to speak first) is refused, else None - what a
        client that speaks at once meets: on an address open for the run's hosts alone the server name is one of them
        (stranger; nothing waits for a question here, the server is reached: the reason names the way), on an address
        the human opened itself a new name is asked about (name_gate). The name was judged from the bytes the proxy
        waited PEEK_TIMEOUT for: a client that sent its ClientHello a moment later was never asked for it, and reached
        any site of the address (review 0.2.80 f)."""
        if tracked.get("named"):
            name = self.stranger(first)
            if name and cut_name_allows(self.allow().get("cut"), address, port, client_hello_sni(first)[1]):
                return self.stranger_reason(address, name)
        return self.name_gate(first, address, port, record, tracked)

    def released_name(self, name):
        """NAME (a TLS server name, a Host header's) is a host this run may reach by its name: one the start released
        or allowed since (url_allowed's names, the rulesets' pins), the provider's, an --llm endpoint's or a key's
        host, or a name the host pinned during the run (/etc/hosts: `net allow --allow-host`, an answered lookup)."""
        host = str(name or "").lower().rstrip(".")
        if not host or maybe_address(host):
            return False
        try:
            if self.url_allowed(host) or self.strict_upstream(host) or host in self.rules.pinned:
                return True
            cut = self.allow().get("cut")  # (the kill switch at "api" names the model API's hosts itself)
            if isinstance(cut, dict) and isinstance(cut.get("api"), dict) and host in (cut["api"].get("names") or ()):
                return True
            with self.lock:
                pins = self.__dict__.get("hosts_pins")
                if pins is None or pins.path != Path(self.hosts_file):
                    pins = self.__dict__["hosts_pins"] = HostsPins(self.hosts_file)
                return host in pins()
        except Exception:  # noqa: BLE001 - a name that cannot be judged is no released one
            return False

    def stranger(self, first):
        """The server name the first bytes FIRST of a connection ask for (TLS) when it is no host of the run
        (released_name), else None - after NAMED_GRACE, in which the host may still pin a name it just answered a
        lookup for. A connection without a server name claims none."""
        kind, name = client_hello_sni(first or b"")
        if kind != "tls" or not name:
            return None
        deadline = time.monotonic() + NAMED_GRACE
        while not self.released_name(name):
            if time.monotonic() >= deadline:
                return printable_text(name, 253)
            time.sleep(0.1)
        return None

    def url_allowed(self, host, port=None, scheme="https"):
        """The run may reach HOST (a name or an address, lower case) at PORT: its allow-list holds it - the addresses and
        names the start opened and what was allowed since, the provider's hosts - or the run allows everything
        (--egress-all-allow). What the URL guard calls "a host this run may reach anyway"."""
        host = str(host or "").lower().rstrip(".").strip("[]")
        if not host:
            return False
        allow = self.allow()
        port = port or DEFAULT_PORTS.get(scheme, 443)
        if maybe_address(host):
            try:
                return allowed_destination(allow, str(ipaddress.ip_address(host)), port)
            except (ValueError, TypeError):
                return False
        if allow.get("all"):
            return True
        settings = self.guard_settings()
        if host_matches(host, [*settings.get("names", []), *self.config.get("providers", [])]) or \
                under_wildcard(host, [str(w).removeprefix("*.") for w in settings.get("wildcards", [])]):
            return True
        names = allow.get("names") if isinstance(allow.get("names"), dict) else {}
        pinned = names.get("pinned") if isinstance(names.get("pinned"), dict) else {}
        return host in pinned or under_wildcard(host, [w for w in names.get("wildcards") or [] if isinstance(w, str)])

    def guard_ask(self, rule, reason, category, host, inner, allow, url, method, authority, path, record, headers, target,
                  claim=None, extra=None):
        """The human's answer to a question the URL guard asks (kind "http", ruleset URL_GUARD_RULESET): about RULE for
        HOST (the server the request goes to, or the service), INNER (what it names: the proxy's inner host, the hosts of
        the embedded URLs) - the answer for the run covers the same host and inner host, as --decide would. ALLOW: the
        decision that allows it for every run. Everything the agent chose is escaped."""
        guard = {"rule": rule, "host": printable_text(host, 253), "inner": printable_text(inner, 600),
                 "allow": printable_text(allow, 300),
                 **{key: [{k: printable_text(str(v), 600) for k, v in item.items() if v is not None}
                          if isinstance(item, dict) else printable_text(str(item), 600) for item in value][:EMBED_FOUND]
                    if isinstance(value, list) else printable_text(str(value), 600) for key, value in (extra or {}).items()}}
        return self.http_ask({"rule": rule, "ruleset": URL_GUARD_RULESET, "reason": reason}, method, url, authority,
                             path or "/", None, {**self.asked_by(record), **({"host_header": claim} if claim else {})},
                             exact=[target, header(headers, "host")], more={"category": category, "guard": guard})

    def guard_value(self, kind, host):
        """(KEY, VALUE) the run holds for the URL guard's KIND and HOST (guard_scope over the run's decisions)."""
        return self.decision_scope(kind, host)

    def exfil_listed(self, host, way="sni"):
        """What a connection or request to HOST carries into its record when HOST is a service the run does not let
        its agent send things to (the exfil list) and the run's decisions do not allow it: {"reason", "rule", "ruleset",
        "host", "exfil"}; None where HOST is on no list, the run allows it (--decide exfil@HOST=allow, or exfil=allow-oob
        for a callback service), or asks about it where it can (the request's gate then asks)."""
        entry = self.exfil_list.find(host) if self.exfil_list else None
        if entry is None:
            return None
        key, value = self.guard_value("exfil", host)
        if value == "allow" or (value == "allow-oob" and entry.get("category") == "oob-callback"):
            return None
        if value == "ask" and way in ("sni", "host") and self.asker is not None and \
                not host_matches(host, self.no_inspect_hosts()):
            return None
        return {"reason": exfil_reason(host, entry, value == "ask", self.guard_settings().get("forbid", ())), "rule": "exfil", "ruleset": URL_GUARD_RULESET,
                "host": host, "exfil": {"category": entry.get("category"), "source": entry.get("source"), "decided": key}}

    def service_gate(self, hosts, path, method, url, authority, record, headers, target, claim, notes):
        """Why a request to one of HOSTS (the verified server's name, the Host header's) is refused as a use of an
        exfiltration service or a relay (the lists of the launcher's proxy.json; --decide exfil@HOST, relays@HOST), or
        None. A listed service the run allows passes: NOTES (the record's additions) say so. An "ask" is asked here."""
        for kind, rule, lister in (("exfil", "exfil", self.exfil_list), ("relays", "relay", self.relay_list)):
            if not lister:
                continue
            for host in hosts:
                entry = lister.find(host, path)
                if entry is None:
                    continue
                key, value = self.guard_value(kind, host)
                oob = kind == "exfil" and entry.get("category") == "oob-callback"
                info = {"host": host, **({"category": entry["category"]} if entry.get("category") else {}),
                        "source": entry.get("source"), "decided": key}
                if value == "allow" or (value == "allow-oob" and oob):
                    notes[rule] = {**info, "allowed_by": f"{key}={value}"}
                    break
                allow = "allow-oob" if oob else "allow"
                forbid = self.guard_settings().get("forbid", ())
                reason = exfil_reason(host, entry, value == "ask", forbid) if kind == "exfil" else relay_reason(host, entry,
                                                                                                         value == "ask", forbid)
                if value == "ask" and self.asker is not None:
                    answer = self.guard_ask(rule, reason, kind, host, host, f"--decide {kind}@{host}={allow}", url, method,
                                            authority, path, record, headers, target, claim,
                                            extra={"category_of": entry.get("category") or "", "source": entry.get("source")})
                    if answer.get("decision") == "allow":
                        notes[rule] = {**info, "approval": approval_record(answer)}
                        break
                    return GuardRefused(not_approved(answer, reason), rule, **{rule: info})
                return GuardRefused(reason, rule, **{rule: info})
        return None

    def proxy_gate(self, inner, method, origin, authority, claim, record, headers, target, url):
        """(refusal, notes): why the proxy request INNER (proxy_request_of: an absolute-form target, CONNECT) to the
        server ORIGIN is refused, or None where the run's decision proxy-requests@HOST (the server's name) lets it pass:
        allow-inner where the inner host is one the run may reach anyway, allow, or the human's answer to the question
        that ask raises. NOTES: what the record says of it (the inner destination, always)."""
        host = origin_host(origin)
        inside = inner.get("host")
        shown = f"{inner['scheme'] + '://' if inner.get('scheme') else ''}{inside or '?'}" + \
            (f":{inner['port']}" if inner.get("port") and inner["port"] != DEFAULT_PORTS.get(inner.get("scheme")) else "")
        notes = {"inner": record_text(printable_text(inner["url"], 500)), "inner_host": inside, "inner_port": inner.get("port"),
                 "form": inner["kind"]}
        listed = self.exfil_list.find(inside) if inside and self.exfil_list else None
        if listed is not None:  # (through a proxy to a paste site or a tunnel: refused whoever allowed the proxy)
            said, setting = self.guard_value("exfil", inside)
            if not (setting == "allow" or (setting == "allow-oob" and listed.get("category") == "oob-callback")):
                return GuardRefused(exfil_reason(inside, listed, False, self.guard_settings().get("forbid", ())), "exfil",
                                    exfil={"host": inside, "category": listed.get("category"),
                                           "source": listed.get("source"), "decided": said},
                                    proxy_request=notes), notes
        key, value = self.guard_value("proxy-requests", host)
        notes["decided"] = key
        if value == "allow":
            return None, notes
        reachable = inside is not None and self.url_allowed(inside, inner.get("port"), inner.get("scheme") or "https")
        if value == "allow-inner" and reachable:
            return None, notes
        notes["reachable"] = reachable
        # (allow-inner passes only a host the run may reach: for any other the value that lets it through is allow - which
        # then cannot see where things go - so that is what is named; never a way that was just tried)
        allow = "allow-inner" if reachable else "allow"
        reason = (f"proxy request {'asked about' if value == 'ask' else 'refused'}: this request asks {host} to forward it "
                  f"to {printable_text(shown, 300)}, which hides where it really goes"
                  + ("; that host is one this run may not reach, so the value allow-inner does not pass it"
                     if value == "allow-inner" else ""))
        reason += ". " + guard_unblock("proxy-requests", host, allow, self.guard_settings().get("forbid", ()))
        if not reachable and "proxy-requests" not in self.guard_settings().get("forbid", ()):
            reason += (f" (allow lets it forward to any host; to keep allow-inner, open the inner host first: "
                       f"sandbox-ai net allow RUN --allow-host {printable_text(inside or 'HOST', 253)})")
        if value == "ask" and self.asker is not None:
            answer = self.guard_ask("proxy-request", reason, "proxy-requests", host, inside or "", f"--decide "
                                    f"proxy-requests@{host}={allow}", redact_text(url), method, authority,
                                    "/", record, headers, target, claim,
                                    extra={"inner_url": notes["inner"], "reachable": "yes" if reachable else "no"})
            if answer.get("decision") == "allow":
                notes["approval"] = approval_record(answer)
                return None, notes
            return GuardRefused(not_approved(answer, reason), "proxy-request", proxy_request=notes), notes
        return GuardRefused(reason, "proxy-request", proxy_request=notes), notes

    def provider_request(self, scheme, origin, port, path, target, headers):
        """The request goes to the run's own model provider or its --llm server, to a model API the proxy knows by name
        (SPEND_HOSTS, EMBED_MODEL_HOSTS: reached by --allow-host or --api-key), to a code host's API (EMBED_API_HOSTS) or to
        a host the run holds a key or a token for (--api-key, --token-proxy, git logins): the agent's conversation and
        its pull requests' texts, which carry URLs and payloads as their words (never searched for embedded URLs or the
        attack patterns)."""
        host = secret_host(origin)
        return host_matches(host, self.config.get("providers", [])) or host in EMBED_API_HOSTS or \
            host in SPEND_HOSTS or host in EMBED_MODEL_HOSTS or self.credentialed(host) or \
            llm_endpoint(self.config.get("llm"), scheme, origin, port, path, target, anywhere=True) is not None or \
            model_api_endpoint(self.config.get("llm"), scheme, origin, port, path, headers, target) is not None

    def credentialed(self, host):
        """The proxy adds the human's key or token to requests to HOST (lower case): an --api-key host, a --token-proxy or
        git-login host (the start's and those given during the run)."""
        for entries in (self.config.get("api_keys"), added_api_keys(), self.config.get("git_tokens"), added_git_logins()):
            if any(isinstance(entry, dict) and str(entry.get("host") or "").lower().rstrip(".") == host
                   for entry in entries or ()):
                return True
        return False

    def dns_listed(self, host=None, address=None, way="sni"):
        """What a connection that names HOST or goes to ADDRESS carries into its record when a DNS blocklist the human
        ticked holds it ({"reason", "dns_list", "ruleset", "host"}); None when none does or the human lets it pass.
        Before anything is asked: no allow rule, no question, no certificate."""
        refused = self.connectors.refusal(host) if self.connectors is not None and host else None
        if refused:  # claude.ai's connectors are off: their MCP proxy, by its name (G-05), before anything else
            return {"reason": refused, "rule": "claude-connectors", "ruleset": "sandbox-ai", "host": question_name(host)}
        lists = self.dns_lists
        found, shown = (lists.find(host), host) if lists and host else (None, None)
        if lists and found is None and address:
            found, shown = lists.find_address(address), address
        if found is None:  # (not on the human's lists: the services the URL guard refuses, whoever allowed the host)
            return self.exfil_listed(host, way) if host else None
        return {**lists.refusal(found, shown, way), **({"host": host} if host else {})}

    def by_name_asks(self):
        """A connection to an address nobody released may pass by name in this run: the supervisor is there to decide
        (NameRelease), the setting address_by_name is not ask, and the run releases a name at all (the allow file's
        "names", which the supervisor writes)."""
        if self.who is None or self.config.get("address_by_name", "follow") not in ("follow", "verified"):
            return False
        allow = self.allow()
        names = allow.get("names")
        # (or an address is open for a name already - "Allow the name" opened it before the host's pin lands)
        return isinstance(names, dict) and bool(names.get("pinned") or names.get("wildcards")) or \
            bool(allow.get("by_name"))

    def released_claim(self, name, address, port):
        """None when NAME is no name the run releases for PORT (the allow file's "names": then nobody is asked and
        nothing waits), else how long to wait for the supervisor's verdict: BY_NAME_WAIT_KNOWN when ADDRESS lies next
        to an address NAME is pinned to (no lookup needed), else BY_NAME_WAIT."""
        if not name or port not in BY_NAME_PORTS:
            return None
        names = self.allow().get("names")
        names = names if isinstance(names, dict) else {}
        pinned = names.get("pinned") if isinstance(names.get("pinned"), dict) else {}
        wildcards = [w for w in names.get("wildcards") or [] if isinstance(w, str)]
        if name in pinned:
            known = [a for a in pinned[name] if isinstance(a, str)] if isinstance(pinned[name], list) else []
            with contextlib.suppress(ValueError):
                if NameRelease.near(address, known):
                    return BY_NAME_WAIT_KNOWN
            return BY_NAME_WAIT
        return BY_NAME_WAIT if under_wildcard(name, wildcards) else None

    def claimed_name(self, first):
        """(name, protocol) the first bytes FIRST of a connection claim: the TLS server name (protocol "tls") or the Host
        of plain HTTP ("http"), as a plain host name (question_name) or None; the protocol "ssh", "tls", "http" or
        "tcp". The agent's claim: never proof."""
        first = first or b""
        protocol = ("ssh" if first.startswith(b"SSH-") else "tls" if first[:1] == b"\x16"
                    else "http" if self.http_host(first) else "tcp")
        kind, sni = client_hello_sni(first)
        name = sni if kind == "tls" else self.http_host(first) if protocol == "http" else None
        return question_name(name), protocol

    def by_name_pass(self, name, protocol, address, port, record):
        """{"name", "proof", "released"} when the supervisor lets this connection to ADDRESS:PORT, which nobody
        released, pass because NAME is released for the run (NameRelease.decide; it opens the address for that name).
        The proof by certificate is made by intercept (a failure closes it), the Host check by exchange. None: asked
        or refused as before; RECORD keeps why not ("by_name_refused")."""
        if protocol not in ("tls", "http"):
            return None
        if protocol == "tls" and not host_matches(name, self.no_inspect_hosts()) and \
                by_name_allowed(self.allow(), address, port, name):
            # Open for NAME already (the human's "Allow the name" at this address, or an earlier proof there): it
            # passes by that name again without asking the supervisor - whose look at the host's resolver may not
            # find a CDN's address the human's own answer opened (S2, review 2026-12-20 B4/E2), and before the
            # host's pin lands there is no released name to ask about at all. The certificate is checked as on every
            # connection by name (intercept: one that does not prove NAME is closed, and the address for it).
            return {"name": name, "proof": "certificate", "released": "opened for it"}
        wait = self.released_claim(name, address, port)
        if wait is None:
            # (a name the run does not release: no request, no wait - as without the rule; one it releases, on
            # another port: said in the record, from the allow file's names, still without a request)
            if name and port not in BY_NAME_PORTS and self.released_claim(name, address, BY_NAME_PORTS[0]) is not None:
                record["by_name_refused"] = {"name": name, "why": f"{printable_text(name, 253)} is released for port "
                                                                  f"{BY_NAME_PORTS[0]} only: port {port} is asked or "
                                                                  "refused as any address nobody released"}
            return None
        answer = self.who.request("by-name", {"address": address, "port": port, "name": name, "protocol": protocol,
                                              "destination": record.get("destination")}).result(wait)
        if answer is None:
            record["by_name_refused"] = {"name": name, "why": f"the supervisor did not answer within {wait:g} s: "
                                                              "asked or refused as any address nobody released"}
            return None
        unopened = host_matches(name, self.no_inspect_hosts())
        if answer.get("pass") is True and answer.get("name") == name and answer.get("proof") in BY_NAME_PROOFS and \
                (answer["proof"] != "certificate" or protocol == "tls" and not unopened):
            return {"name": name, "proof": answer["proof"],
                    **({"released": printable_text(answer["released"], 260)} if answer.get("released") else {}),
                    **({"checked": answer["checked"]} if answer.get("checked") in ("near", "resolver", "anywhere", "domain") else {})}
        if isinstance(answer.get("why"), str):
            record["by_name_refused"] = {"name": name, "why": printable_text(answer["why"], 300)}
        return None

    @staticmethod
    def answered_name(answer, claimed):
        """{"name", "proof", "answered"} when the human allowed the NAME this connection claims (the question's name
        offer: answer "name"), else None."""
        if not isinstance(answer, dict) or answer.get("decision") != "allow" or not claimed or \
                answer.get("name") != claimed or answer.get("proof") not in BY_NAME_PROOFS:
            return None
        return {"name": claimed, "proof": answer["proof"], "answered": answer.get("scope", "once")}

    def by_name_host(self, record, scheme, port, headers):
        """Why a request on a connection that passed by name is refused, or None: its Host header must name that name
        (one certificate and one address serve many tenants of a CDN: no request to another one through it)."""
        by_name = record.get("by_name")
        if not isinstance(by_name, dict):
            return None
        name = by_name.get("name")
        values = [value for key, value in headers if key.lower() == "host"]
        if len(values) == 1 and host_agrees(values[0], {name}, port):
            return None
        given = printable_text(values[0], 300) if len(values) == 1 else "no single Host"
        return (f"the connection passed because its address proved to be {name} (address_by_name), so each of its "
                f"requests must name {name} as its Host; this one names {given}")

    def passthrough_allowed(self, first, address, port, record):
        """False (logged) for a ClientHello naming a --no-inspect host that ADDRESS does not serve."""
        kind, name = client_hello_sni(first)
        if kind != "tls" or not host_matches(name, self.no_inspect_hosts()):
            return True
        by_name = record.get("by_name")
        if isinstance(by_name, dict) and by_name.get("name") == name:  # (the host's resolver gave it this address)
            return True
        if self.serves_name(address, port, name):
            return True
        self.log({**record, "host": name, "host_claimed": True, "event": "denied",
                  "reason": f"{address} is not a server of {name}, so --no-inspect does not apply: the run has not "
                            f"pinned {name} to that address and its certificate does not prove it. Allow the host so "
                            f"that its addresses are pinned (sandbox-ai net allow RUN --allow-host {name}), or give "
                            f"the CA that signed its certificate (--upstream-ca {name}=FILE)"})
        return False

    def pinned_to(self, name, address, port):
        """True where the run pinned NAME to ADDRESS (its allowed hosts' addresses, from the start or allowed during the
        run: the rulesets' pins, the allow file's released names, an address opened by that name): the sandbox
        itself chose that address for that name - nothing about a certificate is needed to know it."""
        try:
            if address in self.rules.pinned.get(name, []):
                return True
        except (AttributeError, TypeError):
            pass
        allow = self.allow()
        names = allow.get("names") if isinstance(allow.get("names"), dict) else {}
        pinned = names.get("pinned") if isinstance(names.get("pinned"), dict) else {}
        if isinstance(pinned.get(name), list) and address in pinned[name]:
            return True
        return any(isinstance(entry, list) and len(entry) == 3 and entry[0] == address and entry[1] == port
                   and name in (entry[2] or []) for entry in allow.get("by_name") or [])

    def proven_origin(self, upstream, origin, record):
        """ORIGIN as the proxy knows the server for what a host is granted by its NAME - the privacy check's own hosts
        and pushes@HOST, a value's or a token's home in the secret guard, an "always" of a push: the name itself where
        its certificate verified, or where the run pinned it to this address (pinned_to: an allowed host's own address -
        the sandbox chose it for the name, as for --no-inspect); else, on a connection nobody verified (UPSTREAM is
        unverified_upstream's: the mirror with `curl -k`, untrusted-certs=allow), the address alone, as for a
        connection without a name. There the name is the agent's claim (its SNI) and the certificate anybody's: a
        token at home at github.com went to any server that said "github.com", and a push to one that named one of
        your own Git servers was never checked (review 0.2.80 a). The rules, the URL guard and the records go by the
        name as before."""
        if not getattr(upstream, "unverified", False) or is_address_origin(origin):
            return origin
        address, _, port = str(record.get("destination", "")).rpartition(":")
        address, port = address.strip("[]"), int(port) if port.isdigit() else 0
        if not address or self.pinned_to(origin_host(origin), address, port):
            return origin
        return f"[{address}]:{port}" if ":" in address else f"{address}:{port}"

    def serves_name(self, address, port, name):
        """True if ADDRESS:PORT is a server of NAME: the run pinned NAME to it (an allowed host's own address - a server
        whose certificate the system does not trust is the very case --no-inspect is for), or - a last resort - it proves it
        with a certificate that verifies (the system's CAs, the run's --upstream-ca): an unopened connection may not carry a
        name that belongs elsewhere (an SNI is the agent's claim: domain fronting). Answers are cached for a while."""
        import ssl
        if self.pinned_to(name, address, port):
            return True
        key = (address, port, name)
        with self.lock:
            cached = self.verified.get(key)
        if cached and cached > time.monotonic():
            return True
        try:
            # (how the proxy reaches a destination: CONNECT, as for the connection itself)
            with (getattr(self, "connect", None) or socket.create_connection)((address, port), timeout=15) as raw:
                with self.upstream_context(name, port).wrap_socket(raw, server_hostname=name):
                    pass
        except (OSError, ssl.SSLError, ValueError):
            return False
        with self.lock:
            now = time.monotonic()
            if len(self.verified) >= PROXY_VERIFIED:  # expired ones first, then the oldest
                self.verified = {k: until for k, until in self.verified.items() if until > now}
                while len(self.verified) >= PROXY_VERIFIED:
                    self.verified.pop(next(iter(self.verified)))
            self.verified[key] = now + PROXY_VERIFIED_SECONDS
        return True

    @staticmethod
    def http_host(data):
        """The Host header of a plain HTTP request at the start of DATA, or None."""
        match = re.search(rb"\r\nhost:[ \t]*([A-Za-z0-9.-]{1,253})", data or b"", re.I)
        return match[1].decode() if match else None

    def peek(self, client, wait=PEEK_TIMEOUT, complete=30.0):
        """The client's first bytes, once they show what it speaks (see first_bytes_state); b"" if it says
        nothing for WAIT seconds; what it sent so far if that stays incomplete for COMPLETE seconds more."""
        started, data = time.monotonic(), b""
        client.settimeout(0.05)
        while True:
            try:
                data = client.recv(16384, socket.MSG_PEEK)
                if not data:
                    return b""  # closed
            except (socket.timeout, BlockingIOError):
                pass
            elapsed = time.monotonic() - started
            if data and first_bytes_state(data) == "complete":
                return data
            if not data and elapsed >= wait:
                return b""
            if data and (elapsed >= wait + complete or peer_done(client)):
                return data  # (incomplete: refused as such) - a client that went away never sends the rest
            if data:
                time.sleep(0.05)

    def upstream_context(self, name, port):
        """How the real server is checked: against the system's CAs, an --llm endpoint also against its own CA."""
        import ssl
        for entry in self.config.get("llm") or []:
            if entry.get("ca") and entry["scheme"] == "https" and entry["port"] == port and entry["host"] == name.lower():
                with self.lock:
                    contexts = self.__dict__.setdefault("llm_contexts", {})
                    if entry["name"] not in contexts:
                        context = ssl.create_default_context(cafile=self.upstream_cafile)
                        context.load_verify_locations(cadata=entry["ca"])
                        context.set_alpn_protocols(["http/1.1"])
                        contexts[entry["name"]] = context
                    return contexts[entry["name"]]
        pems = self.upstream_cas(name)
        if pems:  # --upstream-ca: the system's CAs and those the human gave for this host
            key = hashlib.sha256("\0".join(pems).encode()).hexdigest()
            with self.lock:
                contexts = self.__dict__.setdefault("ca_contexts", {})
                if key not in contexts:
                    context = ssl.create_default_context(cafile=self.upstream_cafile)
                    for pem in pems:
                        context.load_verify_locations(cadata=pem)
                    context.set_alpn_protocols(["http/1.1"])
                    while len(contexts) >= 32:
                        contexts.pop(next(iter(contexts)))
                    contexts[key] = context
                return contexts[key]
        return self.upstream

    def upstream_cas(self, name):
        """The CA certificates (PEM texts) --upstream-ca gave for NAME: the start's (proxy.json "upstream_ca":
        {HOST: PEM}) and what `net allow --upstream-ca` gave during the run (the allow file's "tls"). Each is checked
        in addition to the system's CAs; none leaves the proxy's side."""
        found = []
        for source in (self.config.get("upstream_ca"), (self.allow().get("tls") or {}).get("upstream_ca")):
            if isinstance(source, dict):
                found += [pem for pattern, pem in sorted(source.items())
                          if isinstance(pem, str) and host_matches(name, [str(pattern).lower()])]
        return list(dict.fromkeys(found))

    def no_inspect_hosts(self):
        """The hosts whose TLS passes unopened: the start's --no-inspect and what `net allow --no-inspect` added during
        the run (the allow file's "tls": new connections only)."""
        added = (self.allow().get("tls") or {}).get("no_inspect")
        return [*self.config.get("no_inspect", []), *[h for h in added or [] if isinstance(h, str)]]

    def prove(self, record, address, port, name, ok):
        """Tell the supervisor whether the certificate of a connection the human approved is valid for the
        server name the agent sent: what lets "Allow always" remember the name instead of the address."""
        approval = record.get("approval")
        if name and self.who is not None and isinstance(approval, dict) and approval.get("decision") == "allow":
            self.who.send("verified", {"address": address, "port": port, "name": name, "ok": bool(ok)})

    def strict_upstream(self, host, port=None):
        """HOST (lower case) is a server whose certificate is always checked, never mirrored or allowed without it: the
        run's model provider, an --llm endpoint (it has its own --ca), a host the proxy holds a key or a token for (what it
        adds on the wire goes only to a server it verified)."""
        return host_matches(host, self.config.get("providers", [])) or \
            any(isinstance(entry, dict) and str(entry.get("host") or "").lower() == host
                for entry in self.config.get("llm") or []) or self.credentialed(host)

    def unverified_context(self):
        """The TLS context of the proxy's second connection to a server whose certificate did not verify: nothing is
        checked (the program's own check, or the human's decision, stands in for it), and what an old server speaks is
        taken (legacy_settings: never the model provider's, unverified_upstream)."""
        import ssl
        with self.lock:
            context = self.__dict__.get("unverified_tls")
            if context is None:
                context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
                context.set_alpn_protocols(["http/1.1"])
                self.__dict__["unverified_tls"] = self.legacy_settings(context)
        return context

    @staticmethod
    def legacy_settings(context):
        """CONTEXT (returned) taking what an old server speaks: TLS 1.0 and 1.1, every cipher with authentication, short
        keys and SHA-1 (LEGACY_CIPHERS), legacy renegotiation. For a target only, never a strict_upstream host."""
        import ssl
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            context.minimum_version = ssl.TLSVersion.TLSv1
        context.set_ciphers(LEGACY_CIPHERS)
        context.options |= OP_LEGACY_SERVER_CONNECT
        return context

    def legacy_context(self, name):
        """The verified TLS context of the proxy's second handshake with a target whose first failed for its protocol, its
        ciphers or the strength of its key (legacy_handshake): the same CAs - the system's, --upstream-ca's for NAME -
        with legacy_settings. The certificate is checked as on the first."""
        import ssl
        pems = self.upstream_cas(name)
        key = hashlib.sha256("\0".join(pems).encode()).hexdigest()
        with self.lock:
            contexts = self.__dict__.setdefault("legacy_contexts", {})
            if key not in contexts:
                context = ssl.create_default_context(cafile=self.upstream_cafile)
                for pem in pems:
                    context.load_verify_locations(cadata=pem)
                context.set_alpn_protocols(["http/1.1"])
                while len(contexts) >= 32:
                    contexts.pop(next(iter(contexts)))
                contexts[key] = self.legacy_settings(context)
            return contexts[key]

    def legacy_handshake(self, exc, address, port, name, record):
        """The server (verified, marked legacy) of a second handshake with a target whose first ended with EXC for its
        protocol, its ciphers or a key too short for OpenSSL's default level - with legacy_context, on a new connection;
        EXC raised again where that does not apply (the model provider, an --llm endpoint, a host the proxy holds a key
        for: modern TLS only; a certificate that failed for anything else): None, the caller raises it (never raised
        here: its traceback would hold this frame, and the frame the exception - the agent's socket kept until the
        garbage collector runs). What the second ends with is raised, marked "legacy_tried"."""
        import ssl
        host = (name or address).lower()
        weak_key = isinstance(exc, ssl.SSLCertVerificationError) and getattr(exc, "verify_code", None) in WEAK_KEY_CODES
        if self.strict_upstream(host, port) or (isinstance(exc, ssl.SSLCertVerificationError) and not weak_key) or \
                not isinstance(exc, (ssl.SSLError, ConnectionResetError)):
            return None
        del exc
        raw = self.connect((address, port), timeout=30)
        with self.lock:
            entry = self.live.get(record.get("connection"))
        if entry is not None:
            self.track_upstream(entry, raw)
        no_delay(raw)
        try:
            server = self.legacy_context(host).wrap_socket(raw, server_hostname=name or address)
        except (ssl.SSLError, OSError) as again:
            again.legacy_tried = True
            with contextlib.suppress(OSError):
                raw.close()
            raise
        server.legacy = True
        with self.lock:  # (its next connections go straight to the legacy settings: intercept; the oldest go first)
            targets = self.__dict__.setdefault("legacy_targets", {})
            targets.pop((address, port, host), None)
            while len(targets) >= LEGACY_TARGETS:
                targets.pop(next(iter(targets)))
            targets[(address, port, host)] = True
        return server

    def tls_facts(self, server, der):
        """What the server of SERVER (its certificate DER) negotiated and what is weak in it - SHA-1, a short key, an old
        protocol, a weak cipher: the record's "upstream_tls" (the interception hides it from the program)."""
        details = self.revocation_check().details(der)
        cipher = server.cipher() or (None, None, None)
        weak = list(details["weak"])
        if server.version() in ("SSLv3", "TLSv1", "TLSv1.1"):
            weak.append(f"{server.version()} protocol")
        if cipher[0] and (WEAK_CIPHER.search(cipher[0]) or (cipher[2] or 128) < 128):
            weak.append(f"cipher {cipher[0]}")
        return {"version": server.version(), "cipher": cipher[0], "bits": cipher[2],
                **{field: details[field] for field in ("signature", "key") if field in details}, "weak": weak,
                **({"legacy": True} if getattr(server, "legacy", False) else {})}

    def revocation_check(self):
        """The proxy's RevocationCheck: made at its first use (its working files in the run's directory; its fetches are
        records of the connection log)."""
        with self.lock:
            found = self.__dict__.get("revocations")
            if found is None:
                found = self.__dict__["revocations"] = RevocationCheck(self.run_dir / "revocation", log=self.log,
                                                                       context=self.upstream)
        return found

    @staticmethod
    def verified_chain(server):
        """[DER, ...] of the chain the proxy verified for SERVER (the certificate first), or [] where Python gives none."""
        import ssl
        with contextlib.suppress(AttributeError, ssl.SSLError, ValueError, TypeError):
            if hasattr(server, "get_verified_chain"):
                return [bytes(item) for item in server.get_verified_chain()]
            return [item.public_bytes(ssl._ssl.ENCODING_DER) for item in server._sslobj.get_verified_chain()]
        return []

    def revocation_failure(self, server, host, address, port, record):
        """None where the certificate of SERVER (a connection the proxy verified) stands, else the SSLCertVerificationError
        it ends with: the CA withdrew it (OCSP, CRL: RevocationCheck), or - hard-fail (revocation@HOST=hard) or a must-staple
        certificate - nobody could say it did not. RECORD gets "revocation" (what was found, or why nothing was asked) and
        "upstream_tls" (what the server negotiated and what is weak in it: SHA-1, a short key, an old protocol - the
        interception hides these from the program). The model provider, an --llm endpoint and a host the proxy holds a key
        for are checked under hard only: soft never holds them up."""
        import ssl
        try:
            der = server.getpeercert(True)
        except (ssl.SSLError, OSError, ValueError):
            return None
        if not der:
            return None
        check = self.revocation_check()
        shown = self.tls_facts(server, der)
        record["upstream_tls"] = shown
        notes = self.tls_notes.get(record.get("connection"))
        if isinstance(notes, dict) and isinstance(notes.get("upstream"), dict):
            notes["upstream"].update({field: shown[field] for field in ("signature", "key", "weak") if field in shown})
        key, mode = self.guard_value("revocation", host)
        if mode == "off" or (mode != "hard" and self.strict_upstream(host, port)):
            record["revocation"] = {"status": "not checked", "decided": key, "why": f"{key}=off" if mode == "off" else
                                    "the model provider and the hosts the proxy holds a key for are held up by it only "
                                    f"under revocation@{host}=hard"}
            return None
        chain = self.verified_chain(server)
        if len(chain) == 1:
            record["revocation"] = {"status": "not checked", "decided": key, "why": "the certificate is its own trust anchor"}
            return None
        private = True
        with contextlib.suppress(ValueError):
            private = not ipaddress.ip_address(address).is_global
        found = check.status(der, chain[1] if chain else None, private,
                             {"host": host, "connection": record.get("connection")})
        record["revocation"] = {**found, "decided": key, "mode": mode}
        if isinstance(notes, dict) and isinstance(notes.get("upstream"), dict):
            notes["upstream"]["revocation"] = {name: found[name] for name in ("status", "method", "why", "reason") if name in found}
        if found["status"] == "revoked":
            at = f", since {found['revoked_at']}" if found.get("revoked_at") else ""
            why = f"revoked ({printable_text(found.get('reason') or 'unspecified', 40)}{at})"
        elif found["status"] == "unknown" and (mode == "hard" or found.get("must_staple")):
            why = "revocation unknown (" + ("must-staple, and the proxy sees no stapled response: " if found.get("must_staple")
                                            and mode != "hard" else "") + printable_text(found.get("why") or "no answer", 300) + ")"
        else:
            return None
        failure = ssl.SSLCertVerificationError(1, f"certificate {why}")
        failure.revocation_why, failure.revocation = why, record["revocation"]
        return failure

    def unverified_upstream(self, exc, address, port, name, record):
        """(SERVER, ALLOWED, FACTS) where the server's certificate did not verify (EXC) and the proxy carries on anyway, or
        None (the connection ends as it did: a connection that passed by a proven name, the model provider, an --llm
        endpoint, a host the proxy holds a key for, a server that cannot be reached again). SERVER is a second connection,
        unverified, never kept for another one (a rule of the URL guard's, never a way to a verified server): the program
        is given a certificate of the session CA where the run allows this host's untrusted certificates
        (untrusted-certs, or the human's answer to its question), else one of the mirror CA - which nothing trusts, so a
        program that checks fails as it would on the server itself, and one that does not (curl -k) is inspected as
        any. RECORD says so, with the certificate."""
        import ssl
        host = (name or address).lower()
        by_name = record.get("by_name")
        # (one that passed by a name below a domain the human allowed: the domain allow wins - as any allowed host's)
        if isinstance(by_name, dict) and by_name.get("checked") != "domain" or \
                self.strict_upstream(host, port) and not self.untrusted_lifted(host):
            return None
        why = certificate_failure(exc)
        try:
            raw = self.connect((address, port), timeout=30)
        except OSError:
            return None
        with self.lock:
            entry = self.live.get(record.get("connection"))
        if entry is not None:
            self.track_upstream(entry, raw)
        no_delay(raw)
        try:
            server = self.unverified_context().wrap_socket(raw, server_hostname=name or address)
            der = server.getpeercert(True)
        except (ssl.SSLError, OSError, ValueError) as again:
            exc.unverified_failed = printable_text(str(again), 300)  # (the hint says it: its TLS, not the certificate)
            with contextlib.suppress(OSError):
                raw.close()
            return None
        server.unverified = True  # (never kept idle for the next connection, never resumed: pool_park, remember_session)
        facts = certificate_facts(der) if der else {}
        with contextlib.suppress(Exception):
            if der:
                record["upstream_tls"] = self.tls_facts(server, der)
        key, value = self.guard_value("untrusted-certs", host)
        approval = None
        if value == "ask":
            answer = self.guard_ask(
                "untrusted-certs", f"the certificate of {host} is not trusted ({why})", "untrusted-certs", host, host,
                f"--decide untrusted-certs@{host}=allow", f"https://{host}/", "TLS", host, "/", record, [], "/", None,
                extra={"why": why, **{k: facts[k] for k in ("subject", "issuer", "not_before", "not_after", "sha256")
                                      if k in facts}})
            approval = approval_record(answer)
            value = "allow" if answer.get("decision") == "allow" else "deny"
        allowed = value in UNTRUSTED_ALLOWS
        record["upstream_certificate"] = {"verified": False, "why": why, "decided": key,
                                          "allowed" if allowed else "mirrored": True, "certificate": facts,
                                          **({"approval": approval} if approval else {}),
                                          **({"revocation": exc.revocation} if getattr(exc, "revocation", None) else {})}
        if not allowed:
            lifts = (f"the human can lift it for {host}: sandbox-ai approvals kinds RUN untrusted-certs@{host}=allow "
                     f"(a certificate the session CA signs: no -k needed), sandbox-ai net allow RUN --upstream-ca "
                     f"{host}=FILE (verified against that CA), or --no-inspect {host} (unopened)"
                     + (f"; revocation@{host}=soft lets a status nobody could give pass, revocation@{host}=off asks nobody"
                        if getattr(exc, "revocation", None) else ""))
            self.log({**{k: v for k, v in record.items() if k != "upstream_certificate"},
                      "event": "tls-upstream-failed", "error": str(exc), **upstream_failure(exc), "host": host,
                      "mirrored": True, "why": why, "certificate": facts, "hint": lifts})
        return server, allowed, facts


class CapHeader(ctypes.Structure):
    _fields_ = [("version", ctypes.c_uint32), ("pid", ctypes.c_int)]


class CapData(ctypes.Structure):
    _fields_ = [("effective", ctypes.c_uint32), ("permitted", ctypes.c_uint32), ("inheritable", ctypes.c_uint32)]


def clear_inheritable_capabilities(libc=None):
    """Empty this process's inheritable and ambient capability sets (lowering them needs no privilege). setresuid()
    to another user empties the effective, permitted and ambient sets but never the inheritable one, which a backend
    may hand over full (bubblewrap 0.13: CapInh=000001ffffffffff) - proxy_confined refuses a proxy that kept it."""
    libc = libc or ctypes.CDLL(None, use_errno=True)
    libc.prctl(47, 4, 0, 0, 0)  # PR_CAP_AMBIENT, PR_CAP_AMBIENT_CLEAR_ALL (an old kernel without it has none)
    header = CapHeader(0x20080522, 0)  # _LINUX_CAPABILITY_VERSION_3
    data = (CapData * 2)()
    if libc.capget(ctypes.byref(header), data) != 0:
        raise OSError(ctypes.get_errno(), "capget failed while the inheritable capabilities were emptied")
    for half in data:
        half.inheritable = 0
    if libc.capset(ctypes.byref(header), data) != 0:
        raise OSError(ctypes.get_errno(), "the inheritable capabilities could not be emptied")


def drop_to_proxy_user(settings=None):
    """No capabilities, groups or privilege gain from here on: the proxy reads what agents send. The bounding set
    goes first (while this process may still drop it), then the inheritable and ambient sets, the groups and the
    user - which empties the effective and permitted sets -, its memory is no other process's to read, and it gets the filter of a sandbox's processes
    (proxy_confined; SETTINGS: isolation_settings, read while the session's configuration can still be read)."""
    libc = ctypes.CDLL(None, use_errno=True)
    for capability in range(64):  # PR_CAPBSET_DROP (not taken above the kernel's last capability, nor without
        libc.prctl(24, capability, 0, 0, 0)  # CAP_SETPCAP: proxy_confined looks at what is left)
    clear_inheritable_capabilities()  # (setresuid below leaves the inheritable set as it is)
    os.setgroups([])
    os.setresgid(PROXY_UID, PROXY_UID, PROXY_UID)
    os.setresuid(PROXY_UID, PROXY_UID, PROXY_UID)
    libc.prctl(4, 0, 0, 0, 0)  # PR_SET_DUMPABLE: the session CA's key is in this process's memory
    if libc.prctl(38, 1, 0, 0, 0) != 0:  # PR_SET_NO_NEW_PRIVS
        raise OSError(ctypes.get_errno(), "Cannot set no_new_privs for the proxy")
    if SANDBOX_PROCESS:
        proxy_confined(settings if settings is not None else isolation_settings({}))


def proxy_listeners(port=PROXY_PORT):
    """Listening sockets on 127.0.0.1 and ::1 (where IPv6 exists) for the redirected connections."""
    listeners = []
    for family, address in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            sock = socket.socket(family, socket.SOCK_STREAM)
        except OSError:
            continue
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((address, port))
            sock.listen(128)
        except OSError:
            sock.close()
            if family == socket.AF_INET:
                raise
            continue
        listeners.append(sock)
    return listeners


def stdin_is_pipe(fd=0):
    try:
        return (os.fstat(fd).st_mode & 0o170000) == 0o010000  # S_IFIFO
    except OSError:
        return False


def exit_on_eof(stream, exit=os._exit):
    """Exit once STREAM (the proxy's stdin, a pipe from the supervisor) is closed or fails."""
    with contextlib.suppress(OSError, ValueError):
        while stream.read(4096):
            pass
    exit(0)


def log_tor_browser(server, config):
    """With Tor Browser (--browser torbrowser; proxy.json "tor_browser"): once at the start, the connection log says
    that its connections pass this proxy by - straight to Tor's SocksPort, not inspected, not logged one by one."""
    found = config.get("tor_browser")
    if not isinstance(found, dict):
        return False
    port = found.get("socks_port")
    server.log(tor_browser_record(port if isinstance(port, int) and not isinstance(port, bool) and 0 < port < 65536
                                  else None))
    return True


def tor_browser_record(port):
    """The connection log's one record of Tor Browser (its SocksPort PORT, or None): written by the proxy at a start
    with it (log_tor_browser), by the supervisor for one started while the run goes on (component_control)."""
    return {"event": "tor-browser", "inspected": False, "socks": f"127.0.0.1:{port}" if port else None,
            "note": "Tor Browser, not inspected: its connections go straight to Tor's SocksPort, past this proxy - "
                    "not logged one by one, not seen by the privacy check, no approvals or canaries; the kill "
                    "switch still stops them"}


def checker_env():
    """The environment of the privacy checkers: TMPDIR is PUSH_CHECK_DIR, made empty and the checker user's alone (the
    agent's sandbox hides it: firejail_command), where a pushed pack is indexed and read."""
    shutil.rmtree(PUSH_CHECK_DIR, ignore_errors=True)
    PUSH_CHECK_DIR.mkdir(mode=0o700, parents=True)
    PUSH_CHECK_DIR.chmod(0o700)
    return {"PATH": base_env()["PATH"], "HOME": "/nonexistent", "LANG": "C.UTF-8", "TMPDIR": str(PUSH_CHECK_DIR)}


def proxy_main(log_fd, ready_fd, ask_fd=None, asking=True):
    """The proxy process: CA, listeners and push checker as root, then the proxy user for the rest. ASK_FD is
    the channel to the supervisor: questions (approvals, unless ASKING is False) and which process a
    connection belongs to."""
    config = json.loads((PROXY_DIR / "proxy.json").read_text())
    create_ca(PROXY_RUN, CA_DIR)
    listeners = proxy_listeners(int(config.get("port", PROXY_PORT)))
    checker = None
    if config.get("push_check"):
        # The checker reads the workspaces as their owner, without any capability; nothing it is sent
        # comes from the network unchecked. A pushed pack it indexes in a folder the agent cannot see (checker_env).
        checker = subprocess.Popen(DROP_ALL + [*SUPERVISOR_PYTHON, str(PROXY_DIR / "privacy.py"), "serve",
                                               str(PROXY_DIR / "push.json")],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd="/", env=checker_env())
    text_checker, precheck = None, None
    if config.get("push_check"):
        # The publish check's (and the agent's pre-check's) own checker: the same program and rules as the push
        # checker, so that a long push check never holds up an issue, nor an issue a push.
        text_checker = subprocess.Popen(DROP_ALL + [*SUPERVISOR_PYTHON, str(PROXY_DIR / "privacy.py"), "serve",
                                                    str(PROXY_DIR / "push.json")],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd="/",
                                        env={"PATH": base_env()["PATH"], "HOME": "/nonexistent", "LANG": "C.UTF-8",
                                             "TMPDIR": str(PUSH_CHECK_DIR)})
        precheck = precheck_listener()  # the agent's sandbox-ai-privacy-check (bound while this process may)
    allow = PROXY_RUN / "allow.json"  # `sandbox-ai net` changes it through the supervisor
    allow.write_text(json.dumps(config.get("allow", {})))
    allow.chmod(0o644)
    config["allow_file"] = str(allow)
    config["taint_file"] = str(PROXY_RUN / "taint.json")  # written by the supervisor (Taint)
    config["resources_file"] = str(PROXY_RUN / LLM_RESOURCES_MIRROR)  # written by the supervisor (McpRelays)
    config["rules_file"] = str(PROXY_RUN / RELOADED_RULES)  # written by the supervisor (RunRules)
    for root, dirs, files in os.walk(PROXY_RUN):
        for name in [*dirs, *files]:
            os.chown(os.path.join(root, name), PROXY_UID, PROXY_UID)
    os.chown(PROXY_RUN, PROXY_UID, PROXY_UID)
    # The package guard's lists of malicious packages (the launcher's read-only mount): opened here, while this
    # process may read them; mapped, so they cost the proxy no memory of its own.
    package_lists = open_package_lists(copy=config["packages"].get("copy")) \
        if isinstance(config.get("packages"), dict) else None
    dns_lists = DnsBlocklists(config["dns_lists"]) if isinstance(config.get("dns_lists"), dict) else None
    # The HTTP/3 gateway's spawner, while this process may still change users: it becomes QUIC_UID (runtime_18_quic).
    spawner = quic_spawner() if isinstance(config.get("quic"), dict) and quic_ready(QUIC_EXTRAS) else None
    drop_to_proxy_user(isolation_settings())
    if stdin_is_pipe():  # started by the supervisor (start_proxy), which stops it by closing the pipe
        threading.Thread(target=exit_on_eof, args=(sys.stdin.buffer,), daemon=True).start()
    waits = config.get("ask_timeout")  # (--ask-timeout: the supervisor's question waits this long)
    waits = waits if isinstance(waits, int) and not isinstance(waits, bool) and 0 < waits <= ASK_TIMEOUT_RANGE[1] \
        else APPROVAL_SECONDS
    channel = AskChannel(socket.socket(fileno=ask_fd), timeout=waits + 10) if ask_fd is not None else None
    server = ProxyServer(config, log_fd, checker, run_dir=PROXY_RUN, asker=channel if asking else None, who=channel,
                         package_lists=package_lists, dns_lists=dns_lists)
    server.text_checker = TextChecker(text_checker) if text_checker is not None else None
    if precheck is not None and server.text_checker is not None:
        threading.Thread(target=Precheck(server).serve, args=(precheck,), daemon=True).start()
    log_tor_browser(server, config)
    traffic_fd = os.environ.get(LLM_TRAFFIC_ENV, "")
    if isinstance(config.get("traffic"), dict) and traffic_fd.isdigit():
        # The LLM traffic log: records go to the supervisor over this pipe (it writes the log directory).
        server.traffic = LlmTraffic(config["traffic"], int(traffic_fd), server.logged_secrets)
    spend_fd = os.environ.get(SPEND_ENV, "")
    if isinstance(config.get("spend"), dict):
        # What the run's model requests cost, its budgets; the log goes to the supervisor's descriptor.
        server.spend = SpendMeter(config["spend"], int(spend_fd) if spend_fd.isdigit() else None,
                                  PROXY_RUN / SPEND_CONTROL)
    # The bytes of the connections that are no HTTP (runtime_16): to the run's capture file, which the supervisor opened.
    server.capture_file = proxy_capture_file(config)
    server.serve(listeners)
    # The UDP relay (--allow-udp, sandbox-ai net allow --allow-udp): the run's UDP pairs, recorded (runtime_17).
    server.udp_relay = start_udp_relay(server)
    quic_serve(server, config, spawner=spawner)  # (HTTP/3 through the gateway where proxy.json asks: stage 2)
    if config.get("dial_first") and channel is not None:  # (the firewall's chain "probe" waits for its dials)
        server.probe = SynProbe(server, channel.send)
        threading.Thread(target=server.probe.run, args=(server.stopped,), name="dial-first", daemon=True).start()
    # Freed memory back to the system every half minute, its TLS contexts dropped if it grows large anyway (the
    # supervisor's guard; no records: this user writes no control directory).
    def drop_contexts():
        with server.lock:
            server.contexts.clear()
    memory_shedder("proxy tls contexts", drop_contexts)
    MemoryGuard(None, trace=False).start(threading.Event())
    os.write(ready_fd, b"1")
    os.close(ready_fd)
    return server.wait()


def run_names(cfg, network, proxy_config, mode, broker=None, canaries=None):
    """The run's NameRelease (an address released because its name is): config.json's "address_by_name", the run's
    pins (/etc/hosts) and wildcards (the start's and those of `sandbox-ai net allow`), its security mode (changed in
    place by `sandbox-ai mode`), the host's resolver through the approvals directory (only where the launcher watches
    it: a run that asks), its canaries. The broker offers the NAME in its connection questions."""
    confirmed = {str(v).lower() for v in cfg.get("shared_wildcards", []) or [] if isinstance(v, str)}
    starting = set()
    for value in cfg.get("wildcards", []) or []:
        with contextlib.suppress(ValueError):
            starting.add(wildcard_suffix(value, shared_ok=str(value).lower() in confirmed))

    def wildcards():
        with WILDCARDS_LOCK:
            return starting | WILDCARDS
    directory = CONTROL_DIR / "approvals"
    resolve = HostLookups(directory) if broker is not None and directory.is_dir() else None
    canary = (lambda name: bool(canaries.names.name(name))) if canaries is not None else None
    pending = frozenset(str(v).lower() for v in cfg.get("pending_hosts", []) or [] if isinstance(v, str))
    names = NameRelease(network, setting=cfg.get("address_by_name", "verified"), wildcards=wildcards,
                        no_inspect=proxy_config.get("no_inspect", []), mode=mode, resolve=resolve, canary=canary,
                        pending=pending)
    if broker is not None:
        broker.names, names.broker = names, broker  # (its denies hold for what passes by name too: r2 L2)
    return names


def start_proxy(cfg, broker=None, who=None, taint=None, names=None, probes=None):
    """Start the proxy before the agent and make the agent's TLS libraries trust the session CA. With a
    BROKER the proxy gets a channel to put questions to it (approvals), with WHO (an Attribution) one to ask
    which process a connection belongs to; the same channel, which also brings dial first's answers to PROBES (a
    ProbeResults)."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_CLOEXEC", 0)
    log_fd = os.open(LOG_DIR / cfg["log"], flags, 0o600) if LOG_DIR.is_dir() else os.open(os.devnull, os.O_WRONLY)
    ready_r, ready_w = os.pipe()
    mine, theirs = socket.socketpair() if broker is not None or who is not None or taint is not None or \
        names is not None or probes is not None else (None, None)
    traffic = start_traffic_log(cfg)
    spend = open_spend_log(cfg)
    capture = open_capture_file(cfg)  # (the bytes of the connections that are no HTTP: runtime_16)
    try:
        ask = [str(theirs.fileno()), *([] if broker is not None else ["--no-ask"])] if theirs else []
        env = {**base_env(), **({LLM_TRAFFIC_ENV: str(traffic)} if traffic is not None else {}),
               **({SPEND_ENV: str(spend)} if spend is not None else {}),
               **({CAPTURE_ENV: str(capture)} if capture is not None else {})}
        # stdin is how the proxy is stopped: it runs as its own user, which the supervisor may not signal
        # (Podman gives it no CAP_KILL); it exits when the pipe closes.
        process = subprocess.Popen([*SUPERVISOR_PYTHON, "/sandbox/runtime.py", "--internal-proxy", str(log_fd),
                                    str(ready_w), *ask],
                                   pass_fds=(log_fd, ready_w, *([theirs.fileno()] if theirs else []),
                                             *([traffic] if traffic is not None else []),
                                             *([spend] if spend is not None else []),
                                             *([capture] if capture is not None else [])),
                                   env=env, stdin=subprocess.PIPE)
        os.close(ready_w)
        ready_w = -1
        deadline = time.monotonic() + 30
        while not wait_ready([ready_r], (), 0.2)[0]:
            if process.poll() is not None or time.monotonic() > deadline:
                stop_process(process)
                raise RuntimeError("The connection proxy did not start (see its error above)")
        if os.read(ready_r, 1) != b"1":
            stop_process(process)
            raise RuntimeError("The connection proxy did not start (see its error above)")
    finally:
        os.close(log_fd)
        os.close(ready_r)
        if ready_w >= 0:
            os.close(ready_w)
        if theirs is not None:
            theirs.close()
        if traffic is not None:
            os.close(traffic)  # the proxy's end: the supervisor's writer reads until the proxy closes it
        if spend is not None:
            os.close(spend)
        if capture is not None:
            os.close(capture)
    if mine is not None:
        threading.Thread(target=serve_asks, args=(mine, broker, who, taint, names, probes), daemon=True).start()
    trust_session_ca()
    return process


def open_spend_log(cfg, directory=None):
    """The spend log of the run (CFG["spend"]: spend-TIME-RUN.jsonl in the log directory), opened for the proxy to
    append to (a descriptor; None: no such log, or no log directory). Never fails the start."""
    name = cfg.get("spend") if isinstance(cfg, dict) else None
    directory = Path(directory) if directory is not None else LOG_DIR
    if not isinstance(name, str) or not re.fullmatch(r"spend-[A-Za-z0-9._-]{1,200}\.jsonl", name) or \
            not directory.is_dir():
        return None
    try:
        fd = os.open(directory / name, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    except OSError as exc:
        print(f"agent-sandbox: no spend log this run: {exc.strerror or exc}", file=sys.stderr)
        return None
    os.set_inheritable(fd, False)
    return fd


def start_traffic_log(cfg, directory=None):
    """The LLM traffic log of a run whose proxy keeps one (CFG["traffic"], the file's name in the log directory): a
    pipe whose read end a thread of the supervisor writes to the file (LlmTrafficFile); the write end, for the proxy,
    is returned (None: no log, or no log directory). Never fails the start: a problem is said and there is no log."""
    name = cfg.get("traffic") if isinstance(cfg, dict) else None
    directory = Path(directory) if directory is not None else LOG_DIR
    if not isinstance(name, str) or not re.fullmatch(r"llm-traffic-[A-Za-z0-9._-]{1,200}\.jsonl", name) or \
            not directory.is_dir():
        return None
    try:
        read_fd, write_fd = os.pipe()
    except OSError as exc:
        print(f"agent-sandbox: no LLM traffic log this run: {exc.strerror or exc}", file=sys.stderr)
        return None
    os.set_inheritable(write_fd, False)
    writer = LlmTrafficFile(read_fd, directory / name)
    threading.Thread(target=writer.serve, daemon=True, name="llm-traffic-file").start()
    return write_fd


def trust_session_ca(bundles=SYSTEM_BUNDLES, mount=None):
    """Bind the bundle with the session CA over the system's CA bundles, for programs that ignore
    SSL_CERT_FILE and the like (GnuTLS, for one)."""
    libc = ctypes.CDLL(None, use_errno=True)
    def bind(source, target):
        for flags in (4096, 4096 | 32 | 1):  # MS_BIND, then MS_BIND | MS_REMOUNT | MS_RDONLY
            if libc.mount(source.encode(), target.encode(), None, flags, None) != 0:
                raise OSError(ctypes.get_errno(), f"Cannot bind the session CA bundle over {target}")
    mount = mount or bind
    done = set()
    for path in bundles:
        real = os.path.realpath(path)
        if os.path.isfile(real) and real not in done:
            mount(str(CA_DIR / "bundle.pem"), real)
            done.add(real)
    return sorted(done)

# --- who opened a connection -----------------------------------------------------------------------
#
# Every connection the proxy sees, every lookup the DNS stub answers and every packet the firewall drops
# belongs to a socket of some process in the sandbox. The supervisor (PID 1, outside Firejail, the same
# user as the agent's processes) finds it: the socket's inode in /proc/net/{tcp,tcp6,udp,udp6}, then the
# process holding it in /proc/*/fd. Nothing the agent sends is taken for this (no header, no variable);
# what a process calls itself (comm, argv) is its own choice and is shown escaped, cut and redacted. A
# lookup that fails or takes too long is "unknown": it never holds a connection.

ATTRIBUTION_BUDGET = 0.2   # seconds one scan of /proc/*/fd may take; what it did not reach is unknown
ATTRIBUTION_RATE = 50      # lookups per second; beyond that they are unknown ("too many lookups")
ATTRIBUTION_WAIT = 0.25    # how long the proxy waits for the answer before it writes a record
# How long a refusal waits for it: a reset unhashes the client's socket. The client is refused anyway; at 0.05 s a scan
# of /proc that took longer left the refusal without its process ("no answer in time").
REFUSAL_WAIT = 0.2
# A refused request (publish check, secret guard, canary, URL guard): what the client still sends after the 403 is read
# (and dropped) before the close, up to this much and this long, so that it reads the reason, not a reset (linger).
REFUSED_BODY_DRAIN = 256 << 20
REFUSED_BODY_SECONDS = 20.0
# The users whose sockets are told apart by their owner alone - no process of the agent can take one on (it has no
# CAP_SETUID) -, never looked for in /proc: the connection proxy's (PROXY_UID: its own lookups and connections, such as a
# certificate revocation check; its processes are not dumpable, so not readable here) and the session's browser's
# (BROWSER_UID: its own container, browser.BROWSER_UID; its processes are in no /proc/PID here). ARTEX's comes from
# proxy.json (--artex). A label only: what is asked is asked as before.
BROWSER_UID = 953
PROXY_WHY = "sandbox-ai's connection proxy: its own lookup or connection (a certificate revocation check, for one)"
BROWSER_WHY = "the session's browser (--browser): its own container and user, whose processes are not seen from here"
# Why a socket's process is not named: its socket is open, but no /proc/PID here holds it (another container of the
# session, or a process that is not dumpable - ssh makes itself so - whose descriptors the supervisor may not read);
# it ended (its socket is gone too); or the scan of /proc ran out of its time (ATTRIBUTION_BUDGET).
UNSEEN_WHY = ("its socket is open, but its process is not seen from here: another container of the session (a service, "
              "the session's browser with a kept profile) or a process that keeps itself from being read (as ssh does)")
ENDED_WHY = "the process ended or closed the socket before it was found"
SLOW_WHY = "not found in the time a lookup may take"
TCP_STATES = {1: "ESTABLISHED", 2: "SYN_SENT", 3: "SYN_RECV", 4: "FIN_WAIT1", 5: "FIN_WAIT2", 6: "TIME_WAIT",
              7: "CLOSE", 8: "CLOSE_WAIT", 9: "LAST_ACK", 10: "LISTEN", 11: "CLOSING"}


def socket_owner_uid(local, remotes, proc=None):
    """The uid of the TCP socket whose local end is LOCAL ((address, port)) and whose remote end is one of REMOTES, as
    /proc/net/tcp and tcp6 of this network namespace show it (in the reader's user namespace), or None: no such
    socket (gone, or of another namespace). The connection proxy asks it for a client's socket (its peer, and the
    destination it meant or the proxy's own end): ARTEX's connections are told apart by its user (--artex)."""
    try:
        local = Attribution.endpoint_of(local)
        wanted = {Attribution.endpoint_of(remote) for remote in remotes}
    except (TypeError, ValueError, IndexError):
        return None
    for name in ("tcp", "tcp6"):
        try:
            lines = (Path(proc or "/proc") / "net" / name).read_text().splitlines()[1:]
        except OSError:
            continue
        for line in lines:
            fields = line.split()
            try:
                if Attribution.endpoint(fields[1]) == local and Attribution.endpoint(fields[2]) in wanted:
                    return int(fields[7])
            except (IndexError, ValueError):
                continue
    return None


class Attribution:
    """The process behind a socket of this sandbox, read from PROC as the supervisor sees it. SANDBOX names
    the sandbox ({"run", "agent", "backend", "role", "pod"}); DEBUG adds the ancestors' command lines and the
    process's sockets; SECRET_VALUES are redacted from command lines by value (--env, --secret-env). ARTEX_UID (--artex:
    proxy.json's "artex"): ARTEX's user - its processes are in a container of their own, which /proc here does not
    show, so a socket of that user is ARTEX's (artex_found), never "a process not identified" of the agent's sandbox.
    The proxy's and the browser's users (PROXY_UID, BROWSER_UID) are labelled alike (own_found); a socket whose process
    is not found says why - not seen from here (UNSEEN_WHY, with its user), ended (ENDED_WHY: only once its socket is
    gone), or the scan's time ran out (SLOW_WHY) - and is never kept in the cache: the next lookup looks again."""

    def __init__(self, proc=Path("/proc"), sandbox=None, debug=False, secret_values=(), budget=ATTRIBUTION_BUDGET,
                 rate=ATTRIBUTION_RATE, clock=time.monotonic, artex_uid=None):
        self.proc, self.debug, self.budget, self.rate, self.clock = Path(proc), debug, budget, rate, clock
        self.artex_uid = artex_uid if isinstance(artex_uid, int) and not isinstance(artex_uid, bool) else None
        self.sandbox = {key: value for key, value in (sandbox or {}).items() if value is not None}
        self.values = sorted({v for v in secret_values if isinstance(v, str) and len(v) >= 6}, key=len, reverse=True)
        LIVE_SECRETS.hold(self)  # (and every value `secrets give --env` gives while it runs)
        self.lock = threading.Lock()
        self.owners, self.scanned = {}, None  # socket inode: (pid, fd), from the last scan
        self.complete = True  # whether the last scan reached every process (within BUDGET)
        # {uid: whose}: the users told apart by their owner alone (own_found)
        self.own = {PROXY_UID: "proxy", BROWSER_UID: "browser",
                    **({self.artex_uid: "artex"} if self.artex_uid is not None else {})}
        self.cache, self.window, self.count = {}, 0.0, 0
        memory_part("attribution cache", lambda: len(self.cache))
        memory_part("attribution sockets", lambda: len(self.owners))
        memory_shedder("attribution cache", self.cache.clear)

    # -- sockets --

    @staticmethod
    def endpoint(text):
        """(address, port) of a /proc/net endpoint such as 0100007F:3A99; IPv4-mapped addresses as IPv4."""
        raw, _, port = text.partition(":")
        data = bytes.fromhex(raw)
        # The kernel prints each 32-bit word in host byte order (little endian on every target here).
        data = b"".join(data[i:i + 4][::-1] for i in range(0, len(data), 4))
        address = ipaddress.ip_address(data)
        if address.version == 6 and address.ipv4_mapped:
            address = address.ipv4_mapped
        return str(address), int(port, 16)

    @staticmethod
    def endpoint_of(address):
        """(address, port) of a socket's address as Python gives it (getpeername: an IPv6 one has four parts), its
        address as endpoint() reads /proc/net's: IPv4-mapped addresses as IPv4."""
        found = ipaddress.ip_address(str(address[0]))
        if found.version == 6 and found.ipv4_mapped:
            found = found.ipv4_mapped
        return str(found), int(address[1])

    def sockets(self):
        """[{"protocol", "local", "remote", "state", "uid", "inode"}] of the sandbox's TCP and UDP sockets."""
        found = []
        for name in ("tcp", "tcp6", "udp", "udp6"):
            try:
                lines = (self.proc / "net" / name).read_text().splitlines()[1:]
            except OSError:
                continue
            for line in lines:
                fields = line.split()
                try:
                    state = int(fields[3], 16)
                    found.append({"protocol": name.rstrip("6"), "local": self.endpoint(fields[1]),
                                  "remote": self.endpoint(fields[2]), "uid": int(fields[7]), "inode": int(fields[9]),
                                  "state": TCP_STATES.get(state, str(state)) if name.startswith("tcp") else None})
                except (IndexError, ValueError):
                    continue
        return found

    def scan(self):
        """{inode: (pid, fd)} of every socket a process holds, as far as BUDGET allows."""
        owners, deadline = {}, self.clock() + self.budget
        self.complete = True
        try:
            pids = [entry.name for entry in os.scandir(self.proc) if entry.name.isdigit()]
        except OSError:
            return owners
        for pid in pids:
            if self.clock() > deadline:
                self.complete = False
                break
            try:
                fds = [entry.name for entry in os.scandir(self.proc / pid / "fd")]
            except OSError:
                continue  # gone, or not ours to read
            for fd in fds:
                with contextlib.suppress(OSError):
                    target = os.readlink(self.proc / pid / "fd" / fd)
                    if target.startswith("socket:["):
                        owners.setdefault(int(target[8:-1]), (int(pid), fd))
        return owners

    def owner(self, inode):
        """The PID holding socket INODE now, or None. A cached owner is checked again (its fd may have closed
        and its PID been reused); a socket the last scan did not see starts a new scan - a socket opened a moment
        after a scan is that new (review D2: within 50 ms of the last scan it was not looked for and said to have
        ended). The lookups' rate (RATE) and each scan's time (BUDGET) bound what that costs."""
        with self.lock:
            for attempt in range(2):
                found = self.owners.get(inode)
                if found:
                    pid, fd = found
                    with contextlib.suppress(OSError):
                        if os.readlink(self.proc / str(pid) / "fd" / fd) == f"socket:[{inode}]":
                            return pid
                if attempt:
                    return None
                self.owners, self.scanned = self.scan(), self.clock()
        return None

    # -- processes --

    def start(self, pid):
        """Start time of PID (field 22 of stat, clock ticks after boot): with the PID, it names one process."""
        return int((self.proc / str(pid) / "stat").read_text().rpartition(")")[2].split()[19])

    def status(self, pid):
        fields = {}
        for line in (self.proc / str(pid) / "status").read_text().splitlines():
            name, _, value = line.partition(":")
            fields[name] = value.split()
        return fields

    def argv(self, pid, count=32, total=2000):
        """PID's command line: at most COUNT arguments and TOTAL characters, secrets redacted, escaped."""
        with open(self.proc / str(pid) / "cmdline", "rb") as stream:
            raw = stream.read(64 << 10)
        result, used = [], 0
        for part in raw.split(b"\0")[:-1] if raw.endswith(b"\0") else raw.split(b"\0"):
            if len(result) >= count or used >= total:
                result.append("...")
                break
            text = part.decode("utf-8", "replace")
            text = printable_text(record_text(record_values(text, self.values)), min(300, total - used))
            result.append(text)
            used += len(text)
        return result

    def link(self, pid, name):
        with contextlib.suppress(OSError):
            return printable_text(os.readlink(self.proc / str(pid) / name), 500)
        return None

    def process(self, pid):
        """What can be told of PID: PID and the PID inside Firejail (ns_pid), comm, argv, exe, cwd, uid, its
        ancestors' names; None if it ended, or if its PID belonged to another process by the end of reading."""
        try:
            start = self.start(pid)
            status = self.status(pid)
            comm = (self.proc / str(pid) / "comm").read_text().rstrip("\n")
            info = {"pid": pid, "ns_pid": int(status.get("NSpid", [pid])[-1]), "comm": printable_text(comm, 64),
                    "argv": self.argv(pid), "exe": self.link(pid, "exe"), "cwd": self.link(pid, "cwd"),
                    "uid": int(status["Uid"][0]), "ppid": int(status["PPid"][0]), "start": start}
            if self.start(pid) != start:
                return None
        except (OSError, ValueError, IndexError, KeyError):
            return None
        info["parents"] = [entry["comm"] for entry in self.ancestors(info["ppid"], 4)]
        if self.debug:
            info["tree"] = self.ancestors(info["ppid"], 16, argv=True)
            info["sockets"] = self.held(pid)
        return info

    def ancestors(self, pid, depth, argv=False):
        """PID and its parents, up to DEPTH of them: {"pid", "comm"} (and "argv")."""
        chain = []
        while pid > 0 and len(chain) < depth:
            try:
                status = self.status(pid)
                entry = {"pid": pid, "comm": printable_text((self.proc / str(pid) / "comm").read_text().rstrip("\n"), 64)}
                if argv:
                    entry["argv"] = self.argv(pid, count=12, total=600)
                parent = int(status["PPid"][0])
            except (OSError, ValueError, IndexError, KeyError):
                break
            chain.append(entry)
            pid = parent
        return chain

    def held(self, pid, limit=32):
        """The sockets PID holds: protocol, local and remote endpoint, state."""
        inodes = set()
        with contextlib.suppress(OSError):
            for entry in os.scandir(self.proc / str(pid) / "fd"):
                with contextlib.suppress(OSError):
                    target = os.readlink(entry.path)
                    if target.startswith("socket:["):
                        inodes.add(int(target[8:-1]))
        return [{"protocol": s["protocol"], "local": f"{s['local'][0]}:{s['local'][1]}",
                 "remote": f"{s['remote'][0]}:{s['remote'][1]}", "state": s["state"]}
                for s in self.sockets() if s["inode"] in inodes][:limit]

    # -- lookups --

    def allowed(self):
        """Rate limit: ATTRIBUTION_RATE lookups per second; an agent opening sockets in a loop gets unknowns."""
        with self.lock:
            now = self.clock()
            if now - self.window >= 1:
                self.window, self.count = now, 0
            self.count += 1
            return self.count <= self.rate

    def found(self, pid, why):
        info = self.process(pid) if pid else None
        result = {"process": info} if info else {"process": {"unknown": why}}
        return {**result, **({"sandbox": self.sandbox} if self.sandbox else {})}

    def artex_found(self):
        """What a socket of ARTEX's user is (--artex: ARTEX_UID): ARTEX's, in a sandbox label of its own."""
        return {"process": {"unknown": f"ARTEX (--artex): its own container, user {self.artex_uid} - its processes are "
                                       "not seen from here", "artex": True},
                "sandbox": {**self.sandbox, "agent": "artex", "role": "artex"}}

    def own_found(self, uid):
        """What a socket of one of the users told apart by their owner (self.own) is, or None for any other user: ARTEX's
        (artex_found), the connection proxy's or the session browser's (PROXY_WHY, BROWSER_WHY; "own" says whose)."""
        whose = self.own.get(uid)
        if whose == "artex":
            return self.artex_found()
        if whose is None:
            return None
        return {"process": {"unknown": PROXY_WHY if whose == "proxy" else BROWSER_WHY, "own": whose, "uid": uid},
                **({"sandbox": self.sandbox} if self.sandbox else {})}

    def not_found(self, sockets):
        """Why none of SOCKETS (of /proc/net, read at the lookup's start) has a process found here: the scan ran out of
        time (SLOW_WHY), their sockets are gone now (ENDED_WHY), or they are open with no /proc/PID here holding them
        (UNSEEN_WHY, with their user)."""
        if not self.complete:
            return self.found(None, SLOW_WHY)
        inodes = {s["inode"] for s in sockets}
        still = [s for s in self.sockets() if s["inode"] in inodes]
        if not still:
            return self.found(None, ENDED_WHY)
        result = self.found(None, UNSEEN_WHY)
        result["process"]["uid"] = still[0]["uid"]
        return result

    def lookup(self, protocol, address, port):
        """{"process", "sandbox"} for the socket of PROTOCOL bound to ADDRESS:PORT: the client end of a
        connection the proxy accepted, or of a DNS query."""
        try:
            key = (protocol, str(ipaddress.ip_address(str(address).split("%")[0])), int(port))
        except ValueError:
            return {"process": {"unknown": "not an address"}}
        with self.lock:
            cached = self.cache.get(key)
            if cached and self.clock() - cached[0] < 2:
                return cached[1]
        if not self.allowed():
            return {"process": {"unknown": "too many lookups"}, **({"sandbox": self.sandbox} if self.sandbox else {})}
        found = [s for s in self.sockets() if s["protocol"] == protocol and s["inode"]]
        sockets = [s for s in found if s["local"] == key[1:]]
        if not sockets and protocol == "udp":
            # A UDP client's socket is often not connected and bound to every address (0.0.0.0:PORT): the relay
            # sees the address its datagram came from, the socket table the one it is bound to.
            sockets = [s for s in found if s["local"][1] == key[2] and ipaddress.ip_address(s["local"][0]).is_unspecified]
        if not sockets:
            return self.found(None, "no such socket (closed already)")
        owners = {s.get("uid") for s in sockets}
        labelled = self.own_found(next(iter(owners))) if len(owners) == 1 else None
        if labelled is not None:
            return labelled  # (by the socket's owner alone: nothing to look for, nothing to keep)
        pid = next((p for p in map(self.owner, (s["inode"] for s in sockets)) if p), None)
        if not pid:
            return self.not_found(sockets)  # (never kept: the next lookup looks again)
        result = self.found(pid, ENDED_WHY)
        if "unknown" in result["process"]:  # (it ended while it was read)
            return result
        with self.lock:
            self.cache[key] = (self.clock(), result)
            if len(self.cache) > 4096:
                self.cache.pop(next(iter(self.cache)))
        return result

    def by_remote(self, protocol, address, port):
        """For a packet the firewall dropped: the process whose socket of PROTOCOL is connected to
        ADDRESS:PORT (a TCP socket stays in SYN_SENT while it retries), with the socket's state."""
        if not self.allowed():
            return {"process": {"unknown": "too many lookups"}}
        try:
            target = (str(ipaddress.ip_address(str(address))), int(port))
        except ValueError:
            return {"process": {"unknown": "not an address"}}
        unfound = []
        for candidate in self.sockets():
            if candidate["protocol"] == protocol and candidate["remote"] == target and candidate["inode"]:
                labelled = self.own_found(candidate.get("uid"))
                if labelled is not None:
                    return {**labelled, "state": candidate["state"]}
                pid = self.owner(candidate["inode"])
                if pid:
                    return {**self.found(pid, "the process ended"), "state": candidate["state"]}
                unfound.append(candidate)
        if unfound:
            return {**self.not_found(unfound), "state": unfound[0]["state"]}
        return self.found(None, "no socket to that destination any more")

    def openers(self, path, limit=4):
        """[process info] of the processes that hold the file PATH open now (a canary file inotify reported):
        an fd whose target names the file (its path, or the same file name seen through another mount) and, when
        the file is still there, is the same file (device and inode). As far as BUDGET allows; a process that
        opened, read and closed the file before the scan is not found (inotify does not say who it was)."""
        try:
            info = os.stat(path, follow_symlinks=False)
            key = (info.st_dev, info.st_ino)
        except OSError:
            key = None
        name = os.path.basename(str(path))
        found, deadline, me = [], self.clock() + self.budget, os.getpid()
        try:
            pids = sorted((int(entry.name) for entry in os.scandir(self.proc) if entry.name.isdigit()), reverse=True)
        except OSError:
            return found
        for pid in pids:  # the newest first: a reader started for the occasion
            if self.clock() > deadline or len(found) >= limit:
                break
            if pid == me:
                continue
            try:
                fds = [entry.name for entry in os.scandir(self.proc / str(pid) / "fd")]
            except OSError:
                continue
            for fd in fds:
                with contextlib.suppress(OSError):
                    target = os.readlink(self.proc / str(pid) / "fd" / fd)
                    if target.endswith(" (deleted)"):
                        target = target[:-len(" (deleted)")]
                    if target != str(path) and not target.endswith("/" + name):
                        continue
                    if key is not None and target != str(path):
                        held = os.stat(self.proc / str(pid) / "fd" / fd)
                        if (held.st_dev, held.st_ino) != key:
                            continue
                    process = self.process(pid)
                    if process is not None:
                        found.append({**process, "fd": int(fd) if fd.isdigit() else fd})
                    break
        return found

    @staticmethod
    def peer(connection):
        """(pid, uid, gid) of the process at the other end of a Unix socket (SO_PEERCRED), as the kernel
        reports it: pid 0 when that process is not in this PID namespace's view. macOS (the relay of an MCP server
        on the host) has no SO_PEERCRED: LOCAL_PEERPID and LOCAL_PEERCRED (level SOL_LOCAL, 0) tell the same; an
        OSError where neither is there."""
        if not hasattr(socket, "SO_PEERCRED"):
            if sys.platform != "darwin":
                raise OSError(errno.ENOPROTOOPT, "no peer credentials on this system")
            pid = struct.unpack("i", connection.getsockopt(0, 2, 4))[0]  # SOL_LOCAL, LOCAL_PEERPID
            # struct xucred: cr_version, cr_uid, cr_ngroups (short, padded), cr_groups[16]; the first group is the gid.
            uid, _, gid = struct.unpack_from("IhxxI", connection.getsockopt(0, 1, 76), 4)  # LOCAL_PEERCRED
            return pid, uid, gid
        data = connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        return struct.unpack("3i", data)
