# Part 2 of 3 of sandbox/approvals.py: not a module. approvals.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of approvals.py.
def question_times(question, now=None):
    """{"timeout", "seconds_left"} of an open QUESTION: computed here, on its host, so another machine's clock
    does not matter (the web and the app count down from seconds_left). Every question that is refused without
    an answer carries its own "timeout" (the sandbox's, a device's, a canary's); one without (a browser
    question: nothing in the sandbox waits for it, it stays open until answered or the run ends) has no
    deadline: both are None."""
    import calendar
    timeout = question.get("timeout")
    if question.get("kind") == "browser" or isinstance(timeout, bool) or \
            not (isinstance(timeout, (int, float)) and 0 < timeout <= 86400):
        return {"timeout": None, "seconds_left": None}
    try:  # (a question a later try waits for again counts down from then: questions' "waiting_since")
        asked = calendar.timegm(time.strptime(str(question.get("waiting_since") or question.get("time")),
                                              "%Y-%m-%dT%H:%M:%SZ"))
    except (ValueError, OverflowError):
        return {"timeout": timeout, "seconds_left": None}
    left = asked + timeout - (time.time() if now is None else now)
    return {"timeout": timeout, "seconds_left": max(0, int(left))}


def question_age(question, now=None):
    """How many seconds ago QUESTION was asked (first: its "time"), by this host's clock - another machine counts on
    from it, its own clock never matters - or None."""
    import calendar
    try:
        asked = calendar.timegm(time.strptime(str(question.get("time")), "%Y-%m-%dT%H:%M:%SZ"))
    except (ValueError, OverflowError):
        return None
    return max(0, int((time.time() if now is None else now) - asked))


def asked_order(entry):
    """What the open questions are listed by, the oldest first: when they were asked, then their ids as numbers (the
    clock, the process, a counter: "10" after "9", which file names compared as text put before it)."""
    return (str(entry.get("time") or ""), tuple(int(part) for part in str(entry.get("id")).split("-") if part.isdigit()))


def answer_cap(record, widest="always"):
    """The widest scope the policy (WIDEST) and the run's security mode (its run.json RECORD) allow."""
    caps = [widest if widest in SCOPES else "always"]
    mode = record.get("mode") if isinstance(record, dict) and isinstance(record.get("mode"), dict) else {}
    if mode.get("approval_scope") in SCOPES:
        caps.append(mode["approval_scope"])
    return min(caps, key=SCOPES.index)


# --ask allow: the "by" of an answer the launcher gave by itself (in the .answer file); the sandbox's readers of the
# answer (runtime.ApprovalBroker, devices.read_answer) record AUTO_REASON (AUTO_REFUSED for a refusal) as its reason.
AUTO_BY = "ask-allow"
# The host answered by itself for what the start released (answer_wildcard: a name below a wildcard, a released name
# that resolved only now): marked so and recorded with RELEASED_REASON, never as the human's answer.
RELEASED_BY = "released"
RELEASED_REASON = "allowed automatically (released at the start: {what})"
RELEASED_REFUSED = "refused automatically: released at the start ({what}), not resolved or not allowed"
AUTO_REASON = "allowed automatically (--ask allow)"
AUTO_REFUSED = "refused automatically: --ask allow could not allow it"
AUTO_SKIPPED = ("canary",)  # an alarm (the sandbox is paused until you answer), not a question: always yours


DNS_ONCE = ("an allowed name stays pinned for the run (the agent's next try reaches it), and this run approves at "
            "most once (its security mode or the administrator's policy): deny it, or allow the name at the next "
            "start (--allow-host) if you mean it")


THIS_HOST_RUN = "this computer itself is allowed at most for the run: never kept for the project"


def widest_answer(question, record, widest="always"):
    """The widest scope an "allow" of QUESTION keeps, as answer() then applies it: the policy's, the run's security
    mode's, and the kind's own (pushes, requests, tool calls and devices at most for the run; a download of a known
    malicious package version once). A name is pinned for the run at least: where only "once" is allowed it cannot
    be allowed at all (None)."""
    cap = answer_cap(record, widest)
    if question.get("kind") in ("push", "http", "mcp", "tool", "device") and not push_question(question) \
            and not guard_question(question) and not package_remembers(question):
        # (a push that names what "always" remembers keeps the caps above; so does a question of the URL guard: its
        # "always" is the decision for its host in the project file)
        cap = min((cap, "run"), key=SCOPES.index)
    if malicious_package(question) or question.get("kind") == "name" and question.get("once_connection") is True:
        cap = "once"  # (a name on a connection allowed once: that connection alone, r2 L4)
    if question.get("this_host") is True:  # the host computer itself: never kept for the project (r4 M4)
        cap = min((cap, "run"), key=SCOPES.index)
    if question.get("kind") == "dns" and cap == "once":
        return None
    return cap


def answerable(question):
    """True while QUESTION waits for its answer: open, or nobody answered it in time and it stays open (no result)."""
    return question.get("state", "open") in ("open", "timeout") and not isinstance(question.get("result"), dict)


def past_cap(question, record, widest="always"):
    """The widest scope an answered (or an older sandbox's timed-out) QUESTION may be allowed again with (decide_again:
    "run", or "always" as an exception rule or the project's), or None where it cannot be allowed from the list."""
    kind = question.get("kind")
    cap = answer_cap(record, widest)
    if cap == "once" or malicious_package(question) or kind not in (*REDECIDED, "dns") or (kind == "dns" and not question_target(question)):
        return None
    if kind in ("tool", "push") or question.get("this_host") is True:
        return "run"
    return cap


def entry_actions(question, record, widest="always"):
    """What the lists offer for QUESTION of the run RECORD (its state): allow, deny, deny-once, block (a deny always:
    names and addresses) while it waits for its answer; on an answered one allow (for the run or always), deny (for
    the run) and ask-again, where the run can still change what it decided (decide_again, redecide)."""
    kind = question.get("kind")
    if answerable(question):
        actions = ["allow"] if widest_answer(question, record, widest) is not None and not record.get("orphaned") \
            else []
        actions += ["deny", "deny-once"]
        if block_refused(question, record, widest) is None:
            actions.append("block")
        return actions
    if question.get("applying") or kind not in (*REDECIDED, "dns") or (record.get("mcp") and not record.get("pid")):
        return []
    actions = []
    if question.get("state") in ("refused", "timeout") and past_cap(question, record, widest):
        actions.append("allow")
    if question.get("state") == "allowed" and kind in REDECIDED:
        actions.append("deny")
    forgotten = isinstance(question.get("result"), dict) and question["result"].get("forgotten")
    return actions + ([] if forgotten else ["ask-again"])


REMEMBERS_PROOFS = ("on connection", "certificate", "pinned")


def remembers_fields(question):
    """What "Allow always" of the connection QUESTION keeps, as fields ("remembers" of approvals list --json; the
    sentence "always" says it in English): {"tcp": the address, "host": the name, "verified": how it is proven} -
    the name only with a known proof; {} for none (review 2026-12-21 r3 L6)."""
    remembers = question.get("remembers") if isinstance(question.get("remembers"), dict) else {}
    tcp = remembers.get("tcp")
    if question.get("kind") != "connect" or not isinstance(tcp, str) or not tcp:
        return {}
    host, how = remembers.get("host"), remembers.get("verified")
    named = isinstance(host, str) and HOST.fullmatch(host) and how in REMEMBERS_PROOFS
    return {"tcp": shown(tcp, 60), **({"host": host, "verified": how} if named else {})}


def kept_always_questions():
    """{project: {question ids}}: the questions whose answer the project still keeps "always" (each remembered entry's
    details name its question; approvals forget takes the entry and so the mark away) - the lists say "kept always"
    of them, never only "for this run" (review 2026-12-21 r3 L2)."""
    kept = {}
    for project, entry in remembered().items():
        details = entry.get("details") if isinstance(entry.get("details"), dict) else {}
        kept[project] = {d["question"] for d in details.values()
                         if isinstance(d, dict) and isinstance(d.get("question"), str)}
    return kept


def listed(state="open", runs=None, ended=None):
    """The entries of `approvals list --state STATE --json`: the questions of the running sandboxes in STATE (STATES, or
    "all"), newest first, each with its "state", "actions" (entry_actions), "max_scope" for an allow and, answered,
    its "result". Everything the agent chose comes escaped (describe, origin, question_details), as in the table. A tool
    call's arguments in full: "details" (several lines), "details_whole": the line shows them whole too. ENDED: also
    the answers of the runs that ended (ended_listed: "ended": true, nothing to change); by default for every state but
    open, when no RUNS are given (the user, 2026-12-02: they must not vanish from the Allowed tab with their run)."""
    if ended is None:
        ended = runs is None
    widest = policy_scope()
    pending = questions(runs, answered=state != "open", late=state != "open") + \
        ([] if runs is not None else orphan_questions())
    entries = []
    kept_always = None
    for name, record, q in pending:
        if not q.get("state"):
            q = {**q, "state": result_state(q["result"]) if isinstance(q.get("result"), dict) else "open"}
        forgotten = bool((q.get("result") or {}).get("forgotten")) if isinstance(q.get("result"), dict) else False
        if state != "all" and q.get("state") != state:
            continue
        open_ = answerable(q)
        result = q.get("result") if isinstance(q.get("result"), dict) else None
        cap = widest_answer(q, record, widest) if open_ else past_cap(q, record, widest)
        if result and kept_always is None:
            kept_always = kept_always_questions()
        kept = bool(result) and isinstance(record.get("workspace"), str) and q.get("id") in kept_always.get(
            str(Path(record["workspace"]).expanduser().resolve()), ())
        entries.append({
            "id": shown(q.get("id")), "run": shown(name), "sandbox": origin(record),
            **({"orphaned": True, "orphaned_why": shown(record.get("orphaned_why"), 2000)} if record.get("orphaned")
               else {}),
            "kind": shown(q.get("kind")), "time": shown(q.get("time")), "question": describe(q),
            **({"host_kind": {**question_kind(q), "label": host_labels().kind_label(question_kind(q))}} if question_kind(q) else {}),
            "always": always(q).removeprefix("; "), "state": q.get("state", "open"), "answerable": open_,
            **({"remembers": remembers_fields(q)} if remembers_fields(q) else {}),
            **(question_times(q) if open_ and q.get("state") == "open" else {"timeout": q.get("timeout")
                                                                             if isinstance(q.get("timeout"), (int, float))
                                                                             else None, "seconds_left": None}),
            # (how long ago it was asked, by this host's clock: another machine's list counts on from it)
            **({"age": question_age(q)} if question_age(q) is not None else {}),
            **({"timed_out": shown(q.get("timed_out"))} if q.get("timed_out") else {}),
            **({"answered": shown(q["answered"])} if isinstance(q.get("answered"), str) and q["answered"] else {}),
            **({"tries": q["tries"]} if isinstance(q.get("tries"), int) else {}),
            **({"result": {**{k: shown(result.get(k), 300) for k in ("decision", "scope", "reason", "why", "changed")
                              if result.get(k) is not None},
                           # (the name the answer allowed - Allow the name -, not only the address: the lists say it)
                           **({"name": result["name"]} if isinstance(result.get("name"), str) and
                              HOST.fullmatch(result["name"]) else {}),
                           # (closed by a release meanwhile, not by a human's answer: the lists say so)
                           **({"released": True} if result.get("released") is True else {}),
                           # (the project keeps it: Allow always, Block always - the run holds it for the run)
                           **({"kept": "always"} if kept else {})}} if result else {}),
            **({"asked_again": True} if forgotten else {}),
            "actions": entry_actions(q, record, widest), "max_scope": cap,
            **({"allow_refused": DNS_ONCE} if open_ and q.get("kind") == "dns" and cap is None else {}),
            **((browser_fields(q.get("url")) if not cut_refusal(record) else
                {"url_refused": cut_refusal(record), **({"url_host": shown(url_host(q.get("url")), 253)}
                                                        if url_host(q.get("url")) else {})})
               if q.get("kind") == "browser" else {}),
            # The package guard's question: the package, its version, its age in days (None: unknown), the advisory
            # of a known malicious version, the command that allows it for the project.
            **({"package": {key: shown(value, 300) if isinstance(value, str) else value
                            for key, value in package_of(q).items()
                            if key in ("ecosystem", "name", "version", "age_days", "malicious", "new_name_days",
                                       "allow") and (value is None or isinstance(value, (str, int)))}}
               if package_of(q) else {}),
            # The secret guard's question: the host, what kind of secret where in the request (never a value), and
            # the command that allows it for the project.
            **({"secret": secret_shown(secret_of(q))} if secret_of(q) else {}),
            # A connection's NAME, offered beside its address (allow ID --name): the name, how it is proven.
            **({"name_offer": {"name": name_offer(q)["name"], "proof": name_offer(q)["proof"],
                               **({"every_address": True} if name_offer(q).get("every_address") is True else {})}}
               if open_ and name_offer(q) else {}),
            # The name the connection claims (the agent's word) and the domains a release from it may name
            # (approvals allow ID --name, --domain [DOMAIN]: the right-click menu's Release more); "again": the
            # run asked about this name before.
            **({"claimed": claimed_name(q), "domains": domain_levels(claimed_name(q))} if claimed_name(q) else {}),
            # The package mirrors, all of them for the run in one step (approvals allow ID --mirrors): a question about
            # one of them in a run with a workbench (--service bench), where the agent installs packages.
            **({"mirrors": mirrors_offer(q, record)} if open_ and mirrors_offer(q, record) else {}),
            # (a connection's destination: what Add a release… fills in where it names no name on port 443)
            **({"destination": shown(q.get("destination"), 60), "port": q["port"]} if q.get("kind") == "connect"
               and isinstance(q.get("port"), int) and not isinstance(q.get("port"), bool) else {}),
            # (what another machine says a connection, a lookup or a name with, in its own language: protocol, the
            # name released for HTTPS only, the name looked up or used)
            **({key: shown(q[key], 253 if key != "protocol" else 10) for key in ("protocol", "https_only")
                if isinstance(q.get(key), str) and q[key]} if q.get("kind") == "connect" else {}),
            **({"name": shown(q["name"], 253)} if q.get("kind") in ("dns", "name") and isinstance(q.get("name"), str)
               else {}),
            **({"destination": shown(q.get("destination"), 60)} if q.get("kind") == "name" and
               isinstance(q.get("destination"), str) else {}),
            **({"again": again_of(q)} if again_of(q) else {}),
            # The names the run's own DNS answered for the address of a SYN gate question (a hint, not a proof).
            **({"dns_hint": dns_hint_of(q)} if dns_hint_of(q) else {}),
            # The kind this question is of (young-packages, new-packages, pushes) and the buttons that answer the
            # whole kind for the run (allow|deny ID --all-of-kind): none for a known malicious package.
            **({"category": question_category(q), **({"kind_choices": kind_choices(q, record, widest)} if open_ else {})}
               if question_category(q) else {}),
            **({"details": question_details(q), "details_whole": arguments_whole(q)} if question_details(q) else {})})
    if ended and state != "open":
        entries += ended_listed(state)
    return sorted(entries, key=asked_order) if state == "open" else sorted(entries, key=answer_order, reverse=True)


def answer_order(entry):
    """What the answered questions of `approvals list` are sorted by, the newest first (reverse): when the answer was
    given ("answered"), for one nobody answered when it timed out, else when it was asked; then when it was asked, then
    its id as numbers (the clock, the process, a counter: the one asked last of the same second is the newer). Not the
    question's "time" alone - that is when it was asked, and one answered a minute later sat among those asked
    a minute later (the app's Allowed tab, 2026-12-01: "a strange order") - and never the order the runs were
    read in (several answered in one second kept the oldest first)."""
    ident = tuple(int(part) for part in str(entry.get("id")).split("-") if part.isdigit())
    return (str(entry.get("answered") or entry.get("timed_out") or entry.get("time") or ""),
            str(entry.get("time") or ""), ident)


# -- approvals watch: a long poll for the questions --
#
# The app asked every host `approvals list --state all --json` every 5 s over SSH (a Python start there each time). One
# `approvals watch` instead waits ON the host - looking at the approvals folders' stamps four times a second, which is a
# few stat calls - and answers when the questions (or their states) differ from what the caller's STAMP describes, or
# after at most WATCH_MAX seconds.
WATCH_MAX = 25  # seconds one watch waits at most (an SSH connection must not look dead; the caller asks again)
WATCH_TICK = 0.25  # seconds between two looks at the folders' stamps
WATCH_RUNS_EVERY = 2.0  # seconds between two looks at which sandboxes ask (a new sandbox's folder)
WATCH_FULL_EVERY = 5.0  # seconds after which the listing is made again whatever the folders say (an orphan, a clock)
WATCH_VOLATILE = ("seconds_left", "age")  # what changes by itself: not a change of the questions


