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
# for any address passing by name (NameRelease.decide): nothing passes on the agent's claim alone.
RELEASED_REASON = "released meanwhile"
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


class ApprovalBroker:
    """The supervisor's side: one request per question (repeats wait for the same answer), decisions
    remembered for the run, firewall changes for what is allowed."""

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
        # Questions nobody answered in time ({slot: its entry}): still open, answered whenever the human gets to them
        # (late_watch); the next try of the same request waits for the same question again. GRANTED: a late "allow
        # once" ({slot: answer}), kept for that request's next try, which it is applied to and used up by.
        self.late, self.granted, self.late_thread = {}, {}, None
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

    @staticmethod
    def key(kind, details):
        if kind == "push":  # an answer covers this repository with these warnings, not later other ones
            digest = hashlib.sha256(str(details.get("message", "")).encode("utf-8", "replace")).hexdigest()[:16]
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
            return kind, json.dumps([str(details.get("destination") or ""), str(details.get("name") or "").lower()])
        return kind, str(details.get("destination") or details.get("name") or details.get("url") or "")

    @staticmethod
    def slot(kind, details, key):
        """The open question a request waits for: its KEY (what an answer for the run covers, key()), and for a tool
        call its exact arguments too (call_digest): a call with other arguments made while one is asked gets a
        question of its own - the human allows what the question shows, never another call by the same answer."""
        if kind in ("mcp", "tool", "http") and details.get("call_digest"):
            return (*key, str(details["call_digest"]))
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
        if self.blocked(kind, details):
            return {"decision": "deny", "scope": "run", "reason": "blocked always for this project"}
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
            granted = self.granted.pop(slot, None)
        if granted is not None:  # allowed once after its question had timed out: for this try, applied now
            try:
                self._apply(kind, details, granted)
            except (ValueError, TypeError, KeyError, OSError, subprocess.CalledProcessError) as exc:
                return {"decision": "deny", "scope": "once", "reason": f"could not be applied: {exc}"}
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
                    details = {**details, "remembers": self.remembers(details)}
                    released = self.https_only(details)
                    if released:  # another port of a released name: the question says why it asks
                        details["https_only"] = released
                    offer = self.names.offer(details) if self.names is not None else None
                    if offer:  # "Allow NAME (every address that proves to be it)", beside the address
                        details["name_offer"] = offer
                    again = self.again(details)
                    if again:  # the 2nd, 3rd ... question for this name in the run: one release ends them
                        details["again"] = again
                waiting = self.pending[slot] = {"id": ident, "attempt": {"event": threading.Event(), "answer": None},
                                                "wildcard": below is not None, "slot": slot, "details": details,
                                                "tries": 1, **({"on_late": late} if callable(late) else {})}
                try:
                    host_label = question_host_kind(kind, details)  # what the host is, where known: a label, nothing decides on it
                    self._write(f"{ident}.json", {"id": ident, "kind": kind, "time": time.strftime(
                        "%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "timeout": self.timeout,
                        **({"host_kind": host_label} if host_label else {}), **details})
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
        """{"name", "count", "released"?, "allowed"?} for a new connection question that names a host the run asked
        about before (COUNT: this one's number for the name), or whose name is released or was allowed in another
        question - else None (the first question for a name). Counted per run, NAMES_COUNTED names at most."""
        host = question_name(details.get("host")) if isinstance(details.get("host"), str) else None
        if not host:
            return None
        if host not in self.name_questions and len(self.name_questions) >= NAMES_COUNTED:
            return None
        count = self.name_questions[host] = self.name_questions.get(host, 0) + 1
        released = None
        if self.names is not None:
            with contextlib.suppress(Exception):  # (one it cannot judge: not said)
                released = self.names.released(host, int(details.get("port", 0)))
        allowed = host in self.names_allowed
        if count < 2 and not released and not allowed:
            return None
        return {"name": host, "count": count, **({"released": released} if released else {}),
                **({"allowed": True} if allowed else {})}

    def covered(self, kind, details, seen=None):
        """(answer, seen): the answer for a waiting connection question (DETAILS) whose destination a release covers
        now - its address allowed meanwhile (net allow --allow-tcp, --allow, a name pinned to it), or its claimed
        name released (a name or a domain) and proven for this connection (NameRelease.decide: its certificate, this
        host's resolver; it opens the address for that name) - else None. SEEN: how the name was released at the last
        look; decided anew only when that changed."""
        if kind != "connect" or not callable(getattr(self.network, "allows", None)):
            return None, seen
        try:
            address, port = str(ipaddress.ip_address(str(details.get("address")))), int(details.get("port"))
        except (ValueError, TypeError):
            return None, seen
        cut = getattr(self.network, "cut_refusal", lambda *_: None)(kind, details)
        if isinstance(cut, str) and cut:
            return None, seen
        if self.network.allows(address, port):
            return {"decision": "allow", "scope": "run", "reason": f"{RELEASED_REASON}: its address"}, seen
        host = question_name(details.get("host")) if isinstance(details.get("host"), str) else None
        if not host or self.names is None:
            return None, seen
        try:
            released = self.names.released(host, port)
        except Exception:  # noqa: BLE001 - not judged: still asked
            released = None
        if released is None or released == seen:
            return None, released
        verdict = self.names.decide({**details, "name": host})
        if verdict.get("pass") is True and verdict.get("proof") in BY_NAME_PROOFS:
            return {"decision": "allow", "scope": "once", "name": host, "proof": verdict["proof"],
                    "reason": f"{RELEASED_REASON}: {host} ({released})"}, released
        return None, released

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
                try:  # an "always" may wait for the certificate that proves the name: the others are not held up
                    threading.Thread(target=self._finish_late, args=(waiting, answer), name="approval-late-answer",
                                     daemon=True).start()
                except RuntimeError:
                    self._finish_late(waiting, answer)

    def released_late(self, waiting):
        """A question nobody answered in time (WAITING, kind connect) whose destination a release covers now: its
        address allowed meanwhile, or its claimed name released - closed as released (its .done), so that it is listed
        open no more; the request's next try passes by the release itself (a name: where it proves the name), else it
        asks anew. True if it was closed."""
        details = waiting.get("details") or {}
        try:
            address, port = str(ipaddress.ip_address(str(details.get("address")))), int(details.get("port"))
            host = question_name(details.get("host")) if isinstance(details.get("host"), str) else None
            how = "its address" if callable(getattr(self.network, "allows", None)) and \
                self.network.allows(address, port) else None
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
                                                  "reason": f"{RELEASED_REASON}: {how}", "released": True,
                                                  "late": True})
        return True

    def _finish_late(self, waiting, answer):
        with contextlib.suppress(OSError):
            self._finish(waiting["key"], waiting["kind"], waiting["details"], waiting, answer, late=True)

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
        with self.lock:
            if self.pending.get(waiting["slot"]) is waiting:
                self.pending.pop(waiting["slot"], None)
            if later:
                self.granted[waiting["slot"]] = {**answer, "question": waiting["id"]}
            elif named:
                pass  # the name is released for the run (pinned): its connections pass by name, other names are asked
            elif answer["scope"] in ("run", "always"):
                # The human's answer: asked once per run (a deny counts for the run unless "once").
                self.decided[key] = {**answer, "question": waiting["id"], "kind": kind,
                                     "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                     "details": self.shown_details(details)}
        proof = bool(remember) and remember.get("verified") == "on connection" and not late
        if proof:  # the proxy goes on first: the approved connection is what proves (or not) the name it sent
            self._release(waiting, answer)
            remember = self.await_proof(details, remember)
        elif remember and remember.get("verified") == "on connection":
            # Answered after the try had gone: no connection proves the name now, the address is remembered.
            remember = {"tcp": remember["tcp"], "why": "answered after its connection had failed: no certificate "
                                                       "proved the name"}
        self._write(f"{waiting['id']}.done", {**answer, "id": waiting["id"], **({"late": True} if late else {}),
                                              **({"remember": remember} if remember else {})})
        if not proof:
            self._release(waiting, answer)
        if callable(on_late):
            try:
                on_late(details, answer)
            except Exception as exc:  # noqa: BLE001 - the answer stands; the asker sees it at its next try
                print(f"agent-sandbox: a late answer to question {waiting['id']} was not applied: "
                      f"{printable_text(str(exc), 300)}", file=sys.stderr)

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
            found = re.fullmatch(r"\[?([0-9A-Fa-f:.]+)\]?:([0-9]{1,5})", str(key[1]))
            return bool(found) and self.network.allows(found[1], int(found[2]))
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
        was = {k: was.get(k) for k in ("decision", "scope", "reason")} if was else None
        notes = []
        if action in ("deny", "forget") and was and was.get("decision") == "allow" and was.get("scope") != "once":
            # The allow opened the firewall and the proxy's allow-list for the run (_apply), and the proxy asks only
            # about what they do not allow: taken back there too, or the destination stayed open.
            if kind == "connect":
                notes.append(connect_revoked_note(
                    self.network.change({"op": "revoke", "tcp": [[details["address"], int(details["port"])]]})))
            elif kind == "dns":
                notes.append("the name stays pinned and its addresses open: sandbox-ai net revoke RUN --allow-host "
                             "NAME takes them back")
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
        None otherwise."""
        address, port = str(details.get("address", "")), details.get("port")
        if port in self.name_ports and details.get("protocol") not in ("udp", "quic"):
            return None
        with contextlib.suppress(ValueError):
            address = str(ipaddress.ip_address(address))
        released = sorted(name for name, found in self.pinned().items() if address in found and
                          name not in ("localhost", "localhost.localdomain") and not name.endswith(".internal"))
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

    def await_proof(self, details, remember):
        """REMEMBER as the name once the approved connection proved it, else as the address (a certificate for
        another name, none in time, no connection)."""
        key, name = (str(details["address"]), int(details["port"])), remember["host"]
        deadline = self.clock() + self.verify_seconds
        with self.proved:
            while True:
                outcome = self.verified.get(key, {True: set(), False: set()})
                if name in outcome[True]:
                    return {"host": name, "verified": "certificate", "tcp": remember["tcp"]}
                if name in outcome[False] or self.clock() >= deadline:
                    return {"tcp": remember["tcp"], "why": "the server's certificate did not prove the name"
                            if name in outcome[False] else "no certificate proved the name in time"}
                self.proved.wait(self.poll)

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

    def reachable(self, name, address, proof):
        """(how, why): whether the proxy may send anything to ADDRESS for NAME - "resolver" (the host's resolver gives
        NAME this address now), "near" (certificate proof only: next to an address NAME is pinned to or resolves to,
        while fewer than BY_NAME_FAILURES certificates failed in this run) - else why not."""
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
        released = self.released(name, int(details["port"]))
        if released is None:
            return {"pass": False, "why": f"{name} is not released for this run"}
        address, port = str(ipaddress.ip_address(str(details["address"]))), int(details["port"])
        checked, why = self.reachable(name, address, proof)
        if why:
            return {"pass": False, "why": why}
        try:
            self.network.allow_by_name(address, port, name)
        except (ValueError, OSError, subprocess.CalledProcessError) as exc:
            return {"pass": False, "why": f"not opened: {printable_text(str(exc), 300)}"}
        return {"pass": True, "name": name, "proof": proof, "released": released, "checked": checked}

    def failed(self, details):
        """The proxy found the certificate of a connection that passed by name invalid for its name: closed again."""
        name = question_name(details.get("name"))
        if name:
            with self.lock:
                self.failures += 1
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
CANARY_INFLATE = 4 << 20     # bytes of a compressed request body searched per step (what one decompress call gives)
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
    them all), a deflate body as zlib or raw. Past CAP bytes in all: ValueError. A stream that is broken: zlib.error."""

    def __init__(self, name="gzip", step=CANARY_INFLATE, cap=CANARY_INFLATE_TOTAL):
        self.name, self.step, self.cap, self.total = name, step, cap, 0
        self.object, self.fresh = zlib.decompressobj(47), True

    def feed(self, payload):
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

    def scan(self, parts, headers, hit):
        """PARTS ((raw, payload) of a body) passed on unchanged, each searched first together with the end of the
        part before (a token across two parts is found too) and, for a gzip or deflate body, uncompressed. HIT
        is called with what was found before that part is passed on; it raises to stop the request there."""
        keep = max(self.longest - 1, 0)
        encoding, unreadable = packed_encoding(headers)
        inflate = Unpacker(encoding) if encoding else None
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


def canary_request(server, head, parts, headers, entry, record, origin=None):
    """PARTS of a request whose HEAD carried no token (else CanaryRefused), searched as they pass. ORIGIN (the server
    the proxy verified) counts as where the request goes only when its Host header names it too: a front end routes by
    the Host header, so a request at the provider's address that names another site behind it (domain fronting) is
    no part of the agent's conversation - a token in it is refused as anywhere else."""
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
    return forms.scan(parts, headers, lambda hit: canary_found(server, hit, "body", entry, record, origin)) \
        if forms else parts


def canary_unread(server, parts, headers, entry, origin=None):
    """PARTS of a request whose body is in a Content-Encoding the proxy cannot undo (packed_encoding: br, zstd, a stack
    of encodings), passed on unchanged - but while the run blocks canary tokens it is not sent at all (CanaryRefused):
    the server unpacks it, and nobody searched it (the user's security check 2026-12-13, P5: a token in a body sent as
    `Content-Encoding: br` passed the block). Never held on its way to the model provider (ORIGIN, as canary_found:
    the conversation is not blocked) and where the run reports canaries (canaries=report, the pentest presets; a run's
    on_send report): the record says it went unsearched ("canary_unread")."""
    _, _, _, models = canary_matchers(server)
    shown = printable_text(header(headers, "content-encoding") or "", 60)
    for raw, payload in parts:
        if payload and "canary_unread" not in entry:
            entry["canary_unread"] = shown
            block, notes = canary_decided(server, canary_host(origin, entry, entry))
            if notes.get("decided") and not block:
                entry["canary_unread_decided"] = notes["decided"]  # (passed unsearched: the pentest presets)
            if block and str(origin or "").lower() not in models:
                raise CanaryRefused({"canary": None, "encoding": shown, "where": "body", "unread": True, **notes})
        yield raw, payload


def canary_refusal(server, client, refused, entry):
    """Answer a request CanaryRefused stopped and log it."""
    unread = refused.hit.get("unread") is True
    reason = (f"its body is in a Content-Encoding the proxy cannot undo ({refused.hit.get('encoding')}), so it cannot be "
              "searched for the run's canary tokens, and this run blocks them: send it plain, as gzip or as deflate "
              "(the human: sandbox-ai approvals kinds RUN canaries=report passes it, reported)") if unread else \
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


# --- the publish check: what the agent publishes through an API, checked with the privacy rules ---------------------
#
# A push is the push check's. Everything else that publishes - an issue, a pull request, a comment or review, a
# release, a gist or snippet, a wiki page, a discussion, a commit status, a file written through the contents API, a
# package's upload with its README - goes as the body of a write (POST, PUT, PATCH) to a forge's or a registry's API.
# The proxy takes the texts out of such a body (publish_texts: JSON, GraphQL, forms, multipart, a crate's metadata;
# gzip and deflate undone, base64 file contents decoded) and asks the text checker - privacy.py serve, beside the push
# checker, the one process with the rules (yours included) - which of them a rule finds. A destination is checked as a
# push to it is (privacy.text_checked: public and custom hosts, not loopback, private networks or your own Git
# servers; every one with --privacy-check always); the run's model provider never (its requests are the agent's
# conversation).
#
# A blocking finding refuses the request: a 403 naming the rule's id, its reason and the line of the agent's own
# text, never the pattern; nothing of the request is sent. A warning on a publishing endpoint (PUBLISH_PATHS) is
# put to the human, whose question shows the matching line; with --ask off it is recorded, as a push's warnings are.
# Nothing is ever changed on the wire. What cannot be read (too large, an encoding the proxy does not undo) is
# refused on a publishing endpoint and recorded on any other write. Every finding is a record ("privacy" of the
# request's line in the connection log): host, kind, rule ids and severities, never the matched text.

PUBLISH_RULESET = "privacy-check"   # the "ruleset" of its questions and refusals
PUBLISH_LIMIT = RULE_BODY_LIMIT     # bytes of a body read before it is sent
PACKAGE_UPLOAD_LIMIT = 32 << 20     # the same for a package upload (an archive with its metadata and README)
PUBLISH_BINARY_START = 64 << 10    # what of a larger body is read to see that it is binary (publish_binary)
PUBLISH_SECONDS = AGENT_HELPERS.PUBLISH_SECONDS  # the text checker's answer, at most; else the request is refused
PUBLISH_TEXTS = 2000                # texts taken out of one body at most; a body with more is unreadable
PUBLISH_SHOWN = 8                   # findings a refusal and a question name (the rest are counted)
PUBLISH_BASE64 = LazyRegex(rb"\A[A-Za-z0-9+/=\r\n]{16,}\Z")
PUBLISH_ESCAPE = LazyRegex(r"\\u([0-9a-fA-F]{4})")
PUBLISH_WRITES = ("POST", "PUT", "PATCH", "DELETE")  # (a DELETE with a body: privacy_writes every only)
# Which writes warnings are asked about (--privacy-writes, defaults privacy_writes; the default first): every write the
# check covers (every), or only the publishing endpoints' (publish: 0.2.21's scope - other writes' warnings recorded,
# a DELETE not read). Blocking findings refuse in both.
PRIVACY_WRITES = ("every", "publish")
# What a write publishes, by its path (the normal path: decoded, dots resolved), first match wins. GitHub's REST API
# (also GitHub Enterprise's below /api/v3), GitLab's (/api/v4), Gitea's, Forgejo's and Codeberg's (/api/v1),
# Bitbucket's (/2.0), GraphQL (GitHub, GitLab), and the package registries' uploads.
_REPO = r"(?:/api/v3)?/repos/[^/]+/[^/]+|/repositories/[0-9]+"
_GITLAB = r"/api/v4/projects/[^/]+(?:/[^/]+)*?"
_GITEA = r"/api/v1/repos/[^/]+/[^/]+"
_BITBUCKET = r"/2\.0/repositories/[^/]+/[^/]+"
PUBLISH_PATHS = [(LazyRegex(pattern), kind) for pattern, kind in (
    (r"(?:/api/v3)?/graphql|/api/graphql", "GraphQL request"),
    (rf"(?:{_REPO}|{_GITEA})/(?:issues|pulls)/comments(?:/.*)?|(?:{_REPO}|{_GITEA})/(?:issues|pulls)/[^/]+/comments",
     "comment"),
    (rf"(?:{_REPO})/pulls/[^/]+/reviews(?:/.*)?|{_GITEA}/pulls/[^/]+/reviews(?:/.*)?", "review"),
    (rf"(?:{_REPO}|{_GITEA})/(?:commits/[^/]+/comments|comments/[^/]+)", "commit comment"),
    (rf"(?:{_REPO}|{_GITEA})/issues(?:/[^/]+)?", "issue"),
    (rf"(?:{_REPO}|{_GITEA})/pulls(?:/[^/]+)?", "pull request"),
    (rf"(?:{_REPO}|{_GITEA})/releases(?:/.*)?", "release"),
    (rf"(?:{_REPO}|{_GITEA})/contents/.+", "file"),
    (rf"(?:{_REPO})/git/(?:blobs|trees|commits|tags)", "Git object"),
    (rf"(?:{_REPO}|{_GITEA})/statuses/[^/]+", "commit status"),
    (rf"(?:{_REPO})/check-runs(?:/.*)?", "check run"),
    (rf"(?:{_REPO})/discussions(?:/.*)?", "discussion"),
    (rf"(?:{_REPO})/(?:milestones|labels)(?:/.*)?|{_GITEA}/(?:milestones|labels)(?:/.*)?", "label or milestone"),
    (rf"{_GITEA}/wiki(?:/.*)?|(?:{_REPO})/pages(?:/.*)?", "wiki page"),
    (r"(?:/api/v3)?/gists(?:/.*)?", "gist"),
    (rf"{_GITLAB}/(?:issues|merge_requests|epics)/[^/]+/(?:notes|discussions)(?:/.*)?", "comment"),
    (rf"{_GITLAB}/issues(?:/[^/]+)?", "issue"), (rf"{_GITLAB}/merge_requests(?:/[^/]+)?", "merge request"),
    (rf"{_GITLAB}/releases(?:/.*)?", "release"), (rf"{_GITLAB}/repository/files/.+", "file"),
    (rf"{_GITLAB}/repository/commits(?:/.*)?", "commit"), (rf"{_GITLAB}/wikis(?:/.*)?", "wiki page"),
    (rf"{_GITLAB}/snippets(?:/.*)?|/api/v4/snippets(?:/.*)?", "snippet"),
    (rf"{_GITLAB}/(?:packages|uploads)(?:/.*)?", "package"),
    (rf"{_GITLAB}/statuses/[^/]+", "commit status"),
    (rf"{_BITBUCKET}/issues(?:/[^/]+)?(?:/comments(?:/.*)?)?", "issue"),
    (rf"{_BITBUCKET}/pullrequests(?:/.*)?", "pull request"), (rf"{_BITBUCKET}/src(?:/.*)?", "file"),
    (rf"{_BITBUCKET}/downloads(?:/.*)?", "release"), (r"/2\.0/snippets(?:/.*)?", "snippet"),
    (r"(?:/api/v3)?/user/repos|(?:/api/v3)?/orgs/[^/]+/repos|/api/v1/user/repos|/api/v4/projects", "repository"),
    (r"/api/v1/crates/new", "package"), (r"/legacy", "package"),
)]
# Package uploads by host (their paths are general: an npm publish is a PUT of the package's name).
PUBLISH_HOSTS = {"registry.npmjs.org": "package", "uploads.github.com": "release"}


class PublishRefused(Exception):
    """A request the publish check refuses: nothing of it reaches the server."""

    def __init__(self, reason, record=None):
        super().__init__(reason)
        self.reason, self.record = reason, record or {}


def publish_kind(host, method, path):
    """What the write METHOD PATH to HOST publishes ("issue", "comment", "package" ...) and whether it is a publishing
    endpoint (True: unreadable bodies are refused), or ("write", False) for any other write. A DELETE is a "write"."""
    if str(method).upper() not in PUBLISH_WRITES:
        return None, False
    if str(method).upper() == "DELETE":
        return "write", False
    host = str(host or "").lower().rstrip(".")
    if host in PUBLISH_HOSTS:
        return PUBLISH_HOSTS[host], True
    path = path or "/"
    for pattern, kind in PUBLISH_PATHS:
        if pattern.fullmatch(path.rstrip("/") or "/"):
            if kind == "package" and path.rstrip("/") == "/legacy" and not host.endswith("pypi.org"):
                continue
            return kind, True
    return "write", False


def publish_header(headers, name):
    """The value of header NAME as the publish check reads it: its one value, or None. A header named twice with
    different values is ValueError: servers read the first (Go, Node) or the last or both, so that what the check reads
    is no longer what arrives (a JSON type first and octet-stream last: "binary" here, JSON there)."""
    values = {value.strip().lower() for key, value in headers if key.lower() == name}
    if len(values) > 1:
        raise ValueError(f"its request names {name} twice")
    return header(headers, name)


def publish_decoded(data, headers):
    """DATA (a body as sent) with its Content-Encoding undone (gzip, deflate); ValueError naming one that is not."""
    encoding = (publish_header(headers, "content-encoding") or "identity").strip().lower()
    if encoding in ("", "identity"):
        return data
    if encoding in ("gzip", "x-gzip", "deflate"):
        inflate = zlib.decompressobj(47)
        try:
            plain = inflate.decompress(data, PACKAGE_UPLOAD_LIMIT + 1)
        except zlib.error as exc:
            raise ValueError(f"its {encoding} body does not unpack ({exc})") from None
        if len(plain) > PACKAGE_UPLOAD_LIMIT or inflate.unconsumed_tail:
            raise ValueError(f"its {encoding} body unpacks to more than {PACKAGE_UPLOAD_LIMIT >> 20} MiB")
        return plain
    raise ValueError(f"its body is {printable_text(encoding, 40)}-encoded, which the proxy does not undo")


def publish_text_of(data):
    """DATA (bytes) as text, or None when it is binary (a NUL in its start, or not UTF-8 mostly)."""
    if b"\0" in data[:8192]:
        return None
    text = data.decode("utf-8", "replace")
    return None if text.count("�") > max(8, len(text) // 50) else text


def publish_text_type(content_type, kind=None):
    """True when CONTENT_TYPE (a Content-Type value) names text a server reads: text/*, JSON, multipart, XML (its own
    type or a +xml one) and forms - except a form label on a release asset (KIND "release"), whose endpoint stores
    the bytes as they are (`curl --data-binary @FILE` labels every body a form). A type that only has "xml" or "form"
    in its name (application/vnd.openxmlformats-..., an Office file: a zip) is no text type."""
    base = str(content_type or "").split(";")[0].strip().lower()
    if not base:
        return False
    if base.startswith(("text/", "multipart/")) or "json" in base or base.endswith(("/xml", "+xml")):
        return True
    return base == "application/x-www-form-urlencoded" and kind != "release"


def publish_asset(kind, path):
    """KIND ("release") when the write PATH is a release asset's upload (.../assets, Bitbucket's .../downloads), where a
    form label means nothing (publish_text_type): the same kind's other writes (a release's own JSON, edited through
    the API) are read as the forms and JSON they are. None otherwise."""
    segments = str(path or "").split("?")[0].rstrip("/").split("/")
    return "release" if kind == "release" and segments[-1] in ("assets", "downloads") else None


def publish_binary(data, headers, path="/", kind=None):
    """True for a body (DATA, what was read of it, as sent) that is binary - a release asset, an archive: no text at any
    size, as a smaller one is not (publish_texts' SKIPPED): its start is binary and so is the whole of what was read
    (a junk start before a large text is no binary). Never for an encoded body, a type that holds text
    (publish_text_type: JSON, a form - but on a release asset, KIND -, multipart, text, XML) or a crate (PATH: cargo's
    upload starts with a length, its metadata is text the rules read): those are read or refused."""
    try:
        encoding = (publish_header(headers, "content-encoding") or "identity").strip().lower()
        content_type = publish_header(headers, "content-type")
    except ValueError:
        return False  # (a header named twice: read as text, or refused - never passed as binary)
    if encoding not in ("", "identity") or publish_text_type(content_type, publish_asset(kind, path)) \
            or str(path or "").rstrip("/").endswith("/api/v1/crates/new"):
        return False
    return publish_text_of(data[:PUBLISH_BINARY_START]) is None and publish_text_of(data) is None


def publish_texts(data, headers, path="/", skipped=None, kind=None):
    """[{"label", "path", "text"}]: the texts the body DATA (as sent, HEADERS its own) publishes, each named by where
    it is (a JSON field's path, a form field's or a multipart part's name), with base64 strings that hold text decoded
    and JSON escapes undone (json.loads; \\uXXXX inside a GraphQL query too). PATH: the request's normal path (a
    contents API names the file: its allow rules' path_glob). ValueError for a body that cannot be read. SKIPPED (a
    list): gets what was not read because it is no text (a binary body). KIND: what the write publishes (publish_kind)."""
    body = publish_decoded(data, headers)
    content_type = (publish_header(headers, "content-type") or "").lower()
    file_path = ""
    found = re.search(r"/contents/(.+)$|/repository/files/(.+?)(?:/raw)?$", path or "")
    if found:
        file_path = urllib.parse.unquote(found.group(1) or found.group(2) or "")
    pieces = []

    def add(label, text, where=file_path):
        if len(pieces) >= PUBLISH_TEXTS:
            raise ValueError(f"its body holds more than {PUBLISH_TEXTS} texts")
        pieces.append({"label": label[:200], "path": where, "text": text})
        if "\\u" in text:
            pieces.append({"label": label[:200], "path": where, "text": PUBLISH_ESCAPE.sub(
                lambda m: chr(int(m.group(1), 16)), text)})
        raw = text.encode("utf-8", "replace")
        if len(raw) >= 16 and PUBLISH_BASE64.match(raw.strip()):
            with contextlib.suppress(binascii.Error, ValueError):
                plain = base64.b64decode(b"".join(raw.split()), validate=True)
                decoded = publish_text_of(plain)
                if decoded is not None and decoded.strip():
                    pieces.append({"label": f"{label[:180]} (base64)", "path": where, "text": decoded})

    def walk(value, label, depth=0):
        if depth > 64:
            raise ValueError("its JSON is nested deeper than 64")
        if isinstance(value, str):
            add(label or "body", value)
        elif isinstance(value, dict):
            for key, item in value.items():
                name = f"{label}.{key}" if label else str(key)
                if isinstance(key, str) and key.strip():
                    add(f"{name} (name)", key) if len(key) > 2 and not key.isidentifier() else None
                walk(item, name, depth + 1)
        elif isinstance(value, list):
            for index, item in enumerate(value):
                walk(item, f"{label}[{index}]", depth + 1)

    if "json" in content_type or (not content_type and body[:1] in (b"{", b"[")):
        try:
            document = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError) as exc:
            raise ValueError(f"its JSON body does not read ({type(exc).__name__})") from None
        walk(document, "")
    elif content_type.startswith("application/x-www-form-urlencoded") and \
            not (publish_asset(kind, path) and publish_text_of(body) is None):  # (a binary asset's form label: publish_text_type)
        text = publish_text_of(body)
        if text is None:
            raise ValueError("its form body is not text")
        for key, value in urllib.parse.parse_qsl(text, keep_blank_values=True):
            add(key or "field", value)
    elif content_type.startswith("multipart/"):
        boundary = re.search(r'boundary="?([^";]+)"?', header(headers, "content-type") or "")
        if not boundary:
            raise ValueError("its multipart body names no boundary")
        for part in body.split(b"--" + boundary.group(1).encode("latin-1"))[1:]:
            if part.startswith(b"--"):
                break
            head, _, content = part.lstrip(b"\r\n").partition(b"\r\n\r\n")
            content = content[:-2] if content.endswith(b"\r\n") else content
            name = re.search(rb'name="([^"]*)"', head)
            label = name.group(1).decode("utf-8", "replace") if name else "part"
            text = publish_text_of(content)
            if text is not None:
                add(label, text)
            elif re.search(rb"(?i)content-type:\s*application/json", head):
                raise ValueError(f"its multipart part {label} is not text")
            # (a binary part: an archive or a picture; nothing in it is read)
    elif content_type in ("application/octet-stream", "") and path.rstrip("/").endswith("/api/v1/crates/new") \
            and len(body) >= 4:
        # cargo publish: a little-endian length, the metadata (JSON: description, readme ...), then the .crate
        size = int.from_bytes(body[:4], "little")
        if size > len(body) - 4:
            raise ValueError("its crate metadata is cut off")
        try:
            walk(json.loads(body[4:4 + size].decode("utf-8")), "metadata")
        except (ValueError, UnicodeDecodeError, RecursionError):
            raise ValueError("its crate metadata does not read") from None
    else:
        text = publish_text_of(body)
        if text is not None:
            add("body", text)
        elif skipped is not None:
            skipped.append(f"its body is not text ({len(body)} bytes)")
    return pieces


def publish_label(finding):
    """Where a finding is, in the agent's own text: "line 3 of body", "line 1 of title"."""
    return f"line {int(finding.get('line') or 0)} of {printable_text(finding.get('label') or 'the text', 200)}"


def publish_lines(findings):
    """The findings as the agent is told them: where, rule id, severity and reason - never the line itself."""
    lines = [f"  {publish_label(f)}: [{printable_text(f.get('id'), 120)}] {printable_text(f.get('severity'), 10)}: "
             f"{printable_text(f.get('reason'), 300)}" for f in findings[:PUBLISH_SHOWN]]
    return lines + ([f"  ... and {len(findings) - PUBLISH_SHOWN} more"] if len(findings) > PUBLISH_SHOWN else [])


def publish_reason(kind, host, findings, blocking):
    """The refusal or the question's reason, as the agent may read it."""
    article = "an" if str(kind)[:1] in "aeiouAEIOU" else "a"
    head = (f"privacy: this {kind} to {host} was not sent: it holds what must stay private:" if blocking else
            f"privacy: this {kind} to {host} holds what may be private:")
    return "\n".join([head, *publish_lines(findings)]) + (
        "\nChange the text itself (not its encoding, nor sent another way: every try is logged) and send it again; "
        "sandbox-ai-privacy-check FILE checks a text first." if blocking else "")


def publish_record(host, kind, decision, findings, **more):
    """The request's "privacy" record: never the matched text."""
    return {"host": host, "kind": kind, "decision": decision,
            "findings": [{"where": publish_label(f), "id": printable_text(f.get("id"), 120),
                          "severity": f.get("severity")} for f in findings[:PUBLISH_SHOWN]],
            **({"more": len(findings) - PUBLISH_SHOWN} if len(findings) > PUBLISH_SHOWN else {}), **more}


def checker_ended(process, wait=0):
    """The refusal once PROCESS - the privacy check (privacy.py serve) - has ended (waiting up to WAIT s for it to
    end), None while it runs. The proxy cannot start it again (it has no privileges left), so from then on every push
    and checked write of the run is refused: said as such, with the way back, never as "Broken pipe"."""
    code = process.poll()
    if code is None and wait:
        with contextlib.suppress(subprocess.TimeoutExpired):
            code = process.wait(wait)
    if code is None:
        return None
    how = f"exit {code}"
    if code < 0:
        try:
            how = signal.Signals(-code).name
        except ValueError:
            how = f"signal {-code}"
    return (f"the privacy check has ended ({how}; usually when the sandbox's memory ran full) and cannot start again "
            "within this run, so every push and checked write is refused until the sandbox starts again: "
            "sandbox-ai resume RUN --restart (RUN: this sandbox's name; the conversation is kept)")


class TextChecker:
    """The pipe to the text checker (privacy.py serve, its own process with the rules): one request at a time, an
    answer within PUBLISH_SECONDS or a refusal; a late answer is read and dropped before the next request, as the push
    checker's (ProxyServer.ask_checker)."""

    def __init__(self, process, seconds=PUBLISH_SECONDS):
        self.process, self.seconds = process, seconds
        self.lock, self.buffer, self.owed, self.hosts = threading.Lock(), b"", 0, {}

    def line(self, deadline):
        fd = self.process.stdout.fileno()
        while b"\n" not in self.buffer:
            if not wait_ready([fd], (), max(0.0, deadline - time.monotonic()))[0]:
                return None
            chunk = os.read(fd, 65536)
            if not chunk:
                line, self.buffer = self.buffer, b""
                return line
            self.buffer += chunk
        line, _, self.buffer = self.buffer.partition(b"\n")
        return line

    def ask(self, request):
        """The checker's answer to REQUEST; ValueError when there is none (busy, too slow, gone)."""
        with self.lock:
            while self.owed:
                if self.line(time.monotonic()) is None:
                    raise ValueError("the privacy check is still busy with an earlier text that took too long")
                self.owed -= 1
            ended = checker_ended(self.process)
            if ended:
                raise ValueError(ended)
            try:
                self.process.stdin.write((json.dumps(request) + "\n").encode())
                self.process.stdin.flush()
            except (OSError, ValueError) as exc:
                raise ValueError(checker_ended(self.process, wait=2)
                                 or f"the privacy check is not available ({exc})") from None
            line = self.line(time.monotonic() + self.seconds)
            if line is None:
                self.owed += 1
                raise ValueError(f"the privacy check did not answer within {self.seconds} s")
            if not line:
                raise ValueError(checker_ended(self.process, wait=2) or "the privacy check ended without an answer")
        try:
            answer = json.loads(line or b"null")
        except (ValueError, RecursionError):
            answer = None
        if not isinstance(answer, dict) or answer.get("error") or not isinstance(answer.get("findings"), list):
            raise ValueError("the privacy check failed" + (f": {answer['error']}" if isinstance(answer, dict)
                                                          and answer.get("error") else ""))
        return answer

    def checked(self, host):
        """A write to HOST is checked (as a push to it would be); asked once per host."""
        if host not in self.hosts:
            self.hosts[host] = bool(self.ask({"host": host}).get("checked"))
        return self.hosts[host]


# "Allow always" of a privacy warning (approvals.py: approved.json "privacy_warnings", per project): this rule's id to
# this host - never the whole rule set, never every host. A rule id that is no plain name is allowed at most for the run.
PRIVACY_ENTRY = LazyRegex(r"privacy:([A-Za-z0-9][A-Za-z0-9_.:/+-]{0,119})@([a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?)")
PRIVACY_ALWAYS_REASON = "allowed always for this project (sandbox-ai approvals remembered; forget takes it back)"


def privacy_entry(rule, host):
    """The entry "Allow always" remembers for warnings of RULE (an id) to HOST, or None when it cannot be named."""
    entry = f"privacy:{rule}@{str(host or '').lower().rstrip('.')}"
    return entry if PRIVACY_ENTRY.fullmatch(entry) else None


# "Allow always" of a push with privacy warnings (approvals.py: approved.json "push_warnings", per project): the
# REPOSITORY pushed to (its normalized URL) and the id of each warning's rule - never the whole rule set, never every
# repository of a host. "push:RULE@SCHEME://HOST[:PORT]/PATH": the host in lower case, the default port left out, no
# login, no trailing slash or .git, and a path of plain segments only (a URL that cannot be named so is allowed at
# most for the run). A push with a warning of another rule, or to another repository, is asked about again.
PUSH_ENTRY = LazyRegex(r"push:([A-Za-z0-9][A-Za-z0-9_.:/+-]{0,119})@((?:https?|ssh|git)://"
                       r"(?:[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?|\[[0-9a-f:.]{2,45}\])(?::[0-9]{1,5})?"
                       r"(?:/(?!\.{1,2}(?:/|\Z))[A-Za-z0-9._~%+-]{1,200}){1,16})")
PUSH_ALWAYS_REASON = "allowed always for this repository and these warnings (sandbox-ai approvals remembered; forget " \
                     "takes it back)"
PUSH_DEFAULT_PORTS = {"http": 80, "https": 443}
PUSH_REMEMBERED = 256  # entries a run adds from answers while it runs (the project's own are loaded at its start)


def push_repository(url):
    """The normalized URL of the repository a push goes to - scheme://host[:port]/path: the scheme and the host in
    lower case (a final dot dropped), the port left out where it is the scheme's own, no login (user and password are
    no part of where the push goes), no trailing slash and no .git - or None where the URL cannot be named exactly:
    no host, a query or fragment, an empty, "." or ".." path segment, a space, control or non-ASCII character, a
    backslash (a parser that reads it as a slash names another host than this one does), a scheme other than http,
    https, ssh and git. The path keeps its case: another case is another repository (asked again, never allowed by
    mistake)."""
    if not isinstance(url, str) or not url.isascii() or re.search(r"[\s\\\x00-\x1f\x7f]", url) or "?" in url or "#" in url:
        return None
    try:
        parts = urllib.parse.urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https", "ssh", "git") or not host:
        return None
    host = host.rstrip(".")
    if ":" in host:
        host = f"[{host}]"
    path = parts.path.rstrip("/")
    path = path[:-4] if path.endswith(".git") else path
    if not path.startswith("/") or any(segment in ("", ".", "..") for segment in path[1:].split("/")):
        return None
    named = f"{scheme}://{host}" + (f":{port}" if port is not None and port != PUSH_DEFAULT_PORTS.get(scheme) else "") + path
    return named if PUSH_ENTRY.fullmatch(f"push:x@{named}") else None


def push_entry(rule, url):
    """The entry "Allow always" remembers for warnings of RULE (an id) of a push to URL, or None when it cannot be
    named (a rule that is no plain name, a URL push_repository does not name)."""
    repository = push_repository(url)
    entry = f"push:{rule}@{repository}" if isinstance(rule, str) and repository else None
    return entry if entry and PUSH_ENTRY.fullmatch(entry) else None


def push_details(repository, verdict, rememberable=True):
    """The "push" part of the question about a push with warnings: {"repository": its normalized URL, "ids": the ids
    of the rules whose warnings the check found, "remember": what "Allow always" remembers - one push_entry per rule}.
    Without "remember" where "always" cannot name it exactly: the checker did not say which rules (an older one), a
    rule or the URL that is no plain name, or the push carries a canary token the run allows (--canary-block off: that
    is never a standing approval) or the agent's Host header names another site than the server the push goes to
    (REMEMBERABLE False: a server that routes by it may take the push for that one - review 2026-12-02 r1-2). {} when
    the check named no rule."""
    rules = verdict.get("rules")
    ids = sorted({printable_text(rule, 120) for rule in rules if isinstance(rule, str) and rule}) \
        if isinstance(rules, list) else []
    if not ids:
        return {}
    remember = [push_entry(rule, repository) for rule in ids]
    return {"push": {"repository": printable_text(push_repository(repository) or "", 2000), "ids": ids,
                     **({"remember": remember} if all(remember) and not verdict.get("canary") and rememberable
                        else {})}}


def publish_request(server, target, headers, parts, entry, record, origin, method, authority, path, url,
                    provider=False, named=None):
    """PARTS of the write ENTRY records on its way to ORIGIN, under the publish check: unchanged, or PublishRefused.
    NAMED: the connection's own name where ORIGIN is not it (ProxyServer.proven_origin: a name nobody proved is judged by
    its address) - what the Host header is compared with.
    The body is read (up to PUBLISH_LIMIT, a package upload's up to PACKAGE_UPLOAD_LIMIT) before anything goes on.
    privacy_writes (proxy.json): every (the default) asks about warnings on every write; publish only on publishing
    endpoints (and leaves a DELETE unread), as 0.2.21. While the run's writes are paused (PrivacyThrottle) each one
    the check covers is refused unread."""
    checker = getattr(server, "text_checker", None)
    if checker is None or provider or "push" in entry or str(method).upper() not in PUBLISH_WRITES:
        return parts
    every = (getattr(server, "config", None) or {}).get("privacy_writes", PRIVACY_WRITES[0]) != "publish"
    if str(method).upper() == "DELETE" and not every:
        return parts
    host = secret_host(origin)
    kind, strict = publish_kind(host, method, path)
    if kind is None:
        return parts
    try:
        if not checker.checked(host):
            return parts
    except ValueError as exc:
        raise PublishRefused(f"privacy: this {kind} to {host} cannot be checked ({exc}), so it is refused",
                             publish_record(host, kind, "deny", [], error=str(exc)[:300])) from None
    throttle = privacy_throttle(server)
    paused = throttle.paused()
    if paused:
        entry.update(decision="deny", rule="paused", ruleset=PUBLISH_RULESET)
        raise PublishRefused(throttle.refusal(kind, host, paused),
                             publish_record(host, kind, "paused", [], paused_until=utc_stamp(paused)))
    limit = PACKAGE_UPLOAD_LIMIT if kind in ("package", "release") else PUBLISH_LIMIT
    early, data, size = [], [], 0
    parts = iter(parts)
    for raw, payload in parts:
        early.append((raw, payload))
        data.append(payload)
        size += len(payload)
        if size > limit:
            break
    rest = itertools.chain(early, parts)
    if not size:
        return rest  # (no body: nothing it publishes)
    why = f"its body is larger than {limit >> 20} MiB" if size > limit else None
    if why and publish_binary(b"".join(data), headers, path, kind):
        # binary from its start (an AppImage, a disk image): no text the rules read at any size, as a smaller one
        entry["privacy"] = publish_record(host, kind, "allow", [], unchecked=f"its body is not text (more than "
                                          f"{limit >> 20} MiB)", binary=True)
        return rest
    pieces, skipped = [], []
    if why is None:
        try:
            pieces = publish_texts(b"".join(data), headers, path, skipped, kind)
        except ValueError as exc:
            why = str(exc)
    if why:
        if strict:
            raise PublishRefused(f"privacy: this {kind} to {host} cannot be checked ({why}), so it is refused; send "
                                 "it in a form the proxy reads, or ask the user to publish it",
                                 publish_record(host, kind, "deny", [], unchecked=why))
        entry["privacy"] = publish_record(host, kind, "allow", [], unchecked=why)
        return rest
    if not pieces:
        if skipped:  # a binary body (an image, an archive): no text the rules read, never passed unsaid
            entry["privacy"] = publish_record(host, kind, "allow", [], unchecked=skipped[0], binary=True)
        return rest
    try:
        answer = checker.ask({"host": host, "texts": pieces})
    except ValueError as exc:
        raise PublishRefused(f"privacy: this {kind} to {host} cannot be checked ({exc}), so it is refused",
                             publish_record(host, kind, "deny", [], error=str(exc)[:300])) from None
    findings = [f for f in answer["findings"] if isinstance(f, dict)]
    if not findings:
        return rest
    blocking = [f for f in findings if f.get("severity") == "block"]
    rule = ",".join(sorted({str(f.get("id")) for f in (blocking or findings)}))[:200]
    entry.update(rule=rule, ruleset=PUBLISH_RULESET)
    if blocking:
        entry["decision"] = "deny"
        until, during = throttle.counted(host, kind)
        if during:  # (checked while the pause began: refused as a paused one, naming no rule; the log keeps the ids)
            raise PublishRefused(throttle.refusal(kind, host, during),
                                 publish_record(host, kind, "paused", findings, paused_until=utc_stamp(during)))
        reason = publish_reason(kind, host, blocking, True)
        if until:
            reason += "\n" + throttle.pause_said(until)
        raise PublishRefused(reason, publish_record(host, kind, "deny", findings,
                                                    **({"paused_until": utc_stamp(until)} if until else {})))
    reason = publish_reason(kind, host, findings, False)
    key, setting = server.decision_scope("pushes", host, host_claimed(headers, named or origin)) if strict or every \
        else ("pushes", "ask")
    if setting != "ask":
        # The run decides every warning on a write it asks about (--decide pushes, pushes@HOST for its host): no
        # question; recorded.
        entry["approval"] = decide_answer([(key, setting)])
        if setting == "deny":
            entry["decision"] = "deny"
            raise PublishRefused(f"{reason}; refused without a question ({decide_text(key, 'deny')})",
                                 publish_record(host, kind, "deny", findings))
        entry["privacy"] = publish_record(host, kind, "ask", findings, approved=True, decided=f"{key}=allow")
        return rest
    if not (strict or every) or server.asker is None:
        entry["privacy"] = publish_record(host, kind, "report", findings)
        return rest
    entry["decision"] = "ask"
    ids = sorted({str(f.get("id")) for f in findings})
    remember = [privacy_entry(rule_id, host) for rule_id in ids]
    answer = server.http_ask(
        {"rule": rule, "ruleset": PUBLISH_RULESET, "reason": reason}, method, url, authority, path or "/", None,
        server.asked_by(record), exact=[target, header(headers, "host"), [p.get("text") for p in pieces]],
        more={"category": "pushes", "privacy": {"host": host, "kind": kind, "found": [
            {"where": publish_label(f), "id": printable_text(f.get("id"), 120), "severity": f.get("severity"),
             "reason": printable_text(f.get("reason"), 300), "line": str(f.get("shown") or "")[:200]}
            for f in findings[:PUBLISH_SHOWN]], "ids": ids, **({"remember": remember} if all(remember) else {})}})
    entry["approval"] = approval_record(answer)
    if answer.get("decision") != "allow":
        raise PublishRefused(not_approved(answer, reason), publish_record(host, kind, "ask", findings))
    entry["privacy"] = publish_record(host, kind, "ask", findings, approved=True,
                                      **({"remembered": True} if answer.get("reason") == PRIVACY_ALWAYS_REASON
                                         else {}))
    return rest


def utc_stamp(seconds):
    """SECONDS (since the epoch) as the logs write a time: 2026-11-27T10:15:00Z."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


# --- the throttle: refused writes pause the run's checked writes ---------------------------------------------------
#
# Each refusal names the rule's id, its reason and the line: an agent that tries variants of a text one after another
# would learn what a rule looks for. So PRIVACY_THROTTLE[0] writes or pushes refused for blocking findings (any rule
# set's: built-in, derived, the human's own - one count) within PRIVACY_THROTTLE[1] seconds pause every write and push
# the check covers for PRIVACY_PAUSE seconds: refused unread, with a text that says until when (and nothing about any
# rule; a push gets it as git's error text, push_rejection), the agent's pre-check refused too. The pause is a record of the
# connection log once ("privacy-pause": the launcher's safeguards notify the human, the app and the web show it); the
# human lifts it early (sandbox-ai net resume-writes RUN: the supervisor writes PRIVACY_RESUME_FILE, which the proxy
# reads). A human's "no" to a warning and the pre-check's findings do not count: neither is the agent trying its luck
# against the rules (the pre-check has its own limits, PRECHECK_RATE).
PRIVACY_THROTTLE = (3, 300)    # refused writes and pushes, seconds
PRIVACY_PAUSE = 900            # seconds the checked writes stay refused
PRIVACY_RESUME_FILE = "privacy-resume.json"  # in PROXY_RUN: written by the supervisor (net resume-writes)
PRIVACY_PAUSE_FILE = "privacy-pause.json"    # in PROXY_RUN: written by the proxy, read by the supervisor (net show)
SSH_THROTTLE = (3, 600)        # refused calls of an SSH key's tools, seconds (docs/design/ssh-keys.md)
SSH_PAUSE = 900                # seconds the key's tools stay paused after that


class PrivacyThrottle:
    """One run's refused writes (the proxy's), and its pause. The counting - so many refusals within so many seconds
    pause everything the throttle guards, a pause the human can lift, an event when it begins and one when it ends - is
    the code of SshThrottle too (the refused calls of an SSH key: a class of its own, below): its pause, events and files
    are class attributes."""
    PAUSE = PRIVACY_PAUSE
    PAUSE_EVENT, RESUME_EVENT = "privacy-pause", "privacy-resume"
    PAUSE_FILE, RESUME_FILE = PRIVACY_PAUSE_FILE, PRIVACY_RESUME_FILE

    def __init__(self, server, clock=time.time, run_dir=None, limit=PRIVACY_THROTTLE):
        self.server, self.clock, self.limit = server, clock, limit
        self.run_dir = Path(run_dir) if run_dir is not None else None
        self.lock, self.times, self.until, self.since, self.pauses, self.resume_seen = \
            threading.Lock(), collections.deque(), None, None, 0, None

    def resumed(self):
        """When the human last lifted a pause (PRIVACY_RESUME_FILE's "time"), or None."""
        if self.run_dir is None:
            return None
        path = self.run_dir / self.RESUME_FILE
        try:
            mtime = path.stat().st_mtime_ns
            if self.resume_seen is None or self.resume_seen[0] != mtime:
                value = json.loads(path.read_bytes()[:4096]).get("time")
                self.resume_seen = (mtime, float(value) if isinstance(value, (int, float)) else None)
        except (OSError, ValueError, AttributeError, RecursionError):
            return None
        return self.resume_seen[1]

    def paused(self):
        """The end of the run's pause (seconds since the epoch) while it lasts, else None."""
        with self.lock:
            if self.until is None:
                return None
            now, lifted = self.clock(), self.resumed()
            if now < self.until and not (lifted is not None and lifted >= self.since):
                return self.until
            by = "the human (sandbox-ai net resume-writes)" if now < self.until else "its end"
            self.until, self.since = None, None
            self.times.clear()
        self.server.log({"event": self.RESUME_EVENT, "by": by})
        self.write_state(None)
        return None

    def refused(self, host, kind):
        """A write to HOST was refused for blocking findings: counted; the end of the pause it starts, or None."""
        return self.counted(host, kind)[0]

    def counted(self, host, kind):
        """A write or push to HOST was refused for blocking findings: (the end of the pause it starts or None, the end
        of the pause that was on already when it was refused or None). Writes sent at once all pass paused() before the
        text checker (one at a time) answers the first: one refused while a pause is on must be refused as a paused one
        is, naming no rule - else the agent learns a rule per write it sends at once (review 24h 1)."""
        self.paused()  # (a pause that ended or was lifted is over first)
        with self.lock:
            now = self.clock()
            if self.until is not None and now < self.until:
                return None, self.until
            while self.times and now - self.times[0] >= self.limit[1]:
                self.times.popleft()
            self.times.append(now)
            if self.until is not None or len(self.times) < self.limit[0]:
                return None, None
            self.until, self.since, self.pauses = now + self.PAUSE, now, self.pauses + 1
            until, count = self.until, len(self.times)
        self.server.log({"event": self.PAUSE_EVENT, "until": utc_stamp(until), "refused": count,
                         "window": self.limit[1], "seconds": self.PAUSE, "pauses": self.pauses,
                         "host": printable_text(host, 200), "kind": printable_text(kind, 40)})
        self.write_state(until)
        return until, None

    def write_state(self, until):
        if self.run_dir is None:
            return
        with contextlib.suppress(OSError):
            write_new(self.run_dir / self.PAUSE_FILE, json.dumps(
                {"paused": until is not None, **({"until": utc_stamp(until)} if until else {}),
                 "pauses": self.pauses}), 0o644)

    @staticmethod
    def pause_said(until):
        return (f"Writes are paused until {utc_stamp(until)}: {PRIVACY_THROTTLE[0]} writes or pushes were refused by "
                f"the privacy check within {PRIVACY_THROTTLE[1] // 60} minutes. Every write and push it covers is "
                "refused until then, unread; the user can lift it (sandbox-ai net resume-writes).")

    def refusal(self, kind, host, until):
        """The text of a write refused during the pause: until when and why, nothing about any rule."""
        return (f"privacy: this {kind} to {host} was not sent and not checked: the run's writes are paused until "
                f"{utc_stamp(until)} ({PRIVACY_THROTTLE[0]} writes or pushes were refused by the privacy check within "
                f"{PRIVACY_THROTTLE[1] // 60} minutes). Do not try variants of the text; change what the refusals "
                "named, wait, or ask the user to lift the pause (sandbox-ai net resume-writes).")


class McpCallLog:
    """What a throttle writes its events to (server.log): the call log of an MCP gateway."""

    def __init__(self, gateway):
        self.gateway = gateway

    def log(self, record):
        self.gateway.emit("sandbox-ai-mcp-call", record)


class SshThrottle(PrivacyThrottle):
    """The refused calls of one SSH key's MCP server (sandbox-ai ssh-keys; docs/design/ssh-keys.md) counted as the privacy
    check's refused writes are: SSH_THROTTLE[0] refusals within SSH_THROTTLE[1] seconds are a circumvention attempt - an
    event "ssh-circumvention" in the server's call log (the safeguards tell the human; sandbox-ai ssh-keys log --refused)
    - and every call of the key's tools is refused for SSH_PAUSE seconds. The agent is told that, never which rule it met."""
    PAUSE = SSH_PAUSE
    PAUSE_EVENT, RESUME_EVENT = "ssh-circumvention", "ssh-resume"
    PAUSE_FILE, RESUME_FILE = "ssh-pause.json", "ssh-resume.json"

    def __init__(self, server, clock=time.time, run_dir=None, limit=None):
        super().__init__(server, clock, run_dir, limit or SSH_THROTTLE)

    def refusal(self, tool, until):
        """The text of a call refused during the pause: until when and why, nothing about any rule."""
        return (f"ssh-refused ssh-paused: the SSH tools of this key are paused until {utc_stamp(until)}: "
                f"{self.limit[0]} calls were refused within {max(1, self.limit[1] // 60)} minutes, which looks like an "
                "attempt to get round the rules. Do not try variants; say what you need from the target, wait, or ask the "
                "user (sandbox-ai ssh-keys log --refused shows what was refused).")

    def pause_said(self, until):
        return (f"{self.limit[0]} calls were refused within {max(1, self.limit[1] // 60)} minutes: an attempt to get round the "
                f"rules. The SSH tools of this key are paused until {utc_stamp(until)}.")


THROTTLE_MADE = threading.Lock()


def privacy_pause_state(run_dir):
    """{"until", "pauses"} of the run's pause while it lasts (PRIVACY_PAUSE_FILE, the proxy's), else None."""
    try:  # (written by the proxy's user: never through a link)
        fd = os.open(Path(run_dir) / PRIVACY_PAUSE_FILE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as stream:
            state = json.loads(stream.read(4096))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(state, dict) or not state.get("paused") or not isinstance(state.get("until"), str):
        return None
    try:
        import calendar
        ends = calendar.timegm(time.strptime(state["until"], "%Y-%m-%dT%H:%M:%SZ"))
    except ValueError:
        return None
    if ends <= time.time():
        return None
    return {"until": printable_text(state["until"], 40),
            "pauses": state["pauses"] if isinstance(state.get("pauses"), int) else 1}


def resume_writes(run_dir, clock=time.time):
    """Lift the pause of the run's checked writes: PRIVACY_RESUME_FILE in the proxy's RUN_DIR, which the proxy reads at
    the next write. {"was": the pause as it was, or None}."""
    run_dir = Path(run_dir)
    if not run_dir.is_dir():
        raise ValueError("this sandbox runs without the connection proxy: nothing pauses its writes")
    was = privacy_pause_state(run_dir)
    write_new(run_dir / PRIVACY_RESUME_FILE, json.dumps({"time": clock()}), 0o644)
    return {"was": was}


def privacy_throttle(server):
    """SERVER's PrivacyThrottle (made at its first use; its run directory holds the resume and the state file)."""
    throttle = getattr(server, "privacy_throttle_", None)
    if throttle is None:
        with THROTTLE_MADE:
            throttle = getattr(server, "privacy_throttle_", None)
            if throttle is None:
                throttle = server.privacy_throttle_ = PrivacyThrottle(server, run_dir=getattr(server, "run_dir", None))
    return throttle


def publish_refusal(server, client, refused, entry, headers):
    """Answer a write the publish check refused (a 403 in the shape forges' clients read: "message", GraphQL's
    "errors") and log it."""
    message = f"sandbox-ai: {refused.reason}"
    body = json.dumps({"message": message, "errors": [{"message": message}]}).encode() + b"\n"
    send_all(client, b"HTTP/1.1 403 Forbidden\r\nContent-Type: application/json\r\nConnection: close\r\n"
             + f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
    entry.setdefault("ruleset", PUBLISH_RULESET)
    entry.setdefault("decision", "deny")
    server.log({**entry, "event": "denied", "reason": refused.reason, "privacy": refused.record,
                "request": {"headers": record_headers(headers)}})


# --- the agent's pre-check of a text: sandbox-ai-privacy-check -------------------------------------------------------
#
# The agent may ask before it sends: `sandbox-ai-privacy-check FILE` (the session's bin folder) hands a text to the
# proxy over PRECHECK_SOCKET, the proxy asks its text checker (the rules stay with it, outside the sandbox) and answers
# per finding the line of the text, the rule's id, severity and reason - never the pattern, never the matched text.
# That makes it an oracle for the rules: at most PRECHECK_LIMIT bytes a call and PRECHECK_RATE calls a minute, every
# call a record in the connection log (event "privacy-precheck", with the run's count), which Activity, Safeguards and
# the report show. Without the proxy (--no-proxy) or with the privacy check off there is no socket: the command says
# so.

PRECHECK_DIR = AGENT_HELPERS.PRECHECK_DIR
PRECHECK_SOCKET = AGENT_HELPERS.PRECHECK_SOCKET
PRECHECK_LIMIT = AGENT_HELPERS.PRECHECK_LIMIT      # bytes of one text
PRECHECK_UNAVAILABLE = AGENT_HELPERS.PRECHECK_UNAVAILABLE
PRECHECK_RATE = (30, 60)       # calls, seconds
# Per caller (the peer process of the socket, SO_PEERCRED) and in text: one process cannot use up the run's calls, and
# what may be asked is bounded in size too - the answer names a rule per line, so a text of many guesses is a way to learn
# what a rule holds (the user's security check 2026-12-13, LP-8). The totals are the run's, as the calls are.
PRECHECK_CALLERS = 256                 # processes kept in the table
PRECHECK_CALLER_RATE = (20, 60)       # calls of one process, seconds
PRECHECK_BYTES_RATE = (256 << 10, 60)  # bytes of text in all, seconds
PRECHECK_SECONDS = 10          # how long the proxy waits for a caller's text
PRECHECK_AT_ONCE = 4           # calls answered at once; more are refused at once


def peer_process(connection):
    """The process id of the peer of the Unix socket CONNECTION (SO_PEERCRED), or None where the kernel does not say (0:
    a process of another PID namespace)."""
    try:
        pid = struct.unpack("3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")))[0]
    except (OSError, struct.error, AttributeError):
        return None
    return pid or None


class Precheck:
    """The proxy's side of the pre-check: the rate limit, the run's count, the answers."""

    def __init__(self, server, clock=time.monotonic):
        self.server, self.clock, self.calls, self.times = server, clock, 0, collections.deque()
        self.callers, self.sizes = {}, collections.deque()  # {process: its call times}, (time, bytes) of the answered
        self.lock, self.slots = threading.Lock(), threading.BoundedSemaphore(PRECHECK_AT_ONCE)

    def limit(self, now, size, caller):
        """The reason a call of SIZE bytes by CALLER (a process id, or None: not known) at NOW is over a limit, else None;
        a call within them is counted. Under the lock."""
        while self.times and now - self.times[0] >= PRECHECK_RATE[1]:
            self.times.popleft()
        while self.sizes and now - self.sizes[0][0] >= PRECHECK_BYTES_RATE[1]:
            self.sizes.popleft()
        times = self.callers.get(caller) if caller is not None else None
        while times and now - times[0] >= PRECHECK_CALLER_RATE[1]:
            times.popleft()
        if len(self.times) >= PRECHECK_RATE[0]:
            return f"more than {PRECHECK_RATE[0]} checks in {PRECHECK_RATE[1]} s"
        if times is not None and len(times) >= PRECHECK_CALLER_RATE[0]:
            return (f"more than {PRECHECK_CALLER_RATE[0]} checks in {PRECHECK_CALLER_RATE[1]} s from one process (the "
                    "run's other processes may still ask)")
        if sum(n for _, n in self.sizes) + size > PRECHECK_BYTES_RATE[0]:
            return f"more than {PRECHECK_BYTES_RATE[0] >> 10} KiB of text in {PRECHECK_BYTES_RATE[1]} s"
        self.times.append(now)
        self.sizes.append((now, size))
        if caller is not None:
            if caller not in self.callers and len(self.callers) >= PRECHECK_CALLERS:
                self.callers.pop(next(iter(self.callers)))  # (the oldest: the table stays small)
            self.callers.setdefault(caller, collections.deque()).append(now)
        return None

    def answer(self, data, cut=False, caller=None):
        """{"ok", "findings": [{"line", "id", "severity", "reason"}], "refused"?} for the text DATA (CUT: it was longer
        than PRECHECK_LIMIT; CALLER: the process asking, if known); every call logged."""
        with self.lock:
            now = self.clock()
            self.calls += 1
            calls = self.calls
            limited = self.limit(now, len(data), caller)
        record = {"event": "privacy-precheck", "calls": calls, "bytes": len(data)}
        refused, findings = None, []
        paused = privacy_throttle(self.server).paused()
        if paused:
            refused = (f"the run's writes are paused until {utc_stamp(paused)} ({PRIVACY_THROTTLE[0]} writes or "
                       f"pushes were refused by the privacy check within {PRIVACY_THROTTLE[1] // 60} minutes), and so is this "
                       "check; the user can lift it (sandbox-ai net resume-writes)")
        elif cut:
            refused = f"the text is larger than {PRECHECK_LIMIT >> 10} KiB; check it in parts of at most that"
        elif limited:
            refused = f"{limited}; wait, then check again (every check is logged)"
        else:
            text = publish_text_of(data)
            if text is None:
                refused = "the text is not UTF-8 text"
            else:
                try:
                    found = self.server.text_checker.ask({"precheck": True,
                                                          "texts": [{"label": "text", "path": "", "text": text}]})
                    findings = [{"line": f.get("line"), "id": printable_text(f.get("id"), 120),
                                 "severity": f.get("severity"), "reason": printable_text(f.get("reason"), 300)}
                                for f in found["findings"] if isinstance(f, dict)]
                except (ValueError, AttributeError) as exc:
                    refused = f"the privacy check is not available ({exc})"
        record.update(found=len(findings), blocking=sum(f["severity"] == "block" for f in findings),
                      **({"refused": refused} if refused else {}))
        self.server.log(record)
        return {"ok": refused is None, "findings": findings, **({"refused": refused} if refused else {})}

    def handle(self, connection):
        try:
            connection.settimeout(PRECHECK_SECONDS)
            data = b""
            while len(data) <= PRECHECK_LIMIT:
                chunk = connection.recv(65536)
                if not chunk:
                    break
                data += chunk
            cut = len(data) > PRECHECK_LIMIT
            answer = self.answer(data[:PRECHECK_LIMIT], cut, peer_process(connection))
            connection.sendall((json.dumps(answer) + "\n").encode())
        except OSError:
            pass
        finally:
            connection.close()
            self.slots.release()

    def serve(self, listener):
        """Answer pre-checks on LISTENER (bound by proxy_main while it may) until it is closed."""
        while True:
            try:
                connection, _ = listener.accept()
            except OSError as exc:
                if accept_transient(exc):
                    continue
                return
            if not self.slots.acquire(blocking=False):
                with contextlib.suppress(OSError):
                    connection.sendall(json.dumps({"ok": False, "findings": [], "refused": (
                        f"more than {PRECHECK_AT_ONCE} checks at once")}).encode() + b"\n")
                connection.close()
                continue
            threading.Thread(target=self.handle, args=(connection,), daemon=True).start()


def precheck_listener(path=PRECHECK_SOCKET):
    """The pre-check's socket, bound as root before the proxy drops its privileges: a folder of its own (made new, not
    taken over), the socket open to the sandbox's users (each call is limited and logged); None where it cannot be."""
    directory = Path(path).parent
    try:
        with contextlib.suppress(FileExistsError):
            directory.mkdir(mode=0o755)
        info = os.lstat(directory)
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            return None
        os.chmod(directory, 0o755)
        listener = listen_unix(str(path))
        os.chmod(path, 0o666)
        return listener
    except OSError:
        return None


def privacy_precheck(arguments, socket_path=PRECHECK_SOCKET, out=None, err=None, stdin=None):
    """sandbox-ai-privacy-check [FILE|-] in the sandbox (agent_helpers.py: the one implementation)."""
    return AGENT_HELPERS.privacy_precheck(arguments, socket_path, out, err, stdin)
