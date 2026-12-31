# Part 3 of 3 of sandbox/approvals.py: not a module. approvals.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of approvals.py.
def browser_reply(line, approvals_dir, counter, notify, limit=20, auto=False, autos=None, session=None, host=True):
    """The answer to one request LINE ({"url": ...}) of the sandbox's xdg-open: the question it became in
    APPROVALS_DIR (announced with NOTIFY), or why not. SESSION(url): the run's session browser takes the URLs it
    answers for (its reply; None for any other: dsh.session_opener, DeepSeek Harness' web UI on the sandbox's
    loopback, which no browser outside the sandbox reaches). HOST: URLs may go to your browser at all (a run with
    only SESSION's: no approvals, or behind Tor)."""
    try:
        request = json.loads(line or "{}")
        url = request.get("url", "") if isinstance(request, dict) else ""
        taken = session(url) if session is not None and isinstance(url, str) else None
        if taken is not None:
            reply = taken
        elif not host:
            reply = {"ok": False, "message": "sandbox-ai: in this run no URL goes to the human's browser; open it "
                                             "yourself"}
        elif not isinstance(url, str) or not URL.fullmatch(url):
            reply = {"ok": False, "message": "sandbox-ai: only http(s) URLs can be opened"}
        elif len([p for p in Path(approvals_dir).glob("*.json") if not p.with_suffix(".done").exists()]) >= limit:
            reply = {"ok": False, "message": "sandbox-ai: too many open questions; open the URL yourself"}
        else:
            ident = f"{int(time.time())}-{os.getpid()}-{next(counter)}"
            question = {"id": ident, "kind": "browser", "url": url,
                        "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            path = Path(approvals_dir) / f"{ident}.json"
            path.parent.mkdir(mode=0o700, exist_ok=True)
            path.with_name(f".{ident}.json").write_text(json.dumps(question))
            os.replace(path.with_name(f".{ident}.json"), path)
            asker = origin(run_record(approvals_dir))
            done = None
            if auto or live_ask(approvals_dir)[1]:  # (--ask allow, or Pentest Mode while it runs)
                record = {**run_record(approvals_dir), "directory": str(Path(approvals_dir).parent)}
                done = (autos or auto_answer)(question, record)
            if done is None:  # (a phone channel says when: away, or always)
                phone("questions", *phone_words(question), run=run_name(run_record(approvals_dir)))
            if done is not None:
                reply = {"ok": done.get("decision") == "allow",
                         "message": f"sandbox-ai: opened in the human's browser without a question (--ask "
                                    f"allow; question {ident})" if done.get("decision") == "allow" else
                                    f"sandbox-ai: not opened ({shown(done.get('reason', 'refused'), 300)})"}
            elif notify is desktop_notification and notify_actions():
                # (no deadline: a browser question waits until it is answered; closed when answered elsewhere)
                threading.Thread(target=desktop_question, daemon=True, args=(
                    f"sandbox-ai: open a URL? ({asker})" if asker else "sandbox-ai: open a URL?",
                    url[:300], ident, BROWSER_ACTIONS), kwargs={"seconds": None, "folder": approvals_dir}).start()
            else:
                notify(f"sandbox-ai: open a URL? ({asker})" if asker else "sandbox-ai: open a URL?",
                       f"{url[:300]}\nsandbox-ai approvals allow {ident}")
            if done is None:
                reply = {"ok": True, "message": "sandbox-ai: asked the human to open it in their browser "
                                                f"(question {ident}); nothing opens without their answer"}
    except (OSError, ValueError, RecursionError) as exc:
        reply = {"ok": False, "message": f"sandbox-ai: {str(exc)[:200]}"}
    return reply


def browser_fields(url):
    """What list --json says about a browser question's URL, so the page may be opened where the human is (the
    web, the app on another host): "url" (whole, escaped) only when it is one an "allow" opens (URL: http(s),
    printable ASCII, no user part), else "url_refused"; "url_host", the host it opens (shown as the real
    destination); "url_truncated" when it had to be cut."""
    if not isinstance(url, str):
        return {"url_refused": "no URL"}
    if not URL.fullmatch(url):
        return {"url_refused": "not an http(s) URL of printable ASCII without a user part (it is never opened)",
                **({"url_host": shown(url_host(url), 253)} if url_host(url) else {})}
    host = url_host(url)
    return {"url": shown(url, REQUEST_LIMIT), **({"url_truncated": True} if len(url) > REQUEST_LIMIT else {}),
            # (the real target, as a browser reads it: the way an address is written, the letters of a punycode name)
            "url_host": target_text(url, host) if host else None, **oauth_relay().fields(url)}


def cut_refusal(record):
    """Why a browser question of the run RECORD is opened nowhere - its kill switch cuts the internet, and your
    browser (here, on another host, in the web interface) would fetch the agent's URL for it - or None."""
    directory = record.get("directory") if isinstance(record, dict) else None
    if not directory:
        return None
    try:
        cut = net().cut_state(directory)
    except (OSError, ValueError):
        return None
    return (f"the run's network is cut (sandbox-ai net cut: {shown(cut, 40)}); lift the cut first if you mean to "
            "open it") if internet_cut(cut) else None


def internet_cut(cut):
    """The kill switch CUT (net.cut_state: a mode, or the modes that hold together, "api+remote") cuts the internet:
    any of them but local does - also where a local cut holds beside it."""
    return bool(cut) and any(mode in ("remote", "api", "all") for mode in str(cut).split("+"))


def read_line(connection, limit, deadline):
    """One line of at most LIMIT bytes, read within DEADLINE seconds in all (a slow sender cannot hold the
    listener)."""
    end, data = time.monotonic() + deadline, b""
    while b"\n" not in data:
        left = end - time.monotonic()
        if left <= 0:
            raise ValueError("request too slow")
        connection.settimeout(left)
        chunk = connection.recv(4096)
        if not chunk:
            break
        data += chunk
        if len(data) > limit:
            raise ValueError("request too long")
    return data.split(b"\n", 1)[0].decode("utf-8", "replace")


# --- what a running sandbox refused: the Blocked list ------------------------------------------------------------
#
# `sandbox-ai approvals blocked [RUN]` and the app's Approvals page (Blocked): every connection, lookup, request and
# tool call a running sandbox (and its MCP servers and helpers, each a sandbox of its own) had refused, newest first,
# with why - not allowed by the network options, a ruleset's rule, a question nobody answered, your own deny, the
# security mode, the administrator's policy, the kill switch, a block "always" - and the process that tried. Read
# from the logs the run writes anyway, bounded: the newest BLOCKED_TAIL bytes of each log, the newest
# BLOCKED_QUESTIONS questions; never a whole file. What may be done about one entry ("actions") is said with it:
#   allow-run     for the run: sandbox-ai net allow (a destination) or, for a question, approvals allow ID --scope run
#   ask-again     forget the decision the run remembered (approvals ask-again ID): its next request is asked again
#   deny-run      approvals deny ID: refused for the rest of the run without a question
#   allow-always  for the project: net allow ... --keep (a destination) or an exception rule (rule_exception)

BLOCKED_TAIL = 4 << 20       # bytes read from the end of each log
BLOCKED_LIMIT = 300          # entries at most (equal ones counted as one)
BLOCKED_QUESTIONS = 400      # the newest questions of a run read
QUESTION_FILE_LIMIT = 1 << 20  # characters of a question file read (its arguments in full)
BLOCKED_KINDS = ("network", "rule", "unanswered", "denied", "mode", "policy", "cut", "blocked", "taint",
                 "proxy-request", "embedded-url", "relay", "exfil", "certificate", "test-action", "malformed", "other")
# The URL guard's refusals by their "rule" (ruleset url-guard), and what the proxy's other refusals say when they name no
# rule: its malformed or unsupported requests and connections (a test keeps every reason the proxy logs in a kind).
GUARD_RULE_KINDS = {"proxy-request": "proxy-request", "embedded-url": "embedded-url", "relay": "relay", "exfil": "exfil",
                    "test-action": "test-action"}
REASON_KINDS = (("proxy request ", "proxy-request"), ("embedded URL ", "embedded-url"), ("relay service ", "relay"),
                ("security test pattern ", "test-action"),
                ("exfiltration service ", "exfil"), ("a malformed ", "malformed"), ("more than one Host", "malformed"),
                ("an incomplete ", "malformed"), ("HTTP/2 ", "malformed"), ("neither HTTP nor TLS", "malformed"),
                ("not HTTP inside TLS", "malformed"), ("the server switched to another protocol", "malformed"),
                ("SSH ", "network"), ("the connection passed because its address proved", "rule"),
                ("a request that", "malformed"), ("a Connection header that names ", "malformed"),
                ("a Git push in a connection the pentest profile relays unread", "mode"))
# What lifts a refusal of the URL guard: the decision it names (the kind's value that allows it).
GUARD_ALLOWS = {"proxy-request": ("proxy-requests", "allow-inner"), "embedded-url": ("embedded-urls", "allow"),
                "relay": ("relays", "allow"), "exfil": ("exfil", "allow"), "certificate": ("untrusted-certs", "allow"),
                "test-action": (None, "allow")}
REDECIDED = ("http", "mcp", "tool", "push", "connect", "name")  # questions the supervisor's control op decide takes
CUT_MARK = "cut by the kill switch"


_jsonltail = None


def jsonltail():
    """sandbox/jsonltail.py (the newest lines of a log, read from its end), loaded once."""
    global _jsonltail
    if _jsonltail is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_jsonltail_for_approvals", HERE / "jsonltail.py")
        with LOADING:
            if _jsonltail is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _jsonltail = loaded
    return _jsonltail


def tail_records(path, keep=None, tail=BLOCKED_TAIL, stop=None, limit=BLOCKED_LIMIT * 4, older=False):
    """The JSON objects of the log PATH that KEEP wants, newest first, from its newest TAIL bytes only (a log of the
    project holds every run: never read whole); reading ends early once STOP(record) says the rest is older. A line
    being written, a damaged line and a link are skipped. OLDER: what PATH does not fill of TAIL is read from its older
    parts (older_parts: a log is rotated during the run, at 128 MiB - the refusals it held were gone from the list
    the moment it was, although the run still runs)."""
    tails = jsonltail()
    found, state = [], {"read": 0, "done": False}

    def take(lines):
        for line in lines:
            state["read"] += len(line) + 1
            if state["read"] > tail:
                state["done"] = True
                return
            try:
                record = tails.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(record, dict):
                continue
            if stop is not None and stop(record):
                state["done"] = True
                return
            if keep is None or keep(record):
                found.append(record)
                if len(found) >= limit:
                    state["done"] = True
                    return
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        fd = None
    if fd is not None:
        try:
            info = os.fstat(fd)
            if not stat_regular(info):
                return []
            end = tails.complete_end(fd, info.st_size)
            take(tails.lines_from_end(fd, end, chunk=min(tails.CHUNK, max(4096, tail)), line_limit=1 << 20))
        finally:
            os.close(fd)
    if older:
        for part in older_parts(path):
            if state["done"] or state["read"] >= tail:
                break
            take(part_tail(part, tail - state["read"]))
    return found


PART_TAILS = collections.OrderedDict()  # (part, its size and time, bytes kept): its newest lines (the last few asked)


def older_parts(path):
    """The older parts of the log PATH, the newest first: a connection log's (PATH.1.gz the newest: the run's rotation)
    or a shared log's (PATH.TIME.gz, PATH.TIME when the disk took no compressed copy)."""
    path = Path(path)
    numbered = re.compile(re.escape(path.name) + r"\.(\d{1,3})\.gz")
    stamped = re.compile(re.escape(path.name) + r"\.(\d{8}-\d{6})(?:\.gz)?")
    found = []
    try:
        with os.scandir(path.parent) as listing:
            for entry in listing:
                number, stamp = numbered.fullmatch(entry.name), stamped.fullmatch(entry.name)
                if number:
                    found.append(((1, -int(number.group(1))), entry.path))
                elif stamp:
                    found.append(((0, stamp.group(1), not entry.name.endswith(".gz")), entry.path))
    except OSError:
        return []
    parts, seen = [], set()
    for key, part in sorted(found, reverse=True):  # (a part there both ways - a rotation cut short - once: the raw one)
        if key[:2] not in seen:
            seen.add(key[:2])
            parts.append(Path(part))
    return parts


def part_tail(part, keep):
    """The lines (bytes, without their newline) of the newest KEEP bytes of the older part PART of a log, the newest
    first; none for one that cannot be read (or a link). A compressed part is unpacked from its start (0.3 s for one
    of 128 MiB): what was kept of the last few is remembered while the part stays as it is."""
    tails = jsonltail()
    try:
        info = os.lstat(part)
    except OSError:
        return []
    if not stat_regular(info) or keep <= 0:
        return []
    key = (str(part), info.st_size, info.st_mtime_ns, keep)
    if key in PART_TAILS:
        PART_TAILS.move_to_end(key)
        return PART_TAILS[key]
    if tails.compressed(part):
        lines = [line.rstrip(b"\n") for line in reversed(tails.compressed_tail(part, keep, None, 1 << 20)[0])]
    else:
        lines = []
        try:
            fd = os.open(part, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        except OSError:
            return []
        try:
            held = 0
            for line in tails.lines_from_end(fd, tails.complete_end(fd, info.st_size), line_limit=1 << 20):
                held += len(line) + 1
                if held > keep:
                    break
                lines.append(line)
        finally:
            os.close(fd)
    PART_TAILS[key] = lines
    while len(PART_TAILS) > 8:
        PART_TAILS.popitem(last=False)
    return lines


def stat_regular(info):
    import stat as stat_module
    return stat_module.S_ISREG(info.st_mode)


def process_text(process):
    """NAME (pid N, PROGRAM) of a log's "process", escaped; "" when the log names none."""
    if not isinstance(process, dict):
        return ""
    if "unknown" in process:
        return f"not identified ({shown(process['unknown'], 120)})"
    pid = process.get("ns_pid") or process.get("pid")
    exe = process.get("exe")
    return f"{shown(process.get('comm', '?'), 64)} (pid {shown(pid, 12)}" + (f", {shown(exe, 200)}" if exe else "") + ")"


KIND_TAG_END = LazyRegex(r" \[[^\[\]]{1,100}\]$")  # (runtime.ProxyServer.labelled: a reason's tag for a host it knows)


def refusal_kind(reason, approval=None, rule=None, ruleset=None):
    """Which of BLOCKED_KINDS a refusal is, by its REASON, its APPROVAL (the log's) and its RULE and RULESET. The tag
    the proxy adds after a reason for a host it knows (" [ads (Criteo)]") is no part of it: a label changes no kind."""
    reason = KIND_TAG_END.sub("", str(reason or ""))
    answer = approval if isinstance(approval, dict) else {}
    answered = str(answer.get("reason") or "")
    if CUT_MARK in reason or CUT_MARK in answered:
        return "cut"
    if answered.startswith(("no answer", NOT_ANSWERED)) or reason.startswith(("no answer", NOT_ANSWERED)) \
            or NOT_ANSWERED in reason:
        return "unanswered"
    if answered == "answered" or reason == "answered":
        return "denied"
    if "blocked always" in reason or "blocked always" in answered:
        return "blocked"
    if "entered this run" in reason:
        return "taint"
    if ruleset == URL_GUARD_RULESET and rule in GUARD_RULE_KINDS:
        return GUARD_RULE_KINDS[rule]
    for prefix, found in REASON_KINDS:
        if reason.startswith(prefix) or answered.startswith(prefix):
            return found
    if " is not a server of " in reason:  # (--no-inspect: the address does not prove the name it was reached for)
        return "network"
    if ruleset == "policy" or "administrator's policy" in reason:
        return "policy"
    if str(ruleset or "").startswith("mode ") or "security mode" in reason:
        return "mode"
    if reason in ("not allowed by the network options", "not in allowed hosts"):
        return "network"
    if rule not in (None, ""):
        return "rule"
    return "other"


def guard_decision(kind, record, question=None):
    """{"category", "host", "value", "key", "command"} of the decision that would allow the URL guard's refusal of KIND
    (BLOCKED_KINDS: proxy-request, embedded-url, relay, exfil) recorded as RECORD (a connection log record, or a question
    of the guard's), or None where it names none: the host the decision is about (the server a request went to; the
    relay or the exfiltration service) and the value that allows it."""
    if kind not in GUARD_ALLOWS:
        return None
    category, value = GUARD_ALLOWS[kind]
    guard = question.get("guard") if isinstance(question, dict) and isinstance(question.get("guard"), dict) else {}
    named = {"proxy-request": "proxy_request", "relay": "relay", "exfil": "exfil", "embedded-url": "embedded_urls",
             "certificate": "certificate", "test-action": "attack_patterns"}[kind]
    found = record.get(named) if isinstance(record.get(named), dict) else {}
    if kind == "test-action":  # (the category whose decision lifts it: the strictest finding's, or the question's)
        lifts = [item.get("lift") for item in found.get("found", []) if isinstance(item, dict)
                 and item.get("action") in ("block", "ask") and item.get("lift") in ATTACK_CATEGORIES]
        category = question.get("category") if isinstance(question, dict) and question.get("category") in ATTACK_CATEGORIES \
            else lifts[0] if lifts else found.get("lift") if found.get("lift") in ATTACK_CATEGORIES else None
        if category is None:
            return None
    host = guard.get("host") or found.get("host") or (record.get("host") if kind == "certificate" else None)
    if not host:
        try:
            host = urllib.parse.urlsplit(str(record.get("url") or "")).hostname
        except ValueError:
            host = None
    if kind == "exfil" and (found.get("category") == "oob-callback" or guard.get("category_of") == "oob-callback"):
        value = "allow-oob"
    if kind == "proxy-request" and (found.get("reachable") is False or guard.get("reachable") == "no"):
        value = "allow"  # (allow-inner passes only an inner host the run may reach: this one it may not)
    try:  # (a name a decision takes: a single label (a container's name), one with an underscore, an IPv6 address too)
        host = runtime().decide_host(host.lower().rstrip(".")) if isinstance(host, str) and host else None
    except ValueError:
        host = None
    if not host:
        return None
    key = f"{category}@{host}"
    return {"category": category, "host": host, "value": value, "key": key,
            "command": f"sandbox-ai approvals kinds RUN {key}={value}"}


def blocked_why(entry):
    """Why, in plain words, and what to do: for `approvals blocked` (the app says it in its own language); a command
    for the run names the entry's run (RUN only where none is known)."""
    why, run = blocked_reason(entry), entry.get("run")
    return re.sub(r"(sandbox-ai (?:approvals kinds|net (?:allow|cut|untaint))) RUN\b",
                  lambda found: f"{found[1]} {shlex_quote(str(run))}", why) if run else why


def blocked_reason(entry):
    kind, rule, ruleset = entry["kind"], entry.get("rule"), entry.get("ruleset")
    question = entry.get("question")
    if kind in GUARD_ALLOWS and entry.get("guard"):
        decision = entry["guard"]
        return ({"proxy-request": "a request that asks a server to forward it to another one (a proxy request) hides where "
                                  "it goes",
                 "embedded-url": "the request carries a URL to a host this run may not reach (what an SSRF makes a server "
                                 "fetch)",
                 "relay": "a relay service fetches any URL for its caller, so it reaches hosts the allow-list never named",
                 "exfil": "an exfiltration or tunnel service hands what it gets to anyone",
                 "certificate": "the server's certificate is not trusted (" + shown(entry.get("certificate_why") or "?", 120)
                                + "): the program was shown a certificate nothing trusts, so it fails as it would on the "
                                  "server itself (curl -k goes on, inspected)",
                 "test-action": "the request carries a security test pattern (an XSS, SQL injection, path traversal or "
                                "command injection payload, destructive SQL, a DELETE/PUT/PATCH request) that a decision "
                                "of this run holds back"}[kind]
                + (f"; lift it (it is yours to decide): --decide {decision['key']}={decision['value']} at the start, or "
                   f"now: {decision['command']} (a certificate the session CA signs: no -k needed); or --upstream-ca "
                   f"{decision['host']}=FILE (verified against that CA: sandbox-ai net allow RUN --upstream-ca "
                   f"{decision['host']}=FILE), or --no-inspect {decision['host']} (unopened: sandbox-ai net allow RUN "
                   f"--no-inspect {decision['host']}); the app: right click the record" if kind == "certificate" else
                   f"; allow it (it is yours to decide): --decide {decision['key']}={decision['value']} at the start, "
                   f"or now: {decision['command']} (the app: Security test allowances)"))
    by_rule = f"the ruleset {ruleset} (rule {rule})" if ruleset else "a rule"
    if ruleset == PACKAGE_RULESET:  # the package guard's (runtime.PackageGuard): no ruleset file of that name
        by_rule = "the package guard (" + {"malicious": "a known malicious package version",
                                           "min-age": "a version younger than the minimum release age",
                                           "new-name": "a brand-new package name",
                                           "not-judged": "an archive it cannot tell the package of"
                                           }.get(rule, shown(rule, 40)) + ")"
        if kind == "rule" and rule == "not-judged":  # held for the human: its question, or the GitHub lookup
            return (f"{by_rule} holds this download: answer its question ("
                    + (f"sandbox-ai approvals allow {question}" if question else "sandbox-ai approvals list")
                    + "); with api.github.com open to the run (sandbox-ai net allow RUN --allow-host api.github.com) "
                      "the guard asks GitHub which package an archive is")
        if kind == "rule":  # (what would let it pass, named exactly - r8 L8-2: "sandbox-ai packages says" said nothing)
            kinds = {"min-age": "young-packages", "new-name": "new-packages"}.get(rule)
            if kinds:
                return (f"{by_rule} refuses this download by the run's decision for its kind: sandbox-ai approvals "
                        f"kinds RUN {kinds}=ask asks about each one instead")
            if rule == "malicious":
                return (f"{by_rule} refuses this download: no allow-list covers it; only an answer to its own question "
                        "lets one download pass")
            return f"{by_rule} refuses this download; sandbox-ai packages status shows the copy it judges by"
    if ruleset == SECRET_RULESET:  # the secret guard's (runtime.SecretGuard): no ruleset file of that name
        by_rule = f"the secret guard ({shown(rule, 120)} on its way to a host it was not given for)"
        if kind == "rule":
            return (f"{by_rule} refuses this request; to let that kind of value go to that host: --allow-send "
                    "WHAT@HOST, or sandbox-ai secret-guard allow WHAT@HOST for every run of the project")
    if kind == "network":
        return "not allowed by the run's network options" + (
            ": allow it for the run (sandbox-ai net allow) or always for the project (--keep)" if entry.get("target")
            else "")
    if kind == "rule":
        return f"{by_rule} denies it; the network settings do not change what a ruleset decides"
    if kind == "unanswered":
        asks = f"{by_rule} asks before it" if ruleset else "it was asked about"
        return f"{asks}, and nobody answered in time; the question stays open, its answer counts for the next try" + (
            f" (allow it: sandbox-ai approvals allow {question} --scope run)" if question else "")
    if kind == "denied" and entry.get("detail"):  # closed by its answer: the name does not exist (close_missing)
        return f"denied for this run: {entry['detail']}" + (
            f" (once it exists: sandbox-ai approvals ask-again {question})" if question else "")
    if kind == "denied":
        return "you denied it for this run" + (f" (take it back: sandbox-ai approvals ask-again {question})"
                                               if question else "")
    if kind == "mode":
        return "the run's security mode refuses it: start again with a laxer --mode"
    if kind == "policy":
        return "the administrator's policy refuses it (ask your administrator)"
    if kind == "cut":
        return "the kill switch cuts it: sandbox-ai net cut RUN off lifts the cut"
    if kind == "blocked":
        return "you blocked it always for this project (sandbox-ai approvals remembered, forget lifts it)"
    if kind == "taint":
        return "the run is tainted: sandbox-ai net untaint RUN takes the taint back (only if you trust what entered)"
    if kind == "certificate":  # (not mirrored: the model provider, an --llm endpoint, a host with a key: always checked)
        return ("the server's certificate is not trusted (" + shown(entry.get("certificate_why") or "?", 120) + ") and "
                "this host is always checked (the model provider, an --llm endpoint, a host the proxy holds a key for): "
                "--upstream-ca HOST=FILE verifies it against its own CA (--llm has --ca); or opt in without it: "
                "untrusted-certs@HOST=allow-logins (its logins and keys go along; the model provider or an --llm "
                "endpoint: untrusted-certs@HOST=allow, that very host named)")
    return shown(entry.get("reason") or "refused", 300)


def blocked_actions(entry, record, widest=None):
    """What may be done about ENTRY of the run RECORD (see BLOCKED_TAIL): a subset of allow-run, ask-again,
    deny-run and allow-always. The security mode's and the policy's caps (WIDEST: the policy's, read once by the
    caller): an allow for the run where they approve only once is not offered (the supervisor refuses it anyway);
    "always" only where they keep answers."""
    cap = answer_cap(record, policy_scope() if widest is None else widest)
    kind, question, qkind = entry["kind"], entry.get("question"), entry.get("question_kind")
    actions = []
    target = entry.get("target") or {}
    if kind in ("unanswered", "denied") and question and qkind in REDECIDED:
        if cap != "once":
            actions.append("allow-run")
        actions.append("ask-again")
        if kind == "unanswered":
            actions.append("deny-run")
        if cap == "always" and (qkind == "connect" and target or qkind in ("http", "mcp") and entry.get("ruleset")):
            actions.append("allow-always")
    elif kind in ("unanswered", "denied") and question and qkind == "dns":
        if target.get("host") and cap != "once":
            actions.append("allow-run")
        actions.append("ask-again")
        if target.get("host") and cap == "always":
            actions.append("allow-always")
    elif kind == "network" and (target.get("host") or target.get("tcp")):
        # Not for a packet of another protocol ({"address"}): `net allow --allow ADDRESS` would open every port and
        # protocol of it, far more than the one refused.
        actions.append("allow-run")
        if cap == "always":
            actions.append("allow-always")
    elif kind == "rule" and entry.get("question_kind") in ("http", "mcp") and entry.get("ruleset") and cap == "always":
        actions.append("allow-always")
    if entry.get("guard") and kind in GUARD_ALLOWS:  # the URL guard's refusal: Security test allowances, always yours
        actions.append("allow-guard")
    if kind == "certificate" and entry.get("mirrored") and entry.get("certificate_host"):
        # a certificate the system does not trust: its CA given for the host (net allow --upstream-ca HOST=FILE: the
        # human's file), or the host's TLS passed unopened (net allow --no-inspect HOST) - both live, no restart
        actions += ["trust-ca", "pass-unopened"]
    return actions


def blocked_entry(run, kind, what, time_, reason="", process=None, rule=None, ruleset=None, question=None,
                  question_kind=None, target=None, source="", guard=None):
    return {**({"guard": guard} if guard else {}), "time": str(time_ or ""), "run": run, "kind": kind if kind in BLOCKED_KINDS else "other",
            "what": shown(what, 600), "reason": shown(reason or "", 1000), "process": process_text(process),
            "rule": shown(rule, 120) if rule not in (None, "") else None,
            "ruleset": shown(ruleset, 200) if ruleset not in (None, "") else None,
            "question": question if isinstance(question, str) and ID.fullmatch(question) else None,
            "question_kind": question_kind, "target": target or None, "source": source, "count": 1}


def tcp_target(destination):
    """{"tcp": "ADDRESS:PORT"} of a connection's destination as the logs write it, or None."""
    match = re.fullmatch(r"\[?([0-9a-fA-F:.]+)\]?:([0-9]{1,5})", str(destination or ""))
    if not match:
        return None
    try:
        ip = ipaddress.ip_address(match.group(1))
    except ValueError:
        return None
    port = int(match.group(2))
    if not 0 < port < 65536:
        return None
    return {"tcp": f"[{ip}]:{port}" if ip.version == 6 else f"{ip}:{port}"}


def question_target(question):
    if question.get("kind") == "dns" and isinstance(question.get("name"), str) and HOST.fullmatch(question["name"]):
        return {"host": question["name"]}
    if question.get("kind") == "connect":
        return tcp_target(question.get("destination"))
    return None


def blocked_of_run(run, record, tail=BLOCKED_TAIL):
    """The refusals of one running sandbox RUN (its run.json RECORD with "directory"), unsorted."""
    found = []
    started = str(record.get("started") or "")
    older = (lambda r: bool(started) and isinstance(r.get("time"), str) and r["time"] < started)
    directory = Path(record.get("directory") or "")
    # Its questions: those refused (unanswered, your deny, the kill switch); the open ones are the page's above.
    questions_dir = directory / "approvals"
    try:
        names = sorted((p.name for p in questions_dir.iterdir() if p.suffix == ".json" and ID.fullmatch(p.stem)),
                       reverse=True)[:BLOCKED_QUESTIONS]
    except OSError:
        names = []
    for name in names:
        # Its answer first: the question itself is read only for a refusal (most were allowed, or are still open).
        try:
            try:
                done = json.loads((questions_dir / name).with_suffix(".done").read_text()[:1 << 16])
            except FileNotFoundError:
                # Not answered: one nobody answered in time (it stays open) was refused for now; others wait.
                if question_state(questions_dir / name).get("state") != "timeout" or \
                        (questions_dir / name).with_suffix(".answer").exists():
                    continue
                done = {"decision": "deny", "reason": NOT_ANSWERED}
            if not isinstance(done, dict) or done.get("decision") != "deny":
                continue
            # A tool call's question carries its arguments in full (64 KiB, escaped once more in the file): read
            # as the supervisor reads it (runtime.ApprovalBroker.question_of), not cut at 64 KiB into no JSON.
            question = json.loads((questions_dir / name).read_text()[:QUESTION_FILE_LIMIT])
        except (OSError, ValueError, RecursionError):
            continue
        if not isinstance(question, dict):
            continue
        if question.get("kind") in ("browser", "canary", "device"):
            continue  # not refusals of the network or of a rule: the history lists them
        reason = str(done.get("reason") or "")
        kind = refusal_kind(reason, None, question.get("rule"), question.get("ruleset"))
        found.append(blocked_entry(run, kind, what(question), question.get("time"), reason,
                                   question.get("process"), question.get("rule"), question.get("ruleset"),
                                   question.get("id"), question.get("kind"), question_target(question),
                                   "approvals", guard_decision(kind, question, question)))
        if isinstance(done.get("why"), str) and done["why"]:  # why the answer was what it was (close_missing)
            found[-1]["detail"] = shown(done["why"], 300)
    log_dir = record.get("log_dir")
    if isinstance(log_dir, str) and log_dir:
        logs = Path(log_dir)
        # The proxy's log of this run: connections-TIME-RUN.jsonl.
        try:
            connection_logs = sorted((p for p in logs.glob(f"connections-*-{run}.jsonl")), reverse=True)[:2]
        except OSError:
            connection_logs = []
        for path in connection_logs:
            for entry in tail_records(path, tail=tail, older=True, keep=lambda r: r.get("event") == "denied" or (
                    r.get("event") == "tls-refused" and not r.get("abandoned")) or (
                    r.get("event") == "tls-upstream-failed" and r.get("failure") == "certificate")):
                approval = entry.get("approval") if isinstance(entry.get("approval"), dict) else {}
                reason = entry.get("reason") or entry.get("error") or ""
                if entry.get("event") == "tls-upstream-failed":  # (the server's certificate: mirrored, or refused)
                    host = entry.get("host") or entry.get("destination") or "?"
                    why = entry.get("why") or "not trusted"
                    shown_what = f"connection to {host}: the certificate is not trusted ({why})"
                    certificate = {**entry, "certificate_why": why}
                    found.append({**blocked_entry(run, "certificate", shown_what, entry.get("time"),
                                                  f"the certificate of {host} is not trusted ({why})" + (
                                                      "; mirrored" if entry.get("mirrored") else ""),
                                                  entry.get("process"), source="proxy",
                                                  guard=guard_decision("certificate", certificate)
                                                  if entry.get("mirrored") else None),
                                  "certificate": {k: entry["certificate"][k] for k in ("subject", "issuer", "not_before",
                                                                                         "not_after", "sha256")
                                                  if isinstance(entry.get("certificate"), dict) and k in entry["certificate"]},
                                  "certificate_why": shown(why, 200), "mirrored": bool(entry.get("mirrored")),
                                  "certificate_host": shown(host, 253)})
                    continue
                if entry.get("method") and entry.get("url"):
                    shown_what = f"{entry['method']} {entry['url']}"
                    qkind = "http"
                else:
                    shown_what = f"connection to {entry.get('destination') or entry.get('host') or '?'}" + (
                        f" (named {entry['host']} by the agent)" if entry.get("host") else "")
                    qkind = "connect"
                kind = refusal_kind(reason, approval, entry.get("rule"), entry.get("ruleset"))
                target = tcp_target(entry.get("destination")) if qkind == "connect" else None
                found.append(blocked_entry(run, kind, shown_what, entry.get("time"), reason, entry.get("process"),
                                           entry.get("rule"), entry.get("ruleset"), approval.get("question"),
                                           qkind, target, "proxy", guard_decision(kind, entry)))
        # The firewall's and the DNS stub's refusals (one file for every run of the project: this run's only).
        for entry in tail_records(logs / "egress-denied.jsonl", tail=tail, stop=older, older=True,
                                  keep=lambda r: (r.get("sandbox") or {}).get("run") in (None, run)
                                  if isinstance(r.get("sandbox") or {}, dict) else False):
            if isinstance(entry.get("host"), str) and entry.get("reserved") is True:
                # A reserved name (runtime.RESERVED_NAMES): it never exists - nothing to allow, said why.
                found.append(blocked_entry(run, "other", f"lookup of {entry['host'].lower()}", entry.get("time"),
                                           RESERVED_WHY, entry.get("process"), source="dns"))
            elif isinstance(entry.get("host"), str):
                host = entry["host"].lower()
                found.append(blocked_entry(run, "network", f"lookup of {host}", entry.get("time"),
                                           entry.get("reason") or "not in allowed hosts", entry.get("process"),
                                           target={"host": host} if HOST.fullmatch(host) else None, source="dns"))
            elif entry.get("address") is not None:
                protocol, port = str(entry.get("protocol") or "?"), entry.get("port")
                try:
                    ip = ipaddress.ip_address(str(entry["address"]))
                except ValueError:
                    continue
                if protocol == "tcp" and isinstance(port, int) and 0 < port < 65536:
                    target = {"tcp": f"[{ip}]:{port}" if ip.version == 6 else f"{ip}:{port}"}
                else:
                    target = {"address": str(ip)}
                found.append(blocked_entry(run, "network", f"{protocol} to {ip}" + (f":{port}" if port else ""),
                                           entry.get("time"), "not allowed by the network options",
                                           entry.get("process"), target=target, source="firewall"))
        # Tool calls a rule refused (the agent's own tools, the MCP servers' tools).
        for name, source in (("mcp-calls.jsonl", "mcp"), ("tools.jsonl", "tool")):
            for entry in tail_records(logs / name, tail=tail, stop=older, older=True,
                                      keep=lambda r: bool(r.get("reason")) and (
                                          r.get("decision") != "allow" or r.get("approval"))):
                approval = entry.get("approval") if isinstance(entry.get("approval"), dict) else {}
                tool = entry.get("tool") or "?"
                shown_what = (f"MCP tool {entry.get('server') or '?'}/{tool}" if source == "mcp" else
                              f"{entry.get('agent') or 'agent'} tool {tool}") + (
                    f" with {entry['arguments']}" if isinstance(entry.get("arguments"), str) else "")
                kind = refusal_kind(entry.get("reason"), approval, entry.get("rule"), entry.get("ruleset"))
                found.append(blocked_entry(run, kind, shown_what, entry.get("time"), entry.get("reason"),
                                           entry.get("process"), entry.get("rule"), entry.get("ruleset"),
                                           approval.get("question") or entry.get("question"), source, None, source))
    # What the supervisor refused at run time: the security mode's and the policy's refusals.
    for entry in tail_records(directory / "safeguard-events.jsonl", tail=1 << 20):
        if entry.get("kind") in ("mode", "policy"):
            found.append(blocked_entry(run, entry["kind"], entry.get("what") or entry["kind"], entry.get("time"),
                                       entry.get("why"), source="supervisor"))
    # A name that carries a canary token of the run is never offered to allow: `net allow --allow-host` would look it
    # up through this host's DNS, and the token would leave (an answer to its question refuses it as well).
    named = [entry for entry in found if (entry.get("target") or {}).get("host")]
    needles = canary_names(record) if named else None  # read once for all of them
    for entry in named:
        if carries_canary(needles, entry["target"]["host"]):
            entry["target"] = None
    return found


def blocked(record, runs=None, limit=BLOCKED_LIMIT, tail=BLOCKED_TAIL):
    """What the running sandbox RECORD (run.json with "directory") and its MCP servers, helpers and team members
    (net.related_runs of RUNS, the running ones) refused, newest first: equal refusals (the same question, or the same
    kind and target) as one entry with their count and the newest time. Each entry: time, run, kind (BLOCKED_KINDS),
    what, reason, process, rule, ruleset, question (its ID, when one was asked), question_kind, target (a destination
    `net allow` takes: {"host"}, {"tcp"} or {"address"}), why (plain words, and what to do) and actions
    (blocked_actions)."""
    runs = net().running() if runs is None else runs
    members = [(record.get("run"), record)] + [(name, other) for name, other in net().related_runs(runs, record)
                                               if isinstance(other, dict) and other.get("directory")]
    entries = []
    for name, member in members:
        try:
            entries += blocked_of_run(str(name), member, tail)
        except OSError:
            continue
    grouped = {}
    for entry in sorted(entries, key=lambda e: e["time"], reverse=True):
        key = (entry["run"], "q", entry["question"]) if entry["question"] else \
            (entry["run"], entry["kind"], entry["what"])
        known = grouped.get(key)
        if known is None:
            grouped[key] = entry
            continue
        known["count"] += 1
        for field in ("process", "rule", "ruleset", "target", "question_kind"):  # the question's file has more
            if not known.get(field) and entry.get(field):
                known[field] = entry[field]
        if entry["source"] == "approvals":  # the question's own refusal says what it was asked about
            known["kind"], known["question_kind"] = entry["kind"], entry["question_kind"]
            known["what"] = entry["what"]
    result = sorted(grouped.values(), key=lambda e: e["time"], reverse=True)[:limit]
    by_run = {name: member for name, member in members}
    widest = policy_scope()  # (with a policy file, read once: it loads the launcher)
    for entry in result:
        entry["why"] = blocked_why(entry)
        entry["actions"] = blocked_actions(entry, by_run.get(entry["run"], record), widest)
    return result


def decided(record):
    """The decisions the running sandbox RECORD remembers for the run, and the requests refused for now because
    nobody answered (its supervisor's control op decide)."""
    return net().ask(record["directory"], {"op": "decide", "action": "list"})


def answered_question(ident, runs=None):
    """(run, record, question with its "result") of the answered question IDENT of a running sandbox, or None."""
    matches = [entry for entry in questions(runs, answered=True) if entry[2].get("id") == ident
               and isinstance(entry[2].get("result"), dict)]
    if len(matches) > 1:
        raise ValueError(f"{shown(ident)} names questions of several sandboxes "
                         f"({', '.join(shown(m[0]) for m in matches)})")
    return matches[0] if matches else None


def mark_changed(record, ident, decision=None, forgotten=False, scope="run"):
    """What the run decides now about its answered question IDENT, kept beside it (its .done) for the lists: DECISION
    (allow or deny, for the run) after allow|deny ID, or FORGOTTEN after ask-again ID (its next request is asked anew).
    The run's own decision is the supervisor's (redecide); this only keeps the lists true to it."""
    path = Path(record["directory"]) / "approvals" / f"{ident}.done"
    try:
        result = json.loads(path.read_text()[:1 << 16])
    except (OSError, ValueError, RecursionError):
        result = {}
    result = result if isinstance(result, dict) else {}
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if forgotten:
        result.update(forgotten=True, changed=stamp)
    else:
        result.update(decision=decision, scope=scope, reason="answered", changed=stamp)
        result.pop("forgotten", None)
        result.pop("revoked", None)  # (allowed again after a net revoke: it holds again)
    temporary = path.with_name(f".{path.name}.{os.getpid()}-{threading.get_ident()}")
    with contextlib.suppress(OSError):
        temporary.write_text(json.dumps({**result, "id": ident}))
        os.replace(temporary, path)


def mark_taken_back(record, hosts=(), targets=(), networks=()):
    """`net revoke` took HOSTS (names), TARGETS (TCP "ADDRESS:PORT") or NETWORKS (--allow) back from the running
    sandbox RECORD: each answered question of the run that allowed one of them is marked so in its .done ("revoked"),
    so that no end of the run reads it back as given (keep.remember_left trusts the .done files: review 2026-12-21 r1
    H1, a revoked address came back at every end of the session). Never raises; the ids marked."""
    hosts = {str(h).lower().rstrip(".") for h in hosts or ()}
    targets = {t["tcp"] for t in (tcp_target(v) for v in targets or ()) if t}
    nets = []
    for value in networks or ():
        with contextlib.suppress(ValueError):
            nets.append(ipaddress.ip_network(str(value), strict=False))
    marked = []
    directory = Path(record.get("directory") or "") / "approvals"
    try:
        paths = sorted(directory.glob("*.done"))[:4096]
    except OSError:
        return marked
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    for path in paths:
        try:
            result = json.loads(path.read_text()[:1 << 16])
            question = json.loads(path.with_suffix(".json").read_text()[:1 << 16])
        except (OSError, ValueError, RecursionError):
            continue
        if not isinstance(result, dict) or not isinstance(question, dict) or result.get("decision") != "allow" or \
                result.get("revoked"):
            continue
        target = question_target(question) or {}
        named = str(result.get("name") or "").lower().rstrip(".")
        hit = bool(hosts) and (target.get("host") in hosts or named in hosts)
        if not hit and target.get("tcp"):
            hit = target["tcp"] in targets
            if not hit and nets:
                with contextlib.suppress(ValueError):
                    address = ipaddress.ip_address(target["tcp"].rpartition(":")[0].strip("[]"))
                    hit = any(address in net_ for net_ in nets)
        if not hit:
            continue
        temporary = path.with_name(f".{path.name}.{os.getpid()}-{threading.get_ident()}")
        with contextlib.suppress(OSError):
            temporary.write_text(json.dumps({**result, "revoked": stamp}))
            os.replace(temporary, path)
            marked.append(path.stem)
    return marked


def redecide(ident, action, runs=None, out=print, mark=True):
    """Change what a running sandbox decided about its answered (or unanswered) question IDENT for the rest of the
    run: ACTION allow or deny (for the run), or forget (its next request is asked again). Through the supervisor's
    control op decide, which holds the security mode's and the policy's caps; only the human reaches it."""
    if action not in ("allow", "deny", "forget"):
        raise ValueError("allow, deny or forget")
    found, forget_later = answered_question(ident, runs), None
    if found is None:
        raise ValueError(f"no answered question {shown(ident)} of a running sandbox; see sandbox-ai approvals history")
    name, record, question = found
    if record.get("mcp") and not record.get("pid"):
        raise ValueError(f"{shown(name)} is an MCP server of its own: its decisions last until it stops "
                         "(sandbox-ai mcp stop) and cannot be changed during its run")
    if action == "allow" and widest_answer(question, record, policy_scope()) == "once":
        if ask_again_offered(name, ident, "approves at most once"):
            return redecide(ident, "forget", runs, out, mark)
        raise ValueError(f"{shown(name)} approves at most once (its security mode or the administrator's policy): "
                         f"ask again (sandbox-ai approvals ask-again {shown(ident)}) and answer the next question")
    try:
        answer = net().ask(record["directory"], {"op": "decide", "action": action, "question": ident})
    except ValueError as exc:  # (the supervisor's own "at most once ... ask again": offered as above)
        if action == "allow" and "approvals ask-again" in str(exc) and ask_again_offered(name, ident, "allows it once"):
            return redecide(ident, "forget", runs, out, mark)
        raise
    notes = [note for note in answer.get("notes") or [] if isinstance(note, str)]
    if mark and action in ("deny", "forget"):
        # An allowed name: what its answer opened is closed again, as the supervisor does for a connection (the
        # name's pin and its addresses are the host's to take back: its note only said that they stay).
        closed = take_name_back(record, question, answer)
        if closed:
            notes = [note for note in notes if not note.startswith(NAME_STAYS)] + [closed]
    if mark:
        mark_changed(record, ident, action if action != "forget" else None, forgotten=action == "forget")
    earlier = question.get("result") if isinstance(question.get("result"), dict) else {}
    if action in ("deny", "forget") and earlier.get("decision") == "allow" and earlier.get("scope") == "always":
        # This run only: the project keeps it for its later starts - said, with how to take that back (r1 L5).
        target = question_target(question) or {}
        entry = earlier.get("name") or target.get("host") or target.get("tcp") or "ENTRY"
        notes.append(f"still allowed always for this project (its later starts): sandbox-ai approvals forget "
                     f"{shlex_quote(str(record.get('workspace') or 'PROJECT'))} {shlex_quote(str(entry))} (the app's "
                     "Remembered: Forget)")
        if record.get("workspace") and entry != "ENTRY":
            forget_later = (str(record["workspace"]), str(entry))
    # What its session keeps for its next resume follows at once: an allow for the run in, a deny or forget out.
    result = question.get("result") if isinstance(question.get("result"), dict) else {}
    # (forget: only what an answer kept - net allow's release of the same target stays, r1 M2)
    # An allow opens what the run's decision opens (the address and the question's ports), never a name an earlier
    # answer carried (r2 L1); a deny or forget takes back what the earlier answer kept (its name too).
    kept_reply = {"decision": "allow", "scope": "run"} if action == "allow" else {**result, "scope": "run"}
    keep_for_resume(record, question, kept_reply, drop=action != "allow", answered_only=action == "forget")
    said = {"allow": "allowed for the rest of the run", "deny": "denied for the rest of the run",
            "forget": "forgotten: its next request is asked again" if answer.get("forgot") else
            "nothing was remembered for it: its next request is asked"}[action]
    out(f"{shown(name)}: {said}: {describe(question)}")
    for note in notes:
        out(f"  {shown(note, 1000)}")
    if forget_later and net().fixes_module().step_asked(
            "forget it for the project's later starts too",
            ["sandbox-ai", "approvals", "forget", *forget_later]):  # (what the note named, done here: round 9)
        if forget(*forget_later):
            out(f"forgot {shown(forget_later[1])} for {shown(forget_later[0], 1000)}; it applies from the next start")
    return answer


def ask_again_offered(name, ident, why):
    """An allow for the run that NAME's run cannot keep (WHY: it approves at most once): its question asked again
    instead - what the refusal named (`approvals ask-again ID`), asked once on a terminal, --fix unasked (round 9).
    True: go on with the ask-again."""
    return net().fixes_module().step_asked(f"{shown(name)} {why}: ask it again",
                                           ["sandbox-ai", "approvals", "ask-again", str(ident)])


NAME_STAYS = "the name stays pinned"  # the start of the supervisor's note (runtime.ApprovalBroker.control)


def take_name_back(record, question, answer):
    """After deny or ask-again on the lookup QUESTION that was allowed (the run's decision ANSWER["was"], or the
    question's recorded result): the name unpinned and its addresses closed for the running sandbox RECORD
    (`sandbox-ai net revoke RUN --allow-host NAME`: no lookup; an address another allowed name needs stays). The note
    that says so, or why it stays; None when there is nothing to take back (no lookup, not allowed, not pinned by an
    answer of this run: a name of the start's own options is not this question's to close)."""
    was = answer.get("was") if isinstance(answer.get("was"), dict) else {}
    result = question.get("result") if isinstance(question.get("result"), dict) else {}
    if "allow" not in (was.get("decision"), result.get("decision")):
        return None
    host = question_target(question).get("host") if question.get("kind") == "dns" and question_target(question) \
        else None
    if question.get("kind") == "connect":
        # A connection allowed by its NAME ("Allow the name"), or whose "Allow always" released the name for the run
        # (release_remembered, recorded as released from this question): that name is what the answer opened (r2 M1,
        # r3 H2: Undo and Deny said "Undone."/"denied" while the name stayed pinned and open).
        named = result.get("name") or was.get("name")
        if not (isinstance(named, str) and HOST.fullmatch(named)):
            named = next((value for value, entry in released_from_questions(record).items()
                          if entry.get("question") == question.get("id") and not entry.get("domain")
                          and HOST.fullmatch(value)), None)
        host = named
    if not host:
        return None
    if host not in net().remembered(record):
        return None
    said, lines = [], []
    try:
        status = net().main(["revoke", str(record.get("run")), "--allow-host", host], out=lines.append,
                            err=said.append)
        why = f" ({shown(' '.join(said), 300)})" if status != 0 and said else ""
    except (ValueError, OSError) as exc:
        status, why = 1, f" ({shown(exc, 300)})"
    if status == 0:
        LOG.info("approvals", f"{shown(record.get('run'))}: {shown(host)} unpinned and closed again (its allowed "
                              f"lookup, question {shown(question.get('id'), 80)}, was taken back)")
        kept = [line for line in lines if "stays open until it ends" in str(line)]  # (no proxy: the kernel refused)
        return (f"{host} is no longer pinned and its addresses are closed again (" + (
            "a connection open now to them stays open until it ends)" if kept else
            "a connection open now to them ends too)"))
    return (f"{host} stays pinned and its addresses open{why}: sandbox-ai net revoke {record.get('run')} --allow-host "
            f"{host} takes them back")


# --- "Allow always" for a request a ruleset holds: an exception rule in a ruleset of your own -------------------
#
# Each ruleset decides on its own and the strictest decision wins: a rule in another ruleset cannot widen what one
# asks or denies. So the exception goes into the ruleset that held the request, never into a preset's or anyone
# else's file: your own rules.json is changed in place (the running start reads it again: sandbox-ai rules reload),
# the project's own ruleset (the project file's "rules", which a board start passes as a copy) in the trusted project
# file (net.keep_in_project's checks: the next start has it), and any other file (a preset's, someone else's) is
# copied to a file of your own with the exception - which a start uses only in its place.

OWN_RULES_DIR = "rules"  # ~/.config/sandbox-ai/rules/: the copies with your exceptions


def reload_rules(record):
    """The running start RECORD reads its HTTP rules anew (sandbox-ai rules reload): None when done, else why not."""
    try:
        spec = importlib.util.spec_from_file_location("sandbox_ai_rules_for_approvals", HERE / "rules_cmd.py")
        rules = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rules)
        rules.reload(record.get("run"), lambda line: None, False)
        return None
    except (ValueError, OSError) as exc:
        return str(exc) or type(exc).__name__


def config_dir():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai"


def exception_rule(entry):
    """The allow rule for the request or tool call ENTRY (a Blocked entry or a question): exactly its method, host and
    path, or its MCP server and tool."""
    import hashlib
    kind = entry.get("question_kind") or entry.get("kind")
    stamp = time.strftime("%Y-%m-%d")
    if kind == "http":
        method, url = entry.get("method"), entry.get("url")
        if not (method and url):
            method, _, url = str(entry.get("what") or "").partition(" ")
        parts = urllib.parse.urlsplit(str(url))
        host, raw = (parts.hostname or "").lower(), parts.path or "/"
        if not HOST.fullmatch(host) or not re.fullmatch(r"[A-Z]{1,20}", str(method or "")):
            raise ValueError("not a request sandbox-ai can name exactly (method, host, path)")
        # The path as a rule reads it (decoded, dot segments and ;parameters resolved: runtime.normal_path): the raw
        # one would be decoded on loading, so /v1/%2A%2A became the pattern /v1/** and allowed every path below.
        rt = runtime()
        path = rt.normal_path(raw) or "/"
        if "*" in path or rt.ambiguous_path(raw) or (rt.normal_path(path) or "/") != path:
            raise ValueError("its path holds a * (encoded or not), a dot segment or more than one encoding, which a "
                             "rule would read otherwise: write that rule yourself")
        ident = "allowed-" + hashlib.sha256(f"{method} {host}{path}".encode()).hexdigest()[:8]
        return {"id": ident, "host": host, "methods": method, "path": path, "decision": "allow",
                "reason": f"allowed always for this project ({stamp}, sandbox-ai approvals)"}, "http"
    if kind == "mcp":
        server, tool = entry.get("server"), entry.get("tool")
        if not (server and tool):
            match = re.match(r"MCP tool ([A-Za-z0-9_-]{1,32})/([^ ]{1,128})", str(entry.get("what") or ""))
            server, tool = match.groups() if match else (None, None)
        if not (server and tool) or not re.fullmatch(r"[A-Za-z0-9_.:/-]{1,128}", str(tool)):
            raise ValueError("not a tool call sandbox-ai can name exactly (server, tool)")
        ident = "allowed-" + hashlib.sha256(f"{server} {tool}".encode()).hexdigest()[:8]
        return {"id": ident, "server": server, "tool": tool, "decision": "allow",
                "reason": f"allowed always for this project ({stamp}, sandbox-ai approvals); every call of this tool"
                }, "mcp"
    raise ValueError("only HTTP requests and MCP tool calls get an exception rule")


CATALOG_ASKS = LazyRegex(r"catalog \((?:mcp|hub):[a-z0-9][a-z0-9._-]{0,63}\)")  # launcher catalog_asks_ruleset's name


def ruleset_file(record, ruleset):
    """(path, how) of the ruleset named RULESET in the run RECORD: how is "own" (your rules.json), "project" (the
    project's own ruleset: its project file, or the board's copy of it) or "other" (a preset's, someone else's)."""
    name = str(ruleset or "")
    if name in ("project", ".sandbox-ai.json"):
        return None, "project"
    if name == "rules.json" or CATALOG_ASKS.fullmatch(name):
        # (a catalog's default question - launcher catalog_asks_ruleset - has no file: your rules.json's exception for
        # the tool by its name takes the question back at the server's next start, security review G-03)
        return config_dir() / "rules.json", "own"
    sources = record.get("rules_sources") if isinstance(record.get("rules_sources"), dict) else {}
    files = [Path(path) for path in sources.get("files") or [] if isinstance(path, str)]
    base = re.sub(r" \([0-9]+\)$", "", name.removeprefix("--rules "))
    matching = [path for path in files if path.name == base]
    if not name.startswith("--rules ") or len(matching) != 1:
        raise ValueError(f"the ruleset {shown(name)} is no file of this run sandbox-ai can name (the policy's, the "
                         "security mode's and --allow-http hold as they are)")
    path = matching[0]
    board_copies = config_dir() / "app" / "rules"
    if path.parent == board_copies and re.fullmatch(r"[0-9a-f]{64}\.json", path.name):
        return path, "project"  # a board start passes the project's ruleset as this copy
    own = config_dir() / OWN_RULES_DIR
    if path.parent == own or path.parent.parent == own and re.fullmatch(r"[0-9a-f]{16}", path.parent.name):
        return path, "own"
    return path, "other"


def copy_folder(path):
    """The folder below OWN_RULES_DIR of the copies of the ruleset PATH (another's): a hash of its full path."""
    import hashlib
    return hashlib.sha256(os.path.abspath(str(path)).encode()).hexdigest()[:16]


def with_exception(document, section, rule):
    """DOCUMENT (a ruleset) with RULE first in SECTION (the first rule that matches decides within a ruleset);
    the same rule there already: unchanged (None)."""
    document = dict(document) if isinstance(document, dict) else {"version": 1}
    rules = list(document.get(section) or [])
    if any(isinstance(r, dict) and r.get("id") == rule["id"] for r in rules):
        return None
    document.setdefault("version", 1)
    document[section] = [rule] + rules
    return document


def write_ruleset(path, document):
    path = Path(path)
    if path.is_symlink():
        raise ValueError(f"{path} is a symlink; refusing to write through it")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}-{os.urandom(4).hex()}.tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(json.dumps(document, indent=2) + "\n")
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def rule_exception(record, entry, write=False):
    """"Allow always" for the request or tool call ENTRY (a Blocked entry, or a question) of the running sandbox
    RECORD: what changes ({"rule", "section", "ruleset", "where", "path", "changes", "applies"}) and, with WRITE, the
    change made. Refused where the administrator's policy or the run's security mode approves less than always."""
    if policy_scope() != "always":
        raise ValueError(f"the administrator's policy approves at most for {policy_scope()}: nothing is allowed always")
    if answer_cap(record) != "always":
        mode = record["mode"].get("name") if isinstance(record.get("mode"), dict) else None
        raise ValueError(f"the security mode {shown(str(mode or ''))} approves at most for {answer_cap(record)}: "
                         "nothing is allowed always")
    ruleset = entry.get("ruleset")
    if not ruleset:
        raise ValueError("no ruleset held it")
    rule, section = exception_rule(entry)
    path, how = ruleset_file(record, ruleset)
    plan = {"rule": rule, "section": section, "ruleset": ruleset, "where": how}
    if how == "own":
        try:
            document = json.loads(Path(path).read_text()) if Path(path).exists() else {"version": 1}
        except (OSError, ValueError, RecursionError) as exc:
            raise ValueError(f"{path}: {exc}") from None
        plan.update(path=str(path), changes=f"adds the rule {rule['id']} first in {path} (your own ruleset)",
                    applies="now: the running start reads its rulesets again (sandbox-ai rules reload), and every "
                            "later start" if not CATALOG_ASKS.fullmatch(str(ruleset)) else
                    "from the server's next start: the catalog asks no more about this tool (this run keeps asking: "
                    "allow it for the run as well)")
        if write:
            changed = with_exception(document, section, rule)
            if changed is not None:
                write_ruleset(path, changed)
            plan["written"] = changed is not None
            plan["reloaded"] = reload_rules(record)
    elif how == "project":
        project = record.get("workspace")
        plan.update(path=str(Path(str(project)) / ".sandbox-ai.json"),
                    changes=f"adds the rule {rule['id']} first to the project's own ruleset (\"rules\" of its "
                            ".sandbox-ai.json, trusted at once; the Board shows it in Approvals and rules)",
                    applies="from the project's next start; this run keeps its rules (allow it for the run as well)")
        if write:
            def change(document):
                updated = with_exception(document.get("rules") if isinstance(document.get("rules"), dict) else
                                         {"version": 1}, section, rule)
                if updated is None:
                    return []
                document["rules"] = updated
                return ["rules", rule["id"]]
            path_written, added = net().keep_in_project(record, [], change=change)
            plan["written"] = bool(added)
    else:
        # A folder of its own per original (its path's hash), the name kept: a copy of another x.json (another
        # preset's, someone else's) is never taken as the base of this one's, nor used in its place.
        copy = config_dir() / OWN_RULES_DIR / copy_folder(path) / Path(path).name
        try:
            original = json.loads(Path(path).read_text())
        except (OSError, ValueError, RecursionError) as exc:
            raise ValueError(f"{path}: {exc}") from None
        plan.update(path=str(copy), original=str(path),
                    changes=f"{path} is not yours (a preset's or someone else's) and stays as it is: a copy of it "
                            f"with the rule {rule['id']} first is written to {copy}",
                    applies=f"only where a start uses the copy in place of {Path(path).name} (--rules, or Approvals and "
                            "rules on the Board): a ruleset of yours beside it cannot widen what it decides")
        if write:
            existing = None
            with contextlib.suppress(OSError, ValueError):
                existing = json.loads(copy.read_text()) if copy.exists() else None
            changed = with_exception(existing if isinstance(existing, dict) else original, section, rule)
            if changed is not None:
                write_ruleset(copy, changed)
            plan["written"] = changed is not None
    return plan


