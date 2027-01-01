#!/usr/bin/env python3
"""sandbox-ai mode: the security mode of a running sandbox - shown, changed while it runs, or with a restart.

  sandbox-ai mode [RUN] [--json]                   its mode now, the mode it started with, what it can change to
  sandbox-ai mode [RUN] MODE [--dry-run] [--json]  what changes at once and what needs a restart; without
                                                   --dry-run the part that changes at once is applied
  sandbox-ai mode [RUN] MODE --restart [--drop-option OPTION[=VALUE]] ...
                                                   the mode is kept in the start's options and it starts again
                                                   (as sandbox-ai resume RUN --restart --mode MODE: the agent
                                                   continues its conversation)

MODE: open, lax, low, medium, high, paranoid (docs/guide/security.md "Security modes"). RUN as for sandbox-ai net; left out when only one
sandbox runs, or only one for this folder.

Stricter is applied at once, without a question: what the new mode does not allow is closed (the firewall, the
proxy's allow-list; open connections there end, as with the kill switch), and high and paranoid take back what was
allowed during the run (they ask again). Laxer is asked first, naming what opens (--yes answers it), and refused
below a floor: the administrator's min_mode, a preset's mode, --mode-at-least. What only a new start can change -
read-only workspaces, limits, devices and displays, whether questions are asked at all, the questions before MCP tool
calls and the agent's own tools in a tainted run - is named, and stays as it is until --restart (modes.py has the
table). A change without --restart lasts until the sandbox ends (as sandbox-ai net allow): its next start has the
mode of its options again. A run of an older sandbox-ai, a run without the connection proxy and a task without a kept start change with
a restart only (the last: with a new start).

--json (for the app, the web interface and scripts) prints one object:
  {"name", "run", "mode": the mode now, "started": the mode at the start, "changed": when (or null), "origin",
   "floor": {"mode", "by"} or null, "live": can it change while it runs, "live_why": why not (or null),
   "restartable": can it start again with another mode, "restart_why": why not (or null),
   "pending": what of the mode now still needs a restart, "modes": [{"name", "summary", "direction": same | stricter
   | laxer, "refused": why it cannot be chosen (or null)}]}
and with MODE the change (with --dry-run: as it would be):
  {"name", "run", "was", "mode", "started", "direction", "refused": why nothing is done (or null),
   "confirm": a laxer mode, to be confirmed (--yes), "opens" and "closes": [{"kind": everything | hosts | net | tcp |
   dns | port | run, "values": [...], "text"}], "reset": what was allowed during the run is taken back, "live":
   [{"key", "text"}] what changes at once, "restart": [{"key", "text", "value"?}] what needs a restart (keys: those
   of modes.SWITCH, and "option" for a start option the new mode refuses), "drop": the start options the new mode refuses (a restart needs them dropped: --drop-option
   NAME), "can_live", "live_why", "can_restart", "restart_why", "applied": {"live": bool, "restart": bool},
   "restart_error": why --restart did not start it again (or null), "notes": [...]}

Standard library only.
"""
import argparse
import contextlib
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
LOADING = threading.RLock()
LIVE_FILE = "mode-live.json"  # in the run's directory (canary.MODE_LIVE_FILE): what a change during the run set
PLAN_SECONDS = 60
_modules = {}


