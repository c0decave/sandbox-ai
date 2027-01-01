#!/usr/bin/env python3
"""sandbox-ai keep: what a running start got during its run that its project file lacks, saved there on your word.

  sandbox-ai keep NAME [--json]                   the list: each item, where it came from, ticked or not and why
  sandbox-ai keep NAME --yes [--only ID]... [--all]
                                                  save into the project's .sandbox-ai.json: the ticked items
                                                  (--only: exactly these; --all: the unticked ones too)
  sandbox-ai keep NAME --last-run [--json]        a stopped session: what its last run released for the run, which
                                                  its next resume offers again; a running one: what its restart
                                                  (resume --restart) would offer again

What a start NAME got while it ran - hosts, addresses, networks, DNS and host ports allowed (sandbox-ai net allow,
approvals), devices and workspaces added, MCP servers and helpers attached, companions added (sandbox-ai agents add),
the browser started and services added (sandbox-ai browser start, service add), kits and toolchains attached,
limits set (sandbox-ai limits), a stricter security mode (sandbox-ai mode) - each as the start option it becomes in
the project file of its first workspace (WORKSPACE/.sandbox-ai.json, the one its start read), and only what that file
does not have yet. Ticked: what you gave on purpose for the run or longer (net allow, approvals "for the run" and
"always", everything added). Not ticked: what an approval allowed "once" (you said: only
this time), what --ask allow allowed by itself, and what has no record of who opened it - listed, so that you can
tick it (--only ID). Never offered: Git logins, API keys and other secrets (their tokens never go into a project
file), a security mode laxer than at its start, a wildcard below a shared service you did not confirm, a file or a
read-only folder added as a workspace, what the administrator's policy forbids (a policy that approves at most for
the run keeps nothing for later starts), and in a run of the mode high or paranoid what that mode refuses at a start
(it would stop the start): each is listed with why. Written as `net show --keep` writes: only while the file is
exactly what you trusted (or a new one for the run's agent), trusted again after the write.

When a start is stopped (sandbox-ai stop, net stop, session stop; the desktop app's and the web interface's Stop;
an agent that ends by itself in a terminal start), your default keep_at_stop decides (sandbox-ai defaults set
keep_at_stop ...): ask (the default) - on a terminal the list and one question, Save these into FILE? [Y/n/choose];
the app and the web interface show the list in their Stop question; without a terminal nothing is saved and a line
says so -, save - the ticked items are saved unasked and a line says what -, off - nothing is saved or asked.
`sandbox-ai stop NAME --keep` saves the ticked items, `--no-keep` nothing, whatever the setting. Nothing to save: no
question.

Exit status 0: listed or saved; 1: refused (nothing written). --json prints one object:
{"start", "run", "agent", "project", "new_file", "can_save", "why", "mode", "setting",
 "items": [{"id", "kind", "value", "source", "scope", "option", "ticked", "offered", "why", "session"}], "notes"}
(kind: host, wildcard, address, network, dns, host-port, device, workspace, mount, mcp, helper, companion, kit, plugin,
toolchain, limit, mode, browser, service, login; source: net allow, approval, auto-approval, unrecorded, devices add,
workspace add, mcp attach, agents add, browser start, service add, kits attach, toolchain attach, limits, mode,
login give;
scope: once, run, always or null; session: also kept in the session's own options). With --yes: {"start",
"project", "saved": [ids], "added": [options], "new_file", "notes"}.

Standard library only.
"""
import argparse
import contextlib
import hashlib
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import re
import shlex
import sys
import threading

LOADING = threading.RLock()  # the lazily loaded helper modules below
HERE = Path(__file__).resolve().parent
SETTINGS = ("ask", "save", "off")  # keep_at_stop's values, the default first (agent_sandbox.KEEP_AT_STOP)
KINDS = ("host", "wildcard", "address", "network", "dns", "host-port", "device", "workspace", "mount", "mcp", "helper",
         "companion", "kit", "plugin", "toolchain", "limit", "mode", "browser", "service", "login")
KIND_TEXT = {"host": "host", "wildcard": "wildcard", "address": "address", "network": "network", "dns": "DNS",
             "host-port": "host port", "device": "device", "workspace": "workspace", "mount": "mount",
             "mcp": "MCP server", "helper": "helper", "companion": "companion", "kit": "kit", "plugin": "plugin",
             "toolchain": "toolchain", "limit": "limit", "mode": "security mode", "browser": "browser",
             "service": "service", "login": "named login"}
# Where an item came from: what each source means for its tick (ticked: you gave it on purpose for the run or longer).
APPROVAL_SOURCES = ("approval", "auto-approval", "unrecorded")
_modules = {}