def decide_again(found, decision, scope, out=print, private=False):
    """`approvals allow|deny ID` on a question FOUND (run, record, question) answered or refused already: what the run
    decided is changed for the rest of it (redecide); "allow --scope always" keeps it for the project too. PRIVATE: a
    lookup whose name points only at non-public addresses opens them (the human's choice, --private)."""
    name, record, question = found
    kind, ident = question.get("kind"), question.get("id")
    if decision == "deny":
        # (a deny for the rest of the run is what an answered question can still get: asked once on a terminal, --fix
        # its yes - dead-end round R15; it only narrows)
        if scope != "run" and not net().fixes_module().step_asked(
                f"question {shown(ident)} was answered or refused already: deny it for the rest of the run",
                ["sandbox-ai", "approvals", "deny", str(ident), "--scope", "run"]):
            raise ValueError(f"question {shown(ident)} was answered or refused already: deny it for the rest of the run "
                             "(--scope run); a name or address is blocked always while its question is open")
        redecide(ident, "deny", out=out)
        return 0
    if scope == "once" and not net().fixes_module().choice_asked(
            f"question {shown(ident)} was answered or refused already, so once is no more: allow it for the rest of "
            "the run instead"):  # (it widens: the human's choice, No first - dead-end round R15)
        raise ValueError(f"question {shown(ident)} was answered or refused already: allow it for the rest of the run "
                         f"(--scope run), or let it be asked again: sandbox-ai approvals ask-again {shown(ident)}")
    scope = "run" if scope == "once" else scope
    target = question_target(question)
    if kind == "dns" and target and canary_in_name(record, target["host"]):
        # `net allow --allow-host` looks the name up through this host's DNS: the token would leave.
        raise ValueError(f"{shown(target['host'])} carries a canary token of the run: it is never looked up")
    if scope == "always" and answer_cap(record, policy_scope()) != "always":
        # Checked before anything is written: the exception rule or the project file would keep it.
        raise ValueError(f"{shown(name)}: its security mode or the administrator's policy keeps no answer always; "
                         f"allow it for the run (--scope run)" + (" if they allow that" if answer_cap(
                             record, policy_scope()) == "once" else ""))
    if kind == "dns":
        if not target:
            raise ValueError(f"{shown(question.get('name'))} is no host name")
        host = target["host"]
        # As an answer to the open question opens it (answer()): the agent chose the name, which may resolve to this
        # host, the LAN or a VPN - only its public addresses are opened, looked up past no VPN of the run. "Always"
        # is remembered as such an answer is (approved.json: public addresses at every later start), never kept as
        # the project's own --allow-host, which every later start would open whatever the name resolves to then.
        try:
            resolved = name_lookup(host, record, ident=ident, kept="it stays as the run decided")
        except NoSuchName as missing:  # nothing to open: it stays as the run decided (refused)
            out(f"{shown(name)}: {shown(str(missing), 300)} - nothing was opened, it stays as the run decided "
                f"(sandbox-ai approvals ask-again {shown(ident, 40)} asks again once it exists)")
            return 0
        try:
            addresses = public_addresses(host, resolved)
        except NonPublic as exc:  # (the human's choice: --private, or a yes on a terminal - dead-end round R06)
            if not private_asked(exc, host, private):
                raise NonPublic(f"{exc}; {PRIVATE_CHOICE}") from None
            addresses = list(resolved)
        if len(addresses) < len(resolved):
            out(f"  not opened (not public): {', '.join(shown(a, 60) for a in resolved if a not in addresses)}")
        status = net().main(["allow", str(record.get("run")), "--allow-host", host], out=out,
                            resolver=lambda hosts: {name: list(addresses) for name in hosts}, err=out)
        if status == 0 and scope == "always":
            remember(record["workspace"], host=host, details={
                "question": ident, "kind": kind, "verified": "lookup",
                "asked": what({**question, "remembers": None})[:300]})
            out(f"{shown(name)}: {shown(host)} is allowed always for this project (its public addresses, looked up "
                f"at every start; sandbox-ai approvals forget)")
        with contextlib.suppress(ValueError, OSError):
            redecide(ident, "forget", out=lambda line: None, mark=False)
        if status == 0:
            mark_changed(record, ident, "allow", scope=scope)
        return status
    if scope == "run":
        redecide(ident, "allow", out=out)
        return 0
    if kind in ("http", "mcp"):
        plan = rule_exception(record, {**question, "question_kind": kind}, write=True)
        out(f"{shown(name)}: {plan['changes']}; applies {plan['applies']}")
        if plan.get("reloaded"):
            out(f"  not reloaded: {shown(plan['reloaded'], 500)}")
        redecide(ident, "allow", out=out)
        return 0
    if kind == "connect" and target:
        status = net().main(["allow", str(record.get("run")), "--allow-tcp", target["tcp"], "--keep"], out=out,
                            err=out)
        with contextlib.suppress(ValueError, OSError):
            redecide(ident, "forget", out=lambda line: None, mark=False)
        if status == 0:
            mark_changed(record, ident, "allow", scope="always")  # (--keep: the project's own --allow-tcp)
            if record.get("workspace"):  # one excludes the other, as remember() has it for a name (r5 L1)
                with contextlib.suppress(OSError, ValueError):
                    unblock(record["workspace"], target["tcp"])
        return status
    raise ValueError(f"a {shown(kind, 20)} question is allowed at most for the run (--scope run)")


