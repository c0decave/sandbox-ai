# Part 10 of 15 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of runtime.py.
class ProxyServerExchange:
    """ProxyServer's methods from `intercept` on (the TLS interception, the request's exchange with the server): its own
    class so that no file passes 3000 lines (ProxyServer is `class ProxyServer(ProxyServerExchange)`); only self is shared."""
    def upstream_hint(self, exc, failure, address, port, name, by_name=None):
        """What the log says of a TLS connection to the server that failed with EXC (FAILURE: upstream_failure's): its
        cause - the certificate, or the protocol and ciphers it speaks - and how the human lifts it. BY_NAME: the
        connection passed by that name (address_by_name), which only a certificate that verifies proves."""
        target = name or address
        strict = self.strict_upstream(target.lower(), port)
        if failure == "certificate" and isinstance(by_name, dict) and by_name.get("checked") != "domain":
            plain = f"[{address}]:{port}" if ":" in address else f"{address}:{port}"
            return (f"{address} is not allowed itself: the connection passed because it was to prove to be "
                    f"{printable_text(by_name.get('name') or target, 253)}, and the server's certificate is not trusted "
                    f"({certificate_failure(exc)}), so it proves nothing and is not mirrored; the human can lift it: "
                    f"--upstream-ca {target}=FILE (the CA that signed it, or the certificate itself: then it proves the "
                    f"name), or allow the address: --allow-tcp {plain} (sandbox-ai net allow RUN --allow-tcp {plain})")
        unopened = (f"--no-inspect {target} passes this connection through unopened (the program then speaks TLS with "
                    "the server itself)")
        why, tried = printable_text(getattr(exc, "reason", None) or str(exc), 300), getattr(exc, "legacy_tried", False)
        if failure == "certificate" and getattr(exc, "unverified_failed", None):
            # (it did not verify, and the second connection, which checks nothing, failed on the TLS itself)
            failure, why, tried = "tls", exc.unverified_failed, True
        if failure == "certificate":
            return (f"the server's certificate is not trusted; the human can lift it: --upstream-ca {target}=FILE (verified "
                    f"against that CA), --no-inspect {target} (passes this connection through unopened)"
                    + (self.untrusted_lift_hint(target.lower()) if strict else f", or untrusted-certs@{target}=allow"))
        if failure == "tls":
            return (f"the server's TLS could not be negotiated (protocol or cipher: {why})"
                    + ("; the model provider, an --llm endpoint and a host the proxy holds a key for get modern TLS only"
                       if strict else ", also not with the legacy settings the proxy tries for a target (TLS 1.0, every "
                       "cipher, short keys)" if tried else "")
                    + f"; {unopened}")
        return "the server ended the TLS handshake or did not answer (the host's network, not a rule of the sandbox)"

    def model_upstream(self, host):
        """HOST (lower case) is the run's model provider or an --llm server: its untrusted certificate passes only where a
        decision names that very host (untrusted_named), never by the run's value."""
        return host_matches(host, self.config.get("providers", [])) or \
            any(isinstance(entry, dict) and str(entry.get("host") or "").lower() == host
                for entry in self.config.get("llm") or [])

    def untrusted_lifted(self, host):
        """The run lets the untrusted certificate of HOST (lower case), a strict_upstream host, pass now: the model provider
        or an --llm server by untrusted-certs@HOST=allow or allow-logins (that very host named), a host the proxy holds a
        key or a login for by allow-logins (its credentials go along: the human chose it)."""
        key, value = self.guard_value("untrusted-certs", host)
        if value not in UNTRUSTED_ALLOWS:
            return False
        if self.model_upstream(host):  # (Pentest Mode lifts the provider's check too: logins_lifted)
            return untrusted_named(key, host) or self.logins_lifted(host)
        return value == UNTRUSTED_LOGINS

    def untrusted_logins(self, host):
        """The proxy adds its logins and keys for HOST (lower case) on a connection whose server nobody verified: the run
        holds untrusted-certs=allow-logins for it now (for the model provider or an --llm server: naming that very host)."""
        key, value = self.guard_value("untrusted-certs", host)
        return value == UNTRUSTED_LOGINS and (not self.model_upstream(host) or untrusted_named(key, host)
                                              or self.logins_lifted(host))

    # -- Pentest Mode: what the security mode open lifts in a run that started stricter (review P1, 2026-12-29) --

    def logins_lifted(self, host):
        """The run's pentest profile lifts every restriction also where the user's own logins and keys go, for HOST now
        (Pentest Mode's profile: "all" with "logins", profile_logins): the model provider, an --llm server, a host the
        proxy holds a key or a login for and the code hosts are no exception then (the user 2026-12-30)."""
        return profile_logins(self.run_profile(), str(host or "").strip().lower().rstrip(".").strip("[]"))

    def all_lifted(self, *hosts, record=None):
        """The name of Pentest Mode's profile ("all" with "logins": the user's "lift everything", 2026-12-30) where it holds
        for one of HOSTS now, else None: what it lifts beyond --pentest-all, whose scope is the run's targets - a rule of
        hosts alone, a --no-inspect name on an address that does not prove it (review P5). RECORD: said there."""
        profile = self.run_profile()
        lifted = self.everything(*hosts) if isinstance(profile, dict) and profile.get("logins") else None
        if lifted and record is not None:
            record["pentest_all"] = {"profile": lifted}
        return lifted

    def relay_idle(self, record):
        """Seconds a relayed connection (RECORD: its "destination") may be quiet both ways before the proxy ends it:
        IDLE_TIMEOUT, in Pentest Mode PENTEST_IDLE (what the kernel gives a connection that goes out directly)."""
        address = str((record or {}).get("destination") or "").rpartition(":")[0].strip("[]")
        with contextlib.suppress(Exception):  # (a profile that cannot be read: the proxy's own limit)
            if address and self.all_lifted(address):
                return PENTEST_IDLE
        return IDLE_TIMEOUT

    def connection_limit(self):
        """The connections the proxy serves at once now: the run's decision proxy-connections (--decide, `sandbox-ai
        approvals kinds RUN proxy-connections=N` during the run), else PROXY_CONNECTIONS."""
        with contextlib.suppress(Exception):  # (an unreadable decision file: the runtime's own limit)
            return decide_limit(self.decisions(), "proxy-connections", PROXY_CONNECTIONS)
        return PROXY_CONNECTIONS

    def reserved_places(self):
        """Of connection_limit, those kept for the run's named destinations (PROXY_RESERVED; none where the limit is too
        small for a reserve)."""
        return PROXY_RESERVED if self.connection_limit() > 2 * PROXY_RESERVED else 0

    def privacy_lifted(self):
        """The run's security mode lifted the privacy check during the run (`sandbox-ai mode RUN open`, Pentest Mode: the
        settings' "privacy_check": "off", mode_settings): its SSH block, its push check, its publish check and its LFS
        upload question hold no more - as a start with --privacy-check off. Back with the mode that sets it "on"."""
        return self.__dict__.get("privacy_off") is True

    def push_checked(self):
        """The privacy check of pushes reads this run's pushes now: it started with it and no mode lifted it since."""
        return bool(self.config.get("push_check")) and not self.privacy_lifted()

    def fronting_lifted(self, origin):
        """The pentest profile ("all") under which a request on a connection nobody verified may name another site in its
        Host header (a Host header injection against a target with an untrusted certificate), or None: only where no push
        check judges the connection's name (the reason for the refusal: a fronted push to another site)."""
        return None if self.push_checked() else self.everything(origin)

    def h2_wanted(self, record, name, address):
        """The setting under which a TLS connection whose client offered HTTP/2 (RECORD's "alpn") is offered h2 to its server
        too, and - where the server picks it - relayed unread both ways ("raw"), or None (HTTP/1.1, read as ever): parse
        safety off for the server (Pentest Mode, parse-safety=off), no push check that would have to read it, never the
        model provider, an --llm server or a host the proxy holds a key for (their requests are read: keys, budgets)."""
        if "h2" not in (record.get("alpn") or ()) or self.push_checked():
            return None
        host = (name or address or "").lower()
        if not host or self.strict_upstream(host) or host_matches(host, self.no_inspect_hosts()):
            return None
        return self.parse_safety_off(host)

    def alpn_context(self, context, protocols, watch=False):
        """CONTEXT (a client context of the proxy's) as one that offers PROTOCOLS by ALPN: the same CAs (the system's, the
        session's own given to the proxy, --upstream-ca's) and checks; made once per context (its ALPN is the context's).
        WATCH: one whose handshakes note a server's CertificateRequest (mtls_seen: only where "all" holds)."""
        import ssl
        with self.lock:
            made = self.__dict__.setdefault("alpn_contexts", {})
            found = made.get((id(context), tuple(protocols), watch))
            if found is not None and found[0] is context:
                return found[1]
        if context.verify_mode == ssl.CERT_NONE:
            other = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            other.check_hostname, other.verify_mode = False, ssl.CERT_NONE
        else:
            other = ssl.create_default_context(cafile=self.upstream_cafile)
            known = context.get_ca_certs(binary_form=True)
            if known:
                other.load_verify_locations(cadata=b"".join(known))
        other.set_alpn_protocols(list(protocols))
        if watch:
            other._msg_callback = mtls_seen
        with self.lock:
            while len(made) >= 32:
                made.pop(next(iter(made)))
            made[(id(context), tuple(protocols), watch)] = (context, other)
        return other

    def raw_answer(self, client, upstream, stream, replies, reply, entry, origin, why, added=False):
        """An answer of the server that is no HTTP the proxy reads (WHY: a malformed status line, no head at all, a head
        over HEAD_LIMIT): relayed as it came - REPLY (what was read of it) and the rest both ways unread, logged as "raw" -
        where parse safety is off for ORIGIN; False (the caller ends the connection, as ever) where it holds, or where the
        proxy added a key or a login to the request (ADDED: an echo of it must never reach the agent unmasked)."""
        decided = None if added else self.parse_safety_off(origin)
        if decided is None:
            return False
        greeting, replies.buffer = bytes(reply or b"") + replies.buffer, b""
        sent, stream.buffer = stream.buffer, b""
        self.raw_relay(client, upstream, {**entry, "event": "raw"}, f"the server's answer is no HTTP the proxy reads "
                       f"({printable_text(str(why), 200)})", decided, sent=sent, greeting=greeting)
        return True

    def untrusted_lift_hint(self, host):
        """The way a refusal names to let the untrusted certificate of HOST, a strict_upstream host, pass anyway."""
        if self.model_upstream(host):
            return (f", or untrusted-certs@{host}=allow (this host named: its traffic goes to a server nobody verified; "
                    "allow-logins sends its key too)")
        return f", or untrusted-certs@{host}=allow-logins (its logins and keys go along to a server nobody verified)"

    def intercept(self, client, upstream, name, address, record, started, port=443):
        import ssl
        carried = None  # (an untrusted certificate the proxy carries on with: unverified_upstream)
        # (HTTP/2 offered by the program: offered to the server too where parse safety is off - Pentest Mode -, h2_wanted)
        h2 = self.h2_wanted(record, name, address) if not isinstance(upstream, ssl.SSLSocket) else None
        # (a target that asks for a client certificate: passed through uninspected where "all" holds - Pentest Mode)
        mtls = None if isinstance(upstream, ssl.SSLSocket) else self.everything(name or address)
        key = (address, port, (name or address).lower())
        if mtls and key in self.__dict__.get("mtls_targets", {}):
            self.mtls_relay(client, upstream, record, started, mtls, remembered=True)
            return
        CERTIFICATE_ASKED.asked = False
        try:
            handshake = time.monotonic()
            server = self.upstream_tls(upstream, name, address, port, record, handshake, alpn=H2_ALPN if h2 else None,
                                       watch=bool(mtls))
        except (ssl.SSLError, OSError) as exc:
            if mtls and getattr(CERTIFICATE_ASKED, "asked", False):
                del exc
                self.mtls_relay(client, None, record, started, mtls, key=key)
                return
            if self.config.get("tls_debug") is True:
                self.tls_notes.setdefault(record.get("connection"), {})["upstream"] = {
                    "sni": name or address, "verify": f"failed: {exc}", "ms": int((time.monotonic() - handshake) * 1000)}
            self.prove(record, address, port, name, False)
            if isinstance(record.get("by_name"), dict) and self.who is not None:
                # It passed by name, and its certificate does not prove that name: the address is closed for it again.
                self.who.send("by-name-failed", {"address": address, "port": port, "name": record["by_name"]["name"]})
            failed = upstream_failure(exc)
            carried = self.unverified_upstream(exc, address, port, name, record, alpn=H2_ALPN if h2 else None,
                                               watch=bool(mtls)) if isinstance(exc, ssl.SSLCertVerificationError) else None
            if mtls and getattr(CERTIFICATE_ASKED, "asked", False):  # (its certificate untrusted, and it asks for one)
                if carried is not None:
                    with contextlib.suppress(OSError):
                        carried[0].close()
                del exc
                self.mtls_relay(client, None, record, started, mtls, key=key)
                return
            if carried is None:
                certificate = failed["failure"] == "certificate"
                entry = {**record, "event": "tls-upstream-failed", "error": str(exc), **failed,
                         **({"why": certificate_failure(exc)} if certificate else {}),
                         "hint": self.upstream_hint(exc, failed["failure"], address, port, name, record.get("by_name"))}
                if certificate and isinstance(record.get("by_name"), dict) and \
                        record["by_name"].get("checked") != "domain":
                    # (it passed by a name its certificate does not prove: never mirrored - the program is told why, in
                    # a handshake of the session CA, never left with a bare end it takes for the target's)
                    self.refuse_said(client, b"\x16", name or address, {**entry, "reason": entry["hint"]})
                    return
                self.log(entry)
                return
            server = carried[0]
        else:
            if mtls and getattr(CERTIFICATE_ASKED, "asked", False):  # (TLS 1.3: the handshake ends, the server refuses after)
                with contextlib.suppress(OSError):
                    server.close()
                self.mtls_relay(client, None, record, started, mtls, key=key)
                return
            self.prove(record, address, port, name, True)
        mirrored = carried is not None and not carried[1]
        spoken = server.selected_alpn_protocol() if h2 else None
        try:
            context = self.server_context(name or address, carried[2] if mirrored else None,
                                          **({"alpn": ("h2",)} if spoken == "h2" else {}))
            agent = context.wrap_socket(client, server_side=True)
            if self.config.get("tls_debug") is True:
                with contextlib.suppress(Exception):
                    self.tls_notes.setdefault(record.get("connection"), {})["agent"] = AnswerRecord.agent_tls(agent, name or address)
        except (ssl.SSLError, OSError, ValueError, RuntimeError) as exc:
            if mirrored:
                # The program checked the certificate it was shown - the mirror's, which nothing trusts: what it would
                # have done on the server itself (logged as tls-upstream-failed, with the certificate and the lifts).
                with contextlib.suppress(OSError):
                    server.close()
                return
            if handshake_abandoned(exc):
                # No alert from the program: it closed the connection while the proxy reached the server first (a
                # short command such as `claude plugin install` that ended with a request of its own still open).
                self.log({**record, "event": "tls-refused", "abandoned": True, "error": str(exc),
                          "hint": "the program closed the connection during the TLS handshake without refusing the "
                                  "session CA (it ended or gave up meanwhile); nothing to change unless it keeps "
                                  "failing"})
                return
            self.log({**record, "event": "tls-refused", "error": str(exc),
                      "hint": f"the program did not accept the session CA; --no-inspect {name or address} passes "
                              "this host through unopened (then only its name is logged)"})
            return
        if spoken == "h2" and agent.selected_alpn_protocol() == "h2":
            # Both sides chose HTTP/2, which the proxy does not read: relayed unread (parse safety off for the server)
            self.raw_relay(agent, server, {**record, "alpn_chosen": "h2"}, "HTTP/2, negotiated by the program and the "
                           "server (the proxy reads HTTP/1.1 only)", h2, started)
            return
        stream = Stream(agent)
        # Whoever speaks first: the agent (a request, read until it is clear what it is) or the server
        # (a protocol where it greets first). Nothing is passed on before that is decided.
        greeting = b""
        while True:
            ready = [agent] if agent.pending() else wait_ready([agent, server], (), IDLE_TIMEOUT)[0]
            if not ready:
                return
            if agent in ready:
                break
            # The server's socket also turns readable for TLS records without data (TLS 1.3 session
            # tickets); only application data means that the server speaks first.
            server.setblocking(False)
            try:
                greeting = server.recv(65536)
            except (ssl.SSLWantReadError, ssl.SSLWantWriteError, BlockingIOError):
                continue
            finally:
                server.setblocking(True)
                server.settimeout(IDLE_TIMEOUT)
            if not greeting:
                return
            break
        if greeting and (port in HTTP_PORTS or self.has_http_rules(address)):
            self.spoke_first(stream, server, name or address, record, port, greeting, started)
            return
        if agent in ready:
            def decided(data):
                data = LEADING_CRLF.sub(b"", data)
                return len(data) >= 16 or bool(data) and first_bytes_state(data) == "complete"
            agent.settimeout(30)
            with contextlib.suppress(socket.timeout, ssl.SSLError, OSError):
                while not decided(stream.buffer) and stream.fill():
                    pass
            if not stream.buffer:
                return
            if not decided(stream.buffer):
                self.not_http(agent, server, stream, name or address, record, "an incomplete HTTP request line", started)
                return
        agent.settimeout(IDLE_TIMEOUT)
        request = LEADING_CRLF.sub(b"", stream.buffer)
        if request.startswith(b"PRI * HTTP/2"):
            self.not_http(agent, server, stream, name or address, record, "HTTP/2 was not negotiated", started)
            return
        if HTTP_START.match(request):
            try:
                idle = self.exchange(stream, agent, server, "https", name or address, record)
            finally:
                self.remember_session(key, server)
            # The agent ended its connection between two requests and the server's is idle and clean: kept for the
            # next connection to the same server (never one that sent "Connection: close" or ended mid-answer).
            if idle and name and not self.stopped.is_set() and self.pool_park(key, server):
                server.parked = True
            return
        if stream.buffer and (port in HTTP_PORTS or self.has_http_rules(address)):
            self.not_http(agent, server, stream, name or address, record, f"not HTTP inside TLS on port {port}", started)
            return
        self.observe(Ruleset.request(name or f"{address}:{port}", "GET", "/", [], address), any_path=True)
        counts = [len(stream.buffer), len(greeting)]
        captured = CapturedRelay(self, port, capture_limit_of(self.config))  # (inside the TLS it opened: runtime_16)
        captured.seen(stream.buffer, greeting)
        if stream.buffer:
            send_all(server, stream.buffer)
        if greeting:
            send_all(agent, greeting)
        relay(agent, server, counts, idle=self.relay_idle(record), **captured.hooks())
        self.log({**record, "event": "tls", **captured.fields(record), "bytes_out": counts[0], "bytes_in": counts[1],
                  "ms": int((time.monotonic() - started) * 1000)})

    def mtls_relay(self, client, raw, record, started, decided, key=None, remembered=False):
        """A connection to a target that asks for a client certificate, where the profile "all" (DECIDED: its name) holds -
        Pentest Mode: passed through uninspected, the program speaks TLS with the target itself (its ClientHello was only
        peeked). RAW: the TCP connection to the target, else a new one (the proxy's own handshake used up the first). KEY
        (address, port, name) is remembered: its next connections pass at once (REMEMBERED). Logged as "tls-passthrough"
        with "client_certificate"."""
        address, _, port = str(record.get("destination", "")).rpartition(":")
        if raw is None:
            try:
                raw = self.connect((address.strip("[]"), int(port)), timeout=30)
            except (OSError, ValueError) as exc:
                self.log({**record, "event": "error", "error": f"connect: {exc}", "stage": "connect",
                          "client_certificate": {"asked": True}})
                return
            with self.lock:
                entry = self.live.get(record.get("connection"))
            if entry is not None:
                self.track_upstream(entry, raw)
            no_delay(raw)
        if key is not None:
            with self.lock:
                targets = self.__dict__.setdefault("mtls_targets", {})
                targets.pop(key, None)
                while len(targets) >= MTLS_TARGETS:
                    targets.pop(next(iter(targets)))
                targets[key] = True
        counts = [0, 0]
        try:
            relay(client, raw, counts, idle=self.relay_idle(record))
        finally:
            with contextlib.suppress(OSError):
                raw.close()
        self.log({**record, "event": "tls-passthrough", "client_certificate": {
            "asked": True, "decided": PROFILE_KEY + decided, **({"remembered": True} if remembered else {})},
            "reason": "the server asks for a client certificate: passed through uninspected (Pentest Mode)",
            "bytes_out": counts[0], "bytes_in": counts[1], "ms": int((time.monotonic() - started) * 1000)})

    def upstream_tls(self, upstream, name, address, port, record, handshake=None, alpn=None, watch=False):
        """The TLS connection to the server NAME (else ADDRESS) at PORT over the TCP connection UPSTREAM, verified for
        that name (an old target's legacy handshake, still verified; the revocation check), or UPSTREAM itself when it
        is one kept idle from an earlier connection. ssl.SSLError or OSError when it is none - the caller decides what
        follows (intercept: the mirror, the record, the hint; quic_admit: a QUIC flow dropped, HTTPS over TCP instead).
        HANDSHAKE: when it began (the debug record's time). ALPN: what is offered instead of HTTP/1.1 alone (H2_ALPN,
        h2_wanted) - never on a legacy target's handshake. WATCH: a CertificateRequest of the server is noted
        (CERTIFICATE_ASKED: the profile "all" holds, mtls_relay)."""
        import ssl
        # The server is asked for, and must prove, the name without the dot of its absolute form ("cdn.example.com."):
        # the name the rules and the questions judged (they match it without the dot), the form a server name takes
        # (RFC 6066) and a certificate names - with the dot it failed as "Hostname mismatch" (review R4 of 0.2.85, P2).
        name = name.rstrip(".") or None if name else name
        key = (address, port, (name or address).lower())
        handshake = time.monotonic() if handshake is None else handshake
        if isinstance(upstream, ssl.SSLSocket):  # one kept idle from an earlier connection (handle)
            server = upstream
        else:
            context = self.upstream_context(name or address, port)
            with self.lock:
                kept = self.__dict__.setdefault("sessions", {}).get(key)
                legacy = key in self.__dict__.setdefault("legacy_targets", {})
            legacy = legacy and (not self.strict_upstream(key[2], port) or self.logins_lifted(key[2]))
            if legacy:  # (an old target already met: legacy_handshake)
                context = self.legacy_context(key[2])
            elif alpn or watch:
                context = self.alpn_context(context, alpn or ("http/1.1",), watch=watch)
            cas = tuple(self.upstream_cas((name or address).lower()))
            try:
                server = context.wrap_socket(upstream, server_hostname=name or address,
                                             session=kept[1] if kept and kept[0] is context else None)
                server.legacy = legacy
            except (ssl.SSLError, ConnectionResetError) as modern:
                # An old target (TLS 1.0, old ciphers, a short key): once more with what it speaks, still verified
                server = self.legacy_handshake(modern, address, port, name, record)
                if server is None:
                    raise
            server.cas = cas  # (the CAs of yours it was verified against: pool_take)
        if self.config.get("tls_debug") is True:  # (the debug record: what the proxy negotiated with the server)
            with contextlib.suppress(Exception):
                facts = AnswerRecord.upstream_tls(server, name or address, handshake)
                if server is upstream:
                    facts["pooled"] = True  # (kept idle from an earlier connection: no handshake of this one)
                self.tls_notes.setdefault(record.get("connection"), {})["upstream"] = facts
        failure = self.revocation_failure(server, (name or address).lower(), address, port, record)
        if failure is not None:  # (verified, and withdrawn by its CA: handled as a certificate that did not verify)
            with contextlib.suppress(OSError):
                server.close()
            try:
                raise failure
            finally:
                del failure  # (the frame must not hold the exception: its traceback holds the frame, and the agent's socket with it)
        return server

    def not_http(self, agent, server, stream, origin, record, reason, started=None):
        """What the client of STREAM sent on a port where only HTTP the proxy reads goes is none (REASON: another protocol,
        HTTP/2 without its negotiation, an incomplete request line): refused (the default), or - where parse safety is
        off for ORIGIN (parse-safety[@HOST]=off, the pentest profiles "everything") - relayed raw, logged as "raw"."""
        decided = self.parse_safety_off(origin)
        if decided is None:
            self.log({**record, "event": "denied", "reason": self.parse_safety_way(reason, origin)})
            return
        data, stream.buffer = stream.buffer, b""
        self.raw_relay(agent, server, record, reason, decided, started, sent=data)

    def spoke_first(self, stream, upstream, origin, record, port, greeting=b"", started=None):
        """A server that spoke before any request on a port where only HTTP the proxy reads goes (HTTP_PORTS, an address
        pinned for HTTP rules): no HTTP server does, and relayed as a server-first protocol the connection goes on
        unread - the client's request after it past the secret guard, the canaries, the rules, parse safety and the push
        check. Where parse safety holds for ORIGIN (on: the default) refused and said to the client of STREAM (its
        request read first: unread bytes would reset the close), nothing of the request reaching the server; where it
        is off (parse-safety[@HOST]=off, the pentest profiles "everything") relayed raw - GREETING (what was read of the
        server's first bytes) to the client, then both ways unread - logged as "raw" with the setting that decided."""
        import ssl
        reason = (f"the server spoke before any request on port {port}, where only HTTP the proxy reads goes (what the "
                  "client sends after it would pass unread)")
        decided = self.parse_safety_off(origin)
        if decided is not None:
            self.raw_relay(stream.sock, upstream, record, reason, decided, started, greeting=greeting)
            return
        host = None
        with contextlib.suppress(ValueError, TypeError):
            host = origin_host(origin)
        message = f"sandbox-ai: refused: {reason}; the human passes such connections as they come: sandbox-ai " \
                  f"approvals kinds RUN parse-safety@{printable_text(host or 'HOST', 253)}=off\n".encode()
        stream.sock.settimeout(PEEK_TIMEOUT * 5)
        with contextlib.suppress(OSError, ValueError, ssl.SSLError):
            stream.head()
        with contextlib.suppress(OSError, ValueError, ssl.SSLError):
            send_all(stream.sock, b"HTTP/1.1 502 Bad Gateway\r\nContent-Type: text/plain\r\nConnection: close\r\n"
                     + f"Content-Length: {len(message)}\r\n\r\n".encode() + message)
            self.linger(stream.sock, seconds=1.0)
        self.log({**record, "event": "denied", "reason": reason})

    def git_token(self, scheme, origin, record, method, path, target, headers):
        """The Basic credentials (bytes) the proxy adds to this request (--token-proxy, sandbox-ai git-logins, a login
        given during the run), or None: over HTTPS only to the server whose certificate was checked for the token's host (ORIGIN is that
        name); for a server on the host's loopback (plain http://localhost:PORT) only to the loopback port it was
        given for, which the sandbox reaches only as the host's (pasta, the relay); always on the token's port, for
        Git's smart HTTP requests, and never when the agent sends credentials of its own."""
        # A login given during the run (sandbox-ai git-logins give) before the start's: for a server both name, the
        # given one is used (as a start's --git-token-* option wins over sandbox-ai git-logins).
        tokens = added_git_logins() + self.config.get("git_tokens", [])
        if not tokens or header(headers, "authorization"):
            return None
        destination = str(record.get("destination", ""))
        port = destination.rsplit(":", 1)[-1]
        address = destination.rsplit(":", 1)[0].strip("[]")
        if not git_transport_request(method, path, target, headers):
            return None
        for entry in tokens:
            if str(entry["port"]) != port:
                continue
            if entry.get("loopback"):
                try:
                    # Only where the host's port is (HOST_LOOPBACK): at 127.0.0.5 the agent could listen itself.
                    to_host = str(ipaddress.ip_address(address)) in HOST_LOOPBACK
                except ValueError:
                    to_host = False
                if scheme == "http" and to_host:
                    return base64.b64encode(f"{entry['user']}:{entry['token']}".encode())
            elif scheme == "https" and not is_address_origin(origin) and entry["host"] == origin.lower():
                return base64.b64encode(f"{entry['user']}:{entry['token']}".encode())
        return None

    def artex_client(self, client, record):
        """Whether CLIENT's connection is ARTEX's (--artex: proxy.json's "artex" names its user): its socket's owner, read
        from the kernel's table (socket_owner_uid) by its two ends - the peer and the destination it meant (RECORD),
        or the proxy's own end. ARTEX shares the agent's network: its connections get no Git login, no --api-key and
        the --llm key only for its own placeholder (llm_entries_for). With --artex, an owner that cannot be told counts
        as ARTEX's (review r5-5: fail closed for the credentials only - the connection goes on), and RECORD says so
        ("artex_owner": "unknown"); False without --artex."""
        uid = (self.config.get("artex") or {}).get("uid") if isinstance(self.config.get("artex"), dict) else None
        if not isinstance(uid, int) or isinstance(uid, bool):
            return False
        owner = None
        with contextlib.suppress(OSError):
            peer, own = client.getpeername(), client.getsockname()
            remotes = [own]
            address, _, port = str(record.get("destination", "")).rpartition(":")
            if port.isdigit():
                remotes.append((address.strip("[]"), int(port)))
            owner = socket_owner_uid(peer, remotes)
        if owner is None:
            record["artex_owner"] = "unknown"  # (in every record of the connection: no credential was added to it)
            if not self.__dict__.get("artex_owner_said"):
                self.__dict__["artex_owner_said"] = True
                print("sandbox-ai proxy: --artex: the owner of a connection could not be read from the kernel's socket "
                      "table; it gets no Git login, --api-key or --llm key of the agent's (it may be ARTEX's) - the "
                      "connection log marks each such record artex_owner=unknown", file=sys.stderr)
        return owner is None or owner == uid

    def credential_host_refusal(self, scheme, origin, port, headers, token, llm, keys):
        """Why a request the proxy would add a credential to (a Git login TOKEN, the --llm endpoint LLM, the
        --api-key/--publish KEYS) is refused, or None: its Host header must name the server the credential is
        bound to, the verified name (HTTPS) or, over plain http, the endpoint's name or pinned addresses (an --llm
        endpoint) or the host's loopback (a Git login for it). Never forwarded without the credential instead: the
        agent would learn nothing, and the human would not see the attempt."""
        if not (token or llm or keys) or self.logins_lifted(origin_host(origin)):
            return None  # (Pentest Mode: "lift everything" - the user's own logins too, 2026-12-30)
        if scheme == "https":
            names = {origin.lower().rstrip(".")}
            shown = next(iter(names))
        else:
            names, shown = (set(LOOPBACK_NAMES), "localhost") if token else (set(), None)
            for entry in self.config.get("llm") or []:
                if entry["name"] == llm:
                    names |= {str(entry["host"]).lower(), *entry.get("addresses", [])}
                    shown = str(entry["host"]).lower()
                    if shown in LOOPBACK_NAMES:
                        names |= LOOPBACK_NAMES
        problem = host_header_problem(headers, scheme, port, names, shown)
        if not problem:
            return None
        what = ", ".join(([f"the Git login for {origin}"] if token else []) + ([f"--llm {llm}"] if llm else [])
                         + [f"--api-key {name}" for name in keys])
        return f"{problem} ({what}); a request carrying it must name that server, so it was not sent"

    def has_http_rules(self, address):
        """ADDRESS is pinned for a host with HTTP rules: on any port, only HTTP the proxy can check gets there."""
        return self.rules.pins(address)

    def http_refused(self, origin, method, path, host_header=None, address=None):
        """Why the rules refuse METHOD PATH without a body (or hold it for a question), or None; see Ruleset.http.
        The rules that apply are those of every name the request could reach: the verified server name (ORIGIN,
        else address:port), the Host header (servers such as GitHub route by it, and one certificate covers many
        names) and the pinned addresses of ADDRESS, the destination."""
        facts = Ruleset.request(origin, method, path, [["Host", host_header]] if host_header else [], address)
        verdict = self.rules.http(facts)
        return None if verdict["decision"] == "allow" else verdict["reason"]

    def http_rule_body(self, parts, headers):
        """(pieces read, body) for body conditions: up to RULE_BODY_LIMIT of PARTS is read before anything goes
        to the server; a larger body is AMBIGUOUS. The pieces are passed on afterwards as they came."""
        early, data = [], b""
        for raw, payload in parts:
            early.append((raw, payload))
            data += payload
            if len(data) > RULE_BODY_LIMIT:
                return early, AMBIGUOUS
        return early, Ruleset.body(data, headers)

    def http_ask(self, verdict, method, url, host, path, body, asked_by=None, exact=None, more=None):
        """The human's answer to a request an ask rule holds (kind "http"); without approvals it is refused.
        ASKED_BY: the process and sandbox of the connection, shown in the question. EXACT: what else makes the
        request this one (its target as sent, its Host header), for the digest beside URL and BODY. MORE: further
        details of the question (the package guard's "package")."""
        lifted = None if verdict.get("ruleset") == PUBLISH_RULESET or (
            verdict.get("ruleset") == PACKAGE_RULESET and verdict.get("rule") == "malicious") else self.everything(host)
        if lifted:  # (--pentest-all: nothing about a request is asked - the privacy check and a malicious package aside)
            return {"decision": "allow", "scope": "once", "reason": f"{PENTEST_ALL_REASON} (the pentest profile {lifted})",
                    "pentest_all": lifted}
        if self.asker is None:
            return {"decision": "deny", "scope": "once", "reason": "asking is off (--ask off or no approvals)"}
        details = {"rule": verdict["rule"], "ruleset": verdict["ruleset"], "method": printable_text(method, 20),
                   "host": printable_text(host, 300), "path": printable_text(path, 2000),
                   "url": printable_text(url, 2000), "reason": printable_text(verdict["reason"], 1000),
                   **({"taint": verdict["taint"]} if verdict.get("taint") else {}), **(asked_by or {}),
                   **(more or {})}
        if isinstance(body, (dict, list)):
            details["body"] = printable_text(redacted_json(shortened(body)), 1000)
        # The digest of exactly this request (keyed: nobody can test guesses against a question's file): a request
        # with another query or body made while this one is asked gets a question of its own, never this answer.
        salt = self.__dict__.setdefault("ask_salt", secrets.token_bytes(32))
        exact_text = json.dumps([method, url, host, path, body, exact], ensure_ascii=True, default=repr).encode()
        details["call_digest"] = hashlib.blake2b(exact_text, key=salt, digest_size=16).hexdigest()
        return self.asker("http", details)

    def package_lookup(self, repository, reference, origin, headers, record):
        """(status, body) of GitHub's answer to the one question the package guard asks itself: which package the
        composer.json of REPOSITORY (owner/repo) at REFERENCE names - GET
        api.github.com/repos/REPOSITORY/contents/composer.json?ref=REFERENCE - for an archive no answer of Packagist
        named (PackageGuard.resolved: `composer install` from a lock file). It names what the agent's own request
        names and goes where that goes: to the same address, with the request's own Authorization (a private
        repository), when the archive is api.github.com's (ORIGIN, the verified name); for codeload.github.com's and
        github.com's to api.github.com where the run may reach that (url_allowed) and the network is not cut. Logged
        as "package-lookup". OSError (or what TLS and HTTP raise) when there is no answer within
        PACKAGE_LOOKUP_SECONDS: the archive is then not judged, which is said and asked about."""
        import http.client
        host, token = "api.github.com", None
        if not is_address_origin(origin) and Ruleset.name(origin) == host and (record or {}).get("destination"):
            address, _, port = str(record["destination"]).rpartition(":")
            address, port, token = address.strip("[]"), int(port), header(headers, "authorization")
        elif self.url_allowed(host) and not self.allow().get("cut"):
            address, port = host, 443
        else:
            raise OSError(f"{host} is not open to this run")
        path = f"/repos/{urllib.parse.quote(repository)}/contents/composer.json" + \
            (f"?ref={urllib.parse.quote(reference, safe='')}" if reference else "")
        started, status, error = time.monotonic(), None, None
        raw = (getattr(self, "connect", None) or socket.create_connection)((address, port), timeout=PACKAGE_LOOKUP_SECONDS)

        def cut():  # (the deadline of all of it: a server that sends a byte at a time never meets a read's own)
            with contextlib.suppress(OSError, ValueError, TypeError):
                raw.shutdown(socket.SHUT_RDWR)
        late = threading.Timer(PACKAGE_LOOKUP_SECONDS, cut)
        late.daemon = True
        late.start()
        try:
            with self.upstream_context(host, 443).wrap_socket(raw, server_hostname=host) as tls:
                connection = http.client.HTTPConnection(host, 443, timeout=PACKAGE_LOOKUP_SECONDS)
                connection.sock = tls
                connection.request("GET", path, headers={
                    "Host": host, "User-Agent": "sandbox-ai", "Accept": "application/vnd.github.raw+json",
                    "Connection": "close", **({"Authorization": token} if token else {})})
                response = connection.getresponse()
                status = response.status
                data = response.read(PACKAGE_COMPOSER_LIMIT + 1) if status == 200 else b""
                if len(data) > PACKAGE_COMPOSER_LIMIT:
                    raise ValueError("a composer.json larger than the guard reads")
                return status, data
        except Exception as exc:
            error = printable_text(f"{type(exc).__name__}: {exc}", 160)
            raise
        finally:
            late.cancel()
            with contextlib.suppress(OSError):
                raw.close()
            self.log({"event": "package-lookup", **({"connection": record["connection"]} if (record or {}).get("connection")
                                                     else {}),
                      "host": host, "method": "GET", "url": redact_text(f"https://{host}{path}"),
                      **({"status": status} if status is not None else {}), **({"error": error} if error else {}),
                      "ms": int((time.monotonic() - started) * 1000)})

    def package_found(self, origin, headers, method, target, record=None):
        """What the request METHOD TARGET asks a package registry for (package_request), None for any other request.
        The registry is told by every name the request could reach: the server's verified name (ORIGIN) and the Host
        header (a front end routes by it: an allowed host on the same one is no way to a registry past the guard).
        A path that servers read differently (a dot segment) names no package the guard could tell: {"kind":
        "ambiguous"}, refused. The registry may be a part of its host (PackageGuard.registry: a mirror's prefix, a
        registry of yours); an archive Composer takes from GitHub is the package Packagist's answer named for it
        (PackageGuard.resolved) - or, for one no answer named, the one its own composer.json names, which the guard
        asks GitHub for (package_lookup; RECORD: the connection's); and a repository that holds a listed Go module
        is that module, fetched without the module proxy (PackageGuard.vcs)."""
        method = method.upper()
        if method != "GET":
            # (Git's fetch itself, POST .../git-upload-pack: judged as its info/refs is - PackageGuard.vcs)
            if method != "POST" or not normal_path(target).endswith("/git-upload-pack"):
                return None
        claimed = host_name(header(headers, "host"))
        names = ([] if is_address_origin(origin) else [Ruleset.name(origin)]) + \
            ([Ruleset.name(claimed)] if claimed else [])
        whole = normal_path(target)
        registry = self.packages.registry(names, whole) if method == "GET" else None
        lookup = getattr(self, "package_lookup", None)

        def resolved(found):
            # (GitHub's archives: the question of which package one is goes to GitHub, never to a mirror)
            github = any(name in PACKAGE_GITHUB for name in names)
            return self.packages.resolved(found, github=github, fetch=None if not github or lookup is None else (
                lambda repository, reference: lookup(repository, reference, origin, headers, record)))
        if registry is None:
            archive = self.packages.archived(names, whole) if method == "GET" else None
            if archive is not None:  # (github.com/OWNER/REPO/archive/...: read as codeload's, where it sends on to)
                return {"ecosystem": "packagist", "kind": "ambiguous", "name": None, "version": None} \
                    if ambiguous_path(target) else resolved(archive)
            # (a download address a registry you named said for a package, on whatever host; then Git's requests)
            return (self.packages.attributed(names, whole) if method == "GET" else None) or \
                self.packages.vcs(names, target, method)
        ecosystem, path, loose = registry
        if ambiguous_path(target):
            return {"ecosystem": ecosystem, "kind": "ambiguous", "name": None, "version": None}
        found = resolved(package_request(ecosystem, path, loose))
        if not loose:
            return found
        # A mirror, or a registry you named: its package lists are read for the download addresses they name
        # ("named"), such an address is that package and version - beside what the path reads as by itself -, and
        # a download nothing attributes is said (review L2), never passed silently.
        said = self.packages.attributed(names, whole)
        if found is not None and found["kind"] == "download":
            if said and (said["name"], said["version"]) != (found["name"], found["version"]):
                found.setdefault("also", []).append((said["name"], said["version"]))
            return found
        if said:
            return said
        unjudged = self.packages.unjudged(names, whole, ecosystem)
        if unjudged:
            return unjudged
        if found is not None and found["kind"] == "metadata":
            found["named"] = True
        return found

    def package_gate(self, found, method, url, host, path, entry, asked_by=None, exact=None):
        """Why the package guard refuses the request FOUND (package_found), or None: it passes (package_judged). In
        Pentest Mode (all_lifted: "lift everything") nothing of it holds - what a ruleset of the user's makes stricter
        than the mode open's report, a path servers read differently, a lookup that failed: it passes, reported in
        ENTRY ("pentest_all" with what it would have been, the package's "reported"), and nobody is asked (review P5)."""
        lifted = self.all_lifted(host)
        refusal = self.package_judged(found, method, url, host, path, entry, asked_by, exact, lifted=lifted)
        if refusal is None or not lifted:
            return refusal
        was = {key: entry.pop(key) for key in ("decision", "rule", "ruleset") if key in entry}
        entry.pop("approval", None)
        entry.setdefault("package", {"ecosystem": found.get("ecosystem")})["reported"] = was.get("rule") or "package-guard"
        entry["pentest_all"] = {"profile": lifted, "was": was.get("decision", "deny"), **({"rule": was["rule"]} if
                                "rule" in was else {}), "reason": printable_text(refusal, 300)}
        self.packages.release(found)
        return None

    def package_judged(self, found, method, url, host, path, entry, asked_by=None, exact=None, lifted=None):
        """Why the package guard refuses the request FOUND (package_found), or None: it passes. A download is judged
        (PackageGuard.verdict) and ENTRY, its record, gets "package"; what is held for a question waits for the
        human's answer here (LIFTED, Pentest Mode: not asked - refused here, passed by package_gate). A known
        malicious version is refused unless the human allows that one download once."""
        if found["kind"] == "ambiguous":
            entry.update(package={"ecosystem": found["ecosystem"]}, decision="deny", rule="ambiguous-path",
                         ruleset=PACKAGE_RULESET)
            return ("package guard: a path on a package registry that servers read differently (a dot segment); "
                    "which package it names cannot be told, so it stays refused")
        if found["kind"] == "unreadable":
            entry.update(package={"ecosystem": found["ecosystem"]}, decision="deny", rule="unreadable-name",
                         ruleset=PACKAGE_RULESET)
            return ("package guard: a package name longer than any registry takes; which package it names cannot be "
                    "looked up, so it stays refused")
        if found["kind"] == "unjudged":
            # Said, never silent: once per run and registry as a safeguard record ("unjudged_first"), and in the
            # record of every such download.
            where = found["registry"]
            package = entry["package"] = {"ecosystem": found["ecosystem"], "unjudged": True, "registry": where}
            if found.get("ask") and where not in self.packages.unjudged_allowed:
                # An archive of GitHub that could be a listed Composer package, and GitHub did not say which package
                # it is (PackageGuard.resolved): the human decides - for this one, or for the run's further ones.
                package.update(repository=found["repository"], why=found["why"])
                reason = (f"package guard: the archive of github.com/{printable_text(found['repository'], 200)} is not "
                          f"judged - GitHub did not say which Composer package it is ({found['why']}), so it is not "
                          "looked up in the known malicious packages")
                entry.update(decision="ask", rule="not-judged", ruleset=PACKAGE_RULESET)
                answer = self.http_ask({"rule": "not-judged", "ruleset": PACKAGE_RULESET, "reason": reason}, method,
                                       url, host, path, None, asked_by, exact) if not lifted else {"decision": "deny"}
                entry["approval"] = approval_record(answer)
                if answer.get("decision") != "allow":
                    return (f"{not_approved(answer, reason)}; your answer to its question lets it pass not judged (an "
                            "answer for the run: every such archive of the run), and with api.github.com open to the "
                            "run (sandbox-ai net allow) the guard asks GitHub which package an archive is")
                if answer.get("scope") in ("run", "always"):
                    self.packages.unjudged_allowed.add(where)
            elif found.get("ask"):
                package.update(repository=found["repository"], why=found["why"])
            if self.packages.first(("unjudged", where)):
                package["unjudged_first"] = True
            return None
        if found["kind"] != "download":
            return None
        held = found.get("held")
        if held:
            # Its archive was refused in this run (PackageGuard.hold): the repository would deliver the same
            # package by Git - the same answer, recorded, no second question.
            spec = f"packagist:{held['name']}" + (f"@{held['version']}" if held.get("version") else "")
            vcs = found.get("form") == "vcs"
            entry.update(package={"ecosystem": "packagist", "name": held["name"], "version": held.get("version"),
                                  "form": "vcs" if vcs else "dist", "held": held["check"]},
                         decision="deny", rule=held["check"], ruleset=PACKAGE_RULESET)
            would = "Git would deliver the same package" if vcs else \
                "an archive by a branch or another tag could deliver the same package"
            return (f"{held['reason']}; its repository is refused in this run as its archive was ({would}): allow "
                    f"the archive - its question, or sandbox-ai packages allow {spec} - and fetch again")
        self.decisions()  # (the run's decisions per kind, read anew when the supervisor changed them)
        try:
            verdict = self.packages.verdict(found)
        except Exception as exc:  # noqa: BLE001 - a lookup that fails refuses, and says so (never a silent close)
            entry.update(package={"ecosystem": found["ecosystem"], "name": found.get("name"),
                                  "version": found.get("version"), "malicious_checked": False,
                                  "unchecked": "the lookup failed"},
                         decision="deny", rule="lookup-failed", ruleset=PACKAGE_RULESET)
            return (f"package guard: the lookup of {found['ecosystem']} {printable_text(str(found.get('name')), 214)} in "
                    f"the known malicious packages failed ({printable_text(type(exc).__name__, 60)}: "
                    f"{printable_text(str(exc), 200)}), so the download stays refused; sandbox-ai packages status "
                    "shows the copy")
        package, decision, check = dict(verdict["package"]), verdict["decision"], verdict["check"]
        entry["package"] = package
        if found.get("form") == "vcs":
            package["form"] = "vcs"  # (the module's repository, not the module proxy: no version is told)
        if found.get("young") and verdict["reason"]:
            # (H5) Git names no version: the repository's youngest release is what is judged, and said so.
            package["note"] = "Git fetches the repository with every version, this one too"
            verdict = {**verdict, "reason": f"{verdict['reason']} - {package['note']}"}
        if package.get("unchecked") and self.packages.first(("unchecked", package["ecosystem"])):
            # Said once per run and ecosystem (the record of every download carries "malicious_checked": false):
            # the safeguards show it, with what fetches the copy.
            package["unchecked_first"] = True
        if verdict["audit"]:
            entry["audit"] = [*entry.get("audit", []), *verdict["audit"]]
        decided = [(item["category"], item["setting"]) for item in verdict.get("decided") or []]
        if decision == "allow":
            if decided:  # passed without a question because the run says so: recorded, with the setting named
                package["decided"] = ", ".join(f"{category}={setting}" for category, setting in decided)
                entry["approval"] = decide_answer(decided)
            self.packages.release(found)
            return None
        if decision == "report":
            package["reported"] = check
            if check == "malicious" and self.packages.first(("malicious", package["ecosystem"], package["name"],
                                                             package.get("version"))):
                package["reported_first"] = True  # (the security mode open: said once per version, every one logged)
            self.packages.release(found)
            return None
        spec = f"{package['ecosystem']}:{package['name']}" + (f"@{package['version']}" if package["version"] else "")
        malicious = check == "malicious"
        how = ("a known malicious version is never allowed by a list or for a run: only your answer to its "
               "question allows this one download (or the security mode open, which reports it)" if malicious else
               f"to allow it in every run of the project: sandbox-ai packages allow {spec}")
        entry.update(decision="deny" if decision in ("deny", "block") else "ask", rule=check, ruleset=PACKAGE_RULESET)
        if decided and decision == "deny":  # refused without a question because the run says so
            package["decided"] = ", ".join(f"{category}={setting}" for category, setting in decided)
            entry["approval"] = decide_answer(decided)
            self.packages.hold(found, check, verdict["reason"])
            return (f"{verdict['reason']}; refused without a question by the run's setting "
                    f"{', '.join(decide_text(c, v) for c, v in decided)} (sandbox-ai approvals can change it); {how}")
        if decision == "block" or (decision == "deny" and not malicious):
            self.packages.hold(found, check, verdict["reason"])
            return f"{verdict['reason']}; {how}" if decision == "deny" else verdict["reason"]
        shown = {key: printable_text(str(value), 300) if isinstance(value, str) else value
                 for key, value in package.items()}
        answer = {"decision": "deny"} if lifted else self.http_ask(
            {"rule": check, "ruleset": PACKAGE_RULESET, "reason": verdict["reason"]}, method, url, host, path, None,
            asked_by, exact, more={"package": {**shown, **({} if malicious else {"allow": f"sandbox-ai packages allow {spec}"})},
                                   **({} if malicious or check not in DECIDE_OF_CHECK
                                      else {"category": DECIDE_OF_CHECK[check]})})
        entry["approval"] = approval_record(answer)
        if answer.get("decision") == "allow":
            self.packages.release(found)
            return None
        # (the human's no, or no answer yet: the repository that would deliver the same package is refused too)
        self.packages.hold(found, check, verdict["reason"])
        return f"{not_approved(answer, verdict['reason'])}; {how}"

    def limits_note(self, entry, origin, headers, reply_headers, status, billing, llm_target):
        """The limits an answer's headers say (rate_limit_record) into the connection record ("limits") and the run's
        spend log (LimitsRecorder); the record, or None (none said, the setting usage_limits off, a request that is
        no model request). Never fails the request."""
        try:
            if self.spend is None or self.spend.config.get("limits") is False:
                return None
            provider = limits_provider(origin, reply_headers, llm_target)
            if provider is None:
                return None
            record = rate_limit_record(provider, reply_headers, kind=billing if billing in ("api", "subscription")
                                       else None, status=status)
            if record is None:
                return None
            if llm_target is not None:
                record["kind"] = "key"  # (an --llm server's key: the account its active poll keeps too)
            record["alias"] = limits_alias(llm_target, headers, record["kind"],
                                           via=limits_bare(origin) if llm_target is None and not limits_host(origin) else None,
                                           account=limits_account(headers, reply_headers))
            entry["limits"] = record
            recorder = self.__dict__.get("limits_recorder")
            if recorder is None:
                recorder = self.limits_recorder = LimitsRecorder(self.spend.write)
            recorder.note(record)
            return record
        except Exception:  # noqa: BLE001 - the limits' record is an extra: the request goes on without it
            return None

    def package_learned(self, found, status, pieces, size, reply_headers, entry):
        """The registry answered the metadata request FOUND (PIECES of SIZE bytes, read as they passed): its release
        dates are kept for the downloads that follow, and ENTRY, its record, says what is worth telling - a name the
        registry does not know, a package younger than the guard's new_name_days, an answer that could not be read."""
        news = self.packages.read(found, status, pieces, size, reply_headers)
        if news:
            entry["package"] = {"ecosystem": found["ecosystem"], "name": found["name"],
                                "metadata": found.get("form"), **news}

    @staticmethod
    def next_request_or_upstream_gone(stream, client, replies, upstream, timeout=None):
        """Between two requests of a kept-alive connection: True once the client sends its next one, False when the
        server closes its idle side first (or neither speaks within IDLE_TIMEOUT). A server that closes idle
        connections (LM Studio, Ollama and others after a few seconds) left the client's connection open; the
        client's next request then met a closed server and got no answer ("the socket connection was closed
        unexpectedly", OpenCode's red line). Closed along with it, the client opens a new one instead."""
        def pending(sock):
            try:
                return sock.pending() if hasattr(sock, "pending") else 0
            except (OSError, ValueError):
                return 0
        if stream.buffer or pending(client):
            return True
        try:
            ready = wait_ready([client, upstream], (), IDLE_TIMEOUT if timeout is None else timeout)[0]
        except (OSError, ValueError):
            return False
        # The client first: its request goes on. Else the server spoke unasked - its close, a TLS close_notify, or a
        # "408 Request Timeout" before it closes: the connection ends either way (a reply nobody asked for would be
        # taken for the answer to the next request).
        return client in ready

    def bad_request(self, client, record, reason, status=400, host=None, **fields):
        """Refuse a request the proxy must not pass on as it came (it could be read differently by the server: framing, a
        second Host, a fragment ...): the client is TOLD - "sandbox-ai: ..." and the reason, never a bare 400 or a closed
        connection, which a tester takes for the target's own answer - with the switch that passes it (parse-safety for
        HOST, the server's) - and the log says it as a denial."""
        message = f"sandbox-ai: refused: {printable_text(reason, 300)} (every request is read as the server will read " \
                  "it; this one could be read two ways; the human passes such requests as they come: sandbox-ai " \
                  f"approvals kinds RUN parse-safety@{printable_text(host or 'HOST', 253)}=off)\n"
        send_all(client, f"HTTP/1.1 {status} {'Request Header Fields Too Large' if status == 431 else 'Bad Request'}\r\n"
                         f"Content-Type: text/plain\r\nContent-Length: {len(message.encode())}\r\nConnection: close\r\n"
                         f"\r\n{message}".encode())
        self.log({**record, "event": "denied", **fields, "reason": printable_text(reason, 300)})

    def parse_safety_off(self, origin):
        """The setting that turned parse safety off for the server ORIGIN (parse-safety[@HOST]=off, a pentest profile's),
        or None where it holds (on: the default)."""
        try:
            key, value = self.decision_scope("parse-safety", origin_host(origin))
        except (ValueError, TypeError):
            return None
        return key if value == "off" else None

    @staticmethod
    def parse_safety_way(reason, origin):
        """REASON (another protocol where only HTTP the proxy reads goes) with the human's switch that passes it, named
        for ORIGIN's host: an address opened with --allow-net is every port and protocol, but on 80 and 443 (and where
        HTTP rules hold) another protocol would carry HTTP past the checks - the refusal says how to lift it (the user
        2026-12-30: "allow-net ... alle ports"; it said only what was refused)."""
        try:
            host = origin_host(origin)
        except (ValueError, TypeError):
            host = "HOST"
        return (f"{reason}; the human passes other protocols there as they come: sandbox-ai approvals kinds RUN "
                f"parse-safety@{printable_text(host, 253)}=off")

    def raw_relay(self, left, right, record, reason, decided, started=None, sent=b"", greeting=b"", **fields):
        """Relay LEFT (the client's side) and RIGHT (the server's) unread - SENT (what was read of the client) to the server
        and GREETING (of the server) to the client first - and log it as "raw": the setting that DECIDED, REASON, the bytes
        and time, and the first RAW_FIRST bytes each way (hex), so that a report shows what went through."""
        counts, started = [len(sent), len(greeting)], time.monotonic() if started is None else started
        first = {"out": bytearray(sent[:RAW_FIRST]), "in": bytearray(greeting[:RAW_FIRST])}

        def seen(way):
            def keep(data):
                if len(first[way]) < RAW_FIRST:
                    first[way] += data[:RAW_FIRST - len(first[way])]
            return keep
        pushes = self.raw_push_guard(decided)
        if pushes is not None and pushes(sent):
            self.raw_push_ended(record, decided, started)
            return
        if sent:
            send_all(right, sent)
        if greeting:
            send_all(left, greeting)

        def outbound(data):
            seen("out")(data)
            if pushes is not None and pushes(data):
                raise OSError("a push in a connection relayed raw")  # (ends the relay: the piece is not sent)
        captured = CapturedRelay(self, None, capture_limit_of(self.config))  # (the bytes as they went: runtime_16)
        captured.seen(sent, greeting)
        relay(left, right, counts, idle=self.relay_idle(record),
              **captured.hooks(outbound=outbound, watch=lambda data: seen("in")(data)))
        if pushes is not None and pushes.found:
            captured.drop()
            self.raw_push_ended(record, decided, started)
            return
        self.log({**record, "event": "raw", **captured.fields(record), **fields, "reason": printable_text(reason, 300),
                  "decided": decided,
                  "bytes_out": counts[0], "bytes_in": counts[1], "ms": int((time.monotonic() - started) * 1000),
                  **{f"first_{way}": bytes(data).hex(" ") for way, data in first.items() if data}})

    def raw_push_guard(self, decided):
        """Where a pentest profile (DECIDED: its "profile:NAME") turned parse safety off and the privacy check of pushes
        is on: a callable that is true for the piece of a connection relayed unread in which a Git push (receive-pack,
        across pieces) begins - its .found says one did - else None. The push check stays under --pentest-all (the
        human: review of ARTEX r5); the human's own parse-safety@HOST=off is his choice."""
        if not str(decided or "").startswith(PROFILE_KEY) or not self.push_checked():
            return None
        tail = [b""]

        def pushed(data):
            text = (tail[0] + bytes(data or b"")).lower()
            tail[0] = text[-15:]
            if b"receive-pack" in text or b"receive%2dpack" in text:
                pushed.found = True
            return pushed.found
        pushed.found = False
        return pushed

    def raw_push_ended(self, record, decided, started=None):
        """The record of a connection relayed unread that a Git push ended (raw_push_guard)."""
        self.log({**record, "event": "denied", "decided": decided, "reason": "a Git push in a connection the pentest "
                  "profile relays unread (parse safety off): the privacy check of pushes reads every push, so the "
                  "connection was ended before it reached the server - push over a connection the proxy reads",
                  **({"ms": int((time.monotonic() - started) * 1000)} if started is not None else {})})

    def unsafe(self, stream, client, upstream, origin, record, reason, sent=b"", status=400, **fields):
        """A request the proxy cannot read the one way the server will (REASON): refused and said (bad_request) where
        parse safety holds for ORIGIN; where it is off, passed on AS IT CAME - SENT (what was read of it) and what the
        client sent after, byte for byte - and the rest of the connection relayed unread, logged as "raw" with the
        setting that decided. Nothing of it is searched then (the secret guard, the canaries, the push check, the rules
        per request): what the human chose with parse-safety=off. The head the proxy reads is still bounded (HEAD_LIMIT):
        a longer one is not held in memory, it goes on in pieces as it comes."""
        decided = self.parse_safety_off(origin)
        if decided is None:
            host = None
            with contextlib.suppress(ValueError, TypeError):
                host = origin_host(origin)
            self.bad_request(client, record, reason, status=status, host=host, **fields)
            return
        data, stream.buffer = sent + stream.buffer, b""
        self.raw_relay(client, upstream, record, reason, decided, sent=data, **fields)

    def exchange(self, stream, client, upstream, scheme, origin, record):
        """HTTP/1.1 requests and responses on one connection, until either side ends it. ORIGIN is the
        server as the proxy knows it (the name its certificate was checked for, else address:port); the
        push check goes by it, never by the agent's Host header."""
        replies = Stream(upstream)
        limit = int(self.config.get("body_limit", 65536))
        answer_limit = self.answer_limit()  # (what an answer's body is kept to: response_limit)
        answer_media = self.config.get("response_media") is True
        debug = self.config.get("tls_debug") is True
        served = 0
        # ARTEX's connection (--artex): no credential of the agent's (artex_client), told once for the connection.
        artex = self.artex_client(client, record) if self.config.get("artex") else False
        while True:
            current = {}
            try:
                if served and not self.next_request_or_upstream_gone(stream, client, replies, upstream):
                    return  # the server closed its idle connection: the client's goes too, before it sends on it
                served += 1
                try:
                    head = stream.head()
                except ValueError as exc:  # (a head over HEAD_LIMIT, or empty lines without end: said, not just closed)
                    if "closed inside" in str(exc):
                        raise
                    self.unsafe(stream, client, upstream, origin, record, str(exc),
                                status=431 if "too large" in str(exc) else 400)
                    return
                if head is None:
                    # (the client ended its connection between two requests: the server's side is idle)
                    return served > 1 and not stream.buffer and not replies.buffer
                started = time.monotonic()
                if debug:
                    DEBUG_TAP.tap = AnswerTap(client, record.get("connection"), started)
                try:
                    line, headers = parse_head(head, strict=True)
                except ValueError as exc:  # (what a server could read differently: refused, and the client is told)
                    self.unsafe(stream, client, upstream, origin, record, str(exc), sent=head)
                    return
                method, _, rest = line.partition(" ")
                # Exactly METHOD SP TARGET SP VERSION, no fragment (RFC 9112): a lenient server could read another
                # target than the one the rules and the push check saw (/x#/../gists, or "/x /gists").
                if not REQUEST_LINE.fullmatch(line) or "#" in rest.rpartition(" ")[0]:
                    words = line.split(" ")
                    reason = ("a request target longer than 8000 characters" if len(words) == 3 and len(words[1]) > 8000
                              else "a method longer than 20 characters" if len(words) == 3 and len(words[0]) > 20
                              else "a malformed request line (one space each, no fragment)")
                    self.unsafe(stream, client, upstream, origin, record, reason, sent=head,
                                method=printable_text(method, 20),
                                request_line=printable_text(record_text(line), 500),
                                request={"headers": record_headers(headers)})
                    return
                if sum(1 for name, _ in headers if name.lower() == "host") > 1:
                    # Servers disagree on which one counts; rules and logs must see the one that is used.
                    self.unsafe(stream, client, upstream, origin, record, "more than one Host header", sent=head,
                                method=printable_text(method, 20),
                                request={"headers": record_headers(headers)})
                    return
                hopped = [token for name, value in headers if name.lower() == "connection"
                          for token in (part.strip().lower() for part in value.split(",")) if token in HOP_BY_HOP_REFUSED]
                if hopped:
                    # "Connection: Content-Length": the next hop removes the header (RFC 9110 7.6.1), so a front end
                    # behind the server reads the framing, the host or the encoding the proxy read differently.
                    self.unsafe(stream, client, upstream, origin, record, f"a Connection header that names "
                                f"{printable_text(', '.join(hopped), 100)}, which a hop would remove from the request",
                                sent=head, method=printable_text(method, 20),
                                request={"headers": record_headers(headers)})
                    return
                try:
                    request_framing(headers, line)  # (ambiguous framing - smuggling - refused before anything is decided)
                except ValueError as exc:
                    self.unsafe(stream, client, upstream, origin, record, str(exc), sent=head,
                                method=printable_text(method, 20),
                                request={"headers": record_headers(headers)})
                    return
                if self.dns_lists or self.exfil_list or self.connectors is not None:  # the Host header names a
                    # host on a list (also behind TLS), or claude.ai's MCP proxy while the connectors are off
                    given = host_authority(header(headers, "host") or "")
                    listed = self.dns_listed(host=given[0] if given and not maybe_address(given[0]) else None,
                                             way="host") or (self.dns_listed(host=origin.rsplit(":", 1)[0].lower(),
                                                                             way="host")
                                                             if not is_address_origin(origin) else None)
                    if listed:
                        message = f"sandbox-ai: {listed['reason']}\n".encode()
                        send_all(client, b"HTTP/1.1 403 Forbidden\r\nContent-Type: text/plain\r\nConnection: close\r\n"
                                 + f"Content-Length: {len(message)}\r\n\r\n".encode() + message)
                        self.log({**record, "event": "denied", "method": printable_text(method, 20),
                                  "host_header": printable_text(header(headers, "host"), 300), **listed,
                                  "request": {"headers": record_headers(headers)}})
                        return
                fronted = self.by_name_host(record, scheme, int(str(record.get("destination", "")).rsplit(":", 1)[-1]
                                                                or 0), headers)
                if not fronted and getattr(upstream, "unverified", False) and host_claimed(headers, origin) and \
                        not self.fronting_lifted(origin):
                    # The SNI of a connection nobody verified is the agent's claim, and the rules, the push check and the
                    # privacy check judged that name: a request that names another site in its Host (which a front end
                    # routes by) is the same domain fronting as through an address that passed by name.
                    fronted = (f"the server's certificate was not verified on this connection (untrusted certificate), so "
                               f"each of its requests must name {printable_text(origin_host(origin), 253)} as its Host; "
                               f"this one names {printable_text(header(headers, 'host'), 300)}")
                if fronted:  # (no domain fronting through an address that passed by name)
                    message = f"sandbox-ai: {fronted}\n".encode()
                    send_all(client, b"HTTP/1.1 403 Forbidden\r\nContent-Type: text/plain\r\nConnection: close\r\n"
                             + f"Content-Length: {len(message)}\r\n\r\n".encode() + message)
                    self.log({**record, "event": "denied", "method": printable_text(method, 20),
                              "rule": "(by-name)" if record.get("by_name") else "(unverified)",
                              "host_header": printable_text(header(headers, "host"), 300), "reason": fronted,
                              "request": {"headers": record_headers(headers)}})
                    return
                target = rest.rpartition(" ")[0] or rest
                # Logged and asked about as where it goes: the verified name (else the address), never the Host
                # header the agent wrote; a Host naming something else is kept beside it as a claim.
                authority, claim = verified_authority(scheme, origin, record, header(headers, "host"))
                if claim is not None:
                    # An address open for the run's hosts alone (named_only): a Host header that names another site is
                    # the claim a server name is - a front end of many sites routes by it.
                    with self.lock:
                        named = (self.live.get(record.get("connection")) or {}).get("named")
                    # (the kill switch at "api" judges the Host header itself, below)
                    # (host_routed: "Host: NAME:" or a port that is no port names NAME to a front end all the same)
                    routed = host_routed(header(headers, "host"))
                    given = (routed, None) if routed and named and "api" not in cut_modes(self.allow().get("cut")) \
                        else None
                    with self.lock:
                        entry = self.live.get(record.get("connection")) or {}
                    if not named and "api" not in cut_modes(self.allow().get("cut")) and header(headers, "host"):
                        host_given = (routed, None) if routed else None
                        if host_given and not maybe_address(host_given[0]):
                            destination = str(record.get("destination", ""))
                            where = destination.rpartition(":")
                            refusal = self.name_gate(b"\x16" if scheme == "https" else b"", where[0].strip("[]"),
                                                     int(where[2]) if where[2].isdigit() else 0, record,
                                                     entry if entry else {}, name=host_given[0])
                            if refusal:  # (F1b: a Host that names a new site on an address the human opened)
                                message = f"sandbox-ai: refused: {refusal}\n".encode()
                                send_all(client, b"HTTP/1.1 403 Forbidden\r\nContent-Type: text/plain\r\n"
                                         b"Connection: close\r\n" + f"Content-Length: {len(message)}\r\n\r\n".encode()
                                         + message)
                                self.log({**record, "event": "denied", "method": printable_text(method, 20),
                                          "rule": "(host)", "host_header": claim, "reason": refusal,
                                          "request": {"headers": record_headers(headers)}})
                                return
                    if given and not maybe_address(given[0]) and not self.released_name(given[0]):
                        reason = (f"this connection's address is open for the hosts this run allows, and the Host header "
                                  f"names {printable_text(given[0], 253)}, which is none of them (a server of many sites "
                                  "routes by it); the human allows it: sandbox-ai net allow RUN --allow-host "
                                  f"{printable_text(given[0], 253)}")
                        message = f"sandbox-ai: {reason}\n".encode()
                        send_all(client, b"HTTP/1.1 403 Forbidden\r\nContent-Type: text/plain\r\nConnection: close\r\n"
                                 + f"Content-Length: {len(message)}\r\n\r\n".encode() + message)
                        self.log({**record, "event": "denied", "method": printable_text(method, 20), "rule": "(host)",
                                  "host_header": claim, "reason": reason,
                                  "request": {"headers": record_headers(headers)}})
                        return
                # A proxy request (an absolute-form target - not a "://" somewhere in a query -, CONNECT) asks this
                # server to go on to another one: a decision per host (proxy-requests@HOST), never a bare refusal.
                inner = proxy_request_of(method, target, origin,
                                         int(str(record.get("destination", "")).rsplit(":", 1)[-1] or 0))
                notes, tunnel = {}, False
                if inner is not None and inner["kind"] == "same":
                    target, inner = inner["path"], None  # (the server's own URL: an ordinary request)
                if inner is not None:
                    refusal, info = self.proxy_gate(inner, method, origin, authority, claim, record, headers, target,
                                                    f"{scheme}://{authority}")
                    if refusal is not None:
                        guard_refusal(self, client, refusal, {**record, "method": method,
                                                              "url": record_text(printable_text(target, 1000))}, headers)
                        return
                    notes["proxy_request"], tunnel = info, inner["kind"] == "connect"
                    target = "/" if tunnel else (urllib.parse.urlsplit(target).path or "/") + (
                        f"?{urllib.parse.urlsplit(target).query}" if urllib.parse.urlsplit(target).query else "")
                url = f"{scheme}://{authority}{target}"
                if self.exfil_list or self.relay_list:
                    given = host_authority(header(headers, "host") or "")
                    names = [name for name in dict.fromkeys([origin_host(origin), given[0] if given else None])
                             if name and not maybe_address(name)]
                    refusal = self.service_gate(names, normal_path(target), method, redact_text(url), authority, record,
                                                headers, target, claim, notes)
                    if refusal is not None:
                        guard_refusal(self, client, refusal, {**record, "method": method, "url": record_text(url)}, headers)
                        return
                held = self.allow().get("cut")
                if scheme == "https" and "api" in cut_modes(held):
                    # The kill switch at "api": the handshake named one of the model API's hosts (cut_name_allows), and
                    # so must each request's Host header - a front end routes by it, so another site behind the same
                    # one (domain fronting) is no model API. Without a Host header the verified name stands.
                    given = header(headers, "host")
                    found = host_authority(given) if given is not None else (origin.lower().rstrip("."), None)
                    destination = str(record.get("destination", ""))
                    if found is None or not cut_name_allows(held, destination.rsplit(":", 1)[0].strip("[]"),
                                                            destination.rsplit(":", 1)[-1], found[0]):
                        reason = cut_reason(held) + " (its Host header names none of the model API's hosts)"
                        message = f"sandbox-ai: {reason}\n".encode()
                        send_all(client, b"HTTP/1.1 403 Forbidden\r\nContent-Type: text/plain\r\nConnection: close\r\n"
                                 + f"Content-Length: {len(message)}\r\n\r\n".encode() + message)
                        self.log({**record, "event": "denied", "method": printable_text(method, 20),
                                  "host_header": printable_text(given, 300), "reason": reason,
                                  "request": {"headers": record_headers(headers)}})
                        return
                # A protocol switch makes the rest of the connection bytes the proxy only relays: WebSockets (their
                # handshake is checked like any request) are the one switch allowed. An h2c upgrade would carry every
                # later request as HTTP/2, past the rules and the push check, so any other Upgrade is taken off the
                # wire (the client goes on in HTTP/1.1) and a server that switches anyway is cut off below.
                upgrades = [token.strip().lower() for name, value in headers if name.lower() == "upgrade"
                            for token in value.split(",")]
                websocket = upgrades == ["websocket"]
                # (parse-safety off: the upgrade goes on as it came, and a switch of the server is relayed unread)
                upgrade_kept = self.parse_safety_off(origin) if upgrades and not websocket else None
                if upgrades and not websocket and upgrade_kept is None:
                    head = re.sub(rb"(?im)^(?:upgrade|http2-settings)[ \t]*:[^\r\n]*\r\n", b"", head)
                # Where the request really goes: the server the proxy verified, with the path from the request
                # line. Never the agent's Host header.
                path = normal_path(target)
                # (with its port where it is not the scheme's own: a push to :8443 was asked about, and remembered
                # always, as the repository on 443 - review 2026-12-02 r1-2)
                # (what a host is granted by its name goes by the name somebody proved: proven_origin)
                proven = self.proven_origin(upstream, origin, record)
                checked = f"{scheme}://{verified_authority(scheme, proven, record, None)[0]}{path}"
                entry = {**record, "event": "http", "method": method, "url": record_text(url),
                         **({"host_header": claim} if claim else {}), **notes}
                if upgrades and not websocket:
                    entry["upgrade_kept" if upgrade_kept else "upgrade_removed"] = printable_text(", ".join(upgrades), 200)
                    if upgrade_kept:
                        entry["decided"] = upgrade_kept
                current["entry"] = entry
                everything = self.everything(origin)
                if everything:  # (--pentest-all: each request that goes on under it says so in the log)
                    entry["pentest_all"] = {"profile": everything}
                destination = str(record.get("destination", "")).rsplit(":", 1)[0].strip("[]") or None
                parts, facts = None, None
                if self.rules.http_active:
                    facts = Ruleset.request(origin, method, target, headers, destination)
                    facts["model_api"] = model_api_endpoint(
                        self.config.get("llm"), scheme, origin,
                        int(str(record.get("destination", "")).rsplit(":", 1)[-1] or 0), path, headers,
                        target) is not None
                    facts["taint"] = self.taint()
                    if facts["taint"]:
                        entry["tainted"] = facts["taint"].get("since")
                    if self.rules.needs_body(facts):
                        # Read before the decision and before anything reaches the server; passed on as it came.
                        framing = request_framing(headers, line)
                        head = self.continued(client, head, headers)
                        parts = stream.body(framing, request=True)
                        early, facts["body"] = self.http_rule_body(parts, headers)
                        facts["body_read"] = True
                        parts = itertools.chain(early, parts)
                    ruled = self.rules.http(facts)
                    entry.update(decision=ruled["decision"], rule=ruled["rule"], ruleset=ruled["ruleset"],
                                 **Ruleset.audited(ruled))
                    refusal = ruled["reason"] if ruled["decision"] == "deny" else None
                    lifted = self.rule_lifted(ruled, origin)
                    if lifted:  # (--pentest-all: a rule of what the request holds passes, recorded with what it said)
                        entry["pentest_all"], refusal = {"profile": lifted, "was": ruled["decision"]}, None
                    elif ruled["decision"] == "ask":
                        answer = self.http_ask(ruled, method, redact_text(url), authority,
                                               facts["paths"][0] or "/", facts["body"],
                                               {**self.asked_by(record), **({"host_header": claim} if claim else {})},
                                               exact=[target, header(headers, "host")])
                        entry["approval"] = approval_record(answer)
                        if answer.get("decision") != "allow":
                            refusal = not_approved(answer, ruled["reason"])
                    if refusal:
                        message = f"sandbox-ai: {refusal}\n".encode()
                        send_all(client, b"HTTP/1.1 403 Forbidden\r\nContent-Type: text/plain\r\nConnection: close\r\n"
                                 + f"Content-Length: {len(message)}\r\n\r\n".encode() + message)
                        request = {"headers": record_headers(headers)}
                        if self.debug:  # what it would have sent, read after the refusal went out
                            request["body"] = self.refused_body(client, stream, parts, headers, limit)
                        self.log({**entry, "event": "denied", "reason": refusal, "request": request})
                        current.pop("entry", None)
                        return
                found = self.package_found(origin, headers, method, target, record) \
                    if self.packages is not None else None
                if found is not None:
                    # The package guard: a download is judged before anything goes to the registry.
                    refusal = self.package_gate(found, method, redact_text(url), authority, path or "/", entry,
                                                {**self.asked_by(record), **({"host_header": claim} if claim else {})},
                                                exact=[target, header(headers, "host")])
                    if refusal:
                        message = f"sandbox-ai: {refusal}\n".encode()
                        send_all(client, b"HTTP/1.1 403 Forbidden\r\nContent-Type: text/plain\r\nConnection: close\r\n"
                                 + f"Content-Length: {len(message)}\r\n\r\n".encode() + message)
                        self.log({**entry, "event": "denied", "reason": refusal,
                                  "request": {"headers": record_headers(headers)}})
                        current.pop("entry", None)
                        return
                    if found["kind"] == "metadata":
                        head = self.packages.metadata_head(head, found, headers)
                    else:
                        found = None
                if parts is None:
                    framing = request_framing(headers, line)
                    head = self.continued(client, head, headers)
                    parts = stream.body(framing, request=True)
                # (a gzip or deflate body: unpacked once, by the canary search, for the secret guard too)
                unpack = secret_follow(self, headers, proven, claim) if self.secret_guard is not None else None
                parts = canary_request(self, head, parts, headers, entry, record, origin, unpack)
                if not tunnel:
                    # The pentest profile's rate limit and window (a request over the rate waits), before it is read.
                    port_ = int(str(record.get("destination", "")).rsplit(":", 1)[-1] or 0)
                    self.profile_gate(entry, origin, scheme, port_, path, target, headers)
                    # The URLs the request carries (embedded-urls@HOST): judged before anything of it goes out.
                    parts = embedded_request(self, current, target, headers, parts, entry, record, origin, method,
                                             authority, path, claim, scheme, port_)
                    # The attack patterns (xss, sqli, ... destructive-sql): looked for only where a decision names one.
                    parts = attack_request(self, current, target, headers, parts, entry, record, origin, method,
                                           authority, path, claim, scheme, port_)
                kind = lfs_request_kind(method, path, headers) if self.checker is not None and \
                    not self.privacy_lifted() else None
                if kind:
                    body = None
                    if kind == "batch":  # (a download's batch goes on: only an upload is held)
                        early, body = self.http_rule_body(parts, headers)
                        parts = itertools.chain(early, parts)
                    if kind != "batch" or lfs_batch_uploads(body):
                        held = {"rule": "lfs-upload", "ruleset": "privacy-check", "reason": LFS_UPLOAD_REASON}
                        answer = self.http_ask(held, method, redact_text(url), authority, path or "/", body,
                                               self.asked_by(record), exact=[target, header(headers, "host")])
                        entry.update(lfs=kind, approval=approval_record(answer))
                        if answer.get("decision") != "allow":
                            refusal = not_approved(answer, LFS_UPLOAD_REASON)
                            message = json.dumps({"message": f"sandbox-ai: {refusal}"}).encode() + b"\n"
                            send_all(client, b"HTTP/1.1 403 Forbidden\r\nContent-Type: application/vnd.git-lfs+json"
                                     b"\r\nConnection: close\r\n" + f"Content-Length: {len(message)}\r\n\r\n".encode()
                                     + message)
                            self.log({**entry, "event": "denied", "reason": refusal,
                                      "request": {"headers": record_headers(headers)}})
                            current.pop("entry", None)
                            return
                pending, captured = [], Capture(limit)
                content_type = (header(headers, "content-type") or "").split(";")[0].strip().lower()
                if not self.privacy_lifted() and (
                        (method.upper() == "POST" and path.endswith("git-receive-pack")) or
                        content_type == "application/x-git-receive-pack-request" or
                        (ambiguous_path(target) and "receive-pack" in urllib.parse.unquote(target).lower())):
                    # (a Host header that names another site than the one verified: a front that routes by it may
                    # take the push for that one - never remembered always; another port alone is no other site)
                    named = host_authority(header(headers, "host") or "")
                    claimed = claim is not None and (named is None or named[0] != origin_host(origin))
                    verdict, commands, capabilities, parts = self.check_push(checked, headers, parts, pending,
                                                                             captured, record, claimed=claimed)
                    entry["push"] = verdict
                    canary_push(self, verdict, entry, record)
                    if not verdict["ok"]:
                        with contextlib.suppress(ValueError, OSError):
                            for _, payload in parts:  # read the rest, so that Git reads our answer
                                captured.add(payload)
                        send_all(client, push_rejection(commands or [], verdict["message"], capabilities))
                        entry.update(status=200, request={"headers": record_headers(headers),
                                                          "body": body_record(captured.data, captured.total, headers, limit)},
                                     ms=int((time.monotonic() - started) * 1000))
                        self.log(entry)
                        current.pop("entry", None)
                        return
                if getattr(self, "text_checker", None) is not None and method.upper() in PUBLISH_WRITES and \
                        not self.privacy_lifted():
                    # The publish check: what this write publishes (an issue, a comment, a release, a package's
                    # README ...) against the privacy rules, before anything of it reaches the server. The run's model
                    # provider and its --llm server are the agent's conversation: never checked.
                    port_ = int(str(record.get("destination", "")).rsplit(":", 1)[-1] or 0)
                    provider = host_matches(secret_host(origin), self.config.get("providers", [])) or \
                        llm_endpoint(self.config.get("llm"), scheme, origin, port_, path, target,
                                     anywhere=True) is not None or \
                        model_api_endpoint(self.config.get("llm"), scheme, origin, port_, path, headers,
                                           target) is not None
                    try:
                        parts = publish_request(self, target, headers, parts, entry, record, proven, method,
                                                authority, path, redact_text(url), provider, origin)
                    except PublishRefused as refused:
                        publish_refusal(self, client, refused, entry, headers)
                        self.linger(client)
                        current.pop("entry", None)
                        return
                token = None if artex else self.git_token(scheme, origin, record, method, path, target, headers)
                if token and head.endswith(b"\r\n\r\n"):
                    # Added on the wire only: the log keeps the agent's headers, the token never appears there.
                    head = head[:-2] + b"Authorization: Basic " + token + b"\r\n\r\n"
                    entry["token_added"] = True
                port = int(str(record.get("destination", "")).rsplit(":", 1)[-1] or 0)
                # What the agent sent, kept while the steps below change it (SentBody): the record tells the changes.
                sent_body = SentBody()
                parts = sent_body.watch(parts)
                # The --llm entries of this request: ARTEX's own for ARTEX's traffic, the agent's otherwise.
                llm_entries = llm_entries_for(self.config.get("llm"), headers, artex)
                # The --llm server's requests (only those): its sampling parameters and the loop guard.
                llm_target = llm_endpoint(llm_entries, scheme, origin, port, path, target) \
                    if method.upper() == "POST" else None
                llm_kind = llm_api(path) if llm_target is not None else None
                stream_guard, hold, tool_answer = None, None, None
                if method.upper() == "GET" and header(headers, "anthropic-version") and \
                        path.split("?", 1)[0].rstrip("/").endswith("/models"):
                    # Claude Code's model list (it names the Anthropic API version) at a server that translates its
                    # API: the server's listing as Anthropic lists models (llm_xlate_models)
                    listed = llm_endpoint(llm_entries, scheme, origin, port, path, target)
                    if listed is not None and llm_translation(listed, "messages"):
                        tool_answer = LlmModelsAnswer()
                        head = identity_head(head)
                        if listed.get("no_v1") and path.split("?", 1)[0].endswith("/v1/models"):
                            # the server's base has no /v1 (--no-v1): its list is at .../models
                            head = llm_xlate_head(head, path.replace("/v1/models", "/models", 1)) \
                                if path.split("?", 1)[0].count("/v1/models") == 1 else head
                credit_hold, credit_reply, xlate = False, None, None
                # The LLM traffic log (--llm-traffic): this request and its answer, recorded once it ends.
                wanted = self.traffic.wants(llm_kind is not None, method, path) if self.traffic is not None else None
                done = {}
                if not llm_kind and method.upper() not in ("GET", "HEAD", "OPTIONS"):
                    # Any other request with a body to the server (its native APIs: Ollama's /api/generate, LM
                    # Studio's /api/v1/chat and /models/load ...) is held to the models the start offers as well.
                    limited = llm_target or llm_endpoint(llm_entries, scheme, origin, port, path, target,
                                                         anywhere=True)
                    if limited is not None:
                        head, parts, done = llm_limited_body(head, parts, headers, limited)
                if llm_kind:
                    turns = self.__dict__.setdefault("llm_turns", LlmTurns())
                    head, parts, done = llm_body(head, parts, headers, llm_target, llm_kind, turns,
                                                 keep=wanted is not None, resources=self.mcp_resources())
                    if done.get("model"):
                        entry["llm_model"] = done["model"]  # which model of the server (the agent may switch)
                if done.get("refused"):
                    # A model the start does not offer (--llm-models): an error in the APIs' own shape (OpenAI's
                    # and Anthropic's clients both read error.message), nothing goes to the server.
                    message = json.dumps({"type": "error", "error": {
                        "type": "invalid_request_error", "code": "model_not_offered",
                        "message": f"sandbox-ai: {done['refused']}"}}).encode()
                    send_all(client, b"HTTP/1.1 403 Forbidden\r\nContent-Type: application/json\r\n"
                             b"Connection: close\r\n" + b"Content-Length: %d\r\n\r\n" % len(message) + message)
                    self.log({**entry, "event": "denied", "reason": done["refused"], "rule": "(llm-models)",
                              "request": {"headers": record_headers(headers)}})
                    current.pop("entry", None)
                    return
                if done.get("xlate_refused"):
                    # A request the server has no place for (an image for a model that reads none ...): said in the
                    # agent's own API's error shape, nothing goes to the server.
                    refused = done["xlate_refused"]
                    answer = llm_xlate_refusal(refused["api"], refused["feature"], refused["text"])
                    send_all(client, answer)
                    entry.update(status=400, llm_translate={"api": refused["api"], "refused": refused["feature"]},
                                 request={"headers": record_headers(headers)}, bytes_in=len(answer),
                                 ms=int((time.monotonic() - started) * 1000))
                    self.log(entry)
                    current.pop("entry", None)
                    return
                if llm_target is not None and llm_kind is None and llm_translation(llm_target, "messages") and \
                        path.split("?", 1)[0].rstrip("/").endswith("/messages/count_tokens"):
                    # Claude Code's token count (the Messages API's count_tokens): a Chat Completions server has none;
                    # the relay answers with an estimate (llm_xlate_count_tokens), nothing goes to the server.
                    sent = b"".join(payload for _, payload in parts)
                    try:
                        counted = llm_xlate_count_tokens(json.loads(sent))
                    except (ValueError, RecursionError):
                        counted = llm_xlate_count_tokens({})
                    answer = llm_xlate_reply(200, counted)
                    send_all(client, answer)
                    entry.update(status=200, llm_translate={"api": "messages", "count_tokens": json.loads(counted)},
                                 request={"headers": record_headers(headers)}, bytes_in=len(answer),
                                 ms=int((time.monotonic() - started) * 1000))
                    self.log(entry)
                    current.pop("entry", None)
                    return
                if done.get("title"):
                    # OpenCode's title request (llm_title_request): the start's name, in the model's place.
                    answer = llm_stop_answer("chat", done.get("model") or "", done["title"], done.get("stream"))
                    send_all(client, b"HTTP/1.1 200 OK\r\nContent-Type: " +
                             (b"text/event-stream\r\nCache-Control: no-cache" if done.get("stream")
                              else b"application/json") +
                             b"\r\nConnection: close\r\nContent-Length: %d\r\n\r\n" % len(answer) + answer)
                    entry.update(status=200, llm_title=done["title"], request={"headers": record_headers(headers)},
                                 bytes_in=len(answer), ms=int((time.monotonic() - started) * 1000))
                    self.log(entry)
                    current.pop("entry", None)
                    return
                if llm_kind:
                    if done.get("params"):
                        entry["llm_params"] = done["params"]
                    if done.get("boost"):
                        entry["llm_boost"] = done["boost"]
                    if done.get("skipped"):
                        entry["llm_params_skipped"] = done["skipped"]
                    if done.get("loop"):
                        entry["llm_loop"] = {**done["loop"], "endpoint": llm_target.get("name")}
                    loop = llm_target.get("loop") or {}
                    hold = done.get("stop") if llm_kind in ("chat", "responses", "messages") else None
                    if hold:
                        head = identity_head(head)  # the whole answer is read before it goes on (llm_held_answer)
                    elif loop.get("enabled", True) and loop.get("text"):
                        stream_guard = LlmStreamGuard(llm_kind, loop["text"])
                        head = identity_head(head)  # the guard reads the answer as it comes
                    tools = done.get("tools") or {}
                    if tools:
                        entry["llm_tools"] = {key: value for key, value in tools.items() if key != "names"}
                    if tools.get("names") or tools.get("plain"):
                        # the model's calls get the agent's names back, and lose the parameters that were not offered
                        tool_answer = LlmToolAnswer(tools.get("names"), tools.get("plain"))
                        head = identity_head(head)
                    elif done.get("structured"):
                        # structured output of a thinking model: the JSON it gave as reasoning becomes the answer
                        tool_answer = LlmStructuredAnswer()
                        head = identity_head(head)
                    elif llm_kind == "messages" and ((llm_target.get("kind") in LLM_USAGE_KINDS and
                                                      done.get("xlate") is None) or tools.get("hidden")):
                        # the answer's usage as the Messages API defines it (the cached tokens counted once), and a
                        # call of a tool left out of Claude Code's (llm_hide_tools) under a name it does not know
                        # (a translated answer's usage is counted that way already: llm_xlate_usage)
                        tool_answer = LlmUsageAnswer(llm_target.get("kind") in LLM_USAGE_KINDS and
                                                     done.get("xlate") is None, tools.get("hidden"))
                        head = identity_head(head)
                    xlate = done.get("xlate")
                    if xlate is not None:
                        # The server answers in Chat Completions: its answer becomes the agent's API's own
                        # (LlmXlateMessages, LlmXlateResponses), then the rewriters above work on that.
                        tool_answer = LlmChainAnswer(xlate, tool_answer) if tool_answer is not None else xlate
                        head = identity_head(head)
                        entry["llm_translate"] = {"api": llm_kind, "to": "chat", **{
                            key: value for key, value in done["translate"]["info"].items() if value}}
                rejected = None
                tries = (llm_target.get("loop") or {}).get("rejected", 0) if llm_kind else 0
                if tries and done.get("digest") and (llm_target.get("loop") or {}).get("enabled", True):
                    # The loop guard's "rejected" layer: the very same request the server rejected TRIES times
                    # (LlmRejected) is answered here, never sent again.
                    rejected = f"{llm_target.get('name')}\0{path}\0{done['digest']}"
                    memory = self.__dict__.setdefault("llm_rejected", LlmRejected())
                    refusal = memory.refusal(rejected, tries)
                    if refusal:
                        reply, text = llm_rejected_reply(refusal["count"], refusal["status"])
                        send_all(client, reply)
                        entry.update(status=refusal["status"], request={"headers": record_headers(headers)},
                                     llm_loop={"action": "refused", "kind": "rejected", "count": refusal["count"],
                                               "status": refusal["status"], "detail": refusal["detail"],
                                               "endpoint": llm_target.get("name")},
                                     ms=int((time.monotonic() - started) * 1000))
                        self.log(entry)
                        current.pop("entry", None)
                        return
                if wanted:
                    current["traffic"] = self.traffic_item(wanted, llm_target, llm_kind or llm_api(path), origin,
                                                           url, headers, done, started)
                    head = identity_head(head)  # an answer in br or zstd could not be read for the record
                before = head
                head, llm = llm_head(llm_entries, scheme, origin, port, path, head, target)
                if llm:
                    entry["llm"] = llm  # its key went in on the wire; the log keeps the agent's headers
                llm_added = bool(llm) and head != before
                # Those given during the run first: a key given again under a name of the start replaces it.
                head, keys = (head, []) if artex else api_key_head(
                    added_api_keys() + (self.config.get("api_keys") or []), scheme, origin, port, head)
                if keys:
                    entry["api_keys"] = keys  # the keys went in on the wire; the log keeps the placeholders
                refusal = self.credential_host_refusal(scheme, origin, port, headers, bool(token),
                                                       llm if llm_added else None, keys)
                unverified = getattr(upstream, "server_hostname", None) or origin_host(origin)
                if not refusal and getattr(upstream, "unverified", False) and (token or llm_added or keys) and \
                        not self.untrusted_logins(str(unverified).lower().rstrip(".")):
                    # A server nobody verified (the mirror, or untrusted-certs=allow) gets no key and no login, whenever
                    # the credential was given (a key given during the run reaches a connection already open): at the
                    # point where it is added, not only where the connection was decided (strict_upstream) - unless the
                    # run holds untrusted-certs=allow-logins for it now (the human's explicit choice).
                    refusal = ("the server's certificate was not verified on this connection, so no key or login is "
                               "added to what it receives (" + ", ".join(
                                   (["a Git login"] if token else []) + ([f"--llm {llm}"] if llm_added else [])
                                   + [f"--api-key {name}" for name in keys]) + "); open a new connection after the "
                               "server's certificate verifies (--upstream-ca HOST=FILE), or send them anyway: "
                               f"untrusted-certs@{printable_text(str(unverified).lower(), 253)}=allow-logins")
                if refusal:
                    message = f"sandbox-ai: {refusal}\n".encode()
                    send_all(client, b"HTTP/1.1 403 Forbidden\r\nContent-Type: text/plain\r\nConnection: close\r\n"
                             + f"Content-Length: {len(message)}\r\n\r\n".encode() + message)
                    for name in ("token_added", "llm", "api_keys"):
                        entry.pop(name, None)  # nothing was added: the request went nowhere
                    self.log({**entry, "event": "denied", "reason": refusal, "rule": "(host)",
                              "request": {"headers": record_headers(headers)}})
                    current.pop("entry", None)
                    return
                billing = None
                if self.spend is not None and (method.upper() == "POST" and (is_model_request(path) or llm_target)
                                               or (method.upper() == "POST" or websocket) and spend_host(origin)):
                    # The budgets: checked before a request goes out, never during its answer. Once one is used
                    # up, every request to a provider billed per token is held back - its batches, embeddings and
                    # WebSockets too (a model WebSocket's turns are priced as they pass: WebSocketUsage; the others
                    # are not): no way around the budget.
                    billing = spend_billing(origin, path, head, llm_target)
                    refused = self.spend.refusal(billing)
                    if refused:
                        send_all(client, spend_refusal_reply(llm_api(path), refused))
                        for name in ("token_added", "llm", "api_keys"):
                            entry.pop(name, None)  # nothing went out
                        self.log({**entry, "event": "denied", "reason": refused, "rule": "(budget)",
                                  "request": {"headers": record_headers(headers)}})
                        current.pop("entry", None)
                        return
                if billing == "api" and self.spend.budgets and method.upper() == "POST" and llm_api(path) == "chat":
                    # A streamed answer says its usage only when asked (stream_options.include_usage): under a
                    # budget every streamed Chat Completions request asks, or it would never be counted.
                    head, parts, asked = spend_include_usage(
                        head, parts, headers, spend_host(llm_target.get("host") if llm_target else origin))
                    if asked:
                        entry["spend_include_usage"] = True
                added = bool(entry.get("token_added") or llm or keys)
                echoed = basic_logins_added(head, headers) if added else []  # (their base64: a server echoes it)
                self.remember_logins(echoed)
                if added or billing is not None:
                    # (a request the meter counts too: its usage is read from the answer, which an encoding the
                    # agent asked for - br, zstd - would hide; no budget would ever be used up)
                    head = identity_head(head)
                ws_usage = None
                if websocket and billing is not None:
                    # A WebSocket to a model provider (the Responses API's: Codex's turns; any path - one the
                    # model paths do not name is no way around the count): each answer's usage is read from the
                    # server's frames as they pass (WebSocketUsage) - uncompressed, so the offer of
                    # permessage-deflate is taken off (an extension both sides may go without).
                    head = re.sub(rb"(?im)^sec-websocket-extensions[ \t]*:[^\r\n]*\r\n", b"", head)
                    ws_usage = WebSocketUsage(self.spend, origin, billing, llm_api(path), llm_target)
                if self.secret_guard is not None:
                    # The secret guard: the request as the agent sent it, searched before or while it goes out.
                    parts = secret_request(self, current, target, headers, parts, entry, record, proven, method,
                                           authority, path, claim, unpack)
                ws_guarded = websocket and bool(canary_matchers(self)[0] or current.get("secret") is not None)
                if ws_guarded and not self.everything(origin):  # (--pentest-all: the offer goes on, the frames unread)
                    # (its frames are searched as they pass - WebSocketGuard - uncompressed: the offer is taken off)
                    head = re.sub(rb"(?im)^sec-websocket-extensions[ \t]*:[^\r\n]*\r\n", b"", head)
                head_changes = header_changes(headers, head)
                # The wire record: the head as it goes now, and the body's framing as its pieces go (WireFraming).
                own = [*(s.encode("latin-1", "replace") for s in self.own_secrets()), *echoed] if added else []
                wire, sent_framing = head, WireFraming(limit)
                send_all(upstream, head)
                sent = len(head)
                for raw, data in pending:
                    send_all(upstream, raw)
                    sent += len(raw)
                    sent_framing.add(raw, data)
                traffic = current.get("traffic")
                forwarded = SentBody()  # (the pieces as they go on, kept as they are: SentBody.changes)
                for raw, payload in parts:
                    send_all(upstream, raw)
                    sent += len(raw)
                    captured.add(payload)
                    forwarded.add(payload)
                    sent_framing.add(raw, payload)
                    if traffic is not None and "chunks" in traffic and traffic["total"] < LLM_BODY_LIMIT:
                        traffic["chunks"].append(payload[:LLM_BODY_LIMIT - traffic["total"]])
                        traffic["total"] += len(payload)
                    elif traffic is not None and "chunks" in traffic:
                        traffic["total"] += len(payload)
                entry["request"] = {"headers": record_headers(headers),
                                    "body": body_record(captured.data, captured.total, headers, limit),
                                    "wire": wire_record(wire, sent_framing, len(captured.buffer), own)}
                if debug:
                    DEBUG_TAP.tap.sent_at = time.monotonic()
                changed = sent_body.changes(forwarded, change_reasons(entry, llm_target))
                if changed:  # what the proxy changed in the agent's body: the record shows it as sent and as forwarded
                    entry["request"]["changes"] = llm_redacted(changed)
                if head_changes:  # the headers it added or replaced (the values of logins never: "[redacted]")
                    entry["request"]["header_changes"] = head_changes
                if llm_target is not None:
                    # The server works on it now: an agent that goes meanwhile ends it there (LlmClientWatch).
                    current["watch"] = LlmClientWatch(client, upstream)
                limit_record, interim = None, []
                while True:
                    try:
                        reply = replies.head()
                    except ValueError as exc:  # (no HTTP head: relayed as it came where parse safety is off)
                        if self.raw_answer(client, upstream, stream, replies, b"", entry, origin, exc, added):
                            current.pop("entry", None)
                            return
                        raise
                    if reply is not None:
                        interim.append(reply)  # (as it came: the last one is the answer's own head)
                    if reply is None:
                        entry.update(error="the server closed the connection without an answer")
                        self.llm_unwatch(current, entry)
                        self.traffic_submit(current, entry)
                        self.log(entry)
                        current.pop("entry", None)
                        return
                    unread = None  # (what the proxy cannot read of the answer's head: relayed raw where parse safety is off)
                    try:
                        status_line, reply_headers = parse_head(reply)
                    except ValueError as exc:
                        status_line, reply_headers, unread = "", [], exc
                    try:
                        status = int(status_line.split(" ")[1])
                    except (IndexError, ValueError):
                        status, unread = None, unread or ValueError("malformed HTTP status line")
                    if (unread is not None or not status_line.startswith("HTTP/")) and self.raw_answer(
                            client, upstream, stream, replies, reply, entry, origin, unread or "no HTTP version", added):
                        current.pop("entry", None)
                        return
                    if unread is not None:
                        raise unread
                    if debug and not DEBUG_TAP.tap.sealed:
                        DEBUG_TAP.tap.first_byte, DEBUG_TAP.tap.sealed = time.monotonic(), True
                    if status == 101 and not upgrade_kept and not (websocket and (header(reply_headers, "upgrade") or
                                                                                  "").strip().lower() == "websocket"):
                        entry.update(event="denied", status=status, request={"headers": record_headers(headers)},
                                     response={"headers": record_headers(reply_headers)},
                                     reason="the server switched to another protocol than WebSocket (its "
                                            "requests would pass the proxy unchecked)")
                        self.log(entry)
                        current.pop("entry", None)
                        return
                    if is_model_request(path) or llm_target:
                        limit_record = self.limits_note(entry, origin, headers, reply_headers, status, billing,
                                                        llm_target)
                    if facts is not None:
                        self.observe(facts)  # before the agent sees a byte of the answer
                    if added:  # a server that echoes what the proxy added gives the agent stars
                        reply = Scrubber([*(s.encode("latin-1", "replace") for s in self.own_secrets()), *echoed]).mask(reply)
                    if hold and status == 200:
                        break  # the head waits for the whole answer (below)
                    if llm_kind and llm_credit_rule(llm_target, status) is not None:
                        credit_hold = True
                        break  # the head waits for the provider's error: credits used up? (below)
                    if xlate is not None and status >= 400:
                        credit_hold = True
                        break  # the head waits for the server's error, told in the agent's API's shape (below)
                    if tool_answer is not None and status == 200 and \
                            (response_framing(method, status, reply_headers) or ("",))[0] == "length":
                        break  # one JSON document: its head waits for its length after the rewrite (below)
                    send_all(client, reply)
                    if 100 <= status < 200 and status != 101:
                        continue
                    break
                advert = method.upper() == "GET" and path.endswith("/info/refs") and \
                    "service=git-receive-pack" in urllib.parse.unquote(target)
                usage = UsageScanner() if is_model_request(path) else None
                answer_read = None
                if traffic is not None:
                    traffic["first_byte_ms"] = int((time.monotonic() - started) * 1000)
                    answer_read = traffic["answer"] = LlmAnswer(traffic["api"], self.traffic.limit,
                                                                header(reply_headers, "content-encoding"))
                inflate = None
                key = checked.rsplit("/info/refs", 1)[0]
                answer = Capture(ADVERT_LIMIT if advert else answer_limit, digest=True, budget=ANSWER_BUDGET)
                received = len(reply)
                closing = response_framing(method, status, reply_headers)
                answer_framing = WireFraming(answer_limit)
                pieces = answer_framing.watch(replies.body(closing))
                if tool_answer is not None and status == 200 and closing:
                    plain = (header(reply_headers, "content-encoding") or "identity").lower() == "identity"
                    if closing[0] != "length":
                        if plain:
                            pieces = llm_tool_pieces(pieces, tool_answer, closing[0] == "chunked")
                    else:
                        if plain and closing[1] <= LLM_BODY_LIMIT:
                            data = tool_answer.whole(b"".join(payload for _, payload in pieces))
                            lines = [part for part in reply[:-4].split(b"\r\n")
                                     if part.split(b":", 1)[0].strip().lower() != b"content-length"]
                            if xlate is not None and data.startswith(b"event:"):
                                # (the agent asked for a stream and the server sent one document: the events of it)
                                lines = [part for part in lines if part.split(b":", 1)[0].strip().lower()
                                         != b"content-type"] + [b"Content-Type: text/event-stream"]
                            reply = b"\r\n".join(lines + [b"Content-Length: %d" % len(data)]) + b"\r\n\r\n"
                            pieces = iter([(data, data)])
                        if not hold:
                            send_all(client, reply)  # (with hold it goes below, with the answer or the relay's own)
                # A registry's metadata answer: read for release dates as it passes (the package guard) - unless
                # as many as the guard keeps at once are passing already (PACKAGE_READING).
                learning, learned = None, 0
                if found is not None and status in (200, 404, 410) and self.packages.reading.acquire(blocking=False):
                    learning, current["reading"] = [], True
                scrubber = None
                if added:
                    encoding = (header(reply_headers, "content-encoding") or "identity").lower()
                    if encoding != "identity":
                        entry["unscrubbed"] = encoding  # asked for identity, got this: passed on as it came
                    else:
                        scrubber = Scrubber([*(s.encode("utf-8") for s in self.own_secrets()), *echoed])
                        pieces = scrubbed_pieces(pieces, scrubber, bool(closing and closing[0] == "chunked"))
                chunked = bool(closing and closing[0] == "chunked")
                if stream_guard is not None and not (
                        status == 200 and "text/event-stream" in (header(reply_headers, "content-type") or "").lower()
                        and (header(reply_headers, "content-encoding") or "identity").lower() == "identity"
                        and closing and closing[0] in ("chunked", "close")):
                    stream_guard = None
                if stream_guard is not None and chunked and not added:
                    pieces = whole_chunks(pieces)  # a cut comes between two chunks, never inside one
                beats = llm_target.get("keepalive") if llm_kind and llm_target is not None else None
                if isinstance(beats, (int, float)) and not isinstance(beats, bool) and beats > 0 and status == 200 \
                        and chunked and not hold \
                        and "text/event-stream" in (header(reply_headers, "content-type") or "").lower() \
                        and (header(reply_headers, "content-encoding") or "identity").lower() == "identity":
                    # A model server of your own that is silent (it reads the prompt): the agent gets a keep-alive
                    # every BEATS seconds, as a chunk of its own between two events (llm_kept_alive). The scrubber
                    # of the run's credentials keeps the answer's last bytes back until the next piece: they go out
                    # before a beat (at the end of an event no secret can be half through - unless one has a line
                    # break in it: no beats then).
                    if scrubber is None:
                        pieces = llm_kept_alive(whole_chunks(pieces), replies, beats, llm_beat(llm_kind))
                    elif not any(b"\n" in secret for secret in scrubber.secrets):
                        pieces = llm_kept_alive(pieces, replies, beats, llm_beat(llm_kind),
                                                scrubber.flush if scrubber.keep else None)
                cut, replaced = None, None
                if hold and status == 200:
                    # The loop guard's block step: the model was told to stop calling tools (the note). Its whole
                    # answer is read; one that calls a tool again goes no further - the relay answers in the model's
                    # place and the agent's turn ends. Any other answer passes as it came (a larger one unread).
                    held, size, whole = [], 0, True
                    for raw, payload in pieces:
                        held.append((raw, payload))
                        size += len(raw)
                        if size > LLM_BODY_LIMIT:
                            whole = False
                            break
                    sse = "text/event-stream" in (header(reply_headers, "content-type") or "").lower()
                    if whole:
                        replaced = llm_held_answer(llm_kind, b"".join(payload for _, payload in held),
                                                   header(reply_headers, "content-encoding"), sse,
                                                   done.get("model") or "", hold)
                    if replaced is None:
                        send_all(client, reply)
                        pieces = itertools.chain(held, pieces)
                    else:
                        pieces = iter(held)  # read for the records, never passed on
                if credit_hold:
                    # The provider's error whose status may mean "credits used up" (OpenRouter 402, Melious 429
                    # billing_error): read whole, and told in the agent's words instead - which provider, what to do;
                    # any other error passes as it came.
                    held, size, whole = [], 0, True
                    for raw, payload in pieces:
                        held.append((raw, payload))
                        size += len(raw)
                        if size > LLM_CREDIT_LIMIT:
                            whole = False
                            break
                    ruled = llm_credit_rule(llm_target, status) if llm_kind else None
                    provider, rule = ruled if ruled else (None, None)
                    error_body = self.decoded(b"".join(payload or b"" for _, payload in held), reply_headers) if whole else b""
                    found = llm_credits_reply(provider, rule, error_body, llm_kind) if whole and ruled else None
                    if found is None and whole and xlate is not None:
                        # a Chat Completions server's error as the agent's API words it (llm_xlate_error): the status
                        # stays (the agents retry a 429 or a 5xx by it), the context overflow says what makes them
                        # compact
                        credit_reply = llm_xlate_reply(status, llm_xlate_error(llm_kind, status, error_body), [
                            (name, value) for name, value in reply_headers if name.lower() == "retry-after"])
                        entry["llm_translate"] = {**entry.get("llm_translate", {}), "error": status}
                        pieces = iter(held)  # read for the records, never passed on
                    elif found is None:
                        send_all(client, reply)
                        pieces = itertools.chain(held, pieces)
                    else:
                        credit_reply = found[0]
                        # (the provider's own words only: the app and the web interface say the rest themselves, and the
                        # headline the agent got would stand twice in their notice)
                        entry["llm_credits"] = {"provider": provider, "status": status,
                                                "text": found[1].partition(f" {rule['label']} says: ")[2][:300]}
                        pieces = iter(held)  # read for the records, never passed on
                for raw, payload in pieces:
                    if payload is None:  # the proxy's own keep-alive (llm_kept_alive): no byte of the server's
                        send_all(client, raw)
                        continue
                    if replaced is None and credit_reply is None:
                        send_all(client, raw)
                    received += len(raw)
                    answer.add(payload)
                    if learning is not None:
                        learned += len(payload)
                        if learned <= PACKAGE_METADATA_LIMIT and status == 200:
                            learning.append(payload)
                        else:
                            learning.clear()  # (more than the guard reads, or a 404's page: not kept)
                    if answer_read is not None:
                        answer_read.feed(payload)
                    if stream_guard is not None and payload and stream_guard.feed(payload):
                        cut = stream_guard.tripped
                        note = (f"\n\n{LLM_NOTE} The answer was stopped here: {cut}. Do not repeat it; go on "
                                "with a different next step.")
                        ending = stream_guard.ending(note)
                        send_all(client, b"%x\r\n" % len(ending) + ending + b"\r\n0\r\n\r\n" if chunked else ending)
                        entry["llm_loop"] = {"action": "answer stopped", "kind": "text", "detail": cut,
                                             "endpoint": llm_target.get("name")}
                        self.__dict__.setdefault("llm_turns", LlmTurns()).mark_cut(llm_target.get("name"))
                        break
                    if usage is not None:
                        encoding = (header(reply_headers, "content-encoding") or "").lower()
                        if encoding in ("gzip", "x-gzip", "deflate"):
                            inflate = inflate or zlib.decompressobj(47)
                            with contextlib.suppress(zlib.error):
                                usage.feed(inflate.decompress(payload, 1 << 20))
                        elif not encoding or encoding == "identity":
                            usage.feed(payload)
                if credit_reply is not None:
                    send_all(client, credit_reply)
                if replaced is not None:
                    closes = any((header(h, "connection") or "").lower() == "close" for h in (headers, reply_headers)) \
                        or (closing and closing[0] == "close") or line.endswith("HTTP/1.0")
                    send_all(client, b"HTTP/1.1 200 OK\r\nContent-Type: " +
                             (b"text/event-stream\r\nCache-Control: no-cache" if sse else b"application/json") +
                             b"\r\nContent-Length: %d\r\n" % len(replaced) +
                             (b"Connection: close\r\n" if closes else b"") + b"\r\n" + replaced)
                    entry["llm_loop"] = {**entry.get("llm_loop", {}), "ended": "the model called a tool again: "
                                         "sandbox-ai answered in its place and the turn ended"}
                if learning is not None:
                    with contextlib.suppress(Exception):  # reading the dates never fails the request
                        self.package_learned(found, status, learning, learned, reply_headers, entry)
                    learning = None
                    if current.pop("reading", None):
                        self.packages.reading.release()
                if advert and status == 200:
                    with self.lock:
                        self.adverts[key] = advertised_refs(self.decoded(answer.data, reply_headers))
                        while len(self.adverts) > 64:
                            self.adverts.pop(next(iter(self.adverts)))
                if limit_record is not None and status == 429:
                    with contextlib.suppress(Exception):  # (what the body adds to the headers: the spend limit)
                        why = rate_limit_reason(self.decoded(answer.data, reply_headers))
                        if why:
                            limit_record["reached"] = [why, *[r for r in limit_record.get("reached") or []
                                                              if r != "rate limit"]]
                            limit_record["status"] = "reached"
                            entry["limits"] = limit_record
                            if self.__dict__.get("limits_recorder") is not None:
                                self.limits_recorder.note(limit_record, force=True)
                model = usage.result() if usage is not None else None
                if model:
                    entry["model"] = model
                    if billing is not None:
                        with contextlib.suppress(Exception):  # the count never fails the request
                            api = llm_api(path)
                            model_name = model.get("model") or done.get("model")
                            named = None if model_name else SPEND_REQUEST_MODEL.match(captured.data[:4096])
                            if named:  # an answer that names none (the compaction's): the request's top-level one
                                model_name = named[1].decode()
                            spent = self.spend.record(spend_provider(origin, model_name, self.spend.prices,
                                                                     llm_target),
                                                      model_name, billing, api, model.get("usage"),
                                                      llm_target.get("name") if llm_target else None,
                                                      reported=spend_reported(model, origin, llm_target))
                            entry["spend"] = {"usd": spent.get("usd"), "billing": billing}
                if xlate is not None and isinstance(entry.get("llm_translate"), dict):
                    entry["llm_translate"] = {**entry["llm_translate"], "chunks": xlate.changed,
                                              **({"problems": list(xlate.problems)[:16]} if xlate.problems else {})}
                if isinstance(tool_answer, LlmUsageAnswer) and tool_answer.changed:
                    entry["llm_usage"] = {"cached_tokens_out_of_input_tokens": tool_answer.changed}
                if isinstance(tool_answer, LlmStructuredAnswer) and tool_answer.changed:
                    entry["llm_structured"] = {"reasoning_as_content": tool_answer.changed}
                credentials = credential_headers(headers)
                if credentials:
                    entry["credentials"] = credentials
                self.llm_unwatch(current, entry, complete=True)
                if rejected is not None and status in LLM_REJECTED_STATUSES and status not in LLM_REJECTED_RETRIED \
                        and credit_reply is None:
                    self.__dict__.setdefault("llm_rejected", LlmRejected()).failed(
                        rejected, status, LlmRejected.detail(self.decoded(answer.data, reply_headers)))
                elif rejected is not None and 200 <= status < 300:
                    self.__dict__.setdefault("llm_rejected", LlmRejected()).passed(rejected)
                entry.update(status=status, response={"status_line": printable_text(status_line, 200),
                                                      "headers": record_headers(reply_headers),
                                                      "body": AnswerRecord.body(answer, reply_headers, answer_limit,
                                                                                answer_media),
                                                      "wire": {**wire_record(interim[-1], answer_framing,
                                                                             len(answer.buffer), own, interim[:-1]),
                                                               **({"rewritten": True} if tool_answer is not None
                                                                  or replaced is not None or credit_reply is not None
                                                                  else {})}},
                             bytes_out=sent, bytes_in=received, ms=int((time.monotonic() - started) * 1000))
                self.traffic_submit(current, entry)
                self.log(entry)
                current.pop("entry", None)
                if cut:
                    return  # the server's connection goes: it stops generating
                if status == 101 or (tunnel and 200 <= status < 300):
                    # (the run allowed a proxy request: the tunnel is the other proxy's, its bytes only relayed)
                    counts = [len(stream.buffer), len(replies.buffer)]
                    upgraded = {**record, "event": "upgraded", "url": entry["url"]}
                    guard = None
                    if status == 101 and ws_guarded:
                        # What the client sends from here on is searched before it goes on (a refusal's record: this one)
                        guard = WebSocketGuard(self, upgraded, record, origin if claim is None else None,
                                               current.get("secret"))
                        current["entry"] = upgraded
                    pushes = self.raw_push_guard(upgrade_kept) if guard is None and upgrade_kept else None
                    if pushes is not None:  # (a switch parse safety let pass under a profile: no push in it either)
                        def guard(data, pushes=pushes):
                            if pushes(data):
                                raise OSError("a push in a connection relayed raw")
                    if stream.buffer:
                        if guard is not None:
                            try:
                                guard(stream.buffer)
                            except OSError:
                                if pushes is None:
                                    raise
                                current.pop("entry", None)
                                self.raw_push_ended(upgraded, upgrade_kept)
                                return
                        send_all(upstream, stream.buffer)
                    used_up = False
                    if replies.buffer:
                        send_all(client, replies.buffer)
                        used_up = ws_usage is not None and ws_usage.feed(replies.buffer)
                    if not used_up:
                        relay(client, upstream, counts, watch=ws_usage.feed if ws_usage is not None else None,
                              outbound=guard, idle=self.relay_idle(record))
                    if pushes is not None and pushes.found:
                        current.pop("entry", None)
                        self.raw_push_ended(upgraded, upgrade_kept)
                        return
                    current.pop("entry", None)
                    self.log({**upgraded, "bytes_out": counts[0],
                              "bytes_in": counts[1],
                              **({"model_requests": ws_usage.count} if ws_usage is not None and ws_usage.count
                                 else {})})
                    return
                wants_close = any((header(h, "connection") or "").lower() == "close" for h in (headers, reply_headers))
                if wants_close or (closing and closing[0] == "close") or line.endswith("HTTP/1.0"):
                    return
            except CanaryRefused as refused:
                canary_refusal(self, client, refused, current.get("entry") or record)
                self.linger(client)
                return
            except SecretRefused as refused:
                secret_refusal(self, client, refused, current.get("entry") or record, headers)
                self.linger(client)
                return
            except GuardRefused as refused:
                guard_refusal(self, client, refused, current.get("entry") or record, headers)
                current.pop("entry", None)
                self.linger(client)
                return
            except (OSError, ValueError, RecursionError) as exc:
                secret_flush(current)  # (what went out of a body that broke off is searched before its record)
                # The request went out: it is logged even if a side breaks the connection afterwards (a client
                # that closes once it has what it wanted), never only as a bare error - nor when the agent went
                # away and the relay ended the server's answer (LlmClientWatch: its read then ends mid-answer).
                watch = current.get("watch")
                if current.get("entry") is not None and (isinstance(exc, OSError) or (watch and watch.fired)):
                    current["entry"].setdefault("error", f"{type(exc).__name__}: {exc}")
                    self.llm_unwatch(current, current["entry"])
                    self.traffic_submit(current, current["entry"])
                    self.log(current["entry"])
                    return
                if watch is not None:
                    watch.stop()
                raise
            finally:
                if current.pop("reading", None):  # (a metadata answer that broke off: its place is free again)
                    self.packages.reading.release()

    @staticmethod
    def linger(client, limit=None, seconds=None, idle=0.5):
        """After the answer to a refused request: what CLIENT still sends (the rest of a body the refusal did not read) is
        read and dropped - up to LIMIT bytes (REFUSED_BODY_DRAIN) and SECONDS in all (REFUSED_BODY_SECONDS), until it
        pauses IDLE seconds - before the close: a socket closed with unread bytes sends a reset, which can reach the
        client before it reads the answer, and the reason of the refusal is lost (\"connection reset by peer\")."""
        limit = REFUSED_BODY_DRAIN if limit is None else limit
        until = time.monotonic() + (REFUSED_BODY_SECONDS if seconds is None else seconds)
        drained = 0
        with contextlib.suppress(OSError, ValueError):
            while drained <= limit:
                left = until - time.monotonic()
                if left <= 0:
                    return drained
                client.settimeout(min(idle, left))
                data = client.recv(65536)
                if not data:
                    break
                drained += len(data)
        return drained

    @staticmethod
    def llm_unwatch(current, entry, complete=False):
        """The watch of CURRENT's request (LlmClientWatch) ended; if the agent had gone before the answer was COMPLETE
        and the server's connection was closed for it, ENTRY says so ("llm_cancelled")."""
        watch = current.pop("watch", None)
        if watch is None:
            return
        watch.stop()
        if watch.fired and not complete:
            entry["llm_cancelled"] = (f"the agent closed its connection after {watch.seconds()} s: sandbox-ai closed "
                                      "the server's at once, which cancelled the answer")

    def traffic_item(self, source, target, api, origin, url, headers, done, started):
        """The LLM traffic log's start of an exchange (LlmTraffic.record): what is known before it goes upstream. The
        relay's DONE gives the document as sent; without one (a body it did not read, another server's request) the
        body is kept as it goes out (at most LLM_BODY_LIMIT bytes) and read afterwards."""
        now = time.time()
        item = {"time": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(now)) + f".{int(now * 1000) % 1000:03d}Z",
                "source": source, "endpoint": target.get("name") if isinstance(target, dict) else None,
                "host": origin, "url": record_text(url), "api": api, "started": started}
        done = dict(done or {})
        done.pop("digest", None)
        document, before = done.pop("document", None), done.pop("before", None)
        item["translated"], item["xlate"] = done.pop("translate", None), done.pop("xlate", None)  # (llm_body's)
        item["size"] = done.pop("size", 0)
        item["done"] = done
        if document is not None:
            item.update(document=document, before=before)
        else:
            item.update(chunks=[], total=0, encoding=header(headers, "content-encoding"))
        return item

    def traffic_submit(self, current, entry):
        """The exchange of CURRENT, now over, handed to the LLM traffic log with what ENTRY (its connection log record)
        says of it: status, time, sizes, the loop guard's work, an error."""
        item = current.pop("traffic", None)
        if item is None or self.traffic is None:
            return
        chunks = item.pop("chunks", None)
        if chunks is not None:
            item["raw"] = (b"".join(chunks), item.pop("total", 0), item.pop("encoding", None))
            item["size"] = len(item["raw"][0])
        started = item.pop("started", None)
        item.update(status=entry.get("status"), bytes_out=entry.get("bytes_out"), bytes_in=entry.get("bytes_in"),
                    ms=entry.get("ms") if entry.get("ms") is not None else
                    int((time.monotonic() - started) * 1000) if started is not None else None)
        if entry.get("llm_loop"):
            item["loop"] = entry["llm_loop"]
        if entry.get("error"):
            item["error"] = entry["error"]
        self.traffic.submit(item)

    @staticmethod
    def refused_body(client, stream, parts, headers, limit):
        """--log-debug: the logged form of a refused request's body (up to LIMIT), read within 2 seconds."""
        captured = Capture(limit)
        with contextlib.suppress(OSError, ValueError):
            client.settimeout(2)
            for _, payload in parts if parts is not None else stream.body(request_framing(headers), request=True):
                captured.add(payload)
                if captured.total > limit:
                    break
        return body_record(captured.data, captured.total, headers, limit)

    @staticmethod
    def continued(client, head, headers):
        """HEAD without its Expect line, with 100-continue answered here: a body to check arrives before anything
        reaches the server."""
        if (header(headers, "expect") or "").lower() == "100-continue":
            send_all(client, b"HTTP/1.1 100 Continue\r\n\r\n")
            head = re.sub(rb"(?im)^expect:[^\r\n]*\r\n", b"", head)
        return head

    @staticmethod
    def decoded(data, headers):
        if (header(headers, "content-encoding") or "").lower() in ("gzip", "x-gzip", "deflate"):
            with contextlib.suppress(zlib.error):
                return zlib.decompressobj(47).decompress(data, ADVERT_LIMIT)
        return data

    @staticmethod
    def unpacked_push(inflater, data, payload):
        """What the gzip part DATA of a push unpacks to, no more than the command list may still be long (COMMANDS_LIMIT
        less PAYLOAD, the bytes unpacked so far, and one more, which ends the reading): 64 KiB of gzip is some 64 MB, and
        the proxy takes hundreds of connections at once (review 0.2.77 f)."""
        return inflater.decompress(data, max(1, COMMANDS_LIMIT + 1 - len(payload)))

    def check_push(self, url, headers, parts, pending, captured, record=None, claimed=False):
        """(verdict, commands, capabilities, rest) of a receive-pack request; reads the command lines into PENDING, and
        - where the privacy check reads it - the whole rest of the body, whose pack is what the check judges: REST gives
        the pieces after PENDING to send on (or to read to its end). RECORD: the connection's record, whose process a
        question names. CLAIMED: the agent's Host header names another site (its question offers no "always")."""
        repository = url.rsplit("/git-receive-pack", 1)[0]
        parts = iter(parts)  # the commands, then (git push -o) the options: read on from where the first stopped
        gzip = (header(headers, "content-encoding") or "").lower() in ("gzip", "x-gzip")
        inflater, payload = zlib.decompressobj(47) if gzip else None, b""
        complete, lines = False, []
        try:
            for raw, data in parts:
                pending.append((raw, data))
                captured.add(data)
                payload += self.unpacked_push(inflater, data, payload) if inflater else data
                lines, complete = pkt_lines(payload)
                if complete or len(payload) > COMMANDS_LIMIT:
                    break
            if not complete:
                if not payload:
                    return {"ok": True, "message": "empty request"}, None, set(), parts
                raise ValueError("the push's command list did not end")
            if not lines:
                return {"ok": True, "message": "probe request"}, None, set(), parts
            commands, capabilities = push_commands(lines)
            options, sections = None, [lines]
            if "push-options" in capabilities:
                # git push -o: what follows the commands is published too (GitLab makes merge request titles
                # and descriptions of them), so it is checked as the commits are.
                sections, complete = pkt_sections(payload, 2)
                for raw, data in parts if not complete else ():
                    pending.append((raw, data))
                    captured.add(data)
                    payload += self.unpacked_push(inflater, data, payload) if inflater else data
                    sections, complete = pkt_sections(payload, 2)
                    if complete or len(payload) > COMMANDS_LIMIT:
                        break
                if not complete:
                    raise ValueError("the push's options did not end")
                options = [line.rstrip(b"\n").decode("utf-8", "replace") for line in sections[1]]
        except (ValueError, zlib.error) as exc:
            return {"ok": False, "message": f"the push cannot be checked: {exc}"}, None, set(), parts
        if self.checker is None:
            return {"ok": True, "message": "privacy check off"}, commands, capabilities, parts
        host = (urllib.parse.urlsplit(repository).hostname or "").lower()
        paused = privacy_throttle(self).paused()
        if paused and self.push_paused(host):
            # The run's writes are paused (PrivacyThrottle): refused unread, as a write is, in git's error text.
            return ({"ok": False, "paused": utc_stamp(paused), "refs": [ref for _, _, ref in commands],
                     "message": privacy_throttle(self).refusal("push", host, paused)}, commands, capabilities, parts)
        # The pack that leaves (what follows the commands and options): read in full, handed to the checker, sent on
        # only after its verdict.
        body = PushBody(gzip, sum(sum(len(line) + 4 for line in section) + 4 for section in sections), pending)
        try:
            for raw, data in parts:
                body.add(raw, data)
            size = body.size()
        except (ValueError, zlib.error, OSError) as exc:
            body.close()
            return {"ok": False, "message": f"the push cannot be checked: {exc}"}, commands, capabilities, iter(())
        with self.lock:
            advertised = sorted(self.adverts.get(repository, ()))
        request = {"url": repository, "commands": [list(c) for c in commands], "advertised": advertised,
                   **({"push_options": options} if options else {})}
        if size > PUSH_PACK_LIMIT:
            why = f"its pack is larger than {PUSH_PACK_LIMIT >> 30} GiB"
            verdict = {"ok": False, "unchecked": why, "message": f"this push cannot be checked: {why}"}
        else:
            try:
                with self.check_lock:
                    verdict = self.ask_checker(request, body, size)
                if not isinstance(verdict, dict) or "ok" not in verdict:
                    raise ValueError("no answer from the privacy check")
            except (OSError, ValueError, zlib.error) as exc:
                verdict = {"ok": False, "message": f"the privacy check is not available: {exc}"}
        verdict = canary_push_decided(self, verdict, host)  # (canaries=report or block during the run: as it says now)
        # Not read in full (too many commits, a file over the limits, the pack's size): the human's question, as a
        # warning is - never a pass of its own, never remembered always (review round 1, R4-3).
        unchecked = bool(not verdict.get("ok") and verdict.get("unchecked") and not verdict.get("blocking")
                         and not verdict.get("canary"))
        what = "cannot be checked completely" if unchecked else "has privacy warnings"
        asks = unchecked or bool(verdict.get("ok") and verdict.get("warnings"))
        key, setting = self.decision_scope("pushes", host, claimed) if asks else ("pushes", "ask")
        if setting != "ask":
            # The run decides every push with warnings or parts not read (--decide pushes, or pushes@HOST for its host):
            # no question. Blocking findings, the logins, the target rules - every other check - are not this decision's.
            answer = decide_answer([(key, setting)])
            verdict["approval"] = answer
            if setting == "deny":
                verdict = {**verdict, "ok": False,
                           "message": f"the push {what} and was refused without a question "
                                      f"({decide_text(key, 'deny')}):\n" + str(verdict.get("message", ""))}
            elif unchecked:
                verdict = {**verdict, "ok": True}
        elif asks and self.asker is not None:
            answer = self.asker("push", {"url": printable_text(repository, 2000),
                                         "refs": [printable_text(ref, 300) for _, _, ref in commands][:50],
                                         "message": printable_text(verdict.get("message", "")),
                                         "category": "pushes",
                                         **({"unchecked": printable_text(str(verdict["unchecked"]), 600)} if unchecked
                                            else
                                            push_details(repository, verdict, rememberable=not claimed)),
                                         **(self.asked_by(record) if record is not None else {})})
            verdict["approval"] = approval_record(answer)
            if answer.get("decision") != "allow":
                verdict = {**verdict, "ok": False, "message": f"the push {what} and was not approved:\n"
                           + str(verdict.get("message", ""))}
            elif unchecked:
                verdict = {**verdict, "ok": True}
        if not verdict.get("ok") and verdict.get("blocking"):
            # Refused for a blocking finding of the rules: counted with the refused writes (PrivacyThrottle).
            until, during = privacy_throttle(self).counted(host, "push")
            if during:  # (checked while the pause began: refused as a paused one, naming no rule; the log keeps it)
                verdict = {**verdict, "paused": utc_stamp(during),
                           "message": privacy_throttle(self).refusal("push", host, during)}
            elif until:
                verdict = {**verdict, "message": str(verdict.get("message", "")) + "\n"
                           + PrivacyThrottle.pause_said(until), "paused_from": utc_stamp(until)}
        verdict["refs"] = [ref for _, _, ref in commands]
        return verdict, commands, capabilities, body.replay()

    def push_paused(self, host):
        """A push to HOST is held by a pause of the run's writes: where the privacy check covers it (as a write to
        HOST is: TextChecker.checked); without an answer, held (fail closed)."""
        checker = getattr(self, "text_checker", None)
        if checker is None or not host:
            return True
        try:
            return checker.checked(host)
        except ValueError:
            return True

    def ask_checker(self, request, body=None, size=0):
        """The checker's verdict on REQUEST (under check_lock); a refusal when it did not come within
        PUSH_CHECK_SECONDS, or while the checker is still busy with an earlier request that took too long. The
        checker runs as another user and cannot be stopped or restarted from here (the proxy has no privileges
        left): its late answers are read and dropped once they arrive, and it is used again after that."""
        while self.checker_owed:
            line = self.checker_line(time.monotonic())  # what arrived meanwhile; no waiting
            if line is None:
                return {"ok": False, "message": "the privacy check is still busy with an earlier push that took too "
                        "long; the push is refused, try again later"}
            self.checker_owed -= 1
        ended = checker_ended(self.checker)
        if ended:
            return {"ok": False, "message": ended}
        try:
            # BODY's pack follows the request (its SIZE bytes): what the checker reads instead of a workspace's store.
            self.checker.stdin.write((json.dumps({**request, "pack": size if body is not None else 0}) + "\n").encode())
            sent = 0
            for piece in body.pack() if body is not None and size else ():
                piece = piece[:size - sent]
                self.checker.stdin.write(piece)
                sent += len(piece)
                if sent >= size:
                    break
            if sent != size and body is not None:
                # (never: size() read it all once) The checker reads SIZE bytes all the same: filled, its answer dropped.
                while sent < size:
                    self.checker.stdin.write(bytes(min(size - sent, PUSH_PIECE)))
                    sent += min(size - sent, PUSH_PIECE)
                self.checker.stdin.flush()
                self.checker_owed += 1
                return {"ok": False, "message": "the push's pack changed while it was sent to the privacy check"}
            self.checker.stdin.flush()
        except (OSError, ValueError) as exc:  # (it ended just now: said as such once it is reaped)
            return {"ok": False, "message": checker_ended(self.checker, wait=2)
                    or f"the privacy check is not available: {exc}"}
        line = self.checker_line(time.monotonic() + PUSH_CHECK_SECONDS)
        if line is None:
            self.checker_owed += 1
            return {"ok": False, "message": f"the privacy check did not answer within {PUSH_CHECK_SECONDS} s; the "
                    "push is refused, try again later"}
        if not line:  # its output ended: so did it
            return {"ok": False, "message": checker_ended(self.checker, wait=2)
                    or "the privacy check ended without an answer"}
        return json.loads(line)

    def checker_line(self, deadline):
        """The checker's next line (b"" once it ended), or None if none came by DEADLINE (monotonic)."""
        fd = self.checker.stdout.fileno()
        while b"\n" not in self.checker_buffer:
            if not wait_ready([fd], (), max(0.0, deadline - time.monotonic()))[0]:
                return None
            chunk = os.read(fd, 65536)
            if not chunk:
                line, self.checker_buffer = self.checker_buffer, b""
                return line
            self.checker_buffer += chunk
        line, _, self.checker_buffer = self.checker_buffer.partition(b"\n")
        return line + b"\n"
