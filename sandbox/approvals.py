#!/usr/bin/env python3
"""sandbox-ai approvals: answer what running sandboxes ask.

  sandbox-ai approvals [list] [--state open|timeout|allowed|refused|all] [--json] [--no-ended]
                                                 the questions of every running sandbox (default: the open ones);
                                                 answered ones also of runs that ended (30 days), marked ended
  sandbox-ai approvals show ID                   one question in full: a tool call's arguments as it will send them
  sandbox-ai approvals allow ID [--scope once|run|always] [--no-open]   (any question: open, timed out, answered)
  sandbox-ai approvals allow ID --name [--scope once|run|always]    a connection's NAME: every address that proves it
  sandbox-ai approvals allow ID --domain [DOMAIN] [--scope run|always] [--yes]
                                                 its DOMAIN and every name below it (as net allow --allow-domain)
  sandbox-ai approvals deny ID [--scope run|once]
  sandbox-ai approvals allow|deny --all [--run RUN] [--only ID,...] [--scope once|run|always] [--json]
                                                 every open question of RUN (else of every sandbox), each answered as
                                                 allow|deny ID answers it (a canary's alarm, a page to open and a known
                                                 malicious package are left to you on an allow); counted
  sandbox-ai approvals allow|deny ID --all-of-kind   this answer for every question of its kind in this run (the open
                                                 ones, and the rest of the run: young-packages, new-packages, pushes)
  sandbox-ai approvals allow ID --all-of-kind --host [--keep]   a push's (or write's) host only: pushes@HOST; --keep also
                                                 writes --decide pushes@HOST=allow into the run's project file
  sandbox-ai approvals kinds [RUN] [CATEGORY=ask|allow|deny ...] [--keep] [--json]   the run's decisions per kind
                                                 (pushes@HOST=...: one host), or set them; --keep: into the project file
  sandbox-ai approvals profile [RUN] [NAME] [--scope P] [--rate N] [--window F,U] [--off] [--dry-run] [--keep] [--json]
                                                 the run's pentest profile: apply NAME (a named set of decisions with a
                                                 scope, a rate limit per target host and an engagement window; the diff
                                                 says what changes), change its scope/rate/window, take it off, or show it
  sandbox-ai approvals profiles list|show|save|delete|export|import ...   the built-in profiles and your own
  sandbox-ai approvals history [RUN]             questions and their answers
  sandbox-ai approvals remembered [--json]        what was allowed "always", per project
  sandbox-ai approvals forget PROJECT ENTRY       forget one of them (a host name, IP:PORT, privacy:RULE@HOST,
                                                 domain:DOMAIN: out of the project file ...)
  sandbox-ai approvals blocked [RUN] [--json]     what a running sandbox refused, newest first: why, and what to do
  sandbox-ai approvals decided [RUN] [--json]     the decisions a running sandbox remembers for the run
  sandbox-ai approvals ask-again ID               forget what the run decided about question ID: asked again

A sandbox asks (with --ask, the default) when its agent connects to a destination the options do not
allow, looks up a name they do not pin, pushes commits the privacy check has warnings about, or sends a
request an "ask" rule holds - or downloads a package the package guard holds (sandbox-ai packages: a version
younger than the minimum age, a brand-new name; a known malicious version, which an answer allows for that one
download at most); an MCP server asks about tool calls its rules hold; a device rule asks before a
device is attached (`sandbox-ai devices add`, --device, a replug). The request waits up to 60 seconds for the
answer (--ask-timeout SECONDS; a canary's 5 minutes; a request to open a URL in your browser waits until it is
answered or the run ends). Scopes: once (this connection), run (until the
sandbox ends), always (also every later start of this project; kept in
~/.config/sandbox-ai/approved.json). A name allowed after a lookup is reached by the agent's next try
(for lookups once means run: the name stays pinned); only its public addresses are opened. A deny counts
for the rest of the run (--scope once: the agent may ask again). A question nobody answers in time is no decision:
that try fails ("not answered yet - the human may still allow it; retry later"), and the question stays open, listed
as timed out (list --state timeout): answered later, its answer counts at once for the request's next try (a name is
pinned for the run), and the next try waits for the same question again - nothing is refused at once for being
unanswered. On a question answered already, allow ID (--scope run by default) and deny ID change what the run
decided, for the rest of it, and ask-again ID forgets it; allow ID --scope always on a privacy warning
remembers that rule's id to that host for the project (privacy:RULE@HOST: its later starts pass that warning to that
host without a question; never the whole rule set, never another host); on another request or
MCP tool call it writes an exception rule into the ruleset that held it (yours in place; a preset's or someone else's
as a copy of your own), on a connection it keeps the address in the project (net allow --keep), on a lookup the name as an answer to the open question does (approved.json; only public addresses, then and at later starts). The name in a connection question is the
one the agent sends: what is allowed is the address, and "always" keeps the name only when the sandbox
proved it (its own pin, or the real server's certificate on the approved connection); the question says
which it will be. Where the name can be proven, the question offers the NAME too (--name): allowed for the run it is
released as --allow-host NAME is (pinned, its addresses opened), and every other address of it passes without a
question once it proves to be NAME (address_by_name: its certificate, or the host's resolver where the proxy does not
open the connection); always also keeps the name for the project. A wildcard is never offered as an answer: --domain
[DOMAIN] (the human's own choice, the app's right-click menu Release more) releases the claimed name's domain and every
name below it as `net allow RUN --allow-domain DOMAIN` does (always: --keep, the project file), and --name on a name
the agent only claims releases it for the run or always as `net allow --allow-host NAME --public-only` does; the
waiting connection goes on where the release covers it (a name only where the connection proves it). A question
about a name asked about before in the run says so and counts ("NAME again, at another address: ...").

One question, one prompt: while the desktop app or the web interface (`sandbox-ai web`, with a page open) watches
the questions, it says so with a heartbeat in ~/.local/state/sandbox-ai/approvals-watchers/PID.json, and the
launcher shows no notification of its own - for a question, a browser request, a safeguard that refused or ended
something, a limit reached (no buttons, no plain notification either): the watcher shows it, or keeps it on its
pages. A canary's alarm is always shown. A heartbeat older than 15 seconds,
or of a process that is gone, counts no more.

One answer for a whole kind: a question of the package guard about a young version or a brand-new name, and a push (or
a publishing write) with privacy warnings, is one of three kinds (young-packages, new-packages, pushes). "Allow all of
this kind in this run" (allow|deny ID --all-of-kind, the buttons of the app and the web interface) answers it, the
other open questions of its kind and every later one of the run the same way, without a question and recorded - what
`--decide CATEGORY=allow|deny` does from the start; `approvals kinds RUN CATEGORY=ask` takes it back. A known malicious
package version is no kind: its question is always its own, and an allow never covers more than that one download.
The administrator's policy that approves at most once holds an "allow all" back.

One host's pushes, never asked: `--decide pushes@HOST=allow|deny|ask` (a DNS name in lower case; HOST and the names
below it, a push's repository or a publishing write's host) wins over `pushes` for its host. A push question offers it
as one more answer, "Allow pushes to HOST without asking (this project)" (allow ID --all-of-kind --host --keep): the
decision for the run, and `--decide pushes@HOST=allow` written into the run's project file (trusted as written; the
administrator's policy must approve always), so that the project's later starts never ask. `approvals kinds RUN
pushes@HOST=allow --keep` does the same by hand. Blocking findings, the logins and the network rules hold as before.

A sandbox started with --ask allow asks nobody: every question is answered "allow" at once, for the run (or the
narrower scope the administrator's policy and the run's security mode allow; never "always"), by the launcher on
the host (auto_answer), and recorded like your answer ("allowed automatically (--ask allow)" in approvals history,
the connection log and sandbox-ai logs). Not questions, so not answered: what rules deny, the privacy check's
blocking findings, what you blocked always. A canary's alarm (a decoy file read: the sandbox is paused) and a
browser request whose URL carries a canary token of the run still go to you; a lookup no answer may allow (a name
with a canary token, one outside the policy, one with no public address, a run that approves only once) is
refused at once.

Standard library only.
"""
import argparse
import collections
import contextlib
import errno
import fcntl
import hashlib
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse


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
WATCHER_KINDS = ("app", "web")