def watch_timeout(value):
    """The seconds a watch waits for VALUE: at most WATCH_MAX, never negative; not a number: WATCH_MAX."""
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return WATCH_MAX
    if seconds != seconds:  # (nan)
        return WATCH_MAX
    seconds = max(0.0, min(seconds, WATCH_MAX))
    return int(seconds) if seconds == int(seconds) else seconds


def watch_stamp(entries):
    """A short word for ENTRIES (a listing): the same questions in the same states give the same stamp - the countdown
    (seconds_left) is no change."""
    import hashlib
    stable = [{key: value for key, value in entry.items() if key not in WATCH_VOLATILE} for entry in entries]
    return hashlib.sha1(json.dumps(stable, sort_keys=True, default=str).encode()).hexdigest()[:16]


def watch_folders():
    """The folders whose change can change the listing: every asking run's approvals folder, the ended runs' store."""
    folders = []
    with contextlib.suppress(Exception):
        folders += [Path(record["directory"]) / "approvals" for _, record in asking_runs()]
    with contextlib.suppress(Exception):
        store = ended_store()
        if store is not None:
            folders.append(store)
    return folders


def watch_look(folders, now_ns=None):
    """What the FOLDERS look like now, or None while one of them changed less than FOLDER_QUIET_NS ago (a second write
    may land within the same tick of the clock: look again, as watch() does)."""
    now_ns = time.time_ns() if now_ns is None else now_ns
    seen = []
    for folder in folders:
        try:
            info = os.stat(folder)
        except OSError:
            seen.append((str(folder), None))
            continue
        if now_ns - info.st_mtime_ns < FOLDER_QUIET_NS:
            return None
        seen.append((str(folder), info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns))
    return tuple(seen)


def settled_listing(state, ended):
    """(listed(STATE), settled): settled is False while an answer in it was being written (answer_unsettled)."""
    UNSETTLED.paths = []
    try:
        entries = listed(state, ended=ended)
        return entries, not UNSETTLED.paths
    finally:
        UNSETTLED.paths = None


def watched_list(state="all", since=None, timeout=WATCH_MAX, ended=True, sleep=time.sleep, clock=time.monotonic,
                 beat=None):
    """(entries, stamp): listed(STATE) as soon as it differs from what SINCE (a stamp this returned before) describes -
    at once without a SINCE or with one that is old - else after TIMEOUT seconds (watch_timeout) with the same stamp.
    A folder's stamp says when to list again; the listing's stamp (watch_stamp) says whether anything differs. BEAT:
    called at the start and every WATCHER_REFRESH seconds meanwhile (a watcher's heartbeat)."""
    deadline = clock() + watch_timeout(timeout)
    beaten = None
    if beat is not None:
        beat()
        beaten = clock()
    folders, looked = watch_folders(), clock()
    seen = watch_look(folders)
    entries, settled = settled_listing(state, ended)
    stamp = watch_stamp(entries)
    if since != stamp and (settled or since is None):
        return entries, stamp
    if not settled:  # an answer is being written: compared with what the caller has once it is there
        stamp = since
    listed_at = clock()
    while True:
        left = deadline - clock()
        if left <= 0:
            return listed(state, ended=ended), stamp  # (fresh: its countdown is current)
        sleep(min(WATCH_TICK, left))
        now = clock()
        if beat is not None and now - beaten >= WATCHER_REFRESH:
            beat()
            beaten = now
        if now - looked >= WATCH_RUNS_EVERY:
            folders, looked = watch_folders(), now
        look = watch_look(folders)
        if settled and look is not None and look == seen and now - listed_at < WATCH_FULL_EVERY:
            continue  # (an answer being written changes no folder's stamp: looked at again until it is there)
        seen, listed_at = look, now
        entries, settled = settled_listing(state, ended)
        new = watch_stamp(entries)
        if settled and new != stamp:
            return entries, new


# -- the answers of runs that ended --
#
# A run's questions are files in its run directory (approvals/ID.json, .done, .answer), which goes when the run ends
# (net.forget_ended, liveness.discard, the launcher's cleanup): the Approvals page's Allowed, Refused and Timed out tabs
# lost them with it (the user, 2026-12-02: they must stay, greyed out, with the session's name). The activity log has
# them too, but only where a run logs (--log-dir, no log at all), as sentences, and in files of up to 256 MiB; so what
# a run asked and what was answered is written to the host's state directory when the run ends, in the form
# `approvals list --json` lists it: one small file per run, written by the launcher (or by what cleans an ended run
# up) from the run directory - which the agent never reaches (it is not mounted into the sandbox), so no entry of it
# is the agent's word - and nothing is in it that the live list did not show (escaped, no tool call's arguments in
# full, no page address of a browser question).
ENDED_DIR = "approvals-ended"  # in the state directory (statedirs.ENDED_DIR)
ENDED_DAYS = 30  # kept this long (statedirs.ENDED_DAYS = APPROVALS_DAYS: an MCP server's decided questions go as late)
ENDED_RUNS = 200  # at most this many runs' files; the oldest go (statedirs.ENDED_RUNS)
ENDED_PER_RUN = 200  # the newest answers of a run, at most
ENDED_FILE_LIMIT = 256 << 10  # bytes of one run's file; fewer entries when it would be longer (and the most read)
ENDED_STATES = ("allowed", "refused", "timeout")
# What of a listed entry is kept: the text and the facts the page shows, nothing that acts on a live run.
ENDED_KEPT = ("id", "run", "sandbox", "kind", "time", "question", "always", "state", "timed_out", "answered", "tries",
              "result", "asked_again", "category", "claimed", "destination", "port", "package", "secret", "again",
              "protocol", "https_only", "name")  # (the last three: the app says the question in its language)
ENDED_CACHE = {}  # {path: ((mtime_ns, size), entries)}: a file read again only when it changed


def ended_store(create=False):
    """The folder of the ended runs' answers, or None: not there (and not CREATE), a link, or not this user's. A link
    in its place is not followed - what the human sees as answered is only what this user's sandbox-ai wrote."""
    path = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / ENDED_DIR
    if create:
        with contextlib.suppress(OSError):
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        info = path.lstat()
    except OSError:
        return None
    return path if stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() else None


def plain_values(value, keys=16):
    """The scalars of the dict VALUE, escaped and cut, as the live list shows them; {} for anything else."""
    if not isinstance(value, dict):
        return {}
    return {shown(key, 40): shown(item, 300) if isinstance(item, str) else item
            for key, item in list(value.items())[:keys] if isinstance(item, (str, int, float, bool)) or item is None}


def ended_form(entry):
    """What of the listed ENTRY of an ended run is written down (ENDED_KEPT). A browser question's address is not
    (its path and query may hold a login's code or a token): only the host it opened - review 2026-12-02 r1-4, the
    release note of 0.2.55 said so and the whole URL was kept."""
    found = {key: entry[key] for key in ENDED_KEPT if key in entry}
    if entry.get("kind") == "browser":
        host = entry.get("url_host")
        found["question"] = "open a page in your browser" + (f" (host {host})" if isinstance(host, str) and host
                                                             else "")
    return found


def ended_entry(raw, ended_at=None):
    """The entry of `approvals list --json` for RAW, one entry of an ended run's file - checked field by field, as
    anything read from a file is (a damaged or planted file lists nothing it should not: a question id of the right
    shape, a state answered questions have, escaped text) - or None. Nothing in it can be changed: "answerable" false,
    no "actions", no "max_scope"."""
    if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or not ID.fullmatch(raw["id"]) or \
            raw.get("state") not in ENDED_STATES or not isinstance(raw.get("run"), str) or not raw["run"]:
        return None

    def text(key, limit, default=""):
        return shown(raw[key], limit) if isinstance(raw.get(key), str) else default
    found = {"id": raw["id"], "run": text("run", 128), "sandbox": text("sandbox", 400),
             "kind": text("kind", 20, "?"), "time": text("time", 40), "question": text("question", 2000),
             "always": text("always", 400), "state": raw["state"], "answerable": False, "ended": True,
             "timeout": None, "seconds_left": None, "actions": [], "max_scope": None}
    if ended_at:
        found["ended_at"] = ended_at
    for key, limit in (("timed_out", 40), ("answered", 40), ("claimed", 253), ("destination", 60), ("protocol", 10),
                       ("https_only", 253), ("name", 253)):
        if isinstance(raw.get(key), str) and raw[key]:
            found[key] = text(key, limit)
    for key in ("tries", "port"):
        if isinstance(raw.get(key), int) and not isinstance(raw.get(key), bool):
            found[key] = raw[key]
    if raw.get("asked_again") is True:
        found["asked_again"] = True
    if raw.get("category") in DECIDE_CATEGORIES:
        found["category"] = raw["category"]
    result = plain_values(raw.get("result"), 8)
    if result:
        found["result"] = {key: value for key, value in result.items()
                           if key in ("decision", "scope", "reason", "why", "changed") and isinstance(value, str)}
        if isinstance(result.get("name"), str) and HOST.fullmatch(result["name"]):
            found["result"]["name"] = result["name"]  # (the name the answer allowed)
        if result.get("released") is True:
            found["result"]["released"] = True
    for key in ("package", "secret", "again"):
        if isinstance(raw.get(key), dict):
            found[key] = plain_values(raw[key])
    return found


def ended_name(record, directory):
    """The file name of the run in DIRECTORY (RECORD: its run.json): its name, PID and the PID's start time - a run
    of the same name started again (a session) has a file of its own."""
    name = record.get("run") if isinstance(record.get("run"), str) and record.get("run") else Path(directory).name
    numbers = [value if isinstance(value, int) and not isinstance(value, bool) else 0
               for value in (record.get("pid"), record.get("pid_start"))]
    return f"{re.sub(r'[^A-Za-z0-9._-]', '_', name)[:80]}.{numbers[0]}-{numbers[1]}.json"


def keep_ended(directory, now=None):
    """Write down what the run in DIRECTORY (its run directory, with its run.json and approvals/) asked and what was
    answered, as `approvals list` shows it now, before the directory goes: the answered, refused and timed-out
    questions, the newest ENDED_PER_RUN, in one file of the state directory (ENDED_FILE_LIMIT bytes at most: fewer, the
    oldest left out, when it would be longer). The same run again writes the same file. Old files go with it
    (trim_ended). The file's path, or None: nothing to keep, no folder to write into (a link, another user's)."""
    import tempfile
    directory = Path(directory)
    record = run_record(directory / "approvals")
    name = record.get("run") if isinstance(record.get("run"), str) and record.get("run") else directory.name
    found = listed("all", {name: {**record, "run": name, "directory": str(directory)}}, ended=False)
    entries = [ended_form(entry) for entry in found if entry.get("state") in ENDED_STATES][:ENDED_PER_RUN]
    now = time.time() if now is None else now
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))
    text = ""
    while entries:
        text = json.dumps({"version": 1, "run": shown(name, 128), "ended": stamp, "entries": entries})
        if len(text) <= ENDED_FILE_LIMIT:
            break
        entries = entries[:len(entries) * 3 // 4]
    if not entries:
        return None
    store = ended_store(create=True)
    if store is None:
        return None
    path = store / ended_name(record, directory)
    fd, temporary = tempfile.mkstemp(prefix=".tmp-", dir=store)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(text)
        os.utime(temporary, (now, now))
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise
    trim_ended(now)
    return path


def ended_files(store):
    """[(modified, path)] of the files in STORE, the newest first: regular files only, never a link."""
    found = []
    try:
        scanned = list(os.scandir(store))
    except OSError:
        return found
    for entry in scanned:
        try:
            info = entry.stat(follow_symlinks=False)
        except OSError:
            continue
        if entry.name.endswith(".json") and not entry.name.startswith(".") and stat.S_ISREG(info.st_mode):
            found.append((info.st_mtime, entry.path))
    return sorted(found, reverse=True)


def trim_ended(now=None, dry_run=False):
    """Remove what ENDED_DAYS and ENDED_RUNS no longer keep (the oldest files), and what a write that stopped midway
    left (.tmp-* older than an hour); how many files went. DRY_RUN: only count."""
    store = ended_store()
    if store is None:
        return 0
    now = time.time() if now is None else now
    removed = 0
    for index, (modified, path) in enumerate(ended_files(store)):
        if index >= ENDED_RUNS or now - modified > ENDED_DAYS * 86400:
            removed += 1
            if not dry_run:
                with contextlib.suppress(OSError):
                    os.unlink(path)
                ENDED_CACHE.pop(path, None)
    with contextlib.suppress(OSError):
        for entry in os.scandir(store):
            if entry.name.startswith(".tmp-") and not dry_run and now - entry.stat(follow_symlinks=False).st_mtime > 3600:
                with contextlib.suppress(OSError):
                    os.unlink(entry.path)
    return removed


def ended_listed(state="all"):
    """The entries of the ended runs' answers (keep_ended) in STATE ("all", or one of allowed, refused, timeout), as
    `approvals list --json` has them, each "ended": true, "ended_at" when its run ended; the files of the last
    ENDED_DAYS days, at most ENDED_RUNS of them, each read once until it changes (ENDED_CACHE). Nothing for "open"."""
    store = ended_store()
    if store is None or state == "open":
        return []
    now = time.time()
    found, seen = [], set()
    for modified, path in ended_files(store)[:ENDED_RUNS]:
        if now - modified > ENDED_DAYS * 86400:
            continue
        seen.add(path)
        try:
            info = os.stat(path)
            key = (info.st_mtime_ns, info.st_size)
            kept = ENDED_CACHE.get(path)
            if kept is None or kept[0] != key:
                if info.st_size > ENDED_FILE_LIMIT:
                    continue
                with open(path, "rb") as stream:
                    data = json.loads(stream.read(ENDED_FILE_LIMIT + 1))
                raw = data.get("entries") if isinstance(data, dict) else None
                ended_at = shown(data["ended"], 40) if isinstance(data, dict) and isinstance(data.get("ended"), str) \
                    else time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(modified))
                items = [ended_entry(item, ended_at) for item in (raw if isinstance(raw, list) else [])[:ENDED_PER_RUN]]
                kept = ENDED_CACHE[path] = (key, [item for item in items if item is not None])
        except (OSError, ValueError, RecursionError):
            continue
        found += [dict(entry) for entry in kept[1] if state == "all" or entry["state"] == state]
    for path in [path for path in ENDED_CACHE if path not in seen]:
        del ENDED_CACHE[path]
    return found


STATE_WORDS = {"open": "open", "timeout": "timed out", "allowed": "allowed", "refused": "refused"}


def origin(record):
    """Which sandbox asks: run name, workspace (~ for HOME) and session, from its run.json RECORD."""
    if not isinstance(record, dict):
        return ""
    workspace = str(record.get("workspace") or "")
    home = str(Path.home())
    if workspace == home or workspace.startswith(home + "/"):
        workspace = "~" + workspace[len(home):]
    parts = [shown(workspace, 200)] if workspace else []
    if record.get("name"):
        parts.append(f"name {shown(record.get('name'), 80)}")
    elif record.get("session"):
        parts.append(f"session {shown(record.get('session'), 80)}")
    name = shown(record.get("run"), 80) if record.get("run") else ""
    return f"{name} ({', '.join(parts)})" if name and parts else name or ", ".join(parts)


