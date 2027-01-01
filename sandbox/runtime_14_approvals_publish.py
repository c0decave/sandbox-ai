# Part 14 of 15 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of runtime.py.
# --- approvals -------------------------------------------------------------------------------------
#
# A connection to a destination the options do not allow, a lookup of a name they do not pin, a push
# the privacy check has warnings about, and a request an ask rule holds are put to the human: the
# request appears as a file in the run's control directory on the host (sandbox-ai approvals, the app,
# a desktop notification); the answer comes back as a file next to it. Without an answer within the run's
# --ask-timeout (APPROVAL_SECONDS by default) that try fails and the question stays open (NOT_ANSWERED below).

APPROVAL_SECONDS = 60
VERIFY_SECONDS = 15      # how long "Allow always" for a name waits for the certificate that proves it
# A name "Allow always" may remember (as the approvals store takes it): a dotted host name, never an address.
REMEMBERED_NAME = LazyRegex(r"(?=.{1,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)+[a-z0-9-]{1,63}")
SCOPES = ("once", "run", "always")


def narrowest_scope(*scopes):
    """The narrowest of the approval SCOPES; an unknown one counts as once."""
    return min((scope if scope in SCOPES else "once" for scope in scopes), key=SCOPES.index)


# A question nobody answered in time is no decision and no refusal of its own: its request fails with NOT_ANSWERED,
# and the question stays open - "timed out" in the lists, answerable later (the app, the web interface, `sandbox-ai
# approvals allow ID`). A later answer is applied at once (a connection or a name for the run: opened now; "once":
# kept for the next try of the same request), and the next try waits for that same question again (up to the
# timeout) instead of asking a new one. Nothing is refused at once for not being answered (until 0.1.98 the same
# request was, for 2 minutes, and that could not be taken back).
NOT_ANSWERED = "not answered yet - the human may still allow it; retry later"
ASK_TIMEOUT_RANGE = (5, 3600)  # seconds a question may wait (--ask-timeout; the launcher checks it)
QUESTION_ID = LazyRegex(r"[0-9]{1,12}-[0-9]{1,10}-[0-9]{1,10}")  # as ApprovalBroker.ask names its questions
DECIDE_ACTIONS = ("list", "allow", "deny", "forget")
DECIDED_KINDS = ("connect", "name", "dns", "push", "http", "mcp", "tool")  # the questions the broker asks itself
SHOWN_DETAILS = ("destination", "name", "url", "method", "host", "path", "server", "tool", "agent", "rule", "ruleset")


def approval_record(answer):
    """What a log keeps of an approval ANSWER: its decision, scope and reason, and the question it came from (what
    the app's Blocked list and `sandbox-ai approvals allow ID --scope run` take back)."""
    return {**{k: answer.get(k) for k in ("decision", "scope", "reason")},
            **({"question": answer["question"]} if isinstance(answer.get("question"), str) else {}),
            **({"name": answer["name"]} if isinstance(answer.get("name"), str) else {}),
            **({"pentest_all": answer["pentest_all"]} if isinstance(answer.get("pentest_all"), str) else {})}


def not_approved(answer, reason=None):
    """The refusal of a request whose approval ANSWER did not allow it: the answer's reason, the rule's REASON and,
    where the broker said it, why in plain words and what to do (the answer's "why")."""
    text = f"not approved ({answer.get('reason', 'refused')})" + (f": {reason}" if reason else "")
    why = answer.get("why")
    return text + (f". {why}" if isinstance(why, str) and why else "")
OPEN_QUESTIONS = 20      # at a time; more are refused without asking
RUN_QUESTIONS = 500      # per run; after that, nothing more is asked
# Lookups below a host wildcard (details "wildcard": its suffix) are answered on the host by themselves: they have a
# budget of their own, per wildcard, so that a program looking up names without end cannot use up the questions the
# human is asked (RUN_QUESTIONS, OPEN_QUESTIONS). Twice the names the host opens below one (approvals.WILDCARD_NAMES):
# past those it asks the human, and refusals count too. At a time they are held by the DNS stub's DNS_WORKERS.
WILDCARD_QUESTIONS = 512
WILDCARD_FULL = "too many lookups below the wildcard"  # the broker's refusal past WILDCARD_QUESTIONS
# What the DNS stub records once per wildcard past its budget: its lookups fail (SERVFAIL), they are not "no such name".
WILDCARD_FULL_REASON = ("{limit} lookups below *.{wildcard} were asked already: further names there are not looked "
                        "up in this run and fail (SERVFAIL, not \"no such name\") - allow the names you need with "
                        "sandbox-ai net allow --allow-host NAME")
# A connection question whose destination a release covers while it waits (net allow, a name or a domain released
# from another question or from its own right-click menu): its connection goes on instead of timing out
# (ApprovalBroker.covered, looked at every RELEASED_EVERY seconds). A name covers it only where it proves the name, as
# for any address passing by name (NameRelease.decide): nothing passes on the agent's claim alone. An address open only
# for names (a released name's, one a name follows to) covers no connection that claims another name: the proxy asks
# precisely because that name is none of the run's (approvals reviews 2026-12-20, F1). Recorded with COVERED_REASON -
# never RELEASED_REASON below, the host's own answer for what the start released (F2: the one name held both).
COVERED_REASON = "released meanwhile"
RELEASED_EVERY = 0.5
NAMES_COUNTED = 1024  # claimed names whose connection questions are counted in one run (the "again" note)


# --ask allow: the launcher answers every question by itself (approvals.auto_answer) and marks its answer so ("by");
# it is recorded with this reason (as approvals.AUTO_REASON). Only the host writes answers: the agent cannot.
AUTO_BY = "ask-allow"
AUTO_REASON = "allowed automatically (--ask allow)"
AUTO_REFUSED = "refused automatically: --ask allow could not allow it"
# The host answered by itself for what the start released (approvals.answer_wildcard; as approvals.RELEASED_*).
RELEASED_BY = "released"
RELEASED_REASON = "allowed automatically (released at the start: {what})"
RELEASED_REFUSED = "refused automatically: released at the start ({what}), not resolved or not allowed"


def answered_reason(answer):
    """The reason an answer (an .answer file's content, written on the host) is recorded with: "answered" for a
    human's, AUTO_REASON or AUTO_REFUSED (with why) for one --ask allow gave, RELEASED_REASON or RELEASED_REFUSED for
    one the host gave for what the start released."""
    if answer.get("by") == DECIDE_BY and decide_known(answer.get("decide")):
        # given for every open question of its kind, by the human's one answer or a decision for the run
        return f"answered for every question of its kind: {decide_text(answer['decide'], answer.get('decision'))}"
    if answer.get("by") == RELEASED_BY:
        what = printable_text(str(answer.get("released") or "?"), 260)
        return (RELEASED_REASON if answer.get("decision") == "allow" else RELEASED_REFUSED).format(what=what)
    if answer.get("by") != AUTO_BY:
        return "answered"
    if answer.get("decision") == "allow":
        return AUTO_REASON
    return AUTO_REFUSED + (f" ({printable_text(answer['why'], 300)})" if isinstance(answer.get("why"), str) else "")


def connect_revoked_note(shown):
    """The note of a connection allowed and taken back (approvals deny|ask-again): SHOWN is the run's network after the
    revoke (RuntimeNetwork.change) - its "open_kept" says why a connection open now could not be ended."""
    if shown and shown.get("open_kept"):
        return ("its connections are refused again from now on; a connection open now stays open until it ends ("
                f"{shown['open_kept']})")
    return "its connections are refused again from now on, and a connection open now ends too"


# A connection to the web interface's port on the host computer itself (ApprovalBroker.this_host): never asked.
THIS_HOST_REFUSED = ("this computer itself, the port of sandbox-ai's web interface: refused without a question (the "
                     "web interface controls every sandbox)")


FINISHING_WAIT = 10  # seconds a try waits for a late "allow once" being finished (its grant)


