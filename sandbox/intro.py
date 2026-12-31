#!/usr/bin/env python3
"""The agent's intro: what its sandbox has, in one short file the agent is told to read.

A start writes /sandbox/session/INTRO.md (the run's session directory, read-only in the sandbox): each folder,
toolchain, MCP server, service and device of the run, where it is in the sandbox and how to use it. Every harness
gets one line that names the file where it reads its instructions from its start (agent_sandbox.start_note,
NOTE_PLACES) - never a file of your repository. On by default; --no-intro, "agent_intro": false in your defaults
or SANDBOX_AI_INTRO=0 in the environment start without both (--intro turns it on for one start).

The file is rewritten when something is attached or removed while the sandbox runs (`sandbox-ai toolchain
attach|detach`, `mcp attach|detach --live`, `devices add|remove`, `workspace add|remove`): refresh(record) reads what
the start had (intro.json in the run's directory, on the host only) and what the run's own registries hold now.

It names nothing the agent does not see anyway: paths of the sandbox (never a host path), names, commands, host names
of registries. No secret, no variable's value, no token.

Standard library only.
"""
import contextlib
import importlib.util
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent


def launch_log():
    """launchlog.py, the one copy of this process (launcher.log; its note() for what worked)."""
    import sys
    loaded = sys.modules.get("sandbox_ai_launchlog")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_launchlog", HERE / "launchlog.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        loaded = sys.modules.setdefault("sandbox_ai_launchlog", module)
    return loaded


FILE = "INTRO.md"                      # in the run's session directory
PATH = "/sandbox/session/" + FILE      # where the agent reads it
NOTE_FILE = "agent-note.md"            # what a harness that takes a file reads at its start (the notes joined)
NOTE_PATH = "/sandbox/session/" + NOTE_FILE
STATE = "intro.json"                   # in the run's directory (the host's): what the file was made from
DEFAULTS_KEY = "agent_intro"           # your defaults: false starts without the intro (--intro turns it on again)
# The line every harness reads at its start (short: it is part of every conversation).
LINE = ("sandbox-ai: what this sandbox gives you - folders, toolchains, MCP servers, services, devices - is listed in "
        f"{PATH}, each with where it is and how to use it. Read it before you start; it is rewritten when something "
        "is added or removed while you run.")
KINDS = {"project": "the project (you start here)", "workspace": "a further project folder",
         "mount": "an extra folder or file", "added": "added while you run"}
MODES = {"ro": "read-only", "rw": "read-write"}