def module(name):
    with LOADING:
        if name not in _modules:
            spec = importlib.util.spec_from_file_location(f"sandbox_ai_{name}_for_mode", HERE / f"{name}.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            if name == "agent_sandbox":
                for other in _modules.values():  # those loaded before it
                    if getattr(other, "_launcher", False) is None:
                        other._launcher = loaded
            elif hasattr(loaded, "_launcher"):
                if "agent_sandbox" in _modules:
                    loaded._launcher = _modules["agent_sandbox"]
                elif hasattr(loaded, "_launcher_source"):
                    loaded._launcher_source = launcher  # (loaded when it needs it: showing a mode needs none)
                else:
                    loaded._launcher = module("agent_sandbox")
            _modules[name] = loaded
        return _modules[name]


def launcher():
    return module("agent_sandbox")


def modes():
    """modes.py: the launcher's once that is loaded, else one of its own (loaded by path: a table and small checks) -
    showing a mode loads no launcher for it."""
    return _modules["agent_sandbox"].MODES if "agent_sandbox" in _modules else module("modes")


def printable(value):
    """launcher().printable, without loading the launcher for it (sessions.printable; a test keeps both the same)."""
    return module("sessions").printable(str(value))


def stamp():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


# --- the run and its start -----------------------------------------------------------------------------------------

def running(name, command="mode"):
    """The record (run.json with "directory") of the running sandbox NAME (None: the only one, or this folder's).
    COMMAND: "mode" (a change: a stopped start is started again for it after a yes on a terminal - net.RESUME_FOR),
    "mode show" (looking starts nothing)."""
    net = module("net")
    record = net.choose(net.running(), name, command=command)
    if record.get("kind") == "mcp":
        raise ValueError(f"{printable(record.get('name') or record.get('run'))} is an MCP server's own sandbox: its "
                         "mode is the one its definition starts it with (sandbox-ai mcp show)")
    return record


def awake(record, read=None, terminal=None, run_command=None):
    """A change needs the sandbox's answer: one that is paused gives none (its supervisor is frozen with it; through
    podman machine: "cannot create exec session"). On a terminal asked once - resumed here, and the change goes on;
    else a ValueError with code "paused" and the start to resume (launcher.live_refusal: the app and the web resume
    it after asking, then change the mode). TERMINAL, READ, RUN_COMMAND: for tests."""
    try:
        entry = module("starts").find(record.get("run"))
    except ValueError:
        return None
    if entry.get("state") != "paused":
        return None
    name, fixes = entry.get("name") or entry.get("id"), launcher().FIXES
    shown = printable(name)
    if fixes.resume_offered(str(name), "paused", "change its mode", read=read, terminal=terminal,
                            run_command=run_command, directory=entry.get("directory")):
        return None
    raise fixes.paused_refusal(entry.get("directory"), shown, resume=str(name))  # (a canary's pause: its own code)


def shown_name(record):
    return printable(module("net").label(record.get("run"), record))


def state(record):
    """{"mode", "started", "changed", "origin", "floor", "pending"} of RECORD's security mode: what holds now, what
    it started with, and what of the mode now only a restart sets (run.json "mode", as write_record keeps it)."""
    mode = record.get("mode") if isinstance(record.get("mode"), dict) else {}
    names = modes().NAMES
    name = mode.get("name") if mode.get("name") in names else None
    started = mode.get("started") if mode.get("started") in names else name
    floor = mode.get("floor") if isinstance(mode.get("floor"), dict) and mode["floor"].get("mode") in names else None
    return {"mode": name, "started": started, "changed": mode.get("changed") if isinstance(mode.get("changed"), str)
            else None, "origin": mode.get("origin") if isinstance(mode.get("origin"), str) else None,
            "floor": {"mode": floor["mode"], "by": str(floor.get("by") or "")} if floor else None,
            "pending": [str(item) for item in mode.get("restart") or [] if isinstance(item, str)]
            if isinstance(mode.get("restart"), list) else []}


def live_refusal(record):
    """Why the running sandbox RECORD cannot change its mode while it runs, or None."""
    if record.get("mode_live"):
        return None
    if record.get("proxy") is False:
        return "it runs without the connection proxy (--no-proxy or --offline), which holds a mode's rules"
    return "it was started by an older sandbox-ai, whose supervisor cannot change its mode"


def start_of(record):
    """(key, data) of the kept start (session) the running sandbox RECORD belongs to, or (None, None): a task in the
    foreground keeps no options to plan or start again with."""
    starts, sessions = module("starts"), module("sessions")
    try:
        entry = starts.find(record.get("run"))
    except ValueError:
        return None, None
    if not entry.get("directory") or entry.get("kind") == "mcp":
        return None, None
    try:
        return entry["id"], sessions.load(entry["id"])
    except (OSError, ValueError):
        return None, None


def restart_refusal(record, key, data, target=None):
    """Why the running sandbox RECORD cannot be started again with another mode (TARGET), or None."""
    if key is None:
        return "it is a task without a kept start (no session): end it and start anew with --mode"
    if not module("sessions").keeps_home(data):
        return "it was started with --no-keep: its HOME is discarded when it stops, so nothing would continue"
    if target == "paranoid":
        return ("paranoid keeps no HOME beyond a run, so a start that keeps its HOME cannot start again in it: end "
                "it and start anew with --mode paranoid")
    return None


def started_config(key):
    """Whether the kept start KEY's last start kept its project file as it read it (agent_sandbox.project_record):
    a plan for its running sandbox then reads that (--last-config), never the file as it is now, which its agent can
    write. A start of an older sandbox-ai: the file now, trusted or refused."""
    l = launcher()
    try:
        record = l.read_project_record(module("sessions").session_dir(key) / l.PROJECT_RECORD)
    except (ValueError, OSError):
        return False
    return record is not None and (record["path"] is None or record["text"] is not None)


def plan(key, data, mode, last_config=False):
    """(plan, dropped): the launcher's dry run of the start KEY (DATA: its session.json) in the mode MODE - with its
    options as they are, without those MODE refuses (DROPPED: [(given, why)], modes.switch_argv) - as its supervisor
    would start it; LAST_CONFIG: with its project file as its last start read it (its running sandbox's). ValueError
    with the launcher's words when it refuses that start."""
    l, sessions = launcher(), module("sessions")
    options, dropped = modes().switch_argv(l, data["agent"], sessions.run_options(data), mode)
    options = [*options, *(["--last-config"] if last_config else [])]
    directory = sessions.session_dir(key)
    # (paranoid keeps no HOME beyond a run: planned as the fresh start it would be - what it sets while the sandbox
    # runs does not depend on the HOME; its restart is refused, restart_refusal)
    cmd = [sys.executable, "-I", str(l.launcher_script()), data["agent"], *options, "--mode", mode,
           *(sessions.state_dir_args(key, data) if mode != "paranoid" else []),
           "--tmux-socket-dir", str(directory / "tmux"), "--start-id", key, "--dry-run"]
    try:
        result = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, cwd=data["cwd"],
                                timeout=PLAN_SECONDS)
    except subprocess.TimeoutExpired:
        raise ValueError("planning the start in that mode took too long; nothing was changed") from None
    except OSError as exc:
        raise ValueError(f"the start could not be planned ({exc.strerror or exc}); nothing was changed") from None
    if result.returncode != 0:
        said = [line for line in result.stderr.splitlines() if line.strip()][-4:]
        raise ValueError(f"a start in the mode {mode} would be refused, so nothing was changed:\n  "
                         + "\n  ".join(printable(line) for line in said or ["(no reason given)"]))
    try:
        found = json.loads(result.stdout)
    except (ValueError, RecursionError):
        raise ValueError("the launcher's plan was not readable; nothing was changed") from None
    if not isinstance(found, dict) or not isinstance(found.get("mode_live"), dict):
        raise ValueError("the launcher's plan does not say what a change of the mode sets; nothing was changed")
    return found, dropped


# --- what a change does ---------------------------------------------------------------------------------------------

def start_network(record):
    """(allow, pinned) of the run's start: its proxy's allow-list and its names with their addresses (proxy.json in
    the run's proxy directory). ValueError when they cannot be read."""
    path = Path(str(record.get("proxy_dir") or "")) / "proxy.json"
    try:
        config = json.loads(path.read_text())
        allow, pinned = config["allow"], config.get("pinned", {})
        if not isinstance(allow, dict) or not isinstance(pinned, dict):
            raise ValueError("not an allow-list")
    except (OSError, ValueError, KeyError, RecursionError):
        raise ValueError(f"what the run started with cannot be read ({printable(path)}): change its mode with a "
                         "restart") from None
    return allow, {str(name).lower(): [str(a) for a in addresses] for name, addresses in pinned.items()
                   if isinstance(addresses, list)}


def network_of(found):
    """What a planned start may reach of its own, by name: {"all", "hosts", "wildcards", "nets", "tcp", "dns",
    "ports"}."""
    def net(value):
        with contextlib.suppress(ValueError):
            return str(ipaddress.ip_network(str(value), strict=False))
        return str(value)
    return {"all": bool(found.get("egress_all_allow")),
            "hosts": [str(h).lower() for h in found.get("https_hosts") or []],
            "networks": [net(n) for n in found.get("https_networks") or []],
            "wildcards": [str(w).lower() for w in found.get("host_wildcards") or []],
            "nets": [net(n) for n in found.get("allow") or []],
            "tcp": [str(t) for t in found.get("allow_tcp") or []],
            "udp": [str(t) for t in found.get("allow_udp") or []],
            "dns": [str(n) for n in found.get("nameservers") or []],
            "ports": [int(p) for p in found.get("host_ports") or []]}


def split_target(value):
    address, _, port = str(value).rpartition(":")
    return str(ipaddress.ip_address(address.strip("[]"))), int(port)