def watchers_dir():
    """Where the watchers of the questions (the desktop app, the web interface) keep their heartbeats."""
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "approvals-watchers"


def heartbeat(kind, pid=None):
    """Write (or refresh) the heartbeat of the watcher KIND ("app", "web") of process PID (this one): while it is
    fresh, the launcher leaves the questions to that watcher's prompt (watched). Refresh it every WATCHER_REFRESH
    seconds, remove it with end_heartbeat when the watcher quits."""
    if kind not in WATCHER_KINDS:
        raise ValueError(f"a watcher is one of {', '.join(WATCHER_KINDS)}")
    pid = int(pid or os.getpid())
    directory = watchers_dir()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = directory / f".{pid}.{threading.get_ident()}.json"
    with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600), "w") as file:
        json.dump({"pid": pid, "kind": kind, "time": time.time()}, file)
    path = directory / f"{pid}.json"
    os.replace(temporary, path)
    return path


def end_heartbeat(pid=None):
    """Remove the heartbeat of process PID (this one): the watcher quits."""
    with contextlib.suppress(OSError):
        (watchers_dir() / f"{int(pid or os.getpid())}.json").unlink()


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
    try:
        files = sorted(watchers_dir().glob("*.json"))
    except OSError:
        return []
    found = []
    for path in files:
        if not path.stem.isascii() or not path.stem.isdigit() or len(path.stem) > 10:
            continue
        try:
            record = json.loads(path.read_text())
        except (OSError, ValueError, RecursionError):
            continue
        if not isinstance(record, dict) or record.get("pid") != int(path.stem) or \
                record.get("kind") not in WATCHER_KINDS or not isinstance(record.get("time"), (int, float)):
            continue
        if abs(now - record["time"]) <= WATCHER_STALE and process_alive(record["pid"]):
            found.append(record)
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
                     "untrusted-certs", "revocation", *ATTACK_CATEGORIES, "test-actions")
# the URL guard's kinds and the attack patterns (runtime.GUARD_VALUES, runtime.ATTACK_CATEGORIES)
GUARD_CATEGORIES = ("proxy-requests", "embedded-urls", "relays", "exfil", "untrusted-certs", "revocation",
                    *ATTACK_CATEGORIES)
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
    return runtime().decide_known(key) if isinstance(key, str) and (key in DECIDE_CATEGORIES or "@" in key) else False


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
                 "xss": "XSS payloads in requests to {host}", "sqli": "SQL injection payloads in requests to {host}",
                 "path-traversal": "path traversal payloads in requests to {host}",
                 "command-injection": "command injection payloads in requests to {host}",
                 "destructive-http": "DELETE, PUT and PATCH requests to {host}",
                 "destructive-sql": "destructive SQL in requests to {host}"}


def guard_value(question, category, decision):
    """The value of the URL guard's CATEGORY that DECISION (allow or deny, an answer to QUESTION) is: allow is the
    value that lets it through (allow-inner for proxy requests, allow-oob for a callback service), deny the one that
    refuses (block for URLs in requests)."""
    if decision == "allow":
        guard = question.get("guard") if isinstance(question.get("guard"), dict) else {}
        # (allow-inner passes only an inner host the run may reach anyway: for another one allow is the value that does)
        return {"proxy-requests": "allow" if guard.get("reachable") == "no" else "allow-inner", "embedded-urls": "allow", "relays": "allow",
                "exfil": "allow-oob" if guard.get("category_of") == "oob-callback" else "allow",
                "untrusted-certs": "allow", "revocation": "off", **{kind: "allow" for kind in ATTACK_CATEGORIES}}[category]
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
    return found


