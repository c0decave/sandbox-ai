# Part 1 of 3 of sandbox/approvals.py: not a module. approvals.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of approvals.py.
def _lazy_regex():
    """LazyRegex (lazyre.py: a pattern compiled at its first use, not at import), the one copy of this process."""
    import sys
    loaded = sys.modules.get("sandbox_ai_lazyre")
    if loaded is None:
        import importlib.util
        import os
        spec = importlib.util.spec_from_file_location(
            "sandbox_ai_lazyre", os.path.join(os.path.dirname(os.path.realpath(__file__)), "lazyre.py"))
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_lazyre", loaded)
    return loaded.LazyRegex


LazyRegex = _lazy_regex()

LOADING = threading.RLock()  # the lazily loaded helper modules below

HERE = Path(__file__).resolve().parent


def launch_log():
    """launchlog.py, the one copy of this process (launcher.log; DEBUG lines with SANDBOX_AI_DEBUG=1)."""
    loaded = sys.modules.get("sandbox_ai_launchlog")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_launchlog", HERE / "launchlog.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        loaded = sys.modules.setdefault("sandbox_ai_launchlog", module)
    return loaded


LOG = launch_log()


_textout = None


def textout():
    """sandbox/textout.py (aligned tables, colour for terminals), loaded by path like the other modules."""
    global _textout
    if _textout is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_textout_for_approvals", Path(__file__).resolve().parent / "textout.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _textout is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _textout = loaded
    return _textout
ID = re.compile(r"[0-9]{1,12}-[0-9]{1,10}-[0-9]{1,10}")
REQUEST_LIMIT = 8192  # one browser request from the sandbox: {"url": ...}
# Printable ASCII only (no spaces, controls, look-alike letters), and no user part: https://github.com@evil.example/
# reads as github.com but opens evil.example.
URL = re.compile(r"https?://(?![^/?#]*@)[!-~]{1,4000}")
HOST = re.compile(r"(?=.{1,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)+[a-z0-9-]{1,63}")
TCP = LazyRegex(r"(?:[0-9.]{7,15}|\[[0-9a-f:.]{2,45}\]):[0-9]{1,5}")


def shown(value, limit=300):
    """VALUE as it may be printed: what the agent chose (names, URLs, refs) with every character outside
    printable ASCII escaped, so it cannot add lines, colours or look-alike text to what you read."""
    text = str(value)[:limit]
    return "".join(c if " " <= c <= "~" else c.encode("unicode_escape").decode("ascii") for c in text)


_net_module = None