def base_for(want, allow, pinned):
    """What the mode's start (WANT: network_of) leaves of the run's own start (ALLOW, PINNED: start_network), as the
    supervisor's "base": never more than the start had - what is more comes as an allow request (additions)."""
    def single(address):
        return f"{address}/128" if ":" in address else f"{address}/32"
    started = {key: set(map(str, allow.get(key) or [])) for key in ("nets", "https")}
    started_tcp = {(str(a), int(p)) for a, p in allow.get("tcp") or []}
    https = {single(address) for name in want["hosts"] for address in pinned.get(name, [])} | set(want["networks"])
    tcp = []
    for value in want["tcp"]:
        with contextlib.suppress(ValueError):
            target = split_target(value)
            if target in started_tcp:
                tcp.append([target[0], target[1]])
    # The UDP pairs (--allow-udp: the proxy's allow-list names each with its relay port) the mode's start has too.
    started_udp = {(str(entry[0]), int(entry[1])) for entry in allow.get("udp") or []
                   if isinstance(entry, list) and len(entry) >= 2}
    udp = []
    for value in want.get("udp") or []:
        with contextlib.suppress(ValueError):
            target = split_target(value)
            if target in started_udp and [target[0], target[1]] not in udp:
                udp.append([target[0], target[1]])
    return {"all": want["all"] and bool(allow.get("all")),
            "nets": sorted(set(want["nets"]) & started["nets"]), "https": sorted(https & started["https"]),
            "tcp": tcp, "dns": [ns for ns in want["dns"] if (ns, 53) in started_tcp],
            "loopback": sorted(set(want["ports"]) & {int(p) for p in allow.get("loopback") or []}),
            **({"udp": udp} if udp else {})}


def started_wildcards(record):
    """The host wildcards (--allow-host *.DOMAIN) the run started with: run.json "allow_wildcards", or what
    set_wildcards kept of them once a stricter mode took some away ("allow_wildcards_started")."""
    kept = record.get("allow_wildcards_started")
    found = kept if isinstance(kept, list) else record.get("allow_wildcards") or []
    return [str(w).lower() for w in found if isinstance(w, str)]


def additions(want, allow, pinned, wildcards=()):
    """(options, items): what the mode's start (WANT) may reach beyond the run's own start (WILDCARDS: the host
    wildcards it started with), as the options of `sandbox-ai net allow`, and for the question as [{"kind", "values",
    "text"}] (kind: everything, hosts, net, tcp, dns, port)."""
    options, items = [], []

    def add(kind, values, text):
        items.append({"kind": kind, "values": [str(v) for v in values], "text": text})
    if want["all"] and not allow.get("all"):
        add("everything", [], "every outbound destination, real DNS lookups")
        return ["--allow", "0.0.0.0/0", "--allow", "::/0", "--dns"], items
    if allow.get("all"):
        return [], []
    hosts = list(dict.fromkeys([name for name in want["hosts"] if name not in pinned]
                               + [w for w in want["wildcards"] if w not in wildcards]))
    for name in hosts:
        options += ["--allow-host", name]
    if hosts:
        add("hosts", hosts, "HTTPS to " + ", ".join(hosts))
    started = set(map(str, allow.get("nets") or []))
    for net in want["nets"]:
        if net not in started:
            options += ["--allow", net]
            add("net", [net], f"every port of {net}")
    started_tcp = {(str(a), int(p)) for a, p in allow.get("tcp") or []}
    for value in want["tcp"]:
        with contextlib.suppress(ValueError):
            if split_target(value) not in started_tcp:
                options += ["--allow-tcp", value]
                add("tcp", [value], f"TCP {value}")
    if want["dns"] and not any(int(p) == 53 for _, p in allow.get("tcp") or []):
        options.append("--dns")
        add("dns", [], "real DNS lookups")
    for port in want["ports"]:
        if port not in (allow.get("loopback") or []):
            options += ["--allow-host-port", str(port)]
            add("port", [port], f"this host's port {port}")
    return options, items


def closed(want, allow, pinned, reset, wildcards=()):
    """What a change to the mode's start (WANT) closes of what the run may reach now (WILDCARDS: the host wildcards
    it started with): [{"kind", "values", "text"}] (kind: everything, hosts, net, tcp, port, run - what was allowed
    during the run)."""
    items = []

    def add(kind, values, text):
        items.append({"kind": kind, "values": [str(v) for v in values], "text": text})
    if allow.get("all") and not want["all"]:
        add("everything", [], "every destination but those of the new mode (the run started with every destination "
                              "open)")
    gone = sorted(name for name in pinned if name not in want["hosts"]) + \
        sorted(w for w in wildcards if w not in want["wildcards"])
    if gone and not allow.get("all"):
        add("hosts", gone, "HTTPS to " + ", ".join(gone[:12]) + (f" and {len(gone) - 12} more" if len(gone) > 12
                                                                 else ""))
    nets = [n for n in map(str, allow.get("nets") or []) if n not in want["nets"]]
    if nets:
        add("net", nets, "every port of " + ", ".join(nets[:8]))
    wanted_tcp = set()
    for value in want["tcp"]:
        with contextlib.suppress(ValueError):
            wanted_tcp.add(split_target(value))
    tcp = [f"{a}:{p}" for a, p in allow.get("tcp") or [] if (str(a), int(p)) not in wanted_tcp
           and not (int(p) == 53 and str(a) in want["dns"])]
    if tcp:
        add("tcp", tcp, "TCP " + ", ".join(tcp[:8]))
    ports = [str(p) for p in allow.get("loopback") or [] if int(p) not in want["ports"]]
    if ports:
        add("port", ports, "this host's port" + ("s " if len(ports) > 1 else " ") + ", ".join(ports))
    if reset:
        add("run", [], "what was allowed during the run (sandbox-ai net allow, answers for the run): the mode asks "
                       "again")
    return items


def differing(one, other):
    """The keys of modes.SWITCH whose value differs between the modes ONE and OTHER (the limits by their ceilings)."""
    m = modes()
    return [key for key in m.SWITCH if key != "summary" and m.MODES[one].get(key) != m.MODES[other].get(key)]