def run_record(approvals_dir):
    """run.json next to APPROVALS_DIR (the run's control directory), or {}."""
    try:
        record = json.loads((Path(approvals_dir).parent / "run.json").read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    return record if isinstance(record, dict) else {}


def resolve(name):
    import socket
    infos = socket.getaddrinfo(name, 443, type=socket.SOCK_STREAM)
    return sorted({info[4][0] for info in infos})


# Names that never exist (RFC 2606, RFC 6761), as the sandbox's side has them (runtime.RESERVED_NAMES: its DNS stub asks
# about none of them); an answer to a question for one from an older sandbox looks nothing up. Not example.com: it
# resolves.
RESERVED_NAMES = ("example", "invalid", "localhost", "test")
# How the answer that closes a lookup's question (close_missing) begins its line: what the app and the web interface
# find in its output (closed_note) to say so in one line instead of "allowed".
CLOSED_NOTE = "denied for the run: "
# How an answer to a question that is not open (answered elsewhere, withdrawn, its sandbox ended) is refused: the app
# finds it in the error output (pages.question_gone) and counts the question as done instead of failed.
NO_OPEN_QUESTION = "no open question "
# Why the sandbox refused the lookup of a reserved name at once (its log marks it "reserved"): the Blocked list's words.
RESERVED_WHY = ("a reserved name (RFC 2606/6761): it never exists, so its lookup is refused without a question - there "
                "is nothing to allow")


def no_such_name():
    """The error numbers of a definite answer that a name has no address: it does not exist, or has no A/AAAA record.
    Anything else (EAI_AGAIN, a timeout, no network) failed for now. (socket is imported here: 1 ms of every command.)"""
    import socket
    return {code for code in (socket.EAI_NONAME, getattr(socket, "EAI_NODATA", None)) if code is not None}


def reserved_name(name):
    """NAME is one of RESERVED_NAMES or below one (case and a final dot do not count)."""
    name = str(name).lower().rstrip(".")
    return any(name == suffix or name.endswith("." + suffix) for suffix in RESERVED_NAMES)


def closed_note(output):
    """What an answer's OUTPUT says after CLOSED_NOTE (the name does not exist: its question was closed), or None."""
    for line in str(output or "").splitlines():
        if line.strip().startswith(CLOSED_NOTE):
            return line.strip()[len(CLOSED_NOTE):]
    return None


class NoSuchName(ValueError):
    """A name that definitely has no address (FACT says so: "does not exist (...)", "is a reserved name ...")."""

    def __init__(self, host, fact):
        super().__init__(f"{host} {fact}")
        self.host, self.fact = host, fact


def name_lookup(host, record, resolver=None, ident=None, kept="the question stays open"):
    """The addresses of HOST for an answer of the run RECORD: through RESOLVER, else the run's VPN (never past it),
    else this host. NoSuchName when HOST definitely has none (a reserved name, never looked up; no such name; no
    address); ValueError for a lookup that failed for now (KEPT: what happens to its question IDENT; try again)."""
    import socket
    if reserved_name(host):
        raise NoSuchName(host, "is a reserved name (RFC 2606/6761): it never exists")
    vpn_resolver = None if resolver else net().vpn_resolver(record)
    where = "through the run's VPN" if vpn_resolver else "on this host"
    try:
        resolved = (resolver or vpn_resolver or resolve)(host)
    except UnicodeError:
        raise NoSuchName(host, "is no name that can exist (not valid IDNA)") from None
    except OSError as exc:
        why = shown(getattr(exc, "strerror", None) or exc, 160)
        if isinstance(exc, socket.gaierror) and exc.errno in no_such_name():
            nodata = exc.errno != socket.EAI_NONAME
            raise NoSuchName(host, f"{'has no address' if nodata else 'does not exist'} ({why})") from None
        again = f"sandbox-ai approvals allow {shown(ident, 40)}" if ident else "allow it again"
        raise ValueError(f"{shown(host)} could not be looked up ({where}: {why}): nothing was allowed, {kept} - "
                         f"try again ({again}) once the lookup works") from None
    if not resolved:
        raise NoSuchName(host, "has no address (no IPv4/IPv6 address)")
    return resolved


def close_missing(name, record, question, ident, missing, scope, auto=None, out=print, released=None):
    """The answer to lookup question IDENT whose name was allowed but has no address (MISSING, a NoSuchName): the
    question is closed - denied for the run with why, nothing opened, nothing kept for the project (SCOPE "always"
    says so) - and that is said in one line beginning with CLOSED_NOTE. Returns the reply written."""
    reply = {"decision": "deny", "scope": "run", "why": shown(str(missing), 300)}
    if auto:
        reply["by"] = AUTO_BY
    elif released:
        reply.update(by=RELEASED_BY, released=shown(str(released), 260))
    write_answer(record, ident, reply)
    notes = [f"{CLOSED_NOTE}{shown(str(missing), 300)} - nothing was opened and the question is closed (take it back "
             f"once the name exists: sandbox-ai approvals ask-again {shown(ident, 40)})"]
    if scope == "always":
        notes.append("not remembered for the project: a name without an address is not pinned")
    LOG.info("approvals", f"{shown(name)}: question {shown(ident, 80)} allowed, but closed: {shown(str(missing), 300)}"
                          f"{' (automatically: --ask allow)' if auto else ''}: {describe(question)}")
    out(f"{shown(name)}: deny (run): {describe(question)}" + "".join(f"\n  {shown(note, 1000)}" for note in notes))
    return reply


def write_answer(record, ident, reply):
    """REPLY as the answer to question IDENT of the run RECORD (its .answer file, for the supervisor)."""
    path = Path(record["directory"]) / "approvals" / f"{ident}.answer"
    # Its own temporary file: the app and `approvals allow` may answer at the same moment (one shared name: the
    # other's rename found it gone, and the two writes could run into each other). The last answer stays.
    temporary = path.with_name(f".{ident}.answer.{os.getpid()}-{threading.get_ident()}")
    temporary.write_text(json.dumps(reply))
    os.replace(temporary, path)
    return path


def released_items(question, reply):
    """What an "allow" REPLY to the network QUESTION opens for the run, as keep's listing has it ([] for a question of
    another kind): a lookup's or an allowed name's host (--allow-host NAME), a connection's address and port
    (--allow-tcp ADDRESS:PORT)."""
    name = reply.get("name") if isinstance(reply.get("name"), str) else \
        question.get("name") if question.get("kind") == "dns" else None
    made = {"source": "approval", "scope": reply.get("scope")}
    if isinstance(name, str) and HOST.fullmatch(name):
        return [{**made, "kind": "host", "value": name, "option": ["--allow-host", name]}]
    if question.get("kind") != "connect":
        return []
    address, port = question.get("address"), question.get("port")
    # Each port the question showed (a SYN gate's question for an address covers them all: r2 L1).
    targets = [tcp_target(each) for each in group_destinations(question)] or [tcp_target(
        question.get("destination") or (f"[{address}]:{port}" if ":" in str(address) else f"{address}:{port}"))]
    return [{**made, "kind": "address", "value": target["tcp"], "option": ["--allow-tcp", target["tcp"]]}
            for target in targets if target]


def keep_for_resume(record, question, reply, drop=False, answered_only=False):
    """An answer "allow" for the run (REPLY) to QUESTION of the run RECORD, kept with its session at once (DROP: taken
    back; ANSWERED_ONLY: only what an answer kept, not what net allow gave - an ask-again): keep.note_released. Never
    raises; the note to say when it could not be kept (a full disk), else None."""
    with contextlib.suppress(Exception):  # noqa: BLE001 - the answer holds for the run whatever this does
        items = released_items(question, reply)
        if items and net().keep_module().note_released(
                record, items, drop=drop, source="approval" if drop and answered_only else None) is None:
            return NOT_KEPT
    return None


NOT_CONFIRMED = "the sandbox has not confirmed it yet"
NOT_KEPT = "not kept for this session's next start: its folder could not be written (a full disk?)"


def public_addresses_of(address):
    """ADDRESS is one public_addresses keeps."""
    try:
        return bool(public_addresses("-", [address]))
    except ValueError:
        return False


class NonPublic(ValueError):
    """A name that resolves only to addresses that are not public (this host, the LAN, a VPN): opened only by the
    human's own choice (approvals allow ID --private, asked on a terminal, a button in the app and the web)."""


# What an answer says of such a name (the app and the web read it, and offer the choice): PRIVATE_SAID's words.
PRIVATE_SAID = "resolves only to non-public addresses"
PRIVATE_CHOICE = "open them anyway only if you mean it: --private"


def pentest_on(record):
    """The run RECORD (its run.json) is in Pentest Mode (`sandbox-ai pentest RUN`: run.json "pentest" on)."""
    marked = record.get("pentest") if isinstance(record, dict) else None
    return isinstance(marked, dict) and marked.get("on") is True


def open_run(record):
    """The run RECORD (its run.json) is in the security mode open - started so, switched to it (`sandbox-ai mode RUN
    open`) or in Pentest Mode (`sandbox-ai pentest RUN`, run.json "pentest" on): the human's "everything allowed",
    where the launcher's own answer (--ask allow, Pentest Mode's, a start's released wildcard) opens a name's private
    and link-local addresses too and a lookup with a canary token goes on (canaries=report: the DNS stub reported it)."""
    if not isinstance(record, dict):
        return False
    mode, pentest = record.get("mode"), record.get("pentest")
    return (isinstance(mode, dict) and mode.get("name") == "open") or \
        (isinstance(pentest, dict) and pentest.get("on") is True)


def public_addresses(name, addresses):
    """The public ones of ADDRESSES; refuses (NonPublic) when there are none (a name the agent controls may resolve
    to this host, the LAN or a VPN: those are opened only by the human's choice, --private)."""
    # Global and no NAT64 (a local translator turns those into any IPv4 address: the LAN, this host).
    nat64 = (ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("64:ff9b:1::/48"))
    public = [a for a in addresses if (lambda ip: ip.is_global and not (ip.version == 6 and any(ip in n for n in nat64))
                                       )(ipaddress.ip_address(a.split("%")[0]))]
    if not public:
        raise NonPublic(f"{shown(name)} {PRIVATE_SAID} ({', '.join(addresses) or 'none'}: this host, your network or "
                        "a VPN)")
    return public


def private_release(run, host, resolved, scope, notes):
    """The human's choice for a name HOST of RUN that resolves only to non-public addresses RESOLVED (--private): its
    addresses opened as `net allow RUN --allow-host HOST` opens them (its checks: the policy, the security mode;
    always also --keep, into the trusted project file). ValueError: net allow refused it."""
    said, refused = [], []
    status = net().main(["allow", run, "--allow-host", host, *(["--keep"] if scope == "always" else [])],
                        out=said.append, brief=True, prog="approvals allow", err=refused.append,
                        resolver=lambda hosts: {each: list(resolved) for each in hosts})
    if status != 0:
        raise ValueError("; ".join(line.removeprefix("sandbox-ai approvals allow: ") for line in refused) or
                         "net allow refused it")
    notes.append(f"{host} -> {', '.join(resolved)} (not public: opened as you chose, --private)")


def private_asked(error, host, private):
    """PRIVATE (--private given), else on a terminal the human's yes (No first) to opening ERROR's (NonPublic) name
    HOST that points only at non-public addresses. False: ERROR stands, with the choice named."""
    if private:
        return True
    return net().fixes_module().choice_asked(f"{shown(str(error), 400)}: open them anyway")


def wait_done(path, seconds):
    """The supervisor's result for an answer (its .done file), or {} after SECONDS."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            result = json.loads(path.read_text())
            return result if isinstance(result, dict) else {}
        except (OSError, ValueError, RecursionError):
            if time.monotonic() >= deadline:
                return {}
            time.sleep(0.1)


def not_applied(ident, applied, name, scope):
    """The error of an allow the sandbox refused to apply (its .done says: deny, "could not be applied: ..."): the
    human clicked allow, nothing was opened - never said as allowed (user 2026-12-10)."""
    reason = shown(applied.get("reason", "no reason"), 200)
    LOG.warning("approvals", f"{shown(name)}: question {shown(ident, 80)}: allow ({scope}) was refused by the sandbox: "
                             f"{reason}")
    return ValueError(f"{shown(ident, 80)}: not allowed - the sandbox did not apply it ({reason}); nothing was opened "
                      "and the agent's next try is refused")


def answer(ident, decision, scope="once", runs=None, resolver=None, opener=None, out=print, wait=10.0,
           no_open=False, auto=None, name=False, domain=None, confirm=None, released=None, every_address=False,
           address=False, mirrors=False, private=False):
    """Write the answer to question IDENT; side effects the supervisor cannot do itself happen here:
    a name is resolved and pinned, a browser is opened, an "always" is remembered for the project. NO_OPEN (a browser
    question only): allowed without opening the page on this host (the human opened it where they are: the web
    interface or the app on another machine). AUTO: given by --ask allow, not by a human (auto_answer): True, or
    the reason it could not allow (with a deny); the answer says so (AUTO_BY) and is recorded with AUTO_REASON.
    NAME (a connection question that offers its name: name_offer): the NAME is allowed, not only the address - for the
    run and always it is resolved and pinned as a lookup's answer is (and always remembered for the project), and every
    address that proves to be it passes (address_by_name); a name proven by this host's resolver must have the
    question's address now. A NAME the question does not offer (only the agent's claim: the name cannot be proven
    for this connection now), and DOMAIN (True: the name's registrable domain; else one of domain_levels), are
    released as `net allow` releases them (release_from_question); CONFIRM(risk) answers a shared service's risk.
    RELEASED (answer_wildcard): the host answers by itself for what the start released (a wildcard, a name): the
    answer says so (RELEASED_BY) and is recorded with RELEASED_REASON, not as a human's. EVERY_ADDRESS (with NAME, a
    question whose offer has "every_address": its name keeps asking at new addresses): the name at every address for
    the run - the agent picks the address, each connection proves the name by its certificate. ADDRESS (a connection
    question): EVERY port of its address, as `net allow RUN --allow-net ADDRESS` opens it (release_address) - a port
    scan's next ports are asked about no more. MIRRORS (a question about a package mirror in a run with a workbench:
    mirrors_offer): every package mirror for the run (release_mirrors), this question's connection with them.
    PRIVATE (a lookup whose name points only at non-public addresses: this host, the LAN, a VPN): those are opened, as
    `net allow RUN --allow-host NAME` opens them - the human's choice (private_release); without it such a name is
    refused (NonPublic), asked on a terminal."""
    if decision not in ("allow", "deny") or scope not in ("once", "run", "always"):
        raise ValueError("decision allow|deny, scope once|run|always")
    if address and decision != "allow":
        raise ValueError("--address goes with allow (of a connection question)")
    if address and (name or domain is not None or every_address):
        raise ValueError("--address, --name or --domain: not both")
    if mirrors and (decision != "allow" or address or name or domain is not None or every_address):
        raise ValueError("--mirrors goes with allow alone (of a question about a package mirror)")
    if domain is not None and decision != "allow":
        raise ValueError("--domain goes with allow (of a connection question that names a host)")
    if domain is not None and name:
        raise ValueError("--name or --domain, not both")
    if no_open and decision != "allow":
        raise ValueError("--no-open goes with allow (of a browser question)")
    if name and decision != "allow":
        raise ValueError("--name goes with allow (of a connection question that offers its name)")
    if every_address and (decision != "allow" or scope == "once" or domain is not None):
        raise ValueError("--every-address goes with allow --scope run or always (of a connection question that offers "
                         "its name at every address)")
    allow_name = bool(name) or bool(every_address)  # (NAME below is each match's run)
    widest = policy_scope()
    if decision == "allow" and SCOPES.index(scope) > SCOPES.index(widest):
        raise ValueError(f"the administrator's policy allows answers up to --scope {widest}")
    # (also one nobody answered in time: it stays open, and its answer counts for the request's next try)
    matches = [entry for entry in questions(runs, late=True) if entry[2].get("id") == ident]
    if not matches and runs is None:
        # A question of an orphaned run (its supervisor on the host is gone, its pod runs on): a deny only takes away
        # and is written for the supervisor in its sandbox; an allow is refused - fail closed: nothing supervises it.
        matches = [entry for entry in orphan_questions() if entry[2].get("id") == ident
                   and entry[1].get("orphaned")]
        if matches and decision == "allow":
            record = matches[0][1]
            LOG.info("approvals", f"answer allow to {shown(ident, 80)} refused: {shown(matches[0][0])} is orphaned")
            raise ValueError(net().orphaned_text({"name": (record.get("orphan") or {}).get("name") or matches[0][0],
                                                  "orphaned_why": record.get("orphaned_why")}, "approvals allow"))
    if len(matches) > 1:
        raise ValueError(f"{shown(ident)} names questions of several sandboxes "
                         f"({', '.join(shown(m[0]) for m in matches)}); answer it in the app or wait")
    for name, record, question in matches:
        kind = question.get("kind")
        notes, pin = [], None
        if no_open and kind != "browser":
            raise ValueError(f"--no-open is for browser questions only; {shown(ident)} is a {shown(kind, 20)} question")
        if address:  # every port of the question's address: as net allow --allow-net opens it
            return release_address(name, record, question, scope, out=out, wait=min(wait, RELEASED_WAIT))
        if mirrors:  # every package mirror for the run: as net allow --allow-host opens each
            return release_mirrors(name, record, question, out=out, wait=min(wait, RELEASED_WAIT))
        offer = name_offer(question) if allow_name else None
        if every_address and (offer is None or offer.get("every_address") is not True):
            raise ValueError(f"question {shown(ident)} does not offer its name at every address (offered where the "
                             "name keeps asking at new addresses, each proven by its certificate)")
        if domain is not None or allow_name and offer is None:
            # A domain, or a name this connection cannot prove now: released as net allow releases it; the question
            # goes on where the release covers it (the supervisor's ApprovalBroker.covered), else it stays open.
            return release_from_question(name, record, question, scope, domain=domain, resolver=resolver, out=out,
                                         confirm=confirm, wait=min(wait, RELEASED_WAIT))
        # The run's security mode (run.json) caps answers too; its supervisor holds the same cap.
        mode = record.get("mode") if isinstance(record, dict) and isinstance(record.get("mode"), dict) else {}
        cap = mode.get("approval_scope", "always")
        if decision == "allow" and kind == "dns" and widest_answer(question, record, widest) is None:
            raise ValueError(f"{shown(question.get('name'))}: {DNS_ONCE}")
        if decision == "allow" and scope == "always" and question.get("this_host") is True:
            scope, notes = "run", [THIS_HOST_RUN]
        if decision == "allow" and cap in SCOPES and SCOPES.index(scope) > SCOPES.index(cap):
            scope, notes = cap, [f"the security mode {shown(mode.get('name'), 20)} of this run approves at most "
                                 f"for {'the run' if cap == 'run' else 'once'}"]
        remembered_push = None
        if decision == "allow" and kind == "push" and scope == "always":
            # A push with privacy warnings: "always" remembers each warning's rule id for this repository for the
            # project (what the question names: push_entries); this run holds it for the run, and its supervisor
            # also for the run's later pushes (the answer's "remembered" mark). Nothing exact to name: the run only.
            if push_entries(question) and record.get("workspace"):
                scope, remembered_push = "run", push_entries(question)
            else:
                scope, notes = "run", ["pushes are approved at most for the run" + (
                    "" if push_entries(question) else " (the privacy check named no rule of its warnings, or this "
                    "repository cannot be named exactly: nothing to remember)")]
        if decision == "allow" and scope != "once" and malicious_package(question):
            scope, notes = "once", [MALICIOUS_ONCE]
        if decision == "allow" and kind in ("ssh-legacy-crypto", "ssh-pin-host") and scope != "once":
            scope, notes = "once", ["an SSH proxy question is answered once: the proxy remembers the answer itself for the run"]
        if decision == "allow" and kind == "ssh-sign" and scope != "once":
            scope, notes = "once", ["an SSH signature is allowed once: every signature is asked (ssh-keys add --confirm)"]
        if decision == "allow" and kind == "bridge" and scope != "once" and question.get("write"):
            scope, notes = "once", ["a write across a bridge is allowed once: every write is asked"]
        elif decision == "allow" and kind == "bridge" and scope == "always":
            scope, notes = "run", ["a call across a bridge is allowed at most for the bridge's life"]
        remembered_request = None
        if decision == "allow" and kind == "mcp" and question.get("server_request") and scope == "always":
            # What a server asks of the agent's side (runtime.McpGateway.decide_request): "always" remembers exactly
            # that server and kind (and the one host of a URL elicitation or upload) for the project; the run
            # counts it for the run.
            entry = question.get("remember")
            if request_entry(entry) and entry.split(":", 2)[1] == question.get("server") and record.get("workspace"):
                scope, remembered_request = "run", entry
            else:
                scope, notes = "run", ["this request of the server's cannot be named exactly (its URL reads differently "
                                       "to different parsers, or it goes to several hosts): allowed for the run"]
        remembered_privacy = None
        if decision == "allow" and privacy_question(question) and scope == "always":
            # A privacy warning: "always" remembers each warning's rule id to this host for the project; the run
            # counts it for the run.
            if privacy_entries(question) and record.get("workspace"):
                scope, remembered_privacy = "run", privacy_entries(question)
            else:
                scope, notes = "run", ["this warning's rule id cannot be remembered (not a plain name): allowed for "
                                       "the run"]
        kept_decision = None
        if decision == "allow" and guard_question(question) and scope == "always":
            # The URL guard's: "always" is the decision for its host in the project file (--decide KIND@HOST=VALUE); this
            # run holds it for the run at once.
            if record.get("workspace"):
                scope, kept_decision = "run", guard_key(question)
            else:
                scope, notes = "run", ["no project file to keep it in: allowed for the run"]
        remembered_package = None
        if decision == "allow" and scope == "always" and package_remembers(question):
            # The package guard's (a young version, a new name): "always" is that exact version on the allow-list of
            # every project (sandbox-ai packages allow SPEC --everywhere); this run holds it for the run at once.
            scope, remembered_package = "run", package_remembers(question)
        if decision == "allow" and kind in ("http", "mcp", "tool") and scope == "always":
            scope, notes = "run", ["requests and tool calls are approved at most for the run (an MCP server's run "
                                   "lasts until it stops); to allow them always, write a rule"]
        if decision == "allow" and kind == "device" and scope == "always":
            scope, notes = "run", ["a device is approved at most for the run (with run, a replug is not asked "
                                   "about again); to allow it always, write a device rule"]
        if decision == "allow" and kind == "dns" and scope == "once":
            scope, notes = "run", ["a name stays pinned for the run"]
        if decision == "allow" and kind == "mcp-tools" and scope == "always":
            # The list the question showed becomes the project's pin (mcp_pins.py): its later starts take it as known.
            try:
                kind = question.get("list") if question.get("list") in ("prompts", "resources", "resourceTemplates", "instructions") \
                    else "tools"
                pins_module().pin_answer(record["workspace"], question.get("server"), question.get("pin"),
                                         question.get("definitions"), ident, kind,
                                         merge=question.get("merge") is True)
                notes.append(f"the {noun_of(kind)} definitions of {shown(question.get('server'), 40)} are pinned for "
                             "this project (sandbox-ai mcp tools)")
            except (OSError, ValueError, KeyError, TypeError) as exc:
                scope, notes = "run", [f"not pinned for the project ({shown(exc, 300)}): allowed for the run"]
        later = {"mcp_request": remembered_request} if remembered_request else \
            {"privacy": remembered_privacy} if remembered_privacy else \
            {"push": remembered_push} if remembered_push else None  # remembered for the project once the
        # sandbox has applied the answer
        if decision == "allow" and kind == "mcp-egress" and scope == "always":
            # What is kept is the server's destination for the project (its later starts reach it without a question).
            subject = question.get("name") or question.get("address")
            entry = egress_entry(question.get("server"), subject, question.get("port"))
            if egress_entry_valid(entry) and record.get("workspace") and (
                    not question.get("name") or (policy_allows_host(question["name"])
                                                 and not canary_in_name(record, question["name"]))):
                later = {"mcp_egress": entry}
            else:
                scope, notes = "run", ["this destination cannot be remembered (outside the administrator's policy, "
                                       "or no project file): allowed for the run"]
        if decision == "allow" and kind == "name" and scope == "always":
            # The NAME is what is remembered (a host of the project: the address stays as it was opened); this run
            # holds the answer for the run.
            host = question.get("name")
            if isinstance(host, str) and HOST.fullmatch(host) and record.get("workspace") and policy_allows_host(host) \
                    and not canary_in_name(record, host):
                later = {"host": host}
            else:
                scope, notes = "run", ["this name cannot be remembered (outside the administrator's policy, or no project "
                                       "file): allowed for the run"]
        capped = block_refused(question, record, widest) if decision == "deny" and scope == "always" else None
        if capped and capped[0] != "block-kind":
            # (the policy or the security mode keeps nothing for the project: a deny for the run, r3 M3)
            scope, notes = "run", notes + [f"Block always is {capped[1]}: denied for this run"]
        if decision == "deny" and scope == "always":
            # Blocked for this project: refused at once at every later start; in this run it counts for the run.
            scope = "run"
            if kind == "dns" and isinstance(question.get("name"), str) and HOST.fullmatch(question["name"]):
                later = {"host": question["name"], "blocked": True}
            elif kind == "connect":
                address, port = str(question.get("address", "")), int(question.get("port", 0))
                later = {"tcp": f"[{address}]:{port}" if ":" in address else f"{address}:{port}", "blocked": True}
            else:
                notes.append("only names and addresses are blocked always; this one is denied for the run")
        reply = {"decision": decision, "scope": scope, **({"remembered": True} if remembered_push else {})}
        if auto:
            reply["by"] = AUTO_BY
            if isinstance(auto, str):
                reply["why"] = shown(auto, 300)
        elif released:
            reply.update(by=RELEASED_BY, released=shown(str(released), 260))
        if decision == "allow" and kind == "dns":
            host = question.get("name")
            if not isinstance(host, str) or not HOST.fullmatch(host):
                raise ValueError(f"not a host name: {shown(host)}")
            if canary_in_name(record, host) and not open_run(record):  # looked up here, the token would leave
                # through this host's DNS (the mode open, Pentest Mode: canaries=report - the stub reported it)
                raise ValueError(f"{shown(host)} carries a canary token of the run: it is never looked up")
            # A run with --vpn: through the VPN's resolvers (its container), never past it. Allowing a name pins its
            # addresses: one that has none (it does not exist, no A/AAAA record, a reserved name) closes the question
            # - its answer can find nothing later either (user 2026-11-20); one that failed for now keeps it open.
            try:
                resolved = name_lookup(host, record, resolver, ident)
            except NoSuchName as missing:
                return close_missing(name, record, question, ident, missing, scope, auto, out, released)
            privately = False  # (the human's choice: net allow opened and pinned them - private_release)
            try:
                addresses = public_addresses(host, resolved)
            except NonPublic as exc:
                # (the mode open, Pentest Mode: private and link-local addresses by any name - the human's
                # "everything allowed", so the launcher's own answer opens them as --private does)
                if (auto or released) and not open_run(record) or \
                        not (auto or released) and not private_asked(exc, host, private):
                    raise NonPublic(f"{exc}; {PRIVATE_CHOICE}") from None
                private_release(name, host, resolved, scope, notes)
                addresses, privately = list(resolved), True
            if len(addresses) < len(resolved):
                notes.append("not opened (not public): " + ", ".join(a for a in resolved if a not in addresses))
            reply["addresses"] = addresses
            if not privately:
                pin = {host: addresses}  # (after the sandbox opened them: see PIN_WAIT)
                notes.append(f"{host} -> {', '.join(addresses)}")
            if scope == "always" and not privately:  # (net allow --keep kept the private one)
                later = {"host": host}
        elif decision == "allow" and offer is not None:
            # The NAME: never a wildcard, inside the administrator's ceiling, never one with a canary token. Looked up
            # here (through the run's VPN): proven by this host's resolver, it must have the question's address; for
            # the run (or always) it is pinned as a lookup's answer is.
            host = offer["name"]
            if not policy_allows_host(host):
                raise ValueError(f"{shown(host)} lies outside the administrator's policy (allow_hosts)")
            if canary_in_name(record, host):
                raise ValueError(f"{shown(host)} carries a canary token of the run: it is never looked up")
            address = str(question.get("address", ""))
            if offer["proof"] == "resolver" or scope != "once":
                try:
                    resolved = name_lookup(host, record, resolver, ident)
                except NoSuchName as missing:
                    raise ValueError(f"{shown(str(missing), 300)}: allow its address instead") from None
                if offer["proof"] == "resolver" and address not in {a.split("%")[0] for a in resolved}:
                    raise ValueError(f"this host's resolver does not give {shown(host)} the address {shown(address, 60)}"
                                     f" ({', '.join(shown(a, 60) for a in resolved[:6])}): nothing proves the "
                                     "connection is to that name - allow its address instead")
                if scope != "once":
                    addresses = public_addresses(host, resolved)
                    reply["addresses"] = addresses
                    pin = {host: addresses}
                    notes.append(f"{host} -> {', '.join(addresses)}; every other address of it passes once it proves "
                                 "to be it")
            reply["name"] = host
            if every_address:
                reply["every_address"] = True
                notes.append(f"{host} at every address until this sandbox stops: the agent picks the address, each "
                             "connection must show the name's certificate")
            if scope == "always":
                later = {"host": host}
        elif decision == "allow" and kind == "connect" and scope == "always":
            # The address, unless the sandbox proves the name the agent sent (its .done says, see below).
            address, port = str(question.get("address", "")), int(question.get("port", 0))
            later = {"tcp": f"[{address}]:{port}" if ":" in address else f"{address}:{port}"}
            wait = max(wait, VERIFY_WAIT)
        elif decision == "allow" and kind == "browser":
            url = question.get("url", "")
            if not isinstance(url, str) or not URL.fullmatch(url):
                raise ValueError("only http(s) URLs are opened")
            if no_open and cut_refusal(record):
                # Opened where you are, your browser would still fetch the agent's URL for it, past the cut.
                raise ValueError(f"{shown(ident)}: not allowed - {cut_refusal(record)}")
            if no_open:
                notes.append("not opened on this host (--no-open): open it where you are")
            elif net().tor_record(record):
                # Your browser would reach the agent's URL from your own address, past the run's Tor.
                notes.append("not opened: this run goes through Tor, and your browser would open the URL from your "
                             "own address; open it in Tor Browser if you mean to")
            elif internet_cut(net().cut_state(record["directory"])):
                # The run's kill switch cuts the internet: your browser would reach it for the agent.
                notes.append(f"not opened: the run's network is cut (sandbox-ai net cut: "
                             f"{net().cut_state(record['directory'])}); lift the cut first if you mean to open it")
            else:
                # A login's callback to the sandbox's loopback (redirect_uri=http://127.0.0.1:PORT/...): relayed once.
                _, note = oauth_relay().start(ident, url, record_dir=record["directory"])
                notes += [note] if note else []
                try:
                    (opener or open_browser)(url)
                except (OSError, ValueError) as exc:
                    # (a host without a browser - a server over SSH: allowed all the same, as --no-open allows it, and
                    # the page said to open where you are; before, the answer was refused and the question stayed
                    # open - dead-end round R25)
                    notes.append(f"not opened here ({shown(str(exc), 200)}): open it where you are: {shown(url, 2000)}")
        path = write_answer(record, ident, reply)
        unkept = False  # an "always" not remembered for the project (kept for the session's next start instead)
        if kept_decision:
            try:
                keep_decisions(record, [kept_decision], lambda text: notes.append(text))
            except (OSError, ValueError) as exc:  # (it holds for the run: said, not undone)
                notes.append(f"not kept for the project's later starts: {shown(exc, 400)}")
        if pin and released:
            net().update_hosts(record, pin)  # (a lookup below a wildcard: its stub is answered with these addresses by the supervisor, in order)
        elif pin:
            # The name resolves from now on (the sandbox's stub and libc read /etc/hosts at once): the agent's next try
            # connects within milliseconds, so its addresses must be open by then. The supervisor opens them when it
            # reads the answer (every 0.2 s, every second for a question that timed out): pinned after its .done -
            # never before (the retry met a closed firewall), and not at all where it did not apply the answer.
            applied = wait_done(path.with_suffix(".done"), min(wait, PIN_WAIT))
            if applied.get("decision") == "deny":
                raise not_applied(ident, applied, name, scope)
            if not applied:
                notes.append(NOT_CONFIRMED)
            net().update_hosts(record, pin)
        elif decision == "allow" and kind == "connect" and not later and not auto and not released:
            # The sandbox opens the address when it reads the answer (0.2 s): said "allowed" only once it did - a
            # refusal (the kill switch, nft) is an error here, as the page, the web interface and a phone show it.
            applied = wait_done(path.with_suffix(".done"), min(wait, PIN_WAIT))
            if applied.get("decision") == "deny":
                raise not_applied(ident, applied, name, scope)
            if not applied:  # (kept for the next start; dropped there if the sandbox refuses it later: r5 L2)
                notes.append(NOT_CONFIRMED)
        if remembered_package:
            # Only what the sandbox accepted is remembered (as below): a question that timed out meanwhile, or an
            # answer the supervisor could not apply, must not open other projects.
            result = wait_done(path.with_suffix(".done"), wait)
            if result.get("decision") == "allow":
                try:
                    added, refused = packages_module().allow(None, [remembered_package])
                    notes.append(f"not remembered: {shown(remembered_package, 300)} is a known malicious version"
                                 if refused else f"remembered in every project ({shown(remembered_package, 300)}): "
                                 "this version is not asked about again, in this run or at any later start "
                                 f"(sandbox-ai packages forget {shown(remembered_package, 300)} --everywhere)")
                except (OSError, ValueError) as exc:
                    notes.append(f"not remembered for later starts: {shown(exc, 400)}")
            else:
                notes.append("not remembered: the sandbox did not apply it ("
                             f"{shown(result.get('reason', 'no reply'), 200)})")
        if kind == "browser":  # nobody waits for these in the sandbox (whole or not at all: a watch may look)
            temporary = path.with_name(f".{ident}.done.{os.getpid()}-{threading.get_ident()}")
            temporary.write_text(json.dumps({**reply, "reason": answered_reason(reply)}))
            os.replace(temporary, path.with_name(f"{ident}.done"))
        kept = None  # a name or an address kept for the project: said once, short (kept_text, r3 M5)
        if later:
            # Only what the sandbox accepted is remembered: a question that timed out meanwhile, or an answer the
            # supervisor could not apply, must not open the next start.
            result = wait_done(path.with_suffix(".done"), wait)
            details = {"question": ident, "kind": kind, "asked": what({**question, "remembers": None})[:300],
                       **({"server": shown(question.get("server"), 64), "method": shown(question.get("tool"), 64)}
                          if later.get("mcp_request") else {})}
            if kind == "dns":
                details["verified"] = "lookup"
            if kind == "name":
                details["verified"] = "name"  # (the human allowed it from a question about a name on an open address)
            if offer is not None:
                details["verified"] = "name"  # the human allowed the name itself (the question's name offer)
            proof = None
            if offer is None and kind == "connect" and not later.get("blocked"):
                later, details, proof = proven(question, result, later, details)
            if result.get("decision") == ("deny" if later.get("blocked") else "allow"):
                try:
                    remember(record["workspace"], **later, details=details)
                    if kind == "connect" and later.get("tcp"):  # (the SYN gate's question for an address: each port)
                        for each in group_destinations(question)[1:]:
                            remember(record["workspace"], **{**later, "tcp": each},
                                     details={**details, "destination": each})
                    # No confirmation before an "always" (a click acts): its line says what outlives the run.
                    if kind in ("connect", "dns", "name") and (later.get("host") or later.get("tcp")):
                        kept = {"subject": later.get("host") or later.get("tcp"), "blocked": bool(later.get("blocked")),
                                "how": kept_how(details)}
                    notes.append("refused at every later start of this project without a question" if
                                 later.get("blocked") else
                                 f"remembered for this project ({later['mcp_egress']}): the server reaches it at the "
                                 "project's later starts without a question" if later.get("mcp_egress") else
                                 f"remembered for this project ({later['mcp_request']}): the server's same request "
                                 "is not asked about again at its later starts" if later.get("mcp_request") else
                                 f"remembered for this project ({', '.join(later['privacy'])}): this warning to this "
                                 "host is not asked about again at its later starts" if later.get("privacy") else
                                 f"remembered for this project ({', '.join(later['push'])}): a push to this "
                                 "repository with these warnings is not asked about again, in this run or at the "
                                 "project's later starts" if later.get("push") else
                                 "remembered for this project: its later starts get it without a question")
                    notes[-1] += " (sandbox-ai approvals forget, the app's Remembered: Forget)"
                    if kept:
                        notes.pop()  # (said by kept_text)
                except OSError as exc:  # (a store that cannot be read: left as it is, read_store)
                    notes.append(f"not remembered for the project: {shown(exc, 500)}")
                    unkept = True
                    notes += [proof] if proof else []
                if later.get("host") and not later.get("blocked") and (
                        kind == "name" or kind == "connect" and details.get("verified") == "certificate"):
                    released_note, claim = release_remembered(name, record, question, later["host"], resolver)
                    if kept:
                        kept["how"].append(released_note)
                    else:
                        notes.append(released_note)
                    notes += [claim] if claim else []
            else:
                notes += [proof] if proof else []
                notes.append("not remembered for the project: the sandbox did not apply it ("
                             f"{shown(result.get('reason', 'no reply'), 200)})")
                unkept = not result  # (no reply: it may hold for the run all the same; a deny: nothing holds)
            if later.get("blocked") and result.get("decision") == "deny":
                # Blocked always: what the session kept for the run is taken back (r1 H2: never released again).
                keep_for_resume(record, question, {"scope": "run"}, drop=True)
        if decision == "allow" and scope == "run" and not auto and not released:
            # Kept with the session now, not first at its stop: its next resume offers it again however the run ends.
            notes += [note for note in [keep_for_resume(record, question, reply)] if note]
        elif unkept and decision == "allow" and later and not later.get("blocked") and not auto and not released:
            # An "always" that could not be remembered (a full disk, no reply in time) holds for the run: kept with
            # the session at least, never lost without a trace at the next start (r1 M4).
            notes.append(keep_for_resume(record, question, {**reply, "scope": "run"}) or
                         "kept for this session's next start only")
        LOG.info("approvals", f"{shown(name)}: question {shown(ident, 80)} answered {decision} ({scope}"
                              f"{', automatically: --ask allow' if auto else ''}): {describe(question)}"
                              + "".join(f"; {shown(note, 300)}" for note in notes))
        held = held_text(decision, scope) if not auto else ""
        said = kept_text(name, kept) if kept else \
            f"{shown(name)}: {decision} ({scope}{', automatically: --ask allow' if auto else ''}): {describe(question)}" \
            + (f"\n  {held}" if held else "")
        out(said + "".join(f"\n  {shown(note, 1000)}" for note in notes))
        return reply
    LOG.info("approvals", f"answer {decision} to {shown(ident, 80)} refused: no open question of that ID")
    raise ValueError(f"{NO_OPEN_QUESTION}{ident}; see sandbox-ai approvals list")


PIN_WAIT = 3.0  # seconds a released name or an allowed connection waits for the sandbox to open its addresses (see answer)
RELEASED_WAIT = 4.0  # seconds a release from a question waits for its connection to go on (covered: 0.5 s looks)
NO_NAME = ("the connection names no host name (only an address): only its address can be released - Allow, or "
           "Add a release… (sandbox-ai net allow RUN --allow-tcp ADDRESS:PORT)")
CLAIM_ONLY = ("{name} is only the agent's word for this connection: releasing it pins the addresses this host's resolver "
              "gives it (HTTPS, port 443); this connection, and every later one at another address, passes only where "
              "it proves the name (its certificate, or this host's resolver) - never on the claim alone")
FROM_QUESTIONS = "from-questions.json"  # the run directory's record of what was released from a question (net show)


def released_from_questions(record):
    """{value: {"question", "scope", "domain"?}} of what was released from a question in the run RECORD
    (FROM_QUESTIONS: a name, a domain and its *.DOMAIN), for net show and the app's Allowed list; {} if none."""
    try:
        found = json.loads((Path(record["directory"]) / FROM_QUESTIONS).read_text()[:1 << 20])
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return {}
    return {key: value for key, value in found.items() if isinstance(key, str) and isinstance(value, dict)} \
        if isinstance(found, dict) else {}