def module(name):
    spec = importlib.util.spec_from_file_location(f"sandbox_{name}_for_intro", HERE / f"{name}.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def server_folders_text(item):
    """" - its `/work` is your `/work`; ..." of a server ITEM's folders (server_folders), "" without any."""
    said = []
    for folder in item.get("folders") or []:
        if not isinstance(folder, dict):
            continue
        target = plain(folder.get("target"))
        if folder.get("kind") == "exchange":
            said.append(f"its `{target}` is your exchange folder `{plain(folder.get('yours'))}`: copy there what it "
                        "shall work on, what it writes appears there (it sees nothing else of the project or the disk)")
        elif folder.get("kind") == "empty":
            said.append(f"its `{target}` is an empty folder only the server sees (nothing of it in your sandbox, "
                        "nothing of yours in it)")
        elif folder.get("yours"):
            said.append(f"its `{target}` is your `{plain(folder['yours'])}`")
        else:
            said.append(f"its `{target}` is a folder of the host that you do not see (not your `{target}`): put "
                        "a file there through the human, or ask for the server's folder to be your workspace "
                        f"(sandbox-ai mcp set {plain(item.get('name'))} --mount {target}=default)")
    if item.get("ssh"):  # an SSH key's server (sandbox-ai ssh-keys): what it is, said before anything else of it
        said.insert(0, "an SSH key you never see: its tools ssh_targets, ssh_exec, ssh_list, ssh_upload and ssh_download "
                       "work on the key's targets only (start with ssh_targets), what only reads runs at once and "
                       "the rest is asked of the human; a refused call is recorded, and three of them within ten "
                       "minutes pause the tools - do not try variants")
    return (" - " + "; ".join(said)) if said else ""


def plain(value, limit=200):
    """VALUE as one line of the file: printable characters only, no Markdown that would start a block."""
    text = "".join(char if char.isprintable() else "?" for char in str(value))[:limit]
    return text.replace("`", "'")


def registries(entry, plan=None, opened=None):
    """(opened, closed) of the registries the toolchain manifest ENTRY names: its hosts and the launcher's presets
    (shown as "the preset NAME"). PLAN (a start's toolchains.start_plan) or OPENED (a run's registry: what an attach
    opened) says which are open."""
    wanted = [*(entry.get("hosts") or []), *(f"--allow-{preset}" for preset in entry.get("allow") or [])]
    if plan is not None:
        open_now = {*plan.get("hosts", []), *(f"--allow-{preset}" for preset in plan.get("presets", []))}
    else:
        open_now = set(opened or [])
    return [item for item in wanted if item in open_now], [item for item in wanted if item not in open_now]


def toolchain_item(entry, opened, closed, why=None):
    return {"name": entry["name"], "version": entry.get("version"), "sandbox": f"/opt/toolchains/{entry['name']}",
            "commands": sorted(entry.get("commands") or {}), "opened": list(opened), "closed": list(closed),
            "why_closed": why if closed else None}


def server_folders(a, name, launcher, mcp=None):
    """[{"target", "yours"}] of the folders MCP server NAME's sandbox mounts for the start A: TARGET where the server
    sees it, YOURS where the agent sees the same folder (its /work for the start's first workspace, a further
    workspace's or --mount's path), None for a folder of the host the agent does not see. No host path. The user,
    2026-11-29: radare2 opened none of the agent's /work/... paths - its /work was another folder."""
    mcp = mcp or module("mcp")
    definition = mcp.definitions().get(name)
    if not isinstance(definition, dict) or not definition.get("mounts"):
        return []
    given = {}
    with contextlib.suppress(ValueError, OSError):
        given = dict(mcp.start_mounts(a).get(name) or {})  # (--mcp-mount, `*` expanded: TARGET=default taken back)
    try:
        chosen = mcp.start_folders(a, name, definition, given or None) or {}
    except ValueError:  # (a start with no id or workspace of its own to bind a folder of the session to: said where it starts)
        chosen = {}
    seen = {os.path.realpath(os.path.expanduser(host)): dest for host, dest in launcher.workspace_targets(a)}
    for value in getattr(a, "mount", None) or []:
        with contextlib.suppress(ValueError):
            source, dest, _mode = launcher.parse_mount(value)
            seen.setdefault(os.path.realpath(os.path.expanduser(source)), dest)
    found = []
    for mount in definition["mounts"]:
        if not isinstance(mount, dict) or not isinstance(mount.get("target"), str):
            continue
        host = (chosen.get(mount["target"]) or {}).get("host") or mount.get("host")
        kind = (chosen.get(mount["target"]) or {}).get("folder")
        if kind == "exchange":  # (the session's exchange folder: /mcp/NAME in the agent's sandbox)
            found.append({"target": mount["target"], "yours": f"/mcp/{mcp.server_of(name)}", "kind": kind})
            continue
        yours = seen.get(os.path.realpath(os.path.expanduser(host))) if isinstance(host, str) and \
            os.path.isabs(os.path.expanduser(host)) else None
        found.append({"target": mount["target"], "yours": yours, **({"kind": kind} if kind else {})})
    return found


def server_needs_of(a, name, mcp):
    """What MCP server NAME is made for and is not given at the start A (mcp.server_needs: "a device", "Tor"), or None:
    its definition, the start's --mcp-env and the VPN it runs behind (its own, else the start's)."""
    definition = mcp.definitions(getattr(a, "project_document", None)).get(name)
    if not isinstance(definition, dict) or not hasattr(mcp, "server_needs"):
        return None
    profile = definition.get("vpn") or getattr(a, "vpn", None)
    return mcp.server_needs(definition, behind=mcp.vpn_type(profile) if profile else None,
                            given=mcp.start_env(a).get(name, {}))


def resources(a, launcher):
    """What the start A gives its agent, as the file lists it (LAUNCHER: agent_sandbox). Sandbox paths only."""
    # (each folder's own mode - --workspace-ro, a strict mode's other folders, --workspace-read-only DIR: r8, live)
    folders = [{"sandbox": dest, "mode": launcher.workspace_mode(a, index),
                "kind": "project" if index == 0 else "workspace"}
               for index, (_host, dest) in enumerate(launcher.workspace_targets(a))]
    for value in getattr(a, "mount", None) or []:
        with contextlib.suppress(ValueError):
            _source, dest, mount_mode = launcher.parse_mount(value)
            folders.append({"sandbox": dest, "mode": mount_mode, "kind": "mount"})
    plan = getattr(a, "toolchain_plan", None)
    toolchains = []
    if plan:
        if launcher.strict_mode(a):
            why = f"the security mode {getattr(a, 'mode', None)}"
        elif getattr(a, "offline", False):
            why = "the sandbox is offline"
        elif getattr(a, "toolchain_offline", False):
            why = "started with --toolchain-offline"
        else:
            why = "the administrator's policy"
        for entry in plan["entries"]:
            opened, closed = registries(entry, plan=plan)
            toolchains.append(toolchain_item(entry, opened, closed, why))
    servers = [] if getattr(a, "mcp_socket_dir", None) else list(dict.fromkeys(getattr(a, "mcp", None) or []))
    items = []
    loaded = None
    for name in servers:
        mounted = []
        with contextlib.suppress(Exception):  # (only a hint: a definition that cannot be read lists the name alone)
            # (the launcher's own copy of mcp.py when it has one: a copy of our own would load agent_sandbox.py a second
            # time to read a server's definition - about 40 ms of a start with an MCP server)
            loaded = loaded or (getattr(launcher, "load_mcp_module", None) or (lambda: module("mcp")))()
            mounted = server_folders(a, name, launcher, loaded)
        needs = None
        with contextlib.suppress(Exception):  # (what it is made for and is not given: a device, Tor - a word)
            needs = server_needs_of(a, name, loaded)
        items.append({"name": name, **({"folders": mounted} if mounted else {}), **({"needs": needs} if needs else {}),
                      **({"ssh": True} if name in (getattr(a, "ssh_key_servers", None) or {}).values() else {})})
    named = {}
    with contextlib.suppress(Exception):  # a ready service's variables (--service postgres: DATABASE_URL ...)
        named = {} if not getattr(a, "services", None) else {id(item): list(own) for item, own in launcher.load_services_module().ready_module().named(a, False)}
    services = [{"name": service["name"], "reachable_at": [f"localhost:{port}" for port in service.get("ports") or []],
                 # (a workbench: --service bench, sandbox-ai's own image - what it is for, said in its line)
                 **({"bench": True} if (service.get("record") or {}).get("builtin") == "bench" else {}),
                 **({"variables": named[id(service)]} if named.get(id(service)) else {})}
                for service in getattr(a, "services", None) or []]
    try:
        devices = [{"path": path, "kind": kind} for path, kind in launcher.devices(a)]
    except (OSError, ValueError):
        devices = []
    found = {"version": 1, "agent": a.agent, "folders": folders, "toolchains": toolchains,
             "mcp": items, "services": services, "devices": devices,
             "gpu": getattr(a, "gpu", None) or None, "offline": bool(getattr(a, "offline", False))}
    with contextlib.suppress(Exception):  # DNS blocklists the human ticked hold in this run
        if launcher.dns_lists_plan(a)["settings"]:
            found["dns_lists"] = True
    with contextlib.suppress(Exception):  # the security mode open: where this host's loopback is
        if launcher.host_loopback(a):
            found["host_loopback"] = launcher.host_loopback(a)["address"]
    container = getattr(a, "browser_container", None)
    if container:
        found["browser"] = browser_item({"kind": container.get("kind"), "control": container.get("control")})
    return found


def browser_item(record):
    """The sandbox's browser as the file names it (run.json "browser": a start's, or `sandbox-ai browser start`'s),
    or None."""
    if not isinstance(record, dict) or record.get("kind") not in ("chromium", "firefox", "torbrowser"):
        return None
    control = record.get("control") if record.get("control") in ("human", "agent", "both") else "human"
    drives, bidi = control in ("agent", "both"), record["kind"] in ("firefox", "torbrowser")
    # (Firefox and Tor Browser: WebDriver BiDi and the MCP server sandbox-browser - browser.BIDI_URL, MCP_SERVER)
    return {"kind": record["kind"], "control": control,
            "cdp": "http://127.0.0.1:9222" if drives and not bidi else None,
            "bidi": "ws://127.0.0.1:9222/session" if drives and bidi else None,
            "mcp": "sandbox-browser" if drives and bidi else None}


def shown_registry(value):
    return f"the preset {value[len('--allow-'):]}" if value.startswith("--allow-") else value


def text(state):
    """INTRO.md for STATE (resources(), or what refresh() made of it)."""
    lines = ["# What this sandbox gives you (sandbox-ai)", "",
             "Written by sandbox-ai, read-only. Rewritten when something is added or removed while you run: read it "
             "again when a folder, command or tool you expect is missing.", ""]
    folders = state.get("folders") or []
    if folders:
        lines += ["## Folders", ""]
        for item in folders:
            lines.append(f"- `{plain(item['sandbox'])}` - {KINDS.get(item.get('kind'), 'a folder')}, "
                         f"{MODES.get(item.get('mode'), 'read-write')}")
        lines.append("")
    toolchains = state.get("toolchains") or []
    if toolchains:
        lines += ["## Toolchains", "",
                  "Compilers and SDKs mounted read-only below `/opt/toolchains`; their commands are on your PATH. A "
                  "shell opened before one was added reads them with `. /opt/toolchains/env.sh`.", ""]
        for item in toolchains:
            line = f"- {plain(item['name'])} {plain(item.get('version') or '')}".rstrip() + \
                f" at `{plain(item['sandbox'])}`: {', '.join(plain(c) for c in item['commands']) or 'no commands'}."
            if item.get("opened"):
                line += f" Registries open: {', '.join(shown_registry(plain(v)) for v in item['opened'])}."
            if item.get("closed"):
                line += (f" Registries closed ({plain(item.get('why_closed') or 'not opened')}): "
                         f"{', '.join(shown_registry(plain(v)) for v in item['closed'])} - a download from there is "
                         "asked about or refused; work with what is here.")
            lines.append(line)
        lines.append("")
    servers = state.get("mcp") or []
    if servers:
        lines += ["## MCP servers", "",
                  "Each is in your MCP configuration under its name: call its tools as any MCP tool. One added while "
                  "you run is listed once your MCP configuration is read again (a restart of you, done by the human, "
                  "where your harness needs one).", ""]
        if any(item.get("folders") for item in servers):
            lines += ["A server works in its own sandbox: a path you pass to a server's tool is read in the server's "
                      "own container, where only the folders named below are - give it the path the server sees.",
                      ""]
        lines += [f"- {plain(item['name'])}" + (f" (needs {plain(item['needs'])})" if item.get("needs") else "")
                  + server_folders_text(item) for item in servers] + [""]
    services = state.get("services") or []
    if services:
        lines += ["## Services", "",
                  "Containers that run beside you and share your network: reach each at its address. "
                  "`$SANDBOX_AI_SERVICES` lists those of your start (one added while you run is only here).", ""]
        for item in services:
            where = ", ".join(plain(address) for address in item.get("reachable_at") or []) or "no port"
            told = [plain(name) for name in item.get("variables") or [] if isinstance(name, str)]
            lines.append(module("bench").intro_text(plain(item["name"]), where) if item.get("bench") is True else
                         f"- {plain(item['name'])}: {where}" + (
                             f" - connect with {', '.join(f'`${name}`' for name in told)} (your environment has a "
                             "start's; every one is in `/sandbox/session/services.env`)" if told else ""))
        lines.append("")
    devices = state.get("devices") or []
    if devices or state.get("gpu"):
        lines += ["## Devices", "", "Devices of the host handed to you; open them as on any Linux machine.", ""]
        lines += [f"- `{plain(item['path'])}`" + (f" ({plain(item['kind'])})" if item.get("kind") not in (None, "node")
                                                 else "") for item in devices]
        if state.get("gpu"):
            lines.append(f"- GPU: {plain(state['gpu'])}")
        lines.append("")
    item = state.get("browser")
    if isinstance(item, dict):
        name = {"chromium": "Chromium", "firefox": "Firefox ESR", "torbrowser": "Tor Browser"}.get(item.get("kind"),
                                                                                                  "a browser")
        lines += ["## Browser", ""]
        if item.get("bidi"):  # Firefox, Tor Browser: WebDriver BiDi (browser_mcp.py)
            lines.append(f"- {name} runs beside you, on your network. Drive it with the tools of the MCP server "
                         f"`{plain(item.get('mcp') or 'sandbox-browser')}` (browser_navigate, browser_snapshot, "
                         "browser_click, browser_type, browser_take_screenshot, browser_evaluate, browser_tabs ...), "
                         "or "
                         f"through its WebDriver BiDi at `{plain(item['bidi'])}` (one session at a time: the MCP "
                         "server holds it while it runs). From a shell, or when your MCP configuration does not name "
                         "it (it was added while you run): `python3 /sandbox/session/browser_mcp.py --call "
                         "browser_navigate '{\"url\": \"https://example.org\"}'` (each call a session of its own, "
                         "its refs with it). Launch no browser of your own.")
            if item.get("kind") == "torbrowser":
                lines.append("- Tor Browser's connections go to Tor past the connection proxy: what you send there "
                             "is not inspected or logged, by design - use it only for what the task needs. Leave its "
                             "settings as they are (its security level above all); sites can tell it is driven.")
        elif item.get("kind") == "torbrowser":  # (yours never: its SocksPort and its group are out of your reach)
            lines.append("- Tor Browser runs beside you for the human only, on a SocksPort of its own that you cannot "
                         "reach: do not try; its traffic is not inspected or logged, by design.")
        else:
            lines.append(f"- {name} runs beside you, on your network. Drive it through its DevTools at "
                         f"`{plain(item['cdp'])}` (Chrome DevTools Protocol: Playwright's connect_over_cdp, "
                         "Puppeteer's connect)." if item.get("cdp") else
                         f"- {name} runs beside you for the human only: you cannot reach it.")
        lines.append("")
    variables = [name for name in state.get("variables") or [] if isinstance(name, str)]
    if variables:  # (sandbox-ai secrets give RUN NAME --env: the names only, never a value)
        lines += ["## Variables given while you run", "",
                  "Secrets the human gave you as variables after you started. Your own environment does not have "
                  "them: new shells do (every `bash -c`, a login shell); in a shell opened before run "
                  "`. /opt/toolchains/env.sh` first.", ""]
        lines += [f"- `{plain(name)}`" for name in variables]
        lines.append("")
    lines += ["## Network", "",
              "No network at all (offline)." if state.get("offline") else
              "Only what sandbox-ai allows is reachable; anything else is asked about or refused. A connection to "
              "something not allowed stays \"connecting\" - it is never established - while the human is asked; "
              "\"connection refused\" or a timeout is the sandbox's rule, not an error of yours: say what you need "
              "instead of working around it. A lookup of a name that is not allowed fails at once, as if the name did not exist, and the human "
              "is asked in the background: once they allow it, the same lookup works - retry it every few seconds "
              "for a minute or two before you report that it failed. Allowing a name opens HTTPS (port 443) only; "
              "another port is asked about on its own. More: the sandbox-ai skill.", ""]
    if state.get("host_loopback") and not state.get("offline"):  # (the security mode open: everything allowed)
        lines[-1:] = [f"The security mode is open (everything allowed): every destination, nothing asked; the host's "
                      f"loopback (its 127.0.0.1, every port) is at `{plain(state['host_loopback'])}` "
                      "($SANDBOX_AI_HOST_LOOPBACK); the local network, link-local addresses and cloud metadata services "
                      "are reachable too. Everything is logged.", ""]
    if state.get("dns_lists") and not state.get("offline"):
        lines[-1:] = ["A refusal \"on the DNS blocklist NAME\" means a list the human ticked holds that name: ask the "
                      "human; do not work around it.", ""]
    return "\n".join(lines)


def write_private(path, content, mode):
    """CONTENT as PATH, replaced at once (a reader sees the old file or the new one, never half of it)."""
    path = Path(path)
    temporary = path.with_name(f".{path.name}.new")
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, mode),
              "w", encoding="utf-8") as stream:
        stream.write(content)
    os.chmod(temporary, mode)
    os.replace(temporary, path)


