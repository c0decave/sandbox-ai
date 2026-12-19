#!/usr/bin/env python3
"""What you kept "always" for a project, and whether a start has it (user 2026-12-12: "are the hosts I added to
'always allow' part of a restart, or at least ask at a restart whether they are taken in now").

Two places keep an "always":

  the project file    WORKSPACE/.sandbox-ai.json: what `net allow --keep`, Allow always (a name, an address, a decision
                      kind, a TLS exception ...) wrote as start options (--allow-host, --allow-tcp, --decide ...);
  approved.json       what the approvals' "always" answer remembers for the project (hosts, addresses; read at every
                      start of that workspace, whatever the project file says).

approved.json is applied at every start that approves "always" at all (apply_remembered_approvals; a mode or a policy
that approves less says so: held_back_approvals). The project file is applied only by a start that READS it: not one with
--no-config, not one with another --config, and a --last-config start reads the file as its last start did - what was
kept after is not in it. `unapplied` names what such a start lacks, with why and the exact options that add it; the
start says it (or takes it in with --take-kept, or starts without it with --no-take-kept), the app asks, `net show`
and `keep NAME --kept-always` list it.

Standard library only; the launcher's functions come in as L (the launcher module as the caller has it).
"""
import hashlib
import json
from pathlib import Path

# The options of a project file that are allowances a human kept (net.kept_options, the approvals' keeps):
# flag -> what it is called. An option of a preset (--allow-pypi) and --dns stand alone.
KINDS = {"--allow-host": "host", "--allow-shared-wildcard": "host", "--allow-domain": "domain",
         "--allow-tcp": "address", "--allow": "network", "--allow-host-port": "host-port", "--nameserver": "dns",
         "--no-inspect": "tls", "--upstream-ca": "tls", "--decide": "decision", "--pentest-profile": "pentest", "--pentest-all": "pentest",
         "--pentest-scope": "pentest", "--pentest-rate": "pentest", "--pentest-window": "pentest"}
ALONE = {"--dns": ("dns", "dns")}
TITLES = {"host": "host", "domain": "domain", "address": "address", "network": "network", "host-port": "host port",
          "dns": "DNS", "tls": "TLS exception", "decision": "decision", "pentest": "security test setting",
          "preset": "preset"}
MAX_ITEMS = 500


def items_of(options, presets=()):
    """[{"id", "kind", "value", "option": [tokens], "source"}] of the allowances in the start OPTIONS (a project file's
    list, or the options a start was given); PRESETS: the names of the presets (--allow-NAME stands alone)."""
    options = [str(token) for token in options or [] if isinstance(token, str)]
    alone = {f"--allow-{name}": ("preset", name) for name in presets} | ALONE
    items, index = [], 0
    while index < len(options) and len(items) < MAX_ITEMS:
        token = options[index]
        if token == "--":
            break
        flag, equals, inline = token.partition("=")
        if flag in alone and not equals:
            kind, value = alone[flag]
            words, index = [flag], index + 1
        elif flag in KINDS and equals:
            kind, value = KINDS[flag], inline
            words, index = [flag, inline], index + 1
        elif flag in KINDS and index + 1 < len(options) and not options[index + 1].startswith("--"):
            kind, value = KINDS[flag], options[index + 1]
            words, index = [flag, value], index + 2
        else:
            index += 1
            continue
        items.append({"id": f"{kind}:{value}", "kind": kind, "value": value, "option": words,
                      "source": "project file"})
    return items


def read_file(L, workspace, agent=None):
    """What WORKSPACE's project file holds of what was kept: {"path", "state", "options", "why"}. State: none (no
    file), trusted (its bytes are what you trusted: OPTIONS are read), changed (not what you trusted), untrusted,
    unreadable, other-agent (a file for another AGENT: it would not apply). Only a trusted file's options are read."""
    path = L.config_key(Path(workspace or ".").expanduser() / L.CONFIG_NAME)
    found = {"path": str(path), "state": "none", "options": [], "why": None}
    try:
        if not path.is_symlink() and not path.exists():
            return found
        data = L.read_config_bytes(path)
        known = L.trusted_configs(note=lambda line: None).get(str(path))
    except (OSError, ValueError, RuntimeError):
        return {**found, "state": "unreadable", "why": f"the project file {L.printable(str(path))} cannot be read"}
    if known is None:
        return {**found, "state": "untrusted", "why": f"the project file {L.printable(str(path))} is not trusted "
                f"(sandbox-ai wizard trust {L.printable(str(path))}); nothing in it is read"}
    if known != hashlib.sha256(data).hexdigest():
        return {**found, "state": "changed", "why": f"the project file {L.printable(str(path))} changed since you "
                f"trusted it (its agent can write it); nothing in it is read until you review and trust it again"}
    try:
        document = json.loads(data.decode())
        options = L.canonical_options(document.get("options", []))
    except (ValueError, RecursionError, AttributeError, TypeError, SystemExit):
        return {**found, "state": "unreadable", "why": f"the project file {L.printable(str(path))} is no project file"}
    if agent and document.get("agent") not in (agent, None) and document.get("agent") != agent:
        return {**found, "state": "other-agent", "options": options, "why": f"the project file "
                f"{L.printable(str(path))} is for {L.printable(str(document.get('agent')))}, not for {agent}"}
    return {**found, "state": "trusted", "options": options}