def parts(was, started, target, found, found_started, dropped, record):
    """(live, restart): [{"key", "text"}] of what a change from WAS to TARGET sets at once, and of what differs
    between the run's start (STARTED; FOUND_STARTED: its plan) and TARGET (FOUND) that only a restart sets."""
    m = modes()
    live, restart = [], []
    for key in differing(was, target) + (["refuses"] if (was in m.STRICT) != (target in m.STRICT)
                                         and "refuses" not in differing(was, target) else []):
        how, text = m.SWITCH[key]
        if key == "privacy_check":
            continue  # (below: live only in a run whose proxy takes it, and only where the start had the check)
        if how in ("live", "both") and not any(item["text"] == text for item in live):
            live.append({"key": key, "text": text})
    if network_of(found) != network_of(found_started) and not any(item["key"] == "network" for item in live):
        live.insert(0, {"key": "network", "text": m.SWITCH["network"][1]})

    def add(key, text, value=None):
        if not any(item["text"] == text for item in restart):
            restart.append({"key": key, "text": text, **({"value": str(value)} if value is not None else {})})
    if found.get("ask") != found_started.get("ask"):
        add("ask", f"questions: {found.get('ask')} instead of {found_started.get('ask')}"
            + (" - until then nothing is asked: what the new mode would ask about is refused"
               if found_started.get("ask") == "off" else " - until then the questions stay on"),
            found.get("ask"))
    # Off, and on again, at once (the proxy's SSH block, push and publish checks: ProxyServer.privacy_lifted) where the
    # start had the check; a run of an older sandbox-ai (no "privacy_live": its proxy knows no such setting) restarts.
    off_live = bool(record.get("privacy_live")) and found_started.get("privacy_check") != "off" and \
        "off" in (found.get("privacy_check"), m.MODES[was].get("privacy_check")) and "privacy_check" in differing(was, target)
    if off_live:
        live.append({"key": "privacy_check", "text": m.SWITCH["privacy_check"][1]})
    if found.get("privacy_check") != found_started.get("privacy_check") and not (off_live and found.get("privacy_check") == "off"):
        add("privacy_check", f"the privacy check of pushes: {found.get('privacy_check')} instead of "
                             f"{found_started.get('privacy_check')}", found.get("privacy_check"))
    if found.get("privacy_writes") and found_started.get("privacy_writes") and \
            found.get("privacy_writes") != found_started.get("privacy_writes"):
        add("privacy_writes", f"the writes the privacy check asks about: {found.get('privacy_writes')} instead of "
                              f"{found_started.get('privacy_writes')}", found.get("privacy_writes"))
    limits = m.MODES[target].get("limits", {})
    if limits != m.MODES[started].get("limits", {}):
        text = ", ".join(f"{key} {value}" for key, value in limits.items()) or "the launcher's own"
        add("limits", f"limits: {text} (by hand at once: sandbox-ai limits {shown_name(record)})", text)
    ro = (found.get("workspace_mode"), bool((found.get("mode") or {}).get("other_workspaces_read_only")))
    if ro != (found_started.get("workspace_mode"),
              bool((found_started.get("mode") or {}).get("other_workspaces_read_only"))):
        value = "all" if ro[0] == "ro" else "others" if ro[1] else "none"
        add("other_workspaces_ro", "workspaces: " + {"all": "all read-only", "others": "those after the first "
                                                     "read-only", "none": "writable"}[value], value)
    if bool(found.get("log_debug")) != bool(found_started.get("log_debug")):
        add("flags", "--log-debug: " + ("on" if found.get("log_debug") else "off"),
            "on" if found.get("log_debug") else "off")
    level = lambda value: (value.get("telemetry") or {}).get("level")  # noqa: E731
    if level(found) != level(found_started):
        add("telemetry", f"the telemetry level: {level(found)}", level(found))
    cats = lambda value: sorted((value.get("canaries") or {}).get("categories") or [])  # noqa: E731
    if cats(found) != cats(found_started):
        add("canaries", "the canary files planted: " + (", ".join(cats(found)) or "none"),
            ", ".join(cats(found)) or "-")
    if m.MODES[target].get("addresses") != m.MODES[started].get("addresses"):
        opened = m.MODES[target].get("addresses") == "open"
        add("addresses", ("this host's loopback, and names that follow into private, link-local and metadata "
                          "addresses: " + ("open" if opened else "closed again")), "open" if opened else "closed")
    if m.MODES[target].get("taint") != m.MODES[started].get("taint") or \
            m.MODES[target].get("rules") != m.MODES[started].get("rules"):
        add("taint", "questions before MCP tool calls and the agent's own tools in a tainted run; the rule for "
                     "devices handed over later")
    for given, why in dropped:
        add("option", f"{given} stays as it is until the restart ({why}); the new mode refuses it at a start: the "
                      "restart needs it dropped (--drop-option)", given)
    return live, restart


def drop_options(dropped):
    """The start options of DROPPED ([(given, why)]) as --drop-option takes them: each option once."""
    names = []
    for given, _ in dropped:  # (without the dashes, as --drop-option takes a name: `--drop-option allow-host`)
        names += [token.partition("=")[0].lstrip("-") for token in given.split() if token.startswith("--")]
    return list(dict.fromkeys(names))


def own_decisions(data):
    """{"decide": {KIND: VALUE} of the start's own --decide (DATA: its session.json; the later of one kind wins),
    "pentest_all": whether its own options have --pentest-all} - what a change to or from the mode open leaves as it
    is (open_requests)."""
    decide, pentest_all = {}, False
    with contextlib.suppress(Exception):  # (a run without its saved options has no own --decide to keep)
        options = [str(token) for token in module("sessions").run_options(data or {})]
        for index, token in enumerate(options):
            if token == "--pentest-all":
                pentest_all = True
            value = token[len("--decide="):] if token.startswith("--decide=") else \
                options[index + 1] if token == "--decide" and index + 1 < len(options) else None
            if value:
                kind, _, setting = value.partition("=")
                decide[kind] = setting
    return {"decide": decide, "pentest_all": pentest_all}


def open_requests(was, target, start):
    """[the supervisor's requests] that a change from the mode WAS to TARGET sends beside the op mode: the mode open's
    pentest profile pentest-everything for every host (--pentest-all; `approvals all RUN on --scope all`) and its
    decisions per kind (`approvals kinds RUN KIND=VALUE`), each put on or taken back. START (own_decisions): what the
    start's own options set stays - its --decide of a kind, its own --pentest-all. [] where neither differs."""
    m = modes()
    mine, before = m.MODES[target].get("decide") or {}, m.MODES[was].get("decide") or {}
    on, off = bool(m.MODES[target].get("pentest_all")), bool(m.MODES[was].get("pentest_all"))
    own = (start or {}).get("decide") or {}
    requests = []
    if on != off and not (start or {}).get("pentest_all"):
        if on:
            profile = launcher().load_pentest_profiles_module().resolve("pentest-everything", scope=[])
            requests.append({"op": "pentest-profile", "action": "apply", "profile": profile})
        else:
            requests.append({"op": "pentest-profile", "action": "off"})
    guards = launcher().RUNTIME.GUARD_VALUES
    for kind, value in mine.items():
        if before.get(kind) != value and kind not in own:
            requests.append({"op": "decide-kind", "action": "set", "category": kind, "value": value})
    for kind in before:
        if kind not in mine:
            back = own.get(kind) or ("default" if kind in guards else "ask")
            requests.append({"op": "decide-kind", "action": "set", "category": kind, "value": back})
    return requests


def direction(was, target):
    rank = modes().rank
    return "same" if was == target else "stricter" if rank(target) > rank(was) else "laxer"