def write_state(directory, state):
    """What the file was made from, in the run's DIRECTORY (the host's, only yours): refresh() starts from it."""
    write_private(Path(directory) / STATE, json.dumps(state), 0o600)


def load_state(directory):
    try:
        data = json.loads((Path(directory) / STATE).read_text())
    except (OSError, ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get("folders"), list) else None


def current(record, state, loaders=None):
    """STATE (the start's) with what the run's registries hold now: the folders, toolchains and devices added while
    it runs, and the MCP servers of run.json (LOADERS: {"workspaces", "toolchains", "devices"} for tests)."""
    loaders = loaders or {}
    now = dict(state)
    directory = Path(record["directory"])
    with contextlib.suppress(Exception):  # the folders added while it runs (workspaces.json)
        rows = (loaders.get("workspaces") or module("workspaces").present_workspaces)(record)
        start = [item for item in state.get("folders") or [] if item.get("kind") != "added"]
        taken = {item["sandbox"] for item in start}
        now["folders"] = start + [{"sandbox": row["sandbox"], "mode": row.get("mode") or "rw", "kind": "added"}
                                  for row in rows if isinstance(row.get("sandbox"), str)
                                  and row.get("state", "attached") == "attached" and row["sandbox"] not in taken]
    with contextlib.suppress(Exception):  # the toolchains attached while it runs (toolchains.json)
        entries = (loaders.get("toolchains") or module("toolchains").load)(record)
        attached = [entry for entry in entries if entry.get("state") == "attached"]
        names = {entry["name"] for entry in attached}
        start = [item for item in state.get("toolchains") or [] if not item.get("added")
                 and (not entries or item["name"] in names)]
        taken = {item["name"] for item in start}
        added = []
        for entry in attached:
            if entry["name"] in taken or entry.get("source") != "added":
                continue
            opened, closed = registries(entry.get("manifest") or {}, opened=entry.get("opened") or [])
            added.append({**toolchain_item({**(entry.get("manifest") or {}), "name": entry["name"],
                                            "version": entry.get("version")}, opened, closed,
                                           "not opened when it was attached"), "added": True})
        now["toolchains"] = start + added
    with contextlib.suppress(Exception):  # the devices attached now (devices.json: the start's and those added)
        if (directory / "devices.json").exists() or loaders.get("devices"):
            grants = (loaders.get("devices") or module("devices").load)(record)
            paths = list(dict.fromkeys(path for grant in grants if grant.get("state") == "attached"
                                       for path in (grant.get("nodes") or {})))
            kinds = {item["path"]: item.get("kind") for item in state.get("devices") or []}
            now["devices"] = [{"path": path, "kind": kinds.get(path)} for path in paths]
    with contextlib.suppress(Exception):  # the MCP servers it reaches now (run.json: the start's and those attached)
        run = json.loads((directory / "run.json").read_text())
        if isinstance(run.get("mcp_servers"), list):
            # (a server of the start keeps its folders: only a server attached while it runs has none to say)
            known = {item.get("name"): item for item in state.get("mcp") or [] if isinstance(item, dict)}
            ssh = {item.get("name") for item in run.get("mcp_added") or []
                   if isinstance(item, dict) and isinstance(item.get("ssh_key"), str)}
            now["mcp"] = [{"name": name, **({"folders": known[name]["folders"]} if known.get(name, {}).get("folders")
                                            else {}),
                           **({"needs": known[name]["needs"]} if known.get(name, {}).get("needs") else {}), **({"ssh": True} if known.get(name, {}).get("ssh") or name in ssh
                                                         else {})} for name in run["mcp_servers"] if isinstance(name, str)]
        if "browser" in run:  # the browser it has now (a start's, or one added or stopped while it runs)
            now["browser"] = browser_item(run.get("browser"))
        if any(isinstance(item, dict) and item.get("live") for item in run.get("services") or []):
            # the services it has now: the start's and those added while it runs (sandbox-ai service add)
            now["services"] = [{"name": str(item.get("name")), "reachable_at": [
                f"localhost:{port}" for port in item.get("ports") or [] if isinstance(port, int)],
                **({"bench": True} if item.get("bench") is True else {}),
                **({"variables": [v for v in item["variables"] if isinstance(v, str)]}
                   if isinstance(item.get("variables"), list) else {})}
                for item in run["services"] if isinstance(item, dict) and isinstance(item.get("name"), str)]
    with contextlib.suppress(Exception):  # the variables given while it runs (secret_env_live: their names only)
        now["variables"] = [item["name"] for item in (loaders.get("variables") or
                                                       module("secret_env_live").shown)(record) if not item["revoked"]]
    return now