def module(name):
    """sandbox/NAME.py, loaded by path once (launchers run with python -I)."""
    with LOADING:
        if name not in _modules:
            spec = importlib.util.spec_from_file_location(f"sandbox_{name}_for_keep", HERE / f"{name}.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _modules[name] = loaded
        return _modules[name]


def launcher():
    return module("net").launcher()


def printable(text):
    return module("net").printable(text)  # (net.printable is the launcher's, without loading it)


def setting():
    """Your default keep_at_stop (SETTINGS): ask when it is not set or cannot be read."""
    try:
        value = launcher().keep_at_stop_default()
    except (AttributeError, OSError, ValueError):
        value = None
    return value if value in SETTINGS else SETTINGS[0]


class NotRunning(ValueError):
    """The start does not run (nothing to read what it got from)."""


def target(name):
    """(entry, record): the running start NAME (sandbox-ai list: a name, its id or its run id) and its run (run.json
    with "directory"). NotRunning when it does not run; ValueError for an MCP server's sandbox."""
    entry = module("starts").find(name)
    shown = printable(entry["name"])
    if entry.get("kind") == "mcp":
        raise ValueError(f"{shown} is an MCP server's sandbox: it keeps nothing for a project")
    record = module("net").running().get(entry.get("run") or "")
    if record is None or entry.get("state") not in ("running", "paused"):
        raise NotRunning(f"{shown} does not run: what it got during a run is read while it runs")
    return entry, record


def session_options(entry):
    """The saved options of the start ENTRY (a session), [] for a run without a kept start."""
    if not entry.get("directory"):
        return []
    try:
        data = module("starts").module("sessions").load(entry["id"])
    except (OSError, ValueError, KeyError, TypeError):
        return []
    return [str(token) for token in data.get("options") or []]


def has_pair(options, pair):
    """PAIR (an option alone, or with its value) is in OPTIONS (as two words or as --option=value)."""
    if any(options[i:i + len(pair)] == pair for i in range(len(options))):
        return True
    return len(pair) == 2 and f"{pair[0]}={pair[1]}" in options


def project_state(record):
    """(path or None, document or None, why nothing can be saved or None) of the run's project file."""
    l, net = launcher(), module("net")
    workspace = record.get("workspace")
    if not workspace:
        return None, None, "the run names no workspace (started by an older sandbox-ai), so it has no project file"
    path = l.config_key(Path(workspace) / l.CONFIG_NAME)
    try:
        net.keep_in_project(record, [], write=False)
    except (OSError, ValueError) as exc:
        return path, None, str(exc)
    if not os.access(path.parent, os.W_OK) or (path.exists() and not os.access(path, os.W_OK)):
        return path, None, f"{path.parent} is not writable for you: nothing can be saved there"
    document = None
    if path.exists():
        try:
            document = json.loads(l.read_config_bytes(path).decode())
        except (OSError, ValueError, RecursionError):
            return path, None, f"{path}: invalid JSON"
    return path, document, None


def mode_rank(name):
    names = launcher().MODES.NAMES
    return names.index(name) if name in names else -1


def extra_items(entry, record):
    """The items beside the network's (net.run_items): MCP servers and helpers attached, companions added, kits and
    toolchains attached, limits set and a stricter (or laxer) security mode during the run."""
    items = []

    def item(kind, value, option, source, offered=True, why=None):
        items.append({"kind": kind, "value": value, "option": list(option), "source": source, "scope": None,
                      "basic": True, "never": None if offered else why})
    for added in record.get("mcp_added") or []:
        if not isinstance(added, dict) or not isinstance(added.get("name"), str):
            continue
        if added["name"] not in (record.get("mcp_servers") or []):
            continue  # detached again
        helper = added.get("helper")
        if isinstance(added.get("ssh_key"), str) and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,26}", added["ssh_key"]):
            item("mcp", added["name"], ["--ssh-key", added["ssh_key"]], "ssh-keys attach")  # (its server is no --mcp NAME)
        elif isinstance(helper, str) and helper in launcher().AUTH_TARGETS:
            item("helper", helper, ["--helper", helper], "mcp attach")
        elif re.fullmatch(launcher().MCP_NAME, added["name"]):
            item("mcp", added["name"], ["--mcp", added["name"]], "mcp attach")
    for agent in module("agents_live").live_companions(record):
        item("companion", agent, ["--with", agent], "agents add")
    browser = record.get("browser") if isinstance(record.get("browser"), dict) else None
    for added in record.get("components_added") or []:  # `sandbox-ai browser start` (browser_live.py)
        option = added.get("option") if isinstance(added, dict) else None
        if option and added.get("component") == "browser" and browser and browser.get("live") and \
                isinstance(option, list) and all(isinstance(word, str) for word in option) and \
                option[:1] == ["--browser"]:
            item("browser", " ".join(option[1:]), option, "browser start")
        services = {item.get("name") for item in record.get("services") or [] if isinstance(item, dict)}
        if option and added.get("component") == "service" and added.get("name") in services and \
                isinstance(option, list) and len(option) == 2 and option[0] == "--service" and \
                all(isinstance(word, str) for word in option):
            item("service", option[1], option, "service add")
        if option and added.get("component") == "mcp-change" and added.get("name") in (record.get("mcp_servers") or []) \
                and isinstance(option, list) and len(option) % 2 == 0 and all(isinstance(word, str) for word in option) \
                and set(option[0::2]) <= {"--mcp-limits", "--mcp-mount"}:
            # `sandbox-ai mcp change` (mcp_change.py): each option as the start takes it
            for index in range(0, len(option), 2):
                item("mcp", option[index + 1], option[index:index + 2], "mcp change")
    try:
        state = module("kits_live").read_state(record)
    except (OSError, ValueError, KeyError, TypeError):
        state = {"entries": [], "plugins": []}
    kits, loose = [], []
    for entry_ in state["entries"]:
        kit = entry_.get("kit")
        if isinstance(kit, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.@+-]{0,127}", kit):
            if kit not in kits:
                kits.append(kit)
        elif entry_["name"] not in loose:
            loose.append(entry_["name"])
    for kit in kits:
        item("kit", kit, ["--kit", kit], "kits attach")
    for name in loose:
        item("kit", name, [], "kits attach", offered=False,
             why="attached from a folder, not a kit: a project file names kits (sandbox-ai kits attach ... --keep "
                 "makes one)")
    for plugin in state["plugins"]:
        item("plugin", plugin["plugin"], [], "kits attach", offered=False,
             why="a plugin reaches later starts through a kit (sandbox-ai kits add-plugin), not through a project file")
    try:
        chains = module("toolchains").load(record)
    except (OSError, ValueError, KeyError, TypeError):
        chains = []
    for chain in chains:
        if chain.get("source") == "added" and chain.get("state") == "attached" and \
                re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,63}", chain["name"]):
            item("toolchain", chain["name"], ["--toolchain", chain["name"]], "toolchain attach")
    try:
        limits = module("devices").limits_live(record)
    except (OSError, ValueError, KeyError, TypeError):
        limits = {}
    for key in ("memory", "swap", "cpus", "pids"):
        if key in limits:
            item("limit", f"{key} {limits[key]}", [f"--{key}", limits[key]], "limits")
    saved = launcher().canonical_options(session_options(entry))
    named = next((saved[i + 1] for i in range(len(saved) - 1, -1, -1) if saved[i] == "--login" and i + 1 < len(saved)),
                 None) or next((o.split("=", 1)[1] for o in reversed(saved) if o.startswith("--login=")), None)
    if isinstance(named, str) and re.fullmatch(launcher().LOGIN_NAME, named) and named != "default":
        item("login", named, ["--login", named], "login give")  # (sandbox-ai login give NAME AGENT --name LOGIN)
    mode = record.get("mode") if isinstance(record.get("mode"), dict) else {}
    now, started = mode.get("name"), mode.get("started")
    if now in launcher().MODES.NAMES and started in launcher().MODES.NAMES and now != started:
        if mode_rank(now) > mode_rank(started):
            item("mode", now, ["mode", now], "mode")
        else:
            item("mode", now, ["mode", now], "mode", offered=False,
                 why=f"laxer than at its start ({started}): a laxer mode is never kept for later starts")
    return items


