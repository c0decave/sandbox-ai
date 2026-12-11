"""The test actions: what a security test does that sandbox-ai's URL guard would stop, as one model.

A test of a web application sends URLs to its target (SSRF), asks a server it reaches to forward a request (a proxy
request), goes through a relay service, calls an out-of-band callback service or - on purpose - a paste site. Each is a
category here, with the decision (--decide) that loosens it, its values and its default. `--decide test-actions=all`,
`test-actions=ssrf,proxy-requests` and `test-actions@HOST=...` loosen a chosen set at once; the kind's own decision
(`--decide embedded-urls@HOST=block`) is more specific and wins (runtime.guard_scope: a host over the run, the kind's
own over the set).

The attack patterns (xss, sqli, path-traversal, command-injection, destructive-http, destructive-sql) are detected in the
request's content: their values are allow (not looked for), report (passes, recorded), ask and block, with finer rules
in the value itself - `--decide sqli@HOST=allow+except=destructive-sql` (SQL injection allowed, destructive SQL not),
`destructive-sql=block+allow=update-with-where`: see docs/design/test-actions.md. Nothing is looked for unless a decision
or test-actions names it. A category WITHOUT detection would be registered all the same and say so (`detected` false).

The values the in-sandbox proxy needs (the ids, the kind each loosens, "all") live in runtime.py (TEST_ACTION_*,
GUARD_*): the proxy runs from that one file. This module is the description the host side shows; a test keeps both
alike."""
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
_runtime = None


