#!/usr/bin/env python3
"""sandbox-ai session parts NAME [--json]: what a running start's sandbox has now, part by part.

Each part is a start option as the start takes it (["--toolchain", "go"], ["--workspace", "/src/lib"]), with how the
sandbox got it: "start" (its start had it) or "added" (given while it runs: workspace add, toolchain attach, devices add,
mcp attach --live, agents add, browser start, service add, kits attach, net allow and the approvals, limits). What was
taken out again while it runs (mcp detach --live, browser stop, service remove, toolchain detach, workspace remove,
devices remove) is not listed. Beside them the session's saved options (what its next start takes) and, per option, its
verdict for a running sandbox (docs/design/runtime-components.md): "live" with the command that gives it now, or
"restart" with why only a new start gives it - `sandbox-ai resume NAME --restart OPTION...`.

The desktop app's Board compares its parts with this: in the sandbox now, only in the options (the Board's, the
session's: Add now), or waiting for a restart (one question names them all). The start's own options are what it
recorded at its start (run.json "start_options": its command line with its project file's; a run of an older sandbox-ai
recorded none: its session's saved options stand for them, said in "notes"). Values of --env and --mcp-env are never
recorded or shown (NAME and SERVER:NAME only).

Beside the options, what RUNS for it (components): the agent's container, the connection proxy, the VPN or Tor
container, the sandbox's browser, Cairn, ARTEX, the services, the MCP servers and helpers (sandboxes of their own), the
agents beside it (--with), the toolchains, kits, workspaces and devices it has, the LLM server it uses, its display -
each with its state, one short fact, the option that names it and how it got it. Read from the run's own record and,
with Podman, from the containers of its pod as Podman lists them now (by their names and labels): a container of its
pod that no option names is listed too, "expected": false (it should never happen - the case to look at).

--json: {"start", "run", "state", "agent", "backend", "started", "parts": [{"kind", "option", "how"}],
"removed": [option], "components": [{"kind", "name", "state", "fact", "detail", "option", "how", "container", "since",
"why", "expected"}], "options": [words], "verdicts": {option: {"verdict": "live"|"restart", "command" | "why"}},
"notes": [text]}. Exit status 0; 1: it does not run, or is no agent's start. Read only. Standard library only.
"""
import argparse
import contextlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent

# Every start option a running sandbox is asked for (the inventory's verdicts, docs/design/runtime-components.md):
# live - the command that gives it now; restart - in one clause, why only a new start gives it.
LIVE = {
    "--browser": "browser start", "--browser-control": "browser start", "--browser-profile": "browser start",
    "--browser-tor-security": "browser start --tor-security",
    "--service": "service add",
    "--mcp": "mcp attach --live", "--helper": "mcp attach --helper --live", "--ssh-key": "ssh-keys attach",
    "--mcp-limits": "mcp change", "--mcp-mount": "mcp change",
    "--with": "agents add",
    "--workspace": "workspace add", "--workspace-ro": "workspace add --ro",
    "--toolchain": "toolchain attach", "--toolchain-offline": "toolchain attach --offline",
    "--device": "devices add",
    "--kit": "kits attach",
    "--api-key": "secrets give --api-key",
    "--secret-env": "secrets give --env",
    "--git-token-env": "git-logins give", "--git-token-file": "git-logins give", "--git-token-secret": "git-logins give",
    "--allow-host": "net allow", "--allow-domain": "net allow", "--allow": "net allow", "--allow-tcp": "net allow",
    "--allow-udp": "net allow",
    "--allow-host-port": "net allow", "--dns": "net allow", "--nameserver": "net allow",
    "--memory": "limits", "--swap": "limits", "--cpus": "limits", "--pids": "limits",
    "--rules": "rules reload",
}
RESTART = {
    "--gui": "the agent's display is fixed at its start",
    "--gui-screen": "the agent's display is fixed at its start",
    "--gui-vnc": "the agent's display is fixed at its start",
    "--gui-wayland": "it opens your desktop's compositor to the sandbox (security)",
    "--audio": "sound needs another image",
    "--gpu": "a GPU's driver libraries are set when the container is made",
    "--vpn": "connections made before the tunnel would have left outside it (security)",
    "--vpn-check": "connections made before the tunnel would have left outside it (security)",
    "--vpn-bypass-host-ports": "it is a way past the tunnel (security)",
    "--vpn-bypass-tcp": "it is a way past the tunnel (security)",
    "--cairn": "Cairn's workers get their setup at their start",
    "--artex": "ARTEX's console is forwarded by the start's launcher",
    "--artex-data": "ARTEX's console is forwarded by the start's launcher",
    "--artex-port": "ARTEX's console is forwarded by the start's launcher",
    "--tmp-size": "a larger /tmp is not certain in every mount namespace the agent sees",
    "--nested-containers": "user namespaces and a seccomp filter are set before the agent (security)",
    "--identity": "commits before and after would carry different names",
    "--git-identity": "commits before and after would carry different names",
    "--env": "the agent's environment is fixed at its start",
    "--publish": "the proxy's registry logins are set at its start",
    "--no-inspect": "it takes a host out of the proxy's rules and checks (security)",
    "--no-proxy": "it takes every connection out of the proxy's rules and checks (security)",
    "--mount": "a folder at a path of your choice needs the agent's mounts at its start (workspace add: /workspaces)",
    "--mcp-service": "the link to a service is made when the run starts",
}
# What the sandbox's record says it has now, per option: a start's part that is not there any more was taken out.
RECORDED = ("--mcp", "--browser", "--service", "--toolchain", "--workspace", "--workspace-ro", "--device")
STARTED_WORKSPACES = "workspaces of the start"  # (record_now: the workspaces its start had, by their host path)
RUNNER = subprocess.run  # (the tests replace it: no Podman runs there)
PODMAN_SECONDS = 10  # how long Podman may take to list the pod's containers
SERVICE_LABEL = "sandbox-ai.service"  # (services.SERVICE_LABEL: a service's container, Cairn's, the browser's, ARTEX's)
HELPER_PREFIX = "helper-"  # (agent_sandbox.HELPER_PREFIX: the MCP server that is a helper)
_modules = {}