def build(entry, record):
    """The listing of the running start ENTRY (its run RECORD): see the module's docstring."""
    l, net = launcher(), module("net")
    notes = []
    try:
        result = net.ask(record["directory"], {"op": "show"})
    except ValueError as exc:  # ended (an agent that ended by itself) or paused: what the run directory keeps
        result = None
        notes.append(f"its supervisor was not asked ({exc})")
    try:
        # A paused run is not gone: its answered questions (approvals/*.done) are read as they are (run_items).
        items, said = net.run_items(record, result, paused=result is None and net.run_paused(record))
    except ValueError as exc:  # the supervisor reported a value that is no address: nothing of it is offered
        items, said = [], [f"what the sandbox reported was refused ({exc}): its network is not listed"]
    notes += said
    items += extra_items(entry, record)
    path, document, why = project_state(record)
    options = [str(t) for t in (document or {}).get("options") or []] if isinstance(document, dict) else []
    listed = [str(w) for w in (document or {}).get("workspaces") or []] if isinstance(document, dict) else []
    try:
        widest = net.approvals_module().policy_scope()
    except (OSError, ValueError):
        widest = "run"
    if why is None and widest != "always":
        why = (f"the administrator's policy approves at most for {widest}: what was allowed during the run is not kept "
               "for later starts")
    try:
        forbidden = set(l.load_policy().get("forbid") or [])
    except (OSError, ValueError, AttributeError):
        forbidden = set()
    mode = record.get("mode") if isinstance(record.get("mode"), dict) else {}
    strict = mode.get("name") if mode.get("name") in l.MODES.STRICT else None
    refuses = set(mode.get("refuses") or []) if strict else set()
    session = session_options(entry)
    found, seen = [], set()
    for item in items:
        kind, value, option = item["kind"], item["value"], item["option"]
        ident = f"{kind}:{value}"
        if ident in seen:
            continue
        seen.add(ident)
        # What the project file has already is not listed.
        if kind == "workspace" and (value in listed or value == str(record.get("workspace"))):
            continue
        if kind == "mode" and isinstance(document, dict) and mode_rank(document.get("mode")) >= mode_rank(value):
            continue
        if kind not in ("workspace", "mode", "mount") and option and has_pair(options, option):
            continue
        offered, reason = item["never"] is None and bool(option), item["never"]
        if offered and option[0] in forbidden:
            offered, reason = False, f"{option[0]} is forbidden by the administrator's policy"
        if offered and strict and kind not in ("workspace", "mode"):
            refused = option[0] in refuses
            if not refused:
                try:
                    refused = bool(l.MODES.refusal(l, record.get("agent") or "claude", list(option), strict))
                except (SystemExit, ValueError, AttributeError, KeyError, TypeError, OSError):
                    refused = False
            if refused:
                offered, reason = False, (f"the security mode {strict} refuses it at a start: in its project file it "
                                          "would stop the start")
        scope, source = item["scope"], item["source"]
        ticked = offered and not (source in APPROVAL_SOURCES and not (source == "approval" and scope in
                                                                     ("run", "always")))
        found.append({"id": ident, "kind": kind, "value": value, "source": source, "scope": scope,
                      "option": option, "ticked": ticked, "offered": offered, "why": reason,
                      "session": bool(option) and kind not in ("workspace", "mode") and has_pair(session, option)})
    return {"start": entry["name"], "run": record.get("run"), "agent": record.get("agent"),
            "project": str(path) if path else None,
            "new_file": bool(path) and why is None and document is None,
            "can_save": why is None, "why": why, "mode": mode.get("name"), "setting": setting(),
            "items": found, "notes": notes, "asked": result is not None}


def listing(name):
    entry, record = target(name)
    return build(entry, record)


def offered(data):
    return [item for item in data["items"] if item["offered"]]


def chosen_items(data, only=None, every=False):
    """The offered items of DATA to save: ONLY's ids (a list), else the ticked ones (EVERY: all offered)."""
    if only is not None:
        wanted = set(only)
        return [item for item in offered(data) if item["id"] in wanted]
    return [item for item in offered(data) if every or item["ticked"]]


def save(name, only=None, every=False, out=print, data=None, record=None):
    """Save the chosen items (chosen_items) of the running start NAME into its project file; the result object (see
    the module's docstring). DATA and RECORD: the listing and the run read already (a stop's question). ValueError
    when nothing can be saved there (nothing written)."""
    if data is None or record is None:
        entry, record = target(name)
        data = build(entry, record)
    if not data["can_save"]:
        raise ValueError(f"nothing saved: {data['why']}")
    chosen = chosen_items(data, only, every)
    notes = []
    if only is not None:
        gone = sorted(set(only) - {item["id"] for item in data["items"]})
        refused = sorted({item["id"] for item in data["items"] if not item["offered"]} & set(only))
        if gone:
            notes.append(f"not listed (any more): {', '.join(printable(i) for i in gone)}")
        if refused:
            notes.append(f"never saved: {', '.join(printable(i) for i in refused)}")
    result = {"start": data["start"], "project": data["project"], "saved": [], "added": [],
              "new_file": data["new_file"], "notes": notes}
    if not chosen:
        return result
    tokens = [token for item in chosen if item["kind"] not in ("workspace", "mode") for token in item["option"]]
    workspaces = [item["value"] for item in chosen if item["kind"] == "workspace"]
    mode = next((item["value"] for item in chosen if item["kind"] == "mode"), None)

    def change(document):
        if mode and mode_rank(document.get("mode")) < mode_rank(mode):
            document["mode"] = mode
            return ["mode", mode]
        return []
    path, added = module("net").keep_in_project(record, tokens, workspaces=workspaces, change=change,
                                                replace=("--memory", "--swap", "--cpus", "--pids", "--browser",
                                                         "--browser-control", "--browser-profile"))
    result.update(project=str(path), saved=[item["id"] for item in chosen], added=added)
    return result


def item_text(item):
    """One item as a line: what it is, where it came from."""
    source = {"net allow": "net allow", "auto-approval": "allowed by --ask allow", "unrecorded": "no record who opened it",
              "approval": f"approved {'for the run' if item['scope'] == 'run' else item['scope'] or ''}".strip()}.get(
        item["source"], item["source"])
    shown = "real DNS (--dns)" if item["kind"] == "dns" and item["option"] == ["--dns"] else item["value"]
    extra = "; also kept in the session" if item.get("session") else ""
    return f"{KIND_TEXT.get(item['kind'], item['kind'])} {printable(shown)} ({source}{extra})"


def show(data, out=print):
    """The listing as text: the offered items with their tick, then what is never offered and why."""
    head = f"{printable(data['start'])}: what it got during its run that " + (
        f"{printable(data['project'])} lacks" if data["project"] else "its project file lacks")
    t = module("textout")
    t.section(head + ("" if data["items"] else ": nothing"), out)
    if offered(data):  # (a table: ticked or not, its id for --only, what it is - before: "[x] WHAT  id ID" lines)
        t.table(["SAVE", "ID", "WHAT"], [[t.style("[x]", "ok") if item["ticked"] else "[ ]", printable(item["id"]),
                                         item_text(item)] for item in offered(data)], out)
    for item in data["items"]:
        if not item["offered"]:
            out(t.style(f"  never saved: {item_text(item)}: {printable(item['why'])}", "muted"))
    for note in data["notes"]:
        out(t.style(f"  note: {printable(note)}", "muted"))
    if not data["can_save"] and offered(data):
        out(t.style(f"  nothing can be saved: {printable(data['why'])}", "warn"))