def note_from_question(record, values, ident, scope, domain=None):
    """VALUES (a name; a domain and *.DOMAIN) released from question IDENT, recorded in the run directory."""
    found = released_from_questions(record)
    for value in values:
        found[value] = {"question": shown(ident, 80), "scope": scope, **({"domain": domain} if domain else {})}
    with contextlib.suppress(OSError, ValueError):
        net().write_json_atomic(Path(record["directory"]) / FROM_QUESTIONS, dict(list(found.items())[-256:]))


KEPT_PROOFS = {"certificate": "verified by its certificate", "pinned": "pinned by sandbox-ai"}


def kept_how(details):
    """How a name or an address "always" kept was known (DETAILS as remembered): its proof, or why only the address."""
    if details.get("verified") in KEPT_PROOFS:
        return [KEPT_PROOFS[details["verified"]]]
    return [f"address only: {shown(details['why'], 200)}"] if details.get("why") else []


def kept_text(run, kept):
    """The one line of an "always" that kept a name or an address for the project (KEPT {"subject", "blocked",
    "how"}): what, how it was known, and how to take it back - said once (r3 M5: the button's words, what was kept
    twice and the release for the run each said it again); the log has the question with it."""
    how = f" ({'; '.join(kept['how'])})" if kept["how"] else ""
    if kept["blocked"]:
        return (f"{shown(run)}: block always: {shown(kept['subject'], 253)}, refused at every later start of this "
                f"project{how}; undo: sandbox-ai approvals forget")
    return f"{shown(run)}: allow always: {shown(kept['subject'], 253)}, remembered for this project{how}; undo: " \
           "sandbox-ai approvals forget"