def keep():
    """keep.py (the running start, what it got during its run), loaded by path once."""
    if "keep" not in _modules:
        spec = importlib.util.spec_from_file_location("sandbox_keep_for_parts", HERE / "keep.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _modules["keep"] = loaded
    return _modules["keep"]


_state = None


def state_module():
    """service_state.py (the services' state as Podman has their containers), loaded once."""
    global _state
    if _state is None:
        spec = importlib.util.spec_from_file_location("sandbox_service_state_for_parts", HERE / "service_state.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _state = loaded
    return _state


def launcher():
    return keep().launcher()


def verdicts():
    return {**{option: {"verdict": "live", "command": command} for option, command in LIVE.items()},
            **{option: {"verdict": "restart", "why": why} for option, why in RESTART.items()}}


def pairs(options):
    """OPTIONS (launcher words) as [[option] or [option, value]]: --x=v and --x v alike; a --workspace list one pair
    per folder."""
    actions = launcher().option_actions()
    found, index = [], 0
    options = [str(word) for word in launcher().canonical_options(list(options))]
    while index < len(options):
        word = options[index]
        index += 1
        if not word.startswith("--"):
            continue
        name, separator, value = word.partition("=")
        action = actions.get(name)
        if action is None:
            continue
        if action.nargs == 0:
            found.append([name])
            continue
        if not separator:
            if index >= len(options):
                continue
            value = options[index]
            index += 1
        values = [part for part in value.split(",") if part] if name in ("--workspace", "--workspace-ro") else [value]
        found += [[name, part] for part in values]
    return found


def kind_of(option):
    return option[0].lstrip("-") if option else ""


def start_pairs(entry, record, notes):
    recorded = record.get("start_options")
    if isinstance(recorded, list) and all(isinstance(word, str) for word in recorded):
        return pairs(recorded)
    notes.append("its run recorded no start options (an older sandbox-ai started it): its session's saved options "
                 "stand for them")
    return pairs(keep().session_options(entry))


def record_now(record):
    """{option: set of values the sandbox has now} for the RECORDED options, from the run's own records; an option
    whose record cannot be read is left out (its start's value then stands)."""
    k, now = keep(), {}
    now["--mcp"] = {str(name) for name in record.get("mcp_servers") or [] if isinstance(name, str)}
    browser = record.get("browser") if isinstance(record.get("browser"), dict) else None
    now["--browser"] = {str(browser.get("kind") or browser.get("browser") or "")} if browser else set()
    now["--service"] = {str(item.get("name")) for item in record.get("services") or [] if isinstance(item, dict)}
    try:
        now["--toolchain"] = {entry["name"] for entry in k.module("toolchains").load(record)
                              if entry.get("state") == "attached"}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    try:
        rows = k.module("workspaces").listing(record)
        hosts = {str(row.get("host") or "").rstrip("/") for row in rows if row.get("state") in (None, "attached")}
        now["--workspace"] = now["--workspace-ro"] = hosts
        # (the start's own: its main workspace is on no command line - the folder it was started in)
        now[STARTED_WORKSPACES] = {str(row.get("host") or "").rstrip("/") for row in rows if row.get("source") == "start"}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    try:
        now["--device"] = {str(grant.get("value")) for grant in k.module("devices").load(record)
                           if grant.get("state") not in ("removed", "gone")}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return now


def same(option, value, values):
    if option in ("--workspace", "--workspace-ro"):
        return value.rstrip("/") in values or str(Path(value).expanduser().resolve()).rstrip("/") in values
    if option == "--service":
        return value.partition(":")[0] in values
    if option == "--toolchain":
        return value.partition("@")[0] in values or value in values
    if option == "--browser":
        return bool(values)
    return value in values


def parts(entry, record, removed=None):
    """(parts, notes) of the running start ENTRY (its run RECORD): see the module's text. REMOVED (a list): the start's
    options taken out again while it runs are added to it."""
    k, notes, found, seen = keep(), [], [], set()
    now = record_now(record)

    def add(option, how):
        key = tuple(option)
        if key in seen or not option:
            return
        seen.add(key)
        found.append({"kind": kind_of(option), "option": list(option), "how": how})
    for option in start_pairs(entry, record, notes):
        if len(option) == 2 and option[0] in now and not same(option[0], option[1], now[option[0]]):
            if removed is not None and option not in removed:
                removed.append(list(option))
            continue  # taken out again while it runs
        if option[0] in ("--browser-control", "--browser-profile", "--browser-tor-security") and \
                not now.get("--browser", True):
            continue
        add(option, "start")
    try:
        result = k.module("net").ask(record["directory"], {"op": "show"})
    except (ValueError, OSError, KeyError):
        result = None
        notes.append("its supervisor was not asked: what was allowed during the run is not listed")
    try:
        items, said = k.module("net").run_items(record, result)
    except ValueError as exc:
        items, said = [], [f"what the sandbox reported was refused ({exc})"]
    notes += [note for note in said if result is not None]
    try:
        items += k.extra_items(entry, record)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        notes.append(f"what was added during the run was not read in full ({exc})")
    for item in items:
        option = [str(word) for word in item.get("option") or []]
        if option[:1] == ["workspace"] and len(option) == 2:
            option = ["--workspace", option[1]]
        if not option or not option[0].startswith("--"):
            continue
        add(option, "added")
    for host in sorted(now.get("--workspace") or ()):  # (every workspace it has: always listed, as it got it)
        if not any(p["option"][0] in ("--workspace", "--workspace-ro") and len(p["option"]) == 2 and
                   same(p["option"][0], p["option"][1], {host}) for p in found):
            add(["--workspace", host], "start" if host in now.get(STARTED_WORKSPACES, ()) else "added")
    # A helper's server is its --helper (at the start, or added since: mcp_added), never a part of its own as well.
    helpers = {p["option"][1] for p in found if p["option"][0] == "--helper" and len(p["option"]) == 2}
    helper_servers = {str(item.get("name")) for item in record.get("mcp_added") or []
                      if isinstance(item, dict) and isinstance(item.get("helper"), str)}
    prefix = launcher().HELPER_PREFIX
    # An SSH key's server is its --ssh-key (at the start, or attached since), never a part of its own as well.
    ssh_servers = {f"ssh-{p['option'][1]}" for p in found if p["option"][0] == "--ssh-key" and len(p["option"]) == 2}
    for name in sorted(now.get("--mcp") or ()):
        if name in helper_servers or name in ssh_servers or any(
                re.fullmatch(rf"{re.escape(prefix + agent)}-[0-9a-f]{{8}}", name) for agent in helpers):
            continue
        add(["--mcp", name], "added")
    with contextlib.suppress(Exception):  # the secrets given as variables while it runs (their names, never a value)
        for item in k.module("secret_env_live").shown(record):
            if not item["revoked"]:
                secret = item.get("secret") or item["name"]
                add(["--secret-env", item["name"] if secret == item["name"] else f"{item['name']}={secret}"], "added")
    return found, notes


# -- what runs for it: components --

def pod_containers(record, notes):
    """[{"name", "state", "since", "service", "infra"}] of the containers of the run's pod as Podman lists them now;
    None when there is nothing to ask (no pod: Bubblewrap) or Podman did not answer (said in NOTES)."""
    pod = record.get("pod")
    if record.get("backend") != "podman" or not isinstance(pod, str) or not pod:
        return None
    url = record.get("podman_url") if isinstance(record.get("podman_url"), str) else None
    command = ["podman", *(["--remote", "--url", url] if url else []), "ps", "-a", "--filter", f"pod={pod}",
               "--format", "json"]
    try:
        done = RUNNER(command, capture_output=True, text=True, timeout=PODMAN_SECONDS, check=False)
        listed = json.loads(done.stdout or "[]") if done.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError, RecursionError) as exc:
        notes.append(f"Podman was not asked for the containers of its pod ({exc}): what runs is as its record says")
        return None
    if not isinstance(listed, list):
        notes.append("Podman did not list the containers of its pod: what runs is as its record says")
        return None
    found = []
    for row in listed:
        if not isinstance(row, dict):
            continue
        names = row.get("Names")
        name = names[0] if isinstance(names, list) and names else names if isinstance(names, str) else ""
        labels = row.get("Labels") if isinstance(row.get("Labels"), dict) else {}
        started = row.get("StartedAt")
        found.append({"name": str(name), "state": str(row.get("State") or "").lower(),
                      "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(started))
                      if isinstance(started, (int, float)) and not isinstance(started, bool) and started > 0 else None,
                      "service": labels.get(SERVICE_LABEL) if isinstance(labels.get(SERVICE_LABEL), str) else None,
                      "infra": bool(row.get("IsInfra"))})
    return found


def option_of(found, option, value=None):
    """The part of FOUND (session parts' "parts") that is OPTION (with VALUE), or None."""
    for part in found:
        words = part["option"]
        if words[:1] == [option] and (value is None or len(words) == 2 and (words[1] == value or
                                                                         same(option, words[1], {value}))):
            return part
    return None


def artex_console(record):
    """The run's ARTEX console.json (beside the run's directory: artex.console_dir) without its password, or {}."""
    try:
        directory = Path(record["directory"])
        found = json.loads((directory.with_name(directory.name + ".artex") / "console.json").read_text())
    except (OSError, ValueError, RecursionError, KeyError, TypeError):
        return {}
    return {key: found.get(key) for key in ("port", "state", "exit", "log")} if isinstance(found, dict) else {}


def components(entry, record, found, notes):
    """What runs for the start ENTRY (its run RECORD; FOUND: its parts), see the module's text."""
    state = "paused" if entry.get("state") == "paused" else "running"
    containers = pod_containers(record, notes)
    by_name = {c["name"]: c for c in containers or []}
    used, result = set(), []
    pod = record.get("pod") if isinstance(record.get("pod"), str) else ""
    started = record.get("started") if isinstance(record.get("started"), str) else None

    def add(kind, name, fact, option=None, container=None, detail=None):
        part = option if isinstance(option, dict) else None
        item = {"kind": kind, "name": str(name), "state": state, "fact": fact, "detail": detail or {},
                "option": part["option"] if part else None, "how": part["how"] if part else None,
                "container": container, "since": started if not part or part["how"] == "start" else None,
                "why": "", "expected": True}
        if container and containers is not None:
            seen = by_name.get(container)
            used.add(container)
            if seen is None:
                item.update(state="not running", why="its container is not there")
            else:
                item["since"] = seen["since"] or item["since"]
                if seen["state"] not in ("running", "paused"):
                    item.update(state="not running", why=f"its container is {seen['state'] or 'not running'}")
                elif seen["state"] == "paused":
                    item["state"] = "paused"
        result.append(item)
        return item
    agent = str(record.get("agent") or "")
    bubblewrap = record.get("backend") == "bubblewrap"
    add("agent", agent, "a process of its own (Bubblewrap): no container" if bubblewrap else "the agent's container",
        container=None if bubblewrap or not pod else f"{pod}-agent", detail={"backend": record.get("backend")})
    for name in (record.get("companions") or []):
        if isinstance(name, str) and name:
            add("companion", name, "another agent in the agent's container (--with)", option_of(found, "--with", name))
    if record.get("proxy"):
        add("proxy", "proxy", "in the sandbox's supervisor: every connection passes it")
    vpn = record.get("vpn_container")
    if isinstance(vpn, str) and vpn:
        tor = record.get("vpn_type") == "tor"
        profile = str(record.get("vpn_profile") or "")
        add("tor" if tor else "vpn", profile or ("Tor" if tor else "VPN"),
            "every connection leaves through Tor" if tor else "every connection leaves through the tunnel",
            option_of(found, "--vpn"), container=vpn, detail={"profile": profile, "type": record.get("vpn_type")})
    browser = record.get("browser") if isinstance(record.get("browser"), dict) else None
    if browser:
        kind, control = str(browser.get("kind") or "browser"), str(browser.get("control") or "")
        add("browser", kind, f"the sandbox's browser, {control or 'human'} controls it" if control else
            "the sandbox's browser", option_of(found, "--browser"), container=browser.get("container"),
            detail={"browser": kind, "control": control, "profile": browser.get("profile")})
    cairn = record.get("cairn") if isinstance(record.get("cairn"), dict) else None
    if cairn:
        address = str(cairn.get("board") or "http://127.0.0.1:8000")
        port = address.rsplit(":", 1)[-1].strip("/")
        add("cairn", "Cairn", f"its board at {address}: this sandbox's loopback", option_of(found, "--cairn"),
            container=cairn.get("container"), detail={"address": address, "port": port,
                                                     "workers": [str(w) for w in cairn.get("workers") or []]})
    artex = record.get("artex") if isinstance(record.get("artex"), dict) else None
    if artex:
        console = artex_console(record)
        port = str(console.get("port") or "")
        port = port if port.isdigit() else ""
        item = add("artex", "ARTEX", f"its console on this computer's 127.0.0.1:{port}" if port else
                   "its console, forwarded to this computer's 127.0.0.1 once it started", option_of(found, "--artex"),
                   container=artex.get("container"),
                   detail={**{k: artex.get(k) for k in ("console", "port") if k in artex},
                           **({"port": port} if port else {})})
        if console.get("state") == "ended":  # (artex.watch: it ended in the middle of the run)
            log = console.get("log")
            item.update(state="not running", why=f"ARTEX ended (exit {console.get('exit')})"
                        + (f"; its output: {log}" if isinstance(log, str) and log else "")
                        + "; restart the session for a new ARTEX")
    listed = [{"name": s["name"], "container": s.get("container")} for s in record.get("services") or []
              if isinstance(s, dict) and isinstance(s.get("name"), str)]
    with contextlib.suppress(Exception):  # (service_state: starting, ready, restarting, exited with its status)
        state_module().annotate([(listed, record)], run=RUNNER) if listed and containers is not None else None
    states = {item["name"]: item for item in listed}
    for service in record.get("services") or []:
        if isinstance(service, dict) and isinstance(service.get("name"), str):
            ports = [str(p) for p in service.get("ports") or []]
            seen = states.get(service["name"], {})
            caps = [c for c in service.get("caps") or [] if isinstance(c, str) and re.fullmatch(r"[A-Z_]{2,32}", c)]
            files = service.get("files") if isinstance(service.get("files"), str) else None
            item = add("service", service["name"], f"the image {service.get('image') or '?'}"
                       + (f", ports {', '.join(ports)}" if ports else "") + (f", capabilities {'+'.join(caps)}"
                                                                           if caps else ""),
                       option_of(found, "--service", service["name"]), container=service.get("container"),
                       detail={"image": service.get("image"), "ports": ports, "caps": caps, "files": files,
                               "service_state": seen.get("state"), "exit": seen.get("exit")})
            if seen.get("state") == "exited":  # (its exit status and last words: the start's problem, with Restart)
                item.update(state="not running", why=f"it ended (exit {seen.get('exit')})"
                            + (f": {seen['last']}" if seen.get("last") else ""))
    for name in dict.fromkeys(n for n in record.get("mcp_servers") or [] if isinstance(n, str) and n):
        helper = name.startswith(HELPER_PREFIX)
        agent_name = name[len(HELPER_PREFIX):].rsplit("-", 1)[0] if helper else ""
        ssh = option_of(found, "--ssh-key", name[len("ssh-"):]) if name.startswith("ssh-") else None
        add("helper" if helper else "mcp", agent_name or name, "another agent in a sandbox of its own, which it asks"
            if helper else "an SSH key's MCP server: the agent has its tools, never the key" if ssh else
            "an MCP server in a sandbox of its own", option_of(found, "--helper", agent_name)
            if helper else ssh or option_of(found, "--mcp", name), detail={"server": name})
    shown = {"--toolchain": ("toolchain", "mounted into the sandbox"), "--kit": ("kit", "its files in the agent's HOME"),
             "--workspace": ("workspace", "a folder of the host, mounted"),
             "--workspace-ro": ("workspace", "a folder of the host, mounted read-only"),
             "--device": ("device", "a device of the host, passed in")}
    for part in found:
        words = part["option"]
        if words[0] in shown and len(words) == 2:
            kind, fact = shown[words[0]]
            add(kind, words[1], fact, part)
    llm = record.get("llm")
    if isinstance(llm, str) and llm:
        add("llm", llm, "the LLM server it uses, reached through the proxy", option_of(found, "--llm"))
    gui = option_of(found, "--gui")
    if gui is not None:
        add("gui", "display", "a display in the agent's container" + (", seen through VNC" if option_of(
            found, "--gui-vnc") else ""), gui)
    # What an option names that has a container of its own, and nothing of it runs: said, with why.
    kinds = {item["kind"] for item in result}
    for option, kind, name in (("--cairn", "cairn", "Cairn"), ("--artex", "artex", "ARTEX"),
                               ("--browser", "browser", "browser"), ("--vpn", "vpn", "VPN")):
        part = option_of(found, option)
        if part is not None and kind not in kinds and not (kind == "vpn" and "tor" in kinds):
            item = add(kind, part["option"][1] if len(part["option"]) == 2 and kind in ("browser", "vpn") else name,
                       "named by its options", part)
            item.update(state="not running", why="its run records none: it did not come up")
    named = {item["name"] for item in result if item["kind"] == "service"}
    for part in found:
        if part["option"][0] == "--service" and len(part["option"]) == 2 and \
                part["option"][1].partition(":")[0] not in named:
            item = add("service", part["option"][1].partition(":")[0], "named by its options", part)
            item.update(state="not running", why="its run records none: it did not come up")
    for item in result:  # what runs in a container of its own and no option names: said
        if item["container"] and item["option"] is None and item["kind"] in ("browser", "cairn", "artex", "service",
                                                                           "vpn", "tor"):
            item["expected"] = False
            item["why"] = item["why"] or "no option of its start names it, and none was added"
    for container in containers or []:
        if container["infra"] or container["name"] in used:
            continue
        service = container["service"]
        item = {"kind": "container", "name": container["name"], "state": "running" if container["state"] ==
                "running" else container["state"] or "not running", "fact": f"a container of its pod (service {service})"
                if service else "a container of its pod", "detail": {"service": service}, "option": None, "how": None,
                "container": container["name"], "since": container["since"], "why": "no option of its start names it, "
                "and none was added", "expected": False}
        result.append(item)
    return result


def read(name, resolved=None):
    """The parts of the running start NAME; RESOLVED: its (entry, record) when the caller has them (read_all)."""
    k = keep()
    entry, record = resolved or k.target(name)
    removed = []
    found, notes = parts(entry, record, removed)
    printable = launcher().printable
    running = components(entry, record, found, notes)
    return {"start": printable(entry["name"]), "run": record.get("run"), "state": entry.get("state"),
            "agent": record.get("agent"), "backend": record.get("backend"),
            "started": record.get("started") if isinstance(record.get("started"), str) else None, "parts": found,
            "removed": removed, "components": running,
            "options": [word for pair in pairs(k.session_options(entry)) for word in pair],
            "verdicts": verdicts(), "notes": notes}


def read_all():
    """[read() of each running or paused start (a session or a run, not an MCP server)], all in this one process: the
    listing and the runs are read once. One that cannot be read: {"start": NAME, "error": TEXT} in its place."""
    k = keep()
    starts, found = k.module("starts"), []
    records = k.module("net").running()
    printable = launcher().printable
    for entry in starts.entries():
        record = records.get(entry.get("run") or "")
        if entry.get("kind") not in ("session", "run") or entry.get("state") not in ("running", "paused") \
                or record is None:
            continue
        try:
            found.append(read(entry["name"], (entry, record)))
        except Exception as exc:  # noqa: BLE001 - one start's trouble is not the others'
            found.append({"start": printable(str(entry.get("name"))), "error": printable(str(exc))[:500]})
    return found


def lines(data):
    printable = launcher().printable
    out = [f"{printable(data['start'])} has now:"]
    for part in data["parts"]:
        option = part["option"]
        verdict = data["verdicts"].get(option[0], {})
        out.append(f"  {printable(' '.join(option))}  ({part['how']}"
                   + (f"; a restart: {verdict['why']}" if verdict.get("verdict") == "restart" else "") + ")")
    if not data["parts"]:
        out.append("  nothing beyond its sandbox")
    if data.get("components"):
        out.append("Runs for it now:")
    for item in data.get("components") or []:
        named = " ".join(item["option"]) if item.get("option") else "no option names it"
        out.append(f"  {'! ' if not item['expected'] else ''}{item['kind']} {printable(item['name'])}: "
                   f"{item['state']}" + (f" ({printable(item['why'])})" if item.get("why") else "")
                   + f" - {printable(item['fact'])}  [{printable(named)}" + (f", {item['how']}" if item.get("how")
                                                                            else "") + "]")
    out += [f"note: {printable(note)}" for note in data["notes"]]
    return out


def add_parser(commands):
    sub = commands.add_parser("parts", help="What a running start's sandbox has now, part by part")
    sub.add_argument("name", nargs="?")
    sub.add_argument("--all", action="store_true",
                     help="every running or paused start's parts in one go, as JSON {\"starts\": [...]} (a start "
                          "that cannot be read: {\"start\", \"error\"}); one process instead of one per start")
    sub.add_argument("--json", action="store_true", help="as JSON (for scripts and the desktop app)")
    return sub


def run(a, out=print):
    if getattr(a, "all", False):
        if a.name or not a.json:
            raise ValueError("--all goes with --json and without a NAME")
        out(json.dumps({"starts": read_all()}, indent=2))
        return 0
    if not a.name:
        raise ValueError("a start's name, or --all --json")
    data = read(a.name)
    if a.json:
        out(json.dumps(data, indent=2))
    else:
        for line in lines(data):
            out(line)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="sandbox-ai session parts")
    parser.add_argument("name", nargs="?", help="the running start (its name or run id)")
    parser.add_argument("--all", action="store_true", help="every running start's parts (with --json)")
    parser.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    try:
        sys.exit(run(parser.parse_args(sys.argv[1:])))
    except ValueError as exc:
        print(f"sandbox-ai session parts: {exc}", file=sys.stderr)
        sys.exit(1)