def taken_back(path):
    return (f"take it back: edit {shlex.quote(str(path))}, then sandbox-ai wizard trust {shlex.quote(str(path))}")


def said(result, out=print):
    """The line that says what was saved, and how to take it back."""
    if not result["saved"]:
        out(f"{printable(result['start'])}: nothing saved")
        return
    shown = printable(" ".join(result["added"]))
    made = " (a new project file)" if result.get("new_file") else ""
    out(f"{printable(result['start'])}: saved into {printable(result['project'])}{made}: {shown}; "
        + taken_back(printable(result["project"])))
    for note in result.get("notes") or []:
        out(f"  note: {printable(note)}")


def terminal():
    try:
        return sys.stdin.isatty() and sys.stdout.isatty()
    except (AttributeError, ValueError):
        return False


ASKED = "keep-asked"  # in the run's directory: at_stop ran for this run (the launcher's end asks no more)


def mark_asked(record):
    try:
        (Path(record["directory"]) / ASKED).touch()
    except OSError:
        pass


def asked_already(directory):
    return (Path(directory) / ASKED).exists()


def at_end(directory, out=print, read=None, tty=None):
    """The end of a terminal start whose agent ended by itself (the launcher, before its run directory goes): the
    question at_stop asks, on its terminal only, unless a stop asked it already. Never raises."""
    try:
        if asked_already(directory) or not (terminal() if tty is None else tty):
            return None
        run = json.loads((Path(directory) / "run.json").read_text()).get("run")
        return at_stop(run, out=out, read=read, tty=True) if isinstance(run, str) else None
    except (OSError, ValueError, KeyError, TypeError, RecursionError, EOFError):
        return None


def at_stop(name, decision=None, out=print, read=None, tty=None):
    """Before the start NAME is stopped (sandbox-ai stop, net stop, session stop; an agent that ended by itself): what it
    got during its run that its project file lacks, saved as DECISION says (True: the ticked items, False: nothing,
    None: your keep_at_stop - ask on a terminal (TTY; READ answers for tests), save, off). Never raises for what it
    reads or writes (the stop goes on): a line says what happened. The results of save ([]: nothing), or None."""
    keeping = not (decision is False or (decision is None and setting() == "off"))
    try:
        entry, record = target(name)
        if keeping:
            mark_asked(record)
        data = build(entry, record) if keeping or entry.get("directory") else None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        if decision is True:
            out(f"{printable(name)}: nothing saved: {printable(exc)}")
        return None
    results = decide([(data, record)], decision, out, read, tty, f"sandbox-ai stop {printable(data['start'])}") \
        if keeping else []
    # What it released for the run and that was not saved just now: kept with the session for its next resume.
    remember_for_resume(entry, record, data, out)
    return (results[0] if results else None) if keeping else None


# --- a resumed session is offered what its last run released for the run (user 2026-11-27) -------------------------
# What the run released "for the run" (an approval answered for the run, net allow) and the stop did not save is kept
# with the session (its own directory, never the project file: it was given for a run of this session), and its next
# resume or restart asks once: release these again for this run? Only the network's items (hosts, names, addresses,
# networks, DNS, host ports) - never a login, a key or another secret, never a device, workspace or MCP server.
# DNS is both: real DNS (--dns) and a resolver of your own (--nameserver IP, net allow --nameserver): the same kind, the
# same command, the same line of the listing - the one is no less a release of the network for the run than the other.
RELEASED = "released-for-run.json"  # in the session's directory (the sandbox reaches only home/ and tmux/ there)
RELEASED_KINDS = ("host", "wildcard", "address", "network", "dns", "host-port")
RELEASED_OPTIONS = ("--allow-host", "--allow-shared-wildcard", "--allow-tcp", "--allow-net", "--dns",
                    "--allow-host-port", "--nameserver")
RELEASED_LIMIT = 200  # items kept at most (a run that released more: the newest)
AGAIN_SETTINGS = ("ask", "yes", "off")  # again_at_resume's values, the default first (agent_sandbox.AGAIN_AT_RESUME)
# (never starting with "-": a value goes after its option on a command line, where it would be read as one - review
# 2026-12-02 r1-6)
VALUE = re.compile(r"(?!-)[A-Za-z0-9.:\[\]/*_-]{1,300}")


def again_setting():
    """Your default again_at_resume (AGAIN_SETTINGS): ask when it is not set or cannot be read."""
    try:
        value = launcher().again_at_resume_default()
    except (AttributeError, OSError, ValueError):
        value = None
    return value if value in AGAIN_SETTINGS else AGAIN_SETTINGS[0]


def released_path(key):
    return module("starts").module("sessions").session_dir(key) / RELEASED


def released_item(item):
    """ITEM (of a listing, or read back from RELEASED) as it is kept, or None when it is not one to offer again: a
    network item given for the run (net allow, an approval for the run; never "once", --ask allow or unrecorded,
    never "always": that comes back by itself), its option one of RELEASED_OPTIONS with plain values."""
    if not isinstance(item, dict) or item.get("kind") not in RELEASED_KINDS:
        return None
    option = item.get("option")
    if not isinstance(option, list) or not option or option[0] not in RELEASED_OPTIONS or \
            not all(isinstance(word, str) and VALUE.fullmatch(word) for word in option[1:]) or len(option) > 2:
        return None
    if item.get("source") == "net allow":
        scope = None
    elif item.get("source") == "approval" and item.get("scope") == "run":
        scope = "run"
    else:
        return None
    if not isinstance(item.get("value"), str) or not VALUE.fullmatch(item["value"].replace(" ", "")):
        return None
    if option[0] == "--nameserver":  # exactly what --nameserver takes: one IP address (no scope ID), the item's value
        try:
            ipaddress.ip_address(option[1])
        except (IndexError, ValueError):
            return None
        if item["value"] != option[1]:
            return None
    return {"id": f"{item['kind']}:{item['value']}", "kind": item["kind"], "value": item["value"],
            "option": list(option), "source": item["source"], "scope": scope}