def unblock(workspace, tcp):
    """TCP ("IP:PORT") is no longer blocked always for the project WORKSPACE (it was allowed always since)."""
    with approved_store() as data:
        entry = data.get(str(Path(workspace).resolve()))
        values = entry.get("blocked_tcp") if isinstance(entry, dict) else None
        if isinstance(values, list) and tcp in values:
            entry["blocked_tcp"] = [v for v in values if v != tcp]
            if isinstance(entry.get("details"), dict):
                entry["details"].pop(detail_key("blocked_tcp", tcp), None)


def decide_kind(record, request):
    """The supervisor's control op decide-kind (RunDecisions) for the run RECORD: REQUEST ({"action": "list"} or
    {"action": "set", "category", "value"}); its answer."""
    return net().ask(record["directory"], {"op": "decide-kind", **request})


def keep_checked(record, write=False):
    """Before a decision is kept for the project: ValueError unless the administrator's policy lets what is decided
    during a run be kept for later starts (max_approval_scope always, as net allow --keep) and the run's project file
    can be written (trusted as it is, or none yet). Nothing is written."""
    widest = policy_scope()
    if widest != "always":
        raise ValueError(KEEP_ONCE.format(widest=SCOPE_WORDS.get(widest, widest)))
    net().keep_in_project(record, [], write=False)