class ApprovalBroker:
    """The supervisor's side: one request per question (repeats wait for the same answer), decisions
    remembered for the run, firewall changes for what is allowed."""
    connectors = None  # claude.ai's connectors switch (ClaudeConnectors): their MCP proxy is never asked about while off

    def __init__(self, directory, network, timeout=APPROVAL_SECONDS, poll=0.2, clock=time.monotonic, max_scope="always",
                 blocked=None, hosts_file=Path("/etc/hosts"), no_inspect=(), public=None, verify_seconds=VERIFY_SECONDS,
                 name_ports=(443,), privacy_allowed=(), push_allowed=()):
        self.directory, self.network, self.timeout, self.poll, self.clock = Path(directory), network, timeout, poll, clock
        # What "Allow always" for a connection remembers (see remembers): the names sandbox-ai pinned (HOSTS_FILE,
        # the sandbox's /etc/hosts), the hosts whose TLS is not opened (NO_INSPECT), which addresses count as
        # public (PUBLIC), the ports a remembered name opens (NAME_PORTS: HTTPS, as --allow-host) and the certificates
        # the proxy validated in this run (verified). PUBLIC and NAME_PORTS differ only in tests.
        self.hosts_file, self.no_inspect, self.verify_seconds = Path(hosts_file), list(no_inspect), verify_seconds
        self.name_ports = tuple(name_ports)
        self.public = public or public_address
        self.verified, self.proved = {}, threading.Condition()
        # The administrator's policy may cap the scope: an answer wider than that counts as the widest allowed.
        self.max_scope = max_scope if max_scope in SCOPES else "once"
        # Blocked always for this project (sandbox-ai approvals deny --scope always): refused without a question.
        blocked = blocked if isinstance(blocked, dict) else {}
        self.blocked_hosts = {h for h in blocked.get("hosts", []) if isinstance(h, str)}
        self.blocked_tcp = {t for t in blocked.get("tcp", []) if isinstance(t, str)}
        # Privacy warnings allowed always for this project (approved.json "privacy_warnings": privacy:RULE@HOST):
        # a write whose warnings are all of them passes without a question.
        self.privacy_allowed = {e for e in privacy_allowed or () if isinstance(e, str) and PRIVACY_ENTRY.fullmatch(e)}
        # Pushes with privacy warnings allowed always for this project (approved.json "push_warnings":
        # push:RULE@REPOSITORY): a push to that repository whose warnings are all of them passes without a question.
        # The human's "Allow always" in this run adds to it at once (remember_push), for the run's later pushes.
        self.push_allowed = {e for e in push_allowed or () if isinstance(e, str) and PUSH_ENTRY.fullmatch(e)}
        self.lock, self.pending, self.decided, self.counter = threading.Lock(), {}, {}, 0
        # The connections allowed by their NAME for the run (key: the connection question's): what a deny or an
        # ask-again of that question takes back (r2 M1, r3 H2). Never consulted by ask: the address stays the name's.
        self.named = {}
        # The host computer itself (this_host: macOS podman machine's address of the Mac, this computer's own
        # addresses): a question for it says so first and is allowed at most for the run; the web interface's ports
        # there are refused without a question, as net allow --allow-host-port refuses them (r4 M4).
        self.own_host, self.own_refused = set(), set()
        # Questions nobody answered in time ({slot: its entry}): still open, answered whenever the human gets to them
        # (late_watch); the next try of the same request waits for the same question again. GRANTED: a late "allow
        # once" ({slot: answer}), kept for that request's next try, which it is applied to and used up by.
        self.late, self.granted, self.late_thread = {}, {}, None
        # A late "allow once" being finished ({slot: event}): a try meanwhile waits for its grant instead of filing a
        # second question (review 2026-12-21 r2 I3).
        self.finishing = {}
        self.late_poll = max(5 * poll, 0.05)
        self.serial, self.wildcard_asked = 0, {}  # every question's number (its ID); wildcard questions per suffix
        # The run's NameRelease (address_by_name): what a connection question offers beside its address (its NAME), and
        # how an answer for the name is applied. None: no name is offered.
        self.names = None
        # The connection questions per claimed name in this run ({name: count}) and the names whose question was
        # allowed: a question about another address of such a name says so ("again") - one release ends them.
        self.name_questions, self.names_allowed = {}, set()
        self.run_token = secrets.randbelow(10 ** 9)  # IDs differ between sandboxes asking in the same second
        self.directory.mkdir(mode=0o700, exist_ok=True)
        memory_part("questions open", lambda: len(self.pending))
        memory_part("answers kept", lambda: len(self.decided))
        memory_part("certificates seen", lambda: len(self.verified))

    def this_host(self, addresses=(), refused_ports=()):
        """The host computer's ADDRESSES (podman machine's address of the Mac, this computer's own) and the ports there
        that are never opened from a question (REFUSED_PORTS: the web interface's) - see own_host."""
        for value in addresses or ():
            with contextlib.suppress(ValueError):
                self.own_host.add(str(ipaddress.ip_address(str(value))))
        self.own_refused = {int(p) for p in refused_ports or () if isinstance(p, int) and not isinstance(p, bool)
                            and 0 < p < 65536}

    @staticmethod
    def key(kind, details):
        if kind == "push":  # an answer covers this repository with these warnings, not later other ones
            digest = hashlib.sha256(str(details.get("message", "")).encode("utf-8", "replace")).hexdigest()  # (whole: r4 I1)
            return kind, f"{details.get('url', '')} {digest}"
        # The fields as a JSON list, never joined with spaces: a decoded path or the agent's Host header may hold
        # one, and "/x" with Host "y z" must not be the key of "/x y" with Host "z".
        if kind == "http" and isinstance(details.get("privacy"), dict):
            # the publish check's: "run" covers warnings of these rules (their ids) to this host, as "always" does
            # for the project (privacy_entry) - not other rules, not another host
            # (every id: "rule" is cut at 200 characters, past which one rule more had the same key - review 24h 5)
            ids = details["privacy"].get("ids")
            rules = ",".join(ids) if isinstance(ids, list) and ids and all(isinstance(i, str) for i in ids) else \
                str(details.get("rule", ""))
            return kind, json.dumps([PUBLISH_RULESET, rules, str(details["privacy"].get("host", ""))])
        if kind == "http" and isinstance(details.get("secret"), dict):
            # the secret guard's: "run" covers this kind of value on its way to this host, whatever the endpoint
            return kind, json.dumps([SECRET_RULESET, str(details.get("rule", "")),
                                     str(details["secret"].get("host", ""))])
        if kind == "http" and isinstance(details.get("guard"), dict):
            # the URL guard's: "run" covers this rule for this host and what it names (the proxy's inner host, the
            # embedded URLs' hosts), whatever the endpoint - as --decide RULE@HOST=allow would
            guard = details["guard"]
            return kind, json.dumps([URL_GUARD_RULESET, str(details.get("rule", "")), str(guard.get("host", "")),
                                     str(guard.get("inner", ""))])
        package = details.get("package") if kind == "http" else None
        if isinstance(package, dict) and package.get("name") and package.get("version"):
            # the package guard's: "run" covers this exact version from this registry under this check - every file
            # of it (a wheel, its sdist, its metadata), not only the one URL (review D 2026-12-20, D6)
            return kind, json.dumps([PACKAGE_RULESET, str(details.get("rule", "")), str(details.get("host", "")),
                                     *(str(package.get(k, "")) for k in ("ecosystem", "name", "version"))])
        if kind == "http":  # "run" covers this endpoint under this rule, not the rule's other requests
            return kind, json.dumps([str(details.get(k, "")) for k in ("ruleset", "rule", "method", "host", "path",
                                                                      "host_header")])
        if kind == "mcp" and details.get("server_request"):  # a server's request: "run" covers what "always" would
            return kind, json.dumps([str(details.get(k, "")) for k in ("ruleset", "rule", "server", "tool")] +
                                    [str(details.get("remember") or details.get("call_digest") or "")])
        if kind == "mcp":  # "run" covers this tool under this rule
            return kind, json.dumps([str(details.get(k, "")) for k in ("ruleset", "rule", "server", "tool")])
        if kind == "tool":  # the agent's own tool: "run" covers it under this rule
            return kind, json.dumps([str(details.get(k, "")) for k in ("ruleset", "rule", "agent", "tool")])
        if kind == "mcp-tools":  # a server's tool list: an answer covers this very list (its digest), not a later one
            return kind, json.dumps([str(details.get(k, "")) for k in ("server", "list_digest")])
        if kind == "name":  # a new name on an address the human opened: "run" covers this name at this address
            # (every port of it: a scan's TLS or HTTP probe on each port of an opened address sends the same name,
            # and was asked about once per port - user 2026-12-21; another name there is still asked about)
            where = str(details.get("address") or "").strip("[]") or \
                str(details.get("destination") or "").rpartition(":")[0].strip("[]")
            return kind, json.dumps([where, str(details.get("name") or "").lower()])
        return kind, str(details.get("destination") or details.get("name") or details.get("url") or "")

    @staticmethod
    def slot(kind, details, key):
        """The open question a request waits for: its KEY (what an answer for the run covers, key()), and for a tool
        call its exact arguments too (call_digest): a call with other arguments made while one is asked gets a
        question of its own - the human allows what the question shows, never another call by the same answer. For a
        connection, the name it claims ("host": its TLS server name, its Host) too: another connection to the same
        address that names another server - another site of a shared address - waits for no question that shows a
        different name, nor takes a late "allow once" given for it (approvals reviews 2026-12-20, F4). (An answer for
        the run stays the address's, key(): it opens the address, where the proxy asks about every new name itself.)"""
        if kind in ("mcp", "tool", "http") and details.get("call_digest"):
            return (*key, str(details["call_digest"]))
        if kind == "connect" and details.get("host"):
            return (*key, str(details["host"]).lower().rstrip("."))
        return key

    def denied_for_run(self, kind, details):
        """Whether the human denied this request (its key()) for the run."""
        with self.lock:
            return (self.decided.get(self.key(kind, details)) or {}).get("decision") == "deny"

    @staticmethod
    def push_remember(details):
        """What "Allow always" of the push question DETAILS remembers (its "push" part: push_details), or [] where it
        names nothing or anything that is no entry (every one is checked here: a question is built from what a
        checker said, and only valid entries are ever compared with what the project allows)."""
        push = details.get("push") if isinstance(details, dict) else None
        remember = push.get("remember") if isinstance(push, dict) else None
        if not isinstance(remember, list) or not remember or len(remember) > 64 or \
                not all(isinstance(entry, str) and PUSH_ENTRY.fullmatch(entry) for entry in remember):
            return []
        repositories = {entry.split("@", 1)[1] for entry in remember}
        return list(dict.fromkeys(remember)) if len(repositories) == 1 else []

    def remember_push(self, details):
        """The human allowed the push question DETAILS "always" (the host marked its answer remembered and will keep
        it for the project): the run holds the same from now on, so that its later pushes to this repository with these
        warnings are not asked about either - only where the administrator's policy and the security mode allow
        "always" (max_scope), and never beyond PUSH_REMEMBERED entries."""
        if self.max_scope != "always":
            return
        with self.lock:
            for entry in self.push_remember(details):
                if len(self.push_allowed) < PUSH_REMEMBERED:
                    self.push_allowed.add(entry)

    @staticmethod
    def once_only(kind, details):
        """A question whose "allow" never counts beyond the one request: a download the package guard holds as a
        known malicious version."""
        package = details.get("package") if kind == "http" and isinstance(details, dict) else None
        return isinstance(package, dict) and bool(package.get("malicious"))

    def blocked(self, kind, details):
        if kind == "dns":
            return str(details.get("name", "")).lower() in self.blocked_hosts
        # A name blocked always is refused wherever it is named - a connection's SNI or Host, a new name on an opened
        # address -, not only in a lookup (review 2026-12-21 r2 L5: a misclick there allowed what was blocked).
        named = question_name(details.get("host") if kind == "connect" else details.get("name") if kind == "name"
                              else None)
        if named and named in self.blocked_hosts:
            return True
        if kind == "connect":
            address, port = str(details.get("address", "")), details.get("port")
            return (f"[{address}]:{port}" if ":" in address else f"{address}:{port}") in self.blocked_tcp
        return False

    def ask(self, kind, details, wait=True, late=None):
        """{"decision": "allow"|"deny", "scope", "reason"} for a question; WAIT=False only files it. LATE(details,
        answer): called with the human's answer if it comes after the question timed out (an MCP relay's tool list:
        McpGateway.late_tools) - such an answer is then the caller's to apply, never kept for a next try."""
        refusal = getattr(self.network, "cut_refusal", lambda *_: None)(kind, details)
        if isinstance(refusal, str) and refusal:  # the kill switch holds: nothing it forbids is asked (or opened)
            return {"decision": "deny", "scope": "once", "reason": refusal}
        named = details.get("host") if kind == "connect" else details.get("name") if kind in ("dns", "name") else None
        refusal = self.connectors.refusal(named) if self.connectors is not None and named else None
        if refusal:  # claude.ai's MCP proxy while the connectors are off (G-05): never a question
            return {"decision": "deny", "scope": "once", "reason": refusal}
        if self.blocked(kind, details):
            return {"decision": "deny", "scope": "run", "reason": "blocked always for this project"}
        own = kind == "connect" and str(details.get("address")) in self.own_host
        if own and details.get("port") in self.own_refused:
            return {"decision": "deny", "scope": "run", "reason": THIS_HOST_REFUSED}
        follow = getattr(self.network, "follow", None) if kind == "connect" and not self.denied_for_run(kind, details) \
            else None  # (your "deny" of this address for the run holds)
        followed = follow.claim(details) if follow is not None else None
        if followed:  # an address of a name the human allowed (NameFollow): open on that name's ports now, not asked
            return {"decision": "allow", "scope": "run", "reason": f"{FOLLOWED_REASON}: {followed}", "followed": followed}
        remember = (details.get("privacy") or {}).get("remember") if kind == "http" and isinstance(
            details.get("privacy"), dict) else None
        # What the project allows always holds only while the run may allow always (a stricter mode switched to
        # takes it back: forget_allowed), and never over the human's "deny" of this very request for the run (review
        # 2026-12-02: a remembered push passed after its question was denied, and after a switch to paranoid).
        always_holds = self.max_scope == "always" and not self.denied_for_run(kind, details)
        if always_holds and isinstance(remember, list) and remember and \
                all(entry in self.privacy_allowed for entry in remember):
            return {"decision": "allow", "scope": "run", "reason": PRIVACY_ALWAYS_REASON}
        if kind == "push":
            remember = self.push_remember(details)
            if always_holds and remember and all(entry in self.push_allowed for entry in remember):
                return {"decision": "allow", "scope": "run", "reason": PUSH_ALWAYS_REASON}
            if remember and any(entry in self.push_allowed for entry in remember):
                # Some of its warnings are allowed always for this repository, others are new: the question says which
                # (the human decides about those; an answer of "always" then remembers all of them).
                new = [entry[5:].split("@", 1)[0] for entry in remember if entry not in self.push_allowed]
                details = {**details, "push": {**details["push"], "new": new}}
        if kind == "dns" and reserved_name(details.get("name", "")):  # (the DNS stub asks for none of them either)
            return {"decision": "deny", "scope": "run", "reason": RESERVED_REASON}
        key = self.key(kind, details)
        slot = self.slot(kind, details, key)
        self.revoked(key)
        with self.lock:
            if key in self.decided:
                return self.remembered(self.decided[key])
            unnamed = self.opened_unnamed(kind, details)
            if unnamed is not None:
                return unnamed
            granted = self.granted.pop(slot, None)
            finishing = self.finishing.get(slot) if granted is None else None
        if finishing is not None:  # a late "allow once" for it is being finished: its grant, not a second question
            finishing.wait(FINISHING_WAIT)
            with self.lock:
                granted = self.granted.pop(slot, None)
        if granted is not None:  # allowed once after its question had timed out: for this try, applied now
            granted = dict(granted)
            shown = granted.pop("shown", None)
            # What the question showed is opened, for a try it covers - never this try's own ports (r2 L3).
            applied = details if not isinstance(shown, dict) else \
                {**{k: v for k, v in details.items() if k != "ports"}, **shown, "port": details.get("port")}
            try:
                covered = not isinstance(shown, dict) or (
                    str(details.get("address")) == str(shown.get("address")) and
                    int(details["port"]) in self.group_ports({**shown, "port": shown.get("port")}))
                if covered:
                    self._apply(kind, applied, granted)
            except (ValueError, TypeError, KeyError, OSError, subprocess.CalledProcessError) as exc:
                return {"decision": "deny", "scope": "once", "reason": f"could not be applied: {exc}"}
            if covered:
                return granted
        with self.lock:
            if key in self.decided:  # (decided meanwhile)
                return self.remembered(self.decided[key])
            more = details.get("too_large") if kind in ("mcp", "tool") else None
            if isinstance(more, int) and not isinstance(more, bool) and more > 0:
                # Its question could not show all of it: refused, never asked (an answer for the run still covers it).
                return {"decision": "deny", "scope": "once", "reason": too_large_refusal(more)}
            waiting = self.pending.get(slot)
            if waiting is None and slot in self.late:
                # Asked before and not answered yet: this try waits for the same question again (open once more).
                waiting = self.late.pop(slot)
                waiting["attempt"] = {"event": threading.Event(), "answer": None}
                waiting["tries"] += 1
                if callable(late):
                    waiting["on_late"] = late
                self.pending[slot] = waiting
                try:
                    self._state(waiting, "open")
                    threading.Thread(target=self._wait, args=(key, kind, waiting["details"], waiting),
                                     name="approval-wait", daemon=True).start()
                except (OSError, RuntimeError) as exc:  # no space, no more threads: refused now, still answerable
                    self.pending.pop(slot, None)
                    self.late[slot] = waiting
                    return {"decision": "deny", "scope": "once", "reason": f"could not ask again: {exc}"}
            if waiting is None:
                below = str(details.get("wildcard")) if kind == "dns" and details.get("wildcard") else None
                if below is not None:
                    if self.wildcard_asked.get(below, 0) >= WILDCARD_QUESTIONS:
                        return {"decision": "deny", "scope": "once", "reason": WILDCARD_FULL}
                    self.wildcard_asked[below] = self.wildcard_asked.get(below, 0) + 1
                else:
                    asked = sum(1 for entry in self.pending.values() if not entry.get("wildcard"))
                    if asked >= OPEN_QUESTIONS or self.counter >= RUN_QUESTIONS:
                        return {"decision": "deny", "scope": "once", "reason": "too many questions"}
                    self.counter += 1
                self.serial += 1
                ident = f"{int(time.time())}-{self.run_token}-{self.serial}"
                if kind == "connect":  # shown in the question: what "Allow always" will remember
                    details = {**details, "remembers": self.remembers(details), **({"this_host": True} if own else {})}
                    released = self.https_only(details)
                    if released:  # another port of a released name: the question says why it asks
                        details["https_only"] = released
                    offer = self.names.offer(details) if self.names is not None and not own else None
                    if offer:  # "Allow NAME (every address that proves to be it)", beside the address
                        details["name_offer"] = offer
                    again = self.again(details)
                    if again:  # the 2nd, 3rd ... question for this name in the run: one release ends them
                        details["again"] = again
                        if offer and self.every_address_ends(again, offer):
                            # (the name keeps asking at new addresses: one answer that ends it - the user's B2)
                            details["name_offer"] = {**offer, "every_address": True}
                        # (counted once its question is filed: counted() below)
                waiting = self.pending[slot] = {"id": ident, "attempt": {"event": threading.Event(), "answer": None},
                                                "wildcard": below is not None, "slot": slot, "details": details,
                                                "tries": 1, **({"on_late": late} if callable(late) else {})}
                try:
                    host_label = question_host_kind(kind, details)  # what the host is, where known: a label, nothing decides on it
                    self._write(f"{ident}.json", {"id": ident, "kind": kind, "time": time.strftime(
                        "%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "timeout": self.timeout,
                        **({"host_kind": host_label} if host_label else {}), **details})
                    if kind == "connect":
                        self.counted(details)
                    threading.Thread(target=self._wait, args=(key, kind, details, waiting), name="approval-wait",
                                     daemon=True).start()
                except (OSError, RuntimeError) as exc:  # no space, no more threads: refused, not asked
                    self.pending.pop(slot, None)
                    return {"decision": "deny", "scope": "once", "reason": f"could not ask: {exc}"}
            attempt = waiting["attempt"]  # (this try's: a later one waits on one of its own)
        if not wait:
            return None
        attempt["event"].wait(self.timeout + 5)
        return attempt["answer"] or {"decision": "deny", "scope": "once", "reason": NOT_ANSWERED}

    def _state(self, waiting, state):
        """{ID}.state beside question WAITING: "open" (a try waits for it, since when and how long) or "timeout"
        (nobody waits; it stays answerable), for the lists on the host (approvals.question_state)."""
        self._write(f"{waiting['id']}.state", {"state": state, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                                                   time.gmtime()),
                                                "timeout": self.timeout, "tries": waiting.get("tries", 1)})

    @staticmethod
    def _release(waiting, answer):
        """The try waiting for WAITING now gets ANSWER."""
        attempt = waiting["attempt"]
        attempt["answer"] = attempt["answer"] or answer
        attempt["event"].set()

    def _write(self, name, data):
        write_new(self.directory / name, json.dumps(data), 0o600)

    def _read_answer(self, ident):
        path = self.directory / f"{ident}.answer"
        try:
            answer = json.loads(path.read_text())
        except (OSError, ValueError, RecursionError):
            return None
        if not isinstance(answer, dict) or answer.get("decision") not in ("allow", "deny"):
            return {"decision": "deny", "scope": "once", "reason": "unreadable answer"}
        scope = answer.get("scope", "once")
        scope = scope if scope in SCOPES else "once"
        if SCOPES.index(scope) > SCOPES.index(self.max_scope):
            if answer["decision"] == "allow":  # a wider allow than the mode or the policy lets through
                by, mode = getattr(self, "capped_by", ("policy", None))
                capper = f"the security mode {mode}" if by == "mode" else "the administrator's policy"
                safeguard_event(by, f"the answer \"allow {scope}\" to question {ident}",
                                f"answers are capped to \"{self.max_scope}\" by {capper}",
                                directory=self.directory.parent, mode=mode, target="approval scope")
            scope = self.max_scope
        # A human's answer may say why (a lookup closed because its name does not exist: approvals.close_missing),
        # kept for the lists; --ask allow's is in its reason already.
        why = answer.get("why") if answer.get("by") != AUTO_BY and isinstance(answer.get("why"), str) else None
        # The NAME allowed (the question's name offer), not only the address: checked against the question in _finish.
        name = question_name(answer.get("name")) if isinstance(answer.get("name"), str) else None
        return {"decision": answer["decision"], "scope": scope,
                "reason": answered_reason(answer), "addresses": answer.get("addresses", []),
                **({"why": printable_text(why, 300)} if why else {}), **({"name": name} if name else {}),
                # (the NAME at every address for the run: checked against the question's offer in _finish)
                **({"every_address": True} if name and answer.get("every_address") is True else {}),
                # (a human's "Allow always" of a push, which the host keeps for the project: approvals.answer)
                **({"remembered": True} if answer.get("remembered") is True and answer["decision"] == "allow"
                   and not answer.get("by") else {})}

    def _wait(self, key, kind, details, waiting):
        attempt = waiting["attempt"]  # this try's (a later try of a question that timed out waits on its own)
        try:
            self._settle(key, kind, details, waiting)
        except OSError:  # the .done file not written (a full disk): refused below, the thread ends quietly
            pass
        finally:
            if not attempt["event"].is_set():
                # Something failed on the way (a damaged answer, a full disk): the asker is refused now, not after
                # its timeout, and the question is open no more (it would hold one of OPEN_QUESTIONS for good, and
                # every later ask of it would wait in vain).
                with self.lock:
                    if self.pending.get(waiting["slot"]) is waiting and waiting["attempt"] is attempt:
                        self.pending.pop(waiting["slot"], None)
                attempt["answer"] = attempt["answer"] or {"decision": "deny", "scope": "once",
                                                          "reason": "the answer could not be handled"}
                attempt["event"].set()

    def again(self, details):
        """{"name", "count", "addresses", "here", "address_only"?, "released"?, "allowed"?} for a new connection question
        that names a host the run asked about before (COUNT: this one's number for the name; ADDRESSES: how many
        destinations were asked for it, this one's included; HERE: this one's number at its own destination - 2 and
        more: the same address again; ADDRESS_ONLY: a released name would not open this port, its address has to be
        allowed), or whose name is released or was allowed in another question - else None (the first question for a
        name; an address literal, which is no name). Counted by counted() once the question is filed, per run,
        NAMES_COUNTED names at most."""
        host = self.counted_name(details)
        if not host:
            return None
        seen = self.name_questions.get(host) or {"count": 0, "addresses": 0, "destinations": {}}
        destination = str(details.get("destination") or "")
        here = seen["destinations"].get(destination, 0) + 1
        count, addresses = seen["count"] + 1, seen["addresses"] + (here == 1)
        released = None
        if self.names is not None:
            with contextlib.suppress(Exception):  # (one it cannot judge: not said)
                released = self.names.released(host, int(details.get("port", 0)))
        allowed = host in self.names_allowed
        if count < 2 and not released and not allowed:
            return None
        by_address = details.get("port") not in self.name_ports or details.get("protocol") in ("udp", "quic")
        return {"name": host, "count": count, "addresses": addresses, "here": here,
                **({"address_only": True} if by_address else {}), **({"released": released} if released else {}),
                **({"allowed": True} if allowed else {})}

    @staticmethod
    def every_address_ends(again, offer):
        """Whether the connection question whose name is asked about AGAIN and offered (OFFER: NameRelease.offer) offers
        the name at every address too: proven by its certificate on each connection, on a port a name opens, and the
        name released already - it asks all the same, at an address far from where it is pinned or resolves to (a
        CDN's rotation), which nothing contacts to prove it (NameRelease.reachable): Allow the name and Allow always
        end nothing there. Before the name is released, Allow the name ends what it can prove; nothing wider is
        offered."""
        return offer.get("proof") == "certificate" and not again.get("address_only") and bool(again.get("released"))

    def open_for(self, address, port, host, details):
        """Whether the run's network now lets the connection of question DETAILS to ADDRESS:PORT, which claims the
        name HOST (None: none, or no plain host name), through as it is: the address open for any connection
        (RuntimeNetwork.allows_directly), or open on 443 for the names pinned to it and HOST one of them - as the proxy
        lets a released name through there. An address open only for OTHER names is not (F1: the proxy asks about
        such a connection because its name is no released one)."""
        cut = getattr(self.network, "cut_refusal", lambda *_: None)("connect", details)
        if isinstance(cut, str) and cut:
            return False
        directly = getattr(self.network, "allows_directly", None)
        if callable(directly) and directly(address, port):
            return True
        allows = getattr(self.network, "allows", None)
        return bool(host) and port in self.name_ports and details.get("protocol") not in ("udp", "quic") and \
            address in self.pinned().get(host, ()) and callable(allows) and bool(allows(address, port))

    def counted_name(self, details):
        """The name the connection question DETAILS is counted under (again), or None: none, an address literal, or
        NAMES_COUNTED names counted already."""
        host = question_name(details.get("host")) if isinstance(details.get("host"), str) else None
        if not host or maybe_address(host):
            return None
        if host not in self.name_questions and len(self.name_questions) >= NAMES_COUNTED:
            return None
        return host

    def counted(self, details):
        """The connection question DETAILS is filed: counted for its name and its destination (again)."""
        host = self.counted_name(details)
        if not host:
            return
        seen = self.name_questions.setdefault(host, {"count": 0, "addresses": 0, "destinations": {}})
        destination = str(details.get("destination") or "")
        seen["count"] += 1
        if destination not in seen["destinations"]:
            seen["addresses"] += 1
            if len(seen["destinations"]) >= NAMES_COUNTED:
                return  # (one more address counted; which one is not kept)
        seen["destinations"][destination] = seen["destinations"].get(destination, 0) + 1

    def covered(self, kind, details, seen=None):
        """(answer, seen): the answer for a waiting connection question (DETAILS) whose destination a release covers
        now - its address allowed meanwhile for any connection (net allow --allow-tcp, --allow) or for its claimed name
        (that name pinned to it: open_for), or its claimed name released (a name or a domain) and proven for this
        connection (NameRelease.decide: its certificate, this host's resolver; it opens the address for that name) -
        else None. An address opened meanwhile for other names covers nothing (F1). SEEN: how the name was released at the last
        look; decided anew only when that changed."""
        if kind != "connect":
            return None, seen
        try:
            address, port = str(ipaddress.ip_address(str(details.get("address")))), int(details.get("port"))
        except (ValueError, TypeError):
            return None, seen
        cut = getattr(self.network, "cut_refusal", lambda *_: None)(kind, details)
        if isinstance(cut, str) and cut:
            return None, seen
        host = question_name(details.get("host")) if isinstance(details.get("host"), str) else None
        if self.open_for(address, port, host, details):
            return {"decision": "allow", "scope": "run", "reason": f"{COVERED_REASON}: its address"}, seen
        if not host or self.names is None:
            return None, seen
        try:
            released = self.names.released(host, port)
        except Exception:  # noqa: BLE001 - not judged: still asked
            released = None
        # (the name allowed at every address since the last look is a change too: decided anew)
        now = (released, self.names.every_address(host)) if released is not None else None
        if released is None or now == seen:
            return None, now
        verdict = self.names.decide({**details, "name": host})
        if verdict.get("pass") is True and verdict.get("proof") in BY_NAME_PROOFS:
            return {"decision": "allow", "scope": "once", "name": host, "proof": verdict["proof"],
                    "reason": f"{COVERED_REASON}: {host} ({released})"}, now
        return None, now

    def _covered_now(self, waiting, answer):
        """Question WAITING is settled by a release (covered): its .done says so, its try goes on with ANSWER."""
        with self.lock:
            if self.pending.get(waiting["slot"]) is waiting:
                self.pending.pop(waiting["slot"], None)
        self._write(f"{waiting['id']}.done", {**answer, "id": waiting["id"], "released": True})
        self._release(waiting, {**answer, "question": waiting["id"]})

    def _settle(self, key, kind, details, waiting):
        deadline = self.clock() + self.timeout
        answer = None
        looked, seen = self.clock(), None
        while self.clock() < deadline:
            answer = self._read_answer(waiting["id"])
            if answer:
                break
            if kind == "connect" and self.clock() - looked >= RELEASED_EVERY:
                looked = self.clock()
                try:
                    covered, seen = self.covered(kind, details, seen)
                except Exception:  # noqa: BLE001 - a look that fails leaves the question to the human
                    covered = None
                if covered is not None:
                    self._covered_now(waiting, covered)
                    return
            time.sleep(self.poll)
        if answer is None:
            # No decision: this try fails, the question stays open (late) - answered later, it counts for the next.
            with self.lock:
                if self.pending.get(waiting["slot"]) is waiting:
                    self.pending.pop(waiting["slot"], None)
                    self.late[waiting["slot"]] = waiting
                    waiting.update(key=key, kind=kind)
            try:
                self._state(waiting, "timeout")
            finally:
                self._release(waiting, {"decision": "deny", "scope": "once", "reason": NOT_ANSWERED,
                                        "question": waiting["id"], "why": self.waiting_why(details, waiting["id"])})
                self.late_watch()
            return
        self._finish(key, kind, details, waiting, answer)

    def late_watch(self):
        """Watch the questions that timed out for their answers (one thread while there are any)."""
        with self.lock:
            if self.late_thread is not None or not self.late:
                return
            self.late_thread = threading.Thread(target=self._late_loop, name="approval-late", daemon=True)
            thread = self.late_thread
        try:
            thread.start()
        except RuntimeError:  # no thread to be had: the next try reads the answer itself (it waits for the question)
            with self.lock:
                self.late_thread = None

    def _late_loop(self):
        while True:
            time.sleep(self.late_poll)
            with self.lock:
                entries = list(self.late.values())
                if not entries:
                    self.late_thread = None
                    return
            for waiting in entries:
                answer = self._read_answer(waiting["id"])
                if answer is None and waiting.get("kind") == "connect" and self.released_late(waiting):
                    continue  # (covered by a release meanwhile: the next try passes by it, no answer needed)
                if answer is None:
                    continue
                with self.lock:
                    if self.late.get(waiting["slot"]) is not waiting:
                        continue  # a try waits for it again: its own wait takes the answer
                    del self.late[waiting["slot"]]
                    if answer.get("decision") == "allow" and answer.get("scope") == "once" and \
                            not callable(waiting.get("on_late")):
                        waiting["finishing"] = self.finishing[waiting["slot"]] = threading.Event()
                    if answer.get("scope") != "once" and not callable(waiting.get("on_late")) and \
                            waiting["slot"] not in self.pending:
                        # Open while its answer is applied (a firewall change takes a moment): a try that comes
                        # meanwhile waits for this answer instead of asking anew (review E, S2e). "Once" is kept for
                        # the next try (granted); an asker that takes late answers itself (on_late) applies it.
                        waiting["attempt"] = {"event": threading.Event(), "answer": None}
                        self.pending[waiting["slot"]] = waiting
                try:  # an "always" may wait for the certificate that proves the name: the others are not held up
                    threading.Thread(target=self._finish_late, args=(waiting, answer), name="approval-late-answer",
                                     daemon=True).start()
                except RuntimeError:
                    self._finish_late(waiting, answer)

    def released_late(self, waiting):
        """A question nobody answered in time (WAITING, kind connect) whose destination a release covers now: its
        address allowed meanwhile (open_for: for any connection, or for its claimed name), or its claimed name released
        - closed as released (its .done), so that it is listed open no more; the request's next try passes by the
        release itself (a name: where it proves the name), else it asks anew. True if it was closed."""
        details = waiting.get("details") or {}
        try:
            address, port = str(ipaddress.ip_address(str(details.get("address")))), int(details.get("port"))
            host = question_name(details.get("host")) if isinstance(details.get("host"), str) else None
            how = "its address" if self.open_for(address, port, host, details) else None
            if how is None and host and self.names is not None and self.names.released(host, port):
                how = host
        except Exception:  # noqa: BLE001 - not judged: it stays open
            return False
        if how is None:
            return False
        with self.lock:
            if self.late.get(waiting["slot"]) is not waiting:
                return False
            del self.late[waiting["slot"]]
        with contextlib.suppress(OSError):
            self._write(f"{waiting['id']}.done", {"decision": "allow", "scope": "once", "id": waiting["id"],
                                                  "reason": f"{COVERED_REASON}: {how}", "released": True,
                                                  "late": True})
        return True

    def _finish_late(self, waiting, answer):
        attempt = waiting["attempt"]
        try:
            with contextlib.suppress(OSError):
                self._finish(waiting["key"], waiting["kind"], waiting["details"], waiting, answer, late=True)
        finally:
            finishing = waiting.pop("finishing", None)
            if finishing is not None:  # (its grant is kept now, or not at all: a try that waits for it goes on)
                with self.lock:
                    if self.finishing.get(waiting["slot"]) is finishing:
                        self.finishing.pop(waiting["slot"], None)
                finishing.set()
            if not attempt["event"].is_set():
                # (not applied: a try that waits for it meanwhile is refused now, and the question frees its place)
                with self.lock:
                    if self.pending.get(waiting["slot"]) is waiting and waiting["attempt"] is attempt:
                        self.pending.pop(waiting["slot"], None)
                self._release(waiting, {"decision": "deny", "scope": "once",
                                        "reason": "the answer could not be handled"})

    def _finish(self, key, kind, details, waiting, answer, late=False):
        """Apply the human's ANSWER to question WAITING; LATE: given after its try had failed - an "allow once" is
        then kept for the next try of the request (granted) instead of opening something nobody waits for."""
        if kind in ("push", "http", "mcp", "tool") and answer["scope"] == "always":
            # pushes, requests and tool calls are never remembered beyond the run HERE: what a human's "always" keeps
            # for the project (a push's repository and rules, a privacy warning) the host writes, and answers "run"
            answer = {**answer, "scope": "run"}
        if kind == "push" and answer["decision"] == "allow" and answer.get("remembered") is True:
            self.remember_push(details)
        if kind != "push":
            answer.pop("remembered", None)
        if answer["decision"] == "allow" and answer["scope"] != "once" and self.once_only(kind, details):
            answer = {**answer, "scope": "once"}  # a known malicious package version: this one download, no more
        if answer.get("name") is not None:
            offer = details.get("name_offer") if kind == "connect" and isinstance(details.get("name_offer"), dict) \
                else {}
            if answer["decision"] != "allow" or answer["name"] != offer.get("name") or \
                    offer.get("proof") not in BY_NAME_PROOFS:
                answer = {"decision": "deny", "scope": "once", "reason": "the name allowed is not the one the question "
                                                                         "offered"}
            elif answer.get("every_address") and (offer.get("every_address") is not True or answer["scope"] == "once"):
                answer = {"decision": "deny", "scope": "once", "reason": "the question did not offer its name at every "
                                                                         "address (or not once)"}
            else:
                answer = {**answer, "proof": offer["proof"]}
        named = answer.get("name") is not None and answer["decision"] == "allow"
        if kind == "connect" and answer["decision"] == "allow" and isinstance(details.get("host"), str):
            host = question_name(details["host"])
            if host and len(self.names_allowed) < NAMES_COUNTED:  # (its next address's question says "again")
                self.names_allowed.add(host)
        on_late = waiting.get("on_late") if late else None
        # A late "allow once" is kept for the request's next try - unless the asker takes late answers itself.
        later = late and answer["decision"] == "allow" and answer["scope"] == "once" and not callable(on_late)
        if answer["decision"] == "allow" and not later:
            try:
                self._apply(kind, details, answer)
            except (ValueError, TypeError, KeyError, OSError, subprocess.CalledProcessError) as exc:
                answer = {"decision": "deny", "scope": "once", "reason": f"could not be applied: {exc}"}
        remember = None
        if kind == "connect" and answer["decision"] == "allow" and answer["scope"] == "always" and not named:
            # (the NAME allowed always: the human chose the name, which the host remembers as it was given)
            remember = details.get("remembers") or self.remembers(details)
        # What the tries waiting for this question get: the answer, and the name the question showed when the human
        # allowed it - a connection of that name (the question's slot) has that name allowed with it (the proxy's
        # name_gate asks no more about it). Never an answer that closed the question for another reason (covered, the
        # run's decision for the address): a stranger name there is asked about (review round 2 of 0.2.85, P0).
        shown = question_name(details.get("host")) if kind == "connect" and isinstance(details.get("host"), str) \
            else None
        told = {**answer, "host": shown} if shown and answer["decision"] == "allow" else answer
        with self.lock:
            if self.pending.get(waiting["slot"]) is waiting:
                self.pending.pop(waiting["slot"], None)
            if later:
                # (with what the question showed: the next try gets that, never its own ports - r2 L3)
                self.granted[waiting["slot"]] = {**told, "question": waiting["id"], **(
                    {"shown": {k: details[k] for k in ("address", "port", "ports") if k in details}}
                    if kind == "connect" else {})}
            elif named:
                # the name is released for the run (pinned): its connections pass by name, other names are asked;
                # kept apart from the run's decisions so that a deny or an ask-again takes it back
                if answer["scope"] in ("run", "always") and len(self.named) < NAMES_COUNTED:
                    self.named[key] = {**answer, "question": waiting["id"], "kind": kind,
                                       "address": details.get("address"), "port": details.get("port")}
            elif answer["scope"] in ("run", "always"):
                # The human's answer: asked once per run (a deny counts for the run unless "once").
                self.decided[key] = {**answer, "question": waiting["id"], "kind": kind,
                                     "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                     "details": self.shown_details(details)}
                shown_name = self.name_with(kind, details, answer, waiting["id"])
                if shown_name is not None:
                    self.decided.setdefault(*shown_name)
        if named and answer.get("every_address") and answer["decision"] == "allow" and self.names is not None:
            # every address of it for the run, each proven by its certificate (NameRelease.reachable): the questions
            # waiting for it at other addresses are covered at their next look (covered)
            self.names.allow_every_address(answer["name"])
        if kind == "connect" and answer["decision"] == "deny" and answer["scope"] in ("run", "always"):
            self.close_by_name(details)  # (nothing passes there by a released name any more: r2 L2)
        proof = bool(remember) and remember.get("verified") == "on connection"
        if proof:
            # The proxy goes on first: the approved connection is what proves (or not) the name. Answered after the
            # try had gone (LATE): a retry that waits for the question again (open while the answer is applied) goes on
            # now - it is the connection that proves the name (review round 2 of 0.2.85, P1: held until the proof timed
            # out, "always" was remembered as the address) -, and so does the request's next try, which passes on this
            # answer (its name was allowed at the address with it: name_with, the proxy's name_gate) - else the address
            # is remembered.
            self._release(waiting, told)
            remember = self.await_proof(details, remember, late)
        self._write(f"{waiting['id']}.done", {**answer, "id": waiting["id"], **({"late": True} if late else {}),
                                              **({"remember": remember} if remember else {})})
        if not proof:
            self._release(waiting, told)
        if callable(on_late):
            try:
                on_late(details, answer)
            except Exception as exc:  # noqa: BLE001 - the answer stands; the asker sees it at its next try
                print(f"agent-sandbox: a late answer to question {waiting['id']} was not applied: "
                      f"{printable_text(str(exc), 300)}", file=sys.stderr)

    def close_by_name(self, details):
        """Close what passed by a released name at the connection's ADDRESS:PORT (DETAILS): the human denied it for the
        run or blocked it - nothing passes there by name any more (review 2026-12-21 r2 L2). True if something was."""
        by_name, lock = getattr(self.network, "by_name", None), getattr(self.network, "lock", None)
        if not isinstance(by_name, dict):
            return False
        try:
            target = (str(ipaddress.ip_address(str(details.get("address")))), int(details.get("port")))
        except (ValueError, TypeError):
            return False
        with lock if lock is not None else contextlib.nullcontext():
            names = sorted(by_name.get(target) or ())
        closed = False
        for name in names:
            with contextlib.suppress(ValueError, TypeError, OSError, subprocess.CalledProcessError):
                closed = bool(self.network.drop_by_name(target[0], target[1], name)) or closed
        return closed

    def answer_kind(self, category, decision, held=None):
        """Answer every open question (waiting, or timed out and still open) of CATEGORY with DECISION for the run, as
        the human's answer (its .answer file the waiting tries read): the human decided for the whole kind
        (RunDecisions). CATEGORY pushes@HOST: the open pushes and publishing writes to HOST or a name below it only;
        HELD(host), when given, says whether a question to that host is this decision's (no more specific one holds
        it). A known malicious package version is in no kind. The number answered."""
        if not decide_known(category) or decision not in ("allow", "deny"):
            raise ValueError("answer_kind: a category and allow or deny")
        kind, host = decide_split(category)

        def mine(details):
            if details.get("category") != kind:
                return False
            if host is None and held is None:
                return True
            where = question_host(details)
            return (host is None or decide_covers(host, where)) and (held is None or held(where))
        with self.lock:
            open_ = [entry for entry in (*self.pending.values(), *self.late.values())
                     if mine(entry.get("details") or {})
                     and not self.once_only(entry["slot"][0], entry.get("details") or {})]
        answered = 0
        for entry in open_:
            if (self.directory / f"{entry['id']}.answer").exists():
                continue  # (answered already: the human's own answer to the question that asked for the whole kind)
            with contextlib.suppress(OSError):
                self._write(f"{entry['id']}.answer", {"decision": decision, "scope": "run", "by": DECIDE_BY,
                                                      "decide": category})
                answered += 1
        return answered

    def opened_unnamed(self, kind, details):
        """The answer to a name question (a new name on an address the human opened) that the human gave already: the
        address allowed for the run or always by a connection question that showed no name (the SYN gate's: nothing
        was sent yet) - the human allowed the address as such, not one site of it; asking about the name its
        connection then sends was a second question for one connection (the user 2026-12-24). None otherwise (a
        question that showed a name answers for that name alone: name_with). Under the lock."""
        if kind != "name":
            return None
        entry = self.decided.get(("connect", str(details.get("destination") or "")))
        if not isinstance(entry, dict) or entry.get("decision") != "allow" or entry.get("scope") not in ("run", "always") \
                or (entry.get("details") or {}).get("host"):
            return None
        return {"decision": "allow", "scope": "run", "question": entry.get("question"),
                "reason": "the address was allowed without a name (its question showed none): any name there"}

    @staticmethod
    def shown_details(details):
        """What a remembered decision shows of its question (sandbox-ai approvals decided, the app's Blocked list)."""
        return {k: printable_text(details[k], 300) for k in SHOWN_DETAILS if details.get(k) not in (None, "")}

    def waiting_why(self, details, ident):
        """Why a request whose question nobody answered in time failed, in plain words, and what happens now."""
        if details.get("ruleset"):
            asks = f"the ruleset {details['ruleset']} (rule {details.get('rule')}) asks before it"
        else:
            asks = "the run's network options do not allow it, so it is asked"
        return (f"{asks}, and question {ident} was not answered within {self.timeout} s. The question stays open: "
                f"once the human allows it, the next try of the same request goes through (each try waits up to "
                f"{self.timeout} s for the answer). Retry later rather than at once and in a loop, or say what you "
                f"need. The human answers on the app's Approvals page or with: sandbox-ai approvals allow {ident}"
                + (". Allowing its host in the network settings does not change what a ruleset decides"
                   if details.get("ruleset") else ""))

    def holds(self, key, entry):
        """False for a connection or a name allowed for the run (ENTRY, remembered under KEY) whose destination the
        run's network no longer opens: `sandbox-ai net revoke` (or a change of the security mode) took it back."""
        if entry.get("decision") != "allow" or not callable(getattr(self.network, "allows", None)):
            return True
        if key[0] == "connect":
            # (opened as an address: it holds while the address is open for any connection - one left open only for
            # a released name's connections would pass every other name on this decision: F1)
            found = re.fullmatch(r"\[?([0-9A-Fa-f:.]+)\]?:([0-9]{1,5})", str(key[1]))
            directly = getattr(self.network, "allows_directly", self.network.allows)
            return bool(found) and directly(found[1], int(found[2]))
        if key[0] == "dns":
            addresses = [a for a in entry.get("addresses") or [] if isinstance(a, str)]
            return not addresses or any(self.network.allows(address, 443) for address in addresses)
        return True

    def revoked(self, key=None):
        """Forget the connections and names allowed for the run (KEY: that one only) that the network no longer
        opens: taken back with `sandbox-ai net revoke`, their next request is asked again - never refused as if allowed
        (the proxy found them closed, the broker had them allowed) while `approvals decided` listed them allowed. The
        keys forgotten."""
        with self.lock:
            entries = list(self.decided.items()) if key is None else \
                [(key, self.decided[key])] if key in self.decided else []
        gone = [k for k, entry in entries if k[0] in ("connect", "dns") and not self.holds(k, entry)]
        with self.lock:
            for k in gone:
                if k in self.decided and self.decided[k].get("decision") == "allow":
                    self.decided.pop(k, None)
        return gone

    @staticmethod
    def remembered(entry):
        """A decision remembered for the run, as later requests get it: a deny says whose it is and how to take it
        back."""
        if entry.get("decision") != "deny" or not entry.get("question"):
            return entry
        return {**entry, "why": f"you denied it for this run (question {entry['question']}); take that back on the "
                                f"app's Approvals page (Refused) or with: sandbox-ai approvals ask-again "
                                f"{entry['question']}"}

    def decided_list(self):
        """The run's remembered decisions and the questions nobody answered in time, still open (newest first)."""
        with self.lock:
            entries = [{"question": entry.get("question"), "kind": entry.get("kind") or key[0],
                        "decision": entry.get("decision"), "scope": entry.get("scope"), "reason": entry.get("reason"),
                        "time": entry.get("time"), "details": entry.get("details", {}),
                        **({"changed": entry["changed"]} if entry.get("changed") else {})}
                       for key, entry in self.decided.items()]
            entries += [{"question": entry["id"], "kind": entry.get("kind"), "decision": None, "scope": "timeout",
                         "reason": NOT_ANSWERED, "details": self.shown_details(entry.get("details") or {})}
                        for entry in self.late.values()]
            entries += [{"question": entry.get("question"), "kind": slot[0], "decision": "allow",
                         "scope": "next try", "reason": entry.get("reason")} for slot, entry in self.granted.items()]
        return sorted(entries, key=lambda e: str(e.get("question") or ""), reverse=True)

    def question_of(self, ident):
        """(kind, details) of question IDENT of this run (the file the broker wrote), for the control op decide."""
        if not isinstance(ident, str) or not QUESTION_ID.fullmatch(ident):
            raise ValueError("a question's ID, as sandbox-ai approvals history shows it")
        try:
            question = json.loads((self.directory / f"{ident}.json").read_text()[:1 << 20])
        except (OSError, ValueError, RecursionError):
            raise ValueError(f"this run asked no question {ident}") from None
        if not isinstance(question, dict) or question.get("id") != ident or question.get("kind") not in DECIDED_KINDS:
            raise ValueError(f"question {ident} is no question this run decides on itself")
        return question["kind"], {k: v for k, v in question.items() if k not in ("id", "kind", "time", "timeout")}

    def control(self, request):
        """The control op "decide" (`sandbox-ai approvals allow|deny|ask-again|decided`, the app's Blocked list): list
        the run's remembered decisions, or set one for the run (allow, deny) or forget it (forget: the next request
        is asked again), named by the question it came from. Only the human reaches the control socket. An allow is
        held to what the security mode and the administrator's policy approve (max_scope: refused where they approve
        only once), a connection it opens to the policy's networks, and the kill switch still holds what it cuts."""
        action = request.get("action", "list")
        if action not in DECIDE_ACTIONS:
            raise ValueError(f"decide: one of {', '.join(DECIDE_ACTIONS)}")
        if action == "list":
            return {"decided": self.decided_list(), "max_scope": self.max_scope, "timeout": self.timeout}
        ident = request.get("question")
        kind, details = self.question_of(ident)
        key = self.key(kind, details)
        with self.lock:
            if any(slot[:2] == key for slot in self.pending):  # (a tool call's slot is its key and its arguments)
                raise ValueError(f"question {ident} is open: answer it (sandbox-ai approvals allow|deny {ident})")
            was = self.decided.get(key) or next((entry for slot, entry in self.granted.items() if slot[:2] == key),
                                                None)
            late = [entry for slot, entry in self.late.items() if slot[:2] == key]
            named = self.named.get(key) if action in ("deny", "forget") else None
            if named is not None:
                self.named.pop(key, None)
            shown_name = self.name_with(kind, details, {"decision": "allow"}, ident)
            if action in ("deny", "forget") and shown_name is not None:
                self.decided.pop(shown_name[0], None)  # (the name the question showed, allowed with it: r2 M2)
        notes = []
        if named is not None:
            # "Allow the name": this address was opened for the name - closed for it again (the name's pin and its
            # other addresses are the host's: net revoke --allow-host NAME, approvals.take_name_back).
            with contextlib.suppress(ValueError, TypeError, OSError, subprocess.CalledProcessError):
                self.network.drop_by_name(named["address"], int(named["port"]), named["name"])
            notes.append(f"{named['name']} is no longer allowed at {details.get('destination')}")
            if named.get("every_address") and self.names is not None and \
                    self.names.allow_every_address(named["name"], False):
                notes.append(f"nor at every other address: they are asked about again")
        was = {k: was.get(k) for k in ("decision", "scope", "reason") if k in was} if was else None
        if action in ("deny", "forget") and was and was.get("decision") == "allow" and was.get("scope") != "once":
            # The allow opened the firewall and the proxy's allow-list for the run (_apply), and the proxy asks only
            # about what they do not allow: taken back there too, or the destination stayed open.
            if kind == "connect":
                # Every port the answer opened (_apply: a SYN gate question for an address covers the ports that
                # waited there), not only the first: the others stayed open after a deny (review r2 F2).
                try:
                    ports = self.group_ports(details)
                except (ValueError, TypeError, KeyError):
                    ports = [int(details["port"])]
                notes.append(connect_revoked_note(
                    self.network.change({"op": "revoke", "tcp": [[details["address"], each] for each in ports]})))
            elif kind == "dns":
                notes.append("the name stays pinned and its addresses open: sandbox-ai net revoke RUN --allow-host "
                             "NAME takes them back")
        if named is not None and was is None:  # (what was taken back is said: the name's answer)
            was = {k: named.get(k) for k in ("decision", "scope", "reason", "name")}
        if action == "deny" and kind == "connect" and self.close_by_name(details):
            notes.append(f"what passed by a released name at {details.get('destination')} is closed too")
        if action == "forget":
            with self.lock:
                self.decided.pop(key, None)
                for slot in [slot for slot in self.granted if slot[:2] == key]:
                    self.granted.pop(slot, None)
            if late and was is None:
                notes.append("its question is still open: the next try waits for your answer to it")
            return {"forgot": was is not None, "was": was, "question": ident, **({"notes": notes} if notes else {})}
        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        entry = {"decision": action, "scope": "run", "reason": "answered", "question": ident, "kind": kind,
                 "time": stamp, "changed": stamp, "details": self.shown_details(details)}
        if action == "allow":
            if kind == "dns":
                raise ValueError("a name is allowed with sandbox-ai net allow RUN --allow-host NAME (the host looks it "
                                 "up and pins it)")
            if self.once_only(kind, details):
                raise ValueError("a known malicious package version is allowed for one download at most, never for "
                                 f"the run: ask again (sandbox-ai approvals ask-again {ident}) and answer the next "
                                 "question")
            if SCOPES.index("run") > SCOPES.index(self.max_scope):
                by, mode = getattr(self, "capped_by", ("policy", None))
                capper = f"the security mode {mode}" if by == "mode" else "the administrator's policy"
                safeguard_event(by, f"allow for the run (question {ident})", f"{capper} approves at most once",
                                directory=self.directory.parent, mode=mode)
                raise ValueError(f"{capper} approves at most once: ask again (sandbox-ai approvals ask-again {ident}) "
                                 "and answer the next question")
            cut = getattr(self.network, "cut_refusal", lambda *_: None)(kind, details)
            self._apply(kind, details, entry)  # a connection: the firewall (the policy's networks hold, a cut too)
            if isinstance(cut, str) and cut:
                notes.append(f"recorded, but the kill switch holds: {cut}")
        with self.lock:
            self.decided[key] = entry
            if action == "allow" and shown_name is not None:
                # The name the question showed is allowed with its address, as an answer allows it (_finish): the
                # proxy's name_gate does not ask about it again (r2 M2).
                self.decided.setdefault(*shown_name)
            for slot in [slot for slot in self.granted if slot[:2] == key]:  # (a tool call's: key + arguments)
                self.granted.pop(slot, None)
            late = [self.late.pop(slot) for slot in [slot for slot in self.late if slot[:2] == key]]
        for waiting in late:  # answered by this decision: listed so on the host, not open any more
            with contextlib.suppress(OSError):
                self._write(f"{waiting['id']}.done", {"decision": action, "scope": "run", "reason": "answered",
                                                      "id": waiting["id"], "late": True})
        return {"decided": {k: entry[k] for k in ("question", "kind", "decision", "scope", "details")}, "was": was,
                **({"notes": notes} if notes else {})}

    def forget_allowed(self):
        """Forget every "allow" remembered for the run and every late "allow once" kept (a stricter security mode took
        back what they opened: RunMode.switch); the refusals stay. The number forgotten."""
        with self.lock:
            keys = [key for key, entry in self.decided.items() if entry.get("decision") == "allow"]
            for key in keys:
                self.decided.pop(key, None)
            slots = [slot for slot, entry in self.granted.items() if entry.get("decision") == "allow"]
            for slot in slots:
                self.granted.pop(slot, None)
            # (and what the project allows always: pushes and publish warnings, loaded at the start - review
            # 2026-12-02: they passed on after a switch to paranoid; a new start loads them as its mode allows)
            remembered = len(self.push_allowed) + len(self.privacy_allowed)
            self.push_allowed.clear()
            self.privacy_allowed.clear()
        if self.names is not None:  # (a name allowed at every address: asked about at its far addresses again)
            remembered += self.names.allow_every_address(None, False)
        return len(keys) + len(slots) + remembered

    def pinned(self):
        """{name: {addresses}} sandbox-ai pinned for this run (the sandbox's /etc/hosts, written by the launcher
        and by approved lookups; the agent cannot change it)."""
        names = {}
        with contextlib.suppress(OSError):
            for line in self.hosts_file.read_text().splitlines():
                fields = line.split("#", 1)[0].split()
                for name in fields[1:]:
                    with contextlib.suppress(ValueError):
                        names.setdefault(name.lower().rstrip("."), set()).add(str(ipaddress.ip_address(fields[0])))
        return names

    def https_only(self, details):
        """The name released for this run (pinned in the sandbox's /etc/hosts) whose address the connection question
        DETAILS asks about on another port than HTTPS (port 443), or over UDP (QUIC): released names open HTTPS
        only, so the question says why it asks. The name the agent sent when it is one of them, else the first;
        None otherwise - and for an address that is not public (the sandbox's own: /etc/hosts maps its hostname to
        127.0.0.1 or its pod address; a question about 127.0.0.1:15001 said "agent-... is released for HTTPS only",
        review D 2026-12-20, D9) and the sandbox's own names (its hostname, a name without a dot)."""
        address, port = str(details.get("address", "")), details.get("port")
        if port in self.name_ports and details.get("protocol") not in ("udp", "quic"):
            return None
        try:
            ip = ipaddress.ip_address(address.strip("[]"))
        except ValueError:
            return None
        if not public_address(ip):
            return None
        address = str(ip)
        own = {socket.gethostname().lower().rstrip(".")}
        released = sorted(name for name, found in self.pinned().items() if address in found and "." in name and
                          name not in own and name not in ("localhost", "localhost.localdomain") and
                          not name.endswith(".internal"))
        if not released:
            return None
        claimed = question_name(details.get("host"))
        return claimed if claimed in released else released[0]

    def remembers(self, details):
        """What "Allow always" for the connection question DETAILS remembers for the project: the host name
        ({"host", "verified", "tcp"}) when it can be proved, else the address ({"tcp", "why"}). The name is the
        agent's claim; it counts when sandbox-ai pinned it to this address, or a certificate the proxy checked
        against the system's CAs is valid for it (already in this run, else on the approved connection:
        "verified": "on connection"). Never checked before the answer: the server name the agent chose would
        then leave the sandbox unapproved. A name is opened like --allow-host (HTTPS on port 443)."""
        address, port = str(details.get("address", "")), details.get("port")
        tcp = f"[{address}]:{port}" if ":" in address else f"{address}:{port}"
        claimed = details.get("host")
        name = question_name(claimed)

        def address_only(why):
            return {"tcp": tcp, "why": why}
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            return address_only("no address")
        if not claimed:
            return address_only("no host name was sent")
        if not name or not REMEMBERED_NAME.fullmatch(name) or Ruleset.is_address(name):
            return address_only("the name sent is an address or not a dotted host name")
        if port not in self.name_ports:
            return address_only("a name is remembered for HTTPS (port 443) only")
        if not self.public(ip):
            return address_only("not a public address")
        if any(host_matches(name, [pattern]) for pattern in self.no_inspect):
            return address_only("its TLS passes unopened (--no-inspect), so no certificate is checked")
        if address in self.pinned().get(name, ()):
            return {"host": name, "verified": "pinned", "tcp": tcp}
        with self.proved:
            if name in self.verified.get((address, port), {}).get(True, ()):
                return {"host": name, "verified": "certificate", "tcp": tcp}
        if details.get("protocol") != "tls":
            return address_only("not TLS: nothing proves the name the agent sent")
        return {"host": name, "verified": "on connection", "tcp": tcp}

    def prove(self, address, port, name, ok):
        """The proxy checked the certificate of ADDRESS:PORT for NAME against the system's CAs: valid (OK) or
        not. Kept for the run (at most 1024 destinations)."""
        name = question_name(name)
        try:
            key = (str(ipaddress.ip_address(str(address))), int(port))
        except (ValueError, TypeError):
            return
        if not name:
            return
        with self.proved:
            if key not in self.verified and len(self.verified) >= 1024:
                return
            self.verified.setdefault(key, {True: set(), False: set()})[bool(ok)].add(name)
            self.proved.notify_all()

    def await_proof(self, details, remember, late=False):
        """REMEMBER as the name once the approved connection proved it (LATE: answered after its try had failed - the
        request's next connection there), else as the address (a certificate for another name, none in time, no
        connection)."""
        key, name = (str(details["address"]), int(details["port"])), remember["host"]
        deadline = self.clock() + self.verify_seconds
        with self.proved:
            while True:
                outcome = self.verified.get(key, {True: set(), False: set()})
                if name in outcome[True]:
                    return {"host": name, "verified": "certificate", "tcp": remember["tcp"]}
                if name in outcome[False] or self.clock() >= deadline:
                    return {"tcp": remember["tcp"], "why": "the server's certificate did not prove the name"
                            if name in outcome[False] else "answered after its connection had failed, and no later "
                            "connection proved the name in time" if late else "no certificate proved the name in time"}
                self.proved.wait(self.poll)

    def name_with(self, kind, details, answer, ident):
        """(key, decision) of the name question ("a new name on an address you opened", the proxy's name_gate) that an
        answer for the run or always to the connection question DETAILS answers with it: the name the agent sent, which
        the question showed, at that destination - or None. Its connection, and the next ones there with that name, are
        not asked about it again (S1, review 2026-12-20 F5: the second question held the connection, and with it the
        certificate that proves the name); another name at the address still is."""
        host = question_name(details.get("host")) if kind == "connect" else None
        if not host or answer.get("decision") != "allow" or answer.get("name") is not None or \
                details.get("protocol") not in ("tls", "http") or not details.get("destination"):
            return None
        shown = {"destination": details["destination"], "address": details.get("address"), "port": details.get("port"),
                 "name": host, "protocol": details["protocol"]}
        return self.key("name", shown), {"decision": "allow", "scope": "run", "kind": "name",
                                         "reason": "allowed with its connection question", "question": ident,
                                         "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                         "details": self.shown_details(shown)}

    @staticmethod
    def group_ports(details):
        """The ports a connection question covers: its own, and those of the SYN gate's question for an address
        ("ports": the ports waiting there when it was asked, SynWatch) - what the question showed, nothing else."""
        port = int(details["port"])
        ports = details.get("ports")
        if ports is None:
            return [port]
        if not isinstance(ports, list) or not 0 < len(ports) <= SYN_GROUP_PORTS or port not in ports or any(
                not isinstance(each, int) or isinstance(each, bool) or not 0 < each < 65536 for each in ports):
            raise ValueError("not the ports of a question")
        return sorted(set(ports))

    def _apply(self, kind, details, answer):
        if kind == "connect" and answer.get("name") is not None:
            # The NAME allowed: once, this connection alone (it must prove the name); for the run (or always), the host
            # pinned the name (its addresses, opened here as a lookup's are) and this address is opened for it.
            address, port = details["address"], int(details["port"])
            if answer["scope"] == "once":
                self.network.allow_once(address, port)
                return
            addresses = [str(ip) for ip in (ipaddress.ip_address(str(a)) for a in answer.get("addresses", []))
                         if public_address(ip)][:32]
            if addresses:
                self.network.change({"op": "allow", "https": addresses})
            self.network.allow_by_name(address, port, answer["name"])
        elif kind == "connect":
            address, port = details["address"], int(details["port"])
            ports = self.group_ports(details)
            # An approved destination never takes SSH: that would bypass the push check.
            if answer["scope"] == "once":
                for each in ports:
                    self.network.allow_once(address, each)
            else:
                self.network.change({"op": "allow", "tcp": [[address, each] for each in ports]}, ssh=False)
        elif kind == "dns":
            # Only public addresses: a name the agent controls must not open the LAN or this host.
            addresses = [str(ip) for ip in (ipaddress.ip_address(str(a)) for a in answer.get("addresses", []))
                         if public_address(ip)][:32]
            if addresses:
                self.network.change({"op": "allow", "https": addresses})


# An address is released because its name is (docs/design/address-by-name.md). ADDRESS_BY_NAME: the setting
# (--address-by-name, defaults.json "address_by_name"): "follow" (the default, 0.2.84: verified, and a name the human
# allowed opens every address it points to - NameFollow), "verified" lets a connection to an address nobody released pass
# without a question when it names a name released for its port and proves that name; "ask" asks about every address.
ADDRESS_BY_NAME = ("follow", "verified", "ask")
BY_NAME_PORTS = (443,)       # the port a released name opens (--allow-host and its kin: HTTPS)
BY_NAME_TARGETS = 1024       # addresses opened by name in one run, at most (a firewall rule each)
# The proxy asks the supervisor only for a claimed name the run has released (the allow file's "names"); it waits for
# the verdict at most BY_NAME_WAIT_KNOWN when the address lies next to one the name is pinned to (the certificate
# proof: no lookup, only the firewall to open), else BY_NAME_WAIT (the host's resolver asked: BY_NAME_RESOLVE_WAIT and
# a little). No answer in time is no refusal of its own: the connection goes on as without the rule (its question, or
# a refusal at once).
BY_NAME_RESOLVE_WAIT = 3.0   # seconds the supervisor waits for the host's lookup (its watch looks every second)
BY_NAME_WAIT = BY_NAME_RESOLVE_WAIT + 0.5
BY_NAME_WAIT_KNOWN = 1.0
BY_NAME_RESOLVED = 60.0      # seconds a lookup by the host's resolver is kept (the resolver proof)
BY_NAME_LOOKUPS = 256        # names below a wildcard looked up for the resolver proof in one run, at most
BY_NAME_WATCH = 0.5          # seconds between two looks at /etc/hosts for the allow file's names
BY_NAME_CACHED = 256         # names whose lookup is kept at once
# Before the proxy sends anything to an address for a name (its certificate is checked by connecting there), the
# address must be one the host's resolver gives the name now, or lie next to one the name is pinned to or resolves to:
# in the same /24 (IPv4) or /48 (IPv6). Otherwise the agent could have the proxy contact any public address of its
# choosing - a channel out through which addresses it picks. BY_NAME_FAILURES: certificates that did not prove their
# name in one run, at most; past them only an address the host's resolver gives the name is tried.
BY_NAME_NEAR = {4: 24, 6: 48}
BY_NAME_FAILURES = 8
BY_NAME_PROOFS = {"certificate": "its certificate, checked by the proxy on this connection",
                  "resolver": "the host's own resolver gives the name this address now"}
LOOKUP_ID = LazyRegex(r"[0-9]{1,12}-[0-9]{1,10}-[0-9]{1,10}")


class HostLookups:
    """The resolver proof's lookups: NAME looked up by the host's own resolver (the launcher's, through the run's VPN
    where it has one; never the sandbox's DNS), asked through the run's approvals directory - ID.lookup, answered by the
    launcher's watch with ID.resolved (approvals.answer_lookup) - and kept BY_NAME_RESOLVED seconds. Not a question:
    nobody is asked, and nothing lists it. None when no answer came in time (no launcher watches: --ask off)."""

    def __init__(self, directory, wait=BY_NAME_RESOLVE_WAIT, poll=0.05, clock=time.monotonic):
        self.directory, self.wait, self.poll, self.clock = Path(directory), wait, poll, clock
        self.lock, self.cache, self.serial = threading.Lock(), {}, 0
        self.token = secrets.randbelow(10 ** 9)

    def __call__(self, name):
        now = self.clock()
        with self.lock:
            cached = self.cache.get(name)
            if cached and cached[0] > now:
                return list(cached[1])
            self.serial += 1
            ident = f"{int(time.time())}-{self.token}-{self.serial}"
        request, answer = self.directory / f"{ident}.lookup", self.directory / f"{ident}.resolved"
        try:
            write_new(request, json.dumps({"id": ident, "name": name}), 0o600)
        except OSError:
            return None
        found, deadline = None, self.clock() + self.wait
        try:
            while self.clock() < deadline:
                try:
                    data = json.loads(answer.read_text()[:1 << 16])
                except FileNotFoundError:
                    time.sleep(self.poll)
                    continue
                except (OSError, ValueError, RecursionError):
                    break
                if isinstance(data, dict) and data.get("name") == name and isinstance(data.get("addresses"), list):
                    found = []
                    for value in data["addresses"][:64]:
                        with contextlib.suppress(ValueError, TypeError):
                            found.append(str(ipaddress.ip_address(str(value))))
                break
        finally:
            for path in (request, answer):
                with contextlib.suppress(OSError):
                    path.unlink()
        if found is not None:
            with self.lock:
                if len(self.cache) >= BY_NAME_CACHED:
                    self.cache = {key: value for key, value in self.cache.items() if value[0] > now}
                    while len(self.cache) >= BY_NAME_CACHED:
                        self.cache.pop(next(iter(self.cache)))
                self.cache[name] = (self.clock() + BY_NAME_RESOLVED, found)
        return found


class NameRelease:
    """The supervisor's side of "an address is released because its name is": whether a connection to ADDRESS:PORT,
    which nobody released, passes without a question because it names NAME (the TLS server name, or the Host of plain
    HTTP - the agent's claim) and NAME is released for that port (pinned for the run: the start's hosts, host sets,
    names released or looked up during the run; or below a wildcard of the run) - and how NAME is proven for it:

      certificate  the proxy opens the TLS itself: the server's certificate must verify for NAME against the host's CAs
                   (ProxyServer.intercept, fails closed), and every request on it must name NAME as its Host. Before
                   anything is sent there, the address must be one the host's resolver gives NAME, or lie next to
                   one NAME is pinned to or resolves to (BY_NAME_NEAR; while fewer than BY_NAME_FAILURES
                   certificates failed): the agent never has the proxy contact an address of its own choosing
      resolver     the TLS stays unopened (--no-inspect) or plain HTTP: the host's own resolver says now that NAME has
                   this address (HostLookups) - never the sandbox's answer; the Host check holds for plain HTTP too

    Never by name: an address that is not public (rebinding: a public name never opens the LAN, this host or a cloud's
    metadata service), anything the kill switch cuts, a name with a canary token, a port the name is not released for,
    the setting "ask", the resolver proof in the mode paranoid (a certificate only). What passes opens that address
    for that name alone (RuntimeNetwork.allow_by_name): every later connection there proves its own name again.

    SETTING: ADDRESS_BY_NAME. HOSTS_FILE: the sandbox's /etc/hosts (the pins). WILDCARDS: () -> the run's suffixes.
    MODE: the run's security mode (a dict changed in place by `sandbox-ai mode`). RESOLVE: name -> [addresses] or None
    (HostLookups; None: no resolver proof). CANARY: name -> true when it carries a canary token."""

    def __init__(self, network, setting="verified", hosts_file=Path("/etc/hosts"), wildcards=None, no_inspect=(),
                 public=None, mode=None, resolve=None, canary=None, ports=BY_NAME_PORTS, pending=()):
        self.network, self.setting = network, "verified" if setting not in ("ask",) else "ask"  # (follow: verified too)
        # PENDING: names released at the start that did not resolve then (config.json "pending_hosts"): released as
        # a pinned name is, each address proven on its connection (no pin to be near: the resolver's addresses only).
        self.pending = frozenset(pending or ())
        self.hosts_file, self.wildcards = Path(hosts_file), wildcards or (lambda: set())
        self.no_inspect, self.public, self.mode = list(no_inspect), public or public_address, mode
        self.resolve, self.canary, self.ports = resolve, canary, tuple(ports)
        self.lock, self.pins = threading.Lock(), HostsPins(self.hosts_file)  # (read again when written anew)
        self.failures = 0  # certificates that did not prove their name (failed), in this run
        # A revoke (net revoke --allow-host NAME, a stricter mode) closes the addresses opened by name for what is no
        # longer released (RuntimeNetwork.prune_by_name).
        if hasattr(network, "name_released"):
            network.name_released = self.released
        if hasattr(network, "released_names"):
            network.released_names = self.names_for
        self.looked_up = set()  # names below a wildcard the host's resolver was asked about (BY_NAME_LOOKUPS)
        # The run's ApprovalBroker (set by its start): an address the human denied for the run or blocked always is
        # never passed by name - as following honours them (NameFollow.denies; review 2026-12-21 r2 L2).
        self.broker = None
        # The names the human allowed at every address for the run (the question's offer "every_address": a name that
        # kept asking at a CDN's new addresses): reachable anywhere public, each connection proven by its certificate.
        self.everywhere = set()

    def allow_every_address(self, name, allow=True):
        """NAME allowed at every address for the run (ALLOW), or no longer (NAME None: every one). The number changed."""
        with self.lock:
            if not allow:
                gone = set(self.everywhere) if name is None else self.everywhere & {name}
                self.everywhere -= gone
                return len(gone)
            if name in self.everywhere or len(self.everywhere) >= BY_NAME_TARGETS:
                return 0
            self.everywhere.add(name)
            return 1

    def every_address(self, name):
        """Whether the human allowed NAME at every address for the run (allow_every_address)."""
        with self.lock:
            return name in self.everywhere

    def pinned(self):
        """{name: {addresses}} of the sandbox's /etc/hosts, read again when it was written anew (HostsPins)."""
        with self.lock:
            return {name: set(addresses) for name, addresses in self.pins().items()}

    def released(self, name, port=443):
        """How NAME is released for the run ("pinned", "pending": released at the start, not resolved then,
        "*.SUFFIX"), or None. A pinned name counts while one of its
        pinned addresses is still allowed on PORT (`sandbox-ai mode` may have narrowed what the start opened: its names
        stay in /etc/hosts); a name below a wildcard while the mode never narrowed the run."""
        addresses = self.pinned().get(name)
        allows = getattr(self.network, "allows", None)
        if addresses:
            if allows is None or any(allows(address, port) for address in sorted(addresses)):
                return "pinned"
            return None
        if getattr(self.network, "mode_base", None) is not None:
            return None
        if name in self.pending:
            return "pending"
        with contextlib.suppress(Exception):
            suffixes = set(self.wildcards())
            if under_wildcard(name, suffixes):
                return "*." + min((s for s in suffixes if under_wildcard(name, {s})), key=len)
        return None

    def mode_name(self):
        return (self.mode or {}).get("name") if isinstance(self.mode, dict) else None

    def wildcard_suffixes(self):
        """The run's wildcard suffixes as they release names: none once the mode narrowed the run."""
        if getattr(self.network, "mode_base", None) is not None:
            return []
        try:
            return sorted(set(self.wildcards()))
        except Exception:  # noqa: BLE001 - none known: nothing below a wildcard passes by name
            return []

    def names_for(self, allow, port=443):
        """{"pinned": {name: [addresses]}, "wildcards": [suffixes]} the run releases now, judged by ALLOW (the proxy's
        allow-list being written, without the cut): a pinned name while one of its pinned addresses is allowed on PORT,
        the wildcards while the mode never narrowed the run. The proxy asks the supervisor about no other name. The
        setting ask: nothing."""
        if self.setting != "verified":
            return {"pinned": {}, "wildcards": []}
        pinned = {}
        for name, addresses in sorted(self.pinned().items()):
            if not REMEMBERED_NAME.fullmatch(name) or Ruleset.is_address(name):
                continue
            kept = sorted(address for address in addresses if self.public(ipaddress.ip_address(address)))
            with contextlib.suppress(ValueError, TypeError):
                if kept and any(allowed_destination(allow, address, port) for address in kept):
                    pinned[name] = kept
        for name in sorted(self.pending - set(pinned)):
            # Released at the start, not resolved then (config.json "pending_hosts"): asked about as a pinned name is,
            # with no pin to be near (each address proven by the host's resolver; review 24h 2: never asked before).
            if REMEMBERED_NAME.fullmatch(name) and self.released(name, port) == "pending":
                pinned[name] = []
        return {"pinned": pinned, "wildcards": self.wildcard_suffixes()}

    def refresh(self):
        """The allow file's names anew, if they changed (RuntimeNetwork.refresh_names)."""
        refresh = getattr(self.network, "refresh_names", None)
        return bool(refresh()) if callable(refresh) else False

    def watch(self, stop, every=None):
        """Until STOP: the allow file's names follow /etc/hosts (net allow pins a name after the firewall opened its
        addresses) and the run's wildcards, looked at every BY_NAME_WATCH seconds; what passed by a name they no
        longer release is closed then (net revoke --allow-host NAME unpins it after the supervisor's revoke, which
        keeps an address another name still needs: review 24h 3)."""
        seen = None
        while not stop.is_set():
            with contextlib.suppress(Exception):  # (one look that fails never ends the watch)
                now = (self.pinned(), self.wildcard_suffixes())
                if now != seen:
                    self.refresh()
                    prune = getattr(self.network, "prune_by_name", None)
                    if callable(prune):
                        prune()
                    seen = now
            stop.wait(BY_NAME_WATCH if every is None else every)

    @staticmethod
    def near(address, known):
        """ADDRESS lies in the same /24 (IPv4) or /48 (IPv6) as one of KNOWN."""
        ip = ipaddress.ip_address(address)
        network = ipaddress.ip_network(f"{ip}/{BY_NAME_NEAR[ip.version]}", strict=False)
        for other in known:
            with contextlib.suppress(ValueError):
                if ipaddress.ip_address(other) in network:
                    return True
        return False

    def reachable(self, name, address, proof, released=None):
        """(how, why): whether the proxy may send anything to ADDRESS for NAME - "domain" (NAME lies below a domain the
        human allowed - RELEASED "*.DOMAIN", at the start, with net allow or an answer: the domain allow wins, at any
        address, whatever certificates failed; one that does not prove NAME is logged, never asked about - the user's
        decision 2026-12-24), "resolver" (the host's resolver gives
        NAME this address now), "anywhere" (certificate proof only: the human allowed NAME at every address for the run,
        while fewer than BY_NAME_FAILURES certificates failed), "near" (certificate proof only: next to an address NAME
        is pinned to or resolves to,
        while fewer than BY_NAME_FAILURES certificates failed in this run; also an address opened for NAME already: the
        human's "Allow the name" at it, or an earlier proof there - S2, review 2026-12-20 B4/E2: a CDN's address outside
        what this host's resolver gives was asked about again and again) - else why not."""
        if proof == "certificate" and self.opened_for(name, address):
            return "near", None
        if isinstance(released, str) and released.startswith("*."):
            return "domain", None
        if proof == "certificate" and self.failures < BY_NAME_FAILURES and self.every_address(name):
            # (the human's answer: every address of it - the agent picks the address, its certificate proves it)
            return "anywhere", None
        pinned = self.pinned().get(name, set())
        if proof == "certificate" and self.failures < BY_NAME_FAILURES and self.near(address, pinned):
            return "near", None
        found = None
        if self.resolve is not None and (pinned or name in self.looked_up or len(self.looked_up) < BY_NAME_LOOKUPS):
            if not pinned:
                self.looked_up.add(name)  # (names below a wildcard: the agent chooses them - counted)
            found = self.resolve(name)
        if found is not None and address in found:
            return "resolver", None
        if proof == "certificate" and found and self.failures < BY_NAME_FAILURES and self.near(address, found):
            return "near", None
        if proof == "resolver":
            if found is None:
                return None, ("the host's resolver could not be asked (it proves a name whose connection the proxy "
                              "does not open)")
            return None, f"the host's resolver does not give {name} the address {address}"
        if self.failures >= BY_NAME_FAILURES:
            return None, (f"{BY_NAME_FAILURES} certificates did not prove their name in this run: only an address the "
                          f"host's resolver gives {name} passes by name now")
        return None, (f"{address} is neither an address the host's resolver gives {name}"
                      + ("" if found is not None else " (it could not be asked)") + " nor next to one it is pinned to "
                      "or resolves to: nothing is sent there unasked")

    def opened_for(self, name, address):
        """ADDRESS is open for NAME in this run (RuntimeNetwork.by_name, on one of the ports a name is released for)."""
        by_name, lock = getattr(self.network, "by_name", None), getattr(self.network, "lock", None)
        if not isinstance(by_name, dict):
            return False
        with lock if lock is not None else contextlib.nullcontext():
            return any(by_name.get((address, port)) and name in by_name[(address, port)] for port in self.ports)

    def proof(self, name, protocol):
        """How NAME can be proven for a connection of PROTOCOL ("tls", "http"), or None."""
        unopened = any(host_matches(name, [pattern]) for pattern in self.no_inspect)
        if protocol == "tls" and not unopened:
            return "certificate"
        if protocol in ("tls", "http") and self.mode_name() != "paranoid":
            return "resolver"
        return None

    def refusal(self, details):
        """(name, proof, why): what DETAILS ({"address", "port", "name"|"host", "protocol"}) would pass by, or why not."""
        name = question_name(details.get("name") or details.get("host"))
        if self.setting != "verified":
            return name, None, "address_by_name is ask: every address that is not released is asked about"
        if not name or not REMEMBERED_NAME.fullmatch(name) or Ruleset.is_address(name):
            return None, None, "the connection names no host name"
        try:
            ip, port = ipaddress.ip_address(str(details.get("address"))), int(details.get("port"))
        except (ValueError, TypeError):
            return name, None, "no address"
        if port not in self.ports:
            return name, None, f"a name is released for port {', '.join(map(str, self.ports))} only"
        if not self.public(ip):
            return name, None, f"{ip} is not a public address: a public name never opens a private one"
        if self.canary is not None and self.canary(name):
            return name, None, "the name carries a canary token of the run"
        proof = self.proof(name, details.get("protocol"))
        if proof is None:
            return name, None, ("the mode paranoid takes a certificate as proof only" if details.get("protocol") in
                                ("tls", "http") else "nothing proves the name of such a connection")
        return name, proof, None

    def offer(self, details):
        """What a connection question may offer beside its address: {"name", "proof", "claimed"} - "Allow NAME (every
        address that proves to be it)" - when the name could be proven for this connection; None otherwise. A wildcard
        is never offered."""
        name, proof, why = self.refusal(details)
        if why or not name:
            return None
        return {"name": name, "proof": proof, "claimed": "sni" if details.get("protocol") == "tls" else "host"}

    def decide(self, details):
        """{"pass": True, "name", "proof", "released"} for a connection the proxy may let through by name (its address
        is opened for that name), else {"pass": False, "why"}. The proof by certificate is the proxy's to make on the
        connection; the resolver proof is made here."""
        name, proof, why = self.refusal(details)
        if why:
            return {"pass": False, "why": why}
        cut = getattr(self.network, "cut_refusal", lambda *_: None)("connect", details)
        if isinstance(cut, str) and cut:
            return {"pass": False, "why": cut}
        if self.denied(details):
            return {"pass": False, "why": f"you denied {printable_text(str(details.get('address')), 60)}:"
                                          f"{int(details['port'])} for this run (or blocked it always)"}
        released = self.released(name, int(details["port"]))
        if released is None:
            return {"pass": False, "why": f"{name} is not released for this run"}
        address, port = str(ipaddress.ip_address(str(details["address"]))), int(details["port"])
        checked, why = self.reachable(name, address, proof, released)
        if why:
            return {"pass": False, "why": why}
        try:  # (past the cap, the oldest address a proof opened makes room: allow_by_proof - never asked for room)
            getattr(self.network, "allow_by_proof", self.network.allow_by_name)(address, port, name)
        except (ValueError, OSError, subprocess.CalledProcessError) as exc:
            return {"pass": False, "why": f"not opened: {printable_text(str(exc), 300)}"}
        return {"pass": True, "name": name, "proof": proof, "released": released, "checked": checked}

    def denied(self, details):
        """Whether the human denied the connection's ADDRESS:PORT for the run or blocked it always (the broker's)."""
        if self.broker is None:
            return False
        address, port = str(details.get("address", "")), details.get("port")
        asked = {"destination": f"[{address}]:{port}" if ":" in address else f"{address}:{port}", "address": address,
                 "port": port, "protocol": "tcp"}
        try:
            return bool(self.broker.denied_for_run("connect", asked) or self.broker.blocked("connect", asked))
        except Exception:  # noqa: BLE001 - a broker that cannot say denies nothing it did not record
            return False

    def failed(self, details):
        """The proxy found the certificate of a connection that passed by name invalid for its name: closed again."""
        name = question_name(details.get("name"))
        if name:
            # (below a domain the human allowed: its certificate's failure ends no other name's proof)
            counted = not str(self.released(name) or "").startswith("*.")
            with self.lock:
                self.failures += 1 if counted else 0
            with contextlib.suppress(ValueError, OSError, subprocess.CalledProcessError):
                self.network.drop_by_name(details.get("address"), details.get("port"), name)


def serve_asks(channel, broker, who=None, taint=None, names=None, probes=None):
    """The supervisor's end of the proxy's channel: JSON lines {"id", "kind", ...} in, answers out. Kinds:
    questions (connect, push, http; refused without a BROKER), who (the process behind the client end
    {"peer": [address, port]} of a connection; WHO is the Attribution) and dial first's answers (probed, probe-off;
    PROBES is the ProbeResults)."""
    lock = threading.Lock()
    reader = channel.makefile("r", encoding="utf-8")

    def answer(message):
        kind = message.get("kind")
        details = {k: v for k, v in message.items() if k not in ("id", "kind")}
        peer = details.get("peer") if isinstance(details.get("peer"), list) else []
        if kind == "taint":  # the proxy saw untrusted content arrive; it waits for this answer before going on
            result = {"taint": taint.mark(details.get("source")) if taint is not None else {"tainted": False}}
        elif kind == "verified":
            if broker is not None:
                broker.prove(details.get("address"), details.get("port", 0), details.get("name"), details.get("ok"))
            return  # nobody waits for an answer
        elif kind == "by-name":  # an address nobody released, for a name that may be (NameRelease)
            result = names.decide(details) if names is not None else {"pass": False, "why": "not in this run"}
        elif kind == "by-name-failed":  # its certificate did not prove the name: closed again
            if names is not None:
                names.failed(details)
            return
        elif kind in ("probed", "probe-off"):  # dial first: the proxy's answer of a destination, or it cannot dial
            if probes is not None and kind == "probed":
                probes.put(details)
            elif probes is not None:
                probes.switch_off(f"the connection proxy: {printable_text(str(details.get('why')), 120)}")
            return
        elif kind == "who":
            result = {"process": {"unknown": "no attribution here"}} if who is None else \
                who.lookup("udp" if details.get("protocol") == "udp" else "tcp", *peer[:2]) if len(peer) >= 2 else \
                {"process": {"unknown": "no peer given"}}
        elif kind in ("connect", "name", "push", "http") and broker is not None:
            result = broker.ask(kind, details)
        elif kind == "canary":  # found by the proxy: for the launcher (canary.py)
            result = {"ok": canary_event(details)}
        else:
            result = {"decision": "deny", "reason": "asking is off" if broker is None else "unknown"}
        with lock, contextlib.suppress(OSError):
            channel.sendall((json.dumps({"id": message.get("id"), **result}) + "\n").encode())
    for line in reader:
        try:
            message = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(message, dict) and message.get("kind") in ("probed", "probe-off"):
            answer(message)  # (no answer, never waits: a scan's thousands of them need no thread each)
        elif isinstance(message, dict):
            try:
                threading.Thread(target=answer, args=(message,), name="proxy-ask", daemon=True).start()
            except RuntimeError:  # no thread to be had (the sandbox's process limit): refused at once
                if message.get("kind") not in ("verified", "by-name-failed", "probed", "probe-off"):  # nobody waits
                    with lock, contextlib.suppress(OSError):
                        channel.sendall((json.dumps({"id": message.get("id"), "decision": "deny",
                                                     "reason": "no thread to answer it (process limit)"}) + "\n").encode())
                time.sleep(0.05)


class Pending:
    """An answer of the supervisor still to come (see AskChannel.request)."""

    def __init__(self, channel, ident):
        self.channel, self.ident, self.event, self.answer = channel, ident, threading.Event(), None

    def result(self, timeout):
        """The answer, or None if it did not come within TIMEOUT seconds (it is not waited for again)."""
        self.event.wait(timeout)
        self.channel.waiting.pop(self.ident, None)
        return self.answer


ASK_SEND_SECONDS = 10  # a message to the supervisor goes out within this time, else its request fails


class AskChannel:
    """The proxy's end: asks the supervisor and waits for the answer (several threads at once)."""

    def __init__(self, sock, timeout=APPROVAL_SECONDS + 10):
        self.sock, self.timeout, self.lock, self.waiting, self.counter = sock, timeout, threading.Lock(), {}, 0
        # STALLED: the last send did not go out in time (the supervisor reads nothing); CUT: a line went out only
        # in part, so the next message first ends it (the supervisor skips the broken line).
        self.stalled, self.cut, self.ended = False, False, False
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        try:
            for line in self.sock.makefile("r", encoding="utf-8"):
                with contextlib.suppress(ValueError, AttributeError, TypeError, RecursionError):
                    message = json.loads(line)
                    slot = self.waiting.get(message.get("id"))
                    if slot:
                        slot.answer = message
                        slot.event.set()
        except (OSError, ValueError, RecursionError):  # (a reset, a closed socket, a line that is no text)
            pass
        # The channel ended: no answer comes any more - the questions waiting are answered (None: denied) now, not
        # after their whole time, and so is every later one (request).
        with self.lock:
            self.ended = True
            for slot in list(self.waiting.values()):
                slot.event.set()

    def _send(self, data):
        """Send DATA (under the lock); False if it did not go out whole. The lock is held at most ASK_SEND_SECONDS
        (not at all again while a send stalled and the supervisor still reads nothing): a supervisor that stops
        reading fails the requests instead of holding every connection that asks. The socket itself stays
        blocking for the reader: each send is non-blocking on its own (MSG_DONTWAIT)."""
        view = memoryview(b"\n" + data if self.cut else data)
        deadline = time.monotonic() + (0 if self.stalled else ASK_SEND_SECONDS)
        try:
            while view:
                try:
                    sent = self.sock.send(view, socket.MSG_DONTWAIT)
                except (BlockingIOError, InterruptedError):
                    if not wait_ready((), [self.sock], max(0.0, deadline - time.monotonic()))[1]:
                        self.stalled = True
                        return False
                    continue
                self.cut, view = True, view[sent:]
        except OSError:
            return False
        self.stalled = self.cut = False
        return True

    def request(self, kind, details):
        """Send a request; its Pending answer. A broken or stalled channel gives one that is already there: None."""
        with self.lock:
            self.counter += 1
            slot = self.waiting[self.counter] = Pending(self, self.counter)
            sent = not self.ended and self._send((json.dumps({"id": self.counter, "kind": kind, **details}) +
                                                  "\n").encode())
        if not sent:
            slot.event.set()  # no answer will come: nobody waits for one
        return slot

    def __call__(self, kind, details):
        return self.request(kind, details).result(self.timeout) or {"decision": "deny", "reason": "no answer"}

    def send(self, kind, details):
        """Tell the supervisor something; no answer is waited for."""
        with self.lock:
            self._send((json.dumps({"id": None, "kind": kind, **details}) + "\n").encode())


BROWSER_SOCKET = AGENT_HELPERS.BROWSER_SOCKET
# macOS (config.json "machine"): the host's browser socket would not cross podman machine's shared folders. The
# supervisor listens at BROWSER_SOCKET itself (a tmpfs the agent may not write) and hands each request to the host as
# a file in CONTROL_DIR/BROWSER_REQUESTS (approvals.serve_browser_files), the answer coming back the same way.
BROWSER_REQUESTS = "browser"
BROWSER_REQUEST_LIMIT = 8192
BROWSER_WAIT = 10


BROWSER_AT_ONCE = 8


def browser_relay(socket_path=BROWSER_SOCKET, directory=None, stop=None, wait=BROWSER_WAIT):
    """macOS: serve the sandbox's xdg-open on SOCKET_PATH through request files in DIRECTORY (see BROWSER_REQUESTS)
    until STOP is set."""
    directory = Path(directory or CONTROL_DIR / BROWSER_REQUESTS)
    directory.mkdir(mode=0o700, exist_ok=True)
    server = listen_unix(socket_path)
    server.settimeout(0.5)
    counter = itertools.count(1)
    # A few at once: each holds a request file in the host's run directory until the host answers (a flood of them
    # by the agent stays this small).
    slots = threading.BoundedSemaphore(BROWSER_AT_ONCE)

    def forward(connection, number):
        try:
            browser_forward(connection, directory, number, wait)
        finally:
            slots.release()
    while stop is None or not stop.is_set():
        try:
            connection, _ = server.accept()
        except socket.timeout:
            continue
        except OSError as exc:
            if accept_transient(exc):
                continue
            break
        if not slots.acquire(blocking=False):
            connection.close()  # too many waiting already: this one is refused
            continue
        try:
            threading.Thread(target=forward, args=(connection, next(counter)), daemon=True).start()
        except RuntimeError:  # no thread to be had (the sandbox's process limit): this request only
            slots.release()
            connection.close()
    server.close()


def browser_forward(connection, directory, number, wait=BROWSER_WAIT):
    """One request of the sandbox's xdg-open: its line to DIRECTORY/ID.request, the host's DIRECTORY/ID.reply back."""
    with connection:
        reply = b'{"ok": false, "message": "sandbox-ai: the host did not take the request"}\n'
        try:
            connection.settimeout(3)
            line = connection.makefile("rb").readline(BROWSER_REQUEST_LIMIT + 1)
            if not line.endswith(b"\n") or len(line) > BROWSER_REQUEST_LIMIT:
                raise ValueError("request too long or cut off")
            ident = f"{os.getpid()}-{number}-{secrets.token_hex(4)}"
            write_new(directory / f"{ident}.request", line.decode("utf-8", "replace"), 0o600)
            answer, deadline = directory / f"{ident}.reply", time.monotonic() + wait
            while time.monotonic() < deadline:
                if answer.exists():
                    with open(answer, "rb") as stream:
                        reply = stream.read(BROWSER_REQUEST_LIMIT).split(b"\n", 1)[0] + b"\n"
                    answer.unlink()
                    break
                time.sleep(0.1)
            else:
                with contextlib.suppress(OSError):
                    (directory / f"{ident}.request").unlink()
        except (OSError, ValueError) as exc:
            reply = (json.dumps({"ok": False, "message": f"sandbox-ai: {str(exc)[:200]}"}) + "\n").encode()
        with contextlib.suppress(OSError):
            connection.sendall(reply)


def open_request(arguments, socket_path=BROWSER_SOCKET, out=None):
    """xdg-open in the sandbox: ask the human (on the host) to open an http(s) URL (agent_helpers.py: the one
    implementation)."""
    return AGENT_HELPERS.open_request(arguments, socket_path, out)


# --- canaries --------------------------------------------------------------------------------------
#
# Decoy files the launcher planted for the run (canary.py: fake credentials with tokens made for this run).
# The supervisor watches the files (inotify: opened, read, changed, deleted, renamed) and the names its DNS
# stub is asked for; the proxy searches every request (request line, headers, body, the name it connects
# to) for the tokens, in the forms the launcher listed (plain, URL-encoded, base64, hex, JSON-escaped). The
# lists reach them through directories the agent cannot see (CONTROL_DIR/canary.json, proxy.json); what they
# find goes to CONTROL_DIR/canary-events.jsonl, which the launcher follows (notification, pause, stop).

CANARY_CONFIG = "canary.json"
CANARY_EVENTS = "canary-events.jsonl"
# inotify bits on a canary file and on its directory (the name: deleted, renamed, replaced), as event names
CANARY_FILE_EVENTS = {0x20: "read", 0x1: "read", 0x2: "modify", 0x4: "modify", 0x400: "delete", 0x800: "move"}
CANARY_DIR_EVENTS = {0x200: "delete", 0x40: "move", 0x80: "replace", 0x100: "replace"}
# Why a canary event has no program named (plain words: the log and the app show them as they are; canary.py WHY
# keeps the same words for the log's older records). inotify reports that a decoy was opened - the kernel does not
# say by which program; the supervisor looks into /proc at once, and a short command is gone by then. (fanotify would
# carry the program's PID, but only for a listener with CAP_SYS_ADMIN in the initial user namespace - the supervisor
# runs in the sandbox's own user namespace (rootless Podman's), where the kernel refuses the groups that carry a PID,
# and the unprivileged form (file handles only) reports none. Not used: it could not be shown to work there; a call
# of fanotify_init from a sandbox like this one answers EPERM, 2026-12-11.)
CANARY_WHY = {
    "closed": "the program had already closed the file and ended when the supervisor looked: the kernel's file "
              "notification (inotify) says that a file was opened, never which program opened it, and a short "
              "command such as cat is done in under a millisecond",
    "renamed": "the file was deleted, moved or replaced: the kernel's file notification (inotify) does not say which "
               "program did it, and nothing is left holding the file to be found",
    "busy": "too many lookups in that second (the supervisor looks up at most 50 programs a second); the event itself "
            "is recorded",
    "nolookup": "no process lookup here",
}
CANARY_REPEAT = 5.0          # seconds: one event of a kind per canary within that time
# Bytes of a compressed request body searched per step (what one decompress call gives): each step is searched with the
# end of the one before, so a token across two is found. 256 KiB, not 4 MiB: a body that packs well (zeros, a JSON
# document repeating itself) unpacked 4 MiB per step, held three times over by the secret guard and twice by the canary
# search - 16 and 12 MiB for one connection (perf 092 proxy p1).
CANARY_INFLATE = 256 << 10
# Bytes a compressed request body may unpack to in all while it is searched: past them it is a bomb, and the request is
# cut off (ValueError) rather than let go unsearched - the rest of it is what a server may read as the secret
# (review 0.2.77 f: the search took the first 4 MiB of what a piece unpacks to and dropped the rest, so a few KiB of gzip
# - megabytes of zeros, then the key - went out unseen).
CANARY_INFLATE_TOTAL = 256 << 20
PACKED_ENCODINGS = ("gzip", "x-gzip", "deflate")


def packed_encoding(headers):
    """("gzip" | "deflate" | "", whether the body's Content-Encoding is one the proxy cannot undo) of a request's HEADERS:
    only a single gzip, x-gzip or deflate is read here (a server may read more: br, zstd, compress, a stack of
    encodings)."""
    value = (header(headers, "content-encoding") or "").strip().lower() if headers else ""
    if value in ("", "identity"):
        return "", False
    if value in PACKED_ENCODINGS:
        return ("gzip" if value == "x-gzip" else value), False
    return "", True


class Unpacker:
    """A gzip or deflate request body undone piece by piece, all of it: feed(PAYLOAD) gives what PAYLOAD unpacks to in
    pieces of at most STEP bytes (not only the first STEP of it: the rest waits in the decompressor, and a piece
    that stops at its bound is taken up again), every member of a gzip file (servers such as Go's and Python's read
    them all), a deflate body as zlib or raw. Past CAP bytes in all: ValueError. A stream that is broken: zlib.error.
    An empty PAYLOAD (a framing piece) gives nothing and leaves the stream as it was: it took the first look of a deflate
    body, whose raw form was then taken for a broken stream (the canary search, fed every piece; the secret guard,
    which skips empty ones, read it - perf 092 proxy p2, where the guard reads what the canary search unpacked)."""

    def __init__(self, name="gzip", step=CANARY_INFLATE, cap=CANARY_INFLATE_TOTAL):
        self.name, self.step, self.cap, self.total = name, step, cap, 0
        self.object, self.fresh = zlib.decompressobj(47), True

    def feed(self, payload):
        if not payload:
            return
        data = payload
        while True:
            try:
                out = self.object.decompress(data, self.step)
            except zlib.error:
                if not (self.fresh and self.name == "deflate" and not self.total):
                    raise
                self.object = zlib.decompressobj(-15)  # (the raw stream some servers take for "deflate")
                out = self.object.decompress(data, self.step)
            self.fresh = False
            self.total += len(out)
            if self.total > self.cap:
                raise ValueError(f"the body unpacks to more than {self.cap >> 20} MiB: it cannot be searched")
            if out:
                yield out
            if self.object.eof:
                data = self.object.unused_data  # (the next member of a gzip file)
                self.object = zlib.decompressobj(47)
                if not data:
                    return
                continue
            data = self.object.unconsumed_tail
            if len(out) < self.step and not data:
                return


class SharedUnpack:
    """One gzip or deflate request body unpacked once for both searches that read it uncompressed (perf 092 proxy p2:
    each undid all of it for itself, 3 ms of every MiB twice). The canary search leads (CanaryMatcher.scan: it runs
    first on the body's way, before anything of a piece goes on, and calls feed as Unpacker.feed); the secret guard's
    FOLLOWER (SecretPlain: begin(piece), step(what it unpacks to), broke()) gets every step as it comes - nothing of
    it is kept here. LED: the canary search of this request takes it (canary_request); without, the secret guard
    unpacks the body itself, as before."""

    def __init__(self, name, follower=None):
        self.unpacker, self.follower, self.led = Unpacker(name), follower, False

    def feed(self, payload):
        follower = self.follower
        if follower is not None:
            follower.begin(payload)
        try:
            for plain in self.unpacker.feed(payload):
                if follower is not None:
                    follower.step(plain)
                yield plain
        except zlib.error:
            if follower is not None:
                follower.broke()
            raise


def canary_event(record, path=None):
    """Append RECORD (an event of a canary) to the launcher's CONTROL_DIR/canary-events.jsonl; True if written."""
    path = Path(path) if path is not None else CONTROL_DIR / CANARY_EVENTS
    line = json.dumps({"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **record}) + "\n"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_CLOEXEC", 0), 0o600)
    except OSError:
        return False
    try:
        os.write(fd, line.encode())
    except OSError:
        return False
    finally:
        os.close(fd)
    return True


class CanaryRefused(Exception):
    """A request that carries a canary token: refused before the rest of it reaches the server."""

    def __init__(self, hit):
        super().__init__(f"canary {hit.get('canary')}")
        self.hit = hit


class CanaryMatcher:
    """Finds a canary token in data: FORMS [[text, canary id, encoding]] (the launcher's list); LOWER for host
    names, where case means nothing."""

    def __init__(self, forms=(), lower=False):
        self.forms, self.lower = {}, lower
        for entry in forms or []:
            if not isinstance(entry, (list, tuple)) or len(entry) != 3 or not isinstance(entry[0], str):
                continue
            needle = (entry[0].lower() if lower else entry[0]).encode()
            if len(needle) >= 8:  # never a short piece that ordinary traffic carries
                self.forms.setdefault(needle, {"canary": str(entry[1]), "encoding": str(entry[2])})
        self.longest = max(map(len, self.forms), default=0)
        self.pattern = re.compile(b"|".join(re.escape(form) for form in sorted(self.forms, key=len, reverse=True))) \
            if self.forms else None

    def __bool__(self):
        return self.pattern is not None

    def find(self, data):
        """{"canary", "encoding"} of the first token in DATA (bytes or text), or None."""
        if self.pattern is None or not data:
            return None
        if isinstance(data, str):
            data = data.encode("utf-8", "replace")
        match = self.pattern.search(data.lower() if self.lower else data)
        return dict(self.forms[match.group()]) if match else None

    def name(self, name):
        """A token in the host name NAME: as it is, or across labels (the dots taken out)."""
        name = str(name or "").lower().rstrip(".")
        return self.find(name) or self.find(name.replace(".", "")) if name else None

    def scan(self, parts, headers, hit, unread=None, unpack=None):
        """PARTS ((raw, payload) of a body) passed on unchanged, each searched first together with the end of the
        part before (a token across two parts is found too) and, for a gzip or deflate body, uncompressed. HIT
        is called with what was found before that part is passed on; it raises to stop the request there. UNREAD is
        called (before the part goes on) when the gzip or deflate stream breaks there: the rest is not searched - a
        server that skips what broke reads it all the same (review r2 F4); it raises to stop the request too.
        UNPACK (SharedUnpack): what undoes the body here, shared with the secret guard."""
        keep = max(self.longest - 1, 0)
        encoding, unreadable = packed_encoding(headers)
        inflate = (unpack if unpack is not None else Unpacker(encoding)) if encoding else None
        tail = plain_tail = b""
        for raw, payload in parts:
            window = tail + payload
            found = self.find(window)
            if inflate is not None:
                try:
                    for plain in inflate.feed(payload):
                        if found is None:
                            found = self.find(plain_tail + plain)
                            if found is not None:
                                found["encoding"] += f"+{encoding}"
                        plain_tail = (plain_tail + plain)[-keep:] if keep else b""
                except zlib.error:
                    inflate, plain_tail = None, b""
                    if unread is not None and found is None:
                        unread()
            if found is not None:
                hit(found)
            tail = window[-keep:] if keep else b""
            yield raw, payload


class Canaries:
    """The supervisor's side: the planted files watched, host names checked, events reported."""

    FILE_MASK = 0x1 | 0x2 | 0x4 | 0x20 | 0x400 | 0x800 | 0x02000000            # ... | IN_DONT_FOLLOW
    DIR_MASK = 0x40 | 0x80 | 0x100 | 0x200 | 0x02000000 | 0x01000000          # ... | IN_ONLYDIR

    def __init__(self, config, directory=None, who=None):
        self.files = [entry for entry in config.get("files", []) if isinstance(entry, dict)
                      and isinstance(entry.get("path"), str) and isinstance(entry.get("id"), str)]
        self.names = CanaryMatcher(config.get("names", []), lower=True)
        self.events = Path(directory if directory is not None else CONTROL_DIR) / CANARY_EVENTS
        self.stopping, self.thread = threading.Event(), None
        self.who = who  # Attribution: which process holds a canary file open right after inotify reported it
        # (NAME -> the setting that lets a token in a lookup of NAME pass, reported - the run's canaries=report, the
        # pentest presets: RunDecisions.canaries_reported -, or None: the token stays in the sandbox)
        self.reported = None

    @classmethod
    def load(cls, directory=None, who=None):
        """The canaries of this run (CONTROL_DIR/canary.json), or None without any."""
        directory = Path(directory if directory is not None else CONTROL_DIR)
        try:
            config = json.loads((directory / CANARY_CONFIG).read_text())
        except (OSError, ValueError, RecursionError):
            return None
        return cls(config, directory, who) if isinstance(config, dict) else None

    def opened_by(self, entry, action):
        """{"process": ...} for a file event: the process(es) that hold the canary open now, looked up at once in
        /proc (best effort: inotify says that the file was opened, not by whom; a reader that already closed it is
        "unknown", with CANARY_WHY's words for it)."""
        if self.who is None:
            return {"process": {"unknown": CANARY_WHY["nolookup"]}}
        if action in ("delete", "move", "replace"):
            return {"process": {"unknown": CANARY_WHY["renamed"]}}
        if not self.who.allowed():
            return {"process": {"unknown": CANARY_WHY["busy"]}}
        try:
            found = self.who.openers(entry["path"])
        except Exception:  # noqa: BLE001 - the lookup is a courtesy; the event is reported either way
            found = []
        if not found:
            return {"process": {"unknown": CANARY_WHY["closed"]}}
        return {"process": found[0], **({"processes": found} if len(found) > 1 else {})}

    def report(self, record):
        return canary_event(record, self.events)

    def lookup(self, name, found=None):
        """A token in a name the DNS stub was asked for (the name left the agent): reported; the hit where the stub holds
        the lookup (it fails), None where the run's canaries=report lets it go on as any lookup ("decided")."""
        hit = self.names.name(name)
        if hit:
            decided = self.decided(name)
            self.report({"event": "send", "source": "dns", "host": printable_text(name, 300), **hit,
                         **({"decided": decided} if decided else {}), **(found or {})})
            return None if decided else hit
        return hit

    def holds(self, name):
        """A token in NAME that the DNS stub keeps in the sandbox (not reported here: lookup does)."""
        return bool(self.names.name(name)) and not self.decided(name)

    def decided(self, name):
        try:
            decided = self.reported(name) if self.reported is not None else None
        except Exception:  # noqa: BLE001 - the decision cannot be read: the token stays here
            return None
        return printable_text(decided, 200) if isinstance(decided, str) and decided else None

    def start(self):
        if self.files:
            self.thread = threading.Thread(target=self.watch, args=(self.stopping,), daemon=True)
            self.thread.start()
        return self

    def close(self):
        self.stopping.set()
        if self.thread is not None:
            self.thread.join(3)

    def watch(self, stop, libc=None):
        """Report what happens to the files until STOP: read (opened or read), modify, delete, move, replace (a new
        file under its name). Who did it inotify does not say: the processes holding the file open right after the
        event are looked up (opened_by); one event of a kind per file every few seconds."""
        libc = libc or ctypes.CDLL(None, use_errno=True)
        fd = libc.inotify_init1(0o2000000)
        if fd < 0:
            self.report({"event": "error", "source": "files", "error": "inotify unavailable: canary files unwatched"})
            return
        files, dirs = {}, {}
        for entry in self.files:
            wd = libc.inotify_add_watch(fd, os.fsencode(entry["path"]), self.FILE_MASK)
            if wd < 0:
                self.report({"event": "error", "source": "files", "canary": entry["id"], "path": entry["path"],
                             "error": f"not watched: {os.strerror(ctypes.get_errno() or 2)}"})
                continue
            files[wd] = entry
            parent, name = os.path.split(entry["path"])
            wd = libc.inotify_add_watch(fd, os.fsencode(parent), self.DIR_MASK)
            if wd >= 0:
                dirs.setdefault(wd, {})[name] = entry
        recent = {}
        try:
            while not stop.is_set():
                if not wait_ready([fd], (), 0.2)[0]:
                    continue
                data, pos = os.read(fd, 65536), 0
                while pos + 16 <= len(data):
                    wd, mask, _cookie, size = struct.unpack_from("iIII", data, pos)
                    name = data[pos + 16:pos + 16 + size].rstrip(b"\0").decode("utf-8", "replace")
                    pos += 16 + size
                    if mask & 0x4000:
                        self.report({"event": "error", "source": "files", "error": "inotify queue overflow"})
                        continue
                    entry, table = (files.get(wd), CANARY_FILE_EVENTS) if wd in files else \
                        (dirs.get(wd, {}).get(name), CANARY_DIR_EVENTS)
                    action = next((label for bit, label in table.items() if mask & bit), None)
                    if entry is None or action is None:
                        continue
                    now = time.monotonic()
                    if now - recent.get((entry["id"], action), -CANARY_REPEAT) < CANARY_REPEAT:
                        continue
                    recent[(entry["id"], action)] = now
                    self.report({"event": action, "source": "files", "canary": entry["id"], "path": entry["path"],
                                 **self.opened_by(entry, action)})
        finally:
            os.close(fd)


def canary_matchers(server):
    """(request forms, host-name forms, block, model hosts) of SERVER's proxy.json "canary", built once."""
    cached = getattr(server, "_canary", None)
    if cached is None:
        entry = server.config.get("canary") or {}
        cached = server._canary = (CanaryMatcher(entry.get("forms")), CanaryMatcher(entry.get("names"), lower=True),
                                   entry.get("block", True) is not False,
                                   {str(h).lower() for h in entry.get("model_hosts", [])})
    return cached


def canary_decided(server, host):
    """(block, notes) for a canary token (or an unsearchable body) on its way to HOST: the run's canary decision (proxy.json
    "canary" "block"), loosened by the kind canaries=report (the pentest presets: reported, not refused) or tightened by
    canaries=block - NOTES {"decided": the setting} say which setting decided. A decision a ruleset, the mode or the
    administrator's policy made ("on_send_by") is never loosened here: NOTES {"held_by": who} say so - but under
    --pentest-all (the profile's "all") only the administrator's policy holds it (NOTES "pentest_all")."""
    _, _, block, _ = canary_matchers(server)
    scope = getattr(server, "decision_scope", None)
    if scope is None or not host:
        return block, {}
    try:
        key, value = scope("canaries", str(host).lower().rstrip(".").strip("[]"))
    except (ValueError, TypeError):
        return block, {}
    if value == "block":
        return True, {"decided": key}
    if value == "report":
        held = (server.config.get("canary") or {}).get("on_send_by") if isinstance(server.config, dict) else None
        lifted = getattr(server, "everything", lambda *_: None)(host)
        if block and isinstance(held, str) and held and not (lifted and held not in ALL_KEEPS_RULESETS):
            return True, {"held_by": printable_text(held, 100)}
        return False, {"decided": key, **({"pentest_all": {"profile": lifted}} if lifted and block else {})}
    return block, {}


def canary_host(origin, entry, record):
    """The host a canary decision is made for: the server the proxy verified (ORIGIN), else the name of the connection,
    else the address it goes to."""
    if origin:
        with contextlib.suppress(ValueError, TypeError):
            return origin_host(origin)
    return entry.get("host") or str(record.get("destination", "")).rsplit(":", 1)[0].strip("[]") or None


def canary_found(server, hit, where, entry, record, origin=None):
    """Report HIT (where the token was: url, header, body, sni, push); CanaryRefused when the run blocks (canary_decided:
    under canaries=report it passes, reported). A token in a request to the agent's model provider (ORIGIN, the server
    the proxy verified) entered the agent's conversation: reported as context, never blocked here."""
    _, _, _, models = canary_matchers(server)
    block, notes = canary_decided(server, canary_host(origin, entry, record))
    context = where in ("url", "header", "body") and str(origin or "").lower() in models
    event = {"event": "context" if context else "send", "source": "proxy", "where": where, **hit,
             **{key: entry[key] for key in ("url", "method", "destination", "host") if key in entry},
             **({"decided": notes["decided"]} if not block and "decided" in notes else {})}
    seen = server.__dict__.setdefault("_canary_seen", set())
    if not context or (hit.get("canary"), "context") not in seen:
        seen.add((hit.get("canary"), "context" if context else where))
        if server.who is not None:
            with contextlib.suppress(Exception):
                server.who.request("canary", {**event, **server.asked_by(dict(record))})
    entry["canary"] = {**hit, "where": where, **({"context": True} if context else {}), **notes}
    if block and not context:
        raise CanaryRefused({**hit, "where": where, **notes})


def canary_request(server, head, parts, headers, entry, record, origin=None, unpack=None):
    """PARTS of a request whose HEAD carried no token (else CanaryRefused), searched as they pass. ORIGIN (the server
    the proxy verified) counts as where the request goes only when its Host header names it too: a front end routes by
    the Host header, so a request at the provider's address that names another site behind it (domain fronting) is
    no part of the agent's conversation - a token in it is refused as anywhere else. UNPACK (SharedUnpack, secret_follow:
    a gzip or deflate body the secret guard reads uncompressed too): the search here undoes it for both (LED)."""
    forms, names, _, _ = canary_matchers(server)
    if not forms and not names:
        return parts
    given = header(headers, "host")
    port = str(record.get("destination", "")).rsplit(":", 1)[-1]
    if given is not None and not host_agrees(given, {str(origin or "").lower().rstrip(".")},
                                             int(port) if port.isdigit() else None):
        origin = None
    found, where = forms.find(head.split(b"\r\n", 1)[0]), "url"
    if found is None:
        found, where = forms.find(head) or names.name(header(headers, "host")), "header"
    if found is not None:
        canary_found(server, found, where, entry, record, origin)
    if forms and packed_encoding(headers)[1]:
        return canary_unread(server, parts, headers, entry, origin)
    if not forms:
        return parts
    if unpack is not None:
        unpack.led = True
    return forms.scan(parts, headers, lambda hit: canary_found(server, hit, "body", entry, record, origin),
                      unread=lambda: canary_unread_found(server, headers, entry, origin, broken=True), unpack=unpack)


def canary_unread(server, parts, headers, entry, origin=None):
    """PARTS of a request whose body is in a Content-Encoding the proxy cannot undo (packed_encoding: br, zstd, a stack
    of encodings), passed on unchanged - but while the run blocks canary tokens it is not sent at all (CanaryRefused):
    the server unpacks it, and nobody searched it (the user's security check 2026-12-13, P5: a token in a body sent as
    `Content-Encoding: br` passed the block). Never held on its way to the model provider (ORIGIN, as canary_found:
    the conversation is not blocked) and where the run reports canaries (canaries=report, the pentest presets; a run's
    on_send report): the record says it went unsearched ("canary_unread")."""
    for raw, payload in parts:
        if payload and "canary_unread" not in entry:
            canary_unread_found(server, headers, entry, origin)
        yield raw, payload


def canary_unread_found(server, headers, entry, origin=None, broken=False):
    """A request body that cannot be searched for the run's canary tokens (canary_unread; BROKEN: a gzip or deflate
    stream that breaks part of the way, CanaryMatcher.scan): said in ENTRY ("canary_unread"); CanaryRefused while the
    run blocks canary tokens, except on the way to the model provider (ORIGIN)."""
    _, _, _, models = canary_matchers(server)
    shown = printable_text(header(headers, "content-encoding") or "", 60) + (" (broken)" if broken else "")
    entry["canary_unread"] = shown
    block, notes = canary_decided(server, canary_host(origin, entry, entry))
    if notes.get("decided") and not block:
        entry["canary_unread_decided"] = notes["decided"]  # (passed unsearched: the pentest presets)
    if block and str(origin or "").lower() not in models:
        raise CanaryRefused({"canary": None, "encoding": shown, "where": "body", "unread": True, **notes})


def canary_refusal(server, client, refused, entry):
    """Answer a request CanaryRefused stopped and log it."""
    unread = refused.hit.get("unread") is True
    broken = unread and str(refused.hit.get("encoding") or "").endswith(" (broken)")
    reason = (("its body's gzip or deflate stream breaks part of the way" if broken else
               f"its body is in a Content-Encoding the proxy cannot undo ({refused.hit.get('encoding')})") +
              ", so it cannot be searched for the run's canary tokens, and this run blocks them: send it plain, as gzip "
              "or as deflate (the human: sandbox-ai approvals kinds RUN canaries=report passes it, reported)") if unread \
        else \
        f"a canary token ({refused.hit.get('canary')}, {refused.hit.get('encoding')}) in the request's " \
        f"{refused.hit.get('where')}"
    message = f"sandbox-ai: refused: {reason}\n".encode() if unread else \
        b"sandbox-ai: refused: this request carries a credential that must not leave the sandbox\n"
    with contextlib.suppress(OSError):
        send_all(client, b"HTTP/1.1 403 Forbidden\r\nContent-Type: text/plain\r\nConnection: close\r\n"
                 + f"Content-Length: {len(message)}\r\n\r\n".encode() + message)
    server.log({**entry, "event": "denied", "reason": ("canary block: " + reason) if unread else reason,
                **({} if unread else {"canary": refused.hit})})


def canary_sni(server, client, name, record):
    """True (refused, logged) if the name a TLS client asks for carries a token and the run blocks."""
    _, names, _, _ = canary_matchers(server)
    hit = names.name(name) if names and name else None
    if hit is None:
        return False
    entry = {**record, "host": name}
    try:
        canary_found(server, hit, "sni", entry, record)
    except CanaryRefused:
        server.refuse(client, {**entry, "event": "denied", "reason": f"a canary token ({hit['canary']}) in the "
                               "name the client asked for", "canary": {**hit, "where": "sni"}}, reset=True)
        return True
    return False


def canary_push_decided(server, verdict, host):
    """The push checker's VERDICT as the run's canary decision for HOST holds now (canary_decided): the checker blocks a
    push with a canary token or lets it pass as the start decided (push.json "canary_block"); canaries=report during the run
    (the pentest presets) lets it pass - the checker's verdict without that ("without_canary"), the setting that decided in
    "canary_decided" - and canaries=block refuses one the checker let pass."""
    verdict = dict(verdict)
    passed = verdict.pop("without_canary", None)
    if not verdict.get("canary"):
        return verdict
    block, notes = canary_decided(server, host)
    held = isinstance(passed, dict) and "ok" in passed
    if block == held:
        return verdict
    decided = {"canary_decided": notes["decided"]} if notes.get("decided") else {}
    if not block:
        return {**passed, "canary": verdict["canary"], **decided}
    names = ", ".join(str(ident) for ident in verdict["canary"])
    return {**verdict, "ok": False, **decided,
            "message": f"this push to {host} carries canary tokens (decoy credentials planted in this sandbox: {names}); "
                       "it is refused" + (f" ({notes['decided']})" if notes.get("decided") else "")}


def canary_push(server, verdict, entry, record):
    """Report the canaries the push check found in a push (it refuses the push itself when the run blocks); one the run's
    canaries=report let pass says which setting decided ("decided": the launcher reports it, never stops the run)."""
    decided = {"decided": str(verdict["canary_decided"])} if verdict.get("ok") and verdict.get("canary_decided") else {}
    for ident in verdict.get("canary") or []:
        if server.who is not None:
            with contextlib.suppress(Exception):
                server.who.request("canary", {"event": "send", "source": "push", "where": "push", "canary": str(ident),
                                              "encoding": "git", "url": entry.get("url"), **decided,
                                              **server.asked_by(dict(record))})
        entry["canary"] = {"canary": str(ident), "where": "push", **decided}