def read_released(key):
    """The items kept for the session KEY (RELEASED), [] when there are none."""
    try:
        with open(released_path(key), "rb") as stream:
            found = json.loads(stream.read(1 << 20))
    except (OSError, ValueError, RecursionError):
        return []
    items = found.get("items") if isinstance(found, dict) else None
    return [kept for kept in (released_item(item) for item in items or []) if kept][:RELEASED_LIMIT]


def write_released(key, items, run=None):
    """Keep ITEMS for the session KEY (none: the file goes). Never raises; False when it could not be written (a full
    disk: no temporary file is left behind, r1 L1)."""
    path = released_path(key)
    temporary = path.with_name(f".{RELEASED}.{os.getpid()}")
    try:
        if not items:
            path.unlink(missing_ok=True)
            return True
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump({"run": run, "items": items[-RELEASED_LIMIT:]}, stream, indent=1)
        os.replace(temporary, path)
        return True
    except OSError:
        with contextlib.suppress(OSError):
            temporary.unlink(missing_ok=True)
        return False


def session_of(record):
    """The key of the session the run RECORD (its run.json) belongs to - "start", a kept start's directory with its
    session.json -, or None (a run without one)."""
    key = record.get("start") if isinstance(record, dict) else None
    if not isinstance(key, str) or not key:
        return None
    try:
        directory = module("starts").module("sessions").session_dir(key)
    except (ValueError, OSError, AttributeError, KeyError, TypeError):
        return None
    return key if (directory / "session.json").is_file() else None


@contextlib.contextmanager
def released_lock(key):
    """The lock of the session KEY's RELEASED: every read-modify-write of it (an answer, a stop, a resume)."""
    with module("filelock").locked(released_path(key).with_name(f".{RELEASED}")):
        yield


def covered_by(item, kept):
    """The ids of the KEPT items (address:A:PORT) inside the network ITEM (network:CIDR) taken back: `net revoke
    --allow A`, as the app revokes an address without a name, takes back what a question kept as A:443 too."""
    if item.get("kind") != "network":
        return []
    try:
        network = ipaddress.ip_network(str(item.get("value")), strict=False)
    except ValueError:
        return []
    found = []
    for ident, kept_item in kept.items():
        if kept_item.get("kind") != "address":
            continue
        with contextlib.suppress(ValueError):
            if ipaddress.ip_address(str(kept_item["value"]).rpartition(":")[0].strip("[]")) in network:
                found.append(ident)
    return found


def note_released(record, items, drop=False, source=None):
    """At the moment the human gives it - an approval answered for the run, net allow - (DROP: takes it back -
    approvals deny or ask-again, net revoke): ITEMS (as a listing has them) kept with the session of the run RECORD
    at once, in its own directory on disk, not first at its stop. A run that ends any other way (the machine
    restarts: its run directory is in a tmpfs; its launcher or supervisor is killed; an orphaned stop) keeps them for
    its next resume all the same (review 2026-12-21 R2-1). SOURCE (with DROP): only items kept from that source go
    (an ask-again takes back what its question's answer kept, never what net allow gave: r1 M2). Nothing for a run
    without a session. Never raises; the items kept now ([] for a run without a session), None when they could not be
    kept (a full disk, the lock not had in time: the caller says so, r1 L1/L3)."""
    key = session_of(record)
    if not key:
        return []
    try:
        with released_lock(key):
            kept = {item["id"]: item for item in read_released(key)}
            for item in items or []:
                if drop:
                    ident = f"{item.get('kind')}:{item.get('value')}"
                    if source is None or (kept.get(ident) or {}).get("source") == source:
                        kept.pop(ident, None)
                    for ident in covered_by(item, kept):  # (a network taken back: its addresses too, r1 M1)
                        kept.pop(ident, None)
                    continue
                made = released_item(item)
                if made:
                    kept.pop(made["id"], None)  # (the newest last: RELEASED_LIMIT keeps the newest)
                    kept[made["id"]] = made
            now = list(kept.values())
            return now if write_released(key, now, record.get("run")) else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def remember_left(directory, out=None):
    """A run that ends without its stop reading it - orphaned (its launcher killed) and stopped, its supervisor lost,
    found ended (its pod gone too): before its run DIRECTORY goes, what its answered questions released for the run
    (approvals/*.done, read as a paused run's are: nothing changed them since) and what net allow gave it are kept
    with its session for its next resume (remember_for_resume), as at a stop. No supervisor is asked. Never raises;
    the items kept."""
    try:
        record = {**json.loads((Path(directory) / "run.json").read_text()), "directory": str(directory)}
        key = session_of(record)
        if not key:
            return []
        sessions = module("starts").module("sessions")
        data = sessions.load(key)
        entry = {"id": key, "name": sessions.display(key, data), "directory": str(sessions.session_dir(key))}
        items, _ = module("net").run_items(record, None, paused=True)
        listing = {"items": [{**item, "offered": item["never"] is None and bool(item["option"]), "ticked": True}
                             for item in items]}
        return remember_for_resume(entry, record, listing, out)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return []


def saved_already(item, options, session):
    return has_pair(options, item["option"]) or has_pair(session, item["option"])


def carried_over(entry, record, data):
    """What the next resume or restart of the session ENTRY (its run RECORD, its keep listing DATA) would offer again as
    of now: what the run released for the run and is not saved (the project file, the session's options), with what an
    earlier run kept and was not saved since. Nothing for a run without a session. Writes nothing; may raise what
    reading the project file raises (remember_for_resume catches it)."""
    key = entry.get("id") if entry.get("directory") else None
    if not key:
        return []
    _, document, _ = project_state(record)
    options = [str(t) for t in (document or {}).get("options") or []] if isinstance(document, dict) else []
    session = session_options(entry)
    kept = {item["id"]: item for item in read_released(key)}
    for item in data.get("items") or []:
        made = released_item(item) if item.get("offered") and item.get("ticked") else None
        if made:
            kept[made["id"]] = made
    always, _ = project_decisions(record.get("workspace"))
    return [item for item in kept.values() if not saved_already(item, options, session)
            and not decided_for_project(item, always)]


def not_applied(record):
    """The ids of what answers of the run RECORD allowed for the run and its sandbox then refused to apply (its .done,
    written after the answer's wait: "could not be applied"): never kept for the next start (r5 L2)."""
    found = set()
    try:
        approvals = module("net").approvals_module()
        paths = sorted((Path(record["directory"]) / "approvals").glob("*.done"))[:4096]
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        return found
    for path in paths:
        try:
            result = json.loads(path.read_text()[:1 << 16])
            if not isinstance(result, dict) or result.get("decision") != "deny" or \
                    not str(result.get("reason") or "").startswith("could not be applied"):
                continue
            question = json.loads(path.with_suffix(".json").read_text()[:1 << 16])
            for item in approvals.released_items(question, {"scope": "run"}) if isinstance(question, dict) else []:
                found.add(f"{item['kind']}:{item['value']}")
        except (OSError, ValueError, RecursionError, KeyError, TypeError):
            continue
    return found