def held_text(decision, scope):
    """How long the answer DECISION with SCOPE holds, named as its button is (HELD), else ""."""
    return HELD.get((decision, scope), "")
OWN_CHOICES = {"browser": (("allow", "once", "Open"), ("deny", "once", "Ignore")),
               "canary": (("allow", "once", "Continue"), ("deny", "run", "Stop the sandbox"))}
SCOPE_WORDS = {"once": "once", "run": "for the run", "always": "always"}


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
            elif scope == "always" and kind == "device":
                reason, why = "device", "a device is approved at most for the run; to allow it always, write a " \
                                        "device rule"
            elif SCOPES.index(scope) > SCOPES.index(widest):
                reason, why = by_policy
            elif SCOPES.index(scope) > SCOPES.index(cap):
                reason, why = by_mode
        elif scope == "always":
            if kind not in ("connect", "dns"):
                reason, why = "block-kind", "only names and addresses are blocked always"
            elif widest != "always":
                reason, why = by_policy
            elif cap != "always":
                reason, why = by_mode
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
    return extra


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
    """{"name", "count", "released"?, "allowed"?} of a connection QUESTION about a name the run asked about before, or
    whose name is released or was allowed in another question (the supervisor's "again"), else None."""
    again = question.get("again") if isinstance(question, dict) and question.get("kind") == "connect" else None
    if not isinstance(again, dict) or not isinstance(again.get("name"), str) or not HOST.fullmatch(again["name"]):
        return None
    count = again.get("count")
    return {"name": again["name"], "count": count if isinstance(count, int) and not isinstance(count, bool) and
            0 < count < 10 ** 6 else 1,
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
    """"; NAME again, at another address: release the name to end these questions (the 4th question for this name)"
    for a question about a name asked about before (again_of); a released name whose address did not prove to be it
    says that instead. "" otherwise."""
    again = again_of(question)
    if again is None:
        return ""
    name = shown(again["name"], 253)
    text = f"; {name} again, at an address that did not prove to be it (the name is released)" if again.get(
        "released") else f"; {name} again, at another address: release the name to end these questions"
    return text + (f" (the {ordinal(again['count'])} question for this name)" if again["count"] >= 2 else "")


_pins = []


def noun_of(kind):
    """What the entries of an MCP list of KIND (an mcp-tools question's "list") are called."""
    return {"prompts": "prompt", "resources": "resource", "resourceTemplates": "resource template",
            "instructions": "server instruction"}.get(kind, "tool")


def pins_module():
    """mcp_pins.py: the MCP tool definitions pinned per project (an "Allow always" of an mcp-tools question)."""
    if not _pins:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_pins_for_approvals", HERE / "mcp_pins.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _pins.append(loaded)
    return _pins[0]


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


def questions(runs=None, answered=False, late=False):
    """[(run, record, question)] of the running sandboxes, MCP servers and bridges: the open ones (a try waits for
    the answer); LATE: also those nobody answered in time, still answerable ("state": "timeout"); ANSWERED: every
    question, the answered ones with their "result". Each question carries its "state" (STATES). RUNS: {name: record},
    or [(name, record)] as asking_runs gives them (two folders that ask under one name)."""
    found = []
    for name, record in (asking_runs() if runs is None else runs.items() if isinstance(runs, dict) else runs):
        directory = Path(record["directory"]) / "approvals"
        try:
            files = sorted(directory.glob("*.json"))
        except OSError:
            continue
        for path in files:
            if not ID.fullmatch(path.stem):
                continue
            try:
                question = json.loads(path.read_text())
            except (OSError, ValueError, RecursionError):
                continue
            if not isinstance(question, dict):
                continue
            done = path.with_suffix(".done")
            if done.exists():
                if not answered:
                    continue
                try:
                    question["result"] = json.loads(done.read_text())
                except (OSError, ValueError, RecursionError):
                    pass
                result = question.get("result") if isinstance(question.get("result"), dict) else {}
                question["state"] = result_state(result)
                question["answered"] = answered_at(done)
            elif path.with_suffix(".answer").exists():
                if not answered:
                    continue
                try:  # answered, the sandbox not yet done with it: listed by the answer given
                    given = json.loads(path.with_suffix(".answer").read_text())
                except (OSError, ValueError, RecursionError):
                    given = {}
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
                        # Asked again (a later try waits for it): its time counts from then.
                        question["asked_first"], question["time"] = question.get("time"), state["time"]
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
        (f" {shown(package['version'], 128)}" if package.get("version") else "") + ": "
    facts = []
    if package.get("malicious"):
        advisory = shown(package["malicious"], 64)
        facts.append(f"KNOWN MALICIOUS (advisory {advisory}, https://osv.dev/vulnerability/{advisory})")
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


def describe(question):
    """One line about QUESTION and who asks; everything the agent chose is escaped (see shown)."""
    return what(question) + because(question) + asked_by(question)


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
    if "unknown" in process:
        return f"; asked by a process not identified ({shown(process['unknown'], 120)}){where}"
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


def what(question):
    """What QUESTION asks for."""
    kind = question.get("kind")
    if kind == "mode":  # no question: `sandbox-ai mode` changed the run's security mode (its supervisor recorded it)
        return f"security mode {shown(question.get('was'), 20)} -> {shown(question.get('mode'), 20)}"
    if kind == "connect":
        host, protocol = question.get("host"), question.get("protocol")
        text = f"connect to {shown(question.get('destination'))}"
        if protocol and protocol != "tcp":
            text += f" ({shown(protocol, 10)})"
        return text + (f", named {shown(host)} by the agent (not verified)" if host else "") + again_note(question) + \
            dns_hint_note(question) + https_only(question) + always(question) + name_note(question)
    if kind == "mcp-egress":  # an MCP server of a session wants a destination its session may not reach
        who = f" of session {shown(question.get('session'), 80)}" if question.get("session") else " (started on its own)"
        return (f"MCP server {shown(question.get('server'), 64)}{who} wants {shown(question.get('destination'), 300)}"
                + (f" ({shown(question.get('at_address'), 80)})" if question.get("name") and question.get("at_address")
                   else "")
                + " - its network is what its session may reach; an answer opens it for this server only, not for "
                  "the agent")
    if kind == "name":  # F1b: a name the agent chose on an address you opened (one address serves many sites)
        return f"use the name {shown(question.get('name'))} at {shown(question.get('destination'))} (an address you " \
               "opened; the name is the agent's choice, not verified: the address may serve other sites too)"
    if kind == "dns":
        return f"look up {shown(question.get('name'))} ({DNS_RELEASE})"
    if kind == "push":
        refs = question.get("refs") if isinstance(question.get("refs"), list) else []
        return f"push {', '.join(shown(r, 200) for r in refs[:10])} to {shown(question.get('url'), 500)} " \
               "despite privacy warnings" + push_new_note(question)
    if kind == "http" and package_of(question):  # the package guard's: the package, its age, the advisory
        return f"{package_text(package_of(question))} ({shown(question.get('url'), 500)})"
    if kind == "http" and secret_of(question):  # the secret guard's: what kind of secret, to which host
        return secret_text(secret_of(question), question.get("method"), question.get("url"))
    if kind == "http" and privacy_of(question):  # the publish check's: the text, the destination, the rule
        return privacy_text(privacy_of(question), question.get("method"), question.get("url"))
    if kind == "http" and guard_question(question):  # the URL guard's: what the request carries or asks for
        guard = question["guard"]
        return (f"{shown(question.get('method'), 20)} {shown(question.get('url'), 500)}: {shown(question.get('reason'), 500)}"
                + (f" (what is named: {shown(guard.get('inner'), 300)})" if guard.get("inner") else "")
                + (f"; for every run of the project: {shown(guard['allow'], 300)}" if guard.get("allow") else ""))
    if kind == "http":
        claim = question.get("host_header")
        return f"{shown(question.get('method'), 20)} {shown(question.get('url'), 500)} (rule " \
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
    try:
        asked = calendar.timegm(time.strptime(str(question.get("time")), "%Y-%m-%dT%H:%M:%SZ"))
    except (ValueError, OverflowError):
        return {"timeout": timeout, "seconds_left": None}
    left = asked + timeout - (time.time() if now is None else now)
    return {"timeout": timeout, "seconds_left": max(0, int(left))}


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


def widest_answer(question, record, widest="always"):
    """The widest scope an "allow" of QUESTION keeps, as answer() then applies it: the policy's, the run's security
    mode's, and the kind's own (pushes, requests, tool calls and devices at most for the run; a download of a known
    malicious package version once). A name is pinned for the run at least: where only "once" is allowed it cannot
    be allowed at all (None)."""
    cap = answer_cap(record, widest)
    if question.get("kind") in ("push", "http", "mcp", "tool", "device") and not push_question(question) \
            and not guard_question(question):
        # (a push that names what "always" remembers keeps the caps above; so does a question of the URL guard: its
        # "always" is the decision for its host in the project file)
        cap = min((cap, "run"), key=SCOPES.index)
    if malicious_package(question):
        cap = "once"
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
    if kind in ("tool", "push"):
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
        if kind in ("connect", "dns"):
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
    for name, record, q in pending:
        if not q.get("state"):
            q = {**q, "state": result_state(q["result"]) if isinstance(q.get("result"), dict) else "open"}
        forgotten = bool((q.get("result") or {}).get("forgotten")) if isinstance(q.get("result"), dict) else False
        if state != "all" and q.get("state") != state:
            continue
        open_ = answerable(q)
        result = q.get("result") if isinstance(q.get("result"), dict) else None
        cap = widest_answer(q, record, widest) if open_ else past_cap(q, record, widest)
        entries.append({
            "id": shown(q.get("id")), "run": shown(name), "sandbox": origin(record),
            **({"orphaned": True, "orphaned_why": shown(record.get("orphaned_why"), 2000)} if record.get("orphaned")
               else {}),
            "kind": shown(q.get("kind")), "time": shown(q.get("time")), "question": describe(q),
            "always": always(q).removeprefix("; "), "state": q.get("state", "open"), "answerable": open_,
            **(question_times(q) if open_ and q.get("state") == "open" else {"timeout": q.get("timeout")
                                                                             if isinstance(q.get("timeout"), (int, float))
                                                                             else None, "seconds_left": None}),
            **({"timed_out": shown(q.get("timed_out"))} if q.get("timed_out") else {}),
            **({"answered": shown(q["answered"])} if isinstance(q.get("answered"), str) and q["answered"] else {}),
            **({"tries": q["tries"]} if isinstance(q.get("tries"), int) else {}),
            **({"result": {k: shown(result.get(k), 300) for k in ("decision", "scope", "reason", "why", "changed")
                           if result.get(k) is not None}} if result else {}),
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
            **({"name_offer": {"name": name_offer(q)["name"], "proof": name_offer(q)["proof"]}}
               if open_ and name_offer(q) else {}),
            # The name the connection claims (the agent's word) and the domains a release from it may name
            # (approvals allow ID --name, --domain [DOMAIN]: the right-click menu's Release more); "again": the
            # run asked about this name before.
            **({"claimed": claimed_name(q), "domains": domain_levels(claimed_name(q))} if claimed_name(q) else {}),
            # (a connection's destination: what Add a release… fills in where it names no name on port 443)
            **({"destination": shown(q.get("destination"), 60), "port": q["port"]} if q.get("kind") == "connect"
               and isinstance(q.get("port"), int) and not isinstance(q.get("port"), bool) else {}),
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
    return entries if state == "open" else sorted(entries, key=answer_order, reverse=True)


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
WATCH_VOLATILE = ("seconds_left",)  # what changes by itself: not a change of the questions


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


def watched_list(state="all", since=None, timeout=WATCH_MAX, ended=True, sleep=time.sleep, clock=time.monotonic):
    """(entries, stamp): listed(STATE) as soon as it differs from what SINCE (a stamp this returned before) describes -
    at once without a SINCE or with one that is old - else after TIMEOUT seconds (watch_timeout) with the same stamp.
    A folder's stamp says when to list again; the listing's stamp (watch_stamp) says whether anything differs."""
    deadline = clock() + watch_timeout(timeout)
    folders, looked = watch_folders(), clock()
    seen = watch_look(folders)
    entries = listed(state, ended=ended)
    stamp = watch_stamp(entries)
    if since != stamp:
        return entries, stamp
    listed_at = clock()
    while True:
        left = deadline - clock()
        if left <= 0:
            return listed(state, ended=ended), stamp  # (fresh: its countdown is current)
        sleep(min(WATCH_TICK, left))
        now = clock()
        if now - looked >= WATCH_RUNS_EVERY:
            folders, looked = watch_folders(), now
        look = watch_look(folders)
        if look is not None and look == seen and now - listed_at < WATCH_FULL_EVERY:
            continue
        seen, listed_at = look, now
        entries = listed(state, ended=ended)
        new = watch_stamp(entries)
        if new != stamp:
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
              "result", "asked_again", "category", "claimed", "destination", "port", "package", "secret", "again")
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
    for key, limit in (("timed_out", 40), ("answered", 40), ("claimed", 253), ("destination", 60)):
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
# Definite answers that a name has no address: it does not exist, or has no A/AAAA record. Anything else (EAI_AGAIN,
# a timeout, no network) failed for now.
NO_SUCH_NAME = {code for code in (socket.EAI_NONAME, getattr(socket, "EAI_NODATA", None)) if code is not None}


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
        if isinstance(exc, socket.gaierror) and exc.errno in NO_SUCH_NAME:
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


def public_addresses(name, addresses):
    """The public ones of ADDRESSES; refuses when there are none (a name the agent controls may resolve to
    this host, the LAN or a VPN: those are allowed only explicitly, with sandbox-ai net allow)."""
    # Global and no NAT64 (a local translator turns those into any IPv4 address: the LAN, this host).
    nat64 = (ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("64:ff9b:1::/48"))
    public = [a for a in addresses if (lambda ip: ip.is_global and not (ip.version == 6 and any(ip in n for n in nat64))
                                       )(ipaddress.ip_address(a.split("%")[0]))]
    if not public:
        raise ValueError(f"{shown(name)} resolves only to non-public addresses ({', '.join(addresses) or 'none'}); "
                         "allow them explicitly with sandbox-ai net allow --allow-tcp IP:PORT if you mean it")
    return public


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
           no_open=False, auto=None, name=False, domain=None, confirm=None, released=None):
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
    answer says so (RELEASED_BY) and is recorded with RELEASED_REASON, not as a human's."""
    if decision not in ("allow", "deny") or scope not in ("once", "run", "always"):
        raise ValueError("decision allow|deny, scope once|run|always")
    if domain is not None and decision != "allow":
        raise ValueError("--domain goes with allow (of a connection question that names a host)")
    if domain is not None and name:
        raise ValueError("--name or --domain, not both")
    if no_open and decision != "allow":
        raise ValueError("--no-open goes with allow (of a browser question)")
    if name and decision != "allow":
        raise ValueError("--name goes with allow (of a connection question that offers its name)")
    allow_name = bool(name)  # (NAME below is each match's run)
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
        offer = name_offer(question) if allow_name else None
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
            if canary_in_name(record, host):  # looked up here, the token would leave through this host's DNS
                raise ValueError(f"{shown(host)} carries a canary token of the run: it is never looked up")
            # A run with --vpn: through the VPN's resolvers (its container), never past it. Allowing a name pins its
            # addresses: one that has none (it does not exist, no A/AAAA record, a reserved name) closes the question
            # - its answer can find nothing later either (user 2026-11-20); one that failed for now keeps it open.
            try:
                resolved = name_lookup(host, record, resolver, ident)
            except NoSuchName as missing:
                return close_missing(name, record, question, ident, missing, scope, auto, out, released)
            addresses = public_addresses(host, resolved)
            if len(addresses) < len(resolved):
                notes.append("not opened (not public): " + ", ".join(a for a in resolved if a not in addresses))
            reply["addresses"] = addresses
            pin = {host: addresses}  # (after the sandbox opened them: see PIN_WAIT)
            notes.append(f"{host} -> {', '.join(addresses)}")
            if scope == "always":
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
                (opener or open_browser)(url)
        path = write_answer(record, ident, reply)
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
            net().update_hosts(record, pin)
        elif decision == "allow" and kind == "connect" and not later and not auto and not released:
            # The sandbox opens the address when it reads the answer (0.2 s): said "allowed" only once it did - a
            # refusal (the kill switch, nft) is an error here, as the page, the web interface and a phone show it.
            applied = wait_done(path.with_suffix(".done"), min(wait, PIN_WAIT))
            if applied.get("decision") == "deny":
                raise not_applied(ident, applied, name, scope)
        if kind == "browser":  # nobody waits for these in the sandbox
            path.with_name(f"{ident}.done").write_text(json.dumps({**reply, "reason": answered_reason(reply)}))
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
            elif kind == "connect" and not later.get("blocked"):
                later, details, note = proven(question, result, later, details)
                notes += [note] if note else []
            if result.get("decision") == ("deny" if later.get("blocked") else "allow"):
                try:
                    remember(record["workspace"], **later, details=details)
                    # No confirmation before an "always" (a click acts): its line says what outlives the run.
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
                except OSError as exc:  # (a store that cannot be read: left as it is, read_store)
                    notes.append(f"not remembered for the project: {shown(exc, 500)}")
            else:
                notes.append("not remembered for the project: the sandbox did not apply it ("
                             f"{shown(result.get('reason', 'no reply'), 200)})")
        LOG.info("approvals", f"{shown(name)}: question {shown(ident, 80)} answered {decision} ({scope}"
                              f"{', automatically: --ask allow' if auto else ''}): {describe(question)}"
                              + "".join(f"; {shown(note, 300)}" for note in notes))
        held = held_text(decision, scope) if not auto else ""
        out(f"{shown(name)}: {decision} ({scope}{', automatically: --ask allow' if auto else ''}): {describe(question)}"
            + (f"\n  {held}" if held else "") + "".join(f"\n  {shown(note, 1000)}" for note in notes))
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


def release_from_question(run, record, question, scope, domain=None, resolver=None, out=print, confirm=None,
                          wait=RELEASED_WAIT, waiting=True):
    """Release what connection QUESTION of RUN (its RECORD) names, as `sandbox-ai net allow RUN` releases it (the
    same checks: the policy, the security mode, the run's network, a shared service's risk): DOMAIN (True: the
    claimed name's registrable domain, default_domain; else one of domain_levels) - `--allow-domain DOMAIN`, below a
    shared service `--allow-host DOMAIN --allow-shared-wildcard '*.DOMAIN'` once CONFIRM(risk) said yes; always also
    `--keep` (the project's trusted .sandbox-ai.json: approved.json takes no wildcard) -, or the claimed NAME itself
    (`--allow-host NAME --public-only`; always: approved.json, as an offered name's "always"). SCOPE run or always
    (the caps of the policy and the run's security mode as for any answer); never once - it would let this one
    connection pass on the agent's claim. WAITING (the question is open): its connection goes on once the release
    covers it (the supervisor's ApprovalBroker.covered: by address, or by name where it proves the name), looked for
    up to WAIT seconds; otherwise it stays open, said. Returns {"released": [...], "went_on": bool}."""
    ident = question.get("id")
    host = claimed_name(question)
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
        if scope == "always":
            tokens.append("--keep")
        values = [chosen, "*." + chosen]
    else:
        if not policy_allows_host(host):
            raise ValueError(f"{shown(host)} lies outside the administrator's policy (allow_hosts)")
        tokens, values = ["--allow-host", host, "--public-only"], [host]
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
    human. Refused for the run at once, with why (AUTO_REFUSED): what no answer may allow (a lookup in a run that
    approves only once, a name with a canary token, outside the administrator's policy or without a public
    address)."""
    answer_with = answer_with or answer
    kind, ident = question.get("kind"), question.get("id")
    runs = {record.get("run", "run"): record}
    if auto_skipped(question) or (kind == "browser" and canary_in_name(record, question.get("url", ""))):
        return None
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


QUESTION_NAMES = {("allow", "once"): "once", ("allow", "run"): "run", ("allow", "always"): "always",
                  ("deny", "run"): "deny", ("deny", "always"): "never"}


def desktop_question(title, text, ident, actions=QUESTION_ACTIONS, answer_with=None, seconds=60, runner=None,
                     question=None, record=None):
    """A notification with buttons; the button clicked answers question IDENT as `sandbox-ai approvals` would.
    With QUESTION (and its run's RECORD) the buttons are its choices: Allow once, Allow for this run, Allow always,
    Deny for this run, Block always, those not possible named with why in the text; without, ACTIONS, "Allow always" left out
    when the administrator's policy caps the scope. A question or a browser request is not shown while the desktop
    app or the web interface watches the questions (watched): they ask, one prompt per question (a canary's alarm
    is shown all the same). Runs until clicked or expired (one thread per question)."""
    import html
    if not shows(alarm=actions not in (QUESTION_ACTIONS, BROWSER_ACTIONS)):  # a canary's buttons: an alarm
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
        for choice in found:
            if unseen and choice["decision"] == "allow":
                continue
            if choice.get("name") and choice["scope"] == "once":
                continue  # (a notification has room for few buttons: the name for the run and always)
            if choice["enabled"]:
                offered.append((("name-" + choice["scope"]) if choice.get("name") else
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
    command = ["notify-send", "--app-name=sandbox-ai", "--urgency=critical", "--wait",
               f"--expire-time={seconds * 1000}", *[f"--action={name}={label}" for name, _, _, label in offered],
               title, text]
    try:
        chosen = (runner or subprocess.run)(command, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                            timeout=seconds + 5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    for name, decision, scope, _ in offered:
        if chosen == name:
            said = []
            try:
                (answer_with or answer)(ident, decision, scope, out=said.append,
                                        **({"name": True} if name.startswith("name-") else {}))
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
    while not stop.wait(interval):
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
                threading.Thread(target=buttons, args=(title, describe(item), item.get("id")), daemon=True,
                                 kwargs={"question": item, "record": run_record(directory)}).start()
            else:
                notify(title, f"{describe(item)}\n" + ("" if arguments_whole(item) else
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


def desktop_notification(title, text, urgency="critical", alarm=False):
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
    urgency = urgency if urgency in ("low", "normal", "critical") else "critical"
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


def phone_words(question):
    """(what, detail) of QUESTION for a phone message: WHAT in general words; DETAIL the destination, name, host or
    tool - never a tool call's arguments, a URL's path or query, a file's contents."""
    kind = question.get("kind")
    what = PHONE_WORDS.get(kind, "asks a question")
    if kind == "connect":
        detail = question.get("destination")
        if question.get("host"):
            detail = f"{question['host']} ({detail})"
    elif kind in ("dns", "name"):
        detail = question.get("name")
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
            if auto:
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
                threading.Thread(target=desktop_question, daemon=True, args=(
                    f"sandbox-ai: open a URL? ({asker})" if asker else "sandbox-ai: open a URL?",
                    url[:300], ident, BROWSER_ACTIONS)).start()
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
                ("a request that", "malformed"), ("a Connection header that names ", "malformed"))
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


def refusal_kind(reason, approval=None, rule=None, ruleset=None):
    """Which of BLOCKED_KINDS a refusal is, by its REASON, its APPROVAL (the log's) and its RULE and RULESET."""
    reason = str(reason or "")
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
    """Why, in plain words, and what to do: for `approvals blocked` (the app says it in its own language)."""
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
                                           "new-name": "a brand-new package name"}.get(rule, shown(rule, 40)) + ")"
        if kind == "rule":
            return f"{by_rule} refuses this download; sandbox-ai packages says what would allow it"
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
                "--upstream-ca HOST=FILE verifies it against its own CA (--llm has --ca)")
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
    temporary = path.with_name(f".{path.name}.{os.getpid()}-{threading.get_ident()}")
    with contextlib.suppress(OSError):
        temporary.write_text(json.dumps({**result, "id": ident}))
        os.replace(temporary, path)