def refresh(record, loaders=None):
    """The intro of the running sandbox RECORD written again from what it has now. True when the file changed; False
    when the run has none (--no-intro, an older sandbox-ai) or nothing changed. Never raises: an attach that worked is
    never failed by its note."""
    try:
        state = load_state(record["directory"])
        session = record.get("session_dir")
        if state is None or not isinstance(session, str) or not Path(session).is_dir():
            return False
        target = Path(session) / FILE
        content = text(current(record, state, loaders))
        try:
            if target.read_text(encoding="utf-8") == content:
                return False
        except (OSError, UnicodeDecodeError):
            pass
        write_private(target, content, 0o644)
        return True
    except Exception:  # noqa: BLE001 - see above
        return False


def refreshed(record, out=print):
    """refresh(RECORD), said in one line when the file changed (the live commands' last step) - a where-to-look note
    of what worked: always in launcher.log, said by OUT only in debug mode (launchlog.note)."""
    if refresh(record):
        launch_log().note(f"  the agent's intro lists what the sandbox has now: {PATH}", out)
        return True
    return False


def plan(a, launcher, place=None):
    """The dry run's account: whether the agent is told, the file, its text and where the agent reads the line."""
    return {"file": PATH, "line": LINE, "agent_reads_it": place, "text": text(resources(a, launcher))}