def keep_decisions(record, pairs, out=print):
    """Write `--decide KEY=VALUE` for each of PAIRS ([(KEY, VALUE)]) into the project file of the run RECORD
    (net.keep_in_project: trusted as written; the later of one key wins at a start) and say what was written."""
    tokens = [word for key, value in pairs for word in ("--decide", f"{key}={value}")]
    name = shown(record.get("run") or "?", 80)
    made = net().new_project_file_note(record)
    path, added = net().keep_in_project(record, tokens)
    if added:
        out(f"{name}: kept in {shown(path, 300)} (trusted): {' '.join(added)}{made} - every later start of this "
            f"project decides it without asking (sandbox-ai approvals kinds {shlex_quote(str(record.get('run') or 'RUN'))} "
            "KEY=ask takes it back for the run; "
            "take the option out of the file to take it back for good)")
    else:
        out(f"{name}: {shown(path, 300)} already has it")
    return added


def answer_kind(ident, decision, runs=None, out=print, host=False, keep=False, **options):
    """`approvals allow|deny ID --all-of-kind`: the answer DECISION to question IDENT (when it is still open: as the
    human's own, for the run) and to every other question of its kind - the open ones now, the rest of the run
    through the supervisor's decision for the kind (what --decide CATEGORY=allow|deny sets at the start). Refused
    before anything is answered where it cannot hold: a question of no kind, a known malicious package, an allow
    under a policy that approves once. HOST: the kind of the push's or write's host only (pushes@HOST: its questions
    and the rest of the run); KEEP (with HOST): also written into the run's project file (--decide pushes@HOST=...)."""
    if decision not in ("allow", "deny"):
        raise ValueError("allow or deny")
    if keep and not host:
        raise ValueError(KEEP_HOST_ONLY)
    found = [entry for entry in questions(runs, answered=True, late=True) if entry[2].get("id") == ident]
    if not found:
        raise ValueError(f"{NO_OPEN_QUESTION}{ident}; see sandbox-ai approvals list")
    if len(found) > 1:
        raise ValueError(f"{shown(ident)} names questions of several sandboxes ({', '.join(shown(m[0]) for m in found)})")
    name, record, question = found[0]
    category = question_category(question)
    if category is None:
        raise ValueError(NO_KIND if not malicious_package(question) else
                         "a known malicious package is never covered by a decision for its kind: answer its own "
                         "question (an allow covers that one download only)")
    if decision == "deny" and category in GUARD_NO_DENY:
        raise ValueError(ADDRESS_NAMES_NO_DENY)
    if decision == "allow" and policy_scope() == "once":
        raise ValueError(KIND_ONCE)
    if record.get("orphaned"):
        raise ValueError(f"{shown(name)} is orphaned: nothing supervises it, so nothing can be decided for its kind")
    if host:
        where = question_host(question) if category == DECIDE_SCOPED or category in GUARD_CATEGORIES else None
        if where is None:
            raise ValueError(f"--host: only a push or a publishing write to a host a decision can name has one "
                             f"(pushes@HOST), and a question of the URL guard ({', '.join(GUARD_CATEGORIES)}); "
                             f"{shown(ident)} is {'of no such kind' if category != DECIDE_SCOPED else 'to none'}")
        category = f"{category}@{where}"
    if keep:
        keep_checked(record)  # (before anything changes: a --keep that cannot be done answers nothing)
    if answerable(question):
        answer(ident, decision, "run", runs=runs, out=out, **options)
    value = guard_value(question, category.partition("@")[0], decision) if category.partition("@")[0] in GUARD_CATEGORIES \
        else decision
    changed = decide_kind(record, {"action": "set", "category": category, "value": value})
    more = changed.get("answered") or 0
    out(f"{shown(name)}: {category}={value} for the rest of this run"
        + (f"; {more} more open question{'' if more == 1 else 's'} of its kind answered {decision}" if more else "")
        + f" (sandbox-ai approvals kinds {shown(record.get('run') or name, 80)} {category}=ask takes it back)")
    if keep:
        try:
            keep_decisions(record, [(category, value)], out)
        except (OSError, ValueError) as exc:  # (it holds for the run: said, not undone)
            out(f"{shown(name)}: not kept for the project's later starts: {shown(exc, 400)}")
    return changed