def net():
    """net.py, loaded once by this module (it was loaded anew at every call: 3 800 lines, a few ms each)."""
    global _net_module
    if _net_module is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("sandbox_net_for_approvals", HERE / "net.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _net_module = module
    return _net_module


_runtime = None


def runtime():
    """runtime.py (loaded once, when needed): how rules read a path."""
    global _runtime
    if _runtime is None:
        spec = importlib.util.spec_from_file_location("runtime_for_approvals", HERE / "runtime.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _runtime = module
    return _runtime


_host_labels = None


def host_labels():
    """host_labels.py (what a host is, for a label): small, loaded once - runtime.py is not loaded for a label."""
    global _host_labels
    if _host_labels is None:
        spec = importlib.util.spec_from_file_location("host_labels_for_approvals", HERE / "host_labels.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _host_labels = module
    return _host_labels


SCOPES = ("once", "run", "always")


POLICY_FILE = Path("/etc/sandbox-ai/policy.json")  # agent_sandbox.POLICY_FILE (a test keeps them the same)


def policy_scope():
    """The widest scope the administrator's policy allows (always without a policy). Without a policy file (most
    machines) the launcher is not loaded for it: that took a third of every `sandbox-ai approvals` command (each
    answer, each listing of the app and the web interface); with one, the launcher reads and checks it."""
    if not os.path.lexists(POLICY_FILE):
        return "always"
    spec = importlib.util.spec_from_file_location("agent_sandbox_for_approvals", HERE / "agent_sandbox.py")
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    return launcher.load_policy(POLICY_FILE).get("max_approval_scope", "always")


def policy_forbid_decide():
    """The kinds of decision the administrator's policy holds back from loosening (its forbid_decide: proxy-requests,
    embedded-urls, relays, exfil, test-actions); [] without a policy or without that key."""
    if not os.path.lexists(POLICY_FILE):
        return []
    spec = importlib.util.spec_from_file_location("agent_sandbox_for_approvals", HERE / "agent_sandbox.py")
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    return list(launcher.load_policy(POLICY_FILE).get("forbid_decide", []))


WATCHER_STALE = 15  # seconds: a watcher's heartbeat older than this counts no more
WATCHER_REFRESH = 5  # seconds between the refreshes of a watcher's heartbeat (the app, the web interface)
WATCHER_KINDS = ("app", "web", "remote")
# A watcher over SSH (the app showing this host's questions: `approvals watch --json`, a new process for each long
# poll): one file, alive while it is fresh - so that this host's launcher leaves the questions to it (review 2026-12-21
# r3 L7: a host with a desktop showed its own notification for every question the app showed too).
REMOTE_WATCHER = 1


def watchers_dir():
    """Where the watchers of the questions (the desktop app, the web interface) keep their heartbeats."""
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "approvals-watchers"


def watchers_dirs(reading=False):
    """Where heartbeats are written: watchers_dir, and beside the runs ($XDG_RUNTIME_DIR, which the login session
    gives the desktop and every terminal alike: whoever sees the questions sees the watcher); READING: also the
    default ~/.local/state. An app started from the desktop and a launcher from a terminal whose ~/.bashrc exports
    XDG_STATE_HOME see each other (review 2026-12-21 r3 M2: the launcher showed its boxes for every question the
    open app asked)."""
    found = [watchers_dir()]
    if os.environ.get("XDG_RUNTIME_DIR"):
        found.append(Path(os.environ["XDG_RUNTIME_DIR"]) / "sandbox-ai" / "approvals-watchers")
    if reading:
        found.append(Path.home() / ".local/state" / "sandbox-ai" / "approvals-watchers")
    return [d for i, d in enumerate(found) if os.path.realpath(d) not in {os.path.realpath(e) for e in found[:i]}]


def heartbeat(kind, pid=None):
    """Write (or refresh) the heartbeat of the watcher KIND ("app", "web") of process PID (this one): while it is
    fresh, the launcher leaves the questions to that watcher's prompt (watched). Refresh it every WATCHER_REFRESH
    seconds, remove it with end_heartbeat when the watcher quits."""
    if kind not in WATCHER_KINDS:
        raise ValueError(f"a watcher is one of {', '.join(WATCHER_KINDS)}")
    pid = int(pid or os.getpid())
    written = None
    for directory in watchers_dirs():
        try:
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            temporary = directory / f".{pid}.{threading.get_ident()}.json"
            with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600),
                           "w") as file:
                json.dump({"pid": pid, "kind": kind, "time": time.time()}, file)
            path = directory / f"{pid}.json"
            os.replace(temporary, path)
            written = written or path
        except OSError:
            if written is None and directory == watchers_dir():
                raise
    return written


def end_heartbeat(pid=None):
    """Remove the heartbeat of process PID (this one): the watcher quits."""
    for directory in watchers_dirs(reading=True):
        with contextlib.suppress(OSError):
            (directory / f"{int(pid or os.getpid())}.json").unlink()


def process_alive(pid):
    try:
        os.kill(pid, 0)
    except PermissionError:  # another user's process: there
        return True
    except (OSError, OverflowError):
        return False
    return True


def watchers(now=None):
    """[{"pid", "kind", "time"}] of the watchers whose heartbeat is fresh (at most WATCHER_STALE seconds old) and
    whose process is still there."""
    now = time.time() if now is None else now
    files = []
    for directory in watchers_dirs(reading=True):
        with contextlib.suppress(OSError):
            files += sorted(directory.glob("*.json"))
    found, pids = [], set()
    for path in files:
        if path.stem in pids:
            continue
        if not path.stem.isascii() or not path.stem.isdigit() or len(path.stem) > 10:
            continue
        try:
            record = json.loads(path.read_text())
        except (OSError, ValueError, RecursionError):
            continue
        if not isinstance(record, dict) or record.get("pid") != int(path.stem) or \
                record.get("kind") not in WATCHER_KINDS or not isinstance(record.get("time"), (int, float)):
            continue
        if abs(now - record["time"]) <= WATCHER_STALE and (
                process_alive(record["pid"]) if record["kind"] != "remote" else record["pid"] == REMOTE_WATCHER):
            found.append(record)
            pids.add(path.stem)
    return found


def watched(now=None):
    """The desktop app or the web interface watches the questions now: they ask, the launcher does not."""
    return bool(watchers(now))


# The answers a prompt offers (choices): (decision, scope, label). Browser requests and canaries have their own.
# One name per scope everywhere (the app, the web interface, this notification, the CLI's help and outputs, the Help):
# Allow once (this one connection), Allow for this run (until this sandbox stops), Allow always (this project, its
# later starts too); Deny for this run, Block always.
CHOICES = (("allow", "once", "Allow once"), ("allow", "run", "Allow for this run"), ("allow", "always", "Allow always"),
           ("deny", "run", "Deny for this run"), ("deny", "always", "Block always"))
# How long an answer holds, in its button's words (what `approvals allow|deny` says after an answer).
HELD = {("allow", "once"): "Allow once: this one connection or request",
        ("allow", "run"): "Allow for this run: until this sandbox stops (a resumed session asks once whether to "
                          "release its destinations again)",
        ("allow", "always"): "Allow always: this project, its later starts too",
        ("deny", "once"): "Deny once: this time only",
        ("deny", "run"): "Deny for this run: until this sandbox stops",
        ("deny", "always"): "Block always: this project, its later starts too"}
# What releasing a name opens (a lookup question, its buttons, the note after the answer): HTTPS of its addresses only.
DNS_RELEASE = "allowing opens HTTPS (port 443) of its addresses only"


# The kinds of question one answer can cover for the whole run (runtime.DECIDE_CATEGORIES: a test keeps them alike), and
# the buttons that offer it.
ATTACK_CATEGORIES = ("xss", "sqli", "path-traversal", "command-injection", "destructive-http", "destructive-sql")
DECIDE_CATEGORIES = ("young-packages", "new-packages", "pushes", "proxy-requests", "embedded-urls", "relays", "exfil",
                     "untrusted-certs", "revocation", "address-names", "parse-safety", "canaries", *ATTACK_CATEGORIES,
                     "test-actions")
# the URL guard's kinds and the attack patterns (runtime.GUARD_VALUES, runtime.ATTACK_CATEGORIES)
GUARD_CATEGORIES = ("proxy-requests", "embedded-urls", "relays", "exfil", "untrusted-certs", "revocation",
                    "address-names", "parse-safety", "canaries", *ATTACK_CATEGORIES)
# A policy that cannot be read holds back loosening every kind it could forbid (fail closed) - and tightening nothing
# (decide_forbidden never holds a stricter value): what the live commands and the app use then.
FORBID_ALL = (*GUARD_CATEGORIES, "test-actions")
POLICY_UNREADABLE = ("the administrator's policy cannot be read ({why}), so loosening this is held back until it can "
                     "(a stricter value is still yours)")


def policy_forbid_decide_safe():
    """(forbidden, unreadable) of the administrator's policy: its forbid_decide, and False; or - where the policy cannot be
    read - every kind that can be forbidden, and the reason (a string)."""
    try:
        return policy_forbid_decide(), False
    except (OSError, ValueError) as exc:
        return list(FORBID_ALL), shown(exc, 300) or "unreadable"
URL_GUARD_RULESET = "url-guard"  # runtime.URL_GUARD_RULESET: the "ruleset" of the URL guard's questions and refusals
KIND_CHOICES = (("allow", "Allow all of this kind in this run"), ("deny", "Deny all of this kind in this run"))
KIND_ONCE = ("the administrator's policy approves at most once: an allow for the rest of the run is not given - "
             "answer each question")
DECIDE_SCOPED = "pushes"  # the kind that takes a host (runtime.DECIDE_SCOPED): pushes@HOST decides one host's pushes
KIND_HOST_LABEL = "Allow pushes to {host} without asking (this project)"
KEEP_ONCE = ("the administrator's policy approves at most for {widest}: a decision cannot be kept for the project's "
             "later starts - answer for the run instead")
KEEP_HOST_ONLY = ("--keep keeps a decision for one host (pushes@HOST=VALUE, or --all-of-kind --host), or one of the "
                  "URL guard's kinds: a decision for a whole kind of the first three holds for the run; --decide at the "
                  "start sets it for every run")
NO_KIND = ("no kind that can be decided for all: only a young package version, a brand-new package and a push or "
           "publishing write with privacy warnings are asked about by kind; a known malicious package is never covered")


def question_category(question):
    """The kind QUESTION is one of (DECIDE_CATEGORIES: young-packages, new-packages, pushes), or None - also for a
    download of a known malicious package version, which is always its own question."""
    value = question.get("category") if isinstance(question, dict) else None
    return value if value in DECIDE_CATEGORIES and not malicious_package(question) else None


def decide_key_valid(key):
    """KEY is a decision the runtime takes: a kind, or pushes@HOST (runtime.decide_known)."""
    return runtime().decide_known(key) if isinstance(key, str) and (
        key in DECIDE_CATEGORIES or "@" in key or key in getattr(runtime(), "DECIDE_LIMITS", {})) else False


def question_host(question):
    """The host a decision for the push or publishing write QUESTION can be limited to (pushes@HOST), or None: the
    host of the write or of the repository, where it is a name the runtime takes."""
    loaded = runtime()
    try:
        return loaded.decide_split(f"{DECIDE_SCOPED}@{loaded.question_host(question)}")[1]
    except ValueError:
        return None


def kind_choices(question, record=None, widest=None):
    """The answers that cover QUESTION's whole kind for the run, as buttons ([{"decision", "scope": "run", "label",
    "enabled", "why", "reason", "category", "all_of_kind": True}]); [] for a question that is of none. A push or a
    publishing write to a host a decision can name has one more: allow for that host (pushes@HOST) without asking,
    kept in the project file ("host": the host, "keep": True)."""
    category = question_category(question)
    if category is None:
        return []
    if widest not in SCOPES:
        try:
            widest = policy_scope()
        except (OSError, ValueError):
            widest = "once"
    if category in GUARD_CATEGORIES:
        return guard_choices(question, category, widest)
    found = [{"decision": decision, "scope": "run", "label": label, "category": category, "all_of_kind": True,
              "enabled": not (decision == "allow" and widest == "once"),
              "why": KIND_ONCE if decision == "allow" and widest == "once" else
              f"--decide {category}={decision} from now on, and the open questions of this kind answered",
              "reason": "policy" if decision == "allow" and widest == "once" else ""}
             for decision, label in KIND_CHOICES]
    host = question_host(question) if category == DECIDE_SCOPED else None
    if host:
        kept = widest == "always"
        found.append({"decision": "allow", "scope": "run", "label": KIND_HOST_LABEL.format(host=host),
                      "category": f"{category}@{host}", "all_of_kind": True, "host": host, "keep": True,
                      "enabled": kept,
                      "why": f"--decide {category}@{host}=allow for this run and written into the project file "
                             f"(its later starts never ask); the open questions to {host} answered; blocking "
                             "findings, logins and the network rules hold as before" if kept else
                             KIND_ONCE if widest == "once" else KEEP_ONCE.format(widest=SCOPE_WORDS[widest]),
                      "reason": "" if kept else "policy"})
    return found


GUARD_PHRASES = {"proxy-requests": "proxy requests through {host}", "embedded-urls": "URLs in requests to {host}",
                 "relays": "the relay service {host}", "exfil": "the service {host}",
                 "untrusted-certs": "the untrusted certificate of {host}",
                 "revocation": "the revocation check of the certificate of {host}",
                 "address-names": "new names on the address {host}",
                 "parse-safety": "requests to {host} the proxy cannot read one way only",
                 "canaries": "canary tokens in requests to {host}",
                 "xss": "XSS payloads in requests to {host}", "sqli": "SQL injection payloads in requests to {host}",
                 "path-traversal": "path traversal payloads in requests to {host}",
                 "command-injection": "command injection payloads in requests to {host}",
                 "destructive-http": "DELETE, PUT and PATCH requests to {host}",
                 "destructive-sql": "destructive SQL in requests to {host}"}


GUARD_NO_DENY = ("address-names",)  # kinds with no value that refuses all (ask or allow): a no is the question's own
ADDRESS_NAMES_NO_DENY = ("address-names takes ask or allow: new names on an address are refused one by one - deny this "
                         "question alone")


def guard_value(question, category, decision):
    """The value of the URL guard's CATEGORY that DECISION (allow or deny, an answer to QUESTION) is: allow is the
    value that lets it through (allow-inner for proxy requests, allow-oob for a callback service), deny the one that
    refuses (block for URLs in requests)."""
    if decision == "allow":
        guard = question.get("guard") if isinstance(question.get("guard"), dict) else {}
        # (allow-inner passes only an inner host the run may reach anyway: for another one allow is the value that does)
        return {"proxy-requests": "allow" if guard.get("reachable") == "no" else "allow-inner", "embedded-urls": "allow", "relays": "allow",
                "exfil": "allow-oob" if guard.get("category_of") == "oob-callback" else "allow",
                "untrusted-certs": "allow", "revocation": "off", "address-names": "allow",
                "parse-safety": "off", "canaries": "report",
                **{kind: "allow" for kind in ATTACK_CATEGORIES}}[category]
    return "block" if category == "embedded-urls" or category in ATTACK_CATEGORIES else "deny"


def guard_question(question):
    """QUESTION is one the URL guard asks (kind http, a category of GUARD_CATEGORIES, the host it decides)."""
    return isinstance(question, dict) and question.get("kind") == "http" and question.get("category") in GUARD_CATEGORIES \
        and isinstance(question.get("guard"), dict) and bool(question_host(question))


def guard_key(question):
    """(KEY, VALUE) of the decision that allows the URL guard's QUESTION for its host, as --decide takes it."""
    category = question["category"]
    return f"{category}@{question_host(question)}", guard_value(question, category, "allow")


def guard_choices(question, category, widest):
    """The buttons of a question the URL guard asks (QUESTION's category CATEGORY): allow it for its host in this run
    (--decide CATEGORY@HOST=VALUE), the same kept in the project file, deny it for the host - [] without a host."""
    host = question_host(question)
    if not host:
        return []
    value, shown_host = guard_value(question, category, "allow"), shown(host, 253)
    phrase = GUARD_PHRASES[category].format(host=shown_host)
    run = widest != "once"
    found = [{"decision": "allow", "scope": "run", "label": f"Allow {phrase} in this run", "category": f"{category}@{host}",
              "all_of_kind": True, "host": host, "enabled": run, "reason": "" if run else "policy",
              "why": f"--decide {category}@{host}={value} from now on, and the open questions about {shown_host} "
                     "answered" if run else KIND_ONCE},
             {"decision": "allow", "scope": "run", "label": f"Allow {phrase} always (this project)",
              "category": f"{category}@{host}", "all_of_kind": True, "host": host, "keep": True,
              "enabled": widest == "always", "reason": "" if widest == "always" else "policy",
              "why": f"--decide {category}@{host}={value} for this run and written into the project file (its later "
                     "starts never ask)" if widest == "always" else
              KIND_ONCE if widest == "once" else KEEP_ONCE.format(widest=SCOPE_WORDS[widest])},
             {"decision": "deny", "scope": "run", "label": f"Refuse {phrase} in this run", "category": f"{category}@{host}",
              "all_of_kind": True, "host": host, "enabled": True, "reason": "",
              "why": f"--decide {category}@{host}={guard_value(question, category, 'deny')} for this run"}]
    return found if category not in GUARD_NO_DENY else found[:2]


def held_text(decision, scope):
    """How long the answer DECISION with SCOPE holds, named as its button is (HELD), else ""."""
    return HELD.get((decision, scope), "")
OWN_CHOICES = {"browser": (("allow", "once", "Open"), ("deny", "once", "Ignore")),
               "canary": (("allow", "once", "Continue"), ("deny", "run", "Stop the sandbox"))}
SCOPE_WORDS = {"once": "once", "run": "for the run", "always": "always"}


# A new name on a connection the human allowed once (its address is in no list): what is allowed holds for that
# connection alone - "for this run" would hold once (review 2026-12-21 r2 L4).
ONCE_CONNECTION = "its connection was allowed once: a name on it is allowed for that connection only"


def block_refused(question, record=None, widest=None):
    """Why "Block always" (deny --scope always) is not possible for QUESTION of the run RECORD, as (reason, why), or
    None: names and addresses only, and only where the administrator's policy (WIDEST, default policy_scope()) and
    the run's security mode keep answers "always" - a block is remembered for the project as an allow always is.
    The one rule of every surface: the prompt's choices, the lists' actions (entry_actions: the app and the web),
    and answer() itself (r3 M3)."""
    if (question or {}).get("kind") not in ("connect", "dns"):
        return "block-kind", "only names and addresses are blocked always"
    if (question or {}).get("this_host") is True:  # (never kept for the project, a block neither: r4 M4)
        return "this-host", "this computer itself is never kept for the project"
    if widest not in SCOPES:
        try:
            widest = policy_scope()
        except (OSError, ValueError):
            widest = "once"
    if widest != "always":
        return "policy", f"capped by the administrator's policy (at most {SCOPE_WORDS.get(widest, widest)})"
    mode = record.get("mode") if isinstance(record, dict) and isinstance(record.get("mode"), dict) else {}
    if mode.get("approval_scope") in SCOPES and mode["approval_scope"] != "always":
        return "mode", f"capped by the security mode {shown(mode.get('name') or '?', 20)}"
    return None


def choices(question, record=None, widest=None):
    """The answers to QUESTION, as the buttons of a prompt: [{"decision", "scope", "label", "enabled", "why",
    "reason"}], every one of CHOICES, with the caps answer() applies: the administrator's policy (WIDEST, default
    policy_scope()), the run's security mode (RECORD, its run.json: "mode" -> "approval_scope") and the kind of
    question (pushes, requests, tool calls and devices at most for the run; only names and addresses are blocked
    always; a name is pinned for the run, so a run that approves only once cannot allow one). A choice that is not
    possible is not left out: "enabled" is false and "why" says why. An enabled one may carry a note in "why" too
    (what "always" remembers; a looked-up name stays pinned for the run). "reason" names the why: policy, mode,
    push, request, device, dns-once, block-kind, dns-pinned, remembers, malicious-package (a known malicious package
    version: this one download at most), package (a download: "always" is the project's allow-list, with its
    command), secret (a request the secret guard holds: "always" is the project's allow-list, with its command)."""
    question = question if isinstance(question, dict) else {}
    kind = question.get("kind")
    if kind in OWN_CHOICES:
        return [{"decision": decision, "scope": scope, "label": label, "enabled": True, "why": "", "reason": ""}
                for decision, scope, label in OWN_CHOICES[kind]]
    if widest not in SCOPES:
        try:
            widest = policy_scope()
        except (OSError, ValueError):
            widest = "once"  # an unreadable policy: the narrowest (answer() checks it itself)
        widest = widest if widest in SCOPES else "once"
    mode = record.get("mode") if isinstance(record, dict) and isinstance(record.get("mode"), dict) else {}
    cap = mode.get("approval_scope") if mode.get("approval_scope") in SCOPES else "always"
    by_policy = ("policy", f"capped by the administrator's policy (at most {SCOPE_WORDS[widest]})")
    by_mode = ("mode", f"capped by the security mode {shown(mode.get('name') or '?', 20)}")
    no_name = kind == "dns" and widest_answer(question, record if isinstance(record, dict) else {}, widest) is None
    found = []
    for decision, scope, label in CHOICES:
        reason, why = "", ""
        if decision == "allow":
            if no_name:
                reason, why = "dns-once", DNS_ONCE
            elif scope == "always" and kind == "push" and not push_entries(question):
                reason, why = "push", "pushes are approved at most for the run" + (
                    "" if push_question(question) else " (the privacy check named no rule: nothing exact to remember)")
            elif scope == "always" and push_question(question) and (
                    SCOPES.index(scope) > SCOPES.index(widest) or SCOPES.index(scope) > SCOPES.index(cap)):
                reason, why = by_policy if SCOPES.index(scope) > SCOPES.index(widest) else by_mode
            elif scope == "always" and push_question(question):
                pass  # remembered for the project (answer: approved.json "push_warnings")
            elif scope != "once" and malicious_package(question):
                reason, why = "malicious-package", MALICIOUS_ONCE
            elif scope != "once" and kind == "name" and question.get("once_connection") is True:
                reason, why = "once-connection", ONCE_CONNECTION
            elif scope == "always" and package_remembers(question) and (
                    SCOPES.index(scope) > SCOPES.index(widest) or SCOPES.index(scope) > SCOPES.index(cap)):
                reason, why = by_policy if SCOPES.index(scope) > SCOPES.index(widest) else by_mode
            elif scope == "always" and package_remembers(question):
                pass  # remembered in every project (answer: packages.json "everywhere")
            elif scope == "always" and package_of(question) and package_of(question).get("allow"):
                reason, why = "package", "a download is approved at most for the run; to allow the package in " \
                                         f"every run of the project: {shown(package_of(question)['allow'], 300)}"
            elif scope == "always" and secret_of(question) and secret_of(question).get("allow"):
                reason, why = "secret", "a request is approved at most for the run (the same kind of value to the " \
                                        "same host is then not asked about again); for every run of the project: " \
                                        f"{shown(secret_of(question)['allow'], 300)}"
            elif scope == "always" and kind == "mcp" and question.get("server_request") and \
                    not request_entry(question.get("remember")):
                reason, why = "request", "this request of the server's cannot be named exactly (its URL reads " \
                                         "differently to different parsers, or it goes to several hosts): approved " \
                                         "at most for the run"
            elif scope == "always" and kind == "mcp" and question.get("server_request"):
                pass  # remembered for the project (answer: approved.json "mcp_requests")
            elif scope == "always" and privacy_question(question) and not privacy_entries(question):
                reason, why = "request", "this warning's rule id cannot be remembered (not a plain name): approved " \
                                         "at most for the run"
            elif scope == "always" and privacy_question(question) and (
                    SCOPES.index(scope) > SCOPES.index(widest) or SCOPES.index(scope) > SCOPES.index(cap)):
                reason, why = by_policy if SCOPES.index(scope) > SCOPES.index(widest) else by_mode
            elif scope == "always" and privacy_question(question):
                pass  # remembered for the project (answer: approved.json "privacy_warnings")
            elif scope == "always" and guard_question(question) and (
                    SCOPES.index(scope) > SCOPES.index(widest) or SCOPES.index(scope) > SCOPES.index(cap)):
                reason, why = by_policy if SCOPES.index(scope) > SCOPES.index(widest) else by_mode
            elif scope == "always" and guard_question(question):
                pass  # remembered for the project (answer: --decide KIND@HOST=VALUE in the project file)
            elif scope == "always" and kind in ("http", "mcp", "tool"):
                reason, why = "request", "requests and tool calls are approved at most for the run; to allow them " \
                                         "always, write a rule"
            elif scope == "always" and question.get("this_host") is True:
                reason, why = "this-host", "this computer itself is allowed at most for the run"
            elif scope == "always" and kind == "device":
                reason, why = "device", "a device is approved at most for the run; to allow it always, write a " \
                                        "device rule"
            elif SCOPES.index(scope) > SCOPES.index(widest):
                reason, why = by_policy
            elif SCOPES.index(scope) > SCOPES.index(cap):
                reason, why = by_mode
        elif scope == "always":
            reason, why = block_refused(question, record, widest) or ("", "")
        enabled = not reason
        if enabled and decision == "allow" and scope == "once" and kind == "dns":
            reason, why = "dns-pinned", f"a name stays pinned for the run; {DNS_RELEASE}"
        elif enabled and decision == "allow" and scope == "run" and kind == "dns":
            reason, why = "dns-https", DNS_RELEASE
        elif enabled and decision == "allow" and scope == "always" and kind == "connect":
            text = always(question).removeprefix("; Allow always: ")
            if not text:  # a question of an older sandbox: the address is what is remembered
                address, port = str(question.get("address", "?")), question.get("port", "?")
                text = f"{shown(f'[{address}]' if ':' in address else address, 60)}:{shown(port, 6)} (address only)"
            reason, why = "remembers", f"remembers {text}"
        elif enabled and decision == "allow" and scope == "always" and kind == "dns":
            reason, why = "remembers", f"remembers the name {shown(question.get('name'), 253)}"
        elif enabled and decision == "allow" and scope == "always" and kind == "name":
            reason, why = "remembers", f"remembers the name {shown(question.get('name'), 253)} for the project (the " \
                                       "address stays as you opened it): later starts do not ask about it"
        elif enabled and decision == "allow" and scope == "always" and kind == "mcp" and question.get("server_request"):
            reason, why = "remembers", f"remembers {shown(question.get('remember'), 400)} for the project: the " \
                                       "server's same request is not asked about at its later starts"
        elif enabled and decision == "allow" and scope == "always" and package_remembers(question):
            reason, why = "remembers", f"remembers {shown(package_remembers(question), 400)} - this exact version - " \
                                       "in every project: no later start asks about it (sandbox-ai packages forget " \
                                       f"{shown(package_remembers(question), 400)} --everywhere)"
        elif enabled and decision == "allow" and scope == "always" and guard_question(question):
            key = guard_key(question)
            reason, why = "remembers", f"writes --decide {shown(key[0], 300)}={key[1]} into the project file: this run " \
                                       "holds it too, and every later start of the project never asks"
        elif enabled and decision == "allow" and scope == "always" and privacy_question(question):
            reason, why = "remembers", f"remembers {shown(', '.join(privacy_entries(question)), 400)} for the " \
                                       "project: this warning to this host is not asked about at its later starts"
        elif enabled and decision == "allow" and scope == "always" and push_question(question):
            reason, why = "remembers", f"remembers {shown(', '.join(push_entries(question)), 600)} for the " \
                                       "project: this repository, these warnings, every later run of the project - a " \
                                       "push to it with a new kind of warning, and every other repository, still ask"
        found.append({"decision": decision, "scope": scope, "label": label, "enabled": enabled, "why": why,
                      "reason": reason})
    return found + name_choices(question, found)


NAME_LABELS = {"once": "Allow the name once", "run": "Allow the name for this run",
               "always": "Allow the name always"}


def name_offer(question):
    """The NAME a connection QUESTION offers beside its address ({"name", "proof", "claimed"}: runtime.NameRelease.offer),
    or None."""
    offer = question.get("name_offer") if isinstance(question, dict) and question.get("kind") == "connect" else None
    if not isinstance(offer, dict) or not isinstance(offer.get("name"), str) or not HOST.fullmatch(offer["name"]) or \
            offer.get("proof") not in NAME_PROOFS:
        return None
    return offer


NAME_PROOFS = {"certificate": "its certificate, checked on this connection",
               "resolver": "this host's resolver, asked when you answer"}


def name_choices(question, found):
    """The answers that allow the NAME of a connection question (every address that proves to be it), once, for the
    run, always - each with the caps of the same scope for the address (FOUND: choices()); [] where none is offered."""
    offer = name_offer(question)
    if offer is None:
        return []
    caps = {entry["scope"]: entry for entry in found if entry["decision"] == "allow"}
    extra = []
    for scope in SCOPES:
        cap = caps.get(scope, {})
        capped = not cap.get("enabled", False)
        why = cap.get("why") if capped else (
            f"also every other address that proves to be {shown(offer['name'], 253)} ({NAME_PROOFS[offer['proof']]})"
            + ("; remembered for the project" if scope == "always" else "; until this sandbox stops - a stopped session "
                                                                         "asks again when it is resumed" if scope == "run"
               else ""))
        extra.append({"decision": "allow", "scope": scope, "label": NAME_LABELS[scope], "enabled": not capped,
                      "why": why, "reason": cap.get("reason", "") if capped else "name", "name": offer["name"]})
    if offer.get("every_address") is True:
        # (the name keeps asking at new addresses: the one answer that ends it, for the run - the user's B2)
        cap = caps.get("run", {})
        capped = not cap.get("enabled", False)
        extra.append({"decision": "allow", "scope": "run", "label": EVERY_ADDRESS_LABEL, "enabled": not capped,
                      "why": cap.get("why") if capped else EVERY_ADDRESS_WHY.format(name=shown(offer["name"], 253)),
                      "reason": cap.get("reason", "") if capped else "name", "name": offer["name"],
                      "every_address": True})
    return extra


EVERY_ADDRESS_LABEL = "Allow the name at every address"
EVERY_ADDRESS_WHY = ("{name} at any address until this sandbox stops: the agent picks the address (not checked before "
                     "the connection); each connection must show the name's certificate")


def claimed_name(question):
    """The host name a connection QUESTION names (its TLS server name or the Host of plain HTTP: the agent's claim,
    never proof), lower case, or None (a bare address)."""
    if not isinstance(question, dict) or question.get("kind") != "connect":
        return None
    host = question.get("host")
    host = host.lower().rstrip(".") if isinstance(host, str) else None
    return host if host and HOST.fullmatch(host) and not TCP.fullmatch(host) and \
        not re.fullmatch(r"[0-9.]+", host) else None


def domain_levels(name):
    """The domains a release from a question may name for NAME ("The domain D and every name below it"): its parents
    from the nearest to its registrable domain - for a.b.cdn.example.com b.cdn.example.com, cdn.example.com,
    example.com -, or NAME itself where it is a registrable domain (example.com). Never a public suffix or anything at
    or above one (co.uk, github.io), never a top-level domain; a level below a shared service (myname.github.io: anyone
    can rent a name below github.io) is offered with its risk, asked first, as --allow-shared-wildcard is. [{"domain",
    "shared": the shared suffix or None}], [] for a name without such a level (or while the public suffix list cannot
    be read: every wildcard is refused then)."""
    name = str(name or "").lower().rstrip(".")
    if not HOST.fullmatch(name) or "_" in name:
        return []
    r = runtime()
    try:
        listed = r.PublicSuffixList.load()
    except ValueError:
        return []
    labels = name.split(".")
    levels = []
    for start in range(1, len(labels) - 1):
        domain = ".".join(labels[start:])
        if listed is not None and listed.public(domain):
            break  # (github.io itself: a public suffix of the list's PRIVATE section)
        try:
            _, shared = r.wildcard_reach("*." + domain)
        except ValueError:
            break  # a registry's public suffix at or below it (co.uk), a top-level domain
        levels.append({"domain": domain, "shared": shared})
    if not levels and len(labels) >= 2:
        public = listed is not None and listed.public(name)
        try:
            _, shared = r.wildcard_reach("*." + name)
        except ValueError:
            return []
        if not public:
            levels.append({"domain": name, "shared": shared})
    return levels


def default_domain(name):
    """The domain `approvals allow ID --domain` releases without a value: NAME's registrable domain (the widest of
    domain_levels), or None."""
    levels = domain_levels(name)
    return levels[-1]["domain"] if levels else None


ORDINAL_ENDS = {1: "st", 2: "nd", 3: "rd"}


def ordinal(number):
    """2nd, 3rd, 4th, 11th, 21st."""
    number = int(number)
    end = "th" if 10 <= number % 100 <= 20 else ORDINAL_ENDS.get(number % 10, "th")
    return f"{number}{end}"


def again_of(question):
    """{"name", "count", "addresses"?, "here"?, "address_only"?, "released"?, "allowed"?} of a connection QUESTION about
    a name the run asked about before, or whose name is released or was allowed in another question (the supervisor's
    "again": COUNT its number for the name, ADDRESSES the destinations asked for it, HERE its number at its own
    destination - an older sandbox-ai's has COUNT only), else None."""
    again = question.get("again") if isinstance(question, dict) and question.get("kind") == "connect" else None
    if not isinstance(again, dict) or not isinstance(again.get("name"), str) or not HOST.fullmatch(again["name"]):
        return None

    def number(key):
        value = again.get(key)
        return value if isinstance(value, int) and not isinstance(value, bool) and 0 < value < 10 ** 6 else None
    return {"name": again["name"], "count": number("count") or 1,
            **{key: number(key) for key in ("addresses", "here") if number(key)},
            **({"address_only": True} if again.get("address_only") is True else {}),
            **({"released": shown(again["released"], 260)} if isinstance(again.get("released"), str) else {}),
            **({"allowed": True} if again.get("allowed") is True else {})}


DNS_HINT_NAMES = 3  # names of the run's DNS a question names (the supervisor's SYN_HINT_NAMES)


def dns_hint_of(question):
    """{"names": [NAME, ...], "more": N} of a connection QUESTION for an address the run's own DNS answered lately (the
    supervisor's "dns_hint": the SYN gate's question), the names escaped (the agent chose them), else None."""
    hint = question.get("dns_hint") if isinstance(question, dict) and question.get("kind") == "connect" else None
    names = hint.get("names") if isinstance(hint, dict) else None
    more = hint.get("more", 0) if isinstance(hint, dict) else 0
    if not isinstance(names, list) or not 0 < len(names) <= DNS_HINT_NAMES or \
            not all(isinstance(name, str) and name for name in names) or not isinstance(more, int) or \
            isinstance(more, bool) or not 0 <= more < 10 ** 6:
        return None
    return {"names": [shown(name, 253) for name in names], "more": more}


def ports_note(question):
    """"; N ports of this address wait (22, 80, 443 and N more): the answer covers these, not the scan's next ones"
    for the SYN gate's question for an address ("ports", runtime.SynWatch: a scan), else "" - read as "every port", it
    was asked again for each next batch (user 2026-12-21): every port is Every port of ADDRESS (allow --address)."""
    ports = question.get("ports") if isinstance(question, dict) and question.get("kind") == "connect" else None
    if not isinstance(ports, list) or len(ports) < 2 or not all(
            isinstance(port, int) and not isinstance(port, bool) for port in ports):
        return ""
    shown_ports = ", ".join(str(port) for port in ports[:12])
    more = f" and {len(ports) - 12} more" if len(ports) > 12 else ""
    return (f"; {len(ports)} ports of this address wait ({shown_ports}{more}): the answer covers these, not the scan's "
            "next ones (every port of the address: allow --address)")


def dns_hint_note(question):
    """"; from this run's DNS: A, B and N more (a hint, not a proof)" for a connection question whose address the run's
    own DNS answered for lately (dns_hint_of), else "". The names are the agent's own choice of what to look up: the
    answer opens the address and port, and the name the connection asks for is judged when it arrives."""
    hint = dns_hint_of(question)
    if hint is None:
        return ""
    more = f" and {hint['more']} more" if hint["more"] else ""
    return f"; from this run's DNS: {', '.join(hint['names'])}{more} (a hint, not a proof)"


def again_note(question):
    """"; NAME again, at another address: use Allow the name to end these questions (the 2nd address for this name)"
    for a question about a name asked about before (again_of) - "again at this address" where the same destination was
    asked before; a port a released name does not open says its address has to be allowed; a released name whose
    address did not prove to be it says that instead. "" otherwise."""
    again = again_of(question)
    if again is None:
        return ""
    name = shown(again["name"], 253)
    every = (name_offer(question) or {}).get("every_address") is True
    if again.get("released"):
        text = f"; {name} again, at an address that did not prove to be it (the name is released)" + (
            ": use Allow the name at every address to end these questions" if every else "")
        return text + (f" (the {ordinal(again['count'])} question for this name)" if again["count"] >= 2 else "")
    here = again.get("here", 1)
    where = "again at this address" if here >= 2 else "again, at another address"
    by_address = again.get("address_only") or question.get("port") not in (None, 443) or \
        question.get("protocol") in ("udp", "quic")
    how = "a name opens HTTPS (port 443) only, so this address has to be allowed itself" if by_address else \
        "use Allow the name at every address to end these questions" if every else \
        "use Allow the name to end these questions"
    if "here" not in again:  # (an older sandbox-ai's: its questions for the name counted, whatever the address)
        count = f" (the {ordinal(again['count'])} question for this name)" if again["count"] >= 2 else ""
    elif here >= 2:
        count = f" (the {ordinal(here)} question for it at this address)"
    else:
        count = f" (the {ordinal(again['addresses'])} address for this name)" if again.get("addresses", 1) >= 2 else ""
    return f"; {name} {where}: {how}{count}"


_pins = []


def noun_of(kind):
    """What the entries of an MCP list of KIND (an mcp-tools question's "list") are called."""
    return {"prompts": "prompt", "resources": "resource", "resourceTemplates": "resource template",
            "instructions": "server instruction"}.get(kind, "tool")


_packages = []


def packages_module():
    """packages.py: the package guard's allow-list (an "Allow always" of a package question: every project)."""
    if not _packages:
        spec = importlib.util.spec_from_file_location("sandbox_ai_packages_for_approvals", HERE / "packages.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _packages.append(loaded)
    return _packages[0]


def pins_module():
    """mcp_pins.py: the MCP tool definitions pinned per project (an "Allow always" of an mcp-tools question)."""
    if not _pins:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_pins_for_approvals", HERE / "mcp_pins.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _pins.append(loaded)
    return _pins[0]


_bench = []


def bench_module():
    """bench.py: the workbench (--service bench) - its package mirrors, offered in one step in a question of its run."""
    if not _bench:
        spec = importlib.util.spec_from_file_location("sandbox_ai_bench_for_approvals", HERE / "bench.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _bench.append(loaded)
    return _bench[0]


def mirrors_offer(question, record):
    """{"hosts", "sets"} of the package mirrors (bench.MIRRORS) an open question about one of them offers to allow for
    the run in one step - in a run with a workbench (--service bench), where the agent installs packages -, else
    None (approvals allow ID --mirrors; the app's and the web page's button)."""
    try:
        loaded = bench_module()
        if not loaded.mirror_question(question, record):
            return None
        return {"hosts": list(loaded.MIRROR_HOSTS), "sets": loaded.mirrors_text()}
    except Exception:  # noqa: BLE001 - an offer, never a reason a question is not listed
        return None


def approved_file():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "approved.json"


def approved_for(workspace, blocked=False):
    """{"hosts": [...], "tcp": ["IP:PORT", ...]} always allowed for the project WORKSPACE (BLOCKED: always
    blocked: refused at once, without a question)."""
    try:
        data = json.loads(approved_file().read_text())
    except (OSError, ValueError, RecursionError):
        return {"hosts": [], "tcp": []}
    entry = data.get(str(Path(workspace).resolve())) if isinstance(data, dict) else None
    if not isinstance(entry, dict):
        return {"hosts": [], "tcp": []}
    prefix = "blocked_" if blocked else ""
    hosts = [h for h in entry.get(prefix + "hosts", []) if isinstance(h, str) and HOST.fullmatch(h)]
    tcp = [t for t in entry.get(prefix + "tcp", []) if isinstance(t, str) and valid_tcp(t)]
    return {"hosts": hosts, "tcp": tcp}


def blocked_for(workspace):
    return approved_for(workspace, blocked=True)


def privacy_question(question):
    """QUESTION is about privacy warnings in a write (runtime.publish_request: kind http, the "privacy" details)."""
    return isinstance(question, dict) and question.get("kind") == "http" and isinstance(question.get("privacy"), dict) \
        and question.get("ruleset") == "privacy-check"


def privacy_entries(question):
    """What "Allow always" of the privacy question QUESTION remembers (privacy:RULE@HOST, runtime.PRIVACY_ENTRY: each
    warning's rule id to the question's host), or [] when one cannot be named."""
    privacy = question.get("privacy") if isinstance(question, dict) else None
    values = privacy.get("remember") if isinstance(privacy, dict) else None
    if not isinstance(values, list) or not values or not all(privacy_entry_valid(v) for v in values):
        return []
    host = str(privacy.get("host") or "")
    return list(dict.fromkeys(v for v in values)) if all(v.rsplit("@", 1)[1] == host for v in values) else []


def privacy_entry_valid(value):
    """VALUE names a privacy warning allowed always (privacy:RULE@HOST, runtime.PRIVACY_ENTRY)."""
    return isinstance(value, str) and runtime().PRIVACY_ENTRY.fullmatch(value) is not None


def privacy_for(workspace):
    """The privacy warnings allowed always for the project WORKSPACE (privacy:RULE@HOST): the run's broker lets a write
    whose warnings are all of them through without a question."""
    try:
        data = json.loads(approved_file().read_text())
    except (OSError, ValueError, RecursionError):
        return []
    entry = data.get(str(Path(workspace).resolve())) if isinstance(data, dict) else None
    values = entry.get("privacy_warnings") if isinstance(entry, dict) and \
        isinstance(entry.get("privacy_warnings"), list) else []
    return [v for v in values if privacy_entry_valid(v)]


def push_question(question):
    """QUESTION is about a push with privacy warnings that names what "Allow always" would remember (runtime.push_details:
    its "push" part's valid "remember" entries)."""
    return isinstance(question, dict) and question.get("kind") == "push" and bool(push_entries(question))


def push_entry_valid(value):
    """VALUE names a push's warning allowed always (push:RULE@REPOSITORY, runtime.PUSH_ENTRY)."""
    return isinstance(value, str) and runtime().PUSH_ENTRY.fullmatch(value) is not None


def push_entries(question):
    """What "Allow always" of the push question QUESTION remembers (push:RULE@REPOSITORY, runtime.PUSH_ENTRY: each
    warning's rule id for the one repository pushed to), or [] when it names none exactly: no rule, an entry that is no
    entry, entries of several repositories, or a repository that is not the question's own URL normalized (the
    host's check of what the supervisor wrote - it is compared with the question's url, not trusted)."""
    push = question.get("push") if isinstance(question, dict) and question.get("kind") == "push" else None
    values = push.get("remember") if isinstance(push, dict) else None
    if not isinstance(values, list) or not values or len(values) > 64 or not all(push_entry_valid(v) for v in values):
        return []
    repository = runtime().push_repository(question.get("url"))
    if repository is None or any(v.split("@", 1)[1] != repository for v in values):
        return []
    return list(dict.fromkeys(values))


def push_for(workspace):
    """The pushes' warnings allowed always for the project WORKSPACE (push:RULE@REPOSITORY): the run's broker lets a
    push whose warnings are all of them through without a question."""
    try:
        data = json.loads(approved_file().read_text())
    except (OSError, ValueError, RecursionError):
        return []
    entry = data.get(str(Path(workspace).resolve())) if isinstance(data, dict) else None
    values = entry.get("push_warnings") if isinstance(entry, dict) and isinstance(entry.get("push_warnings"), list) \
        else []
    return [v for v in values if push_entry_valid(v)]


def request_entry(value):
    """Whether VALUE names a server's request "Allow always" remembered (runtime.MCP_REQUEST_ENTRY: mcp:SERVER:METHOD
    or mcp:SERVER:METHOD@HOST)."""
    return isinstance(value, str) and runtime().MCP_REQUEST_ENTRY.fullmatch(value) is not None


def requests_for(workspace, server=None):
    """The server requests allowed always for the project WORKSPACE ("mcp:SERVER:METHOD[@HOST]"; SERVER's only when
    given): the run's relay lets them through where no rule decides (runtime.McpGateway.decide_request)."""
    try:
        data = json.loads(approved_file().read_text())
    except (OSError, ValueError, RecursionError):
        return []
    entry = data.get(str(Path(workspace).resolve())) if isinstance(data, dict) else None
    values = entry.get("mcp_requests") if isinstance(entry, dict) and isinstance(entry.get("mcp_requests"), list) else []
    return [v for v in values if request_entry(v) and (server is None or v.split(":", 2)[1] == server)]


EGRESS_ENTRY = LazyRegex(r"egress:([A-Za-z0-9][A-Za-z0-9_.-]{0,63}):((?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)+"
                         r"[a-z0-9-]{1,63}|\[[0-9a-f:.]{2,45}\]|[0-9.]{7,15}):([0-9]{1,5})")


def egress_entry(server, subject, port):
    """The entry "Allow always" keeps for an MCP server's destination (egress:SERVER:NAME-or-ADDRESS:PORT; an IPv6
    address in brackets)."""
    return f"egress:{server}:{f'[{subject}]' if ':' in str(subject) else subject}:{port}"


def egress_entry_valid(value):
    found = EGRESS_ENTRY.fullmatch(value) if isinstance(value, str) else None
    return found is not None and 1 <= int(found.group(3)) <= 65535


def egress_for(workspace, server=None):
    """The destinations of MCP servers allowed always for the project WORKSPACE ("egress:SERVER:NAME:PORT"; SERVER's
    only when given): a server of the session whose start has this project reaches them without a question (the
    server's network is its session's: mcp_session_egress.py)."""
    try:
        data = json.loads(approved_file().read_text())
    except (OSError, ValueError, RecursionError):
        return []
    entry = data.get(str(Path(workspace).resolve())) if isinstance(data, dict) else None
    values = entry.get("mcp_egress") if isinstance(entry, dict) and isinstance(entry.get("mcp_egress"), list) else []
    return [v for v in values if egress_entry_valid(v) and (server is None or v.split(":", 2)[1] == server)]


def valid_tcp(value):
    if not TCP.fullmatch(value):
        return False
    address, port = value.rsplit(":", 1)
    try:
        ipaddress.ip_address(address.strip("[]"))
    except ValueError:
        return False
    return 1 <= int(port) <= 65535


def read_store(path):
    """The approvals store PATH as a dict, to be written back: none, or an empty one, is {}. A store that cannot
    be read is never written over: unreadable (permissions, I/O), OSError; damaged (not JSON, not an object), it
    is kept aside as approved.json.damaged-TIME - every earlier answer stays in it - and said, and {} begun anew."""
    try:
        text = path.read_text()
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise OSError(exc.errno, f"{path} could not be read ({exc.strerror or exc}): left as it is, nothing "
                                 "remembered or forgotten") from exc
    if not text.strip():
        return {}
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        data = None
    if isinstance(data, dict):
        return data
    aside = path.with_name(f"{path.name}.damaged-{time.strftime('%Y%m%dT%H%M%S')}-{os.getpid()}")
    os.rename(path, aside)
    with contextlib.suppress(OSError):
        aside.chmod(0o600)
    said = (f"{path} could not be read (not a JSON object): kept as {aside.name} beside it, with every answer "
            "remembered in it; a new one is begun (copy entries back from it by hand, or `sandbox-ai approvals "
            "remembered` lists what is new)")
    LOG.warning("approvals", said)
    print(f"sandbox-ai: warning: {shown(said, 1000)}", file=sys.stderr)
    return {}


@contextlib.contextmanager
def approved_store():
    """The approvals store, read and written under a lock: remember and forget at the same time (an answer in
    one terminal, Forget in the app) must not lose or resurrect an entry."""
    path = approved_file()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(path.with_name(".approved.lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = read_store(path)
        yield data
        temporary = path.with_name(f".approved.{os.getpid()}.json")
        temporary.write_text(json.dumps(data, indent=2))
        temporary.chmod(0o600)
        os.replace(temporary, path)


def remember(workspace, host=None, tcp=None, blocked=False, details=None, mcp_request=None, privacy=None, push=None,
             mcp_egress=None):
    with approved_store() as data:
        remember_in(data, workspace, host, tcp, blocked, details, mcp_request, privacy, push, mcp_egress)


def detail_key(field, value):
    """The key of an entry's details: "hosts:NAME", "blocked_tcp:IP:PORT", ..."""
    return f"{field}:{value}"


def project_entry(data, workspace):
    """The entry of WORKSPACE's project in the approved.json DATA, made where there is none - and where a damaged file
    has anything else there (a hand edit, a list): remembering raised AttributeError, after the sandbox had applied the
    answer, and the human was told nothing (review 2026-12-02 r1-5)."""
    key = str(Path(workspace).resolve())
    if not isinstance(data.get(key), dict):
        data[key] = {"hosts": [], "tcp": []}
    return data[key]


def kept_list(entry, field):
    """ENTRY's list FIELD, made (or made again in place of anything that is no list)."""
    if not isinstance(entry.get(field), list):
        entry[field] = []
    return entry[field]


def remember_in(data, workspace, host=None, tcp=None, blocked=False, details=None, mcp_request=None, privacy=None,
                push=None, mcp_egress=None):
    """Remember HOST or TCP as allowed (or, BLOCKED, as blocked) always for WORKSPACE; one excludes the other.
    MCP_REQUEST: a server's request allowed always ("mcp:SERVER:METHOD[@HOST]", never blocked). PRIVACY: privacy
    warnings allowed always (a list of privacy:RULE@HOST, never blocked). PUSH: a push's warnings allowed always (a list
    of push:RULE@REPOSITORY, never blocked: one repository's, one rule each). DETAILS ({"added", "question", "kind",
    "verified", "destination", "why"}) say where it came from. MCP_EGRESS: a destination of an MCP server allowed
    always (egress_entry; never blocked)."""
    if mcp_egress is not None:
        if not egress_entry_valid(mcp_egress) or blocked:
            raise ValueError(f"not an MCP server's destination to remember: {shown(mcp_egress)}")
        entry = project_entry(data, workspace)
        values = kept_list(entry, "mcp_egress")
        if mcp_egress not in values:
            values.append(mcp_egress)
        notes = entry.get("details")
        if not isinstance(notes, dict):
            notes = entry["details"] = {}
        notes[detail_key("mcp_egress", mcp_egress)] = {
            "added": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **(details or {})}
        return
    if push is not None:
        values = list(push) if isinstance(push, (list, tuple)) else [push]
        if blocked or not values or not all(push_entry_valid(v) for v in values):
            raise ValueError(f"not a push warning to remember: {shown(values)}")
        entry = project_entry(data, workspace)
        kept = kept_list(entry, "push_warnings")
        notes = entry.get("details")
        if not isinstance(notes, dict):
            notes = entry["details"] = {}
        for value in values:
            if value not in kept:
                kept.append(value)
            notes[detail_key("push_warnings", value)] = {
                "added": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **(details or {})}
        return
    if privacy is not None:
        values = list(privacy) if isinstance(privacy, (list, tuple)) else [privacy]
        if blocked or not values or not all(privacy_entry_valid(v) for v in values):
            raise ValueError(f"not a privacy warning to remember: {shown(values)}")
        entry = project_entry(data, workspace)
        kept = kept_list(entry, "privacy_warnings")
        notes = entry.get("details")
        if not isinstance(notes, dict):
            notes = entry["details"] = {}
        for value in values:
            if value not in kept:
                kept.append(value)
            notes[detail_key("privacy_warnings", value)] = {
                "added": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **(details or {})}
        return
    if mcp_request is not None:
        if not request_entry(mcp_request) or blocked:
            raise ValueError(f"not a server request to remember: {shown(mcp_request)}")
        entry = project_entry(data, workspace)
        values = kept_list(entry, "mcp_requests")
        if mcp_request not in values:
            values.append(mcp_request)
        notes = entry.get("details")
        if not isinstance(notes, dict):
            notes = entry["details"] = {}
        notes[detail_key("mcp_requests", mcp_request)] = {
            "added": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **(details or {})}
        return
    if host is not None and not HOST.fullmatch(host):
        raise ValueError(f"not a host name to remember: {shown(host)}")
    if tcp is not None and not valid_tcp(tcp):
        raise ValueError(f"not an address to remember: {shown(tcp)}")
    entry = project_entry(data, workspace)
    keep, drop = ("blocked_", "") if blocked else ("", "blocked_")
    notes = entry.get("details")
    if not isinstance(notes, dict):
        notes = entry["details"] = {}
    for field, value in (("hosts", host), ("tcp", tcp)):
        if value:
            values = kept_list(entry, keep + field)
            if value not in values:
                values.append(value)
            if isinstance(entry.get(drop + field), list) and value in entry[drop + field]:
                entry[drop + field] = [v for v in entry[drop + field] if v != value]
                notes.pop(detail_key(drop + field, value), None)
            notes[detail_key(keep + field, value)] = {"added": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                                      **(details or {})}


def remembered():
    """{project: {"hosts": [...], "tcp": [...], "blocked_hosts", "blocked_tcp", "details"}} of everything approved
    or blocked "always" (valid entries only); details: {"hosts:NAME": {"added", "question", ...}} where known."""
    try:
        data = json.loads(approved_file().read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    result = {}
    for project in sorted(data) if isinstance(data, dict) else []:
        entry, blocked, asked = approved_for(project), blocked_for(project), requests_for(project)
        warnings, domains, pushes = privacy_for(project), kept_domains_for(project), push_for(project)
        egress = egress_for(project)
        if entry["hosts"] or entry["tcp"] or blocked["hosts"] or blocked["tcp"] or asked or warnings or domains \
                or pushes or egress:
            known = data[project].get("details") if isinstance(data[project], dict) else None
            listed = {detail_key(field, value) for field, values in (
                ("hosts", entry["hosts"]), ("tcp", entry["tcp"]), ("blocked_hosts", blocked["hosts"]),
                ("blocked_tcp", blocked["tcp"]), ("mcp_requests", asked), ("privacy_warnings", warnings),
                ("push_warnings", pushes), ("kept_domains", domains), ("mcp_egress", egress))
                for value in values}
            details = {key: value for key, value in (known.items() if isinstance(known, dict) else [])
                       if key in listed and isinstance(value, dict)}
            result[project] = {**entry, "blocked_hosts": blocked["hosts"], "blocked_tcp": blocked["tcp"],
                               "mcp_requests": asked, "privacy_warnings": warnings, "push_warnings": pushes,
                               **({"mcp_egress": egress} if egress else {}),
                               **({"kept_domains": domains} if domains else {}), "details": details}
    return result


DOMAIN_ENTRY = LazyRegex(r"domain:((?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{1,63})")


def kept_domains_for(workspace):
    """["domain:D", ...]: the domains released "always" from a question of the project WORKSPACE (approvals allow ID
    --domain --scope always): kept in its project file as --allow-domain D, recorded here so that remembered lists
    them and forget takes them out again."""
    try:
        data = json.loads(approved_file().read_text())
    except (OSError, ValueError, RecursionError):
        return []
    entry = data.get(str(Path(workspace).resolve())) if isinstance(data, dict) else None
    values = entry.get("kept_domains") if isinstance(entry, dict) else None
    return [v for v in values if isinstance(v, str) and DOMAIN_ENTRY.fullmatch(v)] if isinstance(values, list) else []


def remember_domain(workspace, domain, details=None):
    """Record "domain:DOMAIN" as kept in WORKSPACE's project file from a question (kept_domains_for)."""
    value = f"domain:{domain}"
    if not DOMAIN_ENTRY.fullmatch(value):
        raise ValueError(f"not a domain to remember: {shown(domain)}")
    with approved_store() as data:
        entry = project_entry(data, workspace)
        kept = kept_list(entry, "kept_domains")
        if value not in kept:
            kept.append(value)
        notes = entry.get("details")
        if not isinstance(notes, dict):
            notes = entry["details"] = {}
        notes[detail_key("kept_domains", value)] = {"added": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                                    **(details or {})}


def origin_of(details, field="tcp"):
    """What the entry of FIELD (hosts, tcp, blocked_...) is and where it came from, for `remembered`: "name,
    verified by its certificate; added TIME from question ID (connect to IP:PORT)"; what came from a question
    is escaped (see shown)."""
    kind = "name" if field.endswith("hosts") else "MCP server request" if field == "mcp_requests" else \
        "privacy warning" if field == "privacy_warnings" else \
        "push to a repository with a privacy warning" if field == "push_warnings" else \
        "domain and every name below it, kept in the project file (--allow-domain)" if field == "kept_domains" else \
        "address"
    if not isinstance(details, dict) or not details:
        return f"{kind}; added before sandbox-ai kept details"
    what = {"certificate": "name, verified by its certificate", "pinned": "name, pinned by sandbox-ai",
            "lookup": "name, from a lookup question",
            "name": "name, allowed as a name from a connection question"}.get(details.get("verified"), kind)
    if details.get("why"):
        what += f" ({shown(details['why'], 200)})"
    text = f"{what}; added {shown(details.get('added', '?'), 40)}"
    if details.get("question"):
        text += f" from question {shown(details['question'], 40)}"
        if details.get("asked"):
            text += f" ({shown(details['asked'], 300)})"
    return text


def forget(project, value):
    """Remove VALUE (a host name, IP:PORT or a server's request mcp:SERVER:METHOD[@HOST]) from what PROJECT has
    approved "always"; True if it was there. "domain:D" (a domain released always from a question): --allow-domain D
    taken out of the project's trusted .sandbox-ai.json (net.drop_from_project; ValueError while that file is not
    what you trusted - nothing changes then), and its record here.
    Running sandboxes keep what they loaded at their start until they end (`sandbox-ai net revoke`)."""
    key = str(Path(project).expanduser().resolve())
    domain = DOMAIN_ENTRY.fullmatch(value) if isinstance(value, str) else None
    dropped = bool(net().drop_from_project(key, domain.group(1))) if domain else False
    with approved_store() as data:
        entry = data.get(key)
        if not isinstance(entry, dict):
            return dropped
        found = dropped
        fields = ("hosts", "tcp", "blocked_hosts", "blocked_tcp", "mcp_requests", "privacy_warnings", "push_warnings",
                  "kept_domains", "mcp_egress")
        for field in fields:
            values = entry.get(field) if isinstance(entry.get(field), list) else []
            if value in values:
                entry[field] = [v for v in values if v != value]
                if isinstance(entry.get("details"), dict):
                    entry["details"].pop(detail_key(field, value), None)
                found = True
        if not any(entry.get(field) for field in fields):
            del data[key]
        return found


DETAILS_LIMIT = (64 << 10) + 512  # bytes of a question's details shown (runtime.FULL_ARGUMENTS_LIMIT and its marker)
DETAILS_KINDS = ("mcp", "tool", "bridge", "mcp-tools")  # questions whose details carry the call's arguments in full
# ("arguments_full"; a bridge's write: the diff; an MCP server's changed tool definitions: before and after)


def shown_lines(value, limit=DETAILS_LIMIT):
    """VALUE as text of several lines that may be printed: its line breaks kept, every other character that is not
    printable (controls, a bidi override, a zero-width space, a lone surrogate) as its JSON escape - in JSON text the
    same value, and nothing that reorders or hides what you read - at most LIMIT bytes of it, with a line that says
    how much more there was (never cut silently)."""
    text = str(value)
    data = text.encode("utf-8", "surrogatepass")
    more = 0
    if len(data) > limit:
        text = data[:limit].decode("utf-8", "ignore")
        more = len(data) - len(text.encode("utf-8", "surrogatepass"))

    def escaped(c):
        code = ord(c)
        if code <= 0xFFFF:
            return f"\\u{code:04x}"
        code -= 0x10000
        return f"\\u{0xD800 + (code >> 10):04x}\\u{0xDC00 + (code & 0x3FF):04x}"
    if not text.replace("\n", "").isprintable():
        text = "".join(c if c == "\n" or c.isprintable() else escaped(c) for c in text)
    return text + (f"\n... truncated here: {more} more bytes" if more else "")


def question_details(question):
    """The details of QUESTION the human reads before an answer, or "": for a tool call its arguments in full,
    pretty-printed JSON exactly as the call will send them (the sandbox's runtime.full_arguments: credentials
    redacted, beyond 64 KiB a line that says how much more), shown escaped (shown_lines)."""
    if not isinstance(question, dict) or question.get("kind") not in DETAILS_KINDS:
        return ""
    full = question.get("arguments_full")
    return shown_lines(full) if isinstance(full, str) else ""


def arguments_whole(question):
    """QUESTION's line (what) shows its call's arguments whole, as its details do: its short form is at most the 300
    characters the line shows and the same JSON as the details. True for a question without details (one of another
    kind, or of an older sandbox-ai, which has nothing more to show)."""
    full = question.get("arguments_full") if isinstance(question, dict) else None
    if not isinstance(full, str) or question.get("kind") not in DETAILS_KINDS:
        return True
    short = question.get("arguments")
    if not isinstance(short, str) or len(shown(short, 2 * DETAILS_LIMIT)) > 300:
        return False
    try:
        return json.loads(short) == json.loads(full)
    except (ValueError, RecursionError):
        return False


def mcp_runs(state_root=None):
    """{"mcp-NAME": record} of the MCP servers that can ask (an approvals directory in their state directory);
    a record names the directory as a run's does, so listing and answering work alike."""
    root = Path(state_root or os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "mcp"
    try:
        servers = sorted(path for path in root.iterdir() if (path / "approvals").is_dir())
    except OSError:
        return {}
    return {f"mcp-{path.name}": {"directory": str(path), "run": f"mcp-{path.name}", "mcp": path.name}
            for path in servers}


def asking_runs():
    """[(name, record)] of everything that asks: the running sandboxes, the MCP servers' state directories and the
    session bridges. A list, not a dict: an MCP server's own sandbox registers as run mcp-NAME (its proxy asks into
    that run's folder) and its state directory is mcp-NAME too (its gateway's tool-call questions) - merged into one
    dict, the second hid the first, and `approvals allow` answered none of the run's questions (the user, 2026-11-29:
    "no open question 1795961618-347965308-6" for every http question of mcp-search). The same folder once."""
    found, seen = [], set()
    for name, record in (*net().running().items(), *mcp_runs().items(), *bridge_runs().items()):
        folder = os.path.realpath(str(record.get("directory") or ""))
        if folder not in seen:
            seen.add(folder)
            found.append((name, record))
    return found


def bridge_runs(state_root=None):
    """{"bridge-ID": record} of the session bridges (sandbox-ai bridge) whose broker asks: their approvals directory
    (questions of kind bridge: a call across a bridge, every write with its diff), named as a run's is."""
    root = Path(state_root or os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / \
        "bridges"
    try:
        found = sorted(path for path in root.iterdir() if re.fullmatch(r"[0-9a-f]{8}", path.name)
                       and (path / "approvals").is_dir() and bridge_asks(path))
    except OSError:
        return {}
    return {f"bridge-{path.name}": {"directory": str(path), "run": f"bridge-{path.name}", "bridge": path.name}
            for path in found}


def bridge_asks(path):
    """The bridge in PATH can still be waiting for an answer: its record says it lives and its broker runs. A
    question of a broker that ended without answering it (killed, the machine restarted) waits for no one."""
    try:
        data = json.loads((path / "bridge.json").read_text())
    except (OSError, ValueError, RecursionError):
        return False
    if not isinstance(data, dict):
        return False  # (a damaged record: no broker of it asks; bridge list says it is damaged)
    pid = data.get("broker_pid")
    if data.get("state") not in ("starting", "active", "suspended") or not isinstance(pid, int) or \
            isinstance(pid, bool) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        pass  # (another user's process of that number: not ours to judge)
    return True


def orphan_questions():
    """questions() of the orphaned runs (their supervisor on the host gone, their pod running on: net.orphaned_runs,
    each record with "orphaned" and "orphaned_why"): for what shows them (approvals list) and a deny - never for what
    answers questions on its own."""
    runs = net().orphaned_runs()
    return questions(runs, late=True) if runs else []


STATES = ("open", "allowed", "refused", "timeout")  # what `approvals list --state` filters by (and "all")
NOT_ANSWERED = "not answered yet"  # the start of runtime.NOT_ANSWERED: a try refused, its question still open


def question_state(path):
    """The supervisor's word on the open question PATH ({ID}.json): {"state": "open"|"timeout", "time", ...} of its
    {ID}.state (written when nobody answered in time, and again when a later try waits for it once more), or {}."""
    try:
        state = json.loads(path.with_suffix(".state").read_text()[:4096])
    except (OSError, ValueError, RecursionError):
        return {}
    return state if isinstance(state, dict) and state.get("state") in ("open", "timeout") else {}


def result_state(result):
    """allowed, refused or timeout (an older sandbox's refusal of a question nobody answered) of an answer's RESULT."""
    if result.get("decision") == "allow":
        return "allowed"
    reason = str(result.get("reason") or "")
    if reason.startswith(("no answer", NOT_ANSWERED)):
        return "timeout"
    return "refused"


def answered_at(path):
    """When the answer in PATH (a question's .done, or its .answer not yet applied) was given, as the questions' own
    times are written (2026-12-01T10:00:00Z): the file's modification time - the answer is the last thing written to
    it, and a decision changed later (allow|deny ID, ask-again ID: mark_changed) writes it again, which is an answer
    too. The question's own "time" is when it was ASKED, which says nothing of when it was answered (the user,
    2026-12-01: the Allowed tab "in a strange order"). None when it cannot be read."""
    try:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(path.stat().st_mtime))
    except (OSError, ValueError, OverflowError):
        return None


# The answers a listing could not read although they were written just now (questions): their writer created the
# file and has not written it yet (open, then write - a moment a look can fall into). watched_list looks again instead
# of answering with what it read: an empty answer read as "refused", or the right one only at its next full listing.
UNSETTLED = threading.local()
ANSWER_WRITING_SECONDS = 5


def answer_unsettled(path):
    """Note PATH (an answer's file a listing could not read) for watched_list (UNSETTLED) if it was written just now."""
    found = getattr(UNSETTLED, "paths", None)
    if found is None:
        return
    with contextlib.suppress(OSError):
        if time.time() - path.stat().st_mtime < ANSWER_WRITING_SECONDS:
            found.append(str(path))


def questions(runs=None, answered=False, late=False):
    """[(run, record, question)] of the running sandboxes, MCP servers and bridges: the open ones (a try waits for
    the answer); LATE: also those nobody answered in time, still answerable ("state": "timeout"); ANSWERED: every
    question, the answered ones with their "result". Each question carries its "state" (STATES). RUNS: {name: record},
    or [(name, record)] as asking_runs gives them (two folders that ask under one name)."""
    found = []
    for name, record in (asking_runs() if runs is None else runs.items() if isinstance(runs, dict) else runs):
        directory = Path(record["directory"]) / "approvals"
        try:
            with os.scandir(directory) as scan:  # (one listing: which questions have an answer is read from it)
                entries = list(scan)
        except OSError:
            continue
        files = sorted(entry.name for entry in entries if entry.name.endswith(".json"))
        # The answers (a link is confirmed by exists(): a dangling one is no answer; anything else listed is there).
        answers = {entry.name for entry in entries if entry.name.endswith((".done", ".answer"))
                   and (not entry.is_symlink() or os.path.exists(entry.path))}
        for file_name in files:
            stem = file_name[:-5]
            if not ID.fullmatch(stem):
                continue
            # A question with an answer is skipped before its file is read when only the open ones are asked for.
            if not answered and (stem + ".done" in answers or stem + ".answer" in answers):
                continue
            path = directory / file_name
            try:
                question = json.loads(path.read_text())
            except (OSError, ValueError, RecursionError):
                continue
            if not isinstance(question, dict):
                continue
            done = path.with_suffix(".done")
            if stem + ".done" in answers:
                if not answered:
                    continue
                try:
                    question["result"] = json.loads(done.read_text())
                except (OSError, ValueError, RecursionError):
                    answer_unsettled(done)
                result = question.get("result") if isinstance(question.get("result"), dict) else {}
                question["state"] = result_state(result)
                question["answered"] = answered_at(done)
            elif stem + ".answer" in answers:
                if not answered:
                    continue
                try:  # answered, the sandbox not yet done with it: listed by the answer given
                    given = json.loads(path.with_suffix(".answer").read_text())
                except (OSError, ValueError, RecursionError):
                    given = {}
                    answer_unsettled(path.with_suffix(".answer"))
                given = given if isinstance(given, dict) else {}
                question["state"] = "allowed" if given.get("decision") == "allow" else "refused"
                question["result"] = {k: given.get(k) for k in ("decision", "scope")} | {"reason": "answered"}
                question["applying"] = True
                question["answered"] = answered_at(path.with_suffix(".answer"))
            else:
                state = question_state(path) if question.get("kind") != "browser" else {}
                if state.get("state") == "timeout":
                    if not (late or answered):
                        continue
                    question["state"], question["timed_out"] = "timeout", state.get("time")
                    question["tries"] = state.get("tries")
                else:
                    question["state"] = "open"
                    if state.get("state") == "open" and isinstance(state.get("time"), str):
                        # Asked again (a later try waits for it): its countdown runs from then ("waiting_since");
                        # its "time" stays when it was asked first - the lists order by it, and a retry made an old
                        # question (its "Nth question for this name" too) look newer than those asked after it.
                        question["waiting_since"] = state["time"]
                        question["tries"] = state.get("tries")
            found.append((name, record, question))
    return found


PACKAGE_RULESET = "package-guard"  # runtime.PACKAGE_RULESET: the "ruleset" of the package guard's questions
MALICIOUS_ONCE = ("a known malicious package version is allowed for this one download at most, never for the run or "
                  "always")


def package_of(question):
    """The package of a question the package guard asks (kind "http", its "package": {"ecosystem", "name",
    "version", "age_days", "malicious", "new_name_days", "allow"}), or None."""
    package = question.get("package") if isinstance(question, dict) and question.get("kind") == "http" else None
    return package if isinstance(package, dict) and package.get("name") else None


# (runtime.PACKAGE_ECOSYSTEMS; a Go module path and a Maven groupId:artifactId may be longer than other names)
PACKAGE_SPEC = LazyRegex(r"(npm|pypi|crates|rubygems|nuget|packagist):[^\s@]{1,214}(?:@[^\s@]{1,128})?"
                         r"|(go|maven):[^\s@]{1,1024}(?:@[^\s@]{1,128})?|npm:@[^\s@]{1,214}@[^\s@]{1,128}")


def package_remembers(question):
    """What "Allow always" of the package question QUESTION remembers - its exact version in every project
    (ECOSYSTEM:NAME@VERSION: sandbox-ai packages allow SPEC --everywhere) -, or None: a known malicious version
    (never on an allow-list), a question without a version, a spec that is no plain one."""
    package = package_of(question)
    if not package or package.get("malicious") or not package.get("version") or not package.get("ecosystem"):
        return None
    spec = f"{package['ecosystem']}:{package['name']}@{package['version']}"
    return spec if PACKAGE_SPEC.fullmatch(spec) and spec.count("@") == (2 if spec.startswith("npm:@") else 1) \
        else None


def malicious_package(question):
    """QUESTION is about a download the package guard holds as a known malicious version (its advisory)."""
    package = package_of(question)
    return bool(package and package.get("malicious"))


def package_text(package):
    """What a package question asks, in one line: the package, its version, its age and the advisory. Everything
    the agent chose (the names in its request) is escaped."""
    days = lambda value: f"{value} day{'' if value == 1 else 's'} ago"  # noqa: E731
    number = lambda value: isinstance(value, int) and not isinstance(value, bool)  # noqa: E731
    text = f"download the {shown(package.get('ecosystem'), 10)} package {shown(package.get('name'), 214)}" + \
        (f" {shown(package['version'], 128)}" if package.get("version") else "") + \
        ("" if package.get("form") != "vcs" else " (its repository, not the module proxy: every version)"
         if package.get("ecosystem") == "go" else " (its repository, by Git: every version)") + ": "
    facts = []
    if package.get("malicious"):
        advisory = shown(package["malicious"], 64)
        # Where the verdict comes from: an advisory of osv.dev, or Datadog's malicious-software-packages-dataset.
        facts.append("KNOWN MALICIOUS (listed in Datadog's malicious-software-packages-dataset)"
                     if package.get("source") == "datadog" else
                     f"KNOWN MALICIOUS (advisory {advisory}, https://osv.dev/vulnerability/{advisory})")
    if package.get("malicious_checked") is False:
        facts.append("NOT looked up in the known malicious packages (" +
                     shown(package.get("unchecked") or "no list", 60) + ")")
    facts.append(f"released {days(package['age_days'])}" if number(package.get("age_days")) else "release age unknown")
    if number(package.get("new_name_days")):
        facts.append(f"first release {days(package['new_name_days'])}: possibly a hallucinated or slopsquatted name")
    text += ", ".join(facts)
    if package.get("malicious"):
        return text + "; an allow covers this one download"
    return text + (f"; for every run of the project: {shown(package['allow'], 300)}" if package.get("allow") else "")


SECRET_RULESET = "secret-guard"  # runtime.SECRET_RULESET: the "ruleset" of the secret guard's questions
SECRET_PLACES = {"url": "the URL", "header": "a header", "body": "the body"}


def secret_of(question):
    """What the secret guard found in a request it asks about (kind "http", its "secret": {"host", "found": [{"id",
    "kind", "label", "where", "encoding"}], "allow"}), or None. Never a value: only what kind of one."""
    secret = question.get("secret") if isinstance(question, dict) and question.get("kind") == "http" else None
    found = secret.get("found") if isinstance(secret, dict) else None
    return secret if isinstance(found, list) and found and all(isinstance(item, dict) for item in found) else None


def secret_text(secret, method, url):
    """What a secret guard question asks, in one line: what kind of secret, to which host, where in the request.
    Everything is escaped (the labels hold names the start chose, the URL is the agent's)."""
    said, places, encodings = [], [], []
    for finding in secret["found"][:8]:
        label = shown(finding.get("label") or finding.get("id"), 120)
        if finding.get("kind") != "value":
            article = "" if label.endswith("material") else "an " if label[:1] in "AEIOaeio" or \
                label.startswith("npm") else "a "
            label = f"what looks like {article}{label}"
        said += [label] if label not in said else []
        place = SECRET_PLACES.get(finding.get("where"), "the body")
        places += [place] if place not in places else []
        encodings += [part for part in str(finding.get("encoding") or "").split("+")
                      if part and part != "plain" and part not in encodings]
    join = lambda texts: texts[0] if len(texts) == 1 else ", ".join(texts[:-1]) + " and " + texts[-1]  # noqa: E731
    return (f"send {join(said)} to {shown(secret.get('host'), 253)} ({shown(method, 20)} {shown(url, 500)}, in "
            f"{join(places)}" + (f", {shown(join(encodings), 60)}" if encodings else "") + ")")


def secret_shown(secret):
    """SECRET (secret_of) as the lists give it to the app and the web interface: every text escaped and cut."""
    return {"host": shown(secret.get("host"), 253),
            "found": [{key: shown(finding[key], 120) for key in ("id", "kind", "label", "where", "encoding")
                       if isinstance(finding.get(key), str)} for finding in secret["found"][:8]],
            **({"allow": shown(secret["allow"], 600)} if isinstance(secret.get("allow"), str) else {})}


def privacy_of(question):
    """What the publish check found in a text the agent publishes through an API (kind "http", its "privacy": {"host",
    "kind", "found": [{"where", "id", "severity", "reason", "line"}]}), or None. The line is for the human alone: the
    question file lies where the agent cannot read."""
    privacy = question.get("privacy") if isinstance(question, dict) and question.get("kind") == "http" else None
    found = privacy.get("found") if isinstance(privacy, dict) else None
    return privacy if isinstance(found, list) and found and all(isinstance(item, dict) for item in found) else None


def unread_of(question):
    """The publish check's question about a write it cannot read (kind "http", its "privacy": {"host", "kind",
    "unchecked": why}), or None."""
    privacy = question.get("privacy") if isinstance(question, dict) and question.get("kind") == "http" else None
    return privacy if isinstance(privacy, dict) and isinstance(privacy.get("unchecked"), str) else None


def privacy_text(privacy, method, url):
    """The publish check's question in one line: publish what, where, despite which warnings - each with the line it
    found (escaped: it is the agent's text)."""
    said = [f"{shown(f.get('where'), 120)} [{shown(f.get('id'), 120)}] {shown(f.get('reason'), 200)}: "
            f"{shown(f.get('line'), 200)}" for f in privacy["found"][:8]]
    verb = "send" if privacy.get("kind") == "write" else "publish"  # (a write that is no publishing endpoint's)
    rules = ", ".join(dict.fromkeys(shown(f.get("id"), 120) for f in privacy["found"][:8]))
    host = shown(privacy.get("host"), 253)
    # What an answer covers (ApprovalBroker.key, privacy_entries): the human must know before choosing.
    return (f"{verb} this {shown(privacy.get('kind'), 40)} to {host} despite privacy warnings ({shown(method, 20)} "
            f"{shown(url, 500)}): " + "; ".join(said) + f" - allowed for the run, later texts with warnings of "
            f"{rules} to {host} pass unasked until the run ends; always: also at later starts of the project")


def describe(question, kinds=True):
    """One line about QUESTION and who asks; everything the agent chose is escaped (see shown). KINDS: see kind_tag."""
    return what(question, kinds) + because(question) + asked_by(question)


def host_kind(host):
    """{"category", "service"} of HOST where sandbox/host_kinds.json knows what it is (a label: it decides nothing), else
    None; a name the agent chose is no more verified for it than for the question."""
    return host_labels().host_kind(host)


def kind_host(question):
    """The host of QUESTION that what() tags with what it is (a lookup's name, an ordinary request's), or None. Not a
    connection's name or a name on an address you opened: those are the agent's claim (not verified), and a tag beside
    a claim ("api.anthropic.com [model provider (Anthropic)]" for any address) would be a trust cue."""
    kind = question.get("kind")
    if kind == "dns":
        return question.get("name")
    if kind == "http" and not (package_of(question) or secret_of(question) or privacy_of(question) or guard_question(question)):
        return url_host(question.get("url"))
    return None


def question_kind(question):
    """{"category", "service"} of what the tagged host of QUESTION is: what the supervisor wrote into it when it asked
    ("host_kind"), else what the list says now (a question of an older sandbox-ai); None where it is not known."""
    if not isinstance(question, dict) or kind_host(question) is None:
        return None  # (a claim, the guards' own questions: no label, whatever a question file says)
    stored = question.get("host_kind")
    if isinstance(stored, dict) and stored.get("category") in host_labels().KIND_NAMES and isinstance(stored.get("service"), str):
        return {"category": stored["category"], "service": stored["service"]}
    return host_kind(kind_host(question))


def kind_tag(question, kinds=True):
    """" [telemetry (Sentry)]" after the host in what() of QUESTION - what the host is, where known (no guessing); ""
    else. KINDS: True - in English; False - none (the web UI says it from "host_kind", in its language); a function - the
    category name through it. A label only: no answer, rule or refusal reads it."""
    found = question_kind(question) if kinds else None
    label = host_labels().kind_label(found, kinds if callable(kinds) else None) if found else ""
    return f" [{shown(label, 80)}]" if label else ""


def always(question):
    """"; Allow always: ..." for a connection question: what an "always" answer would remember (the
    supervisor's verdict, see ApprovalBroker.remembers); "" for questions of older versions."""
    remembers = question.get("remembers")
    if not isinstance(remembers, dict) or not remembers.get("tcp"):
        return ""
    address = shown(remembers["tcp"], 60)
    name = shown(remembers.get("host"), 253)
    how = remembers.get("verified")
    if how == "certificate":
        return f"; Allow always: {name} (verified by its certificate)"
    if how == "pinned":
        return f"; Allow always: {name} (verified: sandbox-ai pinned it to this address)"
    if how == "on connection":
        return f"; Allow always: {name} if its certificate proves it on this connection, else {address} (address only)"
    why = remembers.get("why") or "the name is the agent's claim and could not be verified"
    return f"; Allow always: {address} (address only: {shown(why, 200)})"


def https_only(question):
    """"; NAME is released for HTTPS (port 443) only: this port asks" for a connection question to an address of a
    name released for the run on another port, or over UDP (the supervisor's "https_only"), else ""."""
    name = question.get("https_only")
    if not isinstance(name, str) or not name:
        return ""
    return f"; {shown(name, 253)} is released for HTTPS (port 443) only: this port asks"


def name_note(question):
    """"; Allow the name: NAME at every address that proves to be it (...)" for a connection question that offers its
    name, else ""."""
    offer = name_offer(question)
    if offer is None:
        return ""
    return f"; Allow the name: {shown(offer['name'], 253)} at every address that proves to be it " \
           f"({NAME_PROOFS[offer['proof']]})"


def because(question):
    """"; asked because untrusted content from X entered this run at T" for a question a rule for tainted runs
    holds, else ""."""
    taint = question.get("taint")
    if not isinstance(taint, dict) or not taint.get("tainted"):
        return ""
    source = taint.get("source") if isinstance(taint.get("source"), dict) else {}
    return f"; asked because untrusted content from {shown(source.get('what', '?'), 200)} entered this run at " \
           f"{shown(taint.get('since', '?'), 40)}"


# Who asked, where the supervisor told it by the socket's owner (runtime.Attribution.own_found): a label, not a process.
OWN_WORDS = {"proxy": "sandbox-ai's connection proxy (its own lookup, such as a certificate revocation check)",
             "browser": "the session's browser (--browser, its own container)"}


def asked_by(question):
    """", asked by NAME (pid N) in RUN" for a question that names the process behind it, else "". The PID is
    the one the agent's own tools show (inside Firejail); name and command line are the process's own
    choice, shown escaped."""
    process = question.get("process")
    if not isinstance(process, dict):
        return ""
    sandbox = question.get("sandbox") if isinstance(question.get("sandbox"), dict) else {}
    where = sandbox.get("run") or sandbox.get("pod")
    where = f" in {shown(where, 80)}" if where else ""
    if process.get("own") in OWN_WORDS:  # (told apart by its socket's owner: runtime.Attribution.own_found)
        return f"; asked by {OWN_WORDS[process['own']]}{where}"
    if "unknown" in process:
        uid = process.get("uid")
        user = f", user {uid}" if isinstance(uid, int) and not isinstance(uid, bool) else ""
        return f"; asked by a process not identified ({shown(process['unknown'], 120)}{user}){where}"
    pid = process.get("ns_pid") or process.get("pid")
    exe = process.get("exe")
    return f"; asked by {shown(process.get('comm', '?'), 64)} (pid {shown(pid, 12)}" + \
        (f", {shown(exe, 200)}" if exe else "") + f"){where}"


def push_new_note(question):
    """" (new warnings, not covered by what is allowed always for this repository: RULE, RULE)" for a push question
    some of whose warnings the project allowed always for this repository and others not (the supervisor's
    "push": {"new": [rule ids]}), else ""."""
    push = question.get("push") if isinstance(question, dict) else None
    new = push.get("new") if isinstance(push, dict) else None
    if not isinstance(new, list) or not new or not all(isinstance(rule, str) for rule in new):
        return ""
    return " (new warnings, not covered by what is allowed always for this repository: " \
           f"{shown(', '.join(new[:20]), 400)})"


def what(question, kinds=True):
    """What QUESTION asks for (KINDS: kind_tag's)."""
    kind = question.get("kind")
    if kind == "mode":  # no question: `sandbox-ai mode` changed the run's security mode (its supervisor recorded it)
        return f"security mode {shown(question.get('was'), 20)} -> {shown(question.get('mode'), 20)}"
    if kind == "connect":
        host, protocol = question.get("host"), question.get("protocol")
        # (the host computer itself - macOS: the Mac's own services through podman machine's address -, said first)
        text = f"connect to {'THIS COMPUTER (its own services) at ' if question.get('this_host') is True else ''}" \
               f"{shown(question.get('destination'))}"
        if protocol and protocol != "tcp":
            text += f" ({shown(protocol, 10)})"
        # (what Allow the name and Allow always keep is said by their buttons - the app's and the web's tooltips,
        # approvals show, the list's "always" -, not in the question again: r3 M5)
        return text + (f", named {shown(host)}{kind_tag(question, kinds)} by the agent (not verified)" if host else "") + \
            again_note(question) + ports_note(question) + dns_hint_note(question) + https_only(question)
    if kind == "mcp-egress":  # an MCP server of a session wants a destination its session may not reach
        who = f" of session {shown(question.get('session'), 80)}" if question.get("session") else " (started on its own)"
        return (f"MCP server {shown(question.get('server'), 64)}{who} wants {shown(question.get('destination'), 300)}"
                + (f" ({shown(question.get('at_address'), 80)})" if question.get("name") and question.get("at_address")
                   else "")
                + " - its network is what its session may reach; an answer opens it for this server only, not for "
                  "the agent")
    if kind == "name":  # F1b: a name the agent chose on an address you opened (one address serves many sites)
        return f"use the name {shown(question.get('name'))}{kind_tag(question, kinds)} at {shown(question.get('destination'))} (an address you " \
               "opened; the name is the agent's choice, not verified: the address may serve other sites too)"
    if kind == "dns":
        return f"look up {shown(question.get('name'))}{kind_tag(question, kinds)} ({DNS_RELEASE})"
    if kind == "push":
        refs = question.get("refs") if isinstance(question.get("refs"), list) else []
        if question.get("unchecked"):  # (R4-3) what the privacy check could not read, and why: the human decides
            return f"push {', '.join(shown(r, 200) for r in refs[:10])} to {shown(question.get('url'), 500)} " \
                   f"unchecked - the privacy check cannot read it in full: {shown(question['unchecked'], 600)}"
        return f"push {', '.join(shown(r, 200) for r in refs[:10])} to {shown(question.get('url'), 500)} " \
               "despite privacy warnings" + push_new_note(question)
    if kind == "http" and package_of(question):  # the package guard's: the package, its age, the advisory
        return f"{package_text(package_of(question))} ({shown(question.get('url'), 500)})"
    if kind == "http" and secret_of(question):  # the secret guard's: what kind of secret, to which host
        return secret_text(secret_of(question), question.get("method"), question.get("url"))
    if kind == "http" and privacy_of(question):  # the publish check's: the text, the destination, the rule
        return privacy_text(privacy_of(question), question.get("method"), question.get("url"))
    if kind == "http" and unread_of(question):  # (R4-3) a write the publish check cannot read: what, where, why
        privacy = unread_of(question)
        host = shown(privacy.get("host"), 253)
        return (f"publish this {shown(privacy.get('kind'), 40)} to {host} unchecked - the privacy check cannot read "
                f"it: {shown(privacy['unchecked'], 300)} ({shown(question.get('method'), 20)} "
                f"{shown(question.get('url'), 500)}) - allowed for the run, later writes to {host} it cannot read "
                f"pass unasked until the run ends")
    if kind == "http" and guard_question(question):  # the URL guard's: what the request carries or asks for
        guard = question["guard"]
        return (f"{shown(question.get('method'), 20)} {shown(question.get('url'), 500)}: {shown(question.get('reason'), 500)}"
                + (f" (what is named: {shown(guard.get('inner'), 300)})" if guard.get("inner") else "")
                + (f"; for every run of the project: {shown(guard['allow'], 300)}" if guard.get("allow") else ""))
    if kind == "http":
        claim = question.get("host_header")
        return f"{shown(question.get('method'), 20)} {shown(question.get('url'), 500)}{kind_tag(question, kinds)} (rule " \
               f"{shown(question.get('rule'), 80)} of {shown(question.get('ruleset'), 120)})" + \
               (f"; its Host header names {shown(claim, 300)} (not verified): a server that routes by it may "
                f"pass the request on there" if claim else "")
    if kind == "mcp" and question.get("server_request"):
        # What an MCP server asks of the agent's side (runtime.McpGateway.decide_request: a form, a web page, the
        # model, the agent's folders, an upload): its reason says what, in plain words, before the method.
        return f"let the agent answer {shown(question.get('tool'), 128)} of the MCP server " \
               f"{shown(question.get('server'), 40)}: {shown(question.get('reason'), 600)} (rule " \
               f"{shown(question.get('rule'), 80)} of {shown(question.get('ruleset'), 120)})"
    if kind == "mcp":
        # Said before the arguments: a table (the app's, the web's) may cut a long line.
        cut = "" if arguments_whole(question) else \
            f" (arguments shortened here: the question's details show them in full, sandbox-ai approvals show " \
            f"{shown(question.get('id'), 40)})"
        return f"call the MCP tool {shown(question.get('tool'), 128)} of {shown(question.get('server'), 40)}{cut} " \
               f"with {shown(question.get('arguments'), 300)} (rule {shown(question.get('rule'), 80)} of " \
               f"{shown(question.get('ruleset'), 120)})"
    if kind == "mcp-tools":  # runtime.McpGateway.vet_tools: a server's tool definitions changed, or hide text
        tools = question.get("tools") if isinstance(question.get("tools"), list) else []
        changes = [f"{shown(t.get('tool'), 80)} ({shown(t.get('change'), 10)})" for t in tools[:6] if isinstance(t, dict)]
        noun = noun_of(question.get("list"))
        return (f"use the changed {noun} definitions of the MCP server {shown(question.get('server'), 40)}: "
                f"{', '.join(changes)}{' ...' if len(tools) > 6 else ''} (the question's details show them before "
                f"and after; Allow always pins them for the project)")
    if kind == "device":
        nodes = question.get("nodes") if isinstance(question.get("nodes"), list) else []
        device = " ".join(shown(part, 120) for part in (
            question.get("usb") and f"usb {question['usb']}", question.get("product") and f"\"{question['product']}\"",
            question.get("serial") and f"serial {question['serial']}", question.get("port") and
            f"port {question['port']}") if part)
        return (f"{'re-attach' if question.get('replug') else 'attach'} the device "
                f"{', '.join(shown(n, 200) for n in nodes[:10]) or shown(question.get('value'))}"
                + (f" ({device})" if device else "") + f", given as {shown(question.get('value'), 300)} (rule "
                f"{shown(question.get('rule'), 80)} of {shown(question.get('ruleset'), 120)}; what a device reports "
                "about itself can be claimed by another)")
    if kind == "canary":  # canary.py: a decoy file was read, or a token of one left the sandbox
        return f"canary {shown(question.get('canary'), 40)}: {shown(question.get('summary'), 500)}"
    if kind == "tool":  # (its arguments in full are in its details, as an MCP call's)
        cut = "" if arguments_whole(question) else \
            f" (arguments shortened here: the question's details show them in full, sandbox-ai approvals show " \
            f"{shown(question.get('id'), 40)})"
        return f"let {shown(question.get('agent'), 20)} use its tool {shown(question.get('tool'), 128)}{cut} with " \
               f"{shown(question.get('arguments'), 300)} (rule {shown(question.get('rule'), 80)} of " \
               f"{shown(question.get('ruleset'), 120)})"
    if kind == "bridge":  # sandbox-ai bridge: a call across a bridge (a write: its diff is in the details)
        cut = "" if arguments_whole(question) else \
            f" (the details show it in full: sandbox-ai approvals show {shown(question.get('id'), 40)})"
        return f"bridge {shown(question.get('bridge'), 8)}: {shown(question.get('from'), 80)} wants to " \
               f"{shown(question.get('tool'), 40)} on {shown(question.get('to'), 80)}: " \
               f"{shown(question.get('arguments'), 300)}{cut}" + \
               ("; this answer covers this one write only" if question.get("write") else "")
    if kind == "ssh-sign":  # ssh_key_agent.py: --confirm of a key container's key, one question per signature
        return f"sign in with the SSH key {shown(question.get('key'), 40)} to " \
               f"{shown(', '.join(str(h) for h in question.get('hosts') or []) or question.get('hostkey'), 300)} " \
               f"as {shown(question.get('user'), 64)} (host key {shown(question.get('hostkey'), 80)}; what the agent " \
               "does there afterwards is encrypted: sandbox-ai cannot see it; this answer covers this one signature)"
    if kind == "ssh-legacy-crypto":  # ssh_proxy_server.py: a target without modern cryptography, asked once per run and host
        return f"let the SSH proxy of the key {shown(question.get('key'), 40)} talk to {shown(question.get('host'), 253)}:" \
               f"{shown(question.get('port'), 6)} with legacy cryptography (it offers no curve25519 key exchange and no AEAD " \
               f"cipher: {shown(question.get('problem'), 200)}); only SHA-2, ECDH/DH and AES-CTR are used, never SHA-1 or CBC; " \
               "the connection is logged with a warning; this answer covers this host for the rest of the run"
    if kind == "ssh-pin-host":  # ssh_proxy_server.py: a target whose host key is not pinned (--known-host)
        return f"trust the host key of {shown(question.get('host'), 253)}:{shown(question.get('port'), 6)} for the SSH proxy of " \
               f"the key {shown(question.get('key'), 40)}: {shown(question.get('keytype'), 40)} " \
               f"{shown(question.get('fingerprint'), 80)} (compare it with the one you know for that host; --known-host pins it " \
               "for good; this answer covers this run)"
    if kind == "browser":
        url = question.get("url")
        host = url_host(url)
        return f"open {shown(url, 1000)} in your browser" + (f" (host {target_text(url, host)})" if host else "") + \
            oauth_relay().question_note(url)
    return shown(kind, 40)


IPV4_PART = LazyRegex(r"0[xX][0-9a-fA-F]*|[0-9]+")


def ipv4_of(host):
    """The address a browser's URL parser (WHATWG) reads HOST as when it is written as numbers - 2130706433, 0x7f.1,
    0177.0.0.1, 127.1: its dotted form - else None (a name, or already a plain dotted address)."""
    parts = host.split(".")
    if not 1 <= len(parts) <= 4 or not all(IPV4_PART.fullmatch(part) for part in parts):
        return None
    numbers = []
    for part in parts:
        if part[:2].lower() == "0x":
            numbers.append(int(part[2:] or "0", 16))
        elif len(part) > 1 and part[0] == "0":
            if any(c in "89" for c in part):
                return None
            numbers.append(int(part, 8))
        elif len(part) > 10:  # (more than 32 bits hold: no address - and int() refuses 4300 digits with a ValueError)
            return None
        else:
            numbers.append(int(part))
    if any(n > 255 for n in numbers[:-1]) or numbers[-1] >= 256 ** (5 - len(numbers)):
        return None
    value = numbers[-1] + sum(n << (8 * (3 - index)) for index, n in enumerate(numbers[:-1]))
    dotted = ".".join(str(value >> shift & 255) for shift in (24, 16, 8, 0))
    return dotted if dotted != host else None


def url_host(url):
    """The host a browser opens for URL (http or https), or None, as the browser reads it: a trailing dot dropped
    (github.com. is github.com), an address written in numbers (2130706433, 0x7f.1) as its dotted form. The authority ends at the first /, ?, # or
    backslash (a browser reads a backslash as a slash in these URLs: https://a.example\\.b.example/ opens
    a.example), after a user part, without a port; an IPv6 address in its brackets."""
    if not isinstance(url, str):
        return None
    scheme, sep, rest = url.partition("://")
    if not sep or scheme.lower() not in ("http", "https"):
        return None
    rest = rest.lstrip("/\\")  # as a browser does: https:///a.example and https://\\a.example open a.example
    authority = re.split(r"[/?#\\]", rest, maxsplit=1)[0]
    authority = authority.rpartition("@")[2]  # after a user part (URL refuses those: this is where it would go)
    if authority.startswith("["):
        host = authority[:authority.find("]") + 1] if "]" in authority else ""
    else:
        host = authority.rsplit(":", 1)[0] if authority.count(":") == 1 else authority
    # As a browser reads it: percent-encoding decoded (https://github.com%2eevil.example/ opens
    # github.com.evil.example) and the ideographic and fullwidth full stops taken as dots.
    host = urllib.parse.unquote(host, errors="replace")
    host = re.sub("[\u3002\uff0e\uff61]", ".", host).lower()
    if host and not host.startswith("["):
        host = host.rstrip(".")
        host = ipv4_of(host) or host
    return host or None


def idn_reading(host):
    """HOST's internationalised labels (xn--, punycode) as they read in letters - escaped (shown: a look-alike letter
    is never printed as itself) - or None where it has none: the human sees that a name is written in other letters than
    the ones it seems to be made of."""
    if not isinstance(host, str) or "xn--" not in host:
        return None
    labels = []
    for label in host.split("."):
        if label.startswith("xn--"):
            try:
                label = label.encode("ascii").decode("idna")
            except (UnicodeError, ValueError):
                pass
        labels.append(label)
    reading = ".".join(labels)
    return shown(reading, 253) if reading != host else None


def target_text(url, host):
    """HOST (url_host's) as the human reads it where they decide: with how the URL writes an address, and what the
    letters of a punycode name read as - the real target, not the look of the URL."""
    notes = [f"written as {written_address(url, host)}" if written_address(url, host) else None,
             f"internationalised, it reads {idn_reading(host)}" if idn_reading(host) else None]
    notes = "; ".join(note for note in notes if note)
    return shown(host, 253) + (f" ({notes})" if notes else "")


def written_address(url, host):
    """The way URL writes the address HOST is (2130706433, 0x7f.1), when it is not the plain dotted form; else None."""
    scheme, sep, rest = str(url).partition("://")
    authority = re.split(r"[/?#\\]", rest.lstrip("/\\"), maxsplit=1)[0].rpartition("@")[2]
    written = authority.rsplit(":", 1)[0] if authority.count(":") == 1 else authority
    written = urllib.parse.unquote(written, errors="replace").lower().rstrip(".")
    return shown(written, 80) if host and written != host and ipv4_of(written) == host else None
