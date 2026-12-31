#!/usr/bin/env python3
"""sandbox-ai rules check|show|reload|builtin|audit: the rulesets of the starts (docs/guide/approvals.md "Rulesets").

  sandbox-ai rules check [FILE ...] [--project DIR] [--json]
        check rulesets: the FILEs (as --rules reads them), else yours (~/.config/sandbox-ai/rules.json), the
        administrator's policy and the project file of DIR (default: here)
  sandbox-ai rules show [--agent AGENT] [--project DIR] [--json] [-- OPTIONS]
        the rulesets a start of AGENT in DIR with OPTIONS would have, in order, each with where it comes from
  sandbox-ai rules show NAME [--json]
        the HTTP rules the running start NAME holds now (its connection proxy's)
  sandbox-ai rules reload NAME [--json]
        the running start NAME reads its HTTP rules anew: your rules.json, its --rules files and its trusted project
        file's "rules" as they are now; the administrator's policy, the security mode, --publish, --telemetry and
        --allow-http stay as the start had them
  sandbox-ai rules builtin [NAME [--audit]] [--json]
        sandbox-ai's own rulesets (--rules builtin:NAME): github-persistence, destructive, mcp-no-credentials,
        secret-files; NAME prints one (--audit: with "mode": "audit", to save and try first)
  sandbox-ai rules audit [--project DIR | --log-dir DIR] [--run RUN] [--json]
        what the rulesets with "mode": "audit" would have decided in the project's runs (nothing of it was enforced)
  sandbox-ai rules receive [--json] < RULESET
        keep the ruleset given on standard input (checked) as a file of yours outside every workspace and print its
        path, for --rules: how the desktop app gives a board's project ruleset to a start on another host

Each ruleset decides on its own and the strictest decision wins: a reload can loosen your own rules, never what
the policy or the security mode decide. MCP, tool and device rules are read at a start only (they are named when a
reload sees them).
"""
import argparse
import contextlib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import threading

HERE = Path(__file__).resolve().parent
LOADING = threading.RLock()
SECTIONS = ("http", "mcp", "devices", "tool")
RELOAD_BYTES = 3 << 20  # what one reload may send (the control socket takes up to runtime.CONTROL_LIMIT)
RECEIVED = "received-rules"  # XDG_CONFIG_HOME/sandbox-ai/received-rules/SHA256.json: rules receive
_modules = {}