def remember_for_resume(entry, record, data, out=None):
    """At the stop (or restart) of the session ENTRY (its run RECORD, its keep listing DATA): what the run released for
    the run and that is not saved (the project file, the session's options) is kept for its next resume, with what
    an earlier run kept and was not saved since. Nothing for a run without a session. Never raises; the items kept."""
    key = entry.get("id") if entry.get("directory") else None
    if not key:
        return []
    try:
        with released_lock(key):
            refused = not_applied(record)
            items = [item for item in carried_over(entry, record, data)
                     if not (item["id"] in refused and item["source"] == "approval")]
            kept = write_released(key, items, record.get("run"))
        if items and not kept:  # (never "kept" when its file could not be written: a full disk)
            if out is not None:
                out(f"{printable(entry['name'])}: warning: the {len(items)} item{'s' if len(items) != 1 else ''} "
                    "released for this run could not be kept with the session (its file could not be written - is "
                    "the disk full?): its next resume does not ask about them")
            return []
        if items and out is not None:
            out(f"{printable(entry['name'])}: {len(items)} item{'s' if len(items) != 1 else ''} released for this run "
                "kept with the session: its next resume asks whether to release them again")
        return items
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def remember_running(name, out=None, asked=None):
    """remember_for_resume for the running start NAME (a restart: the stop does not ask keep's question). ASKED (a
    list): True appended when its supervisor was read (what it holds now is the truth: nothing taken back since is
    read back from the run folder). Never raises."""
    try:
        entry, record = target(name)
        data = build(entry, record)
        if asked is not None and data.get("asked"):
            asked.append(True)
        return remember_for_resume(entry, record, data, out)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def remember_at_end(directory):
    """The end of a session whose agent ended by itself (the launcher, before its run directory goes): what its run
    released for the run is kept with it for its next resume - no question here (a session's terminal is tmux's: the
    resume asks), no terminal needed. Never raises."""
    try:
        run = json.loads((Path(directory) / "run.json").read_text()).get("run")
        asked = []
        kept = remember_running(run, asked=asked) if isinstance(run, str) else []
        if asked:  # its supervisor said what holds now: a target taken back since is not read back (review r1 H1)
            return kept
        # (its supervisor may be gone by now - an abnormal end -: its answered questions are read from the folder)
        return remember_left(directory) or kept
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return []


def project_decisions(workspace):
    """(always, blocked): what the project WORKSPACE allows and blocks always (approved.json), each {"hosts", "tcp"};
    empty ones when it cannot be read."""
    empty = {"hosts": [], "tcp": []}
    if not workspace:
        return empty, empty
    try:
        approvals = module("net").approvals_module()
        return approvals.approved_for(workspace), approvals.blocked_for(workspace)
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        return empty, empty


def decided_for_project(item, decided):
    """The kept ITEM is a name or TCP target DECIDED ({"hosts", "tcp"}) holds."""
    if item.get("kind") == "host":
        return str(item.get("value")).lower() in {h.lower() for h in decided.get("hosts") or []}
    if item.get("kind") == "address":
        return str(item.get("value")).lower() in {t.lower() for t in decided.get("tcp") or []}
    return False


def offered_again(key, data, mode=None, agent=None, items=None):
    """The items kept for the stopped session KEY (its session.json DATA), each with "offered" and "why": not what its
    project file or its options have by now (dropped from the file), not what the administrator's policy forbids, not
    what the security mode MODE refuses at a start (high, paranoid: refused there, it would stop the start). ITEMS:
    these instead of the kept ones (what a restart of the running session would carry over, carried_over): nothing
    is dropped from the file then."""
    l = launcher()
    session = [str(t) for t in data.get("options") or []]
    options = []
    workspace = data.get("workspace")
    if workspace:
        try:
            path = l.config_key(Path(workspace) / l.CONFIG_NAME)
            data_ = l.read_config_bytes(path)
            # Only the file you trusted: one its agent wrote since never says "saved already" (the item is offered).
            trusted = l.trusted_configs(note=lambda text: None).get(str(path)) == hashlib.sha256(data_).hexdigest()
            document = json.loads(data_.decode()) if trusted else None
            options = [str(t) for t in document.get("options") or []] if isinstance(document, dict) else []
        except (OSError, ValueError, RecursionError, AttributeError):
            options = []
    try:
        policy = l.load_policy()
    except (OSError, ValueError, AttributeError):
        policy = {}
    forbidden = set(policy.get("forbid") or [])
    strict = mode if mode in getattr(l.MODES, "STRICT", ()) else None
    always, blocked = project_decisions(workspace)
    # Approvals that hold at most once now (the policy, the mode of this start): one kept for the run is not passed
    # as a start option past that (r1 M5).
    once = "the administrator's policy approves at most once" if policy.get("max_approval_scope") == "once" else \
        f"the security mode {mode} approves at most once" if (
            (getattr(l.MODES, "MODES", {}) or {}).get(mode) or {}).get("approval_scope") == "once" else None
    found, gone = [], []
    for item in read_released(key) if items is None else items:
        if saved_already(item, options, session) or decided_for_project(item, always):
            gone.append(item)  # (allowed always: the project's later starts get it anyway, r1 M3)
            continue
        why = None
        if decided_for_project(item, blocked):
            # Deny always wins over an older release for the run (r1 H2): never offered, nor its --allow-host passed.
            why = "blocked always for this project (sandbox-ai approvals forget, the app's Remembered: Forget)"
        elif item["option"][0] in forbidden:
            why = f"{item['option'][0]} is forbidden by the administrator's policy"
        elif strict:
            try:
                refused = bool(l.MODES.refusal(l, agent or data.get("agent") or "claude", list(item["option"]), strict))
            except (SystemExit, ValueError, AttributeError, KeyError, TypeError, OSError):
                refused = True
            if refused:
                why = f"the security mode {strict} refuses it at a start"
        if why is None and once and item.get("source") == "approval":
            why = once
        found.append({**item, "offered": why is None, "why": why})
    if gone and items is None:
        with released_lock(key):  # (r1 L2: an answer kept meanwhile is never overwritten)
            write_released(key, [item for item in read_released(key) if item not in gone])
    return found


def again_text(item):
    """One item as keep's list says it: what it is, how it was released."""
    return item_text({**item, "source": item["source"]})