def redecide(ident, action, runs=None, out=print, mark=True):
    """Change what a running sandbox decided about its answered (or unanswered) question IDENT for the rest of the
    run: ACTION allow or deny (for the run), or forget (its next request is asked again). Through the supervisor's
    control op decide, which holds the security mode's and the policy's caps; only the human reaches it."""
    if action not in ("allow", "deny", "forget"):
        raise ValueError("allow, deny or forget")
    found = answered_question(ident, runs)
    if found is None:
        raise ValueError(f"no answered question {shown(ident)} of a running sandbox; see sandbox-ai approvals history")
    name, record, question = found
    if record.get("mcp") and not record.get("pid"):
        raise ValueError(f"{shown(name)} is an MCP server of its own: its decisions last until it stops "
                         "(sandbox-ai mcp stop) and cannot be changed during its run")
    if action == "allow" and widest_answer(question, record, policy_scope()) == "once":
        raise ValueError(f"{shown(name)} approves at most once (its security mode or the administrator's policy): "
                         f"ask again (sandbox-ai approvals ask-again {shown(ident)}) and answer the next question")
    answer = net().ask(record["directory"], {"op": "decide", "action": action, "question": ident})
    notes = [note for note in answer.get("notes") or [] if isinstance(note, str)]
    if mark and action in ("deny", "forget"):
        # An allowed name: what its answer opened is closed again, as the supervisor does for a connection (the
        # name's pin and its addresses are the host's to take back: its note only said that they stay).
        closed = take_name_back(record, question, answer)
        if closed:
            notes = [note for note in notes if not note.startswith(NAME_STAYS)] + [closed]
    if mark:
        mark_changed(record, ident, action if action != "forget" else None, forgotten=action == "forget")
    said = {"allow": "allowed for the rest of the run", "deny": "denied for the rest of the run",
            "forget": "forgotten: its next request is asked again" if answer.get("forgot") else
            "nothing was remembered for it: its next request is asked"}[action]
    out(f"{shown(name)}: {said}: {describe(question)}")
    for note in notes:
        out(f"  {shown(note, 1000)}")
    return answer