def release_remembered(run, record, question, host, resolver=None):
    """The note of "Allow always" for QUESTION of RUN (its RECORD) that remembered the name HOST for the project - a
    connection question whose approved connection proved it by its certificate, or a name on an address the human
    opened: HOST is released for this run as well, as "Allow the name for this run" releases it (release_from_question:
    `net allow RUN --allow-host HOST --public-only`, the policy, the security mode and the run's canaries checked
    again), so that its other addresses pass where they prove the name instead of asking again, each on its own
    connection (the user 2026-12-20, S1: the same name asked 80+ times, every answer "Allow always"). Not released:
    said, the answer stands. A name question's name was never proven by a certificate (the address is the human's):
    said to be only the agent's word (CLAIM_ONLY). Returns (the note, the claim's warning or None)."""
    proven = question.get("kind") == "connect"  # (its approved connection proved the name: release_remembered's caller)
    try:
        release_from_question(run, record, question, "run", resolver=resolver, out=lambda line: None, waiting=False,
                              host=host, proven=proven)
    except (OSError, ValueError) as exc:
        return f"not released for this run ({shown(exc, 300)}): its other addresses are asked about", None
    return "released for this run", None if proven else CLAIM_ONLY.format(name=shown(host, 253))


def release_from_question(run, record, question, scope, domain=None, resolver=None, out=print, confirm=None,
                          wait=RELEASED_WAIT, waiting=True, host=None, proven=False):
    """Release what connection QUESTION of RUN (its RECORD) names, as `sandbox-ai net allow RUN` releases it (the
    same checks: the policy, the security mode, the run's network, a shared service's risk): DOMAIN (True: the
    claimed name's registrable domain, default_domain; else one of domain_levels) - `--allow-domain DOMAIN`, below a
    shared service `--allow-host DOMAIN --allow-shared-wildcard '*.DOMAIN'` once CONFIRM(risk) said yes; always also
    `--keep` (the project's trusted .sandbox-ai.json: approved.json takes no wildcard) -, or the claimed NAME itself
    (`--allow-host NAME --public-only`; always: approved.json, as an offered name's "always"). SCOPE run or always
    (the caps of the policy and the run's security mode as for any answer); never once - it would let this one
    connection pass on the agent's claim. WAITING (the question is open): its connection goes on once the release
    covers it (the supervisor's ApprovalBroker.covered: by address, or by name where it proves the name), looked for
    up to WAIT seconds; otherwise it stays open, said. HOST: the name to release instead of the claimed one (a name
    question's, release_remembered); PROVEN: it was proven (no "only the agent's word" note). Returns {"released":
    [...], "went_on": bool}."""
    ident = question.get("id")
    host = claimed_name(question) if host is None else host
    if host is None:
        raise ValueError(f"question {shown(ident)}: {NO_NAME}")
    what = "a domain" if domain is not None else "a name"
    if scope == "once":
        raise ValueError(f"{what} from a question is released for the run (--scope run) or always (--scope always): "
                         "once would let this one connection pass on the agent's word")
    widest = policy_scope()
    if SCOPES.index(scope) > SCOPES.index(widest):
        raise ValueError(f"the administrator's policy allows answers up to --scope {widest}")
    notes = []
    mode = record.get("mode") if isinstance(record, dict) and isinstance(record.get("mode"), dict) else {}
    cap = mode.get("approval_scope", "always")
    if cap == "once":
        raise ValueError(f"the security mode {shown(mode.get('name'), 20)} of this run approves at most once: "
                         f"{what} is released for the run at least")
    if cap in SCOPES and SCOPES.index(scope) > SCOPES.index(cap):
        scope = cap
        notes.append(f"the security mode {shown(mode.get('name'), 20)} of this run approves at most for the run")
    if canary_in_name(record, host):
        raise ValueError(f"{shown(host)} carries a canary token of the run: it is never released")
    if domain is not None:
        levels = domain_levels(host)
        chosen = default_domain(host) if domain is True else str(domain).lower().rstrip(".").removeprefix("*.")
        level = next((entry for entry in levels if entry["domain"] == chosen), None)
        if level is None:
            offered = ", ".join(entry["domain"] for entry in levels)
            raise ValueError(f"--domain {shown(chosen if chosen else domain, 253)}: not a domain {shown(host, 253)} may "
                             "be released at" + (f" ({offered})" if offered else
                                                 " (none: it lies at or below a public suffix, where anyone can "
                                                 "have a name)"))
        if level["shared"]:
            risk = runtime().shared_wildcard_risk("*." + chosen)
            if confirm is None or not confirm(risk):
                raise ValueError(f"--domain {chosen}: {risk}; release it only if you accept that (--yes, or yes on a "
                                 "terminal), or release the name alone (--name)")
            tokens = ["--allow-host", chosen, "--allow-shared-wildcard", "*." + chosen]
        else:
            tokens = ["--allow-domain", chosen]
        tokens.append("--public-only")  # the agent's domain: its apex pinned to public addresses only (r4 M3)
        if scope == "always":
            tokens.append("--keep")
        values = [chosen, "*." + chosen]
    else:
        if not policy_allows_host(host):
            raise ValueError(f"{shown(host)} lies outside the administrator's policy (allow_hosts)")
        tokens, values = ["--allow-host", host, "--public-only"], [host]
        if not proven:
            notes.append(CLAIM_ONLY.format(name=shown(host, 253)))
    said, refused = [], []
    loaded = net()
    status = loaded.main(["allow", run, *tokens], out=said.append, brief=True, prog="approvals allow",
                         err=refused.append, **({"resolver": loaded.resolve_with(resolver)} if resolver else {}))
    if status != 0:
        raise ValueError("; ".join(line.removeprefix("sandbox-ai approvals allow: ") for line in refused) or
                         "net allow refused it")
    note_from_question(record, values, ident, scope, chosen if domain is not None else None)
    if domain is not None and scope == "always" and record.get("workspace"):
        try:  # (what forget takes out of the project file again: approvals remembered lists it)
            remember_domain(record["workspace"], chosen, details={"question": ident, "kind": "connect",
                                                                  "asked": what_asked(question),
                                                                  **({"shared": True} if level["shared"] else {})})
            notes.append(f"kept for later starts in the project file: take it out again with sandbox-ai approvals "
                         f"forget {shlex_quote(str(Path(record['workspace']).resolve()))} domain:{chosen} (the app's "
                         "Remembered: Forget…)")
        except OSError as exc:
            notes.append(f"not recorded for forget: {shown(exc, 500)}")
    if domain is None and scope == "always" and record.get("workspace"):
        try:  # as an offered name "always": its later starts get --allow-host NAME (its public addresses)
            remember(record["workspace"], host=host, details={"question": ident, "kind": "connect", "verified": "name",
                                                              "asked": what_asked(question)})
            notes.append("remembered for this project: its later starts get it without a question (sandbox-ai "
                         "approvals forget, the app's Remembered: Forget)")
            # Remembered always: not kept for the run as well (net allow kept it), which `approvals forget` would
            # not take back (r1 M3).
            keep_for_resume(record, {"kind": "dns", "name": host}, {"scope": "run"}, drop=True)
        except OSError as exc:
            notes.append(f"not remembered for the project: {shown(exc, 500)}")
    went_on = False
    if waiting:
        done = Path(record["directory"]) / "approvals" / f"{ident}.done"
        result = wait_done(done, wait) if wait > 0 else {}
        if not result and domain is not None and name_offer(question) is not None:
            # The question offers the name (it can be proven on this connection): answered with it as Allow the name
            # once is - the waiting connection goes on and must prove the name (its certificate).
            with contextlib.suppress(ValueError):
                answer(ident, "allow", "once", runs={run: record}, resolver=resolver, out=lambda line: None,
                       name=True)
                result = wait_done(done, 2.0)
        went_on = result.get("decision") == "allow"
        if went_on and result.get("late"):
            notes.append("the question is closed (" + shown(result.get("reason", "released"), 300) + "): nobody "
                         "waited for it, the request's next try passes by the release")
        elif went_on:
            notes.append("its connection went on (" + shown(result.get("reason", "released"), 300) + ")")
        else:
            notes.append("the question stays open: this connection did not prove the name now - allow its address "
                         "too if you mean it")
    released = (f"{chosen} and every name below it" if domain is not None else
                f"{host} at every address that proves to be it")
    LOG.info("approvals", f"{shown(run)}: from question {shown(ident, 80)}: released {released} ({scope}): "
                          + "; ".join(shown(line, 300) for line in [*said, *notes]))
    out(f"{shown(run)}: released {shown(released, 300)} ({'Allow for this run' if scope == 'run' else 'Allow always'}): "
        f"{describe(question)}" + "".join(f"\n  {shown(line, 1000)}" for line in [*said, *notes]))
    return {"released": values, "went_on": went_on, "scope": scope}


def release_mirrors(run, record, question, out=print, wait=RELEASED_WAIT, waiting=True):
    """Every package mirror (bench.MIRRORS: Debian's, PyPI, npm, crates.io) for the rest of RUN (its RECORD), as
    `sandbox-ai net allow RUN --allow-host HOST ... --public-only` opens them (the same checks: the policy, the
    security mode, the run's network), from QUESTION about one of them in a run with a workbench (mirrors_offer):
    one step instead of a question per mirror while the agent installs. Never always (a workbench's packages are the
    run's: --keep in the project file is yours to write). The question goes on once the release covers it. Returns
    {"released": [HOST], "went_on": bool, "scope": "run"}."""
    ident = question.get("id")
    offer = mirrors_offer(question, record)
    if offer is None:
        raise ValueError(f"question {shown(ident)} is about no package mirror of a run with a workbench (--service "
                         "bench): allow it as it is")
    mode = record.get("mode") if isinstance(record, dict) and isinstance(record.get("mode"), dict) else {}
    if mode.get("approval_scope") == "once" or policy_scope() == "once":
        raise ValueError("the package mirrors are allowed for the run, and this run approves at most once (its security "
                         "mode or the administrator's policy): allow each question once")
    hosts = [host for host in offer["hosts"] if policy_allows_host(host)]
    if not hosts:
        raise ValueError("the administrator's policy allows none of the package mirrors (allow_hosts)")
    tokens = [word for host in hosts for word in ("--allow-host", host)] + ["--public-only"]
    said, refused = [], []
    status = net().main(["allow", run, *tokens], out=said.append, brief=True, prog="approvals allow",
                        err=refused.append)
    if status != 0:
        raise ValueError("; ".join(line.removeprefix("sandbox-ai approvals allow: ") for line in refused) or
                         "net allow refused it")
    note_from_question(record, hosts, ident, "run", None)
    went_on, notes = False, []
    if waiting:
        result = wait_done(Path(record["directory"]) / "approvals" / f"{ident}.done", wait) if wait > 0 else {}
        went_on = result.get("decision") == "allow"
        if not went_on:
            with contextlib.suppress(ValueError):  # (a lookup or a connection the release does not close by itself)
                answer(ident, "allow", "run", runs={run: record}, out=lambda line: None)
                went_on = wait_done(Path(record["directory"]) / "approvals" / f"{ident}.done", 2.0).get(
                    "decision") == "allow"
        notes.append("its connection went on" if went_on else "the question stays open")
    LOG.info("approvals", f"{shown(run)}: from question {shown(ident, 80)}: the package mirrors for the run: "
                          + ", ".join(hosts))
    out(f"{shown(run)}: the package mirrors are allowed for this run ({shown(offer['sets'], 400)}): "
        f"{describe(question)}" + "".join(f"\n  {shown(line, 1000)}" for line in [*said, *notes]))
    return {"released": hosts, "went_on": went_on, "scope": "run"}