def module(name):
    with LOADING:
        if name not in _modules:
            spec = importlib.util.spec_from_file_location(f"sandbox_ai_{name}_for_rules", HERE / f"{name}.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            if name != "agent_sandbox" and hasattr(loaded, "_launcher"):
                loaded._launcher = module("agent_sandbox")
            _modules[name] = loaded
        return _modules[name]


def launcher():
    return module("agent_sandbox")


def printable(value):
    return launcher().printable(str(value))


def counts(source):
    """{section: number of rules, "untrusted": number of untrusted sources} of a checked ruleset."""
    return {**{section: len(source.get(section, [])) for section in SECTIONS},
            "untrusted": len(source.get("untrusted", []))}


def summary(source):
    """One line: how many rules of each kind, and the defaults other than allow."""
    found = counts(source)
    parts = [f"{found['http']} HTTP", f"{found['mcp']} MCP", f"{found['tool']} tool", f"{found['devices']} device"]
    text = ", ".join(parts) + " rules"
    if found["untrusted"]:
        text += f", {found['untrusted']} untrusted source{'s' if found['untrusted'] != 1 else ''}"
    strict = [f"{key} {value}" for key, value in source.get("defaults", {}).items() if value != "allow"]
    text += f"; defaults: {', '.join(strict)}" if strict else ""
    # its "packages" section: what it has the package guard decide (the strictest of all rulesets holds)
    packages = source.get("packages") if isinstance(source.get("packages"), dict) else {}
    text += "; package guard: " + ", ".join(f"{key} {packages[key]}" for key in sorted(packages)) if packages else ""
    # its "secrets" section: what it has the secret guard do about a secret on its way to another host
    secrets = source.get("secrets") if isinstance(source.get("secrets"), dict) else {}
    return text + ("; secret guard: " + ", ".join(f"{key} {secrets[key]}" for key in sorted(secrets))
                   if secrets else "")


# --- check ---------------------------------------------------------------------------------------------------------

def project_file(directory=None):
    l = launcher()
    return l.config_key(Path(directory or os.getcwd()) / l.CONFIG_NAME)


def check(files=(), project=None):
    """[{"name", "path", "ok", "error"?, "counts"?, "defaults"?, "trusted"?}] of the rulesets checked."""
    l = launcher()
    RUNTIME = l.RUNTIME
    results = []

    def checked(name, path, read):
        entry = {"name": name, "path": str(path) if path else None}
        try:
            source = read()
        except OSError as exc:  # its reason, not the descriptor's number of an os.open
            return results.append({**entry, "ok": False, "error": exc.strerror or str(exc)})
        except ValueError as exc:
            return results.append({**entry, "ok": False, "error": str(exc)})
        results.append({**entry, "ok": True, "counts": counts(source), "defaults": source["defaults"],
                        "summary": summary(source)})
    if files:
        for given in files:
            try:
                path = l.rules_file(given)
            except Exception as exc:  # noqa: BLE001 - builtin:NAME that does not exist (argparse's error type)
                results.append({"name": str(given), "path": None, "ok": False, "error": str(exc)})
                continue
            checked(l.ruleset_label(path), Path(path).expanduser().absolute(),
                    lambda path=path: l.read_ruleset(Path(path).expanduser(), l.ruleset_label(path)))
        return results
    user = l.user_rules_file()
    if user.exists() or user.is_symlink():
        checked(l.RULES_NAME, user, lambda: l.read_ruleset(user, l.RULES_NAME))
    try:
        policy = l.load_policy()
    except ValueError as exc:
        results.append({"name": "policy", "path": str(l.POLICY_FILE), "ok": False, "error": str(exc)})
        policy = {}
    if "rules" in policy:
        checked("policy", l.POLICY_FILE, lambda: RUNTIME.Ruleset.validated(policy["rules"], "policy rules"))
    path = project_file(project)
    if path.exists() or path.is_symlink():
        def read_project():
            try:
                data = l.read_config_bytes(path)
                document = json.loads(data.decode("utf-8"))
            except (UnicodeDecodeError, ValueError, RecursionError) as exc:
                raise ValueError(f"{path}: not valid JSON ({exc})") from None
            results_trust["trusted"] = l.trusted_configs(note=lambda text: None).get(str(path)) == \
                hashlib.sha256(data).hexdigest()
            if not isinstance(document, dict) or "rules" not in document:
                raise LookupError
            return RUNTIME.Ruleset.validated(document["rules"], "project rules")
        results_trust = {}
        try:
            checked("project", path, read_project)
        except LookupError:
            pass  # a project file without rules
        else:
            results[-1]["trusted"] = results_trust.get("trusted", False)
    return results


def show_check(results, out, as_json):
    if as_json:
        out(json.dumps({"rulesets": results, "ok": all(entry["ok"] for entry in results)}, indent=2))
    t = module("textout")
    if not results and not as_json:  # (the file this machine reads - XDG_CONFIG_HOME -, not a path of the docs)
        out(f"no rulesets: none of yours ({t.home_short(str(launcher().user_rules_file()))}),")
        out("  none in the administrator's policy, none in the project file here")
    if results and not as_json:
        rows = []
        for entry in results:
            trust = "" if entry.get("trusted", True) else " - the project file is not trusted (sandbox-ai wizard trust)"
            where = f" ({t.home_short(printable(entry['path']))})" if entry.get("path") else ""
            rows.append([t.state("ok" if entry["ok"] else "error"), printable(entry["name"]),
                         (f"{entry['summary']}{trust}" if entry["ok"] else printable(entry["error"])) + where])
        t.table(["STATE", "RULESET", "SUMMARY"], rows, out=out, indent=0)
    for entry in [] if as_json else results:  # (shown and trusted right here when you trust it - dead-end r9)
        if entry["ok"] and not entry.get("trusted", True) and entry.get("path") and \
                launcher().FIXES.trust_offered(entry["path"]):
            out(f"{printable(entry['name'])} ({t.home_short(printable(entry['path']))}): trusted now")
    return 0 if all(entry["ok"] for entry in results) else 1


# --- show: the rulesets of a start ---------------------------------------------------------------------------------

def start_rulesets(agent, options=(), directory=None):
    """(a, [ruleset with "from"]) of a start of AGENT with OPTIONS in DIRECTORY, read as the launcher reads them at
    a start: the presets, the trusted project file, your defaults, the security mode and the administrator's policy
    first (load_rulesets then has what it needs)."""
    l = launcher()
    previous = os.getcwd()
    if directory:
        os.chdir(directory)
    try:
        argv = l.canonical_options([agent, *options])
        argv, _ = l.load_presets_module().apply(argv, canonical=l.canonical_options, with_mode=True, notes=[],
                                                  credential=l.copies_credential, private=l.private_source)
        argv = l.canonical_options(argv)
        a = l.parse_args(argv)
        config_path, document = l.load_project_config(a)
        merged = l.merge_config(argv, a, document) if document else argv
        if document:
            a = l.parse_args(merged)
        defaults, policy = l.load_user_defaults(a), l.load_policy()
        a = l.MODES.apply(l.launcher_namespace(), merged, a, document, config_path, defaults, policy)
        a.project_config, a.project_document = (str(config_path) if config_path else None), document
        a.canary_default, a.telemetry_default = defaults.get("canaries"), defaults.get("telemetry")
        l.check_policy(a, policy)
        sources = l.load_rulesets(a)
    except SystemExit:
        raise ValueError("these options do not parse; see sandbox-ai claude --help") from None
    finally:
        os.chdir(previous)
    files = ([str(l.user_rules_file())] if l.user_rules_file().exists() else []) + \
        [str(Path(path).expanduser().absolute()) for path in a.rules]
    shown = []
    for source in sources:
        name = source["name"]
        if name == "policy":
            where = str(l.POLICY_FILE)
        elif name.startswith("mode "):
            where = f"the security mode {name[5:]}"
        elif name.startswith((l.RULES_NAME, "--rules", "builtin:")) and files:
            where = files.pop(0)
        elif name == "project":
            where = a.project_config
        else:
            where = {"--allow-http": "the --allow-http options", "publish": "--publish",
                     "telemetry": "--telemetry (the agents' telemetry hosts)"}.get(name, name)
        shown.append({"name": name, "from": where, **source})
    return a, shown


def match_text(rule):
    """What RULE matches, in words: "host api.example.org; methods GET; path /v1/**; reason ..." (no JSON)."""
    rest = {key: value for key, value in rule.items() if key not in ("id", "decision", "priority", "addresses")}

    def said(value):
        if isinstance(value, (list, tuple, set)):
            return ", ".join(said(item) for item in (sorted(value) if isinstance(value, set) else value))
        if isinstance(value, dict):
            return ", ".join(f"{key}={said(item)}" for key, item in sorted(value.items()))
        return str(value).lower() if isinstance(value, bool) else str(value)
    text = "; ".join(f"{key} {said(value)}" for key, value in sorted(rest.items()))
    return text[:300] + ("..." if len(text) > 300 else "")


def rule_text(section, rule):
    return f"  {section:<8}{rule['id']}: {rule['decision']} {match_text(rule)}"


def show_start(sources, out, as_json, agent=None, project_config=None):
    if as_json:
        out(json.dumps({"agent": agent, "project_config": project_config, "rulesets": sources}, indent=2,
                       default=sorted))
        return 0
    if not sources:
        out("no rulesets: every request and tool call this start makes is decided by its options alone")
        return 0
    t = module("textout")
    t.prose(f"rulesets of a start of {printable(agent)} here, in order (each decides on its own, the strictest wins):",
            out=out)
    for source in sources:
        out("")
        note = f"from {t.home_short(printable(source['from'] or '?'))}: {summary(source)}"
        if len(printable(source["name"])) + 2 + len(note) <= t.width():
            t.section(printable(source["name"]), out=out, note=note)
        else:  # (a note too long beside the name: below it, wrapped, never wider than the terminal)
            t.section(printable(source["name"]), out=out)
            for line in t.fit("  " + note):
                out(t.style(line, "muted"))
        rows = [[section, printable(rule["id"]), t.state(printable(rule["decision"])), printable(match_text(rule))]
                for section in SECTIONS for rule in source.get(section, [])]
        rows += [["untrusted", printable(entry.get("id")), "-", "-"] for entry in source.get("untrusted", [])]
        if rows:
            # (a path longer than the room of its column - /api/claude_code_shared_session_transcripts/** - cut at
            # its end: never wider than the terminal; --json has it whole)
            heads = ["KIND", "RULE", "DECISION"]
            room = max(20, t.width() - 2 - sum(max(t.visible_len(row[index]) for row in [heads, *rows]) + 2
                                               for index in range(3)) - 2)
            rows = [[*row[:3], " ".join(word if len(word) <= room else t.shortened(word, room)
                                        for word in row[3].split(" "))] for row in rows]
            t.table(["KIND", "RULE", "DECISION", "MATCHES"], rows, out=out)
    return 0


# --- a running start: show and reload --------------------------------------------------------------------------------

def running(name, command):
    net = module("net")
    record = net.choose(net.running(), name, command=f"rules {command}")
    if record.get("kind") == "mcp":
        raise ValueError("an MCP server sandbox has the rules of its gateway: stop it and start it again "
                         f"(sandbox-ai stop {printable(record.get('name') or record.get('run'))})")
    return record


def show_running(name, out, as_json):
    record = running(name, "show")
    answer = module("net").ask(record["directory"], {"op": "rules", "action": "show"})
    return show_held(record, answer, out, as_json)


def show_held(record, answer, out, as_json, said=()):
    shown = printable(record.get("name") or record.get("run"))
    if as_json:
        out(json.dumps({"name": record.get("name"), "run": record.get("run"), "rules": answer.get("rules", []),
                        "reloaded": answer.get("reloaded"), "not_reloaded": answer.get("not_reloaded", [])},
                       indent=2))
        return 0
    for line in said:
        out(line)
    if not answer.get("rules"):
        out(f"{shown}: its connection proxy holds no HTTP rules")
    else:
        out(f"the HTTP rules {shown} holds" + (f" (reloaded {answer['reloaded']})" if answer.get("reloaded") else "")
            + ":")
    for source in answer.get("rules", []):
        strict = [f"{key} {value}" for key, value in source.get("defaults", {}).items() if value != "allow"]
        out(f"  {printable(source['name'])}{' (kept from its start)' if source.get('kept') else ''}: "
            f"{len(source.get('http', []))} HTTP rules" + (f"; defaults: {', '.join(strict)}" if strict else "")
            + (f": {printable(', '.join(source['http'][:20]))}" if source.get("http") else ""))
    if answer.get("not_reloaded"):
        out(f"not reloaded (read at a start only): the MCP, tool and device rules of "
            f"{printable(', '.join(answer['not_reloaded']))}; they apply from its next start")
    return 0


def trusted_document(path):
    """The trusted project file at PATH as a start reads it (the same bytes hashed and parsed); ValueError when it
    is missing, changed since it was trusted, or not trusted."""
    l = launcher()
    data = l.read_config_bytes(path)

    def trusted():
        return l.trusted_configs(note=lambda text: None).get(str(l.config_key(path))) == hashlib.sha256(data).hexdigest()
    if not trusted() and l.FIXES.trust_offered(l.config_key(path)):
        data = l.read_config_bytes(path)  # (shown and trusted here, then the reload goes on: audit r4, Q10)
    if not trusted():
        raise ValueError(f"the project file {printable(path)} changed since it was trusted (or is not): review it, "
                         f"trust it (sandbox-ai wizard trust {printable(path)}), then reload")
    try:
        document = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise ValueError(f"{printable(path)}: invalid JSON") from None
    if not isinstance(document, dict):
        raise ValueError(f"{printable(path)}: not a project file")
    return document


def reloaded_sources(record):
    """The human's rulesets of the running start RECORD, read now as its start read them: your rules.json, its
    --rules files, its trusted project file's "rules", and the administrator's policy rules if they changed since
    (one more ruleset: it can only narrow)."""
    l = launcher()
    RUNTIME = l.RUNTIME
    recorded = record.get("rules_sources")
    if not isinstance(recorded, dict):
        error = ValueError("this sandbox was started by an older sandbox-ai, which did not record its rulesets: a "
                           "restart reads them anew")
        start = record.get("start") or record.get("name")
        if isinstance(start, str) and start:  # (asked on a terminal, a button in the app: dead-end round R06)
            error.code, error.restart = "restart", ["resume", start, "--restart"]
        raise error
    files = [(l.user_rules_file(), l.RULES_NAME)] if l.user_rules_file().exists() else []
    files += [(Path(path), l.ruleset_label(path)) for path in recorded.get("files") or [] if isinstance(path, str)]
    sources, taken = [], {"policy", "--allow-http", "project", "publish", "telemetry"}
    for path, name in files:
        unique, number = name, 2
        while unique in taken:
            unique, number = f"{name} ({number})", number + 1
        taken.add(unique)
        sources.append({"name": unique, **l.read_ruleset(path, unique)})
    project = recorded.get("project_config")
    if isinstance(project, str) and project:
        document = trusted_document(Path(project))
        if "rules" in document:
            try:
                sources.append({"name": "project", **RUNTIME.Ruleset.validated(document["rules"], "project rules")})
            except RUNTIME.RuleError as exc:
                raise ValueError(str(exc)) from None
    policy = l.load_policy().get("rules")
    if policy is not None:
        sources.append({"name": "policy (now)", **RUNTIME.Ruleset.validated(policy, "policy rules")})
    return sources


def reload(name, out, as_json):
    record = running(name, "reload")
    if not record.get("proxy"):
        raise ValueError(f"{printable(record.get('name') or record.get('run'))} runs without the connection proxy "
                         "(--no-proxy): it holds no HTTP rules to reload")
    sources = reloaded_sources(record)
    # The names allowed during the run with their addresses: the reloaded rules hold for a bare address too.
    pinned = {host: entry.get("addresses", []) for host, entry in module("net").remembered(record).items()
              if isinstance(entry, dict)}
    request = {"op": "rules", "action": "reload", "rules": sources, "pinned": pinned}
    if len(json.dumps(request)) > RELOAD_BYTES:
        raise ValueError(f"these rulesets are larger than {RELOAD_BYTES >> 20} MiB together: too large to reload")
    answer = module("net").ask(record["directory"], request)
    said = [f"{printable(record.get('name') or record.get('run'))}: reloaded "
            + (", ".join(printable(source["name"]) for source in sources) or "no rulesets of yours (none now)")]
    return show_held(record, answer, out, as_json, said)


# --- receive: a ruleset sent from another machine -----------------------------------------------------------------

def received_dir():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / RECEIVED


def receive(stream, out, as_json):
    """The ruleset on STREAM (JSON, at most the launcher's CONFIG_LIMIT bytes), checked as --rules checks a file and
    kept as received-rules/SHA256.json (0600, its folder 0700; the digest of its normal form: the same ruleset is the
    same file). What the app sends to a host of `sandbox-ai hosts` for a board with the project's own ruleset (a board
    start passes --no-config: the project file there is not read) - over the SSH connection it has already, as
    --rules PATH of that start (user report 2026-11-29: "warum kann das auf einem anderen host nicht gestartet
    werden")."""
    l = launcher()
    data = stream.read(l.CONFIG_LIMIT + 1)
    data = data.encode() if isinstance(data, str) else data
    if len(data) > l.CONFIG_LIMIT:
        raise ValueError(f"the ruleset is larger than {l.CONFIG_LIMIT} bytes")
    try:
        document = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise ValueError(f"not a ruleset: not valid JSON ({exc})") from None
    source = l.RUNTIME.Ruleset.validated(document, "the ruleset received")
    text = (json.dumps(document, indent=2, sort_keys=True) + "\n").encode()
    folder = received_dir()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError(f"{printable(folder)} is no folder of yours")
    folder.chmod(0o700)
    path = folder / f"{hashlib.sha256(text).hexdigest()}.json"
    if not (path.is_file() and not path.is_symlink() and path.read_bytes() == text):
        l.write_private_file(path, text)
    if as_json:
        out(json.dumps({"path": str(path), "summary": summary(source), "counts": counts(source)}, indent=2))
    else:
        out(str(path))
    return 0


# --- builtin: sandbox-ai's own rulesets --------------------------------------------------------------------------

def builtin(name=None, audit=False, out=print, as_json=False):
    """Without NAME: sandbox-ai's own rulesets with what each does. NAME: the ruleset itself (AUDIT: with
    "mode": "audit", to be saved as a file of yours and tried before it holds)."""
    l = launcher()
    names = l.builtin_ruleset_names()
    if name is None:
        rows = []
        for item in names:
            source = l.read_ruleset(l.BUILTIN_RULESETS / f"{item}.json", f"builtin:{item}")
            document = json.loads((l.BUILTIN_RULESETS / f"{item}.json").read_text())
            rows.append({"name": item, "option": f"--rules builtin:{item}", "summary": summary(source),
                         "description": document.get("description", "")})
        if as_json:
            out(json.dumps(rows, indent=2))
            return 0
        t = module("textout")
        for row in rows:
            t.section(f"builtin:{row['name']}", out=out, note=row["summary"])
            for part in t.wrap(row["description"], max(20, t.width() - 2)):
                out(f"  {part}")
            out("")
        out("Use one with --rules builtin:NAME (opt-in); try it first with:")
        out("  sandbox-ai rules builtin NAME --audit > FILE, then --rules FILE")
        out("  (records what it would decide: sandbox-ai rules audit)")
        return 0
    if name not in names:
        raise ValueError(f"no built-in ruleset {name!r}; there are: {', '.join(names)}")
    document = json.loads((l.BUILTIN_RULESETS / f"{name}.json").read_text())
    if audit:
        document = {"version": document["version"], "mode": "audit", **{k: v for k, v in document.items()
                                                                          if k != "version"}}
    out(json.dumps(document, indent=2, ensure_ascii=False))
    return 0


# --- audit: what audit rulesets would have decided ---------------------------------------------------------------

AUDIT_READ_LIMIT = 64 << 20  # bytes read of one log file
AUDIT_EXAMPLES = 3


def audit_logs(log_dir):
    """[(path, layer)]: the logs of LOG_DIR whose records carry "audit": the hooks' tools.jsonl, the relays'
    mcp-calls.jsonl, the proxy's connection logs."""
    log_dir = Path(log_dir)
    found = [(log_dir / "tools.jsonl", "tool"), (log_dir / "mcp-calls.jsonl", "mcp")]
    with contextlib.suppress(OSError):
        found += [(path, "http") for path in sorted(log_dir.glob("connections-*.jsonl"))]
    return [(path, layer) for path, layer in found if path.is_file() and not path.is_symlink()]


def audited_what(record, layer):
    if layer == "http":
        return f"{record.get('method', '?')} {record.get('url') or record.get('host', '?')}"
    if layer == "mcp":
        return f"{record.get('server', '?')}: {record.get('tool', '?')} {str(record.get('arguments', ''))[:120]}"
    return f"{record.get('agent', '?')}: {record.get('tool', '?')} {str(record.get('input', ''))[:120]}"


def audit_report(log_dir, run=None):
    """{"log_dir", "hits": [{"ruleset", "rule", "would", "layer", "count", "first", "last", "reason", "examples"}],
    "records"}: what the audit rulesets would have decided in LOG_DIR's runs (RUN: only that run)."""
    hits, records = {}, 0
    for path, layer in audit_logs(log_dir):
        try:
            with open(path, "rb") as stream:
                data = stream.read(AUDIT_READ_LIMIT)
        except OSError:
            continue
        for line in data.decode("utf-8", "replace").splitlines():
            if '"audit"' not in line:
                continue
            try:
                record = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(record, dict) or not isinstance(record.get("audit"), list):
                continue
            if run and record.get("run") not in (None, run):
                continue
            records += 1
            for entry in record["audit"]:
                if not isinstance(entry, dict):
                    continue
                key = (str(entry.get("ruleset")), str(entry.get("rule")), str(entry.get("would")), layer)
                hit = hits.setdefault(key, {"ruleset": key[0], "rule": key[1], "would": key[2], "layer": layer,
                                            "count": 0, "unread_body": 0, "first": record.get("time"), "last": None,
                                            "reason": str(entry.get("reason") or "")[:300], "examples": []})
                hit["count"] += 1
                # matched without the request body (no enforcing rule needed it read: the proxy reads none for audit)
                hit["unread_body"] += entry.get("body") == "not read"
                hit["last"] = record.get("time")
                if len(hit["examples"]) < AUDIT_EXAMPLES:
                    hit["examples"].append({"time": record.get("time"), "what": audited_what(record, layer),
                                            "decided": record.get("decision")})
    ordered = sorted(hits.values(), key=lambda hit: (-hit["count"], hit["ruleset"], hit["rule"]))
    return {"log_dir": str(log_dir), "records": records, "hits": ordered}


def show_audit(report, out, as_json):
    if as_json:
        out(json.dumps(report, indent=2))
        return 0
    if not report["hits"]:
        t = module("textout")
        t.prose(f"No audit ruleset would have decided anything in {t.home_short(printable(report['log_dir']))}",
                out=out)
        out("  a ruleset with \"mode\": \"audit\" records what it would decide;")
        out("  sandbox-ai rules builtin NAME --audit writes one")
        return 0
    out(f"What the audit rulesets would have decided ({printable(report['log_dir'])}; nothing of it was enforced):")
    for hit in report["hits"]:
        out(f"  {printable(hit['ruleset'])} / {printable(hit['rule'])}: would {hit['would']} {hit['count']} "
            f"{hit['layer']} action(s), {printable(hit['first'])} .. {printable(hit['last'])}")
        if hit.get("unread_body"):
            out(f"    {hit['unread_body']} of them matched without the request body (no enforcing rule needed it "
                "read; the proxy reads none for an audit rule): its body condition was not checked")
        if hit["reason"]:
            out(f"    {printable(hit['reason'])}")
        for example in hit["examples"]:
            out(f"    {printable(example['time'])}  {printable(example['what'])[:200]}")
    out("Let a ruleset enforce: remove its \"mode\": \"audit\" (or use --rules builtin:NAME itself).")
    return 0


def audit_log_dir(project=None, log_dir=None):
    if log_dir:
        return Path(log_dir).expanduser()
    return launcher().default_log_dir(Path(project or os.getcwd()).expanduser().resolve())


# --- the command -------------------------------------------------------------------------------------------------

def help_style(prog):
    """The layout of this command's help, the one of every command with subcommands (helpstyle.py)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


def parser():
    p = argparse.ArgumentParser(prog="sandbox-ai rules", description="The rulesets of the starts: check, show, reload, builtin, audit (docs/guide/approvals.md \"Rulesets\").",
                                formatter_class=help_style, allow_abbrev=False,
                                epilog="\n\n".join(__doc__.split("\n\n")[1:]))
    commands = p.add_subparsers(dest="command", required=True)
    checking = commands.add_parser("check", help="check rulesets: files, or yours, the policy's and the project's",
                                   allow_abbrev=False)
    checking.add_argument("files", nargs="*", metavar="FILE", help="ruleset files as --rules reads them")
    checking.add_argument("-p", "--project", metavar="DIR", help="the project file of DIR (default: here)")
    checking.add_argument("-j", "--json", action="store_true", help="as JSON")
    showing = commands.add_parser("show", help="the rulesets of a start here, or what a running start holds",
                                  allow_abbrev=False)
    showing.add_argument("name", nargs="?", metavar="NAME", help="a running start (sandbox-ai list)")
    agents = ("claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta",
              "pi", "omp", "vibe", "zcode")
    showing.add_argument("-a", "--agent", choices=agents, metavar="AGENT",
                         help="the agent of the start (default: the project file's, else claude): " + ", ".join(agents))
    showing.add_argument("-p", "--project", metavar="DIR", help="the project folder (default: here)")
    showing.add_argument("-j", "--json", action="store_true", help="as JSON")
    showing.epilog = "Launcher options of the start follow -- (--rules FILE, --allow-http ..., --mode ...)."
    reloading = commands.add_parser("reload", help="a running start reads its HTTP rules anew", allow_abbrev=False)
    reloading.add_argument("name", nargs="?", metavar="NAME", help="a running start (default: the only one, or the "
                                                                  "one of this folder)")
    reloading.add_argument("-j", "--json", action="store_true", help="as JSON")
    building = commands.add_parser("builtin", help="the built-in rulesets of sandbox-ai (--rules builtin:NAME)",
                                   allow_abbrev=False)
    building.add_argument("name", nargs="?", metavar="NAME", help="print this one (to save a copy of it)")
    building.add_argument("--audit", action="store_true", help='with "mode": "audit": it records what it would '
                                                                "decide, and decides nothing")
    building.add_argument("-j", "--json", action="store_true", help="the list as JSON")
    auditing = commands.add_parser("audit", help="what the audit rulesets would have decided in a project's runs",
                                   allow_abbrev=False)
    auditing.add_argument("-p", "--project", metavar="DIR", help="the project (its log directory; default: here)")
    auditing.add_argument("-l", "--log-dir", metavar="DIR", help="this log directory instead")
    auditing.add_argument("--run", metavar="RUN", help="only this run (its id)")
    auditing.add_argument("-j", "--json", action="store_true", help="as JSON")
    receiving = commands.add_parser("receive", help="keep a ruleset given on standard input, for --rules (its path)",
                                    allow_abbrev=False)
    receiving.add_argument("-j", "--json", action="store_true", help="as JSON (its path, summary and counts)")
    return p


def project_agent(directory):
    """The agent the project file of DIRECTORY names, or None."""
    try:
        document = json.loads(launcher().read_config_bytes(project_file(directory)).decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError, RecursionError):
        return None
    agent = document.get("agent") if isinstance(document, dict) else None
    return agent if agent in ("claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode") else None


def main(argv, out=print):
    argv = list(argv)
    options = argv[argv.index("--") + 1:] if "--" in argv else []
    args = parser().parse_args(argv[:argv.index("--")] if "--" in argv else argv)
    if options and args.command != "show":
        parser().error("only rules show takes launcher options (after --)")
    try:
        if args.command == "check":
            return show_check(check(args.files, args.project), out, args.json)
        if args.command == "reload":
            return reload(args.name, out, args.json)
        if args.command == "builtin":
            return builtin(args.name, args.audit, out, args.json)
        if args.command == "audit":
            return show_audit(audit_report(audit_log_dir(args.project, args.log_dir), args.run), out, args.json)
        if args.command == "receive":
            return receive(getattr(sys.stdin, "buffer", sys.stdin), out, args.json)
        if args.name is not None:
            if options or args.agent or args.project:
                raise ValueError("NAME shows a running start's rules: it goes without --agent, --project and options")
            return show_running(args.name, out, args.json)
        directory = Path(args.project).expanduser().absolute() if args.project else None
        if directory is not None and not directory.is_dir():
            raise ValueError(f"--project {printable(args.project)}: no such folder")
        agent = args.agent or project_agent(directory) or "claude"
        a, sources = start_rulesets(agent, options, directory)
        return show_start(sources, out, args.json, agent, a.project_config)
    except (ValueError, OSError) as exc:
        if getattr(args, "json", False) and getattr(exc, "restart", None):  # (a program offers the restart itself)
            out(json.dumps({**launcher().live_refusal(exc), "error": printable(str(exc))}))
        print(f"sandbox-ai rules {args.command}: {printable(exc)}", file=sys.stderr)
        if getattr(exc, "restart", None) and not getattr(args, "json", False):
            status = launcher().FIXES.restart_offered(exc)  # (asked once on a terminal, No first, run right here)
            if status is not None:
                return status
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