def prepare(record, target):
    """The change of the running sandbox RECORD to the mode TARGET, as it would be: the dictionary --json prints
    (with "_request": what its supervisor is sent, "_allow": what `sandbox-ai net allow` opens after it, "_start":
    (key, data) of its start). Nothing is changed."""
    l, m = launcher(), modes()
    now = state(record)
    was, started = now["mode"] or m.DEFAULT, now["started"] or now["mode"] or m.DEFAULT
    change = {"name": shown_name(record), "run": record.get("run"), "was": was, "mode": target, "started": started,
              "direction": direction(was, target), "refused": None, "confirm": False, "opens": [], "closes": [],
              "reset": False, "live": [], "restart": [], "drop": [], "can_live": False, "live_why": None,
              "can_restart": False, "restart_why": None, "applied": {"live": False, "restart": False},
              "restart_error": None, "notes": []}
    key, data = start_of(record)
    change["_start"] = (key, data)
    change["restart_why"] = restart_refusal(record, key, data, target)
    change["can_restart"] = change["restart_why"] is None
    change["live_why"] = live_refusal(record) or (
        "it is a task without a kept start: its options are not kept, so what the new mode sets cannot be planned"
        if key is None else None)
    change["can_live"] = change["live_why"] is None
    change["refused"] = m.switch_refusal(target, was, l.load_policy(), l.POLICY_FILE, now["floor"])
    if change["refused"] or key is None:
        return change
    # The running sandbox's own project file, as its start read it (one its agent wrote since is not read).
    last = started_config(key)
    found, dropped = plan(key, data, target, last)
    found_started = found
    if started != target:
        try:
            found_started = plan(key, data, started, last)[0]
        except ValueError:  # (its start's own mode cannot be planned now, say its project file changed since: the
            pass            # restart part then names only what the modes' own table says differs)
    change["drop"] = drop_options(dropped)
    change["live"], change["restart"] = parts(was, started, target, found, found_started, dropped, record)
    change["reset"] = target in m.STRICT and m.rank(target) > m.rank(was)
    want = network_of(found)
    if change["can_live"]:
        try:
            allow, pinned = start_network(record)
        except ValueError as exc:
            change["can_live"], change["live_why"] = False, str(exc)
    if change["can_live"]:
        wildcards = started_wildcards(record)
        options, opens = additions(want, allow, pinned, wildcards)
        change["opens"] = opens
        change["closes"] = closed(want, allow, pinned, change["reset"], wildcards)
        change["_wildcards"] = [w for w in wildcards if w in want["wildcards"]]
        guard, secrets_ = found.get("package_guard"), found.get("secret_guard")
        canaries = found.get("canaries") if isinstance(found.get("canaries"), dict) else {}
        record_ = {"name": target, "origin": f"sandbox-ai mode, {stamp()} (it started as {started})",
                   "refuses": list(found["mode_live"].get("refuses") or []),
                   "approval_scope": found["mode_live"].get("approval_scope", "always")}
        change["_request"] = {
            "op": "mode", "mode": record_, "ruleset": found["mode_live"].get("ruleset"),
            "base": base_for(want, allow, pinned), "reset": change["reset"],
            "settings": {
                **({"packages": {k: guard[k] for k in ("malicious", "min_age", "new_names", "min_age_days", "by")
                                 if k in guard}} if isinstance(guard, dict) else {}),
                **({"secrets": {k: secrets_[k] for k in ("on_send", "on_shape") if k in secrets_}}
                   if isinstance(secrets_, dict) else {}),
                **({"canary_block": canaries.get("on_send") != "report"} if canaries.get("on_send") else {}),
                # (off: lifted live - the proxy's SSH block, push and publish checks; on: back where the start had it)
                **({"privacy_check": found["privacy_check"]} if found.get("privacy_check") in ("on", "off") else {})}}
        change["_allow"] = options
        change["_canary"] = {k: canaries[k] for k in ("on_read", "on_send") if k in canaries}
        change["_open"] = open_requests(was, target, own_decisions(data))
    else:
        change["live"] = []
    if record.get("ask") == "allow" and target in m.STRICT:
        # As a start with --mode high --ask allow says: the mode's questions are answered by the launcher too.
        change["notes"].append(f"this run was started with --ask allow: every question of {target} is answered "
                               "\"allow\" at once, nobody is asked (what the mode refuses stays refused); a restart "
                               "with --ask on puts its questions to you")
    # Laxer is asked: a laxer mode, or anything that opens.
    change["confirm"] = change["direction"] == "laxer" or bool(change["opens"])
    return change


# --- applying it ----------------------------------------------------------------------------------------------------