def release_address(run, record, question, scope, out=print, wait=RELEASED_WAIT, waiting=True):
    """Open EVERY port of the address of connection QUESTION of RUN (its RECORD), as `sandbox-ai net allow RUN
    --allow-net ADDRESS` opens it (the same checks: the policy, the security mode, the run's network); always also
    --keep (the project's trusted .sandbox-ai.json). A port scan's question names the ports that wait now ("1024 ports
    of this address wait"): its answer covered those alone, and each next batch of the scan asked again (user
    2026-12-21: the same address ~10 times, ~480 IP:PORT allowed one by one). SCOPE run or always, never once. The
    question goes on once the release covers it (ApprovalBroker.covered: by its address). Returns {"released":
    [ADDRESS], "went_on": bool, "scope"}."""
    ident = question.get("id")
    if question.get("kind") != "connect":
        raise ValueError(f"--address answers a connection question; {shown(ident)} is a "
                         f"{shown(question.get('kind'), 20)} question")
    try:
        ip = ipaddress.ip_address(str(question.get("address", "")).strip("[]"))
    except ValueError:
        raise ValueError(f"question {shown(ident)} names no address") from None
    if scope == "once":
        raise ValueError("every port of an address is allowed for the run (--scope run) or always (--scope always): "
                         "once is this one connection (Allow once)")
    if question.get("this_host") is True or ip.is_loopback:
        raise ValueError(f"{ip} is this computer: its ports are allowed one by one (--allow-host-port PORT)")
    widest = policy_scope()
    if SCOPES.index(scope) > SCOPES.index(widest):
        raise ValueError(f"the administrator's policy allows answers up to --scope {widest}")
    notes = []
    mode = record.get("mode") if isinstance(record, dict) and isinstance(record.get("mode"), dict) else {}
    cap = mode.get("approval_scope", "always")
    if cap == "once":
        raise ValueError(f"the security mode {shown(mode.get('name'), 20)} of this run approves at most once: every "
                         "port of an address is allowed for the run at least")
    if cap in SCOPES and SCOPES.index(scope) > SCOPES.index(cap):
        scope = cap
        notes.append(f"the security mode {shown(mode.get('name'), 20)} of this run approves at most for the run")
    tokens = ["--allow-net", str(ip), *(["--keep"] if scope == "always" else [])]
    said, refused = [], []
    status = net().main(["allow", run, *tokens], out=said.append, brief=True, prog="approvals allow",
                        err=refused.append)
    if status != 0:
        raise ValueError("; ".join(line.removeprefix("sandbox-ai approvals allow: ") for line in refused) or
                         "net allow refused it")
    went_on = False
    if waiting:
        result = wait_done(Path(record["directory"]) / "approvals" / f"{ident}.done", wait) if wait > 0 else {}
        went_on = result.get("decision") == "allow"
        if went_on:
            notes.append("the question is closed (" + shown(result.get("reason", "released"), 300) + ")")
    LOG.info("approvals", f"{shown(run)}: from question {shown(ident, 80)}: every port of {ip} ({scope}): "
                          + "; ".join(shown(line, 300) for line in [*said, *notes]))
    out(f"{shown(run)}: released {ip}, every port ({'Allow for this run' if scope == 'run' else 'Allow always'}): "
        f"{describe(question)}" + "".join(f"\n  {shown(line, 1000)}" for line in [*said, *notes]))
    return {"released": [str(ip)], "went_on": went_on, "scope": scope}


def shlex_quote(text):
    import shlex
    return shlex.quote(text)


def what_asked(question):
    """What a remembered entry says it was asked as (approvals remembered)."""
    return what({**question, "remembers": None})[:300]


def answered_reason(reply):
    """The reason an answer REPLY (an .answer file's content) is recorded with: "answered" for a human's, AUTO_REASON
    (AUTO_REFUSED and why) for one --ask allow gave, RELEASED_REASON (RELEASED_REFUSED) for one the host gave for
    what the start released."""
    if isinstance(reply, dict) and reply.get("by") == RELEASED_BY:
        what = shown(str(reply.get("released") or "?"), 260)
        return (RELEASED_REASON if reply.get("decision") == "allow" else RELEASED_REFUSED).format(what=what)
    if not isinstance(reply, dict) or reply.get("by") != AUTO_BY:
        return "answered"
    if reply.get("decision") == "allow":
        return AUTO_REASON
    return AUTO_REFUSED + (f" ({shown(reply['why'], 300)})" if reply.get("why") else "")


def auto_skipped(question):
    """--ask allow leaves QUESTION to the human: a canary's alarm, a download of a known malicious package version,
    and a request the secret guard holds (a secret on its way out: nobody allowed that beforehand)."""
    return question.get("kind") in AUTO_SKIPPED or malicious_package(question) or secret_of(question) is not None


def auto_scope(question, record):
    """The scope an automatic "allow" of QUESTION has: the run, or narrower where the administrator's policy or the
    run's security mode caps answers (widest_answer); None where no answer may allow it (a lookup in a run that
    approves only once)."""
    widest = widest_answer(question, record, policy_scope())
    return None if widest is None else min(("run", widest), key=SCOPES.index)


def auto_answer(question, record, answer_with=None, out=None):
    """--ask allow: answer QUESTION of the run RECORD (its run.json with "directory") "allow" at once, for the run
    (auto_scope; never "always": nothing is remembered for later starts), applied and recorded as a human's answer
    is (answer(): a name is resolved and pinned, a URL opened), with AUTO_REASON. Not answered (None): a canary's
    alarm (AUTO_SKIPPED) and a browser request whose URL carries a canary token of the run: they stay with the
    human - the latter but in Pentest Mode (pentest_on: opened, reported in the log). Refused for the run at once, with why (AUTO_REFUSED): what no answer may allow (a lookup in a run that
    approves only once, a name with a canary token, outside the administrator's policy or without a public
    address - the last two not in the mode open or Pentest Mode: open_run)."""
    answer_with = answer_with or answer
    kind, ident = question.get("kind"), question.get("id")
    runs = {record.get("run", "run"): record}
    if auto_skipped(question):
        return None
    if kind == "browser" and canary_in_name(record, question.get("url", "")):
        if not pentest_on(record):
            return None
        # (Pentest Mode: "everything passes" - the page is opened without the question, and that is reported; the user
        # 2026-12-30, review P2-F)
        LOG.warning("approvals", f"Pentest Mode opened a page whose URL carries a canary token of the run "
                                 f"{shown(record.get('run', ''), 80)}: {shown(question.get('url', ''), 300)}")
    try:
        scope = auto_scope(question, record)
        if scope is None:
            raise ValueError(DNS_ONCE)
        if kind == "dns" and isinstance(question.get("name"), str) and not policy_allows_host(question["name"]):
            raise ValueError(f"{shown(question['name'])} lies outside the administrator's policy (allow_hosts)")
        return answer_with(ident, "allow", scope, runs=runs, out=out or (lambda line: None), auto=True)
    except (OSError, ValueError) as exc:
        LOG.info("approvals", f"--ask allow could not allow {shown(kind, 20)} question {shown(ident, 80)}: denied", exc)
        try:
            answer_with(ident, "deny", "run", runs=runs, out=lambda line: None, auto=str(exc) or "refused")
        except (OSError, ValueError) as denied:
            LOG.warning("approvals", f"the automatic deny of {shown(ident, 80)} could not be written either", denied)
        return {"decision": "deny", "reason": f"{AUTO_REFUSED} ({shown(str(exc), 300)})"}


VERIFY_WAIT = 30  # seconds: an "always" for a name waits for the sandbox's certificate check (15 s at most)
GROUP_PORTS = 1024  # ports one question of the SYN gate covers at most (runtime.SYN_GROUP_PORTS)


def group_destinations(question):
    """["ADDRESS:PORT", ...] a connection QUESTION covers: its own destination first, then the other ports of the SYN
    gate's question for an address ("ports": what waited there when it was asked; an answer covers them all). [] for
    one that names no address and port."""
    address, port = question.get("address"), question.get("port")
    ports = question.get("ports") if isinstance(question.get("ports"), list) else [port]
    try:
        ip = ipaddress.ip_address(str(address))
    except ValueError:
        return []
    if not isinstance(port, int) or isinstance(port, bool) or port not in ports or len(ports) > GROUP_PORTS or any(
            not isinstance(each, int) or isinstance(each, bool) or not 0 < each < 65536 for each in ports):
        return []
    return [f"[{ip}]:{each}" if ip.version == 6 else f"{ip}:{each}"
            for each in [port, *sorted(set(ports) - {port})]]


def proven(question, result, later, details):
    """(what to remember, its details, a note) for "Allow always" on connection QUESTION: the name when the
    sandbox's answer (RESULT, its .done) says it proved the name the question offered, by a certificate or its
    own pin, and the administrator's policy allows the name; else the address LATER, with why."""
    offered = question.get("remembers") if isinstance(question.get("remembers"), dict) else {}
    remember = result.get("remember") if isinstance(result.get("remember"), dict) else {}
    name = remember.get("host")
    proved = remember.get("verified") in ("certificate", "pinned")
    details = {**details, "destination": later["tcp"]}
    if proved and isinstance(name, str) and HOST.fullmatch(name) and name == offered.get("host"):
        if not policy_allows_host(name):
            return later, {**details, "why": "the administrator's policy does not list the name"}, \
                f"remembered as the address: {name} is not among the hosts the administrator's policy allows"
        return {"host": name}, {**details, "verified": remember["verified"]}, \
            f"remembered as the name {name} ({'verified by its certificate' if remember['verified'] == 'certificate' else 'pinned by sandbox-ai'}): later starts resolve it"
    why = remember.get("why") or offered.get("why") or "the name could not be verified"
    return later, {**details, "why": why}, f"remembered as the address {later['tcp']}: {why}"