def again_at_resume(key, data, shown, choice=None, mode=None, out=print, read=None, tty=None, command=None):
    """At the resume or restart of the stopped session KEY (its session.json DATA; SHOWN its name): the option tokens
    to release again for this run alone (never saved into its options), as CHOICE says - True: every one offered,
    False: none (and they are forgotten), a list of ids: exactly these (the others forgotten), None: your
    again_at_resume (ask: one question on a terminal, TTY/READ for tests; without one nothing and a line names
    --again; yes: every one offered, said; off: none, kept). Never silently."""
    every = offered_again(key, data, mode)
    items = [item for item in every if item["offered"]]
    for item in (item for item in every if not item["offered"]):
        out(f"{shown}: not released again: {again_text(item)}: {printable(item['why'])}")
    if not items:
        return []
    command = command or f"sandbox-ai resume {shown}"
    chosen = again_setting() if choice is None else choice
    if chosen == "off":
        return []
    if chosen == "ask":
        asking = terminal() if tty is None else tty
        if not asking and read is None:
            out(f"{shown}: not released again: {len(items)} item{'s' if len(items) != 1 else ''} its last run "
                f"released for the run ({command} --again releases them for this run, --no-again forgets them)")
            return []
        out(f"{shown}: its last run released these for the run (not saved):")
        for item in items:
            out(f"  {again_text(item)}  id {printable(item['id'])}")
        ask = read or input
        try:
            answer = str(ask("Release these again for this run? [Y/n/choose] ")).strip().lower()
        except EOFError:
            answer = "n"
        if answer in ("n", "no"):
            chosen = False
        elif answer in ("c", "choose"):
            chosen = []
            for item in items:
                try:
                    reply = str(ask(f"  {again_text(item)}? [Y/n] ")).strip().lower()
                except EOFError:
                    reply = "n"
                if reply in ("", "y", "yes"):
                    chosen.append(item["id"])
        elif answer in ("", "y", "yes"):
            chosen = True
        else:
            out(f"{shown}: nothing released again (answer y, n or choose); they are kept for the next resume")
            return []
    # What this resume could not offer (blocked, the policy, a strict mode) is never forgotten by the answer to what it
    # offered: a later resume may offer it (r1 L4). Under the lock: an answer kept meanwhile stays (r1 L2).
    unoffered = {item["id"] for item in every if not item["offered"]}
    if chosen is False or chosen == []:
        with released_lock(key):
            write_released(key, [item for item in read_released(key) if item["id"] in unoffered])
        out(f"{shown}: nothing released again; the last run's releases are forgotten")
        return []
    if chosen in (True, "yes"):
        picked = items
    else:
        wanted = set(chosen)
        picked = [item for item in items if item["id"] in wanted]
        unknown = sorted(wanted - {item["id"] for item in items})
        if unknown:
            raise ValueError(f"--again-only: not among what its last run released: {', '.join(printable(i) for i in unknown)}")
        with released_lock(key):
            write_released(key, [item for item in read_released(key) if item["id"] in wanted | unoffered])
    # The agent's names (from an approval): the start resolves them public only and never follows them as yours
    # (launcher.again_approved, r4 M2) - handed over with the session's data, never saved.
    approved = [item["value"] for item in picked if item["kind"] == "host" and item["source"] == "approval"]
    if approved:
        data["again_approved"] = approved
    said = ", ".join(again_text(item) for item in picked)
    out(f"{shown}: released again for this run: {said}")
    with contextlib.suppress(AttributeError, OSError, ValueError):
        launcher().LOG.info("keep", f"{shown}: released again for this run at its resume: {said}")
    return [word for item in picked for word in item["option"]]


def last_run(key, data, mode=None, items=None):
    """`sandbox-ai keep NAME --last-run --json`: what a resume of the stopped session KEY would offer; ITEMS (a
    running session): what its restart would offer (carried_over: kept first, then asked about)."""
    return {"start": data.get("name") or key, "setting": again_setting(),
            "items": offered_again(key, data, mode, items=items)}


def team_lists(team):
    """[(listing, record)] of the members of TEAM that run, its lead first: what each got during its run that the
    project file (the team's workspace: one file for all) lacks. An item two members got is listed once, under the
    first member that can save it."""
    teams = module("team")
    data = teams.load(team)
    found, seen = [], set()
    lead = data.get("lead")
    for agent in sorted(data["members"], key=lambda a: a != lead):
        try:
            entry, record = target(teams.session_of(data, agent))
        except (OSError, ValueError, KeyError, TypeError):
            continue
        listing = build(entry, record)
        listing["items"] = [item for item in listing["items"] if not (item["offered"] and item["id"] in seen)]
        if listing["can_save"]:
            seen |= {item["id"] for item in offered(listing)}
        listing["member"] = agent
        found.append((listing, record))
    return found


def at_team_stop(team, decision=None, out=print, read=None, tty=None):
    """Before team TEAM is stopped (sandbox-ai team stop): one question for every member that got something (the file
    named once, the items per member), as at_stop. Its members are stopped with --no-keep after it."""
    if decision is False or (decision is None and setting() == "off"):
        return None
    try:
        found = team_lists(team)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        if decision is True:
            out(f"team {printable(team)}: nothing saved: {printable(exc)}")
        return None
    for _, record in found:
        mark_asked(record)
    return decide(found, decision, out, read, tty, f"sandbox-ai team stop {printable(team)}")


def decide(found, decision, out, read, tty, command):
    """The question (or the setting) for the lists FOUND [(listing, record)]: what is saved, as at_stop says; the
    results of save."""
    chosen = setting() if decision is None else "ask" if decision == "ask" else "save"
    lists = [(data, record) for data, record in found if offered(data)]
    if not lists or (chosen == "save" and not any(i["ticked"] for data, _ in lists for i in offered(data))):
        return []
    for data, _ in lists:
        if not data["can_save"]:
            show(data, out)
    lists = [(data, record) for data, record in lists if data["can_save"]]
    if not lists:
        return []
    only = {data["start"]: None for data, _ in lists}
    if chosen == "ask":
        asking = terminal() if tty is None else tty
        paths = list(dict.fromkeys(printable(data["project"]) for data, _ in lists))
        if not asking and read is None:
            count = sum(len(offered(data)) for data, _ in lists)
            out(f"not saved into {', '.join(paths)}: {count} item{'s' if count != 1 else ''} got during the run (no "
                f"terminal to ask: {command} --keep saves them; sandbox-ai keep NAME lists them)")
            return []
        for data, _ in lists:
            show(data, out)
        ask = read or input
        try:
            answer = str(ask(f"Save the ticked ones into {', '.join(paths)}? [Y/n/choose] ")).strip().lower()
        except EOFError:
            answer = "n"
        if answer in ("n", "no"):
            out("nothing saved")
            return []
        if answer in ("c", "choose"):
            for data, _ in lists:
                only[data["start"]] = []
                for item in offered(data):
                    try:
                        reply = str(ask(f"  {printable(data['start'])}: {item_text(item)}? "
                                        f"[{'Y/n' if item['ticked'] else 'y/N'}] ")).strip().lower()
                    except EOFError:
                        reply = ""
                    if reply in ("y", "yes") or (reply == "" and item["ticked"]):
                        only[data["start"]].append(item["id"])
        elif answer not in ("", "y", "yes"):
            out("nothing saved (answer y, n or choose)")
            return []
    results = []
    for data, record in lists:
        try:
            result = save(data["start"], only=only[data["start"]], data=data, record=record)
        except (OSError, ValueError) as exc:
            out(f"{printable(data['start'])}: {printable(exc)}")
            continue
        if result["saved"]:
            said(result, out)
        results.append(result)
    return results