NAME_STAYS = "the name stays pinned"  # the start of the supervisor's note (runtime.ApprovalBroker.control)


def take_name_back(record, question, answer):
    """After deny or ask-again on the lookup QUESTION that was allowed (the run's decision ANSWER["was"], or the
    question's recorded result): the name unpinned and its addresses closed for the running sandbox RECORD
    (`sandbox-ai net revoke RUN --allow-host NAME`: no lookup; an address another allowed name needs stays). The note
    that says so, or why it stays; None when there is nothing to take back (no lookup, not allowed, not pinned by an
    answer of this run: a name of the start's own options is not this question's to close)."""
    target = question_target(question) if question.get("kind") == "dns" else None
    was = answer.get("was") if isinstance(answer.get("was"), dict) else {}
    result = question.get("result") if isinstance(question.get("result"), dict) else {}
    if not target or "allow" not in (was.get("decision"), result.get("decision")):
        return None
    host = target["host"]
    if host not in net().remembered(record):
        return None
    said = []
    try:
        status = net().main(["revoke", str(record.get("run")), "--allow-host", host], out=lambda line: None,
                            err=said.append)
        why = f" ({shown(' '.join(said), 300)})" if status != 0 and said else ""
    except (ValueError, OSError) as exc:
        status, why = 1, f" ({shown(exc, 300)})"
    if status == 0:
        LOG.info("approvals", f"{shown(record.get('run'))}: {shown(host)} unpinned and closed again (its allowed "
                              f"lookup, question {shown(question.get('id'), 80)}, was taken back)")
        return (f"{host} is no longer pinned and its addresses are closed again (a connection open now stays open "
                "until it ends)")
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