def launcher_module():
    spec = importlib.util.spec_from_file_location("agent_sandbox_for_approvals", HERE / "agent_sandbox.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def policy_allows_host(name):
    """NAME lies inside the administrator's ceiling (allow_hosts, when allow_within is set), or there is none."""
    launcher = launcher_module()
    policy = launcher.load_policy()
    return launcher.within_ceiling(argparse.Namespace(policy={key: policy[key] for key in ("allow_within", "allow_hosts")
                                                              if key in policy}), host=name)


_oauth_relay = None


def oauth_relay():
    """oauth_relay.py (a login's callback relayed once into the sandbox that asked), loaded once; it finds questions
    and runs through this module."""
    global _oauth_relay
    if _oauth_relay is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_oauth_relay_for_approvals", HERE / "oauth_relay.py")
        with LOADING:
            if _oauth_relay is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                loaded.APPROVALS = argparse.Namespace(answered_question=lambda *a, **k: answered_question(*a, **k),
                                                      net=lambda: net())
                _oauth_relay = loaded
    return _oauth_relay


def open_browser(url):
    """Open URL in the host's browser, never through a shell."""
    # macOS: open(1) (on Debian "open" is openvt: only on a Mac, and only its own).
    programs = ("/usr/bin/open",) if sys.platform == "darwin" else ("xdg-open", "sensible-browser")
    for program in programs:
        if shutil.which(program):
            subprocess.Popen([program, url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
            return
    raise ValueError("no program to open a browser (xdg-open)")


QUESTION_ACTIONS = (("once", "allow", "once", "Allow once"), ("always", "allow", "always", "Allow always"),
                    ("deny", "deny", "run", "Deny for this run"), ("never", "deny", "always", "Block always"))
BROWSER_ACTIONS = (("open", "allow", "once", "Open"), ("ignore", "deny", "once", "Ignore"))
_actions_supported = None


def notify_actions():
    """notify-send can show buttons and report the one clicked (libnotify 0.7.9 and later)."""
    global _actions_supported
    if _actions_supported is None:
        try:
            text = subprocess.run(["notify-send", "--help"], capture_output=True, text=True, timeout=5,
                                  stdin=subprocess.DEVNULL).stdout if shutil.which("notify-send") else ""
        except (OSError, subprocess.SubprocessError):
            text = ""
        _actions_supported = "--action" in text and "--wait" in text
    return _actions_supported


def name_first(question):
    """The main answer to the connection QUESTION is its NAME (Allow the name for this run, every address that proves
    to be it): it offers the name, and the run asked about that name before (again_of: its 2nd question or a later
    one) at a port a name opens."""
    again = again_of(question)
    return bool(again and name_offer(question) and not again.get("address_only") and not again.get("released") and
                (again["count"] >= 2 or again.get("addresses", 1) >= 2 or again.get("here", 1) >= 2))


QUESTION_NAMES = {("allow", "once"): "once", ("allow", "run"): "run", ("allow", "always"): "always",
                  ("deny", "run"): "deny", ("deny", "always"): "never"}


def notification_closer(ident):
    """Close the desktop notification IDENT (its id, notify-send --print-id): the freedesktop CloseNotification. Never
    raises."""
    for command in (["gdbus", "call", "--session", "--dest", "org.freedesktop.Notifications", "--object-path",
                     "/org/freedesktop/Notifications", "--method", "org.freedesktop.Notifications.CloseNotification",
                     str(ident)],
                    ["busctl", "--user", "call", "org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                     "org.freedesktop.Notifications", "CloseNotification", "u", str(ident)]):
        if not shutil.which(command[0]):
            continue
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            if subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=5, check=False).returncode == 0:
                return


OPEN_NOTIFICATIONS = {}  # id: closer - the question notifications shown now (closed when this process ends)
NOTIFICATION_LOOK = 0.5  # seconds between two looks whether a shown question was answered elsewhere


def close_open_notifications():
    """At the end of the launcher: no question notification stays on the desktop with buttons nobody listens to."""
    for ident, closer in list(OPEN_NOTIFICATIONS.items()):
        OPEN_NOTIFICATIONS.pop(ident, None)
        closer(ident)


atexit.register(close_open_notifications)


def wait_for_click(command, settled, seconds, popen=None, closer=None, look=NOTIFICATION_LOOK, clock=time.monotonic):
    """Show the notification COMMAND (notify-send --wait) and return the action clicked, or None. It is closed - never
    left on the desktop with dead buttons (review 2026-12-21 r3 H1, "the white boxes") - when SETTLED() says the
    question was answered elsewhere (the app, the web, the CLI) or the app or the web interface watches now, and
    after SECONDS (None: no deadline, a browser question). Its id comes from --print-id (libnotify 0.7.9 and later; an
    older notify-send without it: expired by the daemon, urgency normal)."""
    import queue
    closer = closer or notification_closer
    try:
        process = (popen or subprocess.Popen)([*command[:1], "--print-id", *command[1:]], stdin=subprocess.DEVNULL,
                                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    except OSError:
        return None
    lines = queue.Queue()

    def read():
        with contextlib.suppress(OSError, ValueError):
            for line in process.stdout:
                lines.put(line.strip())
        lines.put(None)
    threading.Thread(target=read, daemon=True).start()
    shown_id, deadline, ended = None, None if seconds is None else clock() + seconds + 5, False
    try:
        while True:
            try:
                line = lines.get(timeout=look)
            except queue.Empty:
                line = ""
            if line is None:
                ended = True
                return None
            if line and shown_id is None and line.isdigit():
                shown_id = line
                OPEN_NOTIFICATIONS[shown_id] = closer
                continue
            if line:
                ended = True
                return line  # the action clicked
            if settled() or (deadline is not None and clock() >= deadline):
                return None
    finally:
        if shown_id is not None:
            OPEN_NOTIFICATIONS.pop(shown_id, None)
            if not ended:
                closer(shown_id)
        if process.poll() is None:
            with contextlib.suppress(OSError):
                process.terminate()
            with contextlib.suppress(OSError, subprocess.SubprocessError):
                process.wait(timeout=2)


def desktop_question(title, text, ident, actions=QUESTION_ACTIONS, answer_with=None, seconds=60, runner=None,
                     question=None, record=None, folder=None, popen=None, closer=None):
    """A notification with buttons; the button clicked answers question IDENT as `sandbox-ai approvals` would.
    With QUESTION (and its run's RECORD) the buttons are its choices: Allow once, Allow for this run, Allow always,
    Deny for this run, Block always, those not possible named with why in the text; without, ACTIONS, "Allow always" left out
    when the administrator's policy caps the scope. A question or a browser request is not shown while the desktop
    app or the web interface watches the questions (watched): they ask, one prompt per question (a canary's alarm
    is shown all the same). Runs until clicked or expired (one thread per question); FOLDER (the run's approvals
    folder): closed at once when the question is answered elsewhere, or once the app or the web interface watches
    (r3 H1). SECONDS None: no deadline (a browser question waits until it is answered)."""
    import html
    alarm = actions not in (QUESTION_ACTIONS, BROWSER_ACTIONS)  # a canary's buttons: an alarm
    if not shows(alarm=alarm):
        return None
    notes = []
    if question is not None and actions is QUESTION_ACTIONS:
        offered = []
        # A call whose arguments this notification cannot show whole is allowed only where they are seen whole.
        unseen = not arguments_whole(question)
        if unseen:
            notes.append(f"Allow: its arguments are longer than a notification shows - read them in full first, on "
                         f"the app's Approvals page or with: sandbox-ai approvals show {shown(ident, 40)}")
        found = choices(question, record)
        if question.get("kind") in ("connect", "dns") and any(
                c["decision"] == "allow" and c["scope"] == "run" and c["enabled"] and not c.get("name") for c in found):
            # The main answer first (as the app and the web interface): Allow for this run on a connection or a
            # lookup - a daemon that shows few buttons shows it. Its body has no default action: a click there
            # answers nothing.
            found.sort(key=lambda c: not (c["decision"] == "allow" and c["scope"] == "run" and not c.get("name")))
        if name_first(question) and any(c["decision"] == "allow" and c["scope"] == "run" and c["enabled"] and
                                        c.get("name") for c in found):
            # The second question for the name, or a later one: its name is the main answer (one answer for every
            # address that proves to be it); this address alone stays offered beside it.
            found.sort(key=lambda c: not (c["decision"] == "allow" and c["scope"] == "run" and c.get("name")))
        for choice in found:
            if unseen and choice["decision"] == "allow":
                continue
            if choice.get("name") and choice["scope"] == "once":
                continue  # (a notification has room for few buttons: the name for the run and always)
            if choice["enabled"]:
                offered.append(("name-every" if choice.get("every_address") else
                                ("name-" + choice["scope"]) if choice.get("name") else
                                QUESTION_NAMES[choice["decision"], choice["scope"]], choice["decision"],
                                choice["scope"], choice["label"]))
            elif choice["why"] and not choice.get("name"):
                notes.append(f"{choice['label']}: {choice['why']}")
    elif not any(scope == "always" for _, decision, scope, _ in actions if decision == "allow") or \
            policy_scope() == "always":
        offered = actions
    else:
        offered = [action for action in actions if not (action[1] == "allow" and action[2] == "always")]
    text = text[:1000] + "".join(f"\n{note[:300]}" for note in notes)
    text = html.escape("".join(c if c == "\n" or c.isprintable() else "?" for c in text), quote=False)
    # Critical only for an alarm: a daemon keeps a critical notification until it is closed (GNOME, KDE, dunst, mako
    # ignore its expiry), a question's box must go when it is answered or expires (r3 H1, L5).
    command = ["notify-send", "--app-name=sandbox-ai", f"--urgency={'critical' if alarm else 'normal'}", "--wait",
               f"--expire-time={0 if seconds is None else seconds * 1000}",
               *[f"--action={name}={label}" for name, _, _, label in offered], title, text]
    if runner is not None:  # (a runner of tests: the click it returns)
        try:
            chosen = runner(command, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            timeout=(seconds or 3600) + 5).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return None
    else:
        def settled():
            if folder is not None and (not (Path(folder) / f"{ident}.json").exists() or any(
                    (Path(folder) / f"{ident}{suffix}").exists() for suffix in (".done", ".answer"))):
                return True
            return not alarm and watched()
        chosen = wait_for_click(command, settled, seconds, popen=popen, closer=closer)
        if chosen is None:
            return None
    for name, decision, scope, _ in offered:
        if chosen == name:
            said = []
            try:
                (answer_with or answer)(ident, decision, scope, out=said.append,
                                        **({"name": True} if name.startswith("name-") else {}),
                                        **({"every_address": True} if name == "name-every" else {}))
            except (ValueError, OSError) as exc:
                # (a lookup that failed for now: the question stays open, its text says to try again)
                LOG.info("approvals", f"the answer {decision} to {shown(ident, 80)} from the notification was refused",
                         exc)
                with contextlib.suppress(OSError, ValueError):
                    desktop_notification(f"Not answered: {title}", shown(str(exc), 600), urgency="normal")
                return name
            closed = closed_note("\n".join(said)) if decision == "allow" else None
            if closed:  # the name does not exist: the question is closed, said in one line
                with contextlib.suppress(OSError, ValueError):
                    desktop_notification(title, f"Closed, not allowed: {shown(closed, 600)}", urgency="normal")
            return name
    return None


# Names answered by themselves below one wildcard in one run: more go to the human as any lookup does (the agent
# chooses the names: without a cap it could grow the pins, the firewall sets and the host's lookups without end).
WILDCARD_NAMES = 256
CANARY_CONFIG = "canary.json"  # in the run's control directory: the canaries' name forms (canary.py, runtime.py)


def canary_in_name(record, name):
    """NAME carries a canary token of the run (its control directory's canary.json, as the DNS stub matches: in
    the name or across its labels), or the list cannot be read (then every name counts as carrying one)."""
    return carries_canary(canary_names(record), name)


def canary_names(record):
    """The forms canary_in_name looks for in a name, from the run RECORD's canary.json (read once for many names: the
    Blocked list's); None when the list cannot be read."""
    try:
        config = json.loads((Path(record["directory"]) / CANARY_CONFIG).read_text())
    except FileNotFoundError:
        return set()
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None
    forms = config.get("names") if isinstance(config, dict) else None
    if not isinstance(forms, list):
        return None
    return {entry[0].lower() for entry in forms
            if isinstance(entry, (list, tuple)) and entry and isinstance(entry[0], str) and len(entry[0]) >= 8}


def carries_canary(needles, name):
    """NAME holds one of NEEDLES (canary_names; None: every name counts as carrying one)."""
    if needles is None:
        return True
    name = str(name).lower().rstrip(".")
    return any(needle in name or needle in name.replace(".", "") for needle in needles)


@contextlib.contextmanager
def wildcard_lock(record):
    """The run's lock for names opened below its wildcards: counting them and opening one more is one step (two
    answers at once must not both pass the cap). Held around answer(), which takes the names lock (net.hosts_lock)
    inside it, never the other way round."""
    fd = os.open(Path(record["directory"]) / "wildcard-names.lock",
                 os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def under_wildcard(question, record):
    """The *.DOMAIN of the run (--allow-host at the start or `sandbox-ai net allow`) that QUESTION's name lies
    below, or None: only lookups (kind dns) of a proper host name without a canary token of the run, and only while
    fewer than WILDCARD_NAMES names below it were opened in this run."""
    name = question.get("name") if question.get("kind") == "dns" else None
    if not isinstance(name, str) or not HOST.fullmatch(name):
        return None
    if question.get("canary") or canary_in_name(record, name):
        return None  # never looked up on the host by itself: the token would leave through its DNS
    if name.lower() in pending_names(record):
        return name.lower()  # released at the start, not resolved then: looked up now, by itself
    for wildcard in net().run_wildcards(record):
        if name.endswith(wildcard[1:]):
            try:
                opened = [host for host in net().remembered(record) if str(host).endswith(wildcard[1:])]
            except (OSError, ValueError, KeyError):
                return None  # not countable: asked of the human, never answered without a limit
            return wildcard if len(opened) < WILDCARD_NAMES else None
    return None


def pending_names(record):
    """The names released at the start of the run RECORD that did not resolve then (run.json "pending_hosts"): a
    lookup of one is answered on the host by itself (answer_wildcard), as one below a wildcard."""
    found = record.get("pending_hosts") if isinstance(record, dict) else None
    return {str(name).lower() for name in found or [] if isinstance(name, str) and HOST.fullmatch(name)}


def answer_wildcard(question, record, wildcard, answer_with=None, out=None, ask_human=None):
    """Answer the lookup QUESTION below WILDCARD on the host, at once: allowed for the run when the name lies inside
    the administrator's ceiling and resolves to public addresses (answer() resolves, pins and checks them); denied
    for the run otherwise, so the held lookup does not wait for nobody."""
    answer_with = answer_with or answer
    runs = {record.get("run", "run"): record}
    ident, name = question.get("id"), question.get("name")
    refused = []  # by the policy: for the run, whatever the name
    try:
        with wildcard_lock(record):
            # Counted again under the lock, and the name opened before it is let go: the cap holds for answers
            # that arrive together. Past it (or a canary token found now), the human is asked, as for any lookup.
            if under_wildcard(question, record) != wildcard:
                if ask_human is None:
                    phone("questions", *phone_words(question), run=run_name(record))
                (ask_human or desktop_notification)(
                    "sandbox-ai asks", f"{describe(question)}\nsandbox-ai approvals allow {shown(ident)}")
                return None
            if not policy_allows_host(name):
                refused.append(True)
                raise ValueError(f"{shown(name)} lies outside the administrator's policy (allow_hosts)")
            return answer_with(ident, "allow", "run", runs=runs, out=out or (lambda line: None), released=wildcard)
    except (OSError, ValueError) as exc:
        # A released name of the start that still does not resolve: refused this once - its next lookup asks again
        # (a resolver back after an outage); one below a wildcard: for the run.
        pending = not str(wildcard).startswith("*.") and not refused
        LOG.info("approvals", f"{shown(name)}: " + ("released at the start, still not resolved: refused this once"
                                                    if pending else f"below {wildcard}, refused for the run"), exc)
        with contextlib.suppress(OSError, ValueError):
            answer_with(ident, "deny", "once" if pending else "run", runs=runs, out=lambda line: None,
                        released=wildcard)
        return {"decision": "deny", "reason": f"{wildcard}: {exc}"}


def lookups(directory, seen, answer_with=None):
    """Answer the run's lookups for the resolver proof (ID.lookup in DIRECTORY, written by runtime.HostLookups: an
    address passes by name where the proxy does not open the connection when this host's resolver gives the name that
    address now): each one once, in a thread of its own (answer_lookup). SEEN: what was answered already."""
    try:
        found = sorted(Path(directory).glob("*.lookup"))
    except OSError:
        return
    seen &= {path.name for path in found}  # (the supervisor removes each once it has its answer)
    record = None
    for path in found:
        if path.name in seen or not ID.fullmatch(path.stem):
            continue
        seen.add(path.name)
        record = record or {**run_record(directory), "directory": str(Path(directory).parent)}
        threading.Thread(target=answer_with or answer_lookup, args=(path, record), daemon=True).start()


def answer_lookup(path, record, resolver=None):
    """The lookup PATH (ID.lookup: {"id", "name"}) answered with ID.resolved: {"name", "addresses"} as this host's
    resolver gives them now - through the run's VPN where it has one (name_lookup) -, [] for a name that has none or
    cannot be looked up now. Never a name with a canary token of the run (it would leave through this host's DNS), nor
    anything but a plain host name. Nobody is asked or told: it proves, it opens nothing itself."""
    try:
        request = json.loads(Path(path).read_text()[:4096])
        name = request.get("name") if isinstance(request, dict) else None
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(name, str) or not HOST.fullmatch(name) or canary_in_name(record, name):
        addresses = []
    else:
        try:
            addresses = [a.split("%")[0] for a in name_lookup(name, record, resolver)][:64]
        except ValueError:  # (NoSuchName too)
            addresses = []
    answer_path = Path(path).with_suffix(".resolved")
    with contextlib.suppress(OSError):
        temporary = answer_path.with_name(f".{answer_path.name}.{os.getpid()}-{threading.get_ident()}")
        temporary.write_text(json.dumps({"name": name, "addresses": addresses}))
        os.replace(temporary, answer_path)
    return addresses


def settled(directory, asking, asker):
    """The questions of ASKING ({file name: description}) the sandbox has decided meanwhile (ID.done), each in
    launcher.log once: those nobody answered in time (refused), an allow that could not be applied (refused) - the
    answers themselves are logged where they were given (answer_with) - and those gone without a decision."""
    for name, described in list(asking.items()):
        path = Path(directory) / name
        done = path.with_suffix(".done")
        try:
            result = json.loads(done.read_text())
        except FileNotFoundError:
            if not path.exists():
                del asking[name]
                LOG.debug("approvals", f"{asker or 'a sandbox'}: question {path.stem} is gone without a decision "
                                       f"(its run ended?): {described}")
            continue
        except (OSError, ValueError, RecursionError) as exc:
            del asking[name]
            LOG.debug("approvals", f"{asker or 'a sandbox'}: the decision of question {path.stem} could not be read",
                      exc)
            continue
        del asking[name]
        result = result if isinstance(result, dict) else {}
        reason = str(result.get("reason") or "")
        if reason.startswith("no answer"):
            LOG.info("approvals", f"{asker or 'a sandbox'}: question {path.stem} refused: {reason} (nobody answered): "
                                  f"{described}")
        elif reason.startswith("could not be applied"):
            LOG.warning("approvals", f"{asker or 'a sandbox'}: question {path.stem} was allowed, but refused: {reason}"
                                     f": {described}")
        else:
            LOG.debug("approvals", f"{asker or 'a sandbox'}: question {path.stem} decided: {result.get('decision')} "
                                   f"({result.get('scope')}): {described}")


FOLDER_QUIET_NS = 50_000_000  # a folder changed less than this long before a look may still change within the same tick of the clock
LIVE_FILE = "mode-live.json"  # the run's directory (mode_cmd.LIVE_FILE), which the agent cannot see: what the host set live


def live_ask(approvals_dir):
    """(stamp, allow) of the run's mode-live.json beside APPROVALS_DIR: "ask": "allow" there - Pentest Mode
    (`sandbox-ai pentest RUN`, pentest_mode.py) - answers every question at once as --ask allow does, while it runs.
    Only the host writes it (the run's directory, out of the sandbox's sight): nothing in the sandbox can set it."""
    path = Path(approvals_dir).parent / LIVE_FILE
    try:
        stamp = path.stat().st_mtime_ns
        data = json.loads(path.read_text()[:1 << 17])
    except (OSError, ValueError, RecursionError):
        return None, False
    return stamp, isinstance(data, dict) and data.get("ask") == "allow"


LOOKUPS_LOOKED_AGAIN = 4096  # lookups asked of the human that a change of the run's wildcards looks at again


def wildcards_stamp(directory):
    """What tells a change of the wildcards added to the run of the questions folder DIRECTORY (its wildcards.json,
    net.wildcards_file): None while there is none."""
    try:
        info = os.stat(Path(directory).parent / "wildcards.json")
    except OSError:
        return None
    return info.st_ino, info.st_size, info.st_mtime_ns


def again_below_wildcards(directory, asked, wildcards, extra=None):
    """The lookups of ASKED ({file name: question}, asked of the human) that a wildcard of the run covers now, each
    answered by WILDCARDS (answer_wildcard) as a new one below it is; one answered meanwhile (its .done), or gone, is
    forgotten. EXTRA(question, record): the keywords for WILDCARDS (--ask allow's ask_human)."""
    record = None
    for name, question in list(asked.items()):
        path = Path(directory) / name
        if path.with_suffix(".done").exists() or not path.exists():
            del asked[name]
            continue
        record = record or {**run_record(directory), "directory": str(Path(directory).parent)}
        wildcard = under_wildcard(question, record)
        if wildcard is None:
            continue
        del asked[name]
        threading.Thread(target=wildcards, args=(question, record, wildcard),
                         kwargs=extra(question, record) if extra else {}, daemon=True).start()


def watch(directory, stop, notify=None, interval=1.0, burst=3, buttons=None, wildcards=answer_wildcard, auto=False,
          autos=None):
    """Notify (notify-send) about every new question in DIRECTORY until STOP is set (the launcher runs this
    while its sandbox runs: the agent's terminal is busy with the agent). More than BURST new questions at
    once give one notification; browser requests are announced by serve_browser. AUTO (--ask allow, from the
    launcher's own options: nothing in the sandbox can set it): every question is answered by AUTOS (auto_answer)
    instead, and nobody is notified; a canary's alarm is left to the human (it notifies itself). Questions seen
    while the desktop app or the web interface watches (watched) get no notification here: their prompt is the
    one."""
    autos = autos or auto_answer
    if buttons is None and notify is None and notify_actions():
        buttons = desktop_question  # buttons in the notification answer it
    notify = notify or desktop_notification
    seen, looked = set(), set()
    asking = {}  # question file: its description, until the sandbox has decided it (its .done) - then how, logged
    asker = origin(run_record(directory))
    title = f"sandbox-ai asks: {asker}" if asker else "sandbox-ai asks"
    last = None  # (the folder's stamp, when the look that found it began) of a look that left nothing to do again
    started_auto, live_stamp = auto, None
    # The lookups asked of the human (file name: question), looked at again when the run's wildcards change: one the
    # agent made before `net allow --allow-domain` (or a question's --domain) released its domain is answered then, as
    # a new one below it is - its file was seen already, and each try of the agent only opened it again (Mac, r3 F1).
    lookups_asked, wild_stamp = {}, wildcards_stamp(directory)
    while not stop.wait(interval):
        stamp_wild = wildcards_stamp(directory)
        if stamp_wild != wild_stamp:
            wild_stamp = stamp_wild
            again_below_wildcards(directory, lookups_asked, wildcards,
                                  (lambda q, r: {"ask_human": lambda title, text: autos(q, r)}) if auto else None)
        # Pentest Mode (live_ask): every question answered at once from now on, those waiting too (looked at again)
        stamp_live, live = live_ask(directory) if not started_auto else (None, True)
        if stamp_live != live_stamp:
            live_stamp, last = stamp_live, None
            if live and not auto:
                seen = set()
            auto = started_auto or live
        # A folder whose stamp is the last look's (a file made, renamed in or removed changes it) and that was quiet
        # for FOLDER_QUIET_NS when that look began, holds what it held: every look below would come to the same -
        # the questions seen, the decisions of those asked, the lookups answered. (It held the questions of the whole
        # run, each looked at with a stat of its .done every second: 76 ms a second at 1500 of them.)
        began = time.time_ns()
        try:
            info = os.stat(directory)
            stamp = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
        except OSError:
            stamp = None
        if stamp is not None and last is not None and last[0] == stamp and last[1] - info.st_mtime_ns >= FOLDER_QUIET_NS:
            continue
        last = None
        try:
            files = sorted(Path(directory).glob("*.json"))
        except OSError:
            continue
        settled(directory, asking, asker)
        lookups(directory, looked)  # the resolver proof's lookups (runtime.HostLookups): no questions
        fresh = []
        for path in files:
            if path.name in seen or not ID.fullmatch(path.stem) or path.with_suffix(".done").exists():
                continue
            seen.add(path.name)
            try:
                question = json.loads(path.read_text())
            except (OSError, ValueError, RecursionError) as exc:
                LOG.warning("approvals", f"a question in {directory} could not be read ({path.name}): nobody is "
                                         "told of it", exc)
                continue
            if not isinstance(question, dict):
                continue
            LOG.info("approvals", f"{asker or 'a sandbox'} asks ({'answered by --ask allow' if auto else 'the human'}"
                                  f"): {describe(question)}")
            asking[path.name] = describe(question)
            record = {**run_record(directory), "directory": str(Path(directory).parent)}
            wildcard = under_wildcard(question, record)
            if wildcard is not None:  # --allow-host *.DOMAIN: answered here, asked of nobody
                # Past its cap the lookup goes to the human, which --ask allow answers as well.
                extra = {"ask_human": lambda title, text, q=question, r=record: autos(q, r)} if auto else {}
                threading.Thread(target=wildcards, args=(question, record, wildcard), kwargs=extra,
                                 daemon=True).start()
                continue
            if auto and question.get("kind") != "browser" and not auto_skipped(question):  # browser: serve_browser
                threading.Thread(target=autos, args=(question, record), daemon=True).start()
                continue
            if question.get("kind") == "dns" and len(lookups_asked) < LOOKUPS_LOOKED_AGAIN:
                lookups_asked[path.name] = question
            if question.get("kind") not in ("browser", "canary"):  # they notify themselves
                fresh.append(question)
        seen &= {path.name for path in files}
        last = (stamp, began) if stamp is not None else None
        for item in fresh:  # (the channels say when: away, as here, or always; and how often)
            phone("questions", *phone_words(item), run=run_name(run_record(directory)))
        if fresh and watched():
            LOG.debug("approvals", f"{len(fresh)} new questions: the app or the web interface asks them")
            continue  # the app or the web interface asks: one prompt per question
        if len(fresh) > burst:
            notify(title, f"{len(fresh)} new questions\nsandbox-ai approvals list")
            continue
        for item in fresh:
            if buttons is not None:
                extra = {"folder": directory} if buttons is desktop_question else {}
                threading.Thread(target=buttons, args=(title, notification_text(item), item.get("id")), daemon=True,
                                 kwargs={"question": item, "record": run_record(directory), **extra}).start()
            else:
                notify(title, f"{notification_text(item)}\n" + ("" if arguments_whole(item) else
                                                       f"in full: sandbox-ai approvals show {shown(item.get('id'))}\n")
                       + f"sandbox-ai approvals allow {shown(item.get('id'))}")


DESKTOP_LEVELS = ("all", "alarms", "none")  # "desktop_notifications" in ~/.config/sandbox-ai/defaults.json


def desktop_level(path=None):
    """What the launchers show on the desktop: "all" (the default, also for a file that cannot be read), "alarms"
    (only a canary's alarm) or "none" ("desktop_notifications" in the defaults file, sandbox-ai defaults set)."""
    path = Path(path) if path else Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / \
        "sandbox-ai" / "defaults.json"
    try:
        value = json.loads(path.read_text()).get("desktop_notifications", "all")
    except (OSError, ValueError, AttributeError, RecursionError):
        return "all"
    return value if value in DESKTOP_LEVELS else "all"


def shows(alarm=False):
    """A desktop notification of the launcher is shown now: its level allows it (desktop_level) and, but for an
    ALARM, neither the app nor the web interface watches (they show it, or keep it on their pages)."""
    level = desktop_level()
    if level == "none" or level == "alarms" and not alarm:
        return False
    return alarm or not watched()


def desktop_notification(title, text, urgency="normal", alarm=False):
    """notify-send; TEXT names what the agent asked for, so markup in it is escaped (some notification
    daemons render <b>, <a> or <img> in the body) and control characters are dropped. URGENCY: critical (a
    question, an error) or normal (a warning, e.g. a safeguard that refused something).
    While the desktop app or the web interface watches (watched), nothing is shown: they show it themselves (a
    safeguard, a limit reached, a question) or keep it on their pages - one place, not two. ALARM (a canary that
    went off) is shown all the same."""
    import html
    if not shows(alarm):
        LOG.debug("approvals", f"no desktop notification (the app or the web interface shows it, or "
                               f"desktop_notifications in defaults.json is {desktop_level()}): {title}")
        return None
    if sys.platform == "darwin":
        return mac_notification(title, text)
    text = html.escape("".join(c if c == "\n" or c.isprintable() else "?" for c in text[:1000]), quote=False)
    # Critical (kept on screen until closed) only for an alarm: a limit, a budget, a burst of questions expires (r3 L5).
    urgency = "critical" if alarm else urgency if urgency in ("low", "normal") else "normal"
    if shutil.which("notify-send"):
        # Never an error: a notify-send that hangs (a session bus without a notification daemon) would otherwise
        # end the thread that called it, the watch of the questions or the browser listener, for the whole run.
        with contextlib.suppress(OSError, subprocess.SubprocessError):  # (its line in launcher.log says why)
            LOG.run("approvals", f"desktop notification: {title}", ["notify-send", "--app-name=sandbox-ai",
                                                                    f"--urgency={urgency}", title, "(text)"],
                    runner=lambda argv, **kwargs: subprocess.run([*argv[:-1], text], **kwargs),
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
                    check=False)
    else:
        LOG.debug("approvals", f"no desktop notification (no notify-send): {title}")


# macOS: a notification through AppleScript. The title and text are the script's arguments (on run argv), never put
# into its source: what an agent asked for cannot end the string and run AppleScript of its own.
OSASCRIPT_NOTIFICATION = ("on run argv", "display notification (item 2 of argv) with title (item 1 of argv)", "end run")


def mac_notification(title, text, runner=None):
    """macOS: TITLE and TEXT as a notification of the Notification Center (osascript), control characters dropped."""
    def clean(value, limit):
        return "".join(c if c == "\n" or c.isprintable() else "?" for c in str(value)[:limit])
    command = ["/usr/bin/osascript", *(part for line in OSASCRIPT_NOTIFICATION for part in ("-e", line)),
               "--", clean(title, 200), clean(text, 1000)]
    with contextlib.suppress(OSError, subprocess.SubprocessError):  # never an error, as desktop_notification
        (runner or subprocess.run)(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, timeout=10, check=False)


_phone = None


def phone_module():
    """notify.py (sandbox-ai notify: the phone channels), one copy per process (its rate limit and held messages)."""
    global _phone
    if _phone is None:
        with LOADING:
            loaded = sys.modules.get("sandbox_ai_notify")
            if loaded is None:
                spec = importlib.util.spec_from_file_location("sandbox_ai_notify", HERE / "notify.py")
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                loaded = sys.modules.setdefault("sandbox_ai_notify", loaded)
            _phone = loaded
    return _phone


def phone(event, what, detail=None, run=None):
    """EVENT (questions, alarms, safeguards, limits, run-ended, run-failed) to the phone channels of `sandbox-ai
    notify`, sent from this host: WHAT in general words, DETAIL the destination or path (only for channels with
    --detail full), RUN the run's name. Never an error, never waits for the network; nothing without channels."""
    with contextlib.suppress(Exception):
        return phone_module().tell(event, run=run, what=what, detail=detail, watched=watched)
    return []


# What a question asks for, in general words for a phone message (never a destination: that is its detail).
PHONE_WORDS = {"connect": "wants a network connection", "name": "wants to use a new name on an open address",
               "dns": "wants a name looked up",
               "push": "wants to push despite privacy warnings", "http": "sent a request a rule holds",
               "mcp": "wants to call an MCP tool", "device": "wants a device", "tool": "wants to use a tool",
               "bridge": "wants a call across a bridge", "browser": "wants to open a URL in your browser",
               "canary": "a canary went off", "ssh-sign": "wants to sign in with an SSH key",
               "ssh-legacy-crypto": "wants to talk to an SSH server with legacy cryptography",
               "ssh-pin-host": "wants to trust an SSH server's host key"}


NAME_SHOWN = 60  # a longer name is shortened in the middle in a notification or a phone message (name_end_kept)


def name_end_kept(name, limit=NAME_SHOWN):
    """NAME as a notification or a phone message says it: longer than LIMIT, shortened in the middle and its
    registrable domain kept whole at the end (github.com.aaa....evil.example) - a daemon cuts the end of a body,
    and the start of a made-up name is what the agent chose to show (r4 L1). A claim that is no valid name (a label
    over 63 characters in a Host header) is shortened the same way, its last two labels kept."""
    name = str(name or "")
    if len(name) <= limit:
        return name
    bare = name.rstrip(".")
    domain = (default_domain(bare) if HOST.fullmatch(bare) else None) or ".".join(bare.split(".")[-2:])
    if len(domain) > limit - 12:
        domain = domain[-(limit - 12):]
    return f"{name[:limit - len(domain) - 4]}....{domain}"  # ASCII: shown() would print "…" as \u2026


def notification_text(question):
    """describe() of QUESTION for a desktop notification: a long name (a lookup's, a connection's claim) shortened in
    the middle with its registrable domain at the end (name_end_kept)."""
    text = describe(question)
    for key in ("name", "host"):
        value = question.get(key)
        if isinstance(value, str) and len(value) > NAME_SHOWN:
            text = text.replace(shown(value), shown(name_end_kept(value)))
    return text


def phone_words(question):
    """(what, detail) of QUESTION for a phone message: WHAT in general words; DETAIL the destination, name, host or
    tool - never a tool call's arguments, a URL's path or query, a file's contents."""
    kind = question.get("kind")
    what = PHONE_WORDS.get(kind, "asks a question")
    if kind == "push" and question.get("unchecked"):
        what = "wants to push what the privacy check cannot read in full"
    if kind == "connect":  # (the agent's claim labelled as everywhere else, after the address: r4 L2)
        detail = question.get("destination")
        if question.get("host"):
            detail = f"{detail}, named {name_end_kept(question['host'])} (not verified)"
    elif kind in ("dns", "name"):
        detail = name_end_kept(question.get("name"))
    elif kind in ("push", "http", "browser"):
        detail = url_host(question.get("url")) or (urllib.parse.urlsplit(str(question.get("url") or "")).hostname
                                                   if kind == "push" else None)
        if kind == "http" and detail:
            detail = f"{question.get('method') or ''} {detail}".strip()
    elif kind == "mcp":
        detail = f"{question.get('server')}: {question.get('tool')}"
    elif kind == "tool":
        detail = question.get("tool")
    elif kind == "bridge":
        detail = f"{question.get('tool')} on {question.get('to')}"
    elif kind == "ssh-sign":
        detail = f"{question.get('key')} to {', '.join(str(h) for h in (question.get('hosts') or [])[:3])}"
    elif kind in ("ssh-legacy-crypto", "ssh-pin-host"):
        detail = f"{question.get('key')} to {question.get('host')}"
    elif kind == "device":
        nodes = question.get("nodes") if isinstance(question.get("nodes"), list) else []
        detail = ", ".join(str(n) for n in nodes[:3]) or question.get("value")
    elif kind == "canary":
        detail = question.get("canary")
    else:
        detail = None
    return what, (shown(detail, 300) if detail else None)


def run_name(record):
    """The run's name for a phone message: its start's name, else its run ID."""
    record = record if isinstance(record, dict) else {}
    return shown(record.get("name") or record.get("session") or record.get("run") or "", 80) or None


def serve_browser(socket_path, approvals_dir, stop, notify=None, limit=20, listen=None, auto=False, autos=None,
                  session=None, host=True):
    """Take the sandbox's requests to open a URL in your browser (its xdg-open) on SOCKET_PATH and turn each
    into a question in APPROVALS_DIR; at most LIMIT open at a time. Runs on the host while the sandbox runs. AUTO
    (--ask allow): each is answered by AUTOS (auto_answer) at once, the URL opened without a question (one that
    carries a canary token of the run is still asked about). SESSION and HOST: browser_reply's."""
    import socket
    import importlib.util
    import itertools
    if listen is None:
        spec = importlib.util.spec_from_file_location("runtime_for_browser", HERE / "runtime.py")
        runtime = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(runtime)
        listen = runtime.listen_unix
    notify = notify or desktop_notification
    server = listen(socket_path)
    server.settimeout(0.5)
    counter = itertools.count(1)
    while not stop.is_set():
        try:
            connection, _ = server.accept()
        except socket.timeout:
            continue
        except OSError as exc:
            if exc.errno in (errno.EMFILE, errno.ENFILE, errno.ENOBUFS, errno.ENOMEM, errno.ECONNABORTED):
                time.sleep(0.1)  # (as runtime.accept_transient: the listener is fine, the run's browser stays)
                continue
            break
        with connection:
            try:
                line = read_line(connection, REQUEST_LIMIT, deadline=3.0)
            except (OSError, ValueError) as exc:
                reply = {"ok": False, "message": f"sandbox-ai: {str(exc)[:200]}"}
            else:
                reply = browser_reply(line, approvals_dir, counter, notify, limit, auto, autos, session, host)
            with contextlib.suppress(OSError):
                connection.sendall((json.dumps(reply) + "\n").encode())
    server.close()


def serve_browser_files(directory, approvals_dir, stop, notify=None, limit=20, auto=False, autos=None, interval=0.3,
                        session=None, host=True):
    """macOS: the sandbox's requests to open a URL as files (DIRECTORY/ID.request, written by its supervisor in podman
    machine's VM: a Unix socket does not cross the VM's shared folders), each answered as serve_browser answers one
    (DIRECTORY/ID.reply). DIRECTORY lies in the run's control directory, which the agent cannot see."""
    import itertools
    notify = notify or desktop_notification
    directory = Path(directory)
    directory.mkdir(mode=0o700, exist_ok=True)
    counter = itertools.count(1)
    while not stop.is_set():
        for path in sorted(directory.glob("*.request"))[:limit]:
            ident = path.name[:-len(".request")]
            try:
                with open(path, "rb") as stream:
                    data = stream.read(REQUEST_LIMIT + 1)
                path.unlink()
            except OSError:
                continue
            if len(data) > REQUEST_LIMIT:
                reply = {"ok": False, "message": "sandbox-ai: request too long"}
            else:
                reply = browser_reply(data.split(b"\n", 1)[0].decode("utf-8", "replace"), approvals_dir, counter,
                                      notify, limit, auto, autos, session, host)
            target = directory / f"{ident}.reply"
            with contextlib.suppress(OSError):
                temporary = directory / f".{ident}.reply"
                temporary.write_text(json.dumps(reply) + "\n")
                os.replace(temporary, target)
        stop.wait(interval)