ALL_LEFT = {"browser": "a page to open is answered on its own: allowing it opens it in your browser",
            "canary": "a canary's alarm is answered on its own: it says that something read a decoy"}
ALL_LEFT_MALICIOUS = "a known malicious package version is answered on its own (an allow covers that one download only)"


def left_to_human(question):
    """Why an allow of every open question leaves QUESTION to the human (a page to open, a canary's alarm, a known
    malicious package: each is answered on its own), or None."""
    if malicious_package(question):
        return ALL_LEFT_MALICIOUS
    return ALL_LEFT.get(question.get("kind"))


ONLY_LIMIT = 500  # question IDs one `--all --only` names


def answer_all(decision, run=None, scope=None, out=print, as_json=False, only=None):
    """`approvals allow|deny --all [--run RUN] [--scope S] [--json]`: every question that is open now (those nobody
    answered in time and the answered ones are not: answer them one by one) of the sandbox RUN (its name, start or run
    id), else of every sandbox, answered as `approvals allow|deny ID --scope S` answers it - the caps of its kind,
    the run's security mode and the administrator's policy as for each. An allow leaves a canary's alarm, a page to
    open and a known malicious package to the human (skipped, said). One that cannot be answered (answered meanwhile,
    refused by a cap) is counted as failed and the others go on; status 1 then. The default SCOPE: once for an allow
    (the narrowest), run for a deny. Returns the exit status; says the count, as JSON with AS_JSON."""
    if decision not in ("allow", "deny"):
        raise ValueError("allow or deny")
    scope = scope or ("once" if decision == "allow" else "run")
    if scope not in SCOPES:
        raise ValueError("--scope once, run or always")
    widest = policy_scope()
    if decision == "allow" and SCOPES.index(scope) > SCOPES.index(widest):
        raise ValueError(f"the administrator's policy allows answers up to --scope {widest}")
    # The pairs, never one dict of them: an MCP server's run and its state directory ask under one name (asking_runs),
    # and a dict kept the second alone - Allow all and Deny all left the questions of its proxy open, unsaid.
    runs = asking_runs()
    if run is not None:
        chosen = net().choose(dict(runs), run, command=f"approvals {decision} --all")
        wanted = next(key for key, record in runs if record is chosen)
        runs = [(key, record) for key, record in runs if key == wanted]
    answered, skipped, failed = [], [], []
    for name, record, question in questions(runs):
        ident = question.get("id")
        if only is not None and ident not in only:
            continue  # (one the human was not shown: it stays open)
        item = {"id": ident, "sandbox": shown(name, 80), "kind": shown(question.get("kind"), 20),
                "question": shown(describe(question), 300)}
        why = left_to_human(question) if decision == "allow" else None
        if why:
            skipped.append({**item, "why": why})
            continue
        lines = []
        try:
            reply = answer(ident, decision, scope, runs=runs, out=lines.append)
        except (ValueError, OSError) as exc:
            failed.append({**item, "error": shown(exc, 500)})
            continue
        given = reply.get("scope") if isinstance(reply, dict) else scope
        answered.append({**item, "scope": given if given in SCOPES else scope})
    LOG.info("approvals", f"{decision} --all{f' --run {shown(run, 80)}' if run else ''} (scope {scope}): "
                          f"{len(answered)} answered, {len(skipped)} left to the human, {len(failed)} failed")
    if as_json:
        out(json.dumps({"decision": decision, "scope": scope, "answered": len(answered), "questions": answered,
                        "skipped": skipped, "failed": failed}, indent=2))
        return 1 if failed else 0
    for item in answered:
        out(f"{item['sandbox']}: {decision} ({item['scope']}): {item['question']}")
    for item in skipped:
        out(f"{item['sandbox']}: left to you ({item['kind']}): {item['question']} - {item['why']}")
    for item in failed:
        print(f"sandbox-ai approvals: {item['id']}: {item['error']}", file=sys.stderr)
    if not (answered or skipped or failed):
        out("no open question")
        return 0
    out(f"{decision} ({scope}): {len(answered)} answered" + (f", {len(skipped)} left to you" if skipped else "")
        + (f", {len(failed)} not answered" if failed else ""))
    return 1 if failed else 0


def kinds(record, settings=(), out=print, as_json=False, keep=False):
    """`approvals kinds [RUN] [CATEGORY=VALUE ...]`: the decisions per kind of the running sandbox RECORD, after the
    SETTINGS ("category=value" words; pushes@HOST=VALUE for the pushes to one host) are set. KEEP: each setting is
    also written into the run's project file as `--decide KEY=VALUE` (only those for one host)."""
    pairs = []
    for word in settings:
        category, equals, value = str(word).partition("=")
        if not equals or not decide_key_valid(category) or not (
                runtime().decide_value_ok(runtime().decide_split(category)[0], value)
                or value == "default" and runtime().decide_split(category)[0] in (
                    *GUARD_CATEGORIES, *getattr(runtime(), "DECIDE_LIMITS", {}))):
            raise ValueError(f"{shown(word, 100)}: CATEGORY=VALUE with CATEGORY one of {', '.join(DECIDE_CATEGORIES)} "
                             "or KIND@HOST for pushes and the URL guard's kinds (a DNS name in lower case) and VALUE "
                             "ask, allow or deny; proxy-requests: deny, ask, allow-inner, allow; embedded-urls: "
                             "report, ask, block, allow; relays: deny, ask, allow; exfil: deny, ask, allow, allow-oob; "
                             "untrusted-certs: deny (the failure is mirrored), ask, allow (a certificate of the session "
                             "CA), allow-logins (that, and the proxy adds the host's logins and keys); revocation: soft (a revoked certificate fails, an unknown status passes), hard (an unknown status fails too), "
                             "off (the CA is not asked); address-names: ask, allow (any new name on an opened "
                             "address passes, recorded); parse-safety: on, off (a request the proxy cannot read one "
                             "way only goes on as it came: unread by the secret guard, canaries, push check); "
                             "canaries: block, report (a canary token leaving passes, reported); xss, sqli, path-traversal, command-injection, destructive-http, destructive-sql: allow, "
                             "report, ask, block, then optionally +except=SUBRULE[:ask] or +allow=LABEL,...; "
                             "test-actions: all, none or ids; proxy-connections: the connections the proxy serves "
                             "at once, 16 to 65536 (512 without a setting); default: the kind as without a setting")
        forbidden, unreadable = policy_forbid_decide_safe()
        held = runtime().decide_forbidden(forbidden, category, value)
        if held and unreadable:
            raise ValueError(f"{shown(word, 100)}: " + POLICY_UNREADABLE.format(why=unreadable))
        if held:
            raise ValueError(f"{shown(word, 100)}: the administrator's policy forbids loosening {held} (forbid_decide)")
        pairs.append((category, value))
    if keep:
        if not pairs or any("@" not in key and runtime().decide_split(key)[0] not in (*GUARD_CATEGORIES, "test-actions")
                            for key, _ in pairs):
            raise ValueError(KEEP_HOST_ONLY)
        keep_checked(record)  # (before anything changes: a --keep that cannot be done sets nothing)
    changed, answered_now, warnings = {}, 0, []
    for category, value in pairs:
        changed = decide_kind(record, {"action": "set", "category": category, "value": value})
        answered_now += changed.get("answered") or 0
        if isinstance(changed.get("warning"), str):  # (what now goes to an unverified server: untrusted_warning)
            warnings.append(shown(changed["warning"], 1000))
            print(f"sandbox-ai approvals: warning: {warnings[-1]}", file=sys.stderr)
    current = (changed or decide_kind(record, {"action": "list"})).get("decide") or {}
    result = {category: current.get(category, runtime().GUARD_DEFAULTS.get(category, "ask"))
              for category in DECIDE_CATEGORIES if category != "test-actions" or "test-actions" in current}
    result.update({key: value for key, value in sorted(current.items()) if "@" in key and decide_key_valid(key)})
    result.update({key: current[key] for key in getattr(runtime(), "DECIDE_LIMITS", {}) if key in current})
    kept = []
    if keep:
        try:
            keep_decisions(record, pairs, kept.append)
        except (OSError, ValueError) as exc:  # (it holds for the run: said, not undone)
            kept.append(f"not kept for the project's later starts: {shown(exc, 400)}")
    if as_json:
        # (what the app's window needs beside the decisions: what the policy holds back, how long an answer may hold)
        forbidden, unreadable = policy_forbid_decide_safe()
        try:
            scope = policy_scope()
        except (OSError, ValueError):
            scope = "once"
        # (the run's pentest profile, where it has one: what it sets reads as decisions for its scope in "effective")
        profile = (decide_kind(record, {"action": "list"}) or {}).get("profile")
        out(json.dumps({"decide": result, "answered": answered_now, "forbidden": forbidden,
                        "max_scope": scope, **({"policy_unreadable": unreadable} if unreadable else {}),
                        **({"profile": profile, "profile_state": profile_state(profile),
                            "effective": runtime().profile_view(current, profile)} if profile else {}),
                        **({"kept": kept} if keep else {}), **({"warnings": warnings} if warnings else {})}, indent=2))
        return result
    t = textout()
    t.pairs([(category, t.state(str(value))) for category, value in result.items()], out, indent=0)
    for line in kept:
        out(line)
    return result


_profiles_module = None


def profiles_module():
    """pentest_profiles.py (the profiles' store: built-in, kept, import and export), loaded once; it shares this module's
    runtime."""
    global _profiles_module
    if _profiles_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_pentest_profiles_for_approvals", HERE / "pentest_profiles.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module._runtime = runtime()
        _profiles_module = module
    return _profiles_module


UNSET = object()  # (an option of `approvals profile` that was not given: "none" is a value)
PROFILE_KEEP_HELP = ("--keep writes --pentest-profile NAME (with --pentest-scope, --pentest-rate and --pentest-window as "
                     "they are now) into the run's project file, trusted as written: every later start of the project "
                     "applies it. NAME is looked up at each start, among your own profiles and the built-in ones: editing "
                     "a kept profile changes those starts, so save a copy under a name of its own for a fixed one")


def profile_state(profile, now=None):
    """The state of the pentest PROFILE's window now: "active" (no window, or it is open), "before" or "after"."""
    return runtime().profile_window_state((profile or {}).get("window"), now)