def ruleset_file(record, ruleset):
    """(path, how) of the ruleset named RULESET in the run RECORD: how is "own" (your rules.json), "project" (the
    project's own ruleset: its project file, or the board's copy of it) or "other" (a preset's, someone else's)."""
    name = str(ruleset or "")
    if name in ("project", ".sandbox-ai.json"):
        return None, "project"
    if name == "rules.json":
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
                            "later start")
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


def decide_again(found, decision, scope, out=print):
    """`approvals allow|deny ID` on a question FOUND (run, record, question) answered or refused already: what the run
    decided is changed for the rest of it (redecide); "allow --scope always" keeps it for the project too."""
    name, record, question = found
    kind, ident = question.get("kind"), question.get("id")
    if decision == "deny":
        if scope != "run":
            raise ValueError(f"question {shown(ident)} was answered or refused already: deny it for the rest of the run "
                             "(--scope run); a name or address is blocked always while its question is open")
        redecide(ident, "deny", out=out)
        return 0
    if scope == "once":
        raise ValueError(f"question {shown(ident)} was answered or refused already: allow it for the rest of the run "
                         f"(--scope run), or let it be asked again: sandbox-ai approvals ask-again {shown(ident)}")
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
        addresses = public_addresses(host, resolved)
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
        return status
    raise ValueError(f"a {shown(kind, 20)} question is allowed at most for the run (--scope run)")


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
            "project decides it without asking (sandbox-ai approvals kinds RUN KEY=ask takes it back for the run; "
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
                or value == "default" and runtime().decide_split(category)[0] in GUARD_CATEGORIES):
            raise ValueError(f"{shown(word, 100)}: CATEGORY=VALUE with CATEGORY one of {', '.join(DECIDE_CATEGORIES)} "
                             "or KIND@HOST for pushes and the URL guard's kinds (a DNS name in lower case) and VALUE "
                             "ask, allow or deny; proxy-requests: deny, ask, allow-inner, allow; embedded-urls: "
                             "report, ask, block, allow; relays: deny, ask, allow; exfil: deny, ask, allow, allow-oob; "
                             "untrusted-certs: deny (the failure is mirrored), ask, allow (a certificate of the session "
                             "CA); revocation: soft (a revoked certificate fails, an unknown status passes), hard (an unknown status fails too), "
                             "off (the CA is not asked); xss, sqli, path-traversal, command-injection, destructive-http, destructive-sql: allow, "
                             "report, ask, block, then optionally +except=SUBRULE[:ask] or +allow=LABEL,...; "
                             "test-actions: all, none or ids; default: the URL guard's kind as without a setting")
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
    changed, answered_now = {}, 0
    for category, value in pairs:
        changed = decide_kind(record, {"action": "set", "category": category, "value": value})
        answered_now += changed.get("answered") or 0
    current = (changed or decide_kind(record, {"action": "list"})).get("decide") or {}
    result = {category: current.get(category, runtime().GUARD_DEFAULTS.get(category, "ask"))
              for category in DECIDE_CATEGORIES if category != "test-actions" or "test-actions" in current}
    result.update({key: value for key, value in sorted(current.items()) if "@" in key and decide_key_valid(key)})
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
                        **({"kept": kept} if keep else {})}, indent=2))
        return result
    width = max(len(category) for category in result)
    for category, value in result.items():
        out(f"{category:<{width}}  {value}")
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
    lines = [f"pentest profile: {shown(profile['name'], 80)}",
             f"  scope:  {shown(', '.join(profile['scope']) or 'every host', 400)}",
             f"  rate:   {'none' if not profile.get('rate') else format(profile['rate'], 'g') + ' requests a second per target host'}",
             f"  window: {shown(text, 300)}"]
    width = max([len(kind) for kind in profile["decide"]] or [0])
    lines += [f"  {kind:<{width}}  {value}" for kind, value in profile["decide"].items()]
    return lines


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
            out(f"{shown(entry['name'], 80)} ({'built-in, read-only' if entry['builtin'] else 'yours'}): "
                f"{shown(entry['description'], 300)}")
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
        out(f"question: {shown(ident)}\nsandbox:  {origin(record) or shown(name)}\nkind:     "
            f"{shown(question.get('kind'), 40)}\nasked:    {shown(question.get('time'), 40)}\nstate:    {state}\n"
            f"what:     {describe(question)}")
        text = question_details(question)
        if text:
            out("arguments in full, as the call will send them (pretty-printed JSON; credentials redacted):")
            out(text)
        if result is None:
            out(f"answer: sandbox-ai approvals allow|deny {shown(ident)} [--scope once|run]")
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
            if args.scope not in (None, "run") or (args.command == "allow" and (args.name or args.domain is not None)):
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
        if getattr(args, "name", False) and not still_open:
            raise ValueError(f"--name answers an open question; {shown(args.id)} is answered already or gone (release "
                             "the name with sandbox-ai net allow RUN --allow-host NAME)")
        if args.command in ("allow", "deny") and ID.fullmatch(args.id) and not still_open:
            found = answered_question(args.id)
            if found is not None:
                return decide_again(found, args.command, args.scope or "run", out)
        if args.command == "allow" and args.scope is None and (domain is not None or args.name and not any(
                q.get("id") == args.id and name_offer(q) for _, _, q in questions(late=True))):
            args.scope = "run"  # (a domain, a name only claimed: released for the run at least)
        if args.command == "allow" and args.scope is None:
            args.scope = "once"
        if args.command == "remembered":
            known = remembered()
            if args.json:
                out(json.dumps(known, indent=2))
            elif not known:
                out("nothing is allowed or blocked always")
            for project, entry in ({} if args.json else known).items():
                out(shown(project, 1000))
                details = entry.get("details", {})
                for verb, fields in (("allow", ("hosts", "tcp", "mcp_requests", "privacy_warnings", "push_warnings",
                                          "kept_domains")),
                                     ("block", ("blocked_hosts", "blocked_tcp"))):
                    for field in fields:
                        for value in entry.get(field, []):
                            out(f"  {verb} {shown(value)}  {origin_of(details.get(detail_key(field, value)), field)}")
            return 0
        if args.command == "forget":
            if not forget(args.project, args.entry):
                raise ValueError(f"{shown(args.entry)} is not remembered for {shown(args.project, 1000)}")
            out(f"forgot {shown(args.entry)} for {shown(args.project, 1000)}; it applies from the next start")
            return 0
        if args.command == "watch":
            entries, stamp = watched_list(args.state, args.since, args.timeout, ended=not args.no_ended)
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
                    f" ({result.get('scope')})" if result.get("scope") and entry["state"] in ("allowed", "refused")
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
                chosen = loaded.choose(runs, args.run, command="approvals history")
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
               **({"domain": domain, "confirm": confirm} if domain is not None else {}))
        return 0
    except (ValueError, OSError) as exc:
        print(f"sandbox-ai approvals: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