def kept_items(L, workspace, agent=None):
    """(items, file) of what the project file of WORKSPACE kept (items_of its options); file is read_file's answer."""
    file = read_file(L, workspace, agent)
    return (items_of(file["options"], tuple(getattr(L, "PRESETS", ()))) if file["state"] == "trusted" else []), file


def approved_items(L, workspace):
    """[{"id", "kind", "value", "option", "source"}] of what was approved "always" for the project WORKSPACE
    (approved.json: the names and the addresses)."""
    approvals = L.load_approvals_module()
    kept = approvals.approved_for(Path(workspace).expanduser())
    return [{"id": f"host:{host}", "kind": "host", "value": host, "option": ["--allow-host", host],
             "source": "approved always"} for host in kept["hosts"]] + \
           [{"id": f"address:{tcp}", "kind": "address", "value": tcp, "option": ["--allow-tcp", tcp],
             "source": "approved always"} for tcp in kept["tcp"]]


def why_not_read(L, a, path, document):
    """Why the start A does not have its project file's kept allowances: None when it reads that file as it is."""
    if a.no_config:
        return "it is started with --no-config"
    if a.config and str(L.config_key(a.config)) != path:
        return f"it reads another configuration ({L.printable(str(a.config))}), not the project's own file"
    if getattr(a, "last_config", False):
        return "it starts with the project file as its last start read it (--last-config)"
    return None


def unapplied(L, a, typed=(), document=None):
    """What the start A lacks of what the project file kept: {"why", "path", "items", "state"} where items are those
    allowances the file kept that this start does not read (and its own options and DOCUMENT - the file it does read:
    another --config, the --last-config record - do not name); None when the start reads the file as it is or nothing
    is lacking. TYPED: the options the start was given."""
    workspace = (getattr(a, "workspaces", None) or [None])[0]
    path = str(L.config_key(Path(workspace or ".").expanduser() / L.CONFIG_NAME))
    why = why_not_read(L, a, path, document)
    if why is None:
        return None  # (it reads the file as it is: nothing to read here)
    kept, file = kept_items(L, workspace, getattr(a, "agent", None))
    have = {item["id"] for item in items_of(typed, tuple(getattr(L, "PRESETS", ())))}
    have |= {item["id"] for item in items_of((document or {}).get("options") or [], tuple(getattr(L, "PRESETS", ())))}
    lacking = [item for item in kept if item["id"] not in have]
    if not lacking:
        return None
    return {"why": why, "path": file["path"], "items": lacking, "state": file["state"]}


def tokens(items):
    """The option words that add ITEMS to a start."""
    return [word for item in items for word in item["option"]]


def shown(L, item):
    """"host kept.example.org" for ITEM."""
    return f"{TITLES.get(item['kind'], item['kind'])} {L.printable(str(item['value']))}"


def question(L, found):
    """The one question a start that lacks what you kept is asked (the app's wording; the CLI prints it): N allowances
    you chose 'always' ... are not part of this start (why): take them in now?"""
    count = len(found["items"])
    listed = ", ".join(shown(L, item) for item in found["items"][:8]) + \
        (f" and {count - 8} more" if count > 8 else "")
    return (f"{count} allowance{'s' if count != 1 else ''} you kept 'always' for this project "
            f"{'are' if count != 1 else 'is'} not part of this start ({found['why']}): {listed}")


def note(L, found):
    """The lines of a CLI start that lacks what you kept: the question, the options that add it, and the two answers."""
    words = " ".join(L.printable(word) for word in tokens(found["items"]))
    return [question(L, found),
            f"  add them for this start: --take-kept (it adds {words})",
            "  start without them, and not be told again: --no-take-kept (sandbox-ai net show lists what you kept)"]