def profile_summary(profile, now=None):
    """The lines that say what the pentest PROFILE is (None: the run has none): its name, scope, rate, window and where the
    window stands, and each decision it sets."""
    if profile is None:
        return ["no pentest profile is applied (sandbox-ai approvals profile RUN NAME applies one)"]
    window = profile.get("window")
    state = profile_state(profile, now)
    text = "none" if not window else " until ".join(f"{label} {window[label]}" for label in ("from", "until") if label in window)
    if window and state != "active":
        text += " - " + ("not open yet: its allowances are off until it opens" if state == "before"
                         else "closed: its allowances are off")
    lines, t = [f"pentest profile: {shown(profile['name'], 80)}"], textout()
    # (its facts and each decision it sets, aligned and wrapped at the terminal's width: cli tables 2026-12-30)
    t.wrapped_pairs([("scope", shown(", ".join(profile["scope"]) or "every host", 400)),
                     ("rate", "none" if not profile.get("rate") else
                      format(profile["rate"], "g") + " requests a second per target host"),
                     ("window", shown(text, 300)),
                     *([("all", "yes - every restriction of the connection proxy is lifted (--pentest-all); which "
                                "targets the run reaches stays as it is")] if profile.get("all") else []),
                     *((kind, t.state(str(value))) for kind, value in profile["decide"].items())], lines.append)
    return lines


ALL_PROFILE = "pentest-everything"  # what `approvals all RUN on` and --pentest-all apply
EVERY_HOST = ("all", "*", "none")  # `approvals all RUN on --scope all`: every host, the human's explicit word
ALL_NO_SCOPE = ("pentest-all not turned on: no scope - the run has no target of its own (--allow-tcp, --allow-net, "
                "--allow-domain) and no --pentest-scope; give one: sandbox-ai approvals all RUN on --scope PATTERNS "
                "(--scope all: every host)")


def all_scope(listed, given=None):
    """The scope (patterns; [] every host) pentest-all takes in a running sandbox (review of ARTEX r5: never every host
    unasked): GIVEN (--scope: "all" or "*" every host), else - LISTED, the supervisor's op pentest-profile list - the
    scope of the profile applied now, else the last one the run had (the start's --pentest-scope first), else the run's
    own targets without the model provider, --llm and keyed hosts. ValueError (naming --scope) where there is none."""
    if given is not None:
        text = ",".join(given) if isinstance(given, list) else str(given)
        return [] if text.strip().lower() in EVERY_HOST else profiles_module().override("scope", text)
    derived = (listed or {}).get("derived") or {}
    for found in (((listed or {}).get("profile") or {}).get("scope"), derived.get("kept"), derived.get("targets")):
        if isinstance(found, list) and found:
            return [str(pattern) for pattern in found]
    raise ValueError(ALL_NO_SCOPE)


def all_change(record, state=None, out=print, as_json=False, scope=None):
    """`approvals all [RUN] [on|off] [--scope PATTERNS]`: --pentest-all in a running sandbox - on applies the pentest
    profile "everything" (profile_change) for SCOPE, else for the scope all_scope derives, off takes a profile with "all"
    off (the run's own decisions stay), nothing shows it. ValueError says why not."""
    if scope is not None and state != "on":
        raise ValueError("--scope goes with on: sandbox-ai approvals all RUN on --scope PATTERNS")
    if state == "on":
        try:
            result = profile_change(record, ALL_PROFILE, scope=all_scope(None, scope) if scope is not None else UNSET,
                                    out=(lambda _line: None) if as_json else out, as_json=False)
        except ValueError as exc:
            # (no scope of its own: every host is the human's word - asked on a terminal, No first, never unasked;
            # dead-end round R06 - the refusal named `--scope all` to type)
            if str(exc) != ALL_NO_SCOPE or scope is not None or as_json or not net().fixes_module().choice_asked(
                    f"{shown(record.get('run') or '?', 80)} has no target of its own: pentest-all for every host "
                    "(no restriction of the connection proxy anywhere; which targets it reaches stays as it is)"):
                raise
            result = profile_change(record, ALL_PROFILE, scope=all_scope(None, ["all"]), out=out, as_json=False)
    else:
        current = (net().ask(record["directory"], {"op": "pentest-profile", "action": "list"}) or {}).get("profile")
        if state == "off" and (current or {}).get("all"):
            result = profile_change(record, off=True, out=(lambda _line: None) if as_json else out)
        else:  # (off when it is off already: done - it is off)
            result = {"profile": current, "run": record.get("run")}
    profile = result.get("profile")
    on = bool((profile or {}).get("all")) and profile_state(profile) == "active"
    where = shown(", ".join((profile or {}).get("scope") or []) or "every host", 300)
    if as_json:
        out(json.dumps({"run": record.get("run"), "all": on, "profile": (profile or {}).get("name"),
                        **({"scope": list(profile.get("scope") or [])} if on else {}),
                        **({"held": result["held"]} if result.get("held") else {})}, indent=2))
    else:
        out(f"{shown(record.get('run') or '?', 80)}: pentest-all: " + (
            f"on for {where} (the pentest profile {shown(profile['name'], 80)}: no restriction of the connection proxy "
            "there; which targets the run reaches stays as it is)" if on else "off"))
    return result


def profile_diff_lines(plan):
    """The lines that say what a plan of the supervisor ({"diff", "held"}) changes or would change, and what is held back."""
    lines = []
    width = max([len(item["what"]) for item in plan.get("diff") or []] or [0])
    for item in plan.get("diff") or []:
        after = item["after"] or "(taken off)"
        lines.append(f"  {shown(item['what']):<{width}}  {shown(item['before'], 300)} -> {shown(after, 300)}")
    for kind, why in sorted((plan.get("held") or {}).items()):
        lines.append(f"  held back: {shown(kind)} - " + (
            "the administrator's policy approves at most once (max_approval_scope), so it is not loosened for the run"
            if why == "max_approval_scope" else
            f"the administrator's policy forbids loosening {shown(why)} (forbid_decide): only the administrator can change that"))
    return lines


def profile_keep_tokens(profile):
    """The start options that apply PROFILE (a run's) again: --pentest-profile NAME and its scope, rate and window as they
    are (none where there are none), so that what an earlier keep wrote is replaced."""
    window = profile.get("window")
    return ["--pentest-profile", profile["name"], "--pentest-scope", ",".join(profile["scope"]) or "none",
            "--pentest-rate", "none" if not profile.get("rate") else format(profile["rate"], "g"),
            "--pentest-window", f"{window.get('from', '')},{window.get('until', '')}" if window else "none"]


def profile_change(record, name=None, scope=UNSET, rate=UNSET, window=UNSET, off=False, dry=False, keep=False,
                   out=print, as_json=False):
    """`approvals profile [RUN] [NAME] [--scope ..] [--rate ..] [--window ..] [--off] [--dry-run] [--keep]`: apply the
    pentest profile NAME to the running sandbox RECORD (its decisions replace the run's own for the kinds it sets; the
    diff says what changes), or - without a NAME - change the applied profile's scope, rate or window and nothing else, or
    take it off (OFF), or - with nothing - show it. DRY: only say what would change. KEEP: also write it into the run's
    project file. The supervisor's answer; ValueError says why not."""
    store = profiles_module()
    given = {key: value for key, value in (("scope", scope), ("rate", rate), ("window", window)) if value is not UNSET}
    if off and (name or given):
        raise ValueError("--off takes the profile off: no name and no --scope, --rate or --window beside it")
    if off and keep:
        raise ValueError("--keep does not go with --off: take --pentest-profile and its options out of the project file")
    if dry and not (name or given or off):
        raise ValueError("--dry-run goes with a profile to apply or something to change")
    if keep:
        keep_checked(record)  # (before anything changes: a --keep that cannot be done changes nothing)
    request = {"action": "list"}
    if off:
        request = {"action": "off"}
    elif name:
        request = {"action": "apply", "profile": store.resolve(
            name, scope=None if scope is UNSET else ",".join(scope) if isinstance(scope, list) else scope,
            rate=False if rate is UNSET else rate, window=False if window is UNSET else window)}
        if request["profile"].get("all") and scope is UNSET and not request["profile"]["scope"]:
            # (a profile that lifts every restriction of the proxy, without a scope: never every host unasked - the
            # run's scope, else its own targets; review of ARTEX r5)
            listed = net().ask(record["directory"], {"op": "pentest-profile", "action": "list"}) or {}
            request["profile"] = {**request["profile"], "scope": all_scope(listed)}
    elif given:
        request = {"action": "adjust", **given}
    if dry and request["action"] != "list":
        request["dry"] = True
    answer = net().ask(record["directory"], {"op": "pentest-profile", **request})
    profile = answer.get("profile")
    result = {key: answer[key] for key in ("applied", "diff", "held") if key in answer}
    result.update(profile=profile, decide=answer.get("decide") or {}, run=record.get("run"),
                  state={"window": profile_state(profile) if profile else None})
    kept = []
    if keep and profile and not dry:
        try:
            tokens = profile_keep_tokens(profile)
            store.find(profile["name"])  # (kept by name: it must be one the next start finds)
            made = net().new_project_file_note(record)
            path, added = net().keep_in_project(record, tokens, replace=("--pentest-profile", "--pentest-scope",
                                                                         "--pentest-rate", "--pentest-window"))
            kept.append(f"kept in {shown(path, 300)} (trusted): {' '.join(shown(token, 100) for token in added)}{made}"
                        if added else f"{shown(path, 300)} already has it")
        except (OSError, ValueError) as exc:  # (it holds for the run: said, not undone)
            kept.append(f"not kept for the project's later starts: {shown(exc, 400)}")
    elif keep and not profile:
        kept.append("nothing to keep: no profile is applied")
    if as_json:
        out(json.dumps({**result, **({"kept": kept} if keep else {})}, indent=2))
        return result
    name_ = shown(record.get("run") or "?", 80)
    if answer.get("diff") is not None or answer.get("held"):
        lines = profile_diff_lines(answer)
        verb = "would change" if dry else "changed"
        out(f"{name_}: " + (f"{verb}:" if lines else "nothing changes"))
        for line in lines:
            out(line)
    if request["action"] == "off":
        out(f"{name_}: the pentest profile is off (the run's own decisions are as they were)")
    for line in profile_summary(profile):
        out(line)
    for line in kept:
        out(line)
    return result


def profile_listing(as_json=False, out=print):
    """`approvals profiles list`: the built-in profiles and your own."""
    store = profiles_module()
    found = store.listing()
    if as_json:
        out(json.dumps({"profiles": found, "problems": [{"file": path, "why": why} for path, why in store.problems()]},
                       indent=2))
        return found
    textout().table(["NAME", "ID", "KIND", "SCOPE", "RATE", "WINDOW"],
                    [[shown(item["name"], 60), item["id"], "built-in" if item["builtin"] else "yours",
                      shown(", ".join(item["profile"]["scope"]) or "every host", 60),
                      format(item["profile"]["rate"], "g") if item["profile"]["rate"] else "-",
                      "yes" if item["profile"]["window"] else "-"] for item in found], out, indent=0)
    for path, why in store.problems():
        out(f"not a profile: {shown(why, 400)}")
    return found


def profile_save(args, out=print):
    """`approvals profiles save NAME [--from NAME2 | --from-run RUN] [--scope ..] [--rate ..] [--window ..] [--set KIND=VALUE]
    [--unset KIND] [--description TEXT]`: keep a profile of your own. The base is the profile --from names, or what the
    running sandbox --from-run holds (its profile's scope, rate and window, and for each kind what the run decides), or - with
    neither - an empty one; then the options edit it."""
    store, loaded = profiles_module(), runtime()
    if args.from_ and args.from_run:
        raise ValueError("--from or --from-run, not both")
    if args.from_run is not None:
        record = net().choose(net().running(), args.from_run or None, command="approvals profiles save")
        state = decide_kind(record, {"action": "list"})
        document = store.capture(state.get("decide") or {}, state.get("profile"), args.name, args.description or "")
    elif args.from_:
        document = dict(store.find(args.from_)["profile"])
        document["name"] = args.name
        if args.description is not None:
            document["description"] = args.description
    else:
        document = {"format": loaded.PROFILE_FORMAT, "version": loaded.PROFILE_VERSION, "name": args.name, "decide": {},
                    **({"description": args.description} if args.description else {})}
    if args.description is not None and args.from_run is not None:
        document["description"] = args.description
    decide = dict(document["decide"])
    for word in args.set or []:
        kind, equals, value = word.partition("=")
        if not equals or kind not in loaded.PROFILE_KINDS or not loaded.decide_value_ok(kind, value):
            raise ValueError(f"--set KIND=VALUE with KIND one of {', '.join(loaded.PROFILE_KINDS)} and a value it takes; "
                             f"not {shown(word, 100)}")
        decide[kind] = value
    for kind in args.unset or []:
        if kind not in loaded.PROFILE_KINDS:
            raise ValueError(f"--unset KIND with KIND one of {', '.join(loaded.PROFILE_KINDS)}; not {shown(kind, 60)}")
        decide.pop(kind, None)
    document["decide"] = decide
    for key in ("scope", "rate", "window"):
        value = getattr(args, key)
        if value is not None:
            document[key] = store.override(key, value)
    path = store.save(document, replace=args.replace)
    out(f"kept {shown(document['name'], 80)} as {shown(path, 300)}")
    return path


def profiles_command(args, out=print):
    """`sandbox-ai approvals profiles list|show|save|delete|export|import`: the built-in pentest profiles and your own."""
    store, action = profiles_module(), args.profiles_command
    if action == "list":
        profile_listing(args.json, out)
    elif action == "show":
        entry = store.find(args.name)
        if args.json:
            out(json.dumps(entry, indent=2))
        else:
            t = textout()
            t.section(shown(entry["name"], 80), out, note="built-in, read-only" if entry["builtin"] else "yours")
            for line in t.wrap(shown(entry["description"], 300), t.width() - 2):
                out(f"  {line}")
            for line in profile_summary(entry["profile"])[1:]:
                out(line)
    elif action == "save":
        profile_save(args, out)
    elif action == "delete":
        out(f"deleted {shown(store.delete(args.name), 80)}")
    elif action == "export":
        text = store.export_text(args.name)
        if args.file in (None, "-"):
            out(text.rstrip("\n"))
        else:
            target = Path(args.file).expanduser()
            if target.is_symlink():
                raise ValueError(f"{shown(target, 300)} is a symlink; refusing to write through it")
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
            with os.fdopen(fd, "w") as stream:
                stream.write(text)
            out(f"exported {shown(args.name, 80)} to {shown(target, 300)}")
    elif action == "import":
        if args.file == "-":  # (standard input: the app sends a file of this machine to another host this way)
            name = store.import_file("standard input", name=args.name, replace=args.replace,
                                     data=sys.stdin.buffer.read(store.FILE_LIMIT + 1))
        else:
            name = store.import_file(Path(args.file).expanduser(), name=args.name, replace=args.replace)
        out(f"imported {shown(name, 80)} (kept as your own profile)")
    return 0


def show(ident, out=print, runs=None):
    """`sandbox-ai approvals show ID`: question ID (open or answered) in full - who asks, what, its answer, and for a
    tool call all of its arguments as the call will send them (details), never shortened to a line."""
    if not ID.fullmatch(str(ident)):
        raise ValueError(f"{shown(ident)} is not a question's ID (sandbox-ai approvals list shows them)")
    matches = [entry for entry in questions(runs, answered=True) if entry[2].get("id") == ident]
    if not matches:
        raise ValueError(f"no question {shown(ident)}; see sandbox-ai approvals list")
    for name, record, question in matches:
        result = question.get("result") if isinstance(question.get("result"), dict) else None
        state = ("timed out: nobody answered in time; still open, the answer counts for the next try"
                 if question.get("state") == "timeout" else "open") if result is None else \
            f"answered: {shown(result.get('decision'), 10)} ({shown(result.get('scope'), 10)}), " \
            f"{shown(result.get('reason', ''), 300)}"
        t = textout()
        t.wrapped_pairs([("question", shown(ident)), ("sandbox", origin(record) or shown(name)),
                         ("kind", shown(question.get("kind"), 40)), ("asked", shown(question.get("time"), 40)),
                         ("state", state), ("what", describe(question)),
                         # (what Allow the name and Allow always would keep: the buttons' words, not in the question)
                         *((label, shown(text.removeprefix("; "), 500)) for label, text in
                           (("name", name_note(question)), ("always", always(question))) if text)], out, indent=0)
        text = question_details(question)
        if text:
            out(t.style("arguments in full, as the call will send them (pretty-printed JSON; credentials redacted):",
                        "muted"))
            out(text)
        if result is None:
            out(t.style(f"answer: sandbox-ai approvals allow|deny {shown(ident)} [--scope once|run]", "muted"))
    return 0