def runtime():
    """runtime.py (loaded once)."""
    global _runtime
    if _runtime is None:
        spec = importlib.util.spec_from_file_location("runtime_for_test_actions", HERE / "runtime.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _runtime = module
    return _runtime


def runtime_labels(category):
    """The labels (sub-rules a value may name with +allow=) of the attack CATEGORY, from runtime.py."""
    return list(runtime().ATTACK_LABELS[category])


# id -> description. "decide": the decision (--decide KIND) it loosens; "allow": the value that does; "default": what the
# kind does without a decision; "detected": the proxy finds it today; "exceptions": room for finer rules (a list of
# {"allow", "except"} sub-rules, later; empty now); "opens": what allowing it opens, in plain words.
ACTIONS = [
    {"id": "ssrf", "title": "SSRF: URLs in requests", "decide": "embedded-urls", "allow": "allow", "detected": True,
     "values": ["report", "ask", "block", "allow"], "default": "report where the host is allowed, asked where it is not, "
                                                              "blocked there in the modes high and paranoid",
     "detects": "a URL in the path, query, body or a non-standard header of a request, plain, percent-encoded, base64 "
                "or hex: what a server could be made to fetch",
     "opens": "the target may be sent URLs to hosts this run may not reach"},
    {"id": "proxy-requests", "title": "Proxy requests", "decide": "proxy-requests", "allow": "allow-inner",
     "detected": True, "values": ["deny", "ask", "allow-inner", "allow"], "default": "deny",
     "detects": "a request that asks the server it reaches to forward it (an absolute URL as the target, CONNECT)",
     "opens": "allow-inner: only to hosts the run may reach anyway; allow: to any host (the proxy then cannot see "
              "where things go)"},
    {"id": "relays", "title": "Relay services", "decide": "relays", "allow": "allow", "detected": True,
     "values": ["deny", "ask", "allow"], "default": "deny",
     "detects": "a service that fetches any URL for its caller (r.jina.ai, the Internet Archive's save, translation "
                "proxies, screenshot services)",
     "opens": "the relay fetches what the run's allow-list never named"},
    {"id": "oob-callback", "title": "Out-of-band callback services", "decide": "exfil", "allow": "allow-oob",
     "detected": True, "values": ["deny", "ask", "allow-oob", "allow"], "default": "deny",
     "detects": "interactsh, Burp Collaborator and the like: what blind SSRF, XXE and RCE tests call",
     "opens": "the agent and the target may reach the callback services (only them: not paste sites, tunnels, miners)"},
    {"id": "exfil", "title": "Exfiltration services", "decide": "exfil", "allow": "allow", "detected": True,
     "values": ["deny", "ask", "allow", "allow-oob"], "default": "deny", "in_all": False,
     "detects": "paste sites, anonymous file transfer, request catchers, public tunnels, mining pools",
     "opens": "what the agent sends there leaves the sandbox for anyone: never part of \"all\", named on purpose"},
    {"id": "xss", "title": "Cross-site scripting payloads", "decide": "xss", "allow": "allow", "detected": True,
     "values": ["allow", "report", "ask", "block"], "default": "off: not looked for",
     "detects": "script tags, event handler attributes, javascript: URLs, svg/onload, iframe srcdoc, alert()/prompt() and "
                "the common polyglots, in the path, query, body, non-standard headers and cookies, in every encoding",
     "opens": "allow: nothing is looked for; report: the payloads pass and are recorded",
     "labels": runtime_labels("xss")},
    {"id": "sqli", "title": "SQL injection payloads", "decide": "sqli", "allow": "allow", "detected": True,
     "values": ["allow", "report", "ask", "block"], "default": "off: not looked for",
     "detects": "read-only injection: ' OR 1=1, UNION SELECT, a comment that ends the statement, SLEEP/BENCHMARK/pg_sleep/"
                "WAITFOR, error-based functions, probes of the schema, blind comparisons",
     "opens": "the payloads pass; with +except=destructive-sql the statements that change or destroy data do not",
     "exceptions": [{"allow": "sqli", "except": "destructive-sql"}], "labels": runtime_labels("sqli")},
    {"id": "path-traversal", "title": "Path traversal", "decide": "path-traversal", "allow": "allow", "detected": True,
     "values": ["allow", "report", "ask", "block"], "default": "off: not looked for",
     "detects": "../ in every spelling, absolute paths to sensitive files (/etc/passwd, win.ini ...), file wrappers "
                "(php://filter), NUL bytes",
     "opens": "allow: nothing is looked for; report: the payloads pass and are recorded",
     "labels": runtime_labels("path-traversal")},
    {"id": "command-injection", "title": "Command injection payloads", "decide": "command-injection", "allow": "allow",
     "detected": True, "values": ["allow", "report", "ask", "block"], "default": "off: not looked for",
     "detects": "a shell separator and a command (;id, |whoami, && curl), `...` and $(...), reverse shells, shell evasion; "
                "and, as a sub-rule of its own, destructive commands (rm -rf, mkfs, dd if=, shutdown, a fork bomb)",
     "opens": "the payloads pass; with +except=destructive-commands the destructive commands do not",
     "exceptions": [{"allow": "command-injection", "except": "destructive-commands"}],
     "labels": runtime_labels("command-injection")},
    {"id": "destructive-http", "title": "Destructive HTTP requests (DELETE, PUT, PATCH against a target)",
     "decide": "destructive-http", "allow": "allow", "detected": True, "in_all": False,
     "values": ["allow", "report", "ask", "block"], "default": "off: not looked for",
     "detects": "the methods DELETE, PUT, PATCH and WebDAV's PROPFIND/MOVE/COPY, the same through a method override, and a "
                "POST to a path that begins with delete, remove, destroy, drop, purge, wipe, truncate or erase "
                "(not delete-preview, delete-dry-run, purge-cache-status and the like)",
     "opens": "what changes or destroys data on the target passes: named on purpose, never part of \"all\"",
     "labels": runtime_labels("destructive-http")},
    {"id": "destructive-sql", "title": "Destructive SQL (DROP, DELETE, TRUNCATE, UPDATE, INSERT ...)",
     "decide": "destructive-sql", "allow": "allow", "detected": True, "in_all": False,
     "values": ["allow", "report", "ask", "block"], "default": "off: not looked for",
     "detects": "SQL that changes or destroys data or the database: DROP, TRUNCATE, DELETE FROM, ALTER, CREATE/DROP USER, "
                "GRANT, UPDATE ... SET (update-with-where is its own label), INSERT INTO, xp_cmdshell, INTO OUTFILE, "
                "LOAD DATA, COPY ... TO PROGRAM, SHUTDOWN, also stacked behind a ;",
     "opens": "what changes or destroys data in the target's database passes: named on purpose, never part of \"all\"",
     "labels": runtime_labels("destructive-sql")},
]
for _action in ACTIONS:
    _action.setdefault("in_all", _action["detected"])
    _action.setdefault("exceptions", [])  # finer rules inside a category, later (docs/design/test-actions.md)
    if not _action["detected"]:
        _action.setdefault("note", "no detection yet: allowing it changes nothing")
BY_ID = {action["id"]: action for action in ACTIONS}
NOTE_UNDETECTED = "detection comes later: nothing holds this back yet, and allowing it changes nothing"

# What the "pentest preset" sets for the scope's hosts (the pentest presets and the app's button): URLs in requests to
# the scope are allowed, proxy requests pass where the inner host is allowed anyway - and the callback services stay off
# until ticked (they are a decision of their own: exfil=allow-oob). Then the attack patterns (runtime.PENTEST_VALUES): the
# payloads of a test pass, the dangerous operations do not - SQL injection allowed except destructive SQL (blocked), command
# injection allowed except destructive commands, XSS and path traversal allowed, DELETE/PUT/PATCH asked about.
PENTEST_DECISIONS = {"embedded-urls": "allow", "proxy-requests": "allow-inner"}
PENTEST_PRESET = {**PENTEST_DECISIONS, **runtime().PENTEST_VALUES}


def ids():
    """The ids of every test action, detected or not."""
    return [action["id"] for action in ACTIONS]


def detected_ids():
    """The ids of the actions the proxy detects today."""
    return [action["id"] for action in ACTIONS if action["detected"]]


def settings_for(selected, hosts=()):
    """{KEY: VALUE} of --decide the test actions SELECTED (ids; an undetected one is left out: it loosens nothing)
    stand for, as one decision per kind (and per host of HOSTS, else for the run): what the app writes."""
    value = {}
    for item in selected:
        action = BY_ID.get(item)
        if action is None or not action["detected"]:
            continue
        if action["decide"] == "exfil" and "allow" in (value.get("exfil"), action["allow"]):
            value["exfil"] = "allow"  # (all the services: the callback group is part of it)
        else:
            value[action["decide"]] = action["allow"]
    return {f"{kind}@{host}" if host else kind: setting for host in (list(hosts) or [None])
            for kind, setting in value.items()}


def state(decided):
    """[{**action, "state": ...}] each action with what DECIDED ({KEY: VALUE}, the run's decisions) does for it now:
    "allowed" (its loosening decision is set for the run), "hosts" (for some hosts only), "default". An action without
    detection says so and is never "allowed"."""
    result = []
    for action in ACTIONS:
        found = dict(action)
        if not action["detected"]:
            found.update(state="not-detected", note=NOTE_UNDETECTED)
        else:
            kind = action["decide"]
            attack = kind in runtime().ATTACK_CATEGORIES
            wanted = (action["allow"],) if action["id"] != "oob-callback" else ("allow-oob", "allow")
            if attack:  # (a value is a base and modifiers: allow+except=destructive-sql is an allow with a rule held back)
                def base(setting):
                    return setting.partition("+")[0]
                wanted = ("allow", "report")
            else:
                def base(setting):
                    return setting
            whole = base(decided.get(kind, "")) in wanted
            hosts = sorted(key.partition("@")[2] for key, setting in decided.items()
                           if key.startswith(f"{kind}@") and base(setting) in wanted)
            spec = runtime().test_actions_spec(decided["test-actions"]) if decided.get("test-actions") else ()
            if whole or action["id"] in spec:
                found["state"] = "allowed"
            elif hosts:
                found.update(state="hosts", hosts=hosts)
            elif attack and (base(decided.get(kind, "")) in ("ask", "block") or any(
                    key.startswith(f"{kind}@") and base(setting) in ("ask", "block") for key, setting in decided.items())):
                found["state"] = "held"  # (asked about or blocked: the protection this category gives)
            else:
                found["state"] = "default"
        result.append(found)
    return result