def taken(L, found):
    """The note of a start that took the lacking allowances in (--take-kept)."""
    count = len(found["items"])
    return (f"taken in for this start, kept 'always' for the project and not read from its project file "
            f"({found['why']}): {', '.join(shown(L, item) for item in found['items'][:8])}"
            + (f" and {count - 8} more" if count > 8 else ""))


def narrowest(L, a, mode=None):
    """(scope, why) of the widest approval the start A's security mode and the administrator's policy allow: "always" and
    None where an approval may last always, else "run" or "once" with the words that name what narrows it."""
    scopes = ("once", "run", "always")
    try:
        policy = L.load_policy().get("max_approval_scope", "always")
    except (OSError, ValueError):
        policy = "always"
    chosen = mode or getattr(a, "mode", None) or "medium"
    mode_scope = L.MODES.MODES.get(chosen, {}).get("approval_scope", "always")
    scope = min(policy, mode_scope, key=scopes.index) if policy in scopes and mode_scope in scopes else "always"
    if scope == "always":
        return scope, None
    words = {"once": "once", "run": "for the run"}[scope]
    return scope, (f"the administrator's policy approves at most {words}" if policy == scope else
                   f"the security mode {chosen} approves at most {words}")


def listing(L, a, lacking, mode=None):
    """What was kept 'always' for the project of the start A, and whether its (next) start has it: {"project",
    "file" (its state), "why" (of a file that is not read), "items": [{"id", "kind", "value", "source", "option",
    "applied", "offered", "why"}]}. LACKING: unapplied's answer for that start. applied: it is part of the start;
    offered: not applied, but taking it in is possible (--take-kept); why: what keeps it out."""
    workspace = (getattr(a, "workspaces", None) or [None])[0]
    kept, file = kept_items(L, workspace, getattr(a, "agent", None))
    lack = {item["id"] for item in (lacking or {}).get("items", [])}
    items = [{**item, "applied": item["id"] not in lack, "offered": item["id"] in lack,
              "why": lacking["why"] if item["id"] in lack else None} for item in kept]
    scope, held = narrowest(L, a, mode)
    for item in approved_items(L, workspace or "."):
        if any(i["id"] == item["id"] and i["applied"] for i in items):
            continue  # (kept in both places: it is there)
        items.append({**item, "applied": held is None, "offered": False,
                      "why": f"{held} (approved always for this project)" if held else None})
    return {"project": file["path"], "file": file["state"], "why": file["why"], "items": items}


def listing_lines(L, found, name=None):
    """The listing as text lines: each item, whether the start has it, why not."""
    if not found["items"]:
        return [f"{name + ': ' if name else ''}nothing kept 'always' for this project"]
    lines = [f"{name + ': ' if name else ''}kept 'always' for this project "
             f"({L.printable(str(found['project']))}, approved.json):"]
    for item in found["items"]:
        state = "in" if item["applied"] else "NOT in"
        lines.append(f"  {state} {'this start' if name is None else 'its next start'}: {shown(L, item)} "
                     f"({item['source']})" + (f" - {item['why']}" if item.get("why") else ""))
    return lines


def of_run(L, record):
    """[{"id", "kind", "value", "source", "option", "has", "why"}] of what was kept 'always' for the project of the run
    RECORD and whether the run has it: has True (its start's reach lists it), False (it does not: why says why) or None
    (a run of an older sandbox-ai kept no list of what it may reach)."""
    workspace = record.get("workspace")
    if not workspace:
        return []
    kept, file = kept_items(L, workspace, record.get("agent"))
    reach = record.get("reach") if isinstance(record.get("reach"), list) else None
    read = record.get("project_file") if isinstance(record.get("project_file"), dict) else None

    def has(item):
        if reach is None:
            return None
        for entry in reach:
            if not isinstance(entry, dict):
                continue
            names = [str(entry.get("what", "")), *[str(h) for h in entry.get("hosts") or []]]
            if item["value"] in names or any(item["value"] in name.split(", ") for name in names):
                return True
        return False
    found = []
    for item in kept:
        there = has(item)
        why = None
        if there is False:
            if read is not None and read.get("path") != file["path"]:
                why = "this run read no project file there (--no-config or another --config): --take-kept adds it " \
                      "at its next start"
            else:
                why = "kept after this run started: its next start has it"
        found.append({**item, "has": there, "why": why})
    for item in approved_items(L, workspace):
        if any(i["id"] == item["id"] and i["has"] for i in found):
            continue
        there = has(item)
        found.append({**item, "has": there, "why": None if there is not False else
                      "approved after this run started, or its mode or the administrator's policy approves less than "
                      "always (its start said so)"})
    return found