def help_style(prog):
    """The layout of this command's help, the one of every command with subcommands (helpstyle.py)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


def main(argv, out=print):
    parser = argparse.ArgumentParser(prog="sandbox-ai approvals", description=__doc__.split("\n\n")[0],
                                     formatter_class=help_style,
                                     epilog="\n\n".join(__doc__.split("\n\n")[1:3]))
    commands = parser.add_subparsers(dest="command", required=True)
    open_ones = commands.add_parser("list", help="open questions (--state: also those answered or timed out)",
                                    description="The questions of every running sandbox: open ones (default), those "
                                                "nobody answered in time (still answerable), allowed, refused, or all "
                                                "of them; allow, deny and ask-again take any of their IDs.")
    open_ones.add_argument("-j", "--json", action="store_true", help="as JSON, for scripts and the web interface")
    open_ones.add_argument("--no-ended", action="store_true",
                           help="with --state allowed|refused|timeout|all: only the questions of the sandboxes that run "
                                "(the answers of runs that ended are listed too, marked ended, for 30 days)")
    open_ones.add_argument("--state", choices=[*STATES, "all"], default="open",
                           help="open (default: waiting for an answer), timeout (nobody answered in time; still "
                                "answerable, the answer counts for the next try), allowed, refused, or all")
    watching = commands.add_parser("watch", help="wait until the questions change, then list them (a long poll)",
                                   description="Wait until the questions (or their states) differ from what STAMP "
                                               "describes - at once without a stamp - or until the timeout, then "
                                               "print what `list --state all --json` prints with a new stamp: "
                                               "{\"stamp\": ..., \"entries\": [...]}. Ask again with that stamp: "
                                               "one command per change instead of one every few seconds (the app "
                                               "does, for another host over SSH).")
    watching.add_argument("-j", "--json", action="store_true", help="as JSON: {\"stamp\", \"entries\"}")
    watching.add_argument("--since", metavar="STAMP", help="the stamp of the last listing: wait while it still holds")
    watching.add_argument("--timeout", type=float, default=WATCH_MAX, metavar="SECONDS",
                          help=f"wait at most this long (default and most: {WATCH_MAX})")
    watching.add_argument("--state", choices=[*STATES, "all"], default="all",
                          help="the questions to list and watch: all (default), open, timeout, allowed or refused")
    watching.add_argument("--no-ended", action="store_true", help="not the answers of runs that ended")
    showing = commands.add_parser("show", help="one question in full",
                                  description="One question in full: for a tool call all of its arguments, as the "
                                              "call will send them.")
    showing.add_argument("id")
    history = commands.add_parser("history", help="questions with their answers")
    history.add_argument("run", nargs="?")
    for name in ("allow", "deny"):
        command = commands.add_parser(name, help=f"{name} what question ID asks (open, timed out or answered)")
        command.add_argument("id", nargs="?", help="the question; or --all for every open question")
        command.add_argument("--all", action="store_true",
                             help=f"{name} every open question (of --run RUN, else of every sandbox): each as its own "
                                  "answer with the --scope given, capped as that question's kind, the security mode "
                                  "and the administrator's policy cap it; "
                                  + ("a canary's alarm, a page to open and a known malicious package are left to you"
                                     if name == "allow" else "nothing is left out"))
        command.add_argument("--run", metavar="RUN",
                             help="with --all: only this sandbox's questions (its name, start or run id, as "
                                  "`sandbox-ai list` shows it)")
        command.add_argument("--only", metavar="ID[,ID...]", action="append", default=None,
                             help="with --all: only these questions (comma-separated or repeated), those of them that "
                                  "are open: every other open question stays open (the app names the questions you "
                                  "were shown and confirmed, so one that came in after is not answered)")
        command.add_argument("-j", "--json", action="store_true",
                             help="with --all: the answer as JSON, for programs: {decision, scope, answered, "
                                  "questions, skipped, failed}")
        command.add_argument("--open-only", action="store_true",
                             help="answer the question only while it is open: answered meanwhile (elsewhere), it is "
                                  "refused with \"no open question\" and nothing changes (what the app and the web "
                                  "send for an open row)")
        command.add_argument("--all-of-kind", action="store_true",
                             help=f"{name} every question of its kind in this run: the other open ones now, and the "
                                  "rest of the run without a question, recorded (as --decide CATEGORY=" + name +
                                  " does at the start). Kinds: young-packages, new-packages, pushes; never a known "
                                  "malicious package; for the run (--scope run)")
        command.add_argument("--host", action="store_true",
                             help=f"with --all-of-kind: the push's or write's host only, as {name} pushes@HOST does: "
                                  "the questions to that host and the names below it now, and the rest of the run")
        command.add_argument("--keep", action="store_true",
                             help="with --all-of-kind --host: also write --decide pushes@HOST=" + name +
                                  " into this run's project file (trusted as written), so later starts of the "
                                  "project never ask about the pushes to that host")
        if name == "allow":
            command.add_argument("-s", "--scope", choices=["once", "run", "always"], default=None,
                                 help="how long the answer holds, as the buttons say it: once (Allow once: this one "
                                      "connection; the default for a question still open, the narrowest for a "
                                      "script), run (Allow for this run: until the sandbox stops; the default for "
                                      "one answered already), always (Allow always: this project, its later starts "
                                      "too)")
            command.add_argument("--no-open", action="store_true",
                                 help="a browser question: allow it without opening the page on this host (you "
                                      "opened it where you are: the web interface, the app on another machine)")
            command.add_argument("--name", action="store_true",
                                 help="a connection question's NAME, not only the address: every address of it that "
                                      "proves to be it passes too (run, always: pinned like --allow-host NAME; "
                                      "always: also later starts). A name only the agent claims (not offered): run "
                                      "or always, and this connection passes only where it proves the name")
            command.add_argument("--every-address", action="store_true",
                                 help="with --scope run or always: a connection question's NAME at every address "
                                      "until the sandbox stops, where the question offers it (its name keeps asking "
                                      "at new addresses, a CDN's): the agent picks the address, each connection must "
                                      "show the name's certificate")
            command.add_argument("--address", action="store_true",
                                 help="a connection question's address with EVERY port (a port scan asks no more "
                                      "about its next ports), as net allow RUN --allow-net ADDRESS (run; always: "
                                      "--keep, into the project file); refused where --allow-net is")
            command.add_argument("--private", action="store_true",
                                 help="a lookup whose name points only at addresses that are not public (this host, "
                                      "your network, a VPN: nas.lan): open them, as net allow RUN --allow-host NAME "
                                      "(always: --keep); your choice - without it such a name is refused (asked on a "
                                      "terminal)")
            command.add_argument("--mirrors", action="store_true",
                                 help="a question about a package mirror in a run with a workbench (--service bench): "
                                      "every package mirror (Debian, PyPI, npm, crates.io) for the run, as net allow "
                                      "RUN --allow-host HOST... --public-only")
            command.add_argument("--domain", nargs="?", const=True, default=None, metavar="DOMAIN", type=str.lower,
                                 help="a connection question's DOMAIN and every name below it, as net allow RUN "
                                      "--allow-domain DOMAIN (run; always: --keep, into the project file); default: "
                                      "its name's registrable domain; refused where --allow-domain is; below a shared "
                                      "service only with --yes")
            command.add_argument("-y", "--yes", action="store_true",
                                 help="with --domain: answer the risk question of a domain below a shared service "
                                      "(anyone can rent a name there) with yes")
        else:
            command.add_argument("-s", "--scope", choices=["run", "once", "always"], default="run",
                                 help="run (default; Deny for this run): not asked again in this run; once (Deny "
                                      "once): may be asked again; always (Block always): also refused without a "
                                      "question at every later start of the project")
    listing = commands.add_parser("remembered", help="what was allowed always, per project")
    listing.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    forgetting = commands.add_parser("forget", help="forget an entry allowed always")
    forgetting.add_argument("project")
    forgetting.add_argument("entry", help="a host name, IP:PORT, an MCP server's request (mcp:SERVER:METHOD[@HOST]) "
                                          "or a domain kept from a question (domain:DOMAIN: taken out of the "
                                          "project file), as `remembered` shows it")
    refused = commands.add_parser("blocked", help="what a running sandbox refused, why, and what to do",
                                  description="What a running sandbox (and its MCP servers and helpers) refused, "
                                              "newest first: why, and what to do.")
    refused.add_argument("run", nargs="?")
    refused.add_argument("-j", "--json", action="store_true", help="as JSON, for scripts and the app")
    refused.add_argument("-n", "--limit", type=int, default=BLOCKED_LIMIT, metavar="N", help="at most N entries")
    remembered_now = commands.add_parser("decided", help="the decisions a running sandbox remembers for the run",
                                         description="The decisions a running sandbox remembers for the run, and the "
                                                     "requests refused for now because nobody answered.")
    remembered_now.add_argument("run", nargs="?")
    remembered_now.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    by_kind = commands.add_parser("kinds", help="the decisions per kind of question of a running sandbox",
                                  description="The decisions per kind of question (young-packages, new-packages, "
                                              "pushes) of a running sandbox - ask, allow or deny, what --decide sets "
                                              "at the start - and with CATEGORY=VALUE words, change them for the "
                                              "rest of the run (an allow answers the open questions of that kind at "
                                              "once). The URL guard's kinds too: proxy-requests, embedded-urls, "
                                              "relays, exfil, the attack patterns (xss, sqli, "
                                              "path-traversal, command-injection, destructive-http, "
                                              "destructive-sql) and test-actions, each with its own values and "
                                              "KIND@HOST for one host (see --decide in sandbox-ai --help); "
                                              "KIND=default is the kind's default again.")
    by_kind.add_argument("run", nargs="?")
    by_kind.add_argument("settings", nargs="*", metavar="CATEGORY=VALUE",
                         help="a decision to set: young-packages=allow, pushes=deny, new-packages=ask; "
                              "pushes@github.com=allow for the pushes to one host and the names below it; "
                              "embedded-urls@app.example.org=allow, proxy-requests=allow-inner, relays@HOST=allow, "
                              "exfil=allow-oob, test-actions=ssrf,proxy-requests (the URL guard's kinds), "
                              "sqli@app.example.org=allow+except=destructive-sql, destructive-sql=block")
    by_kind.add_argument("--keep", action="store_true",
                         help="also write each decision for a host (pushes@HOST=VALUE) or of the URL guard's kinds "
                              "into this run's project file as --decide (trusted as written): later starts of "
                              "the project decide it without asking")
    by_kind.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    pentest = commands.add_parser(
        "profile", help="a pentest profile on a running sandbox: apply, adjust, take off",
        description="The pentest profile of a running sandbox: with a NAME, apply that profile (its decisions replace the "
                    "run's own for the kinds it sets - the diff says what changes -, with its scope, rate limit and "
                    "engagement window); without one, --scope, --rate and --window change the applied profile and "
                    "nothing else; --off takes it off; with nothing, show it. Your own decisions "
                    "(approvals kinds RUN KIND@HOST=VALUE) stay adjustable and win over the profile. The built-in "
                    "profiles and your own: sandbox-ai approvals profiles list. " + PROFILE_KEEP_HELP + ".")
    pentest.add_argument("words", nargs="*", metavar="[RUN] [NAME]",
                         help="the running sandbox (optional where one runs) and the profile to apply")
    pentest.add_argument("--scope", metavar="PATTERNS",
                         help="the hosts it applies to: names (example.org: it and the names below it), *.example.org "
                              "(below it), addresses, networks (192.0.2.0/24, 2001:db8::/32), ranges "
                              "(192.0.2.5-192.0.2.9), separated by commas; none: every host")
    pentest.add_argument("--rate", metavar="N",
                         help="at most N requests a second to each target host (over it: delayed, never dropped "
                              "silently, the log says so); none: no limit")
    pentest.add_argument("--window", metavar="FROM,UNTIL",
                         help="the engagement window, date and time with a timezone, either may be empty "
                              "(2026-12-12T09:00:00+01:00,2026-12-14T18:00:00+01:00); outside it the profile's "
                              "allowances are off by themselves; none: no window")
    pentest.add_argument("--off", action="store_true", help="take the profile off (the run's own decisions stay)")
    pentest.add_argument("--dry-run", action="store_true", help="only say what would change")
    pentest.add_argument("--keep", action="store_true",
                         help="also write it into this run's project file as --pentest-profile (trusted as written)")
    pentest.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    everything = commands.add_parser(
        "all", help="Turn --pentest-all on or off in a running sandbox, or show it",
        description="Turn --pentest-all on or off in a running sandbox, no restart: on applies the pentest profile pentest-everything "
                    "for --scope, else the run's scope, else its own targets - none of them: refused "
                    "(every decision allowed, and every restriction of the connection proxy lifted - its rules for what "
                    "a request holds, the secret guard, its questions about a request, a protocol it cannot read; each "
                    "pass is in the connection log); off takes it off (the run's own decisions stay). Which targets the "
                    "run reaches stays as it is: the allow-list and the questions for a new destination. The same as "
                    "approvals profile RUN pentest-everything and approvals profile RUN --off.")
    everything.add_argument("words", nargs="*", metavar="[RUN] [on|off]", help="the running sandbox and on or off")
    everything.add_argument("--scope", metavar="PATTERNS",
                            help="with on: the hosts it lifts the restrictions for (all: every host); else the run's "
                                 "scope, else its own targets (--allow-tcp, --allow-net, --allow-domain)")
    everything.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    stored = commands.add_parser(
        "profiles", help="the pentest profiles: built-in, your own, import and export",
        description="The pentest profiles of this user (all projects): the built-in templates (read-only: save one under "
                    "another name to adapt it) and your own, in ~/.config/sandbox-ai/pentest-profiles (user-only "
                    "permissions). A profile is a named set of decisions per category, a scope, a rate limit per target "
                    "host and an engagement window; apply one with --pentest-profile NAME at a start or "
                    "approvals profile RUN NAME in a running sandbox.")
    stored_commands = stored.add_subparsers(dest="profiles_command", metavar="COMMAND", required=True)
    for action_, help_ in (("list", "the built-in profiles and your own"), ("show", "one profile in full")):
        part = stored_commands.add_parser(action_, help=help_)
        if action_ == "show":
            part.add_argument("name")
        part.add_argument("-j", "--json", action="store_true", help="as JSON, for programs")
    saving = stored_commands.add_parser(
        "save", help="keep a profile of your own",
        description="Keep a profile of your own. The base is --from NAME (a built-in or your own), or --from-run [RUN] "
                    "(what a running sandbox holds for every host it does not decide on its own: its profile's scope, "
                    "rate and window, and each kind's value), or empty; --set and --unset edit its decisions.")
    saving.add_argument("name", help="its name (letters, digits, spaces and . _ : ( ) + -; at most 60)")
    saving.add_argument("--from", dest="from_", metavar="NAME", help="start from this profile")
    saving.add_argument("--from-run", nargs="?", const="", metavar="RUN", help="start from what this running sandbox holds")
    saving.add_argument("--description", help="one line about it")
    saving.add_argument("--scope", metavar="PATTERNS", help="its scope (none: every host)")
    saving.add_argument("--rate", metavar="N", help="its rate limit, requests a second per target host (none: no limit)")
    saving.add_argument("--window", metavar="FROM,UNTIL", help="its engagement window (none: no window)")
    saving.add_argument("--set", action="append", metavar="KIND=VALUE", help="a decision to set in it (repeatable)")
    saving.add_argument("--unset", action="append", metavar="KIND", help="a decision to take out of it (repeatable)")
    saving.add_argument("--replace", action="store_true", help="overwrite a profile of that name that is kept already")
    deleting = stored_commands.add_parser("delete", help="delete a profile of your own")
    deleting.add_argument("name")
    exporting = stored_commands.add_parser("export", help="write a profile as a JSON file (with its version)")
    exporting.add_argument("name")
    exporting.add_argument("file", nargs="?", help="the file to write (it must not exist); - or none: print it")
    importing = stored_commands.add_parser("import", help="keep a profile from a JSON file (checked strictly, never executed)")
    importing.add_argument("file", help="the file to read; - reads standard input")
    importing.add_argument("--name", help="keep it under this name instead of its own")
    importing.add_argument("--replace", action="store_true", help="overwrite a profile of that name that is kept already")
    again = commands.add_parser("ask-again", help="ask question ID again: forget what the run decided about it",
                                description="Forget what the run decided about question ID (its answer): its next "
                                            "request is asked again. A question still open (also one nobody "
                                            "answered in time) needs no ask-again: its next try waits for it.")
    again.add_argument("id")
    oauth_relay().add_commands(commands)
    argv = list(argv)
    if not argv or argv[0] in ("-j", "--json"):  # alone: the open questions (as `sandbox-ai kits` lists the kits)
        argv = ["list", *argv]
    args = parser.parse_args(argv)
    try:
        if args.command == "kinds":
            runs = net().running()
            if args.run and not args.settings and "=" in args.run:  # (kinds young-packages=allow: the only run)
                args.settings, args.run = [args.run, *args.settings], None
            record = net().choose(runs, args.run, command="approvals kinds")
            kinds(record, args.settings, out, args.json, keep=args.keep)
            return 0
        if args.command == "profiles":
            return profiles_command(args, out)
        if args.command == "all":
            words, state = list(args.words), None
            if words and words[-1] in ("on", "off"):
                state = words.pop()
            if len(words) > 1:
                raise ValueError("approvals all [RUN] [on|off]")
            record = net().choose(net().running(), words[0] if words else None, command="approvals all")
            all_change(record, state, out=out, as_json=args.json, scope=args.scope)
            return 0
        if args.command == "profile":
            runs = net().running()
            words = list(args.words)
            if len(words) > 2:
                raise ValueError("approvals profile [RUN] [NAME]")
            name_ = run_ = None
            if len(words) == 2:
                run_, name_ = words
            elif words:  # (one word: a profile where one of that name is kept or built in, else the run)
                try:
                    profiles_module().find(words[0])
                    name_ = words[0]
                except ValueError:
                    run_ = words[0]
            record = net().choose(runs, run_, command="approvals profile")
            options = {key: UNSET if getattr(args, key) is None else profiles_module().override(key, getattr(args, key))
                       for key in ("scope", "rate", "window")}
            profile_change(record, name_, off=args.off, dry=args.dry_run, keep=args.keep, out=out, as_json=args.json,
                           **options)
            return 0
        if args.command in ("allow", "deny") and args.all:
            for flag, word in (("all_of_kind", "--all-of-kind"), ("host", "--host"), ("keep", "--keep"),
                               ("name", "--name"), ("no_open", "--no-open"), ("yes", "--yes")):
                if getattr(args, flag, False):
                    raise ValueError(f"--all answers every open question as it is: not with {word}")
            if args.id is not None:
                raise ValueError("--all answers every open question: no question ID with it")
            if getattr(args, "domain", None) is not None:
                raise ValueError("--all answers every open question as it is: not with --domain")
            only = None
            if args.only is not None:
                only = {word for value in args.only for word in re.split(r"[\s,]+", value) if word}
                if not only or any(not ID.fullmatch(word) for word in only) or len(only) > ONLY_LIMIT:
                    raise ValueError(f"--only: question IDs (as approvals list shows them), at most {ONLY_LIMIT}, "
                                     "comma-separated or repeated")
            return answer_all(args.command, args.run, args.scope, out=out, as_json=args.json, only=only)
        if args.command in ("allow", "deny") and (args.run or args.json or args.only is not None):
            raise ValueError("--run, --only and --json go with --all")
        if args.command in ("allow", "deny") and args.id is None:
            raise ValueError("a question ID, or --all (every open question)")
        if args.command in ("allow", "deny") and (args.host or args.keep) and not args.all_of_kind:
            raise ValueError("--host and --keep go with --all-of-kind (the decision for the kind)")
        if args.command in ("allow", "deny") and getattr(args, "all_of_kind", False):
            if args.scope not in (None, "run") or (args.command == "allow" and (args.name or args.domain is not None
                                                                                or getattr(args, "address", False))):
                raise ValueError("--all-of-kind holds for the run: --scope run (and no --name or --domain)")
            answer_kind(args.id, args.command, out=out, host=args.host, keep=args.keep,
                        **({"no_open": True} if getattr(args, "no_open", False) else {}))
            return 0
        if args.command in ("blocked", "decided"):
            loaded = net()
            runs = loaded.running()
            record = loaded.choose(runs, args.run, command=f"approvals {args.command}")
            if args.command == "decided":
                entries = decided(record).get("decided") or []
                if args.json:
                    out(json.dumps(entries, indent=2))
                    return 0
                textout().table(["QUESTION", "DECISION", "SCOPE", "KIND", "WHAT"],
                                [[shown(e.get("question")), shown(e.get("decision")), shown(e.get("scope")),
                                  shown(e.get("kind")), shown(" ".join(str(v) for v in (e.get("details") or {}).values()), 300)]
                                 for e in entries], out, indent=0, empty="nothing is remembered for this run")
                return 0
            if args.limit < 1:
                raise ValueError("--limit: at least 1")
            entries = blocked(record, runs, limit=args.limit)
            if args.json:
                out(json.dumps(entries, indent=2))
                return 0
            t = textout()
            t.table(["TIME", "RUN", "KIND", "WHAT", "WHY"],
                    [[shown(e["time"]), shown(e["run"], 40), e["kind"],
                      shown(e["what"], 300) + (f" (x{e['count']})" if e["count"] > 1 else "") +
                      (f"; by {e['process']}" if e["process"] else ""), e["why"]] for e in entries], out, indent=0,
                    empty="nothing was refused")
            return 0
        still_open = args.command in ("allow", "deny", "ask-again") and ID.fullmatch(args.id) and \
            any(q.get("id") == args.id for _, _, q in questions(late=True))
        if getattr(args, "open_only", False) and not still_open and not getattr(args, "all", False):
            # (an open row of the app or the web: an answer given elsewhere meanwhile is never changed by it, r3 M6)
            raise ValueError(f"{NO_OPEN_QUESTION}{shown(args.id)}: it was answered meanwhile or is gone")
        if args.command == "ask-again":
            if still_open:
                out(f"question {shown(args.id)} is still open: the next try of its request waits for your answer to it "
                    f"(sandbox-ai approvals allow|deny {shown(args.id)})")
                return 0
            redecide(args.id, "forget", out=out)
            return 0
        if args.command in ("relay", "callback"):  # a login's callback to the sandbox's loopback (oauth_relay.py)
            return oauth_relay().command(args, out)
        domain = getattr(args, "domain", None)
        if getattr(args, "yes", False) and domain is None:
            raise ValueError("--yes goes with --domain")
        if domain is not None and args.command == "allow" and getattr(args, "name", False):
            raise ValueError("--name or --domain, not both")
        if getattr(args, "address", False) and (domain is not None or getattr(args, "name", False)
                                               or getattr(args, "every_address", False)):
            raise ValueError("--address, --name or --domain: not both")
        if getattr(args, "address", False) and args.command == "allow" and not still_open and ID.fullmatch(args.id):
            # Answered already (allowed for its ports, refused, timed out in an older sandbox): nothing waits for it -
            # its address is opened all the same, for the scan's next ports.
            found = answered_question(args.id)
            if found is not None:
                release_address(found[0], found[1], found[2], args.scope or "run", out=out, waiting=False)
                return 0

        def confirm(risk):  # a domain below a shared service: --yes, or yes on a terminal
            if args.yes:
                return True
            if not (sys.stdin.isatty() and sys.stderr.isatty()):
                return False
            print(f"sandbox-ai approvals: {shown(risk, 1000)}", file=sys.stderr)
            try:
                return input("sandbox-ai approvals: release it anyway? [y/N] ").strip().lower() in ("y", "yes")
            except EOFError:
                return False
        if args.command == "allow" and (domain is not None or args.name) and not still_open and ID.fullmatch(args.id):
            # Answered already (allowed, refused, timed out in an older sandbox): nothing waits for it - its name or
            # domain is released all the same, for the request's next try.
            found = answered_question(args.id)
            if found is not None and claimed_name(found[2]):
                release_from_question(found[0], found[1], found[2], args.scope or "run", domain=domain, out=out,
                                      confirm=confirm, waiting=False)
                return 0
        if (getattr(args, "name", False) or getattr(args, "every_address", False)) and not still_open:
            raise ValueError(f"--name answers an open question; {shown(args.id)} is answered already or gone (release "
                             "the name with sandbox-ai net allow RUN --allow-host NAME)")
        if args.command in ("allow", "deny") and ID.fullmatch(args.id) and not still_open:
            found = answered_question(args.id)
            if found is not None:
                return decide_again(found, args.command, args.scope or "run", out,
                                    **({"private": True} if getattr(args, "private", False) else {}))
        if args.command == "allow" and args.scope is None and getattr(args, "address", False):
            args.scope = "run"  # (every port of an address: for the run at least)
        if args.command == "allow" and args.scope is None and (domain is not None or args.name and not any(
                q.get("id") == args.id and name_offer(q) for _, _, q in questions(late=True))):
            args.scope = "run"  # (a domain, a name only claimed: released for the run at least)
        if args.command == "allow" and args.scope is None and getattr(args, "every_address", False):
            args.scope = "run"  # (the name at every address holds for the run)
        if args.command == "allow" and args.scope is None:
            args.scope = "once"
        if args.command == "remembered":
            known = remembered()
            if args.json:
                out(json.dumps(known, indent=2))
            elif not known:
                out("nothing is allowed or blocked always")
            t = textout()
            for index, (project, entry) in enumerate(({} if args.json else known).items()):
                if index:
                    out("")
                t.section(t.home_short(shown(project, 1000)), out)  # (a heading per project, a table of its entries)
                details, rows = entry.get("details", {}), []
                for verb, fields in (("allow", ("hosts", "tcp", "mcp_requests", "privacy_warnings", "push_warnings",
                                          "kept_domains")),
                                     ("block", ("blocked_hosts", "blocked_tcp"))):
                    for field in fields:
                        rows += [[t.state(verb), shown(value), origin_of(details.get(detail_key(field, value)), field)]
                                 for value in entry.get(field, [])]
                t.grid(["ACTION", "ENTRY", "WHAT IT IS, WHERE IT CAME FROM"], rows, out=out)
            return 0
        if args.command == "forget":
            if not forget(args.project, args.entry):
                raise ValueError(f"{shown(args.entry)} is not remembered for {shown(args.project, 1000)}")
            out(f"forgot {shown(args.entry)} for {shown(args.project, 1000)}; it applies from the next start")
            return 0
        if args.command == "watch":
            def beat():  # (a program watches - the app over SSH: this host's launcher leaves the questions to it)
                with contextlib.suppress(OSError, ValueError):
                    heartbeat("remote", pid=REMOTE_WATCHER)
            entries, stamp = watched_list(args.state, args.since, args.timeout, ended=not args.no_ended,
                                          beat=beat if args.json else None)
            if args.json:
                out(json.dumps({"stamp": stamp, "entries": entries}, indent=2))
                return 0
            main(["list", "--state", args.state, *(["--no-ended"] if args.no_ended else [])], out=out)
            out(f"stamp: {stamp}")
            return 0
        if args.command == "list" and args.json:
            out(json.dumps(listed(args.state, ended=not args.no_ended), indent=2))
            return 0
        if args.command == "list" and args.state != "open":
            t, rows = textout(), []
            for entry in listed(args.state, ended=not args.no_ended):
                result = entry.get("result") or {}
                said = STATE_WORDS.get(entry["state"], entry["state"]) + (
                    # (the project keeps it - Allow always, Block always -: "always", not the run's "run": r3 L2)
                    f" ({'always' if result.get('kept') == 'always' else result.get('scope')})"
                    if result.get("scope") and entry["state"] in ("allowed", "refused")
                    else "") + (", asked again" if entry.get("asked_again") else "") + (
                    ", ended" if entry.get("ended") else "")
                rows.append([entry["id"], entry["sandbox"], t.style(said, {"allowed": "ok", "refused": "bad",
                                                                            "timeout": "warn"}.get(entry["state"], "")),
                             entry["question"]])
            t.table(["ID", "SANDBOX", "STATE", "QUESTION"], rows, out, indent=0,
                    empty="no questions" if args.state == "all" else f"no questions {STATE_WORDS[args.state]}")
            if rows:
                out(t.style("change any of them: sandbox-ai approvals allow|deny|ask-again ID (a timed-out one is still "
                            "open: its answer counts for the next try)", "muted"))
            return 0
        if args.command == "list":
            pending = questions() + orphan_questions()
            textout().table(["ID", "SANDBOX", "QUESTION"],
                            [[shown(q.get("id")), origin(record) + (" (orphaned)" if record.get("orphaned") else ""),
                              describe(q)] for _, record, q in pending],
                            out, indent=0, empty="no open questions")
            for name, record in {name: record for name, record, _ in pending if record.get("orphaned")}.items():
                out(textout().style(f"{shown((record.get('orphan') or {}).get('name') or name)} is orphaned: ", "bad")
                    + shown(record.get("orphaned_why"), 2000) + " (approvals allow is refused: nothing supervises "
                    "it; approvals deny answers)")
            if any(question_details(q) for _, _, q in pending):
                out(textout().style("a tool call's arguments in full: sandbox-ai approvals show ID", "muted"))
            if pending:
                out(textout().style("answer: sandbox-ai approvals allow|deny ID [--scope once|run|always]", "muted"))
            late = sum(1 for _, _, q in questions(late=True) if q.get("state") == "timeout")
            if late:
                out(textout().style(f"{late} more nobody answered in time, still answerable: sandbox-ai approvals list "
                                    "--state timeout", "muted"))
            return 0
        if args.command == "show":
            return show(args.id, out)
        if args.command == "history":
            t, rows = textout(), []
            wanted = None
            if args.run:  # a run id, or the name `sandbox-ai list` shows (net.choose says what a stopped one is)
                loaded = net()
                runs = {**loaded.running(), **mcp_runs(), **bridge_runs()}
                try:
                    chosen = loaded.choose(runs, args.run, command="approvals history")
                except loaded.NotRunning as exc:  # (a stopped start: its last run's activity, asked once - round 9)
                    entry = exc.entry if isinstance(exc.entry, dict) else {}
                    status = loaded.fixes_module().step_offered(
                        "show what happened during its last run", ["sandbox-ai", "activity", str(entry["name"])]) \
                        if entry.get("state") == "stopped" and isinstance(entry.get("name"), str) else None
                    if status is None:
                        raise
                    return status
                wanted = next((key for key, record in runs.items() if record is chosen), args.run)
            for name, _, question in questions(answered=True):
                if wanted and name != wanted:
                    continue
                result = question.get("result", {})
                decision = shown(result.get("decision", "open"))
                kind = {"allow": "ok", "deny": "bad"}.get(result.get("decision"), "warn")
                rows.append([shown(question.get("time")), shown(name), t.style(decision, kind),
                             shown(result.get("scope", "")), describe(question), shown(result.get("reason", ""))])
            # The question last: it is the longest and wraps at the terminal's width.
            t.table(["TIME", "SANDBOX", "ANSWER", "SCOPE", "REASON", "QUESTION"],
                    [row[:4] + [row[5] or "-", row[4]] for row in rows] if rows else [], out, indent=0,
                    empty="no answered questions")
            return 0
        answer(args.id, args.command, args.scope, out=out, **({"no_open": True} if getattr(args, "no_open", False)
                                                              else {}),
               **({"name": True} if getattr(args, "name", False) else {}),
               **({"every_address": True} if getattr(args, "every_address", False) else {}),
               **({"address": True} if getattr(args, "address", False) else {}),
               **({"mirrors": True} if getattr(args, "mirrors", False) else {}),
               **({"private": True} if getattr(args, "private", False) else {}),
               **({"domain": domain, "confirm": confirm} if domain is not None else {}))
        return 0
    except (ValueError, OSError) as exc:
        print(f"sandbox-ai approvals: {exc}", file=sys.stderr)
        return 1