def read_live(record):
    try:
        data = json.loads((Path(record["directory"]) / LIVE_FILE).read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def write_json(path, value):
    fd, temporary = tempfile.mkstemp(prefix=".mode-", dir=Path(path).parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(value, stream)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def launch_log():
    """launchlog.py, the one copy of this process (launcher.log)."""
    loaded = sys.modules.get("sandbox_ai_launchlog")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_launchlog", HERE / "launchlog.py")
        made = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(made)
        loaded = sys.modules.setdefault("sandbox_ai_launchlog", made)
    return loaded


def forget_given(record):
    """After a change to high or paranoid took back what was allowed during the run: the host's records of it - the
    names pinned in the sandbox's hosts file, what `net show --keep` would keep, the wildcards added. Never raises:
    what could not be taken back is said in launcher.log and returned in words (None when all of it was)."""
    net = module("net")
    failed = None
    try:
        names = list(net.remembered(record))
        if names:
            net.update_hosts(record, {}, remove=names)
    except Exception as exc:  # noqa: BLE001 - the mode's change holds; what is left of the run's records is said
        failed = f"the names allowed during the run could not be taken out of its hosts file ({type(exc).__name__}: " \
                 f"{exc})"
    try:
        net.given_file(record).unlink(missing_ok=True)
    except OSError as exc:
        failed = failed or f"what was allowed during the run could not be forgotten ({exc.strerror or exc})"
    if failed:
        launch_log().warning("mode", f"{record.get('name') or record.get('run')}: {failed}")
    return failed
    with contextlib.suppress(Exception):
        added = [w for w in net.run_wildcards(record) if w not in (record.get("allow_wildcards") or [])]
        if added:
            net.change_wildcards(record, "revoke", added)


def set_wildcards(record, keep):
    """The start's own host wildcards as the mode now holds them: KEEP of those it started with. The supervisor's
    DNS stub is told (control op "wildcards": a lookup below one that is gone is refused or asked like any other),
    and run.json names them for the launcher's watch, which answers the lookups below a wildcard by itself - with
    what the run started with kept beside them ("allow_wildcards_started") for the way back."""
    net, starts = module("net"), module("starts")
    started = started_wildcards(record)
    now = [str(w).lower() for w in record.get("allow_wildcards") or [] if isinstance(w, str)]
    if sorted(keep) == sorted(now):
        return
    add, remove = [w for w in keep if w not in now], [w for w in now if w not in keep]
    shared = [w for w in add if w in [str(v).lower() for v in record.get("shared_wildcards") or []]]
    net.ask(record["directory"], {"op": "wildcards", "add": add, "remove": remove, "shared": shared})
    starts.rewrite_json(Path(record["directory"]) / "run.json",
                        {"allow_wildcards": list(keep), "allow_wildcards_started": started})


def write_record(record, change, answer):
    """run.json's "mode" after the change: the supervisor's record with the mode of the start ("started"), when it
    changed and what of it still needs a restart ("restart"); and the canary decisions for the launcher's watch."""
    starts = module("starts")
    held = answer.get("mode") if isinstance(answer.get("mode"), dict) else change["_request"]["mode"]
    # The start's floor stays in run.json, also where the supervisor's answer does not name it: the next change is
    # checked against it here (state, modes.switch_refusal).
    floor = state(record)["floor"]
    if floor and not isinstance(held.get("floor"), dict):
        held = {**held, "floor": floor}
    mode = {**held, "started": change["started"], "changed": answer.get("changed") or stamp(),
            "restart": [item["text"] for item in change["restart"]]}
    if mode["name"] == change["started"] and not mode["restart"]:
        mode.pop("restart")
    starts.rewrite_json(Path(record["directory"]) / "run.json", {"mode": mode})
    live = read_live(record)
    write_json(Path(record["directory"]) / LIVE_FILE,
               {**live, "mode": change["mode"], "changed": mode["changed"],
                **({"canary": change["_canary"]} if len(change.get("_canary") or {}) == 2 else {})})


def note_history(record, change, how):
    """The change in the start's history (sandbox-ai list --history) and in the run's timeline (activity, report)."""
    key, _ = change["_start"]
    with contextlib.suppress(Exception):
        module("starts").record(module("net").label(record.get("run"), record), "mode", key or record.get("run"),
                                record.get("run"), was=change["was"], to=change["mode"], how=how)
    if key is not None:
        with contextlib.suppress(Exception):
            module("sessions").activity_event(key, "mode", note=f"{change['was']} -> {change['mode']} ({how})")


def apply_live(record, change, out):
    """The part of CHANGE that holds at once: the supervisor's (its mode, rules, guards, scope, what the start's own
    allowances are narrowed to), then what the new mode opens beyond the start (as sandbox-ai net allow), what an
    earlier change opened and this one does not, and the host's records."""
    net = module("net")
    run = record.get("run")
    answer = net.ask(record["directory"], change["_request"])
    for request in change.get("_open") or []:  # (the mode open's pentest-all and decisions per kind, on or back)
        try:
            net.ask(record["directory"], request)
        except (ValueError, OSError) as exc:  # (the administrator's policy holds a part back: said, the rest holds)
            what = "--pentest-all" if request["op"] == "pentest-profile" else \
                f"--decide {request.get('category')}={request.get('value')}"
            change["notes"].append(f"{what} was not set while it runs: {printable(str(exc))[:300]}")
    try:
        set_wildcards(record, change.get("_wildcards") or [])
    except (ValueError, OSError) as exc:
        change["notes"].append(f"the start's host wildcards could not be set to what the mode holds: {exc}")
    before = [str(token) for token in read_live(record).get("opened") or []]
    wanted = list(change["_allow"])
    if change["reset"]:
        failed = forget_given(record)
        if failed:
            change["notes"].append(failed)
        before = []
    stale = revoke_tokens(before, wanted)
    if stale:
        said, why = [], []
        if net.main(["revoke", run, *stale], out=said.append, brief=True, err=why.append) != 0:
            change["notes"].append("what an earlier change of the mode opened could not all be taken back: "
                                   f"sandbox-ai net revoke {shown_name(record)} {' '.join(stale)}"
                                   + (f" ({' '.join(why)[-400:]})" if why else ""))
    opened = []
    if wanted:
        try:
            # What it opens recorded first (with what is still open from before): a record written after the allow
            # that did not fit (a full disk) lost it - a later change to a closed mode never took it back (fail open).
            write_json(Path(record["directory"]) / LIVE_FILE,
                       {**read_live(record), "opened": list(dict.fromkeys([*before, *wanted]))})
        except OSError as exc:
            change["notes"].append("the mode is set, but what it opens was not opened: its record could not be "
                                   f"written ({exc.strerror or exc}; sandbox-ai gc --check shows what can be freed)")
            wanted = []
    if wanted:
        said, why = [], []
        record_now = {**record, "mode": answer.get("mode", change["_request"]["mode"])}
        with contextlib.suppress(Exception):
            module("starts").rewrite_json(Path(record["directory"]) / "run.json", {"mode": record_now["mode"]})
        if net.main(["allow", run, *wanted], out=said.append, brief=True, err=why.append) == 0:
            opened = wanted
        else:
            change["notes"].append("the mode is set, but what it opens could not be opened: sandbox-ai net allow "
                                   f"{shown_name(record)} {' '.join(wanted)}"
                                   + (f" ({' '.join(why)[-400:]})" if why else ""))
    write_record(record, change, answer)
    live = read_live(record)
    try:
        write_json(Path(record["directory"]) / LIVE_FILE, {**live, "opened": opened})
    except OSError as exc:  # (what was recorded before the allow stays: a later change takes back more, never less)
        change["notes"].append(f"what the mode opened could not be recorded anew ({exc.strerror or exc})")
    note_history(record, change, "while it runs")
    change["applied"]["live"] = True
    return answer


def revoke_tokens(before, wanted):
    """The `net allow` options an earlier change opened (BEFORE) that this one does not (WANTED), as pairs kept
    together (--allow-host NAME); --dns alone."""
    def pairs(tokens):
        found, index = [], 0
        while index < len(tokens):
            if tokens[index] == "--dns":
                found.append((tokens[index],))
                index += 1
            else:
                found.append(tuple(tokens[index:index + 2]))
                index += 2
        return found
    keep = set(pairs(list(wanted)))
    return [token for pair in pairs(list(before)) if pair not in keep for token in pair]


def restart(record, change, drops, out, again=None, take_kept=None):
    """The start again with the mode kept in its options (sandbox-ai resume NAME --restart --mode MODE). AGAIN: what
    the restart does with what the run released for the run (keep.again_at_resume; None: your again_at_resume);
    TAKE_KEPT: whether it takes in what you kept 'always' that it does not read (None: asked on a terminal)."""
    starts = module("starts")
    name = module("net").label(record.get("run"), record)
    try:
        result = starts.act("resume", name, out=out, restart=True, options=["--mode", change["mode"]],
                            dropped=list(drops), again=again,
                            **({"take_kept": take_kept} if take_kept is not None else {}))
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        # Said with what was done at once (a stricter mode holds already), never instead of it.
        change["restart_error"] = str(getattr(exc, "strerror", None) or exc)
        return 1
    change["applied"]["restart"] = result in (0, None)
    if not change["applied"]["restart"]:
        change["restart_error"] = f"the new start ended with status {result}"
    return result


def text_lines(change, dry):
    """The change as lines for a terminal."""
    lines, t = [], module("textout")
    name = change["name"]
    if change["refused"]:
        return [t.style(f"{name}: not changed: {change['refused']}", "bad")]
    head = f"{name}: security mode {change['was']} -> {change['mode']} ({change['direction']})"
    lines.append(head + (" - what would change:" if dry else ""))
    if change["can_live"]:
        if change["live"] or change["closes"] or change["opens"]:
            lines.append("  at once:" if dry else "  at once (done):" if change["applied"]["live"] else "  at once:")
        lines += [f"    {item['text']}" for item in change["live"]]
        lines += [f"    closes: {item['text']}" for item in change["closes"]]
        lines += [f"    opens: {item['text']}" for item in change["opens"]]
    else:
        lines.append(f"  not while it runs: {change['live_why']}")
    if change["restart"]:
        lines.append("  with a restart (done)" if change["applied"]["restart"] else
                     "  only with a restart (until then as it started):")
        lines += [f"    {item['text']}" for item in change["restart"]]
    if change["restart_error"]:
        lines.append("  " + t.style("NOT restarted:", "bad") + " " + "\n    ".join(printable(line) for line in
                                                         change["restart_error"].splitlines()))
    if not change["applied"]["restart"] and (change["restart"] or not change["can_live"]):
        if change["can_restart"]:
            drop = "".join(f" --drop-option {option}" for option in change["drop"])
            lines.append(f"  restart it with the new mode (the agent continues its conversation): sandbox-ai mode "
                         f"{name} {change['mode']} --restart{drop}")
        else:
            lines.append(f"  it cannot be restarted with another mode: {change['restart_why']}")
    lines += [f"  note: {note}" for note in change["notes"]]
    return lines


def public(change):
    return {key: value for key, value in change.items() if not key.startswith("_")}


def confirmed(change, read=None):
    """The human's yes to a laxer mode, asked on the terminal (READ: the answer, for tests); False without one."""
    if read is None and not (sys.stdin.isatty() and sys.stderr.isatty()):
        return False
    opens = "; ".join(item["text"] for item in change["opens"]) or \
        "nothing by default, but its rules, its guards and its questions are laxer"
    question = (f"{change['name']}: {change['mode']} is laxer than {change['was']}. It opens: {opens}. "
                "Change it? [y/N] ")
    try:
        answer = input(question) if read is None else read(question)
    except (EOFError, KeyboardInterrupt):
        return False
    return str(answer).strip().lower() in ("y", "yes", "j", "ja")


def switch(name, target, do_restart=False, yes=False, dry=False, drops=(), out=print, read=None, again=None,
           take_kept=None):
    """Change the running sandbox NAME to the mode TARGET (the module's docstring); the change as --json prints it.
    AGAIN, TAKE_KEPT: the answers of a restart's questions about what the run released for the run and what you kept
    'always' that its start does not read (restart)."""
    record = running(name)
    if not dry:
        awake(record, read)
    change, asked = prepare(record, target), False
    if change["refused"] or dry:
        return change
    if change["was"] == target and not do_restart:
        change["notes"].append(f"it is in the mode {target} already"
                               + ("; what still needs a restart: add --restart" if state(record)["pending"] else ""))
        return change
    if not change["can_live"] and not do_restart:
        if not change["can_restart"]:
            change["refused"] = f"{change['live_why']}; and {change['restart_why']}"
            return change
        # Everything needs the restart: asked on a terminal, else named (--yes answers the question about a laxer
        # mode, never this one: a restart ends what runs in the sandbox, so it is asked for by name).
        if not ask_restart(change, read):
            change["refused"] = (f"{change['live_why']}: only a restart changes its mode - sandbox-ai mode "
                                 f"{change['name']} {target} --restart (nothing was changed)")
            return change
        do_restart = asked = True
    if change["confirm"] and not yes and not confirmed(change, read):
        change["refused"] = (f"{target} is laxer than {change['was']}"
                             + (" and opens: " + "; ".join(item["text"] for item in change["opens"])
                                if change["opens"] else "")
                             + ": confirm it with --yes (or answer the question on a terminal)")
        return change
    if do_restart and not change["can_restart"]:
        change["refused"] = change["restart_why"]
        return change
    stricter = change["direction"] == "stricter"
    if change["can_live"] and change["was"] != target and (stricter or not do_restart):
        apply_live(record, change, out)  # stricter: at once, also before a restart that may be refused
    if not do_restart and change["restart"] and change["can_restart"] and not change["refused"] and \
            ask_restart(change, read, rest=True):
        do_restart = asked = True  # (what holds only with a restart: asked once on a terminal, then done right here)
    if do_restart:
        if change["was"] != target and not change["applied"]["live"]:
            note_history(record, change, "with a restart")
        # (an asked restart leaves out what the new mode refuses, as the line it replaces named: --drop-option)
        restart(record, change, list(drops) or (list(change["drop"]) if asked else []), out, again, take_kept)
    return change


def ask_restart(change, read=None, rest=False):
    """The human's yes to the restart a change of the mode needs (READ: the answer, for tests); False without a
    terminal. REST: the part that could change while it runs has changed; the rest holds only after a restart."""
    if read is None and not (sys.stdin.isatty() and sys.stderr.isatty()):
        return False
    if rest:
        question = (f"{change['name']}: the rest of {change['mode']} holds only after a restart ("
                    + "; ".join(item["text"] for item in change["restart"])[:300]
                    + "). Restart it now (the agent continues its conversation)? [y/N] ")
    else:
        question = (f"{change['name']} cannot change its mode while it runs ({change['live_why']}). Restart it with "
                    f"--mode {change['mode']} now (the agent continues its conversation)? [y/N] ")
    try:
        answer = input(question) if read is None else read(question)
    except (EOFError, KeyboardInterrupt):
        return False
    return str(answer).strip().lower() in ("y", "yes", "j", "ja")


def show(name):
    """What `sandbox-ai mode [RUN]` says: the mode now and what it can change to (the module's docstring)."""
    m = modes()
    record = running(name, command="mode show")
    now = state(record)
    key, data = start_of(record)
    was = now["mode"] or m.DEFAULT
    live_why = live_refusal(record) or (
        "it is a task without a kept start: its options are not kept" if key is None else None)
    restart_why = restart_refusal(record, key, data)
    configio = module("configio")
    if configio.no_policy_file():  # (load_policy answers {} for exactly that: only a policy file is judged by the launcher)
        policy, policy_file = {}, configio.POLICY_FILE
    else:
        l = launcher()
        policy, policy_file = l.load_policy(), l.POLICY_FILE
    return {"name": shown_name(record), "run": record.get("run"), "mode": was, "started": now["started"] or was,
            "changed": now["changed"], "origin": now["origin"], "floor": now["floor"],
            "live": live_why is None, "live_why": live_why,
            "restartable": restart_why is None, "restart_why": restart_why, "pending": now["pending"],
            "modes": [{"name": other, "summary": m.MODES[other]["summary"], "direction": direction(was, other),
                       "refused": m.switch_refusal(other, was, policy, policy_file, now["floor"])}
                      for other in m.NAMES]}


def show_lines(found, colour=None):
    """The security mode of a running sandbox for a terminal: its name and mode, what may change it (aligned), then a
    table of the modes - the one it has marked, stricter and laxer in their colours, a refused one in red."""
    t, lines = module("textout"), []
    colour = t.colour_enabled() if colour is None else colour
    t.section(f"{found['name']}: security mode {found['mode']}", lines.append, colour,
              note=f"started as {found['started']}; changed {t.ago(found['changed']) if found['changed'] else '?'}"
              if found["started"] != found["mode"] else "")
    fields = []
    if found["floor"]:
        fields.append(("floor", f"{found['floor']['mode']} ({printable(found['floor']['by'])})"))
    fields += [("needs a restart", text) for text in found["pending"]]
    fields.append(("while it runs", f"it can be changed: sandbox-ai mode {found['name']} MODE" if found["live"] else
                   t.style(f"not changeable: {found['live_why']}", "warn", colour)))
    fields.append(("with a restart", f"sandbox-ai mode {found['name']} MODE --restart" if found["restartable"] else
                   t.style(f"not possible: {found['restart_why']}", "warn", colour)))
    t.pairs(fields, lines.append, colour=colour)
    lines.append("")
    kinds = {"same": "ok", "stricter": "accent", "laxer": "warn"}
    t.table(["", "MODE", "DIRECTION", "WHAT"],
            [["*" if entry["direction"] == "same" else "", entry["name"],
              t.style(entry["direction"], kinds.get(entry["direction"]), colour),
              t.style(f"refused: {entry['refused']}", "bad", colour) if entry["refused"] else entry["summary"]]
             for entry in found["modes"]], lines.append, colour=colour)
    return lines


def parser():
    m = modes()
    p = argparse.ArgumentParser(
        prog="sandbox-ai mode", allow_abbrev=False,
        description="The security mode of a running sandbox: shown, changed while it runs, or with a restart.",
        epilog="Stricter is applied at once; laxer is asked first (--yes) and refused below a floor (the "
               "administrator's min_mode, a preset's mode, --mode-at-least). Without --dry-run the part that can "
               "change while the sandbox runs is applied, until the sandbox ends; --restart starts it again with "
               "the mode kept in its options.")
    p.add_argument("run", nargs="?", metavar="RUN", help="a running sandbox (sandbox-ai list); left out: the only "
                                                         "one, or this folder's")
    p.add_argument("mode", nargs="?", metavar="MODE", help=f"the new mode: {', '.join(m.NAMES)}; left out: show")
    p.add_argument("-r", "--restart", action="store_true",
                   help="keep the mode in the start's options and start it again (the agent continues its "
                        "conversation): everything of the mode holds then")
    p.add_argument("--drop-option", action="append", default=[], metavar="OPTION[=VALUE]",
                   help="with --restart: leave this saved option out (one the new mode refuses at a start); "
                        "repeatable")
    module("starts").module("sessions").add_again_options(p)  # (with --restart: as resume --restart has them)
    module("starts").module("sessions").add_kept_options(p)  # (so too: what you kept 'always', R2-7)
    p.add_argument("-n", "--dry-run", action="store_true", help="only say what would change at once and what needs "
                                                                "a restart")
    p.add_argument("-y", "--yes", action="store_true", help="a laxer mode without the question")
    p.add_argument("-j", "--json", action="store_true", help="as JSON (for scripts, the app and the web interface)")
    return p


def main(argv, out=print, read=None):
    args = parser().parse_args(list(argv))
    names = modes().NAMES
    run, target = args.run, args.mode
    try:
        if target is None and run in names:
            # One word that is a mode: the mode for the only sandbox (or this folder's) - unless a sandbox has that name.
            net = module("net")
            if run not in {str(net.label(key, record)) for key, record in net.running().items()}:
                run, target = None, run
        if target is None:
            if args.restart or args.dry_run or args.yes or args.drop_option:
                raise ValueError("name the mode to change to (open, lax, low, medium, high, paranoid)")
            found = show(run)
            if args.json:
                out(json.dumps(found, indent=2))
            else:
                for line in show_lines(found):
                    out(line)
            return 0
        if target not in names:
            raise ValueError(f"the security mode is one of {', '.join(names)}, not {printable(target)}")
        if args.drop_option and not args.restart:
            raise ValueError("--drop-option goes with --restart (it changes the start's saved options)")
        if (args.again or args.again_only or args.no_again or args.take_kept or args.no_take_kept) and \
                not args.restart:
            raise ValueError("--again, --again-only, --no-again, --take-kept and --no-take-kept answer the questions "
                             "of a restart: they go with --restart")
        said = []
        sessions = module("starts").module("sessions")
        change = switch(run, target, args.restart, args.yes, args.dry_run, args.drop_option,
                        out=said.append if args.json else out, read=read, again=sessions.again_choice(args),
                        take_kept=sessions.kept_choice(args))
        if args.json:
            out(json.dumps(public(change), indent=2))
        else:
            for line in text_lines(change, args.dry_run):
                out(line)
        return 1 if change["refused"] or change["restart_error"] else 0
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        text = getattr(exc, "strerror", None) or exc
        if args.json:
            # (with what a program needs to offer the way on: "code", "restart"/"resume" words, "fixes" - as every
            # live action's refusal, launcher.live_refusal; audit r2, C17)
            try:
                refusal = {**launcher().live_refusal(exc), "error": str(text)}
            except Exception:  # noqa: BLE001 - the refusal's words are what matters
                refusal = {"error": str(text)}
            out(json.dumps(refusal, indent=2))
        print(f"sandbox-ai mode: {text}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