def parser():
    p = argparse.ArgumentParser(prog="sandbox-ai keep", description=(
        "What a running start got during its run that its project file (.sandbox-ai.json) lacks - hosts allowed, "
        "devices, workspaces, MCP servers, kits, toolchains, agents, limits, a stricter mode - and saving it there. "
        "Ticked: what you gave for the run or longer; not ticked: approvals answered once. Never: logins, keys, "
        "secrets, a laxer mode, what the policy or a strict mode refuses."), allow_abbrev=False)
    p.add_argument("name", metavar="NAME", help="a running start (sandbox-ai list); with --team: a team")
    p.add_argument("--team", action="store_true",
                   help="NAME is a team (sandbox-ai team): the list of each member that runs, one file for all")
    p.add_argument("--json", action="store_true", help="as JSON (for scripts, the desktop app and the web interface)")
    p.add_argument("-y", "--yes", action="store_true",
                   help="save into the project file: the ticked items (without it the list is only shown)")
    p.add_argument("--only", action="append", metavar="ID",
                   help="with --yes: save exactly this item (its id from the list; repeatable), ticked or not")
    p.add_argument("--all", action="store_true", help="with --yes: the unticked items too")
    p.add_argument("--kept-always", action="store_true",
                   help="NAME is a session: what was kept 'always' for its project (the project file's allowances, "
                        "approved always) and whether its next start has it - one that reads no project file "
                        "(--no-config, another --config, --last-config) lacks what the file kept; --take-kept adds it")
    p.add_argument("--last-config", action="store_true",
                   help="with --kept-always: for a start with the project file as its last start read it")
    p.add_argument("--last-run", action="store_true",
                   help="NAME is a session: what its last run released for the run and its next resume offers again "
                        "(sandbox-ai resume NAME --again, --again-only ID, --no-again); a running one: what its "
                        "restart offers")
    return p


def main(argv, out=print):
    args = parser().parse_args(argv)
    try:
        if (args.only or args.all) and not args.yes:
            raise ValueError("--only and --all go with --yes")
        if args.only and args.all:
            raise ValueError("--only names the items, --all takes every one: one of them")
        if args.kept_always:
            if args.yes or args.team or args.only or args.all or args.last_run:
                raise ValueError("--kept-always lists: it goes without --yes, --team, --only, --all and --last-run")
            entry = module("starts").find(args.name)
            if not entry.get("directory"):
                raise ValueError(f"{printable(entry['name'])} is no kept session: its project's kept allowances "
                                 "are listed by sandbox-ai net show")
            sessions = module("starts").module("sessions")
            data = sessions.load(entry["id"])
            found = sessions.kept_listing(entry["id"], {**data, "name": entry["name"]}, args.last_config)
            if args.json:
                out(json.dumps(found, indent=2))
            else:
                kept = launcher().load_kept_module()
                for line in kept.listing_lines(launcher().launcher_namespace(), found, printable(entry["name"])):
                    out(line)
            return 0
        if args.last_run:
            if args.yes or args.team or args.only or args.all:
                raise ValueError("--last-run lists: it goes without --yes, --team, --only and --all")
            entry = module("starts").find(args.name)
            if not entry.get("directory"):
                raise ValueError(f"{printable(entry['name'])} is no kept session: nothing is kept for a resume")
            sessions = module("starts").module("sessions")
            data = sessions.load(entry["id"])
            try:
                mode = getattr(sessions.effective(data)[0], "mode", None)
            except (OSError, ValueError, SystemExit, AttributeError, KeyError, TypeError):
                mode = None
            carried = None
            if entry.get("state") in ("running", "paused"):
                # A restart of it stops it first: what its run released for the run is what its restart asks about
                # (the app asks before it restarts, with this list).
                try:
                    running, record = target(args.name)
                    carried = carried_over(running, record, build(running, record))
                except (OSError, KeyError, TypeError, AttributeError, NotRunning):
                    carried = None  # (what the file keeps, as for a stopped one)
            result = last_run(entry["id"], {**data, "name": entry["name"]}, mode, carried)
            if args.json:
                out(json.dumps(result, indent=2))
            else:
                out(f"{printable(entry['name'])}: what its last run released for the run" +
                    ("" if result["items"] else ": nothing"))
                for item in result["items"]:
                    out(f"  {'offered' if item['offered'] else 'not offered: ' + printable(item['why'])}: "
                        f"{again_text(item)}  id {printable(item['id'])}")
            return 0
        if args.team:
            if args.yes:
                raise ValueError("--team lists; save a member's items with sandbox-ai keep MEMBER --yes")
            found = [data for data, _ in team_lists(args.name)]
            if args.json:
                out(json.dumps({"team": args.name, "setting": setting(), "members": found}, indent=2))
            else:
                for data in found:
                    show(data, out)
            return 0
        if not args.yes:
            entry, record = target(args.name)
            data = build(entry, record)
            if args.json:
                out(json.dumps(data, indent=2))
            elif offered(data) and data["can_save"] and terminal():
                # (asked right here, as at its stop: the ticked ones, none, or each one - dead-end round 9, slice 2)
                decide([(data, record)], "ask", out, None, True, f"sandbox-ai keep {printable(data['start'])}")
            else:
                show(data, out)
                if offered(data) and data["can_save"]:
                    out(f"save the ticked ones: sandbox-ai keep {printable(data['start'])} --yes (or --only ID ...)")
            return 0
        result = save(args.name, only=args.only, every=args.all, out=out)
        if args.json:
            out(json.dumps(result, indent=2))
        else:
            said(result, out)
        return 0
    except ValueError as exc:
        if args.json:
            out(json.dumps({"error": printable(exc)}))
        print(f"sandbox-ai keep: {printable(exc)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
