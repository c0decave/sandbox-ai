#!/usr/bin/env python3
"""Local MCP servers, each in its own sandbox, shared by agent sandboxes.

A server sandbox is a normal launcher run with no credentials and, unless its
definition allows more, no network. Inside Firejail it listens on a Unix
socket and starts one instance of the stdio MCP server per connection. Agent
sandboxes mount the socket directory read-only and reach it through a stdio
bridge, so no port or firewall opening is involved.

Definitions: built-in `demo`, ~/.config/sandbox-ai/mcp.json and the trusted
project file's "mcp_servers", later ones overriding earlier ones:

  {"NAME": {"command": ["npx", "-y", "@scope/server", "/work"],
            "options": ["--allow-github"],          launcher options for the server sandbox
            "agent": "codex",                       whose image runs it (default codex)
            "workspace": "/path/mounted/at/work",   default: an empty private directory
            "description": "..."}}

A server can also be a container image from an MCP catalog (sandbox-ai-mcp, axross-mcp-hub):
`sandbox-ai mcp add NAME` checks the entry, pulls the image by digest and writes

  {"NAME": {"image": "ghcr.io/...@sha256:...", "network": "none" | "full" | "allowlist" | "lan" | "targets",
                                                                                       (offline, egress-all)
            "hosts": ["NAME:PORT"], "allow_private": ["CIDR"], "allow_tcp": ["ADDRESS:PORT"],
            "allow_hosts": ["NAME:PORT"],                                          (targets: names you released)
            "mounts": [{"target": "/work", "host": "/abs/path", "mode": "ro"}],
            "env": ["VARIABLE"], "memory": "512m", "cpus": 2, "pids": 128, "description": "...",
            "source": "...", "vpn": "PROFILE",
            "env_optional": ["VARIABLE"], "env_values": {"FLAG": "1"}, "env_secrets": {"VARIABLE": "SECRET"}}}

Its folders need no --mount (folder defaults, below mount_host): "/work" is by default "@exchange" - an empty folder
made for the session that uses the server (the server's /work, the agent's /mcp/NAME; mcp_exchange.py), bound at each
start in an instance of that session's own (never shared with another session); "@empty" is the same but only the
server sees it, "@workspace" the first workspace of the start (only where chosen); every other folder a folder of the
server's own under sandbox-ai's data directory (mcp-folders/NAME/TARGET, made 0700 at add; for a server bound to a
marker one of each workspace's own below it, .workspaces/KEY/TARGET); --mount TARGET=HOST wins (never mounted
recursively), TARGET=default is the default again.

Its variables (see "variables" below): "env" required (your environment's, else the secret of that name),
"env_optional" passed where there is one, "env_values" fixed values that are no secret, "env_secrets" from the
secret named; `mcp add/set --env NAME`, `--env NAME=VALUE`, `--env NAME@SECRET`, a start's own: --mcp-env.

Such a server runs per connection as `podman run --rm -i` with no capabilities, a read-only root
and only the network and folders the definition names; agents reach it the same way. A network is the internet, never
your local network ("full", shown and given as egress-all), only the hosts of its catalog entry ("allowlist"), your
network too ("lan", your choice), only the targets you released for it ("targets": --allow-tcp, --allow-private,
--allow-host; docs/design/mcp-targets.md), or none ("none": offline): nftables rules in its network namespace, loaded
before it runs (mcp_egress.py), which log what they refuse (its egress-refused.jsonl) and open what you release while
it runs (`sandbox-ai mcp allow NAME --allow-tcp IP:PORT`). With "vpn" (a server with
network only) its containers join the network namespace of a VPN container (sandbox-ai vpn), whose kill switch
lets nothing out but through the tunnel; a server with a command takes --vpn PROFILE in its options. Every
server's network is decided in server_network and proven after its start (verify_network; each connection of an
image server by vpn.py's guard): one that would reach the network outside the VPN meant for it does not run.
Behind its start's profile that runs in one sandbox at a time (a WireGuard key, Mullvad's too, a persistent
Tailscale node) a server brings up no second tunnel of the key: its VPN container borrows the start's tunnel
(LentVpn, vpn.lends), as an instance of that run alone, stopped when the run ends (stop_lent).

The relay in front of every server is a gateway: the MCP rules of the starting agent's rulesets allow,
ask or deny each tool call (runtime.py, McpGateway). Its records and questions reach the server's state
directory through the log reader on the host (`mcp.py --internal-log DIR`): mcp-calls.jsonl and
approvals/, which `sandbox-ai approvals` lists as the run mcp-NAME.

Limits: the definition's memory, cpus and pids hold for every start (an image server's: 512m, half this host's CPUs and
128 unless it says otherwise, for each connection's container; a command server's: its options' --memory, --cpus and
--pids, else the launcher's defaults). `sandbox-ai mcp add` takes the limits the catalog entry recommends ("limits", in
the entry or in rootfs.json beside it), `sandbox-ai mcp set NAME --memory 2g` changes them. One start may ask for other
limits: --mcp-limits NAME:memory=2g,cpus=2,pids=512 (the board writes it for an MCP node whose limits were changed). A
running server has one set of limits, so a start whose limits differ from the defaults gets an instance of its own,
NAME.HASH (HASH: of its limits) with its own state directory, socket, pod and supervisor; the starts with the same
limits share it, as the starts with the defaults share NAME. `mcp list` shows the instances and their limits, `mcp stop
NAME` stops all of them (NAME.HASH: that one). A start's own folders (--mcp-mount) and variables (--mcp-env) give
instances the same way, and so does a server of the start's name that runs with another definition (another
project's, one changed by mcp set, other MCP rules): the start gets an instance of its own (start_instance), the one
that runs is left as it is. Everything a start's servers need is checked before anything is made (start_problems).

`mcp attach NAME START` (and `mcp start NAME --for START`, which starts the server as that start starts it)
connects a server to an agent start that exists: --mcp NAME joins its kept options, checked as its start checks
it. A running start is restarted with it (--restart), gets it at its next start, or takes it while it runs
(--live: the run's supervisor opens a relay for it over its control socket; see attach_live and LIVE_AGENTS for what
each agent makes of it). `mcp detach NAME START [--live]` takes it out again (with --live: its relay closes now);
--helper AGENT in place of NAME does the same for a helper. `mcp list` names the starts each server serves.
"""
import argparse
import base64
import collections
import contextlib
import errno
import fcntl
import hashlib
import heapq
import importlib.util
import io
import ipaddress
import json
import os
from pathlib import Path, PurePosixPath
import queue
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace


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


def cached_script(name):
    """[python, -I, runcached.py, SCRIPT]: the command that runs this folder's script NAME as `python -I NAME` does,
    from its cached bytecode - Python compiles a script it is started with at every start (runtime.py 0.45 s, mcp.py
    0.13 s: each connection's watch and each server's bridge waited for it); runcached.py is small."""
    return [sys.executable, "-I", str(HERE / "runcached.py"), str(HERE / name)]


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
MCP_NAME_PATTERN = r"[A-Za-z0-9_-]{1,32}"
PROC = Path("/proc")
READY_TIMEOUT = 120
KEYS = {"command", "options", "agent", "workspace", "description", "tool_timeout"}
IMAGE_KEYS = {"image", "network", "mounts", "env", "memory", "cpus", "pids", "tmp", "description", "source", "vpn",
              "signed_by", "rootfs", "catalog", "env_optional", "env_values", "env_secrets", "tool_timeout", "pid1",
              "hosts", "allow_private", "allow_tcp", "allow_hosts", "built", "tmp_exec", "endpoint", "burp",
              "endpoint_token", "endpoint_entry", "own_rules", "service_link", "ssh_key", "session", "scope", "tls_check"}
# "scope": "session" - an egress-all server kept to what its session may reach whatever your default
# mcp_egress_default says (mcp add|set --network session; absent: it follows your default). "tls_check": true or false -
# the TLS name check of its connections for this server (mcp add|set --tls-check on|off; absent: your default
# mcp_tls_check). Both only for the network "full" (mcp_egress.resolved decides at each connection).
# "session": the start whose agent a network "full" server serves ({"key", "kind": "start"|"run"}),
# set by the start alone (with_start_session), never in a definition's file: the server's network is what that session
# may reach (mcp_session_egress.py).
# "service_link": a start's link of the server to one port of one service of that start (--mcp-service; mcp_link.py)
# - {"service", "port", "variable", "run"}, set by the start alone (linked), never in a definition's file.
# "endpoint": an MCP server over Streamable HTTP on this host's loopback (http://127.0.0.1:PORT/PATH) that the relay
# reaches from the host, mcp_http.py for each connection, instead of a container of the image - Burp's MCP extension
# in your own Burp (burp.py's host mode); network none, no folders, no variables, no VPN. "burp": what `mcp add burp`
# chose (burp.py: mode host or container, edition, the jar). An endpoint entry of a catalog (endpoints.py: x64dbg's
# plugin in your Windows VM) adds "endpoint_entry" (where: loopback or lan - one private address of yours, the files
# its image carries, the last check) and "endpoint_token" (the sandbox-ai secret the relay sends as its Bearer token,
# never in the definition itself). "own_rules": a catalog entry's rules for its tools (its "rules"), a ruleset of
# this server's own at every start (agent_sandbox.load_rulesets): no other ruleset can widen them.
# "built": an image built on this host from a catalog entry's reviewed source (mcp add --build: mcp_build.py), never
# signed - {"commit", "repository", "path", "archive_sha256", "at"}; its "signed_by" is null.
BUILT_KEYS = ("commit", "repository", "path", "archive_sha256", "at")
# An image server's network (mcp_egress.py: what each one reaches, enforced in its network namespace):
#   none       nothing
#   full       what the session of the agent that uses it may reach (its allow-list, what is released or answered
#              while it runs), and a question for anything else - the same questions as the agent's own connections
#              (mcp_session_egress.py); started on its own: nothing but what you answer. Never your local network nor
#              this host. Shown and given as egress-all.
#   internet   the whole public internet, whatever the session's allow-list says (your explicit choice, said with a
#              warning): never your local network nor this host (private, carrier-grade NAT, loopback, link-local
#              with the clouds' metadata service, IPv6 unique-local and link-local, multicast)
#   allowlist  only "hosts" (NAME:PORT, its catalog entry's), pinned when each connection begins; no DNS of its own
#   lan        the internet and your local network (a choice of yours, said with a warning); never the metadata service
#   targets    only what you released for it: "allow_tcp", "allow_private" and "allow_hosts" (NAME:PORT, pinned when
#              each connection begins, answers in your network too); no DNS of its own, nothing else - a server whose
#              target is your own (a device, your Gitea, your cluster): docs/design/mcp-targets.md
# "allow_private" (networks) and "allow_tcp" (ADDRESS:PORT) open a part of your network to a server of any kind.
# (A sandbox-ai older than 0.2.25 refuses a definition with "targets": the server does not run there, never wider.)
NETWORKS = ("none", "full", "internet", "allowlist", "lan", "targets")  # as definitions store them (catalogs: TARGETS_KEY)
# In the agents' words (2026-11-24: --offline, --egress-all-allow), shown and offered everywhere; the stored words
# none and full stay accepted (network_value), from the command line, a catalog and a definition alike.
NETWORK_WORDS = {"none": "offline", "full": "egress-all", "internet": "internet", "allowlist": "allowlist",
                 "lan": "lan", "targets": "targets"}
NETWORK_ALIASES = {word: stored for stored, word in NETWORK_WORDS.items() if word != stored}
NETWORK_LABELS = {"none": "offline", "full": "egress-all (what its session may reach, asks for the rest)",
                  "session": "session (what its session may reach, asks for the rest, whatever your default says)",
                  "internet": "internet (the whole internet, not your LAN)", "allowlist": "allowlist",
                  "lan": "lan (the internet and your LAN)", "targets": "targets (only what you released)"}
NETWORK_CHOICES_TEXT = "offline, egress-all, session, internet, allowlist, lan or targets"
# "session" is egress-all kept to the session whatever your default says: stored as network "full" + scope "session"
# (an older sandbox-ai reads the network it knows; it ignores no key it validates, so it refuses the file's new keys).
SESSION_WORD = "session"
TLS_CHECK_WORDS = {"on": True, "off": False, "default": None}
# A catalog entry of a server whose target is your own (a device, your Gitea, your cluster) says so with this key of
# sandbox-ai's own beside its "network" (which stays "full" for axross and for a sandbox-ai older than 0.2.25, which
# ignore keys they do not know and add it as before): {"note": how you release its target, "from": [where the target
# is said]}. `mcp add` gives such a server the network targets. "from" (optional) names the variables that hold its
# target, each {"variable": NAME, "form": FORM} - FORM "url" (http(s)://HOST[:PORT][/...]: 80 or 443 by its scheme),
# "host-port" (HOST:PORT, [IPV6]:PORT) or "host" (HOST alone: "port" the default, "port_variable" a variable with
# another, "port_by": {"variable", "ports": {VALUE: PORT}} - IMAP_TLS=starttls: 143): what the human gave it there
# is proposed for release (propose_given; never a secret's value). OWN_TARGET_SERVERS: the entries of sandbox-ai's
# own catalog known to be such servers before their signed entries say so, with their "from" - tightening only, so
# it needs no signature. kubernetes ([]): its API server is in the kubeconfig, a secret - never read; burp ([]): its
# targets are the scope you test, in no variable.
TARGETS_KEY = "targets"
TARGET_FORMS = ("url", "host-port", "host")
OWN_TARGET_SERVERS = {
    "mcp:frida": [{"variable": "FRIDA_DEVICE", "form": "host-port"},
                  {"variable": "FRIDA_ADB_SERVER", "form": "host-port"}],
    "mcp:gitea": [{"variable": "GITEA_HOST", "form": "url"}],
    "mcp:grafana": [{"variable": "GRAFANA_URL", "form": "url"}],
    "mcp:imap": [{"variable": "IMAP_HOST", "form": "host", "port": 993, "port_variable": "IMAP_PORT",
                  "port_by": {"variable": "IMAP_TLS", "ports": {"starttls": 143}}}],
    "mcp:kubernetes": [],
    "mcp:burp": [],
}


def network_value(word):
    """The stored network of WORD (offline: none, egress-all: full; the stored words as they are)."""
    return NETWORK_ALIASES.get(word, word) if isinstance(word, str) else word


def network_word(network):
    """NETWORK (as stored) in the words shown: none: offline, full: egress-all."""
    return NETWORK_WORDS.get(network, network) if isinstance(network, str) else network


class NetworkChoices(tuple):
    """--network's choices: the new words are offered (--help, completion, an error), the stored ones taken too."""

    def __contains__(self, value):
        return value == SESSION_WORD or network_value(value) in NETWORKS
EGRESS_LIST_LIMIT = 32  # networks or addresses a server's allow_private or allow_tcp names
HOSTS_LIMIT = 64
# "pid1": "server" - the server's own process is PID 1 of its container (Podman without --init) or Bubblewrap sandbox
# (bwrap --as-pid-1) and reaps its children itself. By default catatonit (Podman's --init) or bwrap's reaper is PID 1
# and holds the MCP connection's stdin and stdout, which every process of the server can open through /proc/1/fd: a
# server that runs commands (exec) asks for this, so that none of them can write MCP messages to the client.
PID1_VALUES = ("server",)
# "tmp_exec": true - the server's /tmp may run programs (Podman: its tmpfs without noexec; Bubblewrap's /tmp always
# could). Only for a server whose own tools must run a helper they unpack or copy there (smali: apktool runs its aapt2
# only after chmod, which the read-only image refuses); from its signed catalog entry, part of its identity. Every
# other server's /tmp stays noexec; nosuid and nodev stay for all.
# How long an agent waits for one call of the server (seconds; its "tool_timeout", from its catalog entry or `mcp set
# --tool-timeout`): a server whose tools run long (exec: commands up to 600 s) says so. The agent's setting, not the
# server's: nothing of what the server can reach (definition_digest leaves it out).
TOOL_TIMEOUT_RANGE = (10, 3600)
LIMIT_KEYS = ("memory", "cpus", "pids", "tmp")
# An image server's, unless its definition says otherwise. tmp: the size of its /tmp (a tmpfs: memory, counted against
# the memory limit). A browser keeps its profile, cache, shared memory (--disable-dev-shm-usage) and screenshots
# there: 64m crashed Chromium on the first heavier page.
IMAGE_DEFAULTS = {"memory": "512m", "pids": 128, "tmp": "64m"}
LIMIT_OPTIONS = {"memory": "--memory", "cpus": "--cpus", "pids": "--pids", "tmp": "--tmp-size"}  # a command server's
COMMAND_DEFAULTS = {"memory": "8g", "pids": 4096}  # the launcher's --memory and --pids defaults (a test keeps both)
# A server's instance with limits of its own (--mcp-limits): NAME.HASH. A dot is in no server's name, so an instance
# never takes a defined server's name; 8 hex digits keep the socket's path short (a Unix socket's takes 107 bytes).
INSTANCE_PATTERN = MCP_NAME_PATTERN + r"(?:\.[0-9a-f]{8})?"
IMAGE_REF = LazyRegex(r"[a-z0-9]+(?:[.-][a-z0-9]+)*(?::[0-9]{1,5})?(?:/[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*)+"
                       r"@sha256:[0-9a-f]{64}")
MOUNT_TARGET = LazyRegex(r"/[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*")
# The run line of catalog servers: the same as axross's, so images are tested for exactly this.
RUN_FLAGS = ("--rm", "-i", "--init", "--pull=never", "--log-driver=none", "--cap-drop=ALL",
             "--security-opt=no-new-privileges", "--read-only",
             "--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=64m,notmpcopyup")
# The published, signed catalogs are read by default; a copy in sandbox-ai's own tree (projects/NAME/catalog.json, a
# development checkout's) only with SANDBOX_AI_LOCAL_CATALOGS=1 (default_catalogs).
LOCAL_CATALOGS = {"mcp": "sandbox-ai-mcp", "hub": "axross-mcp-hub"}
CATALOGS = (("mcp", "https://raw.githubusercontent.com/c0decave/sandbox-ai-mcp/main/catalog.json"),
            ("hub", "https://raw.githubusercontent.com/c0decave/axross-mcp-hub/main/catalog.json"))
CATALOG_LIMIT = 2 << 20
GATEWAY_LIMIT = 96 << 10  # the relay's configuration travels as one argument (Linux takes 128 KiB)
AGENT_MCP = HERE / "agent_mcp.py"  # a helper's server: the agent, run for each task (--helper)
BUILTIN = {"demo": {"command": ["python3", "-I", "/opt/sandbox-ai/mcp_demo.py"],
                    "options": ["--offline", "--mount", f"{HERE / 'mcp_demo.py'}:/opt/sandbox-ai/mcp_demo.py:ro"],
                    "description": "Test server: list_directory and version"}}
_launcher = None
_launcher_source = None  # starts.py's launcher() when starts.py loaded this module: one launcher for all of its modules


def launcher():
    global _launcher
    if _launcher is None and _launcher_source is not None:
        _launcher = _launcher_source()
    if _launcher is None:
        spec = importlib.util.spec_from_file_location("agent_sandbox_for_mcp", HERE / "agent_sandbox.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _launcher is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _launcher = loaded
    return _launcher


def shown_text(text):
    """launcher().printable, without loading the launcher for it (a test keeps both the same): TEXT safe for a
    terminal, control, bidi and other non-printable characters escaped."""
    return "".join(c if c in "\n\t" or c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256
                   else f"\\u{ord(c):04x}" for c in str(text))


def forbidden():
    # Server sandboxes never get credentials, sessions, tmux or nested MCP.
    return launcher().CONFIG_FORBIDDEN + ("--mcp", "--mcp-limits", "--mcp-mount", "--mcp-env", "--mcp-service",
                                          "--mcp-socket-dir",
                                          "--tmux",
                                          "--copy-auth", "--auth-file", "--auth-from-session",
                                          "--import-codex-auth", "--copy", "--probe", "--binary", "--state-dir",
                                          "--gui-wayland", "--git-token-env", "--git-token-file",
                                          "--git-credentials", "--git-token-secret", "--git-identity",
                                          "--kit", "--kit-dir", "--skip-kit", "--helper",
                                          "--backend", "--podman-url",  # always the agent's own
                                          "--dangerously-skip-permissions")


def validated(servers, source):
    if not isinstance(servers, dict):
        raise ValueError(f"{source}: MCP servers must be an object of NAME: definition")
    result = {}
    for name, definition in servers.items():
        if not re.fullmatch(launcher().MCP_NAME, name):
            raise ValueError(f"{source}: invalid MCP server name {name!r}")
        if isinstance(definition, dict) and ("image" in definition or "rootfs" in definition):
            if "service_link" in definition:  # (a start's own, for its run: never a definition's)
                raise ValueError(f"{source}: {name}: service_link is set by a start (--mcp-service), not a definition")
            if "session" in definition:  # (a start's own: with_start_session)
                raise ValueError(f"{source}: {name}: session is set by a start, not a definition")
            result[name] = validated_image(definition, f"{source}: {name}")
            continue
        if not isinstance(definition, dict) or set(definition) - KEYS:
            raise ValueError(f"{source}: {name}: allowed keys are {sorted(KEYS)}")
        command, options = definition.get("command"), definition.get("options", [])
        if not isinstance(command, list) or not command or not all(isinstance(v, str) for v in command):
            raise ValueError(f"{source}: {name}: command must be a non-empty list of strings")
        if not isinstance(options, list) or not all(isinstance(v, str) for v in options):
            raise ValueError(f"{source}: {name}: options must be a list of strings")
        options = launcher().canonical_options(options)  # -S/dir is --state-dir /dir
        for value in options:
            if any(value == flag or value.startswith(flag + "=") for flag in forbidden()):
                raise ValueError(f"{source}: {name}: option {value} is not allowed for an MCP server")
        if definition.get("agent", "codex") not in launcher().AUTH_TARGETS:
            raise ValueError(f"{source}: {name}: agent must be codex, claude or opencode")
        if not isinstance(definition.get("workspace", ""), str):
            raise ValueError(f"{source}: {name}: workspace must be a path")
        # A relative path would resolve against each agent's own directory, while the running
        # server is shared by definition: another project's files could reach this agent.
        relative = launcher().relative_paths(options)
        workspace = definition.get("workspace")
        if workspace and not os.path.isabs(os.path.expanduser(workspace)):
            relative.append(f"workspace {workspace}")
        if relative:
            raise ValueError(f"{source}: {name}: use absolute paths (or ~/...), not: {', '.join(relative)}")
        if "tool_timeout" in definition:
            checked_tool_timeout(definition["tool_timeout"], f"{source}: {name}")
        result[name] = {**definition, "options": options} if "options" in definition else definition
    return result


def validated_image(definition, where):
    """A container definition with every value checked (it becomes a podman command line)."""
    if set(definition) - IMAGE_KEYS:
        raise ValueError(f"{where}: allowed keys of an image server are {sorted(IMAGE_KEYS)}")
    if "image" not in definition and "rootfs" not in definition:
        raise ValueError(f"{where}: an image server needs its image (Podman) or its rootfs (Bubblewrap)")
    image = definition.get("image")
    if "image" in definition and (not isinstance(image, str) or not IMAGE_REF.fullmatch(image)):
        raise ValueError(f"{where}: image must be REGISTRY/PATH@sha256:<64 hex>, pinned by digest")
    if "rootfs" in definition:
        rootfs_module().validated(definition["rootfs"], where)
        if definition.get("vpn"):
            raise ValueError(f"{where}: a VPN is for the Podman form of a server (drop rootfs or vpn)")
    if definition.get("network") in NETWORK_ALIASES:  # written in the new words: stored as before
        definition = {**definition, "network": network_value(definition["network"])}
    check_egress(definition, where)
    mounts = definition.get("mounts", [])
    if not isinstance(mounts, list) or len(mounts) > 8:
        raise ValueError(f"{where}: mounts must be a list of at most 8 folders")
    targets = set()
    for mount in mounts:
        if not isinstance(mount, dict) or set(mount) - {"target", "host", "mode"}:
            raise ValueError(f"{where}: a mount is {{target, host, mode}}")
        target, host, mode = mount.get("target"), mount.get("host"), mount.get("mode", "ro")
        if not isinstance(target, str) or not MOUNT_TARGET.fullmatch(target) or ".." in target.split("/") \
                or target in targets:
            raise ValueError(f"{where}: mount target {target!r} is not a distinct absolute path")
        if not isinstance(host, str) or (host not in FOLDER_MARKERS and not os.path.isabs(os.path.expanduser(host))) or \
                any(c in host for c in (",", "\n", "\r", "\0", ":")):
            raise ValueError(f"{where}: mount host {host!r} must be an absolute path without , or :")
        if host in SESSION_MARKERS and (target != WORKSPACE_TARGET or mode != "rw"):
            raise ValueError(f"{where}: {host} (a folder of the session) is for /work, and writable")
        if mode not in ("ro", "rw"):
            raise ValueError(f"{where}: mount mode must be ro or rw")
        targets.add(target)
    check_variables(definition, where)
    checked_memory(definition.get("memory", "512m"), where)
    if "cpus" in definition:
        checked_cpus(definition["cpus"], where)
    if "tmp" in definition:
        checked_tmp(definition["tmp"], where)
    check_tmp_fits({"memory": str(definition.get("memory", "512m")).lower(),
                    "tmp": str(definition.get("tmp", IMAGE_DEFAULTS["tmp"])).lower()}, where)
    pids = definition.get("pids", 128)
    if isinstance(pids, bool) or not isinstance(pids, int):  # a number in the file, not text
        raise ValueError(f"{where}: pids must be 16-4096")
    checked_pids(pids, where)
    for key in ("description", "source", "catalog"):
        if key in definition and not isinstance(definition[key], str):
            raise ValueError(f"{where}: {key} must be text")
    if "tool_timeout" in definition:
        checked_tool_timeout(definition["tool_timeout"], where)
    if "built" in definition:
        checked_built(definition, where)
    if "pid1" in definition:
        checked_pid1(definition["pid1"], where)
    if "scope" in definition and (definition["scope"] != "session" or definition.get("network") != "full"):
        raise ValueError(f"{where}: scope is session, for a server of the network egress-all (--network session)")
    if "tls_check" in definition and (not isinstance(definition["tls_check"], bool) or
                                      definition.get("network") != "full"):
        raise ValueError(f"{where}: tls_check is true or false, for a server of the network egress-all (--tls-check)")
    if "tmp_exec" in definition and definition["tmp_exec"] is not True:
        raise ValueError(f"{where}: tmp_exec must be true (its /tmp may run programs) or left out")
    if "vpn" in definition:
        if not isinstance(definition["vpn"], str) or not re.fullmatch(launcher().VPN_PROFILE_NAME, definition["vpn"]):
            raise ValueError(f"{where}: vpn must name a VPN profile (sandbox-ai vpn list)")
        if definition.get("network", "none") == "none":
            raise ValueError(f"{where}: a VPN needs network egress-all (without network nothing would use it)")
    if "endpoint" in definition:
        try:
            burp_module().http_module().checked_url(definition["endpoint"], lan=endpoints_module().is_lan(definition))
        except ValueError as exc:
            raise ValueError(f"{where}: {exc}") from None
        if definition.get("network", "none") != "none" or definition.get("mounts") or variables_of(definition) or \
                any(key in definition for key in ("hosts", "allow_private", "allow_tcp", "allow_hosts", "vpn", "pid1",
                                                  "tmp_exec")):
            raise ValueError(f"{where}: a server reached at its endpoint runs no container: network none, no folders, "
                             "variables, hosts or VPN")
    if "burp" in definition:
        burp_module().checked_record(definition["burp"], definition, where)
    if "endpoint_entry" in definition:
        endpoints_module().checked_record(definition["endpoint_entry"], definition, where)
    if "endpoint_token" in definition:
        if "endpoint" not in definition:
            raise ValueError(f"{where}: endpoint_token is for a server reached at its endpoint")
        endpoints_module().checked_token_name(definition["endpoint_token"], where)
    if "own_rules" in definition:
        checked_own_rules(definition["own_rules"], where)
    if "service_link" in definition:
        checked_service_link(definition["service_link"], where)
    if "session" in definition:
        held = definition["session"]
        if not isinstance(held, dict) or set(held) - {"key", "kind"} or \
                held.get("kind") not in ("start", "run") or not isinstance(held.get("key"), str):
            raise ValueError(f"{where}: session is {{key, kind}} of the start that uses the server")
    if "ssh_key" in definition:
        held = definition["ssh_key"]
        if not isinstance(held, dict) or set(held) - {"name", "mode"} or not isinstance(held.get("name"), str) or \
                not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,26}", held["name"]) or held.get("mode") not in ("mcp", "agent"):
            raise ValueError(f"{where}: ssh_key is {{name, mode}} (sandbox-ai ssh-keys)")
    return definition


def checked_own_rules(rules, name):
    """A catalog entry's (or a definition's) own RULES for server NAME checked: a ruleset of MCP rules and untrusted
    sources that name only this server (endpoints.checked_rules); ValueError otherwise."""
    return endpoints_module().checked_rules(rules, name)


def checked_built(definition, where):
    """DEFINITION's "built" (an image built here: mcp add --build) checked: its commit, repository, path and the source
    archive's hash, and never signed ("signed_by" null): nothing built here is presented as signed."""
    built = definition["built"]
    if not isinstance(built, dict) or set(built) - set(BUILT_KEYS) or \
            not all(isinstance(built.get(key), str) and built[key].isprintable() and len(built[key]) <= 1024
                    for key in BUILT_KEYS) or not re.fullmatch(r"[0-9a-f]{40}", built["commit"]) or \
            not re.fullmatch(r"[0-9a-f]{64}", built["archive_sha256"]):
        raise ValueError(f"{where}: built is {{commit (40 hex), repository, path, archive_sha256 (64 hex), at}}")
    if definition.get("signed_by") is not None:
        raise ValueError(f"{where}: an image built here is never signed (signed_by must be null)")
    if "image" not in definition or "rootfs" in definition:
        raise ValueError(f"{where}: a server built here is its image, for Podman")


_egress = None


_hostinit = None


def hostinit_module():
    """hostinit.py: whether Podman's --init works on this host (its init binary catatonit), and what a container gets
    instead, loaded once."""
    global _hostinit
    if _hostinit is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_hostinit", HERE / "hostinit.py")
        with LOADING:
            if _hostinit is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _hostinit = loaded
    return _hostinit


def image_init(name, definition, found=None):
    """Whether the container of the image server NAME (DEFINITION) is started with Podman's --init (hostinit.
    wants_init): not with "pid1": "server" (the server is PID 1 and reaps its children itself); else where this host
    has Podman's init binary (catatonit as PID 1 holds the MCP pipes and reaps what the server starts) - on a Mac it
    is podman machine's, taken as there; without it only an image whose ENTRYPOINT is an init runs without --init,
    and any other is refused (ValueError: what is missing, the package command) - never a silently weaker start."""
    return hostinit_module().wants_init(f"MCP server {name}", image=definition.get("image"),
                                        own_pid1=server_is_pid1(definition), local=sys.platform != "darwin",
                                        found=found)


def egress_module():
    """mcp_egress.py: each connection's egress guard, and vpn_runtime.py's rules through it."""
    global _egress
    if _egress is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_egress", HERE / "mcp_egress.py")
        with LOADING:
            if _egress is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _egress = loaded
    return _egress


def checked_hosts(hosts, where):
    """HOSTS (a catalog entry's ["NAME:PORT"]) as an allowlist server keeps them; ValueError otherwise."""
    if not isinstance(hosts, list) or not hosts or len(hosts) > HOSTS_LIMIT:
        raise ValueError(f"{where}: an allowlist server needs its hosts (NAME:PORT, its catalog entry's; at most "
                         f"{HOSTS_LIMIT})")
    for host in hosts:
        if not isinstance(host, str):
            raise ValueError(f"{where}: hosts: each is NAME:PORT")
        try:
            egress_module().runtime().egress_host(host)
        except ValueError as exc:
            raise ValueError(f"{where}: hosts: {exc}") from None
    return list(hosts)


def checked_allowed(key, values, where):
    """VALUES of allow_private (networks of yours, not all addresses), allow_tcp (ADDRESS:PORT) or allow_hosts
    (NAME:PORT, a targets server's) as a definition keeps them (their text, as given); ValueError otherwise."""
    if not isinstance(values, list) or len(values) > EGRESS_LIST_LIMIT or \
            not all(isinstance(value, str) for value in values):
        raise ValueError(f"{where}: {key} must be a list of at most {EGRESS_LIST_LIMIT} values")
    rt = egress_module().runtime()
    for value in values:
        try:
            if key == "allow_tcp":
                rt.egress_endpoint(value)
            elif key == "allow_hosts":
                rt.egress_host(value)
            elif ipaddress.ip_network(value, strict=False).prefixlen == 0:
                raise ValueError(f"{value} is every address: give --network lan instead")
        except ValueError as exc:
            raise ValueError(f"{where}: {key}: {exc}") from None
    return list(values)


def check_egress(definition, where):
    """The network of an image server DEFINITION (NETWORKS) with its hosts and the parts of your network it may
    reach, checked; ValueError otherwise."""
    network = definition.get("network", "none")
    if network not in NETWORKS:
        raise ValueError(f"{where}: network must be {NETWORK_CHOICES_TEXT}")
    if network == "allowlist":
        checked_hosts(definition.get("hosts"), where)
    elif "hosts" in definition:
        raise ValueError(f"{where}: hosts: only an allowlist server has hosts of its own")
    if "allow_hosts" in definition:
        if network != "targets":
            raise ValueError(f"{where}: allow_hosts: only a targets server keeps names you released (--network "
                             "targets); give the others --allow-tcp IP:PORT")
        checked_allowed("allow_hosts", definition["allow_hosts"], where)
    for key in ("allow_private", "allow_tcp"):
        if key in definition:
            if network == "none":
                raise ValueError(f"{where}: {key}: a server without network reaches nothing")
            checked_allowed(key, definition[key], where)


class ListAppend(argparse._AppendAction):
    """--allow-private and --allow-tcp of mcp add|set: one or more in a value, separated by commas or spaces (as the
    launcher's allow-type options take them); a value without any is refused. Each is checked where it is kept."""

    def __call__(self, parser, namespace, values, option_string=None):
        items = list(dict.fromkeys(item for item in re.split(r"[\s,]+", str(values)) if item))
        if not items:
            raise argparse.ArgumentError(self, "no value (one or more, separated by commas or spaces)")
        setattr(namespace, self.dest, [*(getattr(namespace, self.dest, None) or []), *items])


def endpoint_network_text(definition):
    """The network of a server reached at its endpoint (Burp's host mode, an endpoint entry's machine of yours): none
    of its own - no container of it runs here; the relay reaches exactly that address and port."""
    where = re.sub(r"^[a-z]+://", "", str(definition.get("endpoint") or "")).split("/", 1)[0]
    return f"none of its own (the relay reaches exactly {where}, that address and port)"


def endpoint_refusal(name, definition, what):
    """Why WHAT (--network, --allow-*, mcp allow) is refused for server NAME reached at its endpoint."""
    return (f"MCP server {name} is reached at its endpoint ({definition.get('endpoint')}): it runs no container here, "
            f"so it has no network of its own - {what} {'do' if ' and ' in what else 'does'} not apply; the relay "
            "reaches exactly that address and port")


def network_label(definition):
    """An image server's network for people, in the agents' words: "egress-all (the internet, not your LAN)",
    "allowlist (only A:443, ...)", "lan (the internet and your LAN)", "offline", and the parts of your network opened
    to it; one reached at its endpoint: endpoint_network_text."""
    if isinstance(definition, dict) and definition.get("endpoint"):
        return endpoint_network_text(definition)
    network = network_value(definition.get("network", "none"))
    label = NETWORK_LABELS.get(network, str(network))
    if network == "full":
        label = egress_label(definition)
    if network == "allowlist":
        label += f" (only {', '.join(definition.get('hosts') or [])})"
    opened = [*definition.get("allow_hosts", []), *definition.get("allow_private", []),
              *definition.get("allow_tcp", [])]
    if network == "targets":
        return "targets (" + (", ".join(opened) if opened else "nothing released yet") + ")"
    return label + (f" + {', '.join(opened)}" if opened and network != "none" else "")


def egress_settings():
    """Your defaults' mcp_egress_default and mcp_tls_check as mcp_egress.settings reads them now."""
    try:
        return egress_module().settings()
    except Exception:  # noqa: BLE001 - not read: sandbox-ai's own defaults
        return {"egress": "session", "tls_check": False}


def egress_goes_to_internet(definition):
    """Whether the egress-all server DEFINITION reaches the whole internet now: it follows your default (mcp_egress_default
    internet) and did not choose its session (--network session)."""
    return network_value(definition.get("network", "none")) == "full" and definition.get("scope") != "session" and \
        egress_settings()["egress"] == "internet"


def tls_check_on(definition):
    """Whether the TLS name check applies to the egress-all server DEFINITION now: its own --tls-check, else your default
    mcp_tls_check - for a server that is the session's, and not behind a VPN (no relay runs there:
    mcp_egress.egress_config)."""
    if network_value(definition.get("network", "none")) != "full" or egress_goes_to_internet(definition) or \
            definition.get("vpn"):
        return False
    wanted = definition.get("tls_check")
    return bool(egress_settings()["tls_check"] if wanted is None else wanted)


def egress_label(definition):
    """The label of an egress-all server's network: what it reaches now - its session's (asking for the rest), or, where
    your default says internet and it did not choose its session, the whole internet - and the TLS name check."""
    if definition.get("scope") == "session":
        label = NETWORK_LABELS["session"]
    elif egress_goes_to_internet(definition):
        label = "egress-all (the whole internet, not your LAN: your default mcp_egress_default)"
    else:
        label = NETWORK_LABELS["full"]
    return label + (" + TLS name check" if tls_check_on(definition) else "")


def egress_note(name, definition, entry=None):
    """What `mcp list`, `mcp add` and doctor say of the network of the image server NAME (DEFINITION; ENTRY: its
    catalog entry, where known), or None: one that reaches your network (lan, allow_private, allow_tcp), and a full
    server whose catalog entry needs only its hosts (switch to them)."""
    network = definition.get("network", "none")
    opened = [*definition.get("allow_private", []), *definition.get("allow_tcp", [])]
    if network == "targets":
        if not opened and not definition.get("allow_hosts"):
            return (f"MCP server {name} reaches nothing yet (--network targets): release its target - sandbox-ai mcp "
                    f"set {name} --allow-tcp IP:PORT (or --allow-host NAME:PORT, --allow-private CIDR); while it "
                    f"runs: sandbox-ai mcp allow {name} --allow-tcp IP:PORT")
        return None
    if network == "lan":
        return (f"MCP server {name} reaches your local network and this host (--network lan); only the clouds' metadata "
                f"service is refused. Back to the internet alone: sandbox-ai mcp set {name} --network egress-all")
    if network == "internet":
        return (f"MCP server {name} reaches the whole public internet (--network internet), whatever its session's "
                f"allow-list says; back to the session's own: sandbox-ai mcp set {name} --network session")
    if egress_goes_to_internet(definition):
        return (f"MCP server {name} reaches the whole public internet (egress-all follows your default "
                "mcp_egress_default internet), whatever its session's allow-list says; keep it to its session: "
                f"sandbox-ai mcp set {name} --network session")
    if network != "none" and opened:
        return (f"MCP server {name} reaches {', '.join(opened)} of your network (--allow-private/--allow-tcp); the "
                "rest of it stays closed")
    if network in ("full", "allowlist") and not opened and str((definition.get("env_values") or {}).get(
            "ALLOW_PRIVATE_TARGETS", "")).strip().lower() not in ("", "0", "false", "no"):
        # (the way to reach your own network before 0.1.98: such a server reaches none of it now)
        return (f"MCP server {name} has ALLOW_PRIVATE_TARGETS=1 for targets in your local network, but its network is "
                "the internet, not your local network (since 0.1.98), so it reaches none of them: open the part it "
                f"needs with sandbox-ai mcp set {name} --allow-private 192.168.1.0/24 (or --allow-tcp IP:PORT; all of "
                "your network: --network lan)")
    if network == "full" and isinstance(entry, dict) and entry.get("network") == "allowlist" and entry.get("hosts"):
        return (f"MCP server {name} reaches the whole internet, while its catalog entry needs only "
                f"{', '.join(map(str, entry['hosts']))}: sandbox-ai mcp set {name} --network allowlist keeps it to them")
    if network == "full" and (own_target_entry(entry) or definition.get("source") in OWN_TARGET_SERVERS or
                              target_specs(definition, entry) is not None):
        targets = given_targets(definition, target_specs(definition, entry) or [])[0]
        words = release_args(targets, definition)
        return (f"MCP server {name} reaches the whole internet, while it needs only its own target: "
                + (f"sandbox-ai mcp set {name} --network targets {' '.join(words)} keeps it to "
                   f"{', '.join([*[t['value'] for t in targets], *opened])}" if words else
                   f"sandbox-ai mcp set {name} --network targets --allow-host NAME:PORT (or --allow-tcp IP:PORT) "
                   "keeps it to what you release"))
    return None


def nothing_released_notes(servers, names):
    """What a start says of its targets servers (SERVERS as the start runs them, NAMES its own) that have nothing
    released and no link: they reach nothing - the command that releases what they were given (given_targets), or
    the placeholder."""
    notes = []
    for name in names:
        definition = servers.get(name)
        if not isinstance(definition, dict) or network_value(definition.get("network")) != "targets" or \
                released_values(definition) or definition.get("service_link"):
            continue
        targets = given_targets(definition, target_specs(definition) or [])[0]
        words = " ".join(release_args(targets)) or "--allow-tcp IP:PORT"
        given = (f" (the address{'es' if len(targets) > 1 else ''} you gave it as "
                 f"{' and '.join(dict.fromkeys(t['variable'] for t in targets))})" if targets else "")
        notes.append(f"MCP server {name} reaches nothing (--network targets, nothing released): sandbox-ai mcp allow "
                     f"{name} {words} while it runs{given}, or sandbox-ai mcp set {name} {words} for every start")
    return notes


def switch_fixes(servers, names, own=None):
    """The fixes (fixes.py, kind mcp-network) that keep an egress-all server of the start whose target is your own
    (target_specs) to its target: `mcp set NAME --network targets` with what it was given (given_targets) and what it
    released already - offered and done by --fix where that is known; else only shown (manual), never taken: it would
    reach nothing. OWN: the names of your mcp.json (only those are set)."""
    fixes = fixes_module()
    own = set(read_config()[1]) if own is None else set(own)
    found = []
    for name in names:
        definition = servers.get(name)
        if name not in own or not isinstance(definition, dict) or "image" not in definition and \
                "rootfs" not in definition or network_value(definition.get("network")) != "full" or \
                definition.get("vpn") or target_specs(definition) is None:
            continue
        targets = given_targets(definition, target_specs(definition) or [])[0]
        words = release_args(targets, definition)
        reached = [*[t["value"] for t in targets], *released_values(definition)]
        missing = f"MCP server {name} reaches the whole internet but needs only " + (
            ", ".join(dict.fromkeys(reached)) if reached else "its own target")
        if words:
            found.append(fixes.fix("mcp-network", name, missing, "keep it to that (--network targets)",
                                   [["sandbox-ai", "mcp", "set", name, "--network", "targets", *words]],
                                   duration="seconds"))
        else:
            found.append(fixes.fix("mcp-network", name, missing, "keep it to its target (--network targets)",
                                   manual=f"its target is not known here: sandbox-ai mcp set {name} --network targets "
                                          "--allow-host NAME:PORT (or --allow-tcp IP:PORT) - the address yours to give"))
    return found


def own_target_entry(entry):
    """Whether catalog ENTRY is one of a server whose target is your own (TARGETS_KEY, or OWN_TARGET_SERVERS of
    sandbox-ai's own catalog): `mcp add` gives it the network targets."""
    if not isinstance(entry, dict):
        return False
    if isinstance(entry.get(TARGETS_KEY), dict):
        return True
    # (by its id alone: an id of sandbox-ai's own catalog; another catalog's entry with that id is tightened too)
    return entry.get("id") in OWN_TARGET_SERVERS


def checked_target_specs(value):
    """VALUE as a "targets" key's "from" (TARGET_FORMS), checked: [{"variable", "form", ...}]; ValueError otherwise."""
    if not isinstance(value, list) or len(value) > 8:
        raise ValueError("targets: from is a list of at most 8 {variable, form}")
    found = []
    for spec in value:
        if not isinstance(spec, dict) or spec.get("form") not in TARGET_FORMS or \
                not isinstance(spec.get("variable"), str) or not ENV_NAME.fullmatch(spec["variable"]) or \
                set(spec) - {"variable", "form", "port", "port_variable", "port_by"}:
            raise ValueError("targets: each of from is {variable, form: url | host-port | host, port, port_variable, "
                             "port_by}")
        if spec["form"] != "host" and set(spec) - {"variable", "form"}:
            raise ValueError("targets: port, port_variable and port_by go with the form host")
        if spec["form"] == "host":
            port = spec.get("port")
            if isinstance(port, bool) or not isinstance(port, int) or not 0 < port < 65536:
                raise ValueError("targets: a host's default port is 1-65535")
            if "port_variable" in spec and (not isinstance(spec["port_variable"], str) or
                                            not ENV_NAME.fullmatch(spec["port_variable"])):
                raise ValueError("targets: port_variable names a variable")
            by = spec.get("port_by", {"variable": "X", "ports": {}})
            if not isinstance(by, dict) or set(by) != {"variable", "ports"} or not isinstance(by["variable"], str) or \
                    not ENV_NAME.fullmatch(by["variable"]) or not isinstance(by["ports"], dict) or not all(
                        isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and 0 < v < 65536
                        for k, v in by["ports"].items()):
                raise ValueError("targets: port_by is {variable, ports: {VALUE: PORT}}")
        found.append(dict(spec))
    return found


def target_specs(definition, entry=None):
    """Where the target of the server DEFINITION is said (TARGETS_KEY's "from"): from its catalog ENTRY, else that
    catalog as last read here (cached_entry), else OWN_TARGET_SERVERS by its source; [] for an own-target server whose
    target is in no variable, None for a server whose target is not your own."""
    for found in (entry, cached_entry(definition) if isinstance(definition, dict) else None):
        targets = found.get(TARGETS_KEY) if isinstance(found, dict) else None
        if isinstance(targets, dict) and "from" in targets:
            with contextlib.suppress(ValueError):
                return checked_target_specs(targets["from"])
    source = definition.get("source") if isinstance(definition, dict) else None
    if source in OWN_TARGET_SERVERS:
        return [dict(spec) for spec in OWN_TARGET_SERVERS[source]]
    if own_target_entry(entry) or isinstance((cached_entry(definition) or {}).get(TARGETS_KEY), dict):
        return []
    return None


URL_VALUE = LazyRegex(r"(?i)(https?)://(\[[0-9a-f:.]+\]|[^/:?#@\s\[\]]+)(?::([0-9]{1,5}))?(?:[/?#][^\s]*)?")
HOST_PORT_VALUE = LazyRegex(r"(?i)(\[[0-9a-f:.]+\]|[^/:?#@\s\[\]]+):([0-9]{1,5})")


def target_release(host, port):
    """(option, value, private) that releases HOST:PORT, or (None, why, False) for what is never released."""
    host = host[1:-1] if host.startswith("[") and host.endswith("]") else host
    rt = egress_module().runtime()
    if not 0 < int(port) < 65536:
        return None, f"{host}:{port} is not an address and port", False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        name = host.lower().rstrip(".")
        if name == "localhost" or name.endswith(".localhost"):
            return None, (f"{name} is the server's own container there, not this host: give the address of the "
                          "machine that runs it"), False
        try:
            rt.egress_host(f"{name}:{port}")
        except ValueError:
            return None, (f"{name} has no dot: give its address (--allow-tcp IP:{port}) or its full name "
                          f"(--allow-host NAME:{port})"), False
        return "--allow-host", f"{name}:{port}", False
    if rt.egress_metadata(ip):
        return None, f"{ip} is a cloud's metadata service: never released", False
    if ip.is_loopback or ip.is_unspecified:
        return None, f"{ip} is the server's own container there, not this host: give the address of the machine", False
    return "--allow-tcp", f"[{ip}]:{port}" if ip.version == 6 else f"{ip}:{port}", rt.egress_refused(ip)


def given_targets(definition, specs, values=None):
    """([{"variable", "option", "value", "private"}], [note]) of the targets the human gave the server DEFINITION in
    the variables SPECS name (target_specs): its plain values (env_values; VALUES: a start's own instead). A secret
    (env_secrets) is never read, a variable from your environment is known only at each start: said with the command
    to give instead. Each target once."""
    values = dict(definition.get("env_values") or {}) if values is None else dict(values)
    secrets = definition.get("env_secrets") or {}
    from_env = set(definition.get("env") or []) | set(definition.get("env_optional") or [])
    targets, notes, seen = [], [], set()
    for spec in specs or []:
        variable = spec["variable"]
        value = values.get(variable)
        if value is None:
            if variable in secrets:
                notes.append(f"{variable} comes from the secret {secrets[variable]}, which sandbox-ai never reads for "
                             "this: release the address yourself (--allow-host NAME:PORT or --allow-tcp IP:PORT)")
            elif variable in from_env:
                notes.append(f"{variable} comes from your environment at each start, not known here: release the "
                             "address yourself (--allow-host NAME:PORT or --allow-tcp IP:PORT)")
            continue
        text = str(value).strip()
        host = port = None
        if spec["form"] == "url":
            match = URL_VALUE.fullmatch(text)
            if match and (match[3] is None or 0 < int(match[3]) < 65536):
                host, port = match[2], int(match[3] or (443 if match[1].lower() == "https" else 80))
        elif spec["form"] == "host-port":
            match = HOST_PORT_VALUE.fullmatch(text)
            if match:
                host, port = match[1], int(match[2])
        else:
            host = text if re.fullmatch(r"(?i)\[?[0-9a-z:._-]{1,253}\]?", text) else None
            port = spec["port"]
            by = spec.get("port_by")
            if by and str(values.get(by["variable"], "")).strip().lower() in by["ports"]:
                port = by["ports"][str(values[by["variable"]]).strip().lower()]
            given = str(values.get(spec.get("port_variable") or "", "")).strip()
            if given:
                port = int(given) if given.isdigit() else -1
        if host is None or port is None or port < 0:
            want = {"url": "http(s)://HOST[:PORT]", "host-port": "HOST:PORT", "host": "a host name or address"}
            notes.append(f"{variable}={shown_value(text)[:80]} is not a URL or address this server reaches "
                         f"({want[spec['form']]})")
            continue
        option, release, private = target_release(host, port)
        if option is None:
            notes.append(f"{variable}: {release}")
            continue
        if release not in seen:
            seen.add(release)
            targets.append({"variable": variable, "option": option, "value": release, "private": bool(private)})
    return targets, notes


def released_values(definition):
    """Everything released for DEFINITION already (allow_tcp, allow_hosts, allow_private)."""
    return [*definition.get("allow_tcp", []), *definition.get("allow_hosts", []), *definition.get("allow_private", [])]


def release_args(targets, definition=None):
    """The words of `mcp set` that release TARGETS (given_targets) beside what DEFINITION released already."""
    definition = definition or {}
    words = []
    for option, key in (("--allow-host", "allow_hosts"), ("--allow-tcp", "allow_tcp")):
        values = list(dict.fromkeys([*definition.get(key, []), *[t["value"] for t in targets if t["option"] == option]]))
        if values:
            words += [option, ",".join(values)]
    if definition.get("allow_private"):
        words += ["--allow-private", ",".join(definition["allow_private"])]
    return words


def fixes_module():
    """fixes.py (on_terminal, answer, YES: the start's fix questions), loaded once."""
    global _fixes
    if _fixes is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_fixes_for_mcp_targets", HERE / "fixes.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _fixes = loaded
    return _fixes


_fixes = None


def fix_questions():
    """Your default fix_questions (all, each) as a start asks them; all when it is not set."""
    try:
        document = json.loads((Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" /
                               "defaults.json").read_text())
    except (OSError, ValueError, RecursionError):
        return "all"
    value = document.get("fix_questions") if isinstance(document, dict) else None
    return value if value in ("all", "each") else "all"


def propose_given(name, definition, entry=None, out=print, terminal=None, read=None, questions=None, given=None):
    """`mcp add/set` of a targets server NAME whose DEFINITION has nothing released: the targets it was given in its
    variables (given_targets) proposed - on a terminal asked once (your fix_questions: each asks per target), GIVEN
    "yes" (--allow-given) taken unasked, "no" (--no-allow-given) not asked; without a terminal the exact command is
    said. A private address is said with the warning --allow-tcp carries. Returns DEFINITION, with what was taken."""
    if network_value(definition.get("network")) != "targets" or released_values(definition) or given == "no":
        return definition
    specs = target_specs(definition, entry)
    targets, notes = given_targets(definition, specs)
    for note in notes:
        out(f"sandbox-ai mcp: {name}: {note}")
    if not targets:
        return definition
    fixes = fixes_module()
    for target in targets:
        if target["private"]:
            out(f"sandbox-ai mcp: warning: {target['value']} is in your local network: {name} would reach "
                f"{target['value']} of your network, nothing else of it")

    def asked(group):
        values = " and ".join(t["value"] for t in group)
        variables = " and ".join(dict.fromkeys(t["variable"] for t in group))
        many = len(group) > 1 or len({t["variable"] for t in group}) > 1
        return (f"{name} may reach {values}, the address{'es' if many else ''} you gave it as {variables}? [Y/n] ")
    terminal = fixes.on_terminal() if terminal is None else terminal
    if given == "yes":
        chosen = list(targets)
    elif terminal:
        questions = questions or fix_questions()
        groups = [[t] for t in targets] if questions == "each" else [targets]
        chosen = []
        for group in groups:
            reply = (read or fixes.answer)(asked(group))
            if reply is not None and str(reply).strip().lower() in fixes.YES:
                chosen += group
    else:
        chosen = []
    if chosen:
        changed = json.loads(json.dumps(definition))
        for target in chosen:
            key = "allow_hosts" if target["option"] == "--allow-host" else "allow_tcp"
            changed[key] = list(dict.fromkeys([*changed.get(key, []), target["value"]]))
        definition = validated_image(changed, f"MCP server {name}")
        out(f"sandbox-ai mcp: {name} reaches {', '.join(t['value'] for t in chosen)} (released: the address you gave it)")
    left = [t for t in targets if t not in chosen]
    if left:
        words = release_args(left)
        out(f"sandbox-ai mcp: {asked(left)[:-len('? [Y/n] ')]}: sandbox-ai mcp set {name} " + " ".join(words))
    return definition


def targets_note(entry):
    """How the target of an own-target catalog ENTRY is released (its TARGETS_KEY note), or None."""
    value = entry.get(TARGETS_KEY) if isinstance(entry, dict) else None
    note = value.get("note") if isinstance(value, dict) else None
    if not isinstance(note, str) or not note.strip():
        return None
    return "".join(c for c in " ".join(note.split()) if c.isprintable())[:600]  # (one line: a catalog's own text)


def checked_tool_timeout(value, where="tool_timeout"):
    """VALUE as a server's tool_timeout: whole seconds within TOOL_TIMEOUT_RANGE (a number in the file, not text);
    ValueError otherwise."""
    low, high = TOOL_TIMEOUT_RANGE
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"{where}: tool_timeout must be whole seconds, {low}-{high} (how long an agent waits for one "
                         f"call of the server), not {shown_value(value)}")
    return value


def checked_pid1(value, where="pid1"):
    """VALUE as a server's pid1: "server" (it runs as PID 1 itself, see PID1_VALUES); ValueError for anything else,
    never read as the default or as on."""
    if not isinstance(value, str) or value not in PID1_VALUES:
        raise ValueError(f'{where}: pid1 must be "server" (the server runs as PID 1 and reaps its children) or left '
                         f"out, not {shown_value(value)}")
    return value


def server_is_pid1(definition):
    """The image or rootfs server DEFINITION runs as PID 1 itself ("pid1": "server"; validated_image checked it)."""
    return definition.get("pid1") == "server"


def entry_tool_timeout(entry):
    """The tool_timeout catalog ENTRY declares, checked; None when it declares none or one that is not valid (the
    agents' default then, as limits of an entry that are not valid are left out)."""
    try:
        return checked_tool_timeout(entry["tool_timeout"]) if "tool_timeout" in entry else None
    except ValueError:
        return None


def parse_tool_timeout(value):
    """`mcp set --tool-timeout SECONDS|default`: the seconds (checked), or None for default."""
    text = str(value).strip().lower()
    if text == "default":
        return None
    if not re.fullmatch(r"[0-9]{1,5}", text):
        raise ValueError(f"--tool-timeout: whole seconds, {TOOL_TIMEOUT_RANGE[0]}-{TOOL_TIMEOUT_RANGE[1]}, or default")
    return checked_tool_timeout(int(text), "--tool-timeout")


# --- limits: the definition's for every start, a start's own (--mcp-limits) in an instance of its own ---------------

CPUS_LIMIT = 1024


def shown_value(value):
    """VALUE in an error message: short, on one line (it may come from a file or a field someone typed in)."""
    text = repr(value)
    return text if len(text) <= 40 else text[:37] + "..."


def checked_memory(value, where="memory"):
    """VALUE as a memory limit in lower case ("512m", "4g": a whole number of MiB or GiB); ValueError otherwise."""
    text = value.strip().lower() if isinstance(value, str) else None
    if text is None or not re.fullmatch(r"[1-9][0-9]{0,5}[mg]", text):
        raise ValueError(f"{where}: memory must be like 512m or 4g (a whole number with m or g), not "
                         f"{shown_value(value)}")
    return text


def checked_cpus(value, where="cpus"):
    """VALUE as a CPU limit, as text ("2", "1.5"): a number of CPUs from 0.01 to 1024 with at most two decimals (a
    number of a file, or text someone typed in); ValueError otherwise."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        number = None
    elif isinstance(value, str):
        number = float(value.strip()) if re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,2})?", value.strip()) else None
    else:
        number = float(value) if value == value and round(float(value), 2) == float(value) else None
    if number is None or not 0.01 <= number <= CPUS_LIMIT:
        raise ValueError(f"{where}: cpus must be a number of CPUs from 0.01 to {CPUS_LIMIT} (2, 1.5), not "
                         f"{shown_value(value)}")
    return f"{number:.2f}".rstrip("0").rstrip(".")


def checked_pids(value, where="pids"):
    """VALUE as a process limit: a whole number from 16 to 4096 (a number, or text of one); ValueError otherwise."""
    number = value if isinstance(value, int) and not isinstance(value, bool) else \
        int(value.strip()) if isinstance(value, str) and re.fullmatch(r"[0-9]{1,6}", value.strip()) else None
    if number is None or not 16 <= number <= 4096:
        raise ValueError(f"{where}: pids must be 16-4096 (processes and threads), not {shown_value(value)}")
    return number


def checked_tmp(value, where="tmp"):
    """VALUE as the size of a server's /tmp in lower case ("64m", "1g"); ValueError otherwise."""
    text = value.strip().lower() if isinstance(value, str) else None
    if text is None or not re.fullmatch(r"[1-9][0-9]{0,5}[mg]", text):
        raise ValueError(f"{where}: tmp must be like 64m or 1g (the size of the server's /tmp: a whole number with m "
                         f"or g), not {shown_value(value)}")
    return text


def size_mib(text):
    """MiB of a size "512m" / "2g" (None: none, or not one)."""
    match = re.fullmatch(r"([0-9]+)([mg])", str(text).strip().lower())
    return int(match[1]) * (1024 if match[2] == "g" else 1) if match else None


def check_tmp_fits(limits, where="limits"):
    """ValueError when LIMITS' tmp is more than its memory: /tmp is a tmpfs, its files are memory counted against the
    memory limit - a /tmp as large as the memory leaves the server's processes nothing and they are killed."""
    tmp, memory = size_mib(limits.get("tmp")), size_mib(limits.get("memory"))
    if tmp is not None and memory is not None and tmp > memory:
        raise ValueError(f"{where}: tmp {limits['tmp']} is more than the memory {limits['memory']}: /tmp is memory (a "
                         "tmpfs, counted against the memory limit); give it at most the memory, better half of it")


def checked_limits(limits, where="limits"):
    """{memory, cpus, pids, tmp} (each optional) checked and in their usual form: memory "2g", cpus "1.5", pids 512,
    tmp "1g"; tmp never more than memory where both are given. ValueError names what is wrong (another key, a value
    out of range)."""
    if not isinstance(limits, dict) or set(limits) - set(LIMIT_KEYS):
        raise ValueError(f"{where}: limits are memory, cpus, pids and tmp")
    found = {}
    for key, check in (("memory", checked_memory), ("cpus", checked_cpus), ("pids", checked_pids),
                       ("tmp", checked_tmp)):
        if key in limits:
            found[key] = check(limits[key], where)
    check_tmp_fits(found, where)
    return found


def host_cpus_default():
    """Half this host's CPUs, at least one: the CPU limit of a server that names none (as an agent's --cpus)."""
    return str(max(1, (os.cpu_count() or 1) // 2))


def default_limits(definition):
    """{memory, cpus, pids, tmp} server DEFINITION runs with when a start asks for nothing else: an image server's
    (each connection's container) from its definition, else 512m, half this host's CPUs, 128, a /tmp of 64m; a command
    server's (its sandbox) from its options, else the launcher's 8g, half the CPUs, 4096 and a /tmp of half the memory
    (--tmp-size; "none": no limit). None for a helper."""
    if "helper" in definition:
        return None
    if "image" in definition or "rootfs" in definition:
        return {"memory": str(definition.get("memory", IMAGE_DEFAULTS["memory"])).lower(),
                "cpus": checked_cpus(definition["cpus"]) if "cpus" in definition else host_cpus_default(),
                "pids": definition.get("pids", IMAGE_DEFAULTS["pids"]),
                "tmp": str(definition.get("tmp", IMAGE_DEFAULTS["tmp"])).lower()}
    options = definition.get("options", [])
    found = {}
    for key, default in (("memory", COMMAND_DEFAULTS["memory"]), ("cpus", None), ("pids", COMMAND_DEFAULTS["pids"]),
                         ("tmp", None)):
        value = option_value(options, LIMIT_OPTIONS[key])  # (validated() made the short forms long)
        value = str(value).strip().lower() if value is not None else default
        if key == "cpus" and value is None:
            value = host_cpus_default()
        if key == "tmp" and value is None:  # the launcher's: half the memory limit
            memory = size_mib(found["memory"])
            value = f"{memory // 2}m" if memory else "none"
        if value != "none":
            with contextlib.suppress(ValueError):  # the launcher's own check says what is wrong with it
                value = {"memory": lambda v: str(v).lower(), "cpus": checked_cpus,
                         "pids": lambda v: int(v), "tmp": lambda v: str(v).lower()}[key](value)
        found[key] = value
    return found


def parse_start_limits(value):
    """(NAME, {memory, cpus, pids}) of one --mcp-limits NAME:KEY=VALUE[,KEY=VALUE...]; ValueError says what is wrong.
    KEY=default (as `mcp set` and --mcp-mount take it): None, the definition's value again (start_limits)."""
    name, colon, rest = str(value).partition(":")
    if not colon or not re.fullmatch(MCP_NAME_PATTERN, name):
        raise ValueError(f"--mcp-limits NAME:memory=SIZE,cpus=N,pids=N,tmp=SIZE (NAME: an MCP server), not "
                         f"{shown_value(value)}")
    given = {}
    for part in rest.split(","):
        key, equals, number = part.strip().partition("=")
        if not equals or key not in LIMIT_KEYS or key in given:
            raise ValueError(f"--mcp-limits {name}: give memory=SIZE, cpus=N, pids=N and tmp=SIZE, each at most once, not "
                             f"{shown_value(part.strip())}")
        given[key] = number.strip()
    back = [key for key, number in given.items() if number.lower() == DEFAULT_HOST]
    checked = checked_limits({key: number for key, number in given.items() if key not in back}, f"--mcp-limits {name}")
    return name, {key: checked.get(key) for key in given}


def start_limits(a):
    """{server: {memory, cpus, pids}} a start asks for (its --mcp-limits, later ones over earlier ones key by key)."""
    found = {}
    for value in getattr(a, "mcp_limits", None) or []:
        name, limits = parse_start_limits(value)
        found[name] = {key: number for key, number in {**found.get(name, {}), **limits}.items() if number is not None}
        if not found[name]:
            del found[name]
    return found


def with_limits(name, definition, limits):
    """DEFINITION with LIMITS (checked: checked_limits) in place of its own: an image server's keys, a command server's
    options (--memory, --cpus, --pids after its own: the last one counts). A helper or a team's board takes none."""
    if not limits:
        return definition
    if "helper" in definition or name.startswith("team-"):
        raise ValueError(f"MCP server {name}: a helper's or a team's server takes no limits of its own "
                         "(--mcp-limits); it runs with its lead's start")
    if "image" in definition or "rootfs" in definition:
        return {**definition, **limits}
    return {**definition, "options": [*definition.get("options", []),
                                      *[token for key in LIMIT_KEYS if key in limits
                                        for token in (LIMIT_OPTIONS[key], str(limits[key]))]]}


def instance_for(name, definition, limits, mounts=None, env=None):
    """(instance name, definition with the limits, folders and variables) of server NAME for a start asking for LIMITS
    ({}: none), MOUNTS ({target: {host, mode}} of its --mcp-mount; None: none) and ENV ({VAR: (kind, detail)} of its
    --mcp-env; None: none): NAME itself where they are its own (shared by every such start), else NAME.HASH, one per
    set of limits, folders and variables."""
    mounted = with_mounts(name, definition, mounts) if mounts else definition
    if env:
        # The start's own variables: an instance of its own unless they are what the definition says already.
        own = with_start_env(name, mounted, env)
        if own != mounted:
            found, changed = instance_for(name, definition, limits, mounts)
            changed = with_start_env(name, changed, env)
            variables = {key: changed[key] for key in ENV_KEYS if key in changed}
            key = {"base": found, "env": variables}
            return f"{name}.{hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:8]}", changed
    if not limits and mounted == definition:
        return name, definition
    defaults = default_limits(definition) or {}
    # What it runs with then (a command server's /tmp follows its memory unless it names one: half of it).
    wanted = {**defaults, **(default_limits(with_limits(name, definition, limits)) or {}), **limits} if limits \
        else defaults
    check_tmp_fits(wanted, f"MCP server {name}")  # its own memory with the server's /tmp, or the other way round
    if wanted == defaults and mounted == definition:
        return name, definition
    # Limits alone: the hash of the limits, as before; with folders of the start's own, of both.
    key = wanted if mounted == definition else {"limits": wanted, "mounts": mounted.get("mounts", [])}
    digest = hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:8]
    # All three, the defaults too: two starts with the same limits run the same definition (one names cpus, one not)
    return f"{name}.{digest}", with_limits(name, mounted, wanted) if wanted != defaults else mounted


# --- folders: the definition's for every start, a start's own (--mcp-mount) in an instance of its own --------------

START_MOUNT_ALL = "*"  # --mcp-mount *:TARGET=...: every MCP server of the start whose definition has TARGET


def parse_start_mount(value):
    """(NAME, TARGET, HOST, MODE) of one --mcp-mount NAME:TARGET=HOST[:ro|rw] (HOST absolute or ~/..., expanded;
    MODE None where it is not given: the definition's - but the project, `workspace`, without a mode is read-only,
    for every server: it is writable only with an explicit :rw). HOST default (DEFAULT_HOST, as `mcp add`/`mcp set` take it):
    (NAME, TARGET, None, None), the definition's folder again (start_mounts). NAME `*`: every MCP server of the start
    that has TARGET (start_mounts expands it). ValueError says what is wrong."""
    text = str(value)
    usage = (f"--mcp-mount NAME:TARGET=HOST[:ro|rw] (NAME: an MCP server, or * for every one that has TARGET; TARGET: "
             f"one of the folders its definition mounts, HOST: a folder of this machine, or for /work: exchange, "
             f"empty or workspace), not {shown_value(value)}")
    name, colon, rest = text.partition(":")
    target, equals, host = rest.partition("=")
    if not colon or not equals or not (name == START_MOUNT_ALL or re.fullmatch(MCP_NAME_PATTERN, name)) \
            or not MOUNT_TARGET.fullmatch(target) or ".." in target.split("/"):
        raise ValueError(usage)
    mode = None
    if host.endswith((":ro", ":rw")):
        host, mode = host[:-3], host[-2:]
    if host == DEFAULT_HOST:
        if mode:
            raise ValueError(f"--mcp-mount {name}:{target}=default takes no :ro or :rw: the folder is the "
                             "definition's, with its mode")
        return name, target, None, None
    if folder_word(host):  # exchange, empty, workspace (a folder of the session, or the project)
        chosen = chosen_folder(text, target, host, mode, "--mcp-mount")
        return name, target, chosen["host"], chosen["mode"] if folder_word(host) == "workspace" else None
    expanded = os.path.expanduser(host)
    if not host or not os.path.isabs(expanded) or any(c in host for c in (",", ":")) \
            or any(ord(c) < 32 for c in host):
        raise ValueError(f"--mcp-mount {name}: HOST must be an absolute folder of this machine (or ~/...) without "
                         f", or :, not {shown_value(host)}")
    return name, target, os.path.normpath(expanded), mode


def start_mounts(a, servers=None):
    """{server: {target: {"host", "mode"}}} a start asks for (its --mcp-mount, a later one for a target over an
    earlier one; TARGET=default takes the target's back: the definition's folder). `*:TARGET=...` is expanded here,
    for every consumer: to each server of the start (its --mcp list, which a live attach and a change add to) whose
    definition has TARGET (SERVERS: the definitions, default start_servers(a)); a server with a --mcp-mount of its own
    for that target (a folder or default) keeps that, whatever the order; one without the target is left out."""
    found, said, wild = {}, {}, {}
    for value in getattr(a, "mcp_mount", None) or []:
        name, target, host, mode = parse_start_mount(value)
        if name == START_MOUNT_ALL:
            if host is None:
                wild.pop(target, None)
            else:
                wild[target] = {"host": host, "mode": mode}
            continue
        said.setdefault(name, set()).add(target)
        if host is None:
            found.get(name, {}).pop(target, None)
            if name in found and not found[name]:
                del found[name]
            continue
        found.setdefault(name, {})[target] = {"host": host, "mode": mode}
    if wild and getattr(a, "mcp", None):
        for name, mounts in wildcard_mounts(a, wild, servers)[0].items():
            given = {target: chosen for target, chosen in mounts.items() if target not in said.get(name, ())}
            if given:
                found.setdefault(name, {}).update(given)
    return found


def wildcard_choices(a):
    """{target: {host, mode}} the `*` --mcp-mount values of the start A choose (a later one over an earlier one;
    TARGET=default takes it back)."""
    wild = {}
    for value in getattr(a, "mcp_mount", None) or []:
        name, target, host, mode = parse_start_mount(value)
        if name != START_MOUNT_ALL:
            continue
        if host is None:
            wild.pop(target, None)
        else:
            wild[target] = {"host": host, "mode": mode}
    return wild


def wildcard_mounts(a, wild, servers=None):
    """({server: {target: {host, mode}}}, {target: [servers that have it]}) of the `*` choices WILD ({target: {host,
    mode}}) for the --mcp servers of the start A (SERVERS: the definitions): a server that is not defined (the start
    says so), a helper's, a team's, one defined with a command or one whose definition lacks the target is left out
    without a word, and so is one whose definition mounts the target read-only where the choice says :rw (a blanket
    never makes a read-only folder writable; one server's own --mcp-mount says it is meant)."""
    servers = start_servers(a) if servers is None else servers
    chosen, having = {}, {target: [] for target in wild}
    for name in dict.fromkeys(str(n) for n in getattr(a, "mcp", None) or []):
        definition = servers.get(name)
        if not isinstance(definition, dict) or not separable(name, definition) or \
                ("image" not in definition and "rootfs" not in definition):
            continue
        own = {m["target"]: m for m in definition.get("mounts", []) if isinstance(m, dict) and "target" in m}
        for target, given in wild.items():
            if target not in own:
                LOG.debug("mcp", f"--mcp-mount *:{target}: MCP server {name} has no {target}: left out")
                continue
            having[target].append(name)
            if given.get("mode") == "rw" and own[target].get("mode", "ro") != "rw" and \
                    given["host"] not in SESSION_MARKERS:
                LOG.debug("mcp", f"--mcp-mount *:{target}=...:rw: MCP server {name} mounts it read-only: left out")
                continue
            chosen.setdefault(name, {})[target] = dict(given)
    return chosen, having


def wildcard_notes(a, servers=None):
    """["--mcp-mount *:TARGET: no MCP server of this start has TARGET"] for each TARGET a `*` choice of the start A
    names that none of its --mcp servers has (a note, never a refusal: a preset's blanket choice for a start with
    other servers). [] for a start without --mcp, and where a server is not defined (the start refuses that itself)."""
    wild = wildcard_choices(a)
    if not wild or not getattr(a, "mcp", None):
        return []
    servers = start_servers(a) if servers is None else servers
    if any(str(name) not in servers for name in a.mcp):
        return []
    return [f"--mcp-mount *:{target}: no MCP server of this start has {target}"
            for target, names in wildcard_mounts(a, wild, servers)[1].items() if not names]


def with_mounts(name, definition, mounts):
    """DEFINITION with the host folders MOUNTS ({target: {host, mode}}) in place of its own for those targets. Only an
    image server's folders, only the targets its definition mounts already (a start never adds one), and never a
    read-only one made writable (a mode left out: the definition's) - but for the exchange and the empty folder and for
    the project (a definition's @workspace: the same project, the start's explicit :rw is the human's word). A helper, a team's board or a command server
    takes none (a command server's folders are its options' --mount)."""
    if not mounts:
        return definition
    if "helper" in definition or name.startswith("team-"):
        raise ValueError(f"MCP server {name}: a helper's or a team's server takes no folders of its own "
                         "(--mcp-mount); it works on its lead's workspace")
    if "image" not in definition and "rootfs" not in definition:
        raise ValueError(f"MCP server {name} is defined with a command: its folders are the --mount options of its "
                         "definition (sandbox-ai mcp list), not --mcp-mount")
    own = {m["target"]: m for m in definition.get("mounts", [])}
    for target, given in mounts.items():
        if target not in own:
            raise ValueError(f"--mcp-mount {name}:{target}: the server mounts "
                             + (", ".join(sorted(own)) if own else "no folder") + f", not {target} (a start only "
                             "changes the host folder of a target its definition has)")
        if given.get("mode") == "rw" and own[target].get("mode", "ro") != "rw" and not given.get("folder") \
                and given.get("host") not in SESSION_MARKERS and not (
                    own[target].get("host") == WORKSPACE_HOST and (given.get("host") == WORKSPACE_HOST
                                                                   or given.get("project"))):
            raise ValueError(f"--mcp-mount {name}:{target}: its definition mounts it read-only; a start does not make "
                             f"it writable (sandbox-ai mcp set {name} --mount {target}=HOST:rw, if you mean it)")
    changed = [{**mount, **({"host": mounts[mount["target"]]["host"],
                            "mode": "rw" if mounts[mount["target"]]["host"] in SESSION_MARKERS or
                            mounts[mount["target"]].get("folder") else
                            mounts[mount["target"]].get("mode") or mount.get("mode", "ro")}
                           if mount["target"] in mounts else {})}
               for mount in definition.get("mounts", [])]
    return validated_image({**definition, "mounts": changed}, f"--mcp-mount {name}")


def start_change(a, name):
    """(limits, mounts) the start A asks for server NAME (--mcp-limits, --mcp-mount): None for what it does not."""
    return start_limits(a).get(name), start_mounts(a).get(name)


def start_mount_hosts(a):
    """[Path] of the host folders the start A gives its MCP servers (--mcp-mount), resolved: no workspace of it may
    hold one (the agent could swap the folder for a link before the next connection mounts it)."""
    hosts = []
    for mounts in start_mounts(a).values():
        for given in mounts.values():
            if given["host"] in FOLDER_MARKERS:
                continue  # (the project's, or a folder of the session's: made by sandbox-ai)
            with contextlib.suppress(OSError, RuntimeError):
                hosts.append(Path(given["host"]).resolve())
    return hosts


def check_start_mounts(a, servers, create=False, out=None):
    """The --mcp-mount folders of the start A for the servers it uses (SERVERS: {name: definition}), checked as `mcp
    add --mount` checks them (mount_host: a folder that is there; a writable one that is not is created with CREATE,
    else only checked to be creatable) and for what with_mounts allows. ValueError says what is wrong."""
    for name, mounts in start_mounts(a).items():
        if name not in servers:
            continue
        mounted = with_mounts(name, servers[name], mounts)
        for mount in mounted.get("mounts", []):
            if mount["target"] in mounts and mount["host"] not in FOLDER_MARKERS and \
                    not mounts[mount["target"]].get("folder"):
                mount_host(f"{name}:{mount['target']}={mount['host']}:{mount.get('mode', 'ro')}", mount["host"],
                           mount.get("mode", "ro"), create, out, option="--mcp-mount")


# --- variables: required ones, optional ones, plain values and secrets of another name ------------------------------
#
# A definition names the variables its server's containers get, each in one of four ways:
#   "env": [NAME]                  required: NAME of your environment, else the secret NAME (sandbox-ai secrets) - the
#                                  only form before 0.1.95, so every older definition stays as it was
#   "env_optional": [NAME]         the same where there is one; left out where there is none (no refusal)
#   "env_values": {NAME: VALUE}    a fixed value that is no secret (ALLOW_PRIVATE_TARGETS=1); checked: one line, at most
#                                  ENV_VALUE_LIMIT characters, nothing of a secret's shape or name
#   "env_secrets": {NAME: SECRET}  required: the secret SECRET (sandbox-ai secrets); its value is never in the file
# `mcp add` and `mcp set` take --env NAME, --env NAME=VALUE and --env NAME@SECRET; a start's own values (the board's MCP
# part) are --mcp-env NAME:VAR=VALUE and NAME:VAR@SECRET, in an instance of its own as with --mcp-limits.

ENV_NAME = LazyRegex(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
ENV_VALUE_LIMIT = 1024
ENV_LIMIT = 64  # variables of one server
ENV_KEYS = ("env", "env_optional", "env_values", "env_secrets")
# Words of a variable's name that say it holds a secret (split at "_": MAX_TOKENS is none, GITHUB_TOKEN is one).
SECRET_WORDS = frozenset({"TOKEN", "SECRET", "PASSWORD", "PASSWD", "PASSPHRASE", "APIKEY", "CREDENTIAL", "CREDENTIALS",
                          "COOKIE", "PW", "PWD", "PASS", "PASSCODE"})
# Words that end in one of these are a secret's too (AUTHTOKEN, CLIENTSECRET, ROOTPASSWORD; TOKENS and TOKENIZER not).
SECRET_ENDINGS = ("TOKEN", "SECRET", "PASSWORD", "PASSWD", "PASSPHRASE", "APIKEY")
SECRET_PAIRS = frozenset({("API", "KEY"), ("PRIVATE", "KEY"), ("ACCESS", "KEY"), ("AUTH", "KEY"), ("SIGNING", "KEY")})
# What the server's run sets itself: never a definition's or a start's.
RESERVED_ENV = frozenset({"SANDBOX_AI_MCP_MOUNTS", "SANDBOX_AI_MCP_NAME", "SANDBOX_AI_MCP_INSTANCE",
                          "SANDBOX_AI_MCP_RECORDS"})  # (the bridge's own: bridge_environment)
ENV_HELP = ("--env NAME (NAME of your environment, else the secret NAME of sandbox-ai secrets), --env NAME=VALUE (a "
            "value that is no secret, kept in the definition) or --env NAME@SECRET (the secret SECRET)")
_privacy = None


def privacy_module():
    """privacy.py: the shapes of credentials its check knows (BUILTIN), so that none is kept as a plain value."""
    global _privacy
    if _privacy is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_privacy_for_mcp", HERE / "privacy.py")
        with LOADING:
            if _privacy is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _privacy = loaded
    return _privacy


def secret_looking(name, value):
    """Why NAME=VALUE looks like a secret, or None: a name that says so (GITHUB_TOKEN, BRAVE_API_KEY, DB_PASSWORD -
    split at "_", so MAX_TOKENS is none), or a value of a credential's shape (the privacy check's patterns)."""
    parts = [part for part in str(name).upper().split("_") if part]
    if SECRET_WORDS & set(parts) or any(pair in SECRET_PAIRS for pair in zip(parts, parts[1:])) or \
            any(part.endswith(SECRET_ENDINGS) for part in parts):
        return f"{name} is the name of a secret"
    for _key, regex, _severity, reason in privacy_module().BUILTIN:
        if re.search(regex, str(value)):
            return f"the value has the shape of a credential ({reason})"
    return None


def checked_env_value(name, value, where="--env"):
    """VALUE as the plain value of variable NAME: text of one line (no control character), at most ENV_VALUE_LIMIT
    characters, nothing that looks like a secret (secret_looking). ValueError says what is wrong and how a secret is
    kept instead."""
    if not isinstance(value, str):
        raise ValueError(f"{where} {name}: its value must be text")
    if len(value) > ENV_VALUE_LIMIT:
        raise ValueError(f"{where} {name}: its value is longer than {ENV_VALUE_LIMIT} characters")
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError(f"{where} {name}: its value must be one line, without control characters")
    reason = secret_looking(name, value)
    if reason:
        if where.startswith("--mcp-env "):  # a start's own variable (--mcp-env NAME:): its own option says how
            raise ValueError(f"{where} {name}: {reason}, and a secret is never kept as a plain value: keep it with "
                             f"sandbox-ai secrets set {name} and give {where}{name}@{name} (--mcp-env "
                             f"{where[len('--mcp-env '):]}{name}@SECRET for a secret of another name)")
        raise ValueError(f"{where} {name}: {reason}, and a secret is never kept as a plain value: keep it with "
                         f"sandbox-ai secrets set {name} and give --env {name} (or --env {name}@SECRET for a secret "
                         "of another name)")
    return value


def parse_env_spec(value, where="--env", check=True):
    """(NAME, kind, detail) of one --env value: NAME ("pass": your environment's NAME, else the secret NAME), NAME=VALUE
    ("value", the value checked: checked_env_value, unless not CHECK - the caller checks it) or NAME@SECRET ("secret",
    the secret's name). ValueError otherwise."""
    text = value if isinstance(value, str) else ""
    match = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]{0,63})(?:=(.*)|@([A-Za-z_][A-Za-z0-9_]{0,63}))?", text, re.S)
    if not match:
        raise ValueError(f"{where}: {ENV_HELP}; not {shown_value(value)}")
    name = match[1]
    if name in RESERVED_ENV:
        raise ValueError(f"{where} {name}: the server's start sets this variable itself")
    if match[3] is not None:
        return name, "secret", match[3]
    if match[2] is not None:
        return name, "value", checked_env_value(name, match[2], where) if check else match[2]
    return name, "pass", None


def check_variables(definition, where):
    """The variables of an image server's DEFINITION (env, env_optional, env_values, env_secrets) checked: names of
    variables (secrets' names too), plain values as checked_env_value takes them, each variable in one of them only,
    at most ENV_LIMIT, none the start sets itself. ValueError otherwise."""
    for key in ("env", "env_optional"):
        names = definition.get(key, [])
        if not isinstance(names, list) or not all(isinstance(v, str) and ENV_NAME.fullmatch(v) for v in names):
            raise ValueError(f"{where}: {key} must be a list of variable names")
    values, secrets = definition.get("env_values", {}), definition.get("env_secrets", {})
    if not isinstance(values, dict) or not all(isinstance(k, str) and ENV_NAME.fullmatch(k) for k in values):
        raise ValueError(f"{where}: env_values must be an object of NAME: VALUE (values that are no secret)")
    for name, value in values.items():
        checked_env_value(name, value, f"{where}: env_values")
    if not isinstance(secrets, dict) or not all(isinstance(k, str) and ENV_NAME.fullmatch(k) and isinstance(v, str)
                                                and ENV_NAME.fullmatch(v) for k, v in secrets.items()):
        raise ValueError(f"{where}: env_secrets must be an object of NAME: SECRET (the names of sandbox-ai secrets)")
    names = [*definition.get("env", []), *definition.get("env_optional", []), *values, *secrets]
    twice = sorted({name for name in names if names.count(name) > 1})
    if twice:
        raise ValueError(f"{where}: each variable once (env, env_optional, env_values or env_secrets), not "
                         f"{', '.join(twice)} twice")
    if len(names) > ENV_LIMIT:
        raise ValueError(f"{where}: at most {ENV_LIMIT} variables")
    reserved = sorted(RESERVED_ENV & set(names))
    if reserved:
        raise ValueError(f"{where}: the server's start sets {', '.join(reserved)} itself")


def variables_of(definition):
    """[{"name", "source": "env" | "optional" | "value" | "secret", "value" (a plain one), "secret" (its secret's
    name)}] of DEFINITION's variables: what `mcp list --json` and the app show."""
    found = [{"name": name, "source": "env"} for name in definition.get("env", [])]
    found += [{"name": name, "source": "optional"} for name in definition.get("env_optional", [])]
    found += [{"name": name, "source": "value", "value": value}
              for name, value in (definition.get("env_values") or {}).items()]
    found += [{"name": name, "source": "secret", "secret": secret}
              for name, secret in (definition.get("env_secrets") or {}).items()]
    return found


def with_variables(definition, given):
    """DEFINITION with the variables GIVEN ({NAME: (kind, detail)}, kind "pass" (required), "optional", "value" or
    "secret") in place of what it says of them. env stays (an older reader finds it); the other keys only when they
    hold something."""
    changed = {key: value for key, value in definition.items() if key not in ENV_KEYS}
    env = [n for n in definition.get("env", []) if n not in given]
    optional = [n for n in definition.get("env_optional", []) if n not in given]
    values = {n: v for n, v in (definition.get("env_values") or {}).items() if n not in given}
    secrets = {n: v for n, v in (definition.get("env_secrets") or {}).items() if n not in given}
    for name, (kind, detail) in given.items():
        if kind == "value":
            values[name] = detail
        elif kind == "secret":
            secrets[name] = detail
        elif kind == "optional":
            optional.append(name)
        else:
            env.append(name)
    changed["env"] = env
    for key, value in (("env_optional", optional), ("env_values", values), ("env_secrets", secrets)):
        if value:
            changed[key] = value
    return changed


def entry_variables(entry, specs, where="--env", declare_required=False):
    """{env, env_optional, env_values, env_secrets} of the --env values SPECS (parse_env_spec) for catalog ENTRY,
    whose "env" declares each variable it uses as {name, description, secret, required}: only those, each once, every
    required one. NAME of a required variable is required (env), of another one optional (env_optional: passed where
    there is one); NAME=VALUE is never taken for a secret one (its value comes from sandbox-ai secrets, never the
    file); NAME@SECRET names the secret it comes from."""
    declared = {v.get("name"): v for v in entry.get("env", []) if isinstance(v, dict) and isinstance(v.get("name"), str)}
    given, unknown = {}, []
    for spec in specs:
        name, kind, detail = parse_env_spec(spec, where, check=False)
        if name not in declared:
            unknown.append(name)
            continue
        if name in given:
            raise ValueError(f"{where} {name}: given twice")
        if kind == "value" and declared[name].get("secret"):
            raise ValueError(f"{where} {name}=...: {entry['name']} takes {name} as a secret, so its value is never "
                             f"kept in the definition: keep it with sandbox-ai secrets set {name} and give --env "
                             f"{name} (or --env {name}@SECRET)")
        if kind == "value":
            detail = checked_env_value(name, detail, where)
        if kind == "pass" and not declared[name].get("required"):
            kind = "optional"
        given[name] = (kind, detail)
    if unknown:
        raise ValueError(f"{entry['name']} does not use {', '.join(unknown)}"
                         + (f" (it takes {', '.join(declared)})" if declared else ""))
    missing = [n for n, v in declared.items() if v.get("required") and n not in given]
    if missing and declare_required:
        # (mcp add, user 2026-12-09: a preset's server out of the box) declared by its own name: read from your
        # environment, else from the secret of that name, when the server starts - a start without it says so then
        for name in missing:
            given[name] = ("pass", None)
        missing = []
    if missing:
        raise ValueError(f"{entry['name']} needs --env {missing[0]} (the variable is read from your environment, else "
                         f"from the secret {missing[0]} of sandbox-ai secrets, when the server starts; --env "
                         f"{missing[0]}@SECRET names another secret)")
    return with_variables({}, given)


def entry_env(entry, env):
    """The names of the variables ENV (--env values) for catalog ENTRY, checked as entry_variables checks them (the
    form before 0.1.95; add and set use entry_variables)."""
    found = entry_variables(entry, env)
    return [*found["env"], *found.get("env_optional", []), *found.get("env_values", {}), *found.get("env_secrets", {})]


_secrets = None


def secret_store_module():
    """secret_store.py (sandbox-ai secrets): where a variable's secret comes from."""
    global _secrets
    if _secrets is None:
        spec = importlib.util.spec_from_file_location("secret_store_for_mcp", HERE / "secret_store.py")
        with LOADING:
            if _secrets is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _secrets = loaded
    return _secrets


def secret_value(name):
    """The value of the secret NAME (sandbox-ai secrets), or None (none, or no store to read)."""
    try:
        return secret_store_module().get(name)
    except (OSError, ValueError):
        return None


def run_variables(name, definition, environ=None, secret=None, notes=None):
    """({variable: value} the containers of server NAME get, [problem]) from DEFINITION: env from ENVIRON (your
    environment) or the secret of its name, env_optional the same where there is one, env_values as they are,
    env_secrets from their secrets (SECRET: name -> value or None). A problem (a required variable without a value)
    says its fix; no value is ever said. A required one without a value that its catalog declares optional
    (catalog_optional: a definition of before 0.1.95) is left out, said in NOTES (a list) instead."""
    environ = os.environ if environ is None else environ
    secret = secret or secret_value
    found, problems = {}, []
    for variable in definition.get("env", []):
        value = environ.get(variable)
        value = value if value is not None else secret(variable)
        if value is None and catalog_optional(definition, variable):
            if notes is not None:
                notes.append(f"MCP server {name}: {variable} not set: left out (optional in the catalog); set it with "
                             f"sandbox-ai mcp set {name} --env {variable}=VALUE (with its other variables), or make it "
                             f"optional in the definition: sandbox-ai mcp set {name} --env {variable}")
            continue
        if value is None:
            problems.append(f"MCP server {name} needs the variable {variable}: set it, or keep it with sandbox-ai "
                            f"secrets set {variable}; a value that is no secret goes into its definition: sandbox-ai "
                            f"mcp set {name} --env {variable}=VALUE (with its other variables)"
                            + (f"; if its catalog declares it optional, sandbox-ai mcp set {name} --env {variable} "
                               "(with its other variables) makes it optional"
                               if isinstance(definition.get("catalog"), str) else ""))
            continue
        found[variable] = value
    for variable in definition.get("env_optional", []):
        value = environ.get(variable)
        value = value if value is not None else secret(variable)
        if value is not None:
            found[variable] = value
    found.update(definition.get("env_values") or {})
    for variable, source in (definition.get("env_secrets") or {}).items():
        value = secret(source)
        if value is None:
            problems.append(f"MCP server {name} takes {variable} from the secret {source}, which is not there: "
                            f"sandbox-ai secrets set {source}")
            continue
        found[variable] = value
    return found, problems


def run_definition(definition, passed):
    """DEFINITION as its containers run it: "env" the variables PASSED (each --env=NAME, the values in the bridge's
    environment, never on a command line), the other forms gone."""
    return {**{key: value for key, value in definition.items() if key not in ENV_KEYS}, "env": list(passed)}


# --- a start's own variables (--mcp-env), in an instance of its own --------------------------------------------------

def parse_start_env(value):
    """(NAME, VAR, kind, detail) of one --mcp-env NAME:VAR=VALUE or NAME:VAR@SECRET (parse_env_spec); ValueError says
    what is wrong."""
    name, colon, rest = str(value).partition(":")
    if not colon or not re.fullmatch(MCP_NAME_PATTERN, name) or not rest:
        raise ValueError(f"--mcp-env NAME:VAR=VALUE or NAME:VAR@SECRET (NAME: an MCP server), not {shown_value(value)}")
    variable, kind, detail = parse_env_spec(rest, f"--mcp-env {name}:")
    if kind == "pass":
        raise ValueError(f"--mcp-env {name}:{variable}: give its value (VAR=VALUE) or the secret it comes from "
                         "(VAR@SECRET)")
    return name, variable, kind, detail


def start_env(a):
    """{server: {VAR: (kind, detail)}} a start asks for (its --mcp-env, a later one for a variable over an earlier
    one)."""
    found = {}
    for value in getattr(a, "mcp_env", None) or []:
        name, variable, kind, detail = parse_start_env(value)
        found.setdefault(name, {})[variable] = (kind, detail)
    return found


# Variables that change what code a program runs: the loader's libraries (LD_*, macOS' DYLD_*), an interpreter's
# startup, options and module path, a shell's startup, the programs found on PATH. A value of one makes the server's
# sandbox run other code than its own - with a folder the agent can write mounted there (--mcp-mount), the agent's
# code, with the server's secrets and network. You choose it: set, with a warning; a preset passed on may not.
CODE_ENV = frozenset({"NODE_OPTIONS", "NODE_PATH", "PYTHONSTARTUP", "PYTHONPATH", "PYTHONHOME", "PYTHONUSERBASE",
                      "PYTHONINSPECT", "PERL5OPT", "PERL5LIB", "PERLLIB", "PERL5DB", "RUBYOPT", "RUBYLIB", "BASH_ENV",
                      "ENV", "PROMPT_COMMAND", "PATH", "JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS",
                      "CLASSPATH", "GCONV_PATH", "LUA_INIT", "LUA_PATH", "LUA_CPATH", "GIT_EXEC_PATH",
                      "DENO_DIR", "BUN_OPTIONS", "GODEBUG", "PHPRC", "PHP_INI_SCAN_DIR", "LOCPATH",
                      "GLIBC_TUNABLES", "NLSPATH", "MALLOC_CONF"})
CODE_ENV_PREFIXES = ("LD_", "DYLD_")


def code_variable(name):
    """Whether the variable NAME changes what code a program runs (CODE_ENV, LD_*, DYLD_*)."""
    return str(name) in CODE_ENV or str(name).startswith(CODE_ENV_PREFIXES)


def code_env_in(options, given=()):
    """["--mcp-env NAME:VAR", ...] of the --mcp-env values among OPTIONS (canonical, as on the command line) whose
    VAR changes what code runs (code_variable) - but a whole value the user GIVES (--preset-value) is theirs."""
    given, found = {str(value).strip() for value in given if value}, []
    for index, token in enumerate(options):
        flag, equals, value = str(token).partition("=")
        if flag != "--mcp-env":
            continue
        value = value if equals else (str(options[index + 1]) if index + 1 < len(options) else "")
        match = re.fullmatch(r"([^:]*):([A-Za-z_][A-Za-z0-9_]{0,63})(?:[=@].*)?", value, re.S)
        if match and code_variable(match[2]) and value.strip() not in given:
            found.append(f"--mcp-env {match[1]}:{match[2]}")
    return found


def code_env_warnings(a):
    """The warnings of the start A's --mcp-env variables that change what code runs in an MCP server's sandbox
    (code_variable): you chose them, so they are set - the warning names the risk. [] for a value that is not valid
    (start_problems says what is wrong with it)."""
    try:
        wanted = start_env(a)
    except ValueError:
        return []
    # (short enough to be relayed whole from a session's supervisor: sessions.RELAYED)
    return [f"--mcp-env {name}:{variable}: {variable} changes what code runs in the MCP server {name}'s sandbox: "
            "code in a folder the agent can write (a --mcp-mount) would run as the server, with its secrets and "
            "network; set as you chose it"
            for name, variables in wanted.items() for variable in variables if code_variable(variable)]


def with_start_env(name, definition, env):
    """DEFINITION with a start's own variables ENV ({VAR: (kind, detail)}) in place of its own: only an image
    server's (a command server's are its options' --env), never a helper's or a team's board."""
    if not env:
        return definition
    if "helper" in definition or name.startswith("team-"):
        raise ValueError(f"MCP server {name}: a helper's or a team's server takes no variables of its own "
                         "(--mcp-env); it runs with its lead's start")
    if "image" not in definition and "rootfs" not in definition:
        raise ValueError(f"MCP server {name} is defined with a command: its variables are the --env options of its "
                         "definition (sandbox-ai mcp list), not --mcp-env")
    # As mcp add -e NAME=VALUE: never a plain value for a variable the server takes from a secret (its definition's
    # env_secrets) - the value would be kept in the instance's definition and a saved board, whatever its name says.
    secret_ones = sorted(variable for variable, (kind, _) in env.items()
                         if kind == "value" and variable in (definition.get("env_secrets") or {}))
    if secret_ones:
        variable = secret_ones[0]
        raise ValueError(f"--mcp-env {name}:{variable}=...: {name} takes {variable} from the secret "
                         f"{definition['env_secrets'][variable]}, so its value is never kept as a plain value: give "
                         f"--mcp-env {name}:{variable}@SECRET (sandbox-ai secrets set SECRET)")
    return validated_image(with_variables(definition, env), f"--mcp-env {name}")


# --- a start's link of a server to one port of one service of that start (--mcp-service; mcp_link.py) -------------
#
# --mcp-service NAME:VAR=SERVICE:PORT: the server NAME gets VAR=127.0.0.1:PORT and at that address of its own container
# the port PORT of the start's service SERVICE - nothing else of the run. In an instance of the run alone (never shared
# with another start: its service is that run's), stopped when the run ends (stop_linked). Each connection goes
# through mcp_egress.py's guard, which opens the link before the server runs (docs/design/mcp-service-link.md).

LINK_HELP = ("--mcp-service NAME:VAR=SERVICE:PORT (NAME: an MCP server of this start, VAR: its variable that gets the "
             "address, SERVICE:PORT: a port of a --service of this start)")
SERVICE_NAME = r"[a-z0-9][a-z0-9-]{0,23}"  # (services.SERVICE_NAME)
LINK_RUN = LazyRegex(r"[A-Za-z0-9_.-]{1,80}")


def link_module():
    return egress_module().link_module()


def link_address(port):
    """The address a linked server reaches its service's PORT at: in its own container."""
    return f"127.0.0.1:{int(port)}"


def parse_start_service(value):
    """(NAME, VAR, SERVICE, PORT) of one --mcp-service NAME:VAR=SERVICE:PORT; ValueError says what is wrong. VAR is a
    plain variable: never one that changes what code runs, one of a secret's name, or one the server's start sets."""
    match = re.fullmatch(rf"({MCP_NAME_PATTERN}):([A-Za-z_][A-Za-z0-9_]{{0,63}})=({SERVICE_NAME}):([0-9]{{1,5}})",
                         str(value))
    if not match or not 0 < int(match[4]) < 65536:
        raise ValueError(f"{LINK_HELP}, not {shown_value(value)}")
    name, variable, service, port = match[1], match[2], match[3], int(match[4])
    where = f"--mcp-service {name}:{variable}"
    if code_variable(variable):
        raise ValueError(f"{where}: {variable} changes what code runs in the server: a link sets an address, give "
                         "the variable the server reads it from")
    if variable in RESERVED_ENV:
        raise ValueError(f"{where}: the server's start sets this variable itself")
    reason = secret_looking(variable, link_address(port))
    if reason:
        raise ValueError(f"{where}: {reason}; a link sets an address, give the variable the server reads it from")
    return name, variable, service, port


def start_links(a):
    """{server: {"variable", "service", "port"}} a start asks for (its --mcp-service): one link per server."""
    found = {}
    for value in getattr(a, "mcp_service", None) or []:
        name, variable, service, port = parse_start_service(value)
        wanted = {"variable": variable, "service": service, "port": port}
        if found.get(name, wanted) != wanted:
            raise ValueError(f"--mcp-service {name}: one link per server - exactly one port of one service")
        found[name] = wanted
    return found


def checked_service_link(value, where):
    """A definition's "service_link" (linked): {service, port, variable, run}, each checked."""
    if not isinstance(value, dict) or set(value) != {"service", "port", "variable", "run"} or \
            not isinstance(value["service"], str) or not re.fullmatch(SERVICE_NAME, value["service"]) or \
            isinstance(value["port"], bool) or not isinstance(value["port"], int) or not 0 < value["port"] < 65536 or \
            not isinstance(value["variable"], str) or not ENV_NAME.fullmatch(value["variable"]) or \
            not isinstance(value["run"], str) or not LINK_RUN.fullmatch(value["run"]):
        raise ValueError(f"{where}: service_link is {{service, port, variable, run}} of a start's --mcp-service")
    return value


def human_value(definition, a, name, variable):
    """Who set VARIABLE of server NAME already (the start's --mcp-env, the definition's own value or secret, or a
    required variable of yours), or None: the human's value wins over a link."""
    with contextlib.suppress(ValueError):
        if variable in start_env(a).get(name, {}):
            return f"--mcp-env {name}:{variable}"
    if variable in (definition.get("env_values") or {}) or variable in (definition.get("env_secrets") or {}) or \
            variable in (definition.get("env") or []):
        return f"its definition (sandbox-ai mcp set {name} --env ...)"
    return None


def link_where(name, wanted):
    """The --mcp-service value of server NAME's WANTED link, as problems name it."""
    return f"--mcp-service {name}:{wanted['variable']}={wanted['service']}:{wanted['port']}"


def endpoint_link_problem(where, name, definition):
    """Why server NAME, reached at its endpoint (Burp's host mode, an endpoint entry's machine of yours), takes no
    --mcp-service link: no container of it runs here."""
    return (f"{where}: MCP server {name} is reached at its endpoint ({definition['endpoint']}), on this host or a "
            "machine of yours: it runs no container here, so there is nothing to link; the relay reaches exactly "
            "that address and port")


def linked(name, a, definition):
    """(DEFINITION as the start A runs it with its link, the link or None, a note or None) of server NAME: VAR set to
    the link's address and "service_link" (the run's) - unless the human set VAR (human_value: then no link, said)."""
    wanted = start_links(a).get(name)
    if not wanted or "service_link" in definition:
        return definition, definition.get("service_link"), None
    if "endpoint" in definition:
        raise ValueError(endpoint_link_problem(link_where(name, wanted), name, definition))
    variable = wanted["variable"]
    who = human_value(definition, a, name, variable)
    if who:
        return definition, None, (f"MCP server {name}: {variable} is set by {who}, which wins: its link to "
                                  f"{wanted['service']}:{wanted['port']} (--mcp-service) is not made")
    run = getattr(a, "run_id", None)
    if not isinstance(run, str) or not LINK_RUN.fullmatch(run):
        raise ValueError(f"--mcp-service {name}: a link is made for a start that runs (it has no run yet)")
    changed = linked_network(with_variables(definition, {variable: ("value", link_address(wanted["port"]))}),
                             getattr(a, "mode", None))
    found = {"service": wanted["service"], "port": wanted["port"], "variable": variable, "run": run}
    return validated_image({**changed, "service_link": found}, f"--mcp-service {name}"), found, None


OPENED_KEYS = ("allow_private", "allow_tcp", "allow_hosts")


def linked_network(definition, mode=None):
    """DEFINITION's network for a start that links it to a service of its own (--mcp-service): the link and what you
    released for it, never more - egress-all, allowlist and lan become targets for that start (its own setting stays
    for every other start); in the security mode high the link alone (no network of its own). docs/design/
    mcp-service-link.md."""
    network = network_value(definition.get("network", "none"))
    if network == "none":
        return definition
    if mode == "high":
        return {**{key: value for key, value in definition.items()
                   if key not in ("hosts", *OPENED_KEYS, "vpn")}, "network": "none"}
    if network in ("full", "internet", "allowlist", "lan"):
        return {**{key: value for key, value in definition.items() if key != "hosts"}, "network": "targets"}
    return definition


def link_network_text(name, own, mode=None):
    """What a start says of the network of server NAME (OWN: its definition as defined) that it links to a service:
    what it reaches beside the link for this start."""
    network = network_value(own.get("network", "none"))
    if network == "none":
        return "no network of its own"
    if mode == "high":
        return (f"no network of its own for this start (the security mode high: the link alone; its own "
                f"{network_word(network)} stays for its other starts)")
    shown = network_label(linked_network(own, mode))
    if network in ("full", "internet", "allowlist", "lan"):
        return (f"beside it only what you released, {shown} - for this start (its own {network_word(network)} stays "
                "for its other starts)")
    return f"beside it {shown}"


def linked_instance(name, digest, run):
    """NAME.HASH of the instance of server NAME linked for the run RUN alone."""
    return own_instance(name, f"{digest}|service-link:{run}")


def link_problems(a, names, servers):
    """[problem] of the start A's --mcp-service links that its MCP servers' definitions decide (its services' part
    is the launcher's: check_mcp_services): a server of the start, an image server's Podman form (not a command
    server, a helper, a team's board, Bubblewrap, a server reached at its endpoint), not behind a VPN (its own or the
    start's, where it has network)."""
    try:
        links = start_links(a)
    except ValueError as exc:
        return [str(exc)]
    problems = []
    for name, wanted in links.items():
        where = link_where(name, wanted)
        definition = servers.get(name)
        if name not in names:
            problems.append(f"{where}: this start does not use the MCP server {name} (--mcp {name})")
        elif definition is None:
            continue  # (unknown: said by the start's own check)
        elif "helper" in definition or name.startswith("team-"):
            problems.append(f"{where}: a helper's or a team's server takes no link; it runs with its lead's start")
        elif "image" not in definition and "rootfs" not in definition:
            problems.append(f"{where}: MCP server {name} is defined with a command, whose sandbox has a firewall of "
                            "its own; a link is for an image server's containers")
        elif "endpoint" in definition:
            problems.append(endpoint_link_problem(where, name, definition))
        elif server_engine(definition, a) != "podman":
            problems.append(f"{where}: MCP server {name} runs under Bubblewrap here; a link is made for its Podman "
                            "containers (sandbox-ai mcp add ... --backend podman)")
        else:
            reaches, own = network_of(definition)
            if reaches and (own or getattr(a, "vpn", None)):
                problems.append(f"{where}: MCP server {name} reaches the network behind a VPN ({own or a.vpn}): "
                                "its connections share the VPN container's network namespace, where one "
                                "connection's port cannot be kept to it; a link is not made behind a VPN")
    return problems


def linked_instances(run):
    """The running instances linked for the run RUN alone (their state's "linked_run")."""
    root = state_dir("x").parent
    try:
        names = sorted(path.name for path in root.iterdir() if path.is_dir() and not path.is_symlink())
    except OSError:
        return []
    return [name for name in names if re.fullmatch(INSTANCE_PATTERN, name) and
            load_state(name).get("linked_run") == run and status(name) == "running"]


def stop_linked(run, timeout=30):
    """When the run RUN ends: every server linked to one of its services is stopped (it served that run alone, and
    its service is gone). Returns their names; one that cannot be stopped is said, the others stopped all the same."""
    stopped = []
    for name in linked_instances(run):
        try:
            with server_lock(name):
                stop_locked(name, timeout, quiet=True)
            stopped.append(name)
        except (OSError, ValueError) as exc:
            LOG.warning("mcp", f"{name}: linked to a service of the run {run}, which ends; it could not be stopped",
                        exc)
            print(f"agent-sandbox: MCP server {name} could not be stopped ({exc}); its link reaches nothing without "
                  f"the run {run} (sandbox-ai mcp stop {name})", file=sys.stderr)
    return stopped


def server_of(instance):
    """The server an instance is of: NAME of NAME.HASH, NAME itself."""
    return instance.split(".", 1)[0]


def instance_of(a, name):
    """The instance of server NAME the start A reaches: the one its check chose (a.mcp_instances: start_instance, an
    instance of its own where NAME runs with another definition), else instance_for its --mcp-limits, --mcp-mount and
    --mcp-env; NAME without them."""
    chosen = (getattr(a, "mcp_instances", None) or {}).get(name)
    if isinstance(chosen, str) and re.fullmatch(INSTANCE_PATTERN, chosen) and server_of(chosen) == name:
        return chosen
    with contextlib.suppress(ValueError):
        if name in start_links(a):  # (linked: the run's own instance)
            return start_definition(name, a)[0]
    limits, mounts = start_change(a, name)
    env = start_env(a).get(name)
    servers = {**definitions(getattr(a, "project_document", None)), **(getattr(a, "helper_definitions", None) or {})}
    if name not in servers:
        return name
    mounts = start_folders(a, name, servers[name], mounts)  # (the start's workspace: an instance of that workspace's)
    if not limits and not mounts and not env:
        return name
    return instance_for(name, servers[name], limits, mounts, env)[0]


def instances(name, include_stopped=False):
    """The instances of server NAME with state here (NAME and its NAME.HASH), running ones only unless
    INCLUDE_STOPPED; NAME first."""
    found = [name] if include_stopped or status(name) == "running" else []
    try:
        directories = sorted(path.name for path in state_dir(name).parent.iterdir()
                             if path.name.startswith(name + ".") and path.is_dir() and not path.is_symlink())
    except OSError:
        directories = []
    for instance in directories:
        if re.fullmatch(INSTANCE_PATTERN, instance) and server_of(instance) == name and \
                (include_stopped or status(instance) == "running"):
            found.append(instance)
    return found


def limits_text(limits):
    """'2g, 2 CPUs, 512 processes' of LIMITS ({memory, cpus, pids}; "none": no limit), '-' for none."""
    if not limits:
        return "-"
    parts = []
    for key, unit in (("memory", ""), ("cpus", " CPUs"), ("pids", " processes"), ("tmp", "")):
        if key in limits:
            value = limits[key]
            parts.append(f"no {key} limit" if value == "none" else f"/tmp {value}" if key == "tmp" else
                         f"{value}{unit}")
    return ", ".join(parts) or "-"


_rootfs = None


def rootfs_module():
    global _rootfs
    if _rootfs is None:
        spec = importlib.util.spec_from_file_location("mcp_rootfs_for_mcp", HERE / "mcp_rootfs.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _rootfs is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _rootfs = loaded
    return _rootfs


_burp = None


def burp_module():
    """burp.py (Burp Suite's two modes: its definition, the extension jar, the endpoint check), loaded once."""
    global _burp
    if _burp is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_burp_for_mcp", HERE / "burp.py")
        with LOADING:
            if _burp is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _burp = loaded
    return _burp


_endpoints = None


def endpoints_module():
    """endpoints.py (the servers reached at their endpoint on a machine of yours: x64dbg's plugin), loaded once."""
    global _endpoints
    if _endpoints is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_endpoints_for_mcp", HERE / "endpoints.py")
        with LOADING:
            if _endpoints is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _endpoints = loaded
    return _endpoints


def endpoint_listening(url, timeout=1.0, lan=False):
    """Whether something accepts a TCP connection at the host and port of the endpoint URL (a quick look, no MCP)."""
    import socket
    try:
        host, port, _path = burp_module().http_module().checked_url(url, lan=lan)
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


def is_endpoint(definition):
    """Whether DEFINITION is reached at its endpoint from this host (mcp_http.py), not run as a container."""
    return isinstance(definition, dict) and "endpoint" in definition


def entry_rootfs(entry, read=None):
    """The definition's "rootfs" for catalog ENTRY: its archive fetched, checked against the SHA-256 the signed
    catalog gives and unpacked (rootfs_module), with the entry's entrypoint, user, workdir and environment."""
    given = entry.get("rootfs")
    if not isinstance(given, dict) or not isinstance(given.get("url"), str):
        raise ValueError(f"{entry.get('name')}: the catalog has no rootfs for Bubblewrap yet (use Podman)")
    module = rootfs_module()
    rootfs = {"path": str(module.rootfs_dir(str(given.get("sha256")))), "sha256": given["sha256"],
              "entrypoint": given.get("entrypoint"), "user": given.get("user", 65534),
              "workdir": given.get("workdir", "/tmp"), "env": given.get("env", {})}
    module.validated(rootfs, entry.get("name"))
    module.install(given["url"], given["sha256"], read)
    return rootfs


def check_image_policy(name, definition):
    """An image server runs podman itself, outside the launcher: the administrator's policy is applied here. A
    server with network acts for the agent past its firewall and proxy, so mcp_network none (or a network
    ceiling, allow_within) refuses it. require_vpn holds for a server with network as for an agent; a policy
    that forbids --vpn forbids a server's VPN too."""
    l = launcher()
    policy = l.load_policy()
    network = definition.get("network", "none")  # (full, allowlist, lan: each reaches the network)
    if network != "none" and \
            (policy.get("mcp_network", "full") == "none" or policy.get("allow_within") is not None):
        raise ValueError(f"MCP server {name}: network {network} is not allowed by the administrator's policy "
                         f"({l.POLICY_FILE})")
    required, vpn = policy.get("require_vpn", False), definition.get("vpn")
    if network != "none" and required and \
            (not vpn or (isinstance(required, list) and vpn not in required)):
        raise ValueError(f"MCP server {name}: the administrator's policy requires a VPN for network {network}"
                         + (f" ({', '.join(required)})" if isinstance(required, list) else "")
                         + f" ({l.POLICY_FILE}); add one with: sandbox-ai mcp add ... --vpn PROFILE")
    if vpn and any(entry.split("=", 1)[0] == "--vpn" for entry in policy.get("forbid", [])):
        raise ValueError(f"MCP server {name}: --vpn is not allowed by the administrator's policy ({l.POLICY_FILE})")


def check_image_mounts(name, definition, remember=True, warn=None):
    """The host folders of an image server - yours: `mcp add|set --mount`, the project file you trusted - pass the
    launcher's host-path policy, read-only or not, as a --mount does (agent_sandbox.check_given_path): no symlink a
    sandbox may have planted on the way (refused: not your choice); a folder of your sockets or a tree with a live
    socket, a file system of the kernel's own, sandbox-ai's own folders, a private location, a folder of the VPNs'
    keys, one inside a tree an agent can write (it could swap the folder for a link: each connection checks it is
    still the one it was) - given, with a warning (WARN(text), default: the launcher's warner). Their rw folders join
    the registry (with REMEMBER: the server's start; `mcp add|set` and a start's first check only check)."""
    l = launcher()
    before = l.exposed_before()
    writable = []
    vpn = l.load_vpn_module()
    for mount in definition.get("mounts", []):
        if mount["host"] in FOLDER_MARKERS:
            continue  # (the start's workspace, the session's folders: checked as its start resolves them, start_folders)
        if is_session_folder(mount["host"]):
            continue  # (made by sandbox-ai for this session's server alone, exchange_base)
        host = os.path.expanduser(mount["host"])
        option = f"MCP server {name}: mount {mount['target']}"
        vpn.check_paths([host], option, warn=warn)
        l.check_planted(host, option, before)
        resolved = Path(host).resolve()
        for tree in before:
            if tree in resolved.parents:
                l.warner(warn)(f"{option}: {resolved} lies inside {tree}, which a sandbox can write: an agent there "
                               "can change what the server keeps in it, or replace the folder with a link (a "
                               "connection is refused then); a folder of its own is safer")
                break
        # As a --mount gets, whatever its mode (the container runs as root, you): a folder of sockets, a file system
        # of the kernel's own, a tree with a live socket, sandbox-ai's own folders, a private location - each said.
        # (its own folder, made by sandbox-ai for it alone, is no risk you chose: not said as sandbox-ai's own folder)
        # (a workspace's own one below it, start_folders, is so too: journeys round 1, warned at every start)
        # (2026-11-29, a HOME reached through a link, on another disk: the folder was compared as
        # named, the path checked as resolved, and every start said it of smali's own /out. Now: the data directory
        # as it resolves - taken as it is, it may be your link to another disk - and below it exactly the parts
        # sandbox-ai makes, never through a link: managed_folder. A link planted below resolves elsewhere: said.)
        managed = managed_folder(name, mount["target"], mount["host"])
        own = [managed] if managed is not None else []
        l.check_given_path(resolved, option, mount.get("mode", "ro") == "rw", own=own, warn=warn)
        if mount.get("mode", "ro") == "rw":
            writable.append(resolved)
    if writable and remember:
        l.remember_exposed(None, writable)


def folder_warnings(name, definition):
    """[text] of what the launcher says of the host folders an image server's DEFINITION mounts that are yours (check_image_mounts: `/`,
    your HOME or a folder that holds it, sandbox-ai's own folders, sockets, `/tmp`, a tree the agent can write): the red
    line of the server's row in the app and the web interface, `mcp show`, where the human sees it - not only the
    launcher's log. A folder that is the session's, the server's own, or one of the markers says nothing; [] for
    a definition without such a folder or where the check cannot run."""
    mounts = [mount for mount in (definition.get("mounts") or []) if isinstance(mount, dict)
              and isinstance(mount.get("host"), str) and mount["host"] not in FOLDER_MARKERS
              and not is_session_folder(mount["host"]) and managed_folder(name, mount.get("target"), mount["host"]) is None]
    if not mounts:
        return []
    found = []
    try:
        check_image_mounts(name, {**definition, "mounts": mounts}, remember=False, warn=found.append)
    except (ValueError, OSError, RuntimeError, AttributeError) as exc:
        found.append(str(exc))
    return [shown_text(text)[:600] for text in dict.fromkeys(found)]


def unbound_host(mount):
    """The host folder of MOUNT as given (~ expanded); ValueError for the start's workspace that no start bound
    (start_folders binds it): never run with the marker, never with a folder it would resolve to."""
    host = os.path.expanduser(str(mount.get("host")))
    if mount.get("host") in FOLDER_MARKERS or not os.path.isabs(host):
        raise ValueError(f"the folder {mount.get('target')} is the start's workspace or a folder of its session, "
                         "bound only for a start: this server runs for a start that uses it (--mcp NAME, mcp start "
                         "NAME --for START)")
    return host


def mounted_host(mount):
    """The host folder of MOUNT as the server's container is given it: resolved (a folder of yours may be a link of
    yours) - but a folder of the session (is_session_folder) never through a link in its last place. That place is in
    the folder the agent has as /mcp: a link to a folder of the host put there between the folder's making and the
    server's start was resolved, recorded (mount_records) and mounted as the server's /work (review 0.2.80 f).
    ValueError where it is a link or no folder."""
    host = unbound_host(mount)
    if not is_session_folder(host):
        return Path(host).resolve()
    path = Path(host).parent.resolve() / Path(host).name
    try:
        info = os.lstat(path)
    except OSError as exc:
        raise ValueError(f"the folder {mount.get('target')} ({path}, a folder of the session) is not there: "
                         f"{exc.strerror or exc}") from None
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"the folder {mount.get('target')} ({path}, a folder of the session) is a link or no folder - "
                         "something put it there after sandbox-ai made the folder; remove it (sandbox-ai never follows "
                         "it)")
    return path


def mount_records(definition):
    """[{"path", "dev", "ino"}] of an image server's host folders, as image_command mounts them (mounted_host; the
    folder itself, never what a link in its place names)."""
    records = []
    for mount in definition.get("mounts", []):
        path = mounted_host(mount)
        info = os.lstat(path)
        if stat.S_ISLNK(info.st_mode):
            raise ValueError(f"the folder {mount.get('target')} ({path}) has become a link")
        records.append({"path": str(path), "dev": info.st_dev, "ino": info.st_ino})
    return records


TOR_USERS = {"950", "debian-tor", "tor", "_tor", "toranon"}


_ssh_keys = None


def ssh_keys_module():
    """ssh_keys.py (sandbox-ai ssh-keys): the SSH keys' servers' image fix and the variables of their start."""
    global _ssh_keys
    if _ssh_keys is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_ssh_keys_for_mcp", HERE / "ssh_keys.py")
        with LOADING:
            if _ssh_keys is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _ssh_keys = loaded
    return _ssh_keys


_services = None


def services_module():
    """services.py, loaded once: its image_file reads a file of an image (image_passwd)."""
    global _services
    if _services is None:
        spec = importlib.util.spec_from_file_location("services_for_mcp", HERE / "services.py")
        with LOADING:
            if _services is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _services = loaded
    return _services


def image_passwd(image, run=None):
    """The text of IMAGE's /etc/passwd, read without running anything of the image - as services.image_file reads
    every file of an image nobody reviewed: a container created (never started) without network, the file copied
    out of it as a tar stream read only up to 1 MiB and a header's slack (services.copy_bounded), only one regular
    file taken, the container removed. None when it cannot be read. RUN(command): podman's runner (tests)."""
    runner = None if run is None else (lambda argv, **_kwargs: run(argv))
    return services_module().image_file(image, "/etc/passwd", ["podman"], run=runner)


def passwd_uid(text, user):
    """The uid of USER in the passwd TEXT as the container engine reads it (Go's user package: each line trimmed,
    the first match), or None."""
    for line in (text or "").splitlines():
        fields = line.strip().split(":")
        if len(fields) >= 3 and fields[0].strip() == user:
            try:
                return int(fields[2].strip())
            except ValueError:
                return None
    return None


def check_tor_image_user(name, image, inspect=None, passwd=None):
    """An image server behind a tor profile must not run as tor's own user: the kill switch lets that user's
    packets out past Tor (it shares the VPN container's network namespace). The container cannot become it
    (--cap-drop=ALL, no-new-privileges), so only the image's configured user counts: refused when it is tor's
    uid, one of the usual names for it, or a name the image's own /etc/passwd (PASSWD: its text, read with
    image_passwd) gives that uid; and refused when the uid of a name cannot be found (it could be tor's)."""
    inspect = inspect or (lambda: subprocess.run(["podman", "image", "inspect", "--format", "{{.Config.User}}", image],
                                                 capture_output=True, text=True, timeout=30))
    # A user that cannot be told is refused (it could be tor's): an inspect that failed or timed out (a busy Podman)
    # never lets the server go behind Tor unchecked.
    try:
        result = inspect()
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"MCP server {name}: sandbox-ai cannot tell which user its image runs as (podman image "
                         f"inspect: {exc}); behind a tor profile it must know (tor's own uid would pass the kill "
                         "switch): try again") from None
    if result.returncode != 0:
        said = (result.stderr or "").strip()[-300:] or f"exit status {result.returncode}"
        raise ValueError(f"MCP server {name}: sandbox-ai cannot tell which user its image runs as (podman image "
                         f"inspect {image}: {said}); behind a tor profile it must know. Is the image there? Add it "
                         f"again: sandbox-ai mcp add")
    user = (result.stdout or "").strip().split(":", 1)[0]
    refused = (f"MCP server {name}: its image runs as {user!r}, the user tor's kill switch lets out past Tor; it "
               "cannot go behind a tor profile (use an image with another user)")
    if user in TOR_USERS:
        raise ValueError(refused)
    tor_uid = int(launcher().load_vpn_module().runtime().TOR_UID)
    if re.fullmatch(r"[+-]?[0-9]+", user):  # a number as the engine reads it: "0950" is 950
        if int(user) == tor_uid:
            raise ValueError(refused)
        return
    if not user or user == "root":
        return
    text = passwd() if passwd is not None else image_passwd(image)
    uid = passwd_uid(text, user)
    if uid is None:
        raise ValueError(f"MCP server {name}: its image runs as {user!r}, whose uid its /etc/passwd does not say; "
                         "behind a tor profile the uid must be known (tor's own, 950, would pass the kill switch)")
    if uid == tor_uid:
        raise ValueError(refused.replace(f"{user!r}", f"{user!r} (uid {uid})", 1))


def tor_environment():
    """What a program behind Tor is told (an MCP server's container, a command server's or agent's sandbox): that it
    runs behind Tor, and the network tor maps .onion names into (its VirtualAddrNetworkIPv4); never set otherwise."""
    return launcher().load_vpn_module().tor_environment()


LIMIT_FLAGS = {"memory": "--memory", "cpus": "--cpus", "pids": "--pids"}  # (as a start's options name them)


def unenforced_limits():
    """([memory, cpus, pids: those of an image server's container that rootless Podman cannot set on this host], why
    or None), decided as for the agent's own pod (agent_sandbox.enforced_limits), a service's (services.enforceable)
    and a Bubblewrap server's scope (mcp_rootfs.limits_prefix): without a systemd user session Podman runs on
    cgroupfs, which sets none; else a controller systemd does not delegate to this user cannot be set (unknown: all
    asked for). On a Mac podman machine's VM sets them (its own systemd)."""
    if sys.platform != "linux":
        return [], None
    l = launcher()
    if not l.user_manager_running():
        return list(LIMIT_KEYS_ORDER), ("no systemd user session (rootless Podman runs on cgroupfs, which sets no "
                                        "limits; `loginctl enable-linger` or a desktop login provides one)")
    controllers = l.delegated_controllers()
    if controllers is None:
        return [], None
    names = getattr(l, "CGROUP_CONTROLLERS", {"memory": "memory", "cpus": "cpu", "pids": "pids"})
    missing = [key for key in LIMIT_KEYS_ORDER if names.get(key) not in controllers]
    if not missing:
        return [], None
    return missing, (f"the {', '.join(names[key] for key in missing)} controller{'s are' if len(missing) > 1 else ' is'} "
                     "not delegated to your user (systemd: Delegate=yes in user@.service; see sandbox-ai doctor)")


LIMIT_KEYS_ORDER = ("memory", "cpus", "pids")


def unenforced_text(name):
    """"MCP server NAME: its limits --memory ... are not enforced here (WHY)" or None (unenforced_limits)."""
    missing, why = unenforced_limits()
    if not missing:
        return None
    flags = [LIMIT_FLAGS[key] for key in missing]
    listed = flags[0] if len(flags) == 1 else ", ".join(flags[:-1]) + " and " + flags[-1]
    return (f"MCP server {name}: its limit{'s' if len(flags) > 1 else ''} {listed} "
            f"{'are' if len(flags) > 1 else 'is'} not enforced here ({why}); its /tmp stays bounded")


def image_command(plan, engine="podman"):
    """The podman command that runs one instance of an image server (one per connection), from its network PLAN
    (server_network: the definition - an instance's with its limits - and its one network option). The network
    option comes from the plan alone."""
    definition, network = checked_plan(plan, "image")
    limits = default_limits(definition)
    flags = [flag.replace(",size=64m,", f",size={limits['tmp']},") if flag.startswith("--tmpfs=/tmp:") else flag
             for flag in RUN_FLAGS]
    # --init is the host's catatonit as PID 1 (it holds the MCP pipes at /proc/1/fd and reaps the server's children):
    # not where the server is PID 1 itself ("pid1": "server"), not where the host has none and the image's ENTRYPOINT
    # is an init of its own; refused where neither is there (image_init).
    if not image_init(plan.get("server") or "?", definition):
        flags.remove("--init")
    if definition.get("tmp_exec") is True:  # (its signed entry: helpers it runs from /tmp; nosuid, nodev stay)
        flags = [flag.replace(",noexec,", ",exec,") if flag.startswith("--tmpfs=/tmp:") else flag for flag in flags]
    # Only the limits rootless Podman can set here (unenforced_limits): one it cannot set makes it refuse the
    # container, and every connection ended before the server could answer (the user, 2026-11-23).
    skipped = unenforced_limits()[0]
    command = [engine, "run", *flags, *([f"--pids-limit={limits['pids']}"] if "pids" not in skipped else []),
               *([f"--memory={limits['memory']}"] if "memory" not in skipped else [])]
    if "cpus" not in skipped:
        # Never more than this host has: Podman refuses that (a catalog's 2 on a machine with one CPU).
        command.append(f"--cpus={min(float(limits['cpus']), float(os.cpu_count() or 1)):g}")
    command.append(network)
    if plan.get("vpn") and plan.get("vpn_type") == "tor":
        # Behind Tor (and only there): the server is told so, and which addresses tor gives .onion names, so that a
        # fetcher that refuses private targets takes those (an onion service) and says why it refuses others.
        command += [f"--env={key}={value}" for key, value in tor_environment().items()]
    for name in definition.get("env", []):
        command.append(f"--env={name}")  # the value comes from the environment, never the command line
    if definition.get("mounts"):
        command.append("--user=0:0")  # the mounted files belong to you, who are root in rootless podman
        for mount in definition["mounts"]:
            host = mounted_host(mount)
            # `bind`, not Podman's default rbind: what is mounted below the folder (/proc, /sys, /dev, another disk) never
            # comes along (security report M1, 2026-12-13: a server given the host's / had all of it recursively)
            command.append(f"--volume={host}:{mount['target']}:{mount.get('mode', 'ro')},bind")
    egress = plan.get("egress") or {}
    if egress.get("kind") in egress_module().PINNED:
        # Its names: only its pinned hosts (the guard, or its VPN container, writes them before each connection).
        command.append(f"--volume={egress['hosts_file']}:/etc/hosts:ro")
    if egress.get("kind") == "session":
        # Its only resolver: the stub the guard's watch runs in its namespace (mcp_session_egress.py).
        command.append(f"--dns={egress_module().SESSION_DNS}")
    return [*command, definition["image"]]


def read_source(source, fetch=None):
    """The bytes of SOURCE: an https URL or a file (at most CATALOG_LIMIT + 1)."""
    if source.startswith("https://"):
        return (fetch or fetch_catalog)(source)
    return Path(os.path.expanduser(source)).read_bytes()[:CATALOG_LIMIT + 1]


CATALOG_SECONDS = 60  # seconds a catalog's whole download may take (its socket waits 30 s for each piece)


def fetch_catalog(url, seconds=None, opener=None):
    """The bytes of the catalog at URL (at most CATALOG_LIMIT + 1), closed after: one deadline for the whole
    download - a server that drips a byte every few seconds held `mcp catalog` (and the app's page) for as long as it
    liked, the socket's timeout being that of each read - TimeoutError when it is over. A redirect to plain http is
    refused (the signature protects a signed catalog only). OPENER: urllib's, with its own TLS context."""
    return rootfs_module().read_https(url, CATALOG_LIMIT, timeout=30, opener=opener,
                                      seconds=CATALOG_SECONDS if seconds is None else seconds)


_keys = None


def release_keys():
    global _keys
    if _keys is None:
        spec = importlib.util.spec_from_file_location("release_keys_for_mcp", HERE / "release_keys.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _keys is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _keys = loaded
    return _keys


def catalog_signature(source, data, fetch=None, keys=None):
    """{"state": "good", "signer": FINGERPRINT} when SOURCE.sig is an SSH signature over DATA by a key of
    sandbox/mcp-signers (namespace sandbox-ai-mcp), {"state": "unsigned"|"bad", "reason"} otherwise. The signature
    says the catalog's servers were built from their pinned sources, audited and checked with sandbox-ai under
    Podman and Bubblewrap; it covers every image digest and rootfs hash in it."""
    k = release_keys()
    try:
        trusted = k.load(ring=k.MCP) if keys is None else keys
    except ValueError as exc:
        return {"state": "bad", "reason": str(exc)}
    try:
        signature = read_source(source + ".sig", fetch)
    except Exception:  # noqa: BLE001 - not there, not reachable: unsigned, which add refuses unless asked
        return {"state": "unsigned", "reason": f"{source}.sig cannot be read"}
    if not trusted:
        return {"state": "unsigned", "reason": f"no MCP signing key is trusted yet ({k.MCP['signers']})"}
    try:
        verdict, detail = k.verify(data, signature, trusted, ring=k.MCP, what="catalog.json")
    except RuntimeError as exc:  # no ssh-keygen
        return {"state": "unsigned", "reason": str(exc)}
    return {"state": "good", "signer": detail} if verdict == "good" else {"state": "bad", "reason": detail}


def read_catalog(source, fetch=None, signature=False):
    """Entries of an MCP catalog (axross-mcp-catalog schema, version 1) from a file or https URL; with SIGNATURE
    (entries, catalog_signature)."""
    data = read_source(source, fetch)
    if len(data) > CATALOG_LIMIT:
        raise ValueError(f"{source}: larger than {CATALOG_LIMIT >> 20} MiB")
    try:
        document = json.loads(data)
    except (ValueError, RecursionError):
        raise ValueError(f"{source}: not JSON") from None
    if not isinstance(document, dict) or document.get("schema") != "axross-mcp-catalog" or \
            document.get("version") != 1 or not isinstance(document.get("entries"), list):
        raise ValueError(f"{source}: not an MCP catalog (schema axross-mcp-catalog, version 1)")
    entries = [entry for entry in document["entries"] if well_formed(entry)]
    return (entries, catalog_signature(source, data, fetch)) if signature else entries


def well_formed(entry):
    """A catalog ENTRY whose fields have the types the listing and `mcp add` read: a name, texts where texts are
    expected, lists of texts or objects (a list as a name, or a number as its hosts, ended `mcp catalog` and
    `mcp add` with a traceback for every catalog). One that is not is left out."""
    def texts(value):
        return isinstance(value, list) and all(isinstance(item, str) for item in value)

    def objects(value, key):
        return isinstance(value, list) and all(isinstance(item, dict) and isinstance(item.get(key), str)
                                               for item in value)
    return isinstance(entry, dict) and isinstance(entry.get("name"), str) \
        and all(isinstance(entry[key], str) for key in ("id", "title", "kind", "image", "digest", "network")
                if entry.get(key) is not None) \
        and texts(entry.get("hosts", [])) and objects(entry.get("mounts", []), "target") \
        and objects(entry.get("env", []), "name") and isinstance(entry.get("limits", {}), dict)


def read_sidecar(source, signature, fetch=None):
    """({name: rootfs entry}, {name: limits}, problem or None) of rootfs.json beside catalog SOURCE: sandbox-ai's own
    part of the catalog - the Bubblewrap form of the servers (archive URL, SHA-256, entrypoint, user, workdir, env)
    and, optionally, the limits a server needs ("limits": {NAME: {"memory": "2g", "cpus": 2, "pids": 512}}, which
    `mcp add` takes). A file of its own, since axross reads the catalog and takes no keys it does not know; signed like
    it (rootfs.json.sig). Used only when its signature is as good as the catalog's: a signed catalog takes only a
    signed rootfs.json."""
    if not source.endswith("catalog.json"):
        return {}, {}, None
    path = source[:-len("catalog.json")] + "rootfs.json"
    try:
        data = read_source(path, fetch)
    except Exception:  # noqa: BLE001 - no rootfs.json: the catalog's servers are for Podman only
        return {}, {}, None
    own = catalog_signature(path, data, fetch)
    if own["state"] == "bad" or signature["state"] == "good" and own["state"] != "good":
        return {}, {}, f"{path}: not used ({own.get('reason', 'not signed like its catalog')})"
    try:
        document = json.loads(data)
    except (ValueError, RecursionError):
        return {}, {}, f"{path}: not JSON"
    if not isinstance(document, dict) or document.get("version") != 1 or not isinstance(document.get("rootfs"), dict):
        return {}, {}, f"{path}: expected {{\"version\": 1, \"rootfs\": {{NAME: ...}}}}"
    limits = document.get("limits") if isinstance(document.get("limits"), dict) else {}
    return ({name: entry for name, entry in document["rootfs"].items() if isinstance(entry, dict)},
            {name: entry for name, entry in limits.items() if isinstance(entry, dict)}, None)


LOCAL_CATALOGS_VARIABLE = "SANDBOX_AI_LOCAL_CATALOGS"  # =1: the copies in sandbox-ai's own tree (development);
# =FOLDER (absolute): the checkouts FOLDER/sandbox-ai-mcp and FOLDER/axross-mcp-hub (a catalog's own git checkout, which
# mcp add --build builds a pending entry from, at its commit)


def default_catalogs(root=None, environ=None):
    """CATALOGS: the published, signed catalogs. The copy in sandbox-ai's own tree (projects/NAME/catalog.json, a
    development checkout's) only with SANDBOX_AI_LOCAL_CATALOGS=1 (=FOLDER: FOLDER/NAME/catalog.json, the catalogs'
    own checkouts): an installation carried such a copy, old and unsigned, and took it before the published one -
    every entry was "not signed by a trusted key". A copy's signature is checked as the published one's."""
    environ = os.environ if environ is None else environ
    root = Path(root) if root else Path(__file__).resolve().parent.parent
    wanted = environ.get(LOCAL_CATALOGS_VARIABLE) or ""
    local_wanted = wanted == "1" or os.path.isabs(wanted)
    folder = Path(wanted) if os.path.isabs(wanted) else root / "projects"
    chosen = []
    for prefix, url in CATALOGS:
        local = folder / LOCAL_CATALOGS.get(prefix, "") / "catalog.json"
        chosen.append((prefix, str(local) if local_wanted and prefix in LOCAL_CATALOGS and local.is_file() else url))
    return chosen


def downloaded(sources, fetch=None):
    """FETCH (read_source's) for the catalogs SOURCES: what catalog_entries downloads of each - the catalog, its
    signature, its rootfs.json and that one's signature - downloaded at once, each in a thread of its own, and then
    handed out as if downloaded then (the same bytes, or the same exception). One after the other they took eight
    round trips (570 ms here, seconds through Tor or a VPN); a URL not downloaded here is downloaded when asked for."""
    urls = []
    for _, source in sources:
        if source.startswith("https://"):
            urls += [source, source + ".sig"]
            if source.endswith("catalog.json"):
                rootfs = source[:-len("catalog.json")] + "rootfs.json"
                urls += [rootfs, rootfs + ".sig"]
    urls = list(dict.fromkeys(urls))
    results = {}
    if fetch is None and urls:
        # One TLS context for all, as urllib makes one per connection (the system's CAs, the host name checked): made
        # in eight threads at once, OpenSSL's locks spun for 1.4 s of CPU time.
        import ssl
        context = ssl.create_default_context()
        context.set_alpn_protocols(["http/1.1"])
        opener = rootfs_module().https_opener(context)

        def fetch(url):
            return fetch_catalog(url, opener=opener)

    def download(url):
        try:
            results[url] = (True, read_source(url, fetch))
        except Exception as exc:  # noqa: BLE001 - raised again where the URL is read, as it would have been
            results[url] = (False, exc)
    threads = [threading.Thread(target=download, args=(url,), name="mcp-catalog", daemon=True) for url in urls]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    def handed_out(url):
        if url not in results:
            return read_source(url, fetch)
        ok, value = results[url]
        if not ok:
            raise value
        return value
    return handed_out


def os_reason(exc):
    """What went wrong of an OSError EXC in words ("No such file or directory"; a download's reason), without Python's
    "[Errno N]" and the path said again."""
    reason = getattr(exc, "reason", None)
    if reason is not None:
        return str(getattr(reason, "strerror", None) or reason)
    return exc.strerror or str(exc)


def catalog_entries(sources=None, fetch=None):
    """[(prefix, entry)] of all catalogs; unreachable ones are reported, not fatal."""
    found, problems = [], []
    sources = list(sources or default_catalogs())
    fetch = downloaded(sources, fetch)
    for prefix, source in sources:
        try:
            entries, signature = read_catalog(source, fetch, signature=True)
            rootfs, limits, problem = read_sidecar(source, signature, fetch)
            if problem:
                problems.append(problem)
            # The limits an entry recommends: its own "limits" (a catalog axross does not read), else rootfs.json's.
            found += [(prefix, {**entry, "_signature": signature, "_catalog": source,
                                **({"rootfs": rootfs[entry.get("name")]} if entry.get("name") in rootfs else {}),
                                **({"limits": limits[entry.get("name")]} if entry.get("name") in limits
                                   and "limits" not in entry else {})})
                      for entry in entries]
        except OSError as exc:
            if getattr(exc, "code", None) == 404:  # urllib's HTTPError
                problems.append(f"{source}: not published there (yet); pass --catalog FILE_OR_URL")
            else:
                problems.append(f"{source}: {os_reason(exc)}")
        except ValueError as exc:
            problems.append(f"{source}: {exc}")
    remember_recommended(found)
    remember_catalog_env(found)
    return found, problems


def recommended_file():
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "sandbox-ai" / "mcp-recommended.json"


def catalog_env_file():
    return recommended_file().with_name("mcp-catalog-env.json")


def remember_catalog_env(found):
    """The variables each entry of FOUND (catalog_entries) declares - whether required, whether a secret - and its
    catalog's signature, kept by catalog and entry (catalog_env_file): a start asks whether a variable a definition
    needs is optional in its catalog (catalog_optional) without reading the catalog (no network at a start). An
    entry of a catalog whose signature does not verify is forgotten."""
    try:
        path = catalog_env_file()
        known = json.loads(path.read_text()) if path.is_file() else {}
        known = known if isinstance(known, dict) else {}
    except (OSError, ValueError, RecursionError):
        known = {}
    changed = False
    for _prefix, entry in found:
        catalog, ident = entry.get("_catalog"), entry.get("id") or entry.get("name")
        if not isinstance(catalog, str) or not isinstance(ident, str):
            continue
        state = (entry.get("_signature") or {}).get("state")
        if state not in ("good", "unsigned"):
            changed |= isinstance(known.get(catalog), dict) and known[catalog].pop(ident, None) is not None
            continue
        env = {v["name"]: {"required": v.get("required") is not False, "secret": v.get("secret") is not False}
               for v in entry.get("env", []) if isinstance(v, dict) and isinstance(v.get("name"), str)
               and ENV_NAME.fullmatch(v["name"])}
        kept = {"signature": state, "env": env}
        # What it pins now (its image's digest, its rootfs's SHA-256): `mcp list`, `mcp show`, doctor and a start
        # say when a definition runs another one than its catalog pins (newer_pin; mcp update takes it).
        kept.update({key: value for key, value in catalog_pin(entry).items() if value})
        # Its network and hosts too: `mcp list` and doctor tell a full server of an allowlist entry to switch to
        # its hosts without reading the catalog (cached_entry).
        if network_value(entry.get("network")) in ("none", "full", "allowlist"):
            kept["network"] = network_value(entry["network"])
            kept["hosts"] = []
            for host in [host for host in entry.get("hosts") or [] if isinstance(host, str)][:HOSTS_LIMIT]:
                with contextlib.suppress(ValueError):
                    egress_module().runtime().egress_host(host)
                    kept["hosts"].append(host)
            if own_target_entry(entry):  # (mcp list and doctor tell an egress-all one to switch: cached_entry)
                kept[TARGETS_KEY] = {"note": targets_note(entry) or ""}
                with contextlib.suppress(ValueError, TypeError, AttributeError, KeyError):
                    kept[TARGETS_KEY]["from"] = checked_target_specs(entry[TARGETS_KEY]["from"])
        if not isinstance(known.get(catalog), dict):
            known[catalog] = {}
        if known[catalog].get(ident) != kept:
            known[catalog][ident] = kept
            changed = True
    if changed:
        with contextlib.suppress(OSError):
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            write_private(path, known)


# --- a newer image of a catalog server (mcp update; the user, 2026-11-23: "add mcp update") ----------------------------
#
# A definition keeps the digest it was added with: the signed catalog pins a newer image of the same server (rebuilt,
# with new mount points or fixes), and the definition ran the old one until it was added again. Whenever a catalog is
# read (mcp catalog, add, update, the app's and the web's catalog) what it pins is kept here (remember_catalog_env);
# `mcp list`, `mcp show`, doctor and a start compare a definition with it without the network (newer_pin), and
# `mcp update [NAME...]` takes it - its signature checked again, everything else of the definition kept.

def catalog_pin(entry):
    """{"image": REF@DIGEST or None, "rootfs": SHA-256 or None}: what catalog ENTRY pins now."""
    digest, image = entry.get("digest"), entry.get("image")
    rootfs = entry.get("rootfs") if isinstance(entry.get("rootfs"), dict) else {}
    sha = rootfs.get("sha256")
    return {"image": f"{image}@{digest}" if isinstance(image, str) and isinstance(digest, str)
            and re.fullmatch(r"sha256:[0-9a-f]{64}", digest) and IMAGE_REPOSITORY.fullmatch(image) else None,
            "rootfs": sha if isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{64}", sha) else None}


IMAGE_REPOSITORY = LazyRegex(r"[a-z0-9][a-z0-9._-]*(?::[0-9]{1,5})?(?:/[a-z0-9][a-z0-9._-]*)+")


def newer_pin(definition, entry=None):
    """{"image": [ITS, THE CATALOG'S] where they differ, "rootfs": [...] likewise, "signed": whether the catalog's
    signature verified (by a trusted key)} when the catalog entry DEFINITION was added from (ENTRY: as read now; else
    as its catalog was last read here, nothing downloaded) pins another image or rootfs than DEFINITION runs; None
    when it pins the same, is not known, or the definition is no catalog server's. A rootfs only where the definition
    has one; an image only where it has one (a Bubblewrap-only server's rootfs alone)."""
    if not isinstance(definition, dict) or not isinstance(definition.get("source"), str):
        return None
    if entry is not None:
        pin, signed = catalog_pin(entry), (entry.get("_signature") or {}).get("state") == "good"
    else:
        catalog, source = definition.get("catalog"), definition.get("source")
        if not isinstance(catalog, str):
            return None
        try:
            known = json.loads(catalog_env_file().read_text())
        except (OSError, ValueError, RecursionError):
            return None
        entries = known.get(catalog) if isinstance(known, dict) else None
        cached = entries.get(source) if isinstance(entries, dict) else None
        if not isinstance(cached, dict) or cached.get("signature") not in ("good", "unsigned"):
            return None
        pin = {"image": cached.get("image"), "rootfs": cached.get("rootfs")}
        signed = cached.get("signature") == "good"
    found = {}
    if isinstance(definition.get("image"), str) and isinstance(pin.get("image"), str) and \
            pin["image"] != definition["image"]:
        found["image"] = [definition["image"], pin["image"]]
    have = (definition.get("rootfs") or {}).get("sha256") if isinstance(definition.get("rootfs"), dict) else None
    if isinstance(have, str) and isinstance(pin.get("rootfs"), str) and pin["rootfs"] != have:
        found["rootfs"] = [have, pin["rootfs"]]
    return {**found, "signed": signed} if found else None


def short_pin(value):
    """The digest of an image REF@sha256:HEX (or a rootfs's SHA-256) as people compare them: its first 12."""
    return str(value).rpartition("@sha256:")[2][:12] if "@sha256:" in str(value) else str(value)[:12]


def newer_text(name, newer):
    """What is said of server NAME whose catalog pins NEWER (newer_pin): its image and the newer one, the command."""
    parts = []
    if "image" in newer:
        parts.append(f"image {short_pin(newer['image'][0])} -> {short_pin(newer['image'][1])}")
    if "rootfs" in newer:
        parts.append(f"rootfs {short_pin(newer['rootfs'][0])} -> {short_pin(newer['rootfs'][1])}")
    return (f"MCP server {name}: its {'signed ' if newer['signed'] else 'unsigned '}catalog pins a newer "
            f"{' and '.join(parts)}: sandbox-ai mcp update {name}" + ("" if newer["signed"] else " --unsigned")
            + " (its folders, variables, limits and network stay)")


def updated_definition(name, old, entry, fetch=None, rootfs=True):
    """Server NAME's definition OLD with what catalog ENTRY pins now: its image (the catalog's digest), and where it
    has one its rootfs (fetched, checked against the catalog's SHA-256 and unpacked with ROOTFS; else only named),
    what the image says of itself (pid1, tmp_exec), an allowlist server's hosts (what the new image reaches), and
    who signed it. Its folders, variables, limits, network, VPN and tool timeout stay as they are."""
    new = json.loads(json.dumps(old))
    pin = catalog_pin(entry)
    if "image" in old:
        if not pin["image"]:
            raise ValueError(f"MCP server {name}: its catalog entry pins no image (not published)")
        new["image"] = pin["image"]
        new.pop("built", None)  # (built here once: now the catalog's own image)
    if "rootfs" in old and pin["rootfs"] and pin["rootfs"] != old["rootfs"].get("sha256"):
        new["rootfs"] = entry_rootfs(entry, fetch) if rootfs else {**old["rootfs"], "sha256": pin["rootfs"]}
    for key in ("pid1", "tmp_exec"):
        new.pop(key, None)
        if key in entry:
            new[key] = entry[key]
    if old.get("network") == "allowlist" and entry.get("network") == "allowlist" and entry.get("hosts"):
        new["hosts"] = [str(host) for host in entry["hosts"]]
    if isinstance(entry.get("rules"), dict):  # its own rules as the catalog signs them now
        new["own_rules"] = checked_own_rules(entry["rules"], str(entry.get("name")))
    if isinstance(old.get("endpoint_entry"), dict) and isinstance(entry.get("endpoint"), dict):
        new["endpoint_entry"] = {**old["endpoint_entry"],
                                 "files": [dict(item) for item in entry["endpoint"].get("files") or []]}
    return new


def update_plan(names=(), fetch=None, catalogs=None, unsigned=False, mode=None):
    """[{"server", "state" (newer, current, refused, unknown), "image": [old, new] or None, "rootfs": likewise,
    "signed_by", "hosts": [added, removed] or None, "why", "entry"}] of the servers NAMES of your mcp.json (none: all
    of them that came from a catalog): each catalog read once (CATALOGS: these instead of each definition's own), its
    signature checked as `mcp add` checks it - a signed server takes only an entry signed by a trusted key; one added
    unsigned takes an unsigned entry with UNSIGNED, never in the security modes high and paranoid (MODE)."""
    _path, document = read_config()
    wanted = list(dict.fromkeys(names)) or sorted(document)
    unknown = [name for name in wanted if name not in document]
    if unknown:
        raise ValueError(f"no MCP server {', '.join(unknown)} in {config_file()} (sandbox-ai mcp list shows yours; a "
                         "built-in one or a team's board has no catalog image to update)")
    servers = validated({name: document[name] for name in wanted}, config_file())
    read = {}

    def entries_of(source):
        if source not in read:
            read[source] = catalog_entries(catalogs or [("c0", source)], fetch)
        return read[source]
    rows = []
    for name in wanted:
        definition = servers[name]
        row = {"server": name, "state": "unknown", "image": None, "rootfs": None, "signed_by": None, "hosts": None,
               "why": "", "entry": None}
        rows.append(row)
        source, catalog = definition.get("source"), definition.get("catalog")
        if not ("image" in definition or "rootfs" in definition) or not isinstance(source, str):
            row["why"] = "not a catalog server (its own definition: nothing to take from a catalog)"
            continue
        if not isinstance(catalog, str) and not catalogs:
            row["why"] = "its catalog is not recorded (added before 0.1.78): add it again, or give --catalog"
            continue
        entries, problems = entries_of(catalog if isinstance(catalog, str) else "")
        bare = source.rpartition(":")[2]
        matches = [entry for _prefix, entry in entries if entry.get("id") == source or entry.get("name") == bare]
        if not matches:
            row["why"] = f"its catalog entry {source} cannot be read now" + (f" ({'; '.join(problems)})"
                                                                             if problems else "")
            continue
        entry = matches[0]
        row["entry"] = entry
        signature = entry.get("_signature") or {"state": "unsigned", "reason": "no signature was read"}
        if signature["state"] == "bad":
            row.update(state="refused", why=f"its catalog's signature does not verify ({signature['reason']}): "
                                            "nothing of it is taken")
            continue
        if signature["state"] != "good":
            if definition.get("signed_by"):
                row.update(state="refused", why=f"it was added from a signed catalog, and the catalog read now is not "
                                                f"signed by a trusted key ({signature['reason']})")
                continue
            if mode in ("high", "paranoid"):
                row.update(state="refused", why=f"its catalog is not signed ({signature['reason']}): the security "
                                                f"mode {mode} takes nothing unsigned (the mode medium does, with "
                                                "--unsigned)")
                continue
            if not unsigned:
                row.update(state="refused", why=f"its catalog is not signed by a trusted key ({signature['reason']}): "
                                                "--unsigned takes its image anyway, as it was added")
                continue
        newer = newer_pin(definition, entry)
        row["signed_by"] = signature.get("signer") if signature["state"] == "good" else None
        if newer is None:
            row.update(state="current", why="it runs the image its catalog pins")
            continue
        row.update(state="newer", image=newer.get("image"), rootfs=newer.get("rootfs"))
        if definition.get("network") == "allowlist" and entry.get("network") == "allowlist":
            have, now = set(definition.get("hosts") or []), [str(h) for h in entry.get("hosts") or []]
            if set(now) != have:
                row["hosts"] = [sorted(set(now) - have), sorted(have - set(now))]
    return rows


def plan_line(row):
    """One line of `mcp update` (--check) for ROW of update_plan."""
    name = row["server"]
    if row["state"] != "newer":
        return f"  {name}: {row['state']} - {row['why']}"
    parts = []
    if row["image"]:
        parts.append(f"image {short_pin(row['image'][0])} -> {short_pin(row['image'][1])} ({row['image'][1]})")
    if row["rootfs"]:
        parts.append(f"rootfs {short_pin(row['rootfs'][0])} -> {short_pin(row['rootfs'][1])}")
    said = f"  {name}: " + "; ".join(parts) + (f"; signed by {row['signed_by'][:16]}" if row["signed_by"]
                                               else "; UNSIGNED (--unsigned)")
    if row["hosts"]:
        added, removed = row["hosts"]
        said += "; its hosts change: " + ", ".join([*(f"+{h}" for h in added), *(f"-{h}" for h in removed)])
    return said


def take_update(row, fetch=None, pull=True, out=print):
    """What `mcp update` does for ROW ("newer", of update_plan): the definition of the server with what its catalog
    entry pins now (updated_definition; its folders, variables, limits, network and VPN kept), the image pulled by
    its digest first (PULL; a failed pull raises CalledProcessError and leaves the definition as it was), then
    written. Returns the new definition, None where another start took it meanwhile."""
    name = row["server"]
    with config_lock():
        old = validated({name: read_config()[1][name]}, config_file())[name]
    new = updated_definition(name, old, row["entry"], fetch)
    new["signed_by"] = row["signed_by"] if row["signed_by"] else None
    new = validated_image(new, f"MCP server {name}")
    if new == old:
        return None
    if pull and "image" in new and new["image"] != old.get("image"):
        check_pull_room(name, row["entry"])
        pull_image(new["image"], name, out)
    write_definition(name, new)
    LOG.info("mcp", f"{name} updated: {old.get('image')} -> {new.get('image')}"
                    + (f", rootfs {new['rootfs']['sha256'][:12]}" if "rootfs" in new else ""))
    refresh_burp_jar(name, old, new, out)
    if "endpoint_entry" in new and old.get("image") != new.get("image"):
        out(f"sandbox-ai mcp: {name}: its image carries new files for your machine - sandbox-ai mcp endpoint {name} "
            "files writes them; copy them there again (until then it runs the files it has)")
    row["old"] = old
    return new


def auto_updatable(definition):
    """Whether server DEFINITION may be updated by a start by itself: added from a catalog entry whose signature
    checked (signed_by), never one built here (mcp add --build), with an image (or a rootfs) its catalog pins."""
    return isinstance(definition, dict) and bool(definition.get("signed_by")) and "built" not in definition \
        and isinstance(definition.get("source"), str) and ("image" in definition or "rootfs" in definition)


def auto_update(names, out=print, say=print, fetch=None, mode=None, pull=True):
    """The start's own update (the user, 2026-12-03: MCP servers are updated automatically at the start): of the
    servers NAMES of your mcp.json that are auto_updatable and whose catalog (as last read here) pins a newer image,
    each is taken as `mcp update NAME --yes` takes it - the catalog read again, its signature checked, the image
    pulled by its digest (OUT: the pull's progress), everything else of the definition kept - and said in one line
    (SAY): server, old -> new image. A running instance of it serves its starts on with the old image and the start
    gets an instance of its own (start_instance: another definition, NAME.HASH); that is said too. What does not
    work (no network, registry down, the signature not good any more) never fails the start: it goes on with the
    image it has, the old hint line said with why. The tools of the new image are pinned as before (mcp_pins): a
    changed tool is asked at its first connection, nothing is approved here. Returns the names updated."""
    try:
        mine = validated(read_config()[1], config_file())
    except (OSError, ValueError):
        return []
    updated = []
    for name in dict.fromkeys(names):
        definition = mine.get(name)
        newer = newer_pin(definition) if auto_updatable(definition) else None
        if not newer or not newer["signed"]:
            continue
        try:
            row = update_plan([name], fetch=fetch, mode=mode)[0]
            if row["state"] != "newer":
                if row["state"] == "refused":
                    say(newer_text(name, newer) + f" - not updated now: {row['why']}")
                continue
            new = take_update(row, fetch, pull, out)
        except Exception as exc:  # noqa: BLE001 - offline, registry down, a bad signature: the start goes on as it was
            LOG.warning("mcp", f"{name}: the update at the start did not happen", exc)
            say(newer_text(name, newer) + f" - not updated now: {exc}")
            continue
        if new is None:
            continue
        old = row["old"]
        parts = []
        if old.get("image") != new.get("image"):
            parts.append(f"image {short_pin(old.get('image'))} -> {short_pin(new.get('image'))}")
        if (old.get("rootfs") or {}).get("sha256") != (new.get("rootfs") or {}).get("sha256"):
            parts.append(f"rootfs {short_pin((old.get('rootfs') or {}).get('sha256'))} -> "
                         f"{short_pin((new.get('rootfs') or {}).get('sha256'))}")
        running = instances(name)
        say(f"MCP server {name}: updated at the start to the newer image its signed catalog pins ("
            + " and ".join(parts) + "; its folders, variables, limits and network stay; sandbox-ai defaults set "
            "mcp_auto_update false keeps what runs)"
            + (f"; {', '.join(running)} run{'s' if len(running) == 1 else ''} for other starts with the old one "
               "until restarted (sandbox-ai mcp restart " + name + "), this start gets an instance of its own"
               if running else ""))
        updated.append(name)
    return updated


def update_servers(names=(), check=False, yes=False, pull=True, unsigned=False, mode=None, stop_running=False,
                   out=print, ask=None, fetch=None, catalogs=None, restart=False):
    """sandbox-ai mcp update [NAME...]: the servers of yours whose catalog pins a newer image (update_plan) get it -
    each image pulled by its digest (PULL), a rootfs fetched and checked - with everything else of their definition
    kept; asked first (ASK(question) -> bool; None: on a terminal, else refused without YES). CHECK: only said. Their
    running instances run on as they were until stopped (STOP_RUNNING: stopped now); a start meanwhile gets an
    instance of its own with the new image; RESTART: restarted now in place (restart_instances: the starts they serve
    reach the new image at their next connection). Burp in host mode: the extension jar of the new image written
    for your Burp (load it there again). {"servers": [row without its entry], "updated": [names], "stopped": [...],
    "restarted": [...], "not_restarted": [{"instance", "why"}]}"""
    if restart and stop_running:
        raise ValueError("--stop ends the running instances, --restart starts them again with the new image: choose one")
    rows = update_plan(names, fetch=fetch, catalogs=catalogs, unsigned=unsigned, mode=mode)
    shown = [{key: value for key, value in row.items() if key != "entry"} for row in rows]
    result = {"servers": shown, "updated": [], "stopped": [], "restarted": [], "not_restarted": []}
    newer = [row for row in rows if row["state"] == "newer"]
    for row in rows:
        if row["state"] != "newer" and (names or row["state"] in ("refused",)):
            out(plan_line(row))
    if not newer:
        out("sandbox-ai mcp: " + ("every server of yours runs the image its catalog pins" if not names else
                                  "nothing to update"))
        return result
    out(f"sandbox-ai mcp: {len(newer)} server{'s' if len(newer) > 1 else ''} of yours with a newer image of its "
        "catalog (their folders, variables, limits and network stay):")
    for row in newer:
        out(plan_line(row))
    if check:
        return result
    if not yes:
        if ask is None and not sys.stdin.isatty():
            raise ValueError("nothing updated: asked first on a terminal; give --yes to update without the question "
                             "(sandbox-ai mcp update --check lists what would change)")
        question = f"Update {', '.join(row['server'] for row in newer)} now (each image pulled by its digest)?"
        if not (ask or launcher_ask)(question):
            out("sandbox-ai mcp: nothing updated")
            return result
    for row in newer:
        name = row["server"]
        new = take_update(row, fetch, pull, out)
        if new is None:
            continue
        result["updated"].append(name)
        running = instances(name)
        if running and restart:
            done = restart_instances(name, out=out)
            result["restarted"] += done["restarted"]
            result["not_restarted"] += done["not_restarted"]
        elif running and stop_running:
            for instance in running:
                stop(instance)
            result["stopped"] += running
            out(f"sandbox-ai mcp: {name} updated; stopped {', '.join(running)}: the next start that uses it starts "
                "the new image")
        elif running:
            out(f"sandbox-ai mcp: {name} updated; it runs ({', '.join(running)}) with the old image until it is "
                f"restarted (sandbox-ai mcp restart {name}) or stopped (sandbox-ai mcp stop {name}); a start "
                "meanwhile gets an instance of the new one")
        else:
            out(f"sandbox-ai mcp: {name} updated ({short_pin(new.get('image') or new['rootfs']['sha256'])})")
    return result


def refresh_burp_jar(name, old, new, out=print):
    """After `mcp update` of Burp in host mode (NEW: its definition now): the extension jar of the new image written
    for your Burp (burp.extension), said with what to do in Burp; a failure is said, never an error of the update."""
    B = burp_module()
    if not B.is_burp(new) or new["burp"].get("mode") != "host" or old.get("image") == new.get("image"):
        return None
    try:
        written = B.extension(new)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        out(f"sandbox-ai mcp: {name}: the extension jar of the new image was not written ({exc}): sandbox-ai mcp burp "
            f"extension --as {name}")
        return None
    out(f"sandbox-ai mcp: {name}: the extension jar of the new image is written for your Burp: {written['path']} "
        f"(SHA-256 {written['sha256'][:16]}...): in Burp, Extensions, remove the old one and Add this file again")
    return written


# --- an instance that runs an older image, restarted in place (mcp restart, mcp update --restart) ----------------------
#
# A running instance keeps what it was started with: after `mcp update` (or `mcp set`) its supervisor still starts
# each connection's container from the old image. `mcp list`, `mcp show`, the app and `sandbox-ai outdated` say so
# (older_instances); `mcp restart NAME` stops each running instance and starts it again under the same instance name,
# as its start started it (that start's options, its VPN), so the start's sandbox - which has the instance's socket
# folder bound, kept in place by emptied() - reaches the new image at its next connection.

RESTART_EFFECT = ("its open MCP connections end now (a tool call under way fails); each start it serves reaches the "
                  "new image with its next connection to it - Claude Code: /mcp, Reconnect; Codex and OpenCode when "
                  "the agent starts again (sandbox-ai kits restart-agent START in its sandbox, or sandbox-ai resume "
                  "START --restart)")


def older_instances(name, definition=None):
    """[{"instance", "runs", "defined"}]: the running instances of server NAME whose image (a Bubblewrap instance: its
    rootfs's SHA-256) is another than DEFINITION (default: its definition now) names - started before it was
    updated."""
    definition = definitions().get(name) if definition is None else definition
    if not isinstance(definition, dict):
        return []
    found = []
    for instance in instances(name):
        state = load_state(instance)
        if isinstance(state.get("rootfs"), str) and isinstance(definition.get("rootfs"), dict):
            runs, defined = state["rootfs"], definition["rootfs"].get("sha256")
        elif isinstance(state.get("image"), str) and isinstance(definition.get("image"), str):
            runs, defined = state["image"], definition["image"]
        else:
            continue
        if runs != defined:
            found.append({"instance": instance, "runs": runs, "defined": defined})
    return found


def older_text(name, older):
    """What is said of server NAME whose instances OLDER (older_instances) run an older image than it defines."""
    labels = ", ".join(item["instance"] for item in older)
    item = older[0]
    return (f"MCP server {name}: {labels} run{'s' if len(older) == 1 else ''} {short_pin(item['runs'])}, its "
            f"definition names {short_pin(item['defined'])} (updated since it started): sandbox-ai mcp restart "
            f"{name}")


def restart_instances(name, out=print, only_older=False):
    """Each running instance of server NAME (ONLY_OLDER: those that run an older image, older_instances) stopped and
    started again as it was started, under its own instance name: for a start (its mcp.json's started_for) with that
    start's options; on its own (mcp start) with its backend and VPN. One that borrows a run's tunnel is left (it
    comes up again with that run's next start). {"restarted": [...], "not_restarted": [{"instance", "why"}]}."""
    if name not in definitions():
        raise ValueError(f"no MCP server {name}; sandbox-ai mcp list shows them")
    chosen = [item["instance"] for item in older_instances(name)] if only_older else instances(name)
    result = {"restarted": [], "not_restarted": []}
    if not chosen:
        out(f"sandbox-ai mcp: {name}: " + ("no instance of it runs an older image" if only_older else
                                           "no instance of it runs"))
        return result
    for instance in chosen:
        state = load_state(instance)
        if state.get("lent_by"):
            why = (f"it borrows the tunnel of the run {state['lent_by']}: it gets the new image with that start's "
                   "next start")
            result["not_restarted"].append({"instance": instance, "why": why})
            out(f"sandbox-ai mcp: {instance} not restarted: {why}")
            continue
        try:
            a, vpn = restart_arguments(instance, state)
        except (ValueError, KeyError, OSError) as exc:
            why = f"how it was started cannot be told again ({exc}): stop it (sandbox-ai mcp stop {instance})"
            result["not_restarted"].append({"instance": instance, "why": why})
            out(f"sandbox-ai mcp: {instance} not restarted: {why}")
            continue
        with server_lock(instance):
            stop_locked(instance, quiet=True)
            try:
                ensure_running_locked(name, a, vpn, instance)
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                LOG.warning("mcp", f"{instance}: stopped for its restart, and its new start failed", exc)
                why = (f"stopped, and its new start failed ({exc}); the starts it served reach it again once it "
                       f"runs: sandbox-ai mcp start {name}")
                result["not_restarted"].append({"instance": instance, "why": why})
                out(f"sandbox-ai mcp: {instance}: {why}")
                continue
        LOG.info("mcp", f"{instance}: restarted ({load_state(instance).get('image') or load_state(instance).get('rootfs')})")
        result["restarted"].append(instance)
    if result["restarted"]:
        out(f"sandbox-ai mcp: restarted {', '.join(result['restarted'])}: {RESTART_EFFECT}")
    return result


def restart_arguments(instance, state):
    """(launcher arguments, VPN) to start INSTANCE again as STATE (its mcp.json) says it was started: for a kept start
    (started_for) that start's own, checked as its next start checks them; else a server started on its own."""
    started_for = state.get("started_for") if isinstance(state.get("started_for"), dict) else {}
    vpn = state.get("vpn") if isinstance(state.get("vpn"), str) else None
    if isinstance(started_for.get("start"), str):
        sessions = starts_module().module("sessions")
        # For the run it serves, while that runs: that run's own project file, as its start read it (started_project).
        record = net_module().running().get(started_for["run"]) if isinstance(started_for.get("run"), str) else None
        a = start_arguments(sessions.load(started_for["start"]), run=record)
        if isinstance(started_for.get("run"), str):
            a.run_id = started_for["run"]
        a.started_for = started_for
        return a, vpn
    backend = "bwrap" if state.get("backend") == "bwrap" else "podman"
    a = launcher().parse_args(["codex", "--backend", backend])
    a.mcp_workspace = None
    if isinstance(state.get("podman_url"), str):
        a.podman_url = state["podman_url"]
    return a, vpn


def configured_mode():
    """The security mode of your defaults (defaults.json "mode"), else medium."""
    with contextlib.suppress(OSError, ValueError, RecursionError, AttributeError):
        mode = json.loads(Path(launcher().defaults_file()).read_text()).get("mode")
        if mode in ("lax", "low", "medium", "high", "paranoid"):
            return mode
    return "medium"


def launcher_ask(question):
    """QUESTION on the terminal, yes or no (no by default)."""
    try:
        answer = input(f"{question} [y/N] ")
    except EOFError:
        return False
    return answer.strip().lower() in ("y", "yes", "j", "ja")


def cached_entry(definition):
    """{"network", "hosts"} of the catalog entry DEFINITION was added from, as that catalog was last read here
    (catalog_env_file; nothing is downloaded), or None."""
    catalog, source = definition.get("catalog"), definition.get("source")
    if not isinstance(catalog, str) or not isinstance(source, str):
        return None
    try:
        known = json.loads(catalog_env_file().read_text())
    except (OSError, ValueError, RecursionError):
        return None
    entries = known.get(catalog) if isinstance(known, dict) else None
    entry = entries.get(source) if isinstance(entries, dict) else None
    if not isinstance(entry, dict) or entry.get("signature") not in ("good", "unsigned") or "network" not in entry:
        return None
    return {"network": network_value(entry["network"]), "hosts": list(entry.get("hosts") or []),
            **({TARGETS_KEY: entry[TARGETS_KEY]} if isinstance(entry.get(TARGETS_KEY), dict) else {})}


def catalog_optional(definition, variable):
    """True when the catalog entry DEFINITION was added from declares VARIABLE optional and no secret (explicitly:
    "required": false, "secret": false), as that catalog was last read here (catalog_env_file; nothing is
    downloaded) - and, for a definition added from a signed catalog, signed by a trusted key then too. A definition
    added before 0.1.95 made such a variable required (`mcp add --env NAME`): it is left out when it has no value."""
    catalog, source = definition.get("catalog"), definition.get("source")
    if not isinstance(catalog, str) or not isinstance(source, str):
        return False
    try:
        known = json.loads(catalog_env_file().read_text())
    except (OSError, ValueError, RecursionError):
        return False
    entries = known.get(catalog) if isinstance(known, dict) else None
    entry = entries.get(source) if isinstance(entries, dict) else None
    if not isinstance(entry, dict) or entry.get("signature") not in ("good", "unsigned") or \
            (definition.get("signed_by") and entry.get("signature") != "good"):
        return False
    declared = entry.get("env", {}).get(variable) if isinstance(entry.get("env"), dict) else None
    return isinstance(declared, dict) and declared.get("required") is False and declared.get("secret") is False


def remember_recommended(found):
    """The limits the entries of FOUND (catalog_entries) recommend, kept by catalog and entry (recommended_file): `mcp
    list` compares a definition with them without reading the catalog again (it is asked every few seconds)."""
    try:
        path = recommended_file()
        known = json.loads(path.read_text()) if path.is_file() else {}
        known = known if isinstance(known, dict) else {}
    except (OSError, ValueError, RecursionError):
        known = {}
    changed = False
    for _prefix, entry in found:
        catalog, ident = entry.get("_catalog"), entry.get("id") or entry.get("name")
        if not isinstance(catalog, str) or not isinstance(ident, str):
            continue
        limits = recommended_limits(entry)
        if known.get(catalog, {}).get(ident) != limits:
            known.setdefault(catalog, {})[ident] = limits
            changed = True
    if changed:
        with contextlib.suppress(OSError):
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            write_private(path, known)


def below_recommended(definition):
    """{key: the catalog's value} of the limits DEFINITION has below what its catalog entry recommends (as its catalog
    was last read here: recommended_file), {} when none or not known."""
    catalog, ident = definition.get("catalog"), definition.get("source")
    try:
        known = json.loads(recommended_file().read_text())
        wanted = known.get(catalog, {}).get(ident) if isinstance(known, dict) else None
        wanted = checked_limits(wanted) if isinstance(wanted, dict) else {}
    except (OSError, ValueError, AttributeError, RecursionError):
        return {}
    have = default_limits(definition) or {}
    below = {}
    for key, value in wanted.items():
        mine = have.get(key)
        if mine in (None, "none"):
            continue
        number = size_mib if key in ("memory", "tmp") else float
        try:
            if number(mine) is not None and number(value) is not None and number(mine) < number(value):
                below[key] = value
        except (TypeError, ValueError):
            continue
    return below


def find_entry(entries, name):
    """The entry NAME (or PREFIX:NAME) names; ambiguity is an error."""
    prefix, _, bare = name.rpartition(":")
    matches = [(p, e) for p, e in entries if e.get("name") == bare and (not prefix or p == prefix
                                                                        or e.get("id") == name)]
    if not matches:
        raise ValueError(f"no catalog entry {name}; see sandbox-ai mcp catalog")
    if len(matches) > 1:
        each = ", ".join(f"sandbox-ai mcp add {p}:{bare} for the one of {catalog_label(e.get('_catalog') or p)}"
                         for p, e in matches)
        raise ValueError(f"{name} is in several catalogs: {', '.join(p + ':' + bare for p, _ in matches)}; name the "
                         f"one you want - {each}")
    return matches[0][1]


MOUNT_HELP = ("--mount TARGET=HOST[:ro|rw]: TARGET is the folder inside the server's container, HOST the folder on "
              "this machine (read-only unless :rw; a writable one that is not there yet is created; HOST default: the "
              "folder's default - /work an exchange folder of the session that uses the server, any other a folder "
              "of the server's own; for /work also exchange, empty - a folder only the server sees - or workspace, "
              "the start's project: read-only unless :rw)")
START_MOUNT_HELP = ("--mcp-mount NAME:TARGET=HOST[:ro|rw]: TARGET is the folder inside the server NAME's container, HOST "
                    "the folder on this machine (read-only unless :rw; a writable one that is not there yet is created); for "
                    "/work also exchange (the default: a folder of the session, the agent's /mcp/NAME), empty (only "
                    "the server sees it) or workspace (the start's project: read-only unless :rw)")


def this_machine():
    """"this machine (NAME)": where `mcp add` runs is said by its name too - run on another host (sandbox-ai hosts run,
    the app's or the web's Add on a host), "this machine" alone was read as the machine the human sat at (user report
    2026-11-19: "the app tries to create the folder locally, not on the remote host")."""
    import socket
    try:
        name = "".join(c for c in socket.gethostname() if c.isprintable() and not c.isspace())[:64]
    except OSError:
        name = ""
    return f"this machine ({name})" if name else "this machine"


# Where a sandbox sees its folders (agent_sandbox: the workspace at /work, the others at /workspaces/NAME): a HOST
# folder of `mcp add --mount` given as one of these, and not there, is the agent's view of a folder (an agent that
# told the human the command wrote its own /work; user report 2026-11-20: "--mount /work=/work:rw: /work is not there
# and cannot be created (/ is not a folder you can write)").
SANDBOX_PLACES = ("/work", "/workspaces")


def running_workspaces():
    """[(start name, its main workspace on this machine)] of the starts running here (their run.json), at most 5; []
    when none can be read. Plain reads: said in a refusal, no Podman asked."""
    found = []
    try:
        directories = net_module().run_dirs()
    except Exception:  # noqa: BLE001 - only a hint
        return []
    for directory in directories:
        try:
            entries = sorted(Path(directory).iterdir())
        except OSError:
            continue
        for entry in entries:
            try:
                record = json.loads((entry / "run.json").read_text())
                os.kill(int(record["pid"]), 0)
            except (OSError, ValueError, RecursionError, KeyError, TypeError):
                continue
            workspace, name = record.get("workspace"), record.get("name") or record.get("start") or entry.name
            if isinstance(workspace, str) and os.path.isabs(workspace) and record.get("kind", "agent") == "agent" \
                    and (str(name), workspace) not in found:
                found.append((str(name), workspace))
    return found[:5]


def sandbox_path_hint(value, path):
    """" HOST is a folder of this machine ...": what is said of the --mount VALUE whose HOST folder PATH is not there
    when PATH is where a sandbox sees a folder (SANDBOX_PLACES) - with the workspaces of the starts running here as the
    fix, read-only unless VALUE asked for writable; "" for any other PATH."""
    text = str(path)
    if not any(text == place or text.startswith(place + "/") for place in SANDBOX_PLACES):
        return ""
    printable = shown_text
    target = str(value).partition("=")[0]
    starts = running_workspaces()
    # Read-only, as the catalogs' analysis servers want their folder (radare2, binwalk: "read-only is enough"); :rw
    # stays the human's choice.
    fix = ("; ".join(f"{printable(name)}: --mount {printable(target)}={printable(folder)}:ro"
                     for name, folder in starts) if starts else
           f"--mount {printable(target)}=/path/of/your/project:ro on this machine")
    return (f" HOST is a folder of {this_machine()}, not a path inside a sandbox: {printable(text)} is where a sandbox "
            "sees its workspace (an agent that wrote the command gave its own view of the folder). Give the folder on "
            f"this machine that the sandbox shows there - " + ("the workspace of the start running here: " if starts
                                                               else "") + fix
            + (" (read-only is enough to analyze it; :rw only where the server must write)"
               if str(value).endswith(":rw") else ""))


# The folders every server's image has for mounts (the user, 2026-11-22): a HOST naming one of them was meant as a
# folder of the container.
CONTAINER_FOLDERS = ("/work", "/work_ro", "/work_rw", "/app", "/srv")


def container_side_hint(value, host):
    """A sentence for --mount VALUE whose HOST (the right side) is one of CONTAINER_FOLDERS, the folders of the server's
    container: the right side is a folder of this machine; '' otherwise."""
    folder = os.path.normpath(host or "")
    if folder not in CONTAINER_FOLDERS:
        return ""
    target = str(value).partition("=")[0]
    return (f" {folder} reads like a folder of the server's container, but the right side of = is a folder on "
            f"{this_machine()}, the left side ({shown_text(target)}) the folder in the container: to fill the container's "
            f"{folder}, give --mount {folder}=/a/folder/here" + (":rw" if str(value).endswith(":rw") else "") + ".")


# --- folder defaults (user 2026-11-22: "alle mcp server sollten bzgl. /work pfad defaults haben, sodass sie simpel und
# fast hinzugefügt werden können"): `mcp add NAME` needs no --mount. A folder the catalog entry declares and --mount
# leaves out gets its default, with the mode the entry declares (declared_mode: read-only unless it says the server
# writes there):
#   /work           WORKSPACE_HOST ("@workspace" in the definition, "the start's workspace"): the first workspace of the
#                   start that uses the server, bound at each start (start_folders) in an instance of that workspace's
#                   own (instance_for: NAME.HASH of the folder). A running server is shared by its starts, so one bound to
#                   a workspace serves only starts of that very workspace: one project's files never reach another
#                   project's agent, and NAME itself never runs bound (image_command refuses the marker).
#   any other one   a folder of the server's own, own_folders_root()/NAME/TARGET under sandbox-ai's data directory, made
#                   0700 at add (make_own_folder: never through a symbolic link; its warning of sandbox-ai's own folders
#                   is not said of it). A server bound to the start's workspace mounts each workspace's own instead
#                   (workspace_folder: .workspaces/KEY/TARGET below it): its instances never share one (security
#                   review 2026-11-22: binwalk's /out held one project's extracted files for another's agent).
# --mount TARGET=HOST wins; --mount TARGET=default (add, set) is the default again.

WORKSPACE_HOST = "@workspace"
DEFAULT_HOST = "default"
WORKSPACE_TARGET = "/work"
# /work is one of four (user 2026-12-13, after the security report M1: "we use a and b and this has to be choosen by
# start of mcp server, default is b with the warning of diskspace usage"; mcp_exchange.py): EXCHANGE_HOST, the
# default - an empty folder of the session that the server has as /work and the agent as /mcp/SERVER; EMPTY_HOST - the
# same, only the server sees it; WORKSPACE_HOST - the start's project, only where chosen; a folder of yours (never
# mounted recursively). The first two are markers like the third: resolved at each start (start_folders).
EXCHANGE_HOST = "@exchange"
EMPTY_HOST = "@empty"
FOLDER_MARKERS = (WORKSPACE_HOST, EXCHANGE_HOST, EMPTY_HOST)
SESSION_MARKERS = (EXCHANGE_HOST, EMPTY_HOST)  # (a folder of the session: made for it, removed with it)


def folder_word(host):
    """"workspace", "exchange" or "empty" for a marker HOST (or its word), else None (a folder, default, anything)."""
    word = exchange_module().word_of(host) if isinstance(host, str) else None
    return word


def marker_of(word):
    """The marker (FOLDER_MARKERS) of a folder WORD, as a definition keeps it."""
    return "@" + word


_exchange = None


def exchange_module():
    """mcp_exchange.py (the words, sizes and free space of the exchange folder), loaded once."""
    global _exchange
    if _exchange is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_exchange_for_mcp", HERE / "mcp_exchange.py")
        with LOADING:
            if _exchange is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _exchange = loaded
    return _exchange


def own_folders_root():
    """Where the servers' own folders are: sandbox-ai's data directory's mcp-folders/ (one folder per server below)."""
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "sandbox-ai" / "mcp-folders"


def folder_slug(target):
    """The name of the own folder for TARGET (/out: out; /a/b: a__b; never a dot file's name)."""
    slug = str(target).strip("/").replace("/", "__")
    return "_" + slug if not slug or slug.startswith(".") else slug


def own_folder(name, target):
    """The folder of server NAME's own for its TARGET (its default for a folder other than /work)."""
    return own_folders_root() / server_of(name) / folder_slug(target)


WORKSPACES_FOLDER = ".workspaces"  # below a server's own folders: one folder per workspace (never a slug: no dot)


def workspace_key(workspace):
    """The name of WORKSPACE's folders below a server's own (its resolved path's digest)."""
    return hashlib.sha256(str(workspace).encode("utf-8", "surrogateescape")).hexdigest()[:16]


def workspace_folder(name, target, workspace):
    """Server NAME's own folder for TARGET as an instance bound to the start's WORKSPACE has it: one of that
    workspace's own (start_folders) - never the one the instances of other workspaces write."""
    return own_folders_root() / server_of(name) / WORKSPACES_FOLDER / workspace_key(workspace) / folder_slug(target)


def is_own_folder(name, target, host):
    """Whether HOST is server NAME's own folder for TARGET (own_folder)."""
    return isinstance(host, str) and host not in FOLDER_MARKERS and \
        os.path.normpath(os.path.expanduser(host)) == os.path.normpath(own_folder(name, target))


def is_workspace_folder(name, target, host):
    """Whether HOST is server NAME's own folder for TARGET as an instance bound to a workspace has it
    (workspace_folder, of whichever workspace)."""
    if not isinstance(host, str) or host in FOLDER_MARKERS:
        return False
    path = Path(os.path.normpath(os.path.expanduser(host)))
    key = path.parent.name
    return path.name == folder_slug(target) and len(key) == 16 and all(c in "0123456789abcdef" for c in key) \
        and path.parent.parent == Path(os.path.normpath(own_folders_root() / server_of(name) / WORKSPACES_FOLDER))


def managed_folder(name, target, host):
    """Server NAME's own folder for TARGET as it resolves, when HOST is exactly that folder - its own (own_folder) or
    a workspace's (workspace_folder: .workspaces/KEY/SLUG) - named by sandbox-ai's data directory as this
    environment names it or as it resolves (a HOME behind a link, a definition written under the other spelling);
    None for anything else: sandbox-ai's data directory itself, mcp-folders, the server's folder, another server's
    or another target's folder. What check_image_mounts says nothing of as "sandbox-ai's own folder": a folder
    sandbox-ai made for that server alone, 0700, never through a link (make_own_folder), which holds nothing
    sandbox-ai reads - its approvals, rules, trust store, logins and records are elsewhere and are not below it."""
    if not isinstance(host, str) or host in FOLDER_MARKERS or not isinstance(target, str):
        return None
    given = Path(os.path.normpath(os.path.expanduser(host)))
    named = own_folders_root().parent
    try:
        real = named.resolve()
    except (OSError, RuntimeError):
        real = Path(os.path.normpath(named))
    slug, key = folder_slug(target), given.parent.name
    below = Path(own_folders_root().name) / server_of(name)
    for data in dict.fromkeys([Path(os.path.normpath(named)), real]):
        if given == data / below / slug:
            return real / below / slug
        if given == data / below / WORKSPACES_FOLDER / key / slug and len(key) == 16 and \
                all(c in "0123456789abcdef" for c in key):
            return real / below / WORKSPACES_FOLDER / key / slug
    return None


def shared_folder(workspace):
    """What WORKSPACE (a start's first workspace) is when it is no folder of one project but one your other programs
    share - "the root directory", "your HOME directory", "the temporary directory", "XDG_RUNTIME_DIR" (the folder
    itself, or one that holds it) - else None. Such a workspace is yours to give the agent (the launcher says its
    risk); it is never what an MCP server gets by default (start_folders)."""
    try:
        workspace = Path(workspace).resolve()
    except (OSError, RuntimeError):
        return None
    shared = {Path("/"): "the root directory", Path.home(): "your HOME directory",
              Path(tempfile.gettempdir()): "the temporary directory", Path("/tmp"): "the temporary directory",
              Path("/var/tmp"): "the temporary directory", Path("/dev/shm"): "the shared memory directory"}
    if os.environ.get("XDG_RUNTIME_DIR"):
        shared[Path(os.environ["XDG_RUNTIME_DIR"])] = "XDG_RUNTIME_DIR"
    for path, label in shared.items():
        try:
            path = path.resolve()
        except (OSError, RuntimeError):
            continue
        if workspace == path or workspace in path.parents:
            return label if workspace == path else f"a folder that holds {label}"
    return None


def make_own_folder(name, target, out=None, create=True, workspace=None):
    """Server NAME's own folder for TARGET (WORKSPACE: the one of that workspace, workspace_folder), made 0700 with
    CREATE (OUT says so; else only checked): each folder from own_folders_root() down opened without following a
    symbolic link (O_NOFOLLOW) and checked to be a folder of yours, so that nothing is made behind a link planted
    there. sandbox-ai's data directory itself is taken as it is (it may be a link of yours to another disk).
    ValueError says what is in the way."""
    path = own_folder(name, target) if workspace is None else workspace_folder(name, target, workspace)
    base = own_folders_root().parent
    parts = [own_folders_root().name, server_of(name),
             *([WORKSPACES_FOLDER, workspace_key(workspace)] if workspace is not None else []), folder_slug(target)]
    if create:
        try:
            base.mkdir(mode=0o700, parents=True, exist_ok=True)
        except OSError as exc:
            raise ValueError(f"MCP server {name}: its own folder for {target} cannot be made ({base}: "
                             f"{exc.strerror or exc})") from None
    elif not base.is_dir():
        return path  # (made at add: nothing of it there yet, nothing in the way)
    made = False
    fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
    owner = os.fstat(fd).st_uid  # (whose sandbox-ai's data directory is: each folder below is that user's too)
    try:
        here = base
        for part in parts:
            here = here / part
            made = False
            if create:
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                    made = True
                except FileExistsError:
                    pass
            try:
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            except FileNotFoundError:
                return path  # (only checked: the rest is made at add)
            except OSError as exc:
                if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                    raise ValueError(f"MCP server {name}: its own folder for {target} is not made: {here} is a "
                                     "symbolic link or no folder (never followed); remove it, or give the folder: "
                                     f"--mount {target}=FOLDER") from None
                raise ValueError(f"MCP server {name}: its own folder for {target}: {here}: {exc.strerror or exc}") \
                    from None
            os.close(fd)
            fd = child
            if os.fstat(fd).st_uid != owner:
                raise ValueError(f"MCP server {name}: its own folder for {target} is not made: {here} belongs to "
                                 f"another user than {base}; give the folder: --mount {target}=FOLDER")
            if made:
                os.fchmod(fd, 0o700)
    finally:
        os.close(fd)
    if made:
        (out or print)(f"sandbox-ai mcp: created {path} (the folder of {name}'s own for {target})")
    return path


def declared_mode(entry, mount):
    """The mode catalog ENTRY declares for its folder MOUNT: its "mode"; else what its words say - the --mount TARGET=
    DIR:ro|rw they show, "writable" in its description, "writable TARGET" in the entry's - else read-only."""
    if mount.get("mode") in ("ro", "rw"):
        return mount["mode"]
    target = re.escape(str(mount.get("target") or ""))
    own_words, entry_words = str(mount.get("description") or ""), str(entry.get("description") or "")
    for text in (own_words, entry_words):
        shown = re.search(r"--mount\s+" + target + r"=[^\s:;,)]*:(ro|rw)\b", text)
        if shown:
            return shown.group(1)
    if re.search(r"\bwritable\b", own_words, re.IGNORECASE) or \
            re.search(r"\bwritable\s+" + target + r"(?![\w/.-])", entry_words, re.IGNORECASE):
        return "rw"
    return "ro"


def default_mount(entry, name, mount):
    """{target, host, mode}: the default of catalog ENTRY's folder MOUNT for the server NAME (see above)."""
    target = mount["target"]
    if target == WORKSPACE_TARGET:  # (the exchange folder of the session: it is writable, whatever the entry says)
        return {"target": target, "host": EXCHANGE_HOST, "mode": "rw"}
    return {"target": target, "host": str(own_folder(name, target)), "mode": declared_mode(entry, mount)}


def folder_default(name, mount):
    """"exchange", "empty", "workspace", "own" or None: what the folder MOUNT of server NAME is."""
    if mount.get("host") in FOLDER_MARKERS:
        return mount["host"][1:]
    return "own" if is_own_folder(name, mount.get("target"), mount.get("host")) else None


def folders_of(name, definition):
    """[{target, host, mode, default, shown}] of server NAME's folders: SHOWN as people read it ("the start's
    workspace (read-only)", "its own folder PATH (writable)", "PATH (read-only)")."""
    found = []
    for mount in definition.get("mounts", []) if isinstance(definition.get("mounts"), list) else []:
        if not isinstance(mount, dict):
            continue
        mode, default = mount.get("mode", "ro"), folder_default(name, mount)
        where = ("the start's workspace" if default == "workspace" else
                 "an exchange folder of the session (/mcp/" + server_of(name) + " in the agent's sandbox)"
                 if default == "exchange" else "an empty folder of the session (only the server sees it)"
                 if default == "empty" else
                 f"its own folder {mount.get('host')}" if default == "own" else str(mount.get("host")))
        found.append({"target": mount.get("target"), "host": mount.get("host"), "mode": mode, "default": default,
                      "shown": f"{where} ({'writable' if mode == 'rw' else 'read-only'})"})
    return found


def folders_text(name, definition):
    """"/work: the start's workspace (read-only); /out: its own folder PATH (writable)", "" without folders."""
    return "; ".join(f"{folder['target']}: {folder['shown']}" for folder in folders_of(name, definition))


def start_workspace(a):
    """The first workspace of the start A on this machine, resolved (what its agent sees at /work): a.mcp_workspace
    where it was set (None: the start has none - `mcp start NAME` on its own), else a.workspaces[0]; None for a
    remote one not mounted yet or a relative path."""
    if hasattr(a, "mcp_workspace"):
        given = a.mcp_workspace
        return given if isinstance(given, str) and os.path.isabs(given) else None
    workspaces = getattr(a, "workspaces", None) or []
    first = workspaces[0] if workspaces else getattr(a, "workspace", None)
    if not isinstance(first, str) or "://" in first:
        return None
    path = os.path.expanduser(first)
    if not os.path.isabs(path):
        return None
    try:
        return str(Path(path).resolve())
    except (OSError, RuntimeError):
        return None


def exchange_key(a):
    """(kind, key) of the start A as its session folders (exchange_base) are named: ("start", the kept start's id -
    a session's, a kept task's) where it is kept, else ("run", the run's id); (None, None) where A is neither (a server
    started on its own: `mcp start NAME`)."""
    given = getattr(a, "started_for", None) if isinstance(getattr(a, "started_for", None), dict) else {}
    plain = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
    for kind, key in (("start", given.get("start") or getattr(a, "start_key", None) or getattr(a, "start_id", None)),
                      ("run", given.get("run") or getattr(a, "run_id", None))):
        if isinstance(key, str) and plain.fullmatch(key):
            return kind, key
    return None, None


def exchange_base(a):
    """The host folder that holds the session folders of the start A (exchange/SERVER, empty/SERVER below it), None for
    a start that has no id (exchange_key): a kept start's own - exchange/ in the session's directory, so that it is
    kept while the session is kept and removed with it - else one of the run (the state directory's exchange/RUN,
    removed at the end of the run, remove_exchange)."""
    kind, key = exchange_key(a)
    if kind == "start":
        with contextlib.suppress(ValueError, OSError):
            return launcher().load_sessions_module().session_dir(key) / "mcp-folders"
    if key is None:
        return None
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "exchange" / key


def session_folder(a, name, kind):
    """The host folder of server NAME's /work for the start A, KIND "exchange" (the agent's /mcp/NAME too) or "empty"
    (only the server's): exchange_base()/KIND/NAME. ValueError for a start that has none."""
    base = exchange_base(a)
    if base is None:
        raise ValueError(f"MCP server {name} works on a folder of the session that uses it ({kind}), so it starts "
                         f"with such a start: a start with --mcp {name}, or sandbox-ai mcp start {name} --for START; "
                         f"for a folder of its own: sandbox-ai mcp set {name} --mount /work=FOLDER")
    return base / kind / server_of(name)


def start_folders(a, name, definition, mounts=None):
    """{target: {host, mode}}: the folders the start A gives server NAME (DEFINITION) - MOUNTS (its --mcp-mount for
    NAME; None: none) and each folder the definition binds to a marker (FOLDER_MARKERS) that MOUNTS does not name, the
    markers MOUNTS names resolved too: the exchange folder (the default: session_folder, writable, the agent's
    /mcp/NAME as well), the empty one (only the server's), or the first workspace of A (start_workspace). The project
    takes the mode the start gives it - `workspace` without a mode is read-only (parse_start_mount), never the
    definition's - and only a definition's own @workspace the start does not name keeps the mode it was stored with. A server bound so runs one instance per workspace or session, and its own folders (own_folder)
    are that workspace's too (workspace_folder): what it writes for one project never reaches another project's start
    through them. MOUNTS where nothing is bound. ValueError where a folder is bound and A is no start with a
    workspace, or a session."""
    given = mounts or {}
    marked = {mount["target"]: mount["host"] for mount in definition.get("mounts", []) if isinstance(mount, dict)
              and mount.get("host") in FOLDER_MARKERS and mount.get("target") not in given}
    marked.update({target: chosen["host"] for target, chosen in given.items() if chosen.get("host") in FOLDER_MARKERS})
    if not marked:
        return mounts
    kept = {target: chosen for target, chosen in given.items() if target not in marked}
    workspace = start_workspace(a)
    needs_workspace = [target for target, marker in marked.items() if marker == WORKSPACE_HOST]
    if needs_workspace and workspace is None:
        raise ValueError(f"MCP server {name} works on the workspace of the start that uses it ({', '.join(needs_workspace)}: "
                         "the start's workspace), so it starts with such a start: a start with --mcp "
                         f"{name}, or sandbox-ai mcp start {name} --for START; for a folder of its own: sandbox-ai mcp "
                         f"set {name} --mount {needs_workspace[0]}=FOLDER")
    own = {}
    if workspace is not None:
        own = {mount["target"]: {"host": str(workspace_folder(name, mount["target"], workspace)), "mode": None}
               for mount in definition.get("mounts", []) if isinstance(mount, dict)
               and mount.get("target") not in given and is_own_folder(name, mount.get("target"), mount.get("host"))}
    resolved = {}
    for target, marker in marked.items():
        if marker in SESSION_MARKERS:
            kind = marker[1:]
            resolved[target] = {"host": str(session_folder(a, name, kind)), "mode": "rw", "folder": kind}
            continue
        mode = (given.get(target) or {}).get("mode")
        shared = shared_folder(workspace)
        if shared:
            # (2026-11-29: "MCP server cfr: mount /work /tmp is or holds /tmp/sandbox-ai-1000, sandbox-ai's SSH
            # connections" - cfr's default /work, bound to a start whose workspace was the temporary directory.) A
            # default never hands a server what your other programs share: its /work is a folder of its own for that
            # workspace then (made before it starts, empty), said with where it is and how to give it another one. A
            # folder you give it (--mcp-mount, mcp set --mount) is yours to choose, as before.
            resolved[target] = {"host": str(workspace_folder(name, target, workspace)), "mode": mode, "project": True}
            launcher().warner()(
                f"MCP server {name}: its {target} is the start's workspace by default, and this start's "
                f"({workspace}) is {shared}, which your other programs share: it gets a folder of its own instead "
                f"({resolved[target]['host']}: put there what it shall work on), or give it one: --mcp-mount "
                f"{name}:{target}=FOLDER")
        else:
            resolved[target] = {"host": workspace, "mode": mode, "project": True}  # (project: with_mounts)
    return {**kept, **own, **resolved}


def start_exchange_folders(a):
    """{server: host folder} of the exchange folders the start A gives its MCP servers (--mcp; each one's definition,
    or its --mcp-mount NAME:/work=exchange): what the agent's sandbox mounts one by one at /mcp/SERVER, on its /mcp
    (the launcher's exchange_mounts). The agent writes in /mcp, and a server's container is started for each connection
    with the folder's path. The bridge looks at the folder before each (runtime.mounts_changed: a link, another
    folder - refused), but Podman resolves the path again some hundred milliseconds later, and the agent, who opens the
    connection, chooses the moment: a name it could rename it would replace by a link to a folder of yours right after
    the look, and that connection's /work would be that folder (review 0.2.80 e). A mount point is renamed and removed
    by nobody inside the sandbox. {} for a start with none, and for a server whose folders cannot be told (its start
    says why)."""
    found = {}
    try:
        servers = start_servers(a)
    except (ValueError, OSError):
        return found
    for name in dict.fromkeys(str(n) for n in getattr(a, "mcp", None) or []):
        definition = servers.get(name)
        if not isinstance(definition, dict) or not isinstance(definition.get("mounts"), list):
            continue
        try:
            given = start_change(a, name)[1] or {}
            for mount in definition["mounts"]:  # (as start_folders resolves them: the start's word, else the definition's)
                if isinstance(mount, dict) and ((given.get(mount.get("target")) or {}).get("host")
                                                or mount.get("host")) == EXCHANGE_HOST:
                    found[server_of(name)] = session_folder(a, name, "exchange")
        except (ValueError, OSError):
            continue
    return found


def is_session_folder(host):
    """Whether HOST is a folder sandbox-ai makes for a session's server (exchange_base: SESSIONS/KEY/mcp-folders/KIND/NAME
    of a kept start, or exchange/RUN/KIND/NAME of the state directory), exactly - named by the state directory as this
    environment names it or as it resolves. What check_image_mounts says nothing of: it is no risk you chose, and made
    for that server alone."""
    if not isinstance(host, str) or host in FOLDER_MARKERS or not os.path.isabs(host):
        return False
    path = Path(os.path.normpath(host))
    if len(path.parents) < 5 or path.parent.name not in ("exchange", "empty"):
        return False
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai"
    roots = [state / "exchange"]
    with contextlib.suppress(Exception):
        roots.append(launcher().load_sessions_module().root())
    for root in roots:
        for named in dict.fromkeys([Path(os.path.normpath(root)), Path(os.path.normpath(root)).resolve()]):
            if root == roots[0] and path.parents[2] == named or root != roots[0] and path.parents[3] == named \
                    and path.parents[1].name == "mcp-folders":
                return True
    return False


def make_session_folder(name, given):
    """The folder GIVEN ({host, folder}: session_folder) of server NAME made 0700 (its parents too), empty, where it is
    not there yet; ValueError where it is a link or no folder - the agent writes in the exchange folder's parent
    (its /mcp) and could have put a link there that the server's mount would follow. The path."""
    path = Path(given["host"])
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise ValueError(f"MCP server {name}: {path} (its exchange folder of this session) is a link or no folder - "
                         "something put it there; remove it (sandbox-ai never follows it)")
    try:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    except OSError as exc:
        raise ValueError(f"MCP server {name}: its exchange folder {path} cannot be made: {exc.strerror or exc}") from None
    return path


def exchange_note(name, path, free=None):
    """(text, loud) the start says of server NAME's exchange folder PATH (mcp_exchange.disk_note): where it is, how the
    agent reaches it, and the space free on its disk."""
    x = exchange_module()
    return x.disk_note(server_of(name), path, x.free_bytes(path) if free is None else free)


def make_workspace_folders(name, a, mounts, say=None):
    """The folders of the start A among MOUNTS (start_folders' for server NAME) that sandbox-ai makes before its instance
    starts: the session's (exchange, empty: 0700, empty, said with the free space of its disk - SAY(text, loud),
    default: stderr, a warning where it is low) and the own folders of the workspace of A (0700, never through a
    link: make_own_folder)."""
    workspace = start_workspace(a)
    for target, given in (mounts or {}).items():
        if given.get("folder") in ("exchange", "empty"):
            path = make_session_folder(name, given)
            if given["folder"] == "exchange":
                text, loud = exchange_note(name, path)
                if say is not None:
                    say(text, loud)
                elif loud:
                    launcher().warner()(text)
                else:
                    print(f"agent-sandbox: {text}", file=sys.stderr)
            continue
        if workspace and given.get("host") == str(workspace_folder(name, target, workspace)):
            make_own_folder(name, target, out=lambda line: None, workspace=workspace)


def mount_exchange_live(record, a, name, out=print):
    """SERVER's exchange folder of the start A (exchange_base) mounted at /mcp/SERVER in the running sandbox RECORD - for
    a server attached while it runs (attach_live, mcp_change.change): the folder is made by the server's own start
    (make_workspace_folders), the agent's /mcp is a read-only folder of mount points and cannot be given it any other
    way (mcp_exchange.attach_live). Nothing where the server works on another folder; a folder the start mounted
    already stays as it is. Never raises: what cannot be mounted is said in one line (the server works all the same;
    the agent has the folder after a restart of the start). "mounted" or None."""
    server = server_of(name)
    try:
        base = exchange_base(a)
        if base is None or not (base / "exchange" / server).is_dir():
            return None
        if launcher().machine_record(record) or record.get("podman_url"):
            raise ValueError("it runs in podman machine's VM or on another Podman service: a folder cannot be mounted "
                             "into it while it runs")
        return exchange_module().attach_live(record, base, server)
    except (OSError, ValueError, RuntimeError) as exc:
        out(f"  the agent's /mcp/{server} is not mounted while it runs ({shown_text(str(exc))}): the exchange folder "
            "is there for the server; the agent has it after a restart of the start (sandbox-ai resume NAME --restart)")
        return None


def remove_exchange(a):
    """The session folders of the start A that has no session of its own (exchange_base: the state directory's
    exchange/RUN), removed - at the end of its run. A kept start's are in its session's directory, which goes with it.
    The folder removed, or None."""
    kind, key = exchange_key(a)
    base = exchange_base(a)
    if kind != "run" or base is None or not base.is_dir() or base.is_symlink():
        return None
    exchange_module().remove_tree(base)
    return base


EXCHANGE_SHOWN = 200  # folders of one start and kind that `mcp exchange` lists (exchange_rows)


def exchange_rows(start=None, server=None):
    """[{"start", "server", "kind", "path", "agent", "bytes", "complete", "free"}] of the session folders (exchange: the
    agent's /mcp/SERVER, empty: only the server's) that exist: each kept start's (its directory's mcp-folders/) and each
    run's (the state directory's exchange/RUN); START: only that start's (a name or an id of `sandbox-ai list`), SERVER:
    only that server's. "bytes" what the files take (complete False: counted only up to a limit), "free" the bytes free
    on its disk. ValueError for a start that is not there."""
    x = exchange_module()
    sessions = launcher().load_sessions_module()
    places = []  # (start name, base)
    if start is not None:
        try:
            key = sessions.resolve(start)
            places.append((str(start), sessions.session_dir(key) / "mcp-folders"))
        except ValueError:
            run = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "exchange" / \
                str(start)
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", str(start)) or not run.is_dir():
                raise ValueError(f"No start called {shown_text(str(start))} (sandbox-ai list)") from None
            places.append((str(start), run))
    else:
        try:
            for directory in sorted(sessions.root().iterdir()):
                if directory.is_dir() and not directory.is_symlink() and (directory / "mcp-folders").is_dir():
                    try:
                        label = sessions.display(directory.name, sessions.load(directory.name))
                    except (OSError, ValueError, TypeError):
                        label = directory.name  # (a damaged record: its folders are there all the same)
                    places.append((label, directory / "mcp-folders"))
        except OSError:
            pass
        runs = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "exchange"
        try:
            places += [(entry.name, entry) for entry in sorted(runs.iterdir()) if entry.is_dir() and not entry.is_symlink()]
        except OSError:
            pass
    found = []
    for name, base in places:
        for kind in ("exchange", "empty"):
            try:
                if server is not None:  # (the one asked for, whatever else is there)
                    folders = [base / kind / server] if re.fullmatch(MCP_NAME_PATTERN, str(server)) else []
                else:
                    # (the agent makes folders in its /mcp as it likes: the first EXCHANGE_SHOWN names, never all of
                    # a hundred thousand with their sizes)
                    with os.scandir(base / kind) as entries:
                        folders = [base / kind / entry for entry in heapq.nsmallest(
                            EXCHANGE_SHOWN, (entry.name for entry in entries))]
                folders = [path for path in folders if path.is_dir() and not path.is_symlink()]
            except OSError:
                continue
            for path in folders:
                size, complete = x.folder_size(path)
                found.append({"start": name, "server": path.name, "kind": kind, "path": str(path),
                              "agent": x.agent_path(path.name) if kind == "exchange" else None, "bytes": size,
                              "complete": complete, "free": x.free_bytes(path)})
    return found


def exchange_cli(a):
    """`sandbox-ai mcp exchange [START [NAME]] [--empty] [--json]`: the session folders of the MCP servers (exchange_rows)
    with their sizes; with --empty (START and NAME given) the folder of that server emptied - the folder itself stays."""
    x = exchange_module()
    rows = exchange_rows(a.start, a.server)
    if a.empty:
        if not a.start or not a.server:
            raise ValueError("--empty takes the start and the server: sandbox-ai mcp exchange START NAME --empty")
        if not rows:
            raise ValueError(f"{shown_text(a.start)} has no folder of {shown_text(a.server)} (sandbox-ai mcp exchange "
                             f"{shown_text(a.start)})")
        removed = sum(x.empty_folder(row["path"]) for row in rows)
        if a.json:
            print(json.dumps({"emptied": [row["path"] for row in rows], "removed": removed}, indent=2))
        else:
            print(f"sandbox-ai mcp: {shown_text(a.server)}'s folder of {shown_text(a.start)} is empty now ({removed} "
                  "entries removed)")
        return 0
    if a.json:
        print(json.dumps({"folders": rows}, indent=2))
        return 0
    for row in rows:
        left = f", {x.size_text(row['free'])} free on its disk" if row["free"] is not None else ""
        where = f"the agent's {row['agent']}" if row["agent"] else "only the server sees it"
        print(f"{shown_text(row['start'])}: {shown_text(row['server'])} {row['kind']} {row['path']} - "
              f"{'' if row['complete'] else 'at least '}{x.size_text(row['bytes'])} ({where}{left})")
    counts = collections.Counter((row["start"], row["kind"]) for row in rows)
    for (name, kind), count in sorted(counts.items()):
        if count >= EXCHANGE_SHOWN and not a.server:
            print(f"sandbox-ai mcp: {shown_text(name)}: only the first {EXCHANGE_SHOWN} {kind} folders are listed "
                  f"(sandbox-ai mcp exchange {shown_text(name)} NAME shows one)")
    if not rows:
        print("sandbox-ai mcp: no exchange or empty folders (a server's /work is one of them by default; "
              "sandbox-ai mcp set NAME --mount /work=exchange|empty|workspace|FOLDER)")
    return 0


def sweep_exchange(live=(), older=3600, now=None):
    """The run's exchange folders of the state directory that no run of LIVE (run ids) uses any more and that nobody made
    within OLDER seconds (a start in the middle of starting has not registered its run yet), removed: a start that was
    killed, or whose sandbox outlived its launcher, left its folder. The names removed."""
    root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "exchange"
    removed, now = [], time.time() if now is None else now
    try:
        entries = sorted(root.iterdir())
    except OSError:
        return removed
    for entry in entries:
        if entry.name in live or entry.is_symlink() or not entry.is_dir():
            continue
        with contextlib.suppress(OSError):
            if now - entry.stat().st_mtime < older:
                continue
            exchange_module().remove_tree(entry)
            removed.append(entry.name)
    return removed


def creatable(path):
    """Whether the folder PATH (not there) could be made: its first existing parent a folder you can write."""
    parent = Path(path).parent
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    return parent.is_dir() and os.access(parent, os.W_OK | os.X_OK)


def mount_host(value, host, mode, create=False, out=None, option="--mount"):
    """The folder HOST (of --mount VALUE) on this machine, resolved: a folder that is there; for MODE rw one that is
    not there yet is created with CREATE (0700, its parents as needed; OUT says so), else only checked to be creatable.
    ValueError where it is no folder, a read-only one is missing, or it cannot be created. OPTION: how VALUE was
    given (--mount of mcp add/set, a start's --mcp-mount NAME:TARGET=HOST), named so in what is said."""
    help_text = MOUNT_HELP if option == "--mount" else START_MOUNT_HELP
    if not host or not os.path.isabs(os.path.expanduser(host)):
        raise ValueError(f"{option} {value}: HOST must be an absolute folder of this machine (or ~/...). {help_text}")
    path = Path(os.path.expanduser(host)).resolve()
    if path.exists():
        if not path.is_dir():
            raise ValueError(f"{option} {value}: {path} on {this_machine()} is not a folder. {help_text}")
        return path
    # (one of sandbox-ai's own folders in your HOME - ~/sandbox-ai/PRESET/NAME, a preset's default folder - is made
    # like a writable one, whatever its mode: the launcher's managed_source)
    if mode != "rw" and launcher().managed_source(host) is None:
        hint = sandbox_path_hint(value, path)
        container = container_side_hint(value, host)
        text = (f"{option} {value}: the folder {path} is not there on {this_machine()}; a read-only folder "
                f"must be there (a writable one, :rw, is created)." + (hint or container + f" {help_text}"))
        if hint or container or not creatable(path):
            raise ValueError(text)
        # (user 2026-12-09, a preset's folder: what the start lacks is offered and made - the folder, empty - as the
        # sandbox's own --mount is (mount_fix); never a path of the sandbox's own, never where it cannot be made, a
        # name that reads like a file only shown. The path as written, not resolved: `folder create` refuses a
        # dangling link, and must not be handed where it leads.)
        given = os.path.abspath(os.path.expanduser(host))
        name = PurePosixPath(given)
        manual = ("its name reads like a file's: which of the two it is, is yours to say"
                  if name.suffix or name.name.startswith(".") else "")
        fixes = launcher().FIXES
        title = "make it: a folder (mkdir) or a file (touch)" if manual else "make it, empty (a folder of yours, 0700)"
        command = [["mkdir", "-p", given]] if manual else [["sandbox-ai", "folder", "create", "--", given]]
        raise fixes.Missing(text, [fixes.fix("folder", given,
                                             f"the folder {shown_text(given)} of {option} {shown_text(value)} is not "
                                             "there", title, command, duration="seconds", manual=manual)])
    parent = path.parent
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    if not parent.is_dir() or not os.access(parent, os.W_OK | os.X_OK):
        raise ValueError(f"{option} {value}: {path} is not there on {this_machine()} and cannot be created ({parent} is "
                         "not a folder you can write)." + (sandbox_path_hint(value, path)
                                                           or container_side_hint(value, host) + f" {help_text}"))
    if create:
        try:
            path.mkdir(mode=0o700, parents=True)
        except OSError as exc:
            raise ValueError(f"{option} {value}: {path} cannot be created: {exc.strerror or exc}") from None
        (out or print)(f"sandbox-ai mcp: created {path}")
    return path


def chosen_folder(value, target, word, mode, option):
    """{target, host: the marker, mode} of the folder WORD (exchange, empty, workspace; or @word) chosen for TARGET by
    VALUE (OPTION: how it was given); MODE None where the value names none. The exchange and the empty folder are
    /work's and writable (the server and the agent put files there); only the project's takes a mode, and without
    one it is read-only whatever the entry or the definition declares (user 2026-12-15: writable only with an
    explicit :rw). ValueError says what is wrong."""
    marker = marker_of(folder_word(word))
    if marker in SESSION_MARKERS:
        if target != WORKSPACE_TARGET:
            raise ValueError(f"{option} {shown_value(value)}: {folder_word(word)} is a folder of the session for "
                             f"/work only (the server's other folders are its own, or a folder of yours)")
        if mode:
            raise ValueError(f"{option} {shown_value(value)}: {folder_word(word)} takes no :ro or :rw - the server "
                             "and the agent write there")
        return {"target": target, "host": marker, "mode": "rw"}
    return {"target": target, "host": marker, "mode": mode or "ro"}


def entry_mounts(entry, mounts, create=False, out=None, local=None, defaults=True):
    """[{target, host, mode}] of the --mount TARGET=HOST[:ro|rw] values MOUNTS for catalog ENTRY (as the server LOCAL,
    default: the entry's name): only the targets it takes, each once; the host folders checked (mount_host: a writable
    one created with CREATE); HOST default: that folder's default (default_mount), @workspace: the start's workspace.
    With DEFAULTS every folder the entry declares and MOUNTS leaves out gets its default (in the entry's order);
    without, a required one left out is refused (mcp set --no-mounts)."""
    local = local or entry.get("name")
    known = {m.get("target"): m for m in entry.get("mounts", []) if isinstance(m, dict)}
    given = {}
    for value in mounts:
        target, sep, rest = value.partition("=")
        explicit = rest.endswith((":ro", ":rw"))
        host, _, mode = rest.rpartition(":") if explicit else (rest, "", "ro")
        if not sep or target not in known:
            raise ValueError(f"{MOUNT_HELP}. {entry['name']} takes "
                             + (", ".join(t for t in known if t) or "no folders") + f", not {shown_value(value)}")
        if target in given:
            raise ValueError(f"--mount {target}: given twice")
        if host == DEFAULT_HOST or folder_word(host):
            if host == DEFAULT_HOST:
                folder = default_mount(entry, local, known[target])
                # (the default of /work is the exchange folder, always writable: a :ro or :rw that older forms add to
                # `default` means nothing for it and is not an error)
                given[target] = {**folder, "mode": mode if explicit and folder["host"] not in SESSION_MARKERS
                                 else folder["mode"]}
            else:
                given[target] = chosen_folder(value, target, host, mode if explicit else None, "--mount")
            continue
        path = mount_host(value, host, mode or "ro", create, out)
        given[target] = {"target": target, "host": str(path), "mode": mode or "ro"}
    if defaults:
        for target, mount in known.items():
            if target not in given and isinstance(target, str) and MOUNT_TARGET.fullmatch(target) \
                    and ".." not in target.split("/"):
                given[target] = default_mount(entry, local, mount)
    missing = [t for t, m in known.items() if m.get("required") and t not in given]
    if missing:
        raise ValueError(f"{entry['name']} needs --mount {missing[0]}=HOST (HOST: a folder on this machine)")
    return [given[target] for target in known if target in given]


def recommended_limits(entry):
    """The limits catalog ENTRY recommends (its "limits", or rootfs.json's for it: catalog_entries), checked; {} when
    it names none or ones that are not valid (a server is added with the defaults then)."""
    try:
        return checked_limits(entry.get("limits") or {}, f"{entry.get('name')}: limits")
    except ValueError:
        return {}


def cpus_number(text):
    """A CPU limit (checked_cpus's text) as the number a definition keeps: 2, 1.5."""
    number = float(text)
    return int(number) if number.is_integer() else number


def definition_from_entry(entry, mounts=(), env=(), network=None, memory=None, pids=None, vpn=None, cpus=None,
                          create=False, out=None, tmp=None, allow_private=(), allow_tcp=(), local=None,
                          allow_hosts=(), tls_check=None):
    """A definition for ENTRY with the folders, variables and network given on the command line; the limits given, else
    those the entry recommends (recommended_limits), else none (the defaults). CREATE: a writable folder that is not
    there yet is created (mount_host). NETWORK: the entry's own unless given (an allowlist entry: only its hosts; one
    whose target is your own, own_target_entry: targets); ALLOW_PRIVATE, ALLOW_TCP: parts of your network opened to
    it (--allow-private, --allow-tcp); ALLOW_HOSTS: names a targets server reaches (--allow-host). LOCAL: the server's
    name (its own folders' names; default: the entry's). NETWORK "session": egress-all kept to the session (scope);
    TLS_CHECK: the check of the names its connections say for this server (None: your default decides)."""
    digest, image = entry.get("digest"), entry.get("image")
    if entry.get("kind") != "oci" or not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError(f"{entry.get('name')}: the catalog has no digest for it yet (not published): sandbox-ai mcp "
                         f"add {entry.get('name')} --build builds it here from its reviewed source and adds it "
                         "unsigned (asked first)")
    wanted = network_value(entry.get("network", "none"))  # (a catalog in the new words too)
    if wanted == "full" and own_target_entry(entry):
        wanted = "targets"  # (its target is yours: only what you release, never the whole internet)
    network = wanted if network is None else network_value(network)
    scope = None
    if network == SESSION_WORD:
        network, scope = "full", "session"
    if network not in NETWORKS:
        raise ValueError(f"--network must be {NETWORK_CHOICES_TEXT}")
    if tls_check is not None and network != "full":
        raise ValueError(f"{entry.get('name')}: --tls-check is for a server of the network egress-all or session "
                         "(its connections are the session's)")
    if network == "allowlist" and (wanted != "allowlist" or not entry.get("hosts")):
        raise ValueError(f"{entry.get('name')}: its catalog entry has no hosts to keep it to (network "
                         f"{network_word(wanted)}): give --network egress-all (the internet, not your network) or "
                         "offline")
    limits = {**recommended_limits(entry),
              **checked_limits({key: value for key, value in (("memory", memory), ("cpus", cpus), ("pids", pids),
                                                              ("tmp", tmp)) if value}, "--memory/--cpus/--pids/--tmp")}
    # --env NAME (required as the entry says, else optional), NAME=VALUE (never for a secret), NAME@SECRET; a required
    # one not given is declared by its own name (said here: where its value comes from when the server starts)
    variables = entry_variables(entry, env, declare_required=True)
    named = {parse_env_spec(spec, "--env", check=False)[0] for spec in env or ()}
    for item in entry.get("env", []) if isinstance(entry.get("env"), list) else []:
        name = item.get("name") if isinstance(item, dict) else None
        if isinstance(name, str) and item.get("required") and name not in named and out is not None:
            out(f"{entry.get('name')}: {name} is read from your environment, else from the secret {name} of "
                f"sandbox-ai secrets, when the server starts (sandbox-ai secrets set {name}; --env {name}@SECRET "
                "names another secret)")
    definition = {"image": f"{image}@{digest}", "network": network,
                  "mounts": entry_mounts(entry, mounts, create, out, local=local), **variables,
                  "description": str(entry.get("title") or entry.get("name")),
                  "source": str(entry.get("id") or entry.get("name"))}
    if isinstance(entry.get("rules"), dict):  # the entry's own rules for its tools, signed with the catalog
        definition["own_rules"] = checked_own_rules(entry["rules"], str(entry.get("name")))
    if "memory" in limits:
        definition["memory"] = limits["memory"]
    if "cpus" in limits:
        definition["cpus"] = cpus_number(limits["cpus"])
    if "pids" in limits:
        definition["pids"] = limits["pids"]
    if "tmp" in limits:
        definition["tmp"] = limits["tmp"]
    if network == "allowlist":
        definition["hosts"] = [str(host) for host in entry.get("hosts") or []]
    if allow_private:
        definition["allow_private"] = list(allow_private)
    if allow_tcp:
        definition["allow_tcp"] = list(allow_tcp)
    if allow_hosts:
        if network != "targets":
            raise ValueError(f"{entry.get('name')}: --allow-host names a target of a server with --network targets; "
                             "give the others --allow-tcp IP:PORT")
        definition["allow_hosts"] = list(allow_hosts)
    if vpn:
        definition["vpn"] = vpn
    if entry_tool_timeout(entry) is not None:
        definition["tool_timeout"] = entry_tool_timeout(entry)
    if "pid1" in entry:  # checked with the rest (validated_image): a value that is not "server" is refused
        definition["pid1"] = entry["pid1"]
    if "tmp_exec" in entry:  # checked with the rest: only true is taken
        definition["tmp_exec"] = entry["tmp_exec"]
    if scope:
        definition["scope"] = scope
    if tls_check is not None:
        definition["tls_check"] = tls_check
    return validated_image(definition, entry["name"])


def check_signature(entry, unsigned=False, out=print):
    """Refuse ENTRY unless its catalog is signed by a trusted MCP key (catalog_signature); UNSIGNED takes an
    unsigned one anyway (a catalog of your own, say), never a signature that does not verify. OUT gets the note on
    an unsigned one; add() passes a list and says it once the server is added (an entry refused afterwards, one
    without a digest say, is not "added unsigned")."""
    signature = entry.get("_signature") or {"state": "unsigned", "reason": "no signature was read"}
    if signature["state"] == "good":
        return {"signed_by": signature["signer"]}
    if signature["state"] == "bad":
        raise ValueError(f"{entry.get('name')}: the catalog's signature does not verify ({signature['reason']}); "
                         "nothing of it is used")
    if not unsigned:
        raise ValueError(f"{entry.get('name')}: its catalog is not signed by a trusted key ({signature['reason']}), "
                         "so nobody vouched that it is built from its pinned sources and works with sandbox-ai; "
                         "--unsigned adds it anyway")
    out(f"sandbox-ai mcp: {entry.get('name')}: added unsigned ({signature['reason']})")
    return {"signed_by": None}


_progress = None


def progress_module():
    """progress.py: podman's pull output, bounded and readable (it took minutes in silence)."""
    global _progress
    if _progress is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_progress_for_mcp", HERE / "progress.py")
        with LOADING:
            if _progress is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _progress = loaded
    return _progress


def pull_image(image, local, out=print, popen=subprocess.Popen):
    """Pull IMAGE for the server LOCAL, what podman does said as it goes (its layers counted, the time it took);
    CalledProcessError when it fails (its last lines said)."""
    progress = progress_module()
    argv = ["podman", "pull", image]
    begun = time.monotonic()
    status = progress.stream(argv, f"pulling the image of {local}", progress.Progress(out=out, prefix="sandbox-ai mcp"),
                             popen=popen)
    LOG.ran("mcp", f"pull the image of {local}", argv, begun, returncode=status)
    if status != 0:
        raise subprocess.CalledProcessError(status, argv)


PULL_RESERVE = 256 << 20        # bytes left free beside a pulled image (the running starts write there too)
PULL_UNKNOWN = 1 << 30          # what an image is taken to need when its catalog names no size
PULL_FACTOR = 3                 # an image takes about this many times its rootfs archive (compressed) unpacked


def podman_storage():
    """Podman's image store (podman info: GraphRoot), else None (no Podman, no answer within 30 s)."""
    try:
        found = subprocess.run(["podman", "info", "--format", "{{.Store.GraphRoot}}"], stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    root = (found.stdout or "").strip().splitlines()[-1:] if found.returncode == 0 else []
    return root[0] if root and os.path.isabs(root[0]) else None


def check_pull_room(local, entry):
    """Before `mcp add` pulls the image of catalog ENTRY for LOCAL: a ValueError when Podman's image store (and the
    run directory under XDG_RUNTIME_DIR) has less room than the image needs (PULL_FACTOR times the size of its rootfs
    archive in the catalog, else PULL_UNKNOWN) and PULL_RESERVE more - said with the file system, its free bytes and
    inodes and the size needed. A pull that fills the disk fails half-way (Podman: no space left on device) and takes
    the room every running start writes its logs into with it (user report 2026-11-20)."""
    size = rootfs_size(entry)
    need = size * PULL_FACTOR if size else PULL_UNKNOWN
    S = statedirs_module()
    paths = [path for path in (podman_storage(), os.environ.get("XDG_RUNTIME_DIR")) if path]
    short = S.space_short(paths[:1], need + PULL_RESERVE, 1000) + S.space_short(paths[1:], PULL_RESERVE, 1000)
    if not short:
        return
    how = (f"about {S.human(need)} ({PULL_FACTOR} times its {S.human(size)} archive in the catalog)" if size else
           f"about {S.human(need)} (its catalog names no size)")
    raise ValueError(f"{local} is not added: not enough room to pull its image, which needs {how}, and "
                     f"{S.human(PULL_RESERVE)} stay free for the running starts: "
                     + "; ".join(text for _, text in short)
                     + ". Free space - sandbox-ai gc --check shows what can go (the app: Storage) - then add it again"
                     " (--no-pull when its image is there already)")


def add(name, local=None, mounts=(), env=(), network=None, memory=None, pids=None, catalogs=None,
        pull=True, fetch=None, out=print, vpn=None, unsigned=False, backend=None, cpus=None, tmp=None,
        allow_private=(), allow_tcp=(), built=None, burp=None, probe_url=None, endpoint=None, allow_hosts=(),
        allow_given=None, accept_terms=False, confirm_terms=None, tls_check=None):
    """sandbox-ai mcp add: write the definition of catalog entry NAME into mcp.json, once its catalog's signature
    verified (or UNSIGNED): for Podman its image pulled by digest, for Bubblewrap its rootfs fetched, checked and
    unpacked (BACKEND podman, bwrap or both; default: Podman when it is there or the entry has no rootfs). The limits
    given, else those the entry recommends; a writable folder that is not there yet is created (once all is checked).
    BUILT ({"image", "digest", "record"}: mcp_build.build_and_add, `mcp add --build`): the entry has no image of its
    own, this one was built here from its source - added unsigned ("signed_by": null, "built": RECORD), whatever its
    catalog's signature says of the entry; nothing is pulled. BURP ({"mode", "url", "jar", "edition"}: --burp-*): the
    catalog's Burp in host mode (its default) or container mode (burp.py shaped, then after_add). ENDPOINT ({"url",
    "token_secret"}: --endpoint, --endpoint-token): an endpoint entry - its server runs on a machine of yours, reached
    by the relay at its address (endpoints.py shaped, then after_add: the files of its image, the steps there).
    An entry with license terms (mcp_terms.py) is added only once they are accepted: ACCEPT_TERMS (--accept-terms), its
    variable among ENV, an acceptance kept from before, or CONFIRM_TERMS(text) -> bool (a terminal's question); it is
    then given that variable. One built here (BUILT) was gated by mcp_build.build_and_add already."""
    LOG.info("mcp", f"add asked: {name}" + (f" as {local}" if local else "") + (f", backend {backend}" if backend else ""))
    entries, problems = catalog_entries(catalogs, fetch)
    for problem in problems:
        LOG.warning("mcp", f"catalog not read: {problem}")
        out(f"sandbox-ai mcp: catalog not read: {problem}")
    entry = find_entry(entries, name)
    terms = terms_module().checked(entry)
    if terms is not None and built is None:
        terms_module().gate(terms, entry["name"], env, accept_terms, confirm_terms, out)
        env = terms_module().with_accept(env, terms)
    elif accept_terms and terms is None:
        out(f"sandbox-ai mcp: {entry.get('name')} has no license terms to accept: --accept-terms is not needed")
    unsigned_note = []
    signed = check_signature(entry, unsigned, unsigned_note.append)
    if built is not None:
        # Built here (its catalog lists it, unpublished): the image is nobody's signed one, the note says so.
        entry = {**entry, "kind": "oci", "image": built["image"], "digest": built["digest"]}
        entry.pop("rootfs", None)
        signed, backend, pull = {"signed_by": None}, "podman", False
        unsigned_note = [f"sandbox-ai mcp: {entry.get('name')}: built here from {built['record']['repository']} at "
                         f"{built['record']['commit'][:12]}, not signed (no signature covers this image)"]
    backend = backend or ("podman" if shutil.which("podman") or not entry.get("rootfs") else "bwrap")
    if backend not in ("podman", "bwrap", "both"):
        raise ValueError("--backend is podman, bwrap or both")
    local = local or entry["name"]
    if not re.fullmatch(MCP_NAME_PATTERN, local) or local in BUILTIN:
        raise ValueError(f"invalid or reserved server name: {local}")
    if endpoints_module().is_endpoint_entry(entry) and (allow_private or allow_tcp or allow_hosts or allow_given == "yes"
                                                        or network_value(network) not in (None, "none")):
        # (said before anything else refuses it: it runs no container here, so it has no network of its own)
        raise ValueError(endpoint_refusal(local or entry.get("name"), {"endpoint": "a machine of yours"},
                                          "--network, --allow-private, --allow-tcp, --allow-host and --allow-given"))
    definition = {**definition_from_entry(entry, mounts, env, network, memory, pids, vpn, cpus=cpus, tmp=tmp,
                                          allow_private=allow_private, allow_tcp=allow_tcp, local=local,
                                          allow_hosts=allow_hosts, out=out, tls_check=tls_check),
                  **signed,
                  **({"catalog": entry["_catalog"]} if isinstance(entry.get("_catalog"), str) else {}),
                  **({"built": dict(built["record"])} if built is not None else {})}
    if burp is None and str(entry.get("id") or "") == burp_module().SOURCE:
        burp = {}  # the catalog's Burp: host mode unless container mode is asked for
    if burp is not None:
        definition = validated_image(burp_module().shaped(
            local, definition, burp, entry, out, secret_exists=lambda secret: secret_value(secret) is not None,
            is_own=is_own_folder), entry["name"])
    elif endpoints_module().is_endpoint_entry(entry):
        definition = validated_image(endpoints_module().shaped(local, definition, endpoint or {}, entry),
                                     entry["name"])
    elif endpoint:
        raise ValueError(f"--endpoint and --endpoint-token are for an endpoint entry (one that runs on a machine of "
                         f"yours, such as x64dbg), not {entry.get('name')}")
    if built is not None:
        definition = validated_image(definition, entry["name"])
    if backend in ("bwrap", "both"):
        definition = validated_image({**definition, "rootfs": entry_rootfs(entry, fetch)}, entry["name"])
    if backend == "bwrap":
        definition.pop("image")
        pull = False
    if "endpoint" in definition and (network_value(network) not in (None, "none") or allow_hosts or
                                     allow_given == "yes"):
        # (Burp's host mode, an endpoint entry: no container of it runs here - nothing to give it or release)
        raise ValueError(endpoint_refusal(local, definition, "--network targets, --allow-host and --allow-given"
                                          if network_value(network) == "targets" or allow_hosts or allow_given
                                          else f"--network {network_word(network_value(network))}"))
    if not (allow_private or allow_tcp or allow_hosts):
        # The target it was given in a variable (-e GITEA_HOST=...): proposed for release (asked on a terminal).
        definition = propose_given(local, definition, entry, out=out, given=allow_given)
    for line in network_said(local, definition, entry, network):
        out(line)
    recommended = {key: value for key, value in recommended_limits(entry).items()
                   if not {"memory": memory, "cpus": cpus, "pids": pids, "tmp": tmp}[key]}
    if recommended:
        out(f"sandbox-ai mcp: {local} gets the limits its catalog entry recommends: {limits_text(recommended)} "
            f"(sandbox-ai mcp set {local} changes them)")
    if "image" in definition or "rootfs" in definition:  # (a folder you chose with a risk: said, then added)
        check_image_mounts(local, definition, remember=False, warn=lambda line: out(f"sandbox-ai mcp: warning: {line}"))
    checked_behind_tor(local, definition, vpn, out, entry)
    create_mounts(definition, out, local, create=False)  # (its own folders: nothing in their way, before the pull)
    if pull:
        check_pull_room(local, entry)
        pull_image(definition["image"], local, out)
    create_mounts(definition, out, local)
    if "burp" in definition:  # container mode: your jar into its /burp; host mode: the extension jar, the endpoint
        definition = validated_image(burp_module().after_add(local, definition, out, probe_url=probe_url),
                                     entry["name"])
    elif "endpoint_entry" in definition:  # its files written for the other machine, the steps there, the endpoint
        definition = validated_image(endpoints_module().after_add(local, definition, out, secret_value=secret_value),
                                     entry["name"])
    write_definition(local, definition)
    for line in unsigned_note:
        out(line)
    form = " and ".join(([definition["image"]] if "image" in definition else []) +
                        ([f"rootfs {definition['rootfs']['sha256'][:12]} (Bubblewrap)"] if "rootfs" in definition else []))
    if built is not None:
        form += ", built here, not signed"
    LOG.info("mcp", f"{local} added ({form}; catalog {definition.get('catalog') or 'none'})")
    if definition.get("mounts"):
        out(f"sandbox-ai mcp: {local}'s folders (in its container: on this machine): {folders_text(local, definition)}"
            + (" - the exchange folder is made for each session (the agent has it as /mcp/" + local + "; copy there "
               "what the server shall work on; copies take space on the host's disk), the project's, read-only unless :rw: "
               "--mount /work=workspace" if any(m["host"] == EXCHANGE_HOST for m in definition["mounts"]) else
               " - the start's workspace is bound at each start, in an instance of that workspace's own"
               if any(m["host"] == WORKSPACE_HOST for m in definition["mounts"]) else "")
            + f" (sandbox-ai mcp set {local} --mount TARGET=FOLDER chooses another; TARGET=default the default)")
    out(f"sandbox-ai mcp: {local} added ({form}); use it with --mcp {local}")
    return definition


def network_said(local, definition, entry=None, given=None):
    """What `mcp add` (and `mcp set`) say of the network the server LOCAL gets: where it reaches, a warning where it
    reaches your local network."""
    network = definition.get("network", "none")
    lines = []
    if network == "allowlist":
        lines.append(f"sandbox-ai mcp: {local} reaches only {', '.join(definition.get('hosts', []))} (its catalog "
                     "entry's hosts, nothing else - not your local network, no DNS of its own)")
    elif network == "full" and egress_goes_to_internet(definition):
        lines.append(f"sandbox-ai mcp: WARNING: {local} reaches the whole public internet (egress-all follows your "
                     "default mcp_egress_default internet), whatever its session's allow-list says: an agent that may "
                     f"reach one host can make it send anything anywhere. Keep it to its session: sandbox-ai mcp set "
                     f"{local} --network session")
    elif network == "full":
        why = "--network session" if definition.get("scope") == "session" else \
            "--network egress-all" if network_value(given) == "full" else "its catalog entry asks for it"
        lines.append(f"sandbox-ai mcp: {local} reaches what the session of the agent that uses it may reach, and asks "
                     f"you about anything else (sandbox-ai approvals; {why}); never your local network"
                     + ("; the names of its TLS connections must be ones its session allows (the TLS name check)"
                        if tls_check_on(definition) else ""))
    elif network == "internet":
        lines.append(f"sandbox-ai mcp: WARNING: {local} reaches the whole public internet (--network internet), "
                     "whatever its session's allow-list says: an agent that may reach one host can make it send "
                     f"anything anywhere. Back to the session's own: sandbox-ai mcp set {local} --network session")
    elif network == "targets":
        why = "--network targets" if network_value(given) == "targets" else "its target is your own"
        opened = [*definition.get("allow_hosts", []), *definition.get("allow_private", []),
                  *definition.get("allow_tcp", [])]
        lines.append(f"sandbox-ai mcp: {local} reaches only the targets you release for it ({why}): "
                     + (", ".join(opened) if opened else "none yet") + " - nothing else, no DNS of its own")
        hint = targets_note(entry)
        if hint and not opened:
            lines.append(f"sandbox-ai mcp: {local}: {hint}")
    note = egress_note(local, definition, entry)
    if note:
        warning = network == "lan" or (network != "targets" and (definition.get("allow_private") or
                                                                 definition.get("allow_tcp")))
        lines.append(f"sandbox-ai mcp: {'warning: ' if warning else ''}{note}")
    return lines


def create_mounts(definition, out=print, name=None, create=True):
    """The writable host folders of DEFINITION that are not there yet, created (mount_host); the folders of server
    NAME's own (own_folder) made 0700 whatever their mode, never through a link (make_own_folder; without CREATE only
    checked); the start's workspace is none of them (bound at each start)."""
    for mount in definition.get("mounts", []):
        if mount["host"] in FOLDER_MARKERS:
            continue
        if name and is_own_folder(name, mount["target"], mount["host"]):
            make_own_folder(name, mount["target"], out, create=create)
        elif create and mount.get("mode") == "rw" and not Path(mount["host"]).exists():
            mount_host(f"{mount['target']}={mount['host']}:rw", mount["host"], "rw", create=True, out=out)


def read_config():
    """(path, document) of the user's mcp.json ({} when there is none)."""
    path = config_file()
    try:
        document = json.loads(path.read_text()) if path.is_file() else {}
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"{path}: invalid JSON: {exc}") from None
    if not isinstance(document, dict):
        raise ValueError(f"{path}: MCP servers must be an object of NAME: definition")
    return path, document


_filelock = None


def config_lock():
    """The lock of a read-modify-write of mcp.json (filelock.py, mcp.json.lock): `mcp add` and `mcp set` run side by
    side (the app's MCP page and a terminal) each read the file and wrote it back whole - one change was lost."""
    global _filelock
    if _filelock is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_filelock_for_mcp", HERE / "filelock.py")
        with LOADING:
            if _filelock is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _filelock = loaded
    return _filelock.locked(config_file())


def write_definition(name, definition):
    """DEFINITION as server NAME in the user's mcp.json, replaced in one step (under config_lock: the other servers'
    definitions as they are now)."""
    settle_exchange()  # (the old defaults first: what is written now is chosen)
    with config_lock():
        path, document = read_config()
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        document[name] = definition
        fd, temporary = tempfile.mkstemp(prefix=".mcp-", dir=path.parent)
        try:
            with os.fdopen(fd, "w") as stream:
                json.dump(document, stream, indent=2)
            os.replace(temporary, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)  # (a full disk: no .mcp-* file left beside it)
            raise


SET_KEYS = ("memory", "cpus", "pids", "tmp", "network", "mounts", "env", "vpn", "recommended", "tool_timeout",
            "allow_private", "allow_tcp", "allow_hosts", "tls_check")


def set_definition(name, changes, entry=None, fetch=None, catalogs=None):
    """(old definition, new definition) of server NAME of the user's mcp.json with CHANGES ({memory, cpus, pids,
    network, mounts: [TARGET=HOST[:ro|rw]], env: [NAME | NAME=VALUE | NAME@SECRET] (all of its variables:
    entry_variables), vpn: PROFILE or None}; a key left out stays as it is; memory,
    cpus or pids None: back to the default), checked as `mcp add` checks them: the mounts and variables against the
    catalog entry (ENTRY, else read from the catalog it was added from), the limits, network and VPN as add takes them.
    Its image, rootfs, signature and catalog stay as they are. Nothing is written or created here (set() does)."""
    if set(changes) - set(SET_KEYS):
        raise ValueError(f"only {', '.join(SET_KEYS)} can be set")
    _path, document = read_config()
    if name not in document:
        if name not in BUILTIN and not name.startswith("team-"):
            raise ValueError(f"MCP server {name} is defined nowhere (not in {config_file()}, not built in, not a team's "
                             f"board): add it with sandbox-ai mcp add {name} (a server of a catalog: sandbox-ai mcp "
                             f"catalog lists them); one a project file's mcp_servers defines is changed there or on "
                             f"the board")
        where = "built in" if name in BUILTIN else "a team's board"
        raise ValueError(f"MCP server {name} is not in {config_file()} ({where}): only a server of yours can be set")
    old = validated({name: document[name]}, config_file())[name]
    if old.get("endpoint") and (network_value(changes.get("network")) not in (None, "none") or
                                any(changes.get(key) for key in OPENED_KEYS)):
        raise ValueError(endpoint_refusal(name, old, "--network, --allow-private, --allow-tcp and --allow-host"))
    new = json.loads(json.dumps(old))
    changes = dict(changes)
    if "tool_timeout" in changes:  # the agents' wait for one of its calls, for a server of either kind
        new.pop("tool_timeout", None)
        timeout = changes.pop("tool_timeout")
        if timeout is not None:
            new["tool_timeout"] = checked_tool_timeout(timeout, "--tool-timeout")
        if not changes:
            return old, (validated_image(new, f"MCP server {name}") if "image" in old or "rootfs" in old
                         else validated({name: new}, config_file())[name])
    if changes.pop("recommended", False):
        # The limits its catalog entry recommends, for those not given here as well.
        recommended = recommended_limits(entry or catalog_entry_of(name, old, fetch, catalogs))
        if not recommended:
            raise ValueError(f"MCP server {name}: its catalog entry recommends no limits (the defaults are its own)")
        changes = {**recommended, **changes}
    limits = checked_limits({key: changes[key] for key in LIMIT_KEYS if changes.get(key) not in (None, "")},
                            f"MCP server {name}")
    if "image" not in old and "rootfs" not in old:
        if set(changes) - set(LIMIT_KEYS):
            raise ValueError(f"MCP server {name} runs a command: its network, folders and VPN are its options in "
                             f"{config_file()}; only --memory, --cpus, --pids and --tmp can be set here")
        options = list(old.get("options", []))
        for key in LIMIT_KEYS:
            if key in changes:
                options = without_option(options, LIMIT_OPTIONS[key])
                if key in limits:
                    options += [LIMIT_OPTIONS[key], str(limits[key])]
        new["options"] = options
        new = validated({name: new}, config_file())[name]
        check_tmp_fits(default_limits(new), f"MCP server {name}")
        return old, new
    for key in LIMIT_KEYS:
        if key in changes:
            new.pop(key, None)
            if key in limits:
                new[key] = cpus_number(limits[key]) if key == "cpus" else limits[key]
    if "network" in changes:
        changes = {**changes, "network": network_value(changes["network"])}
        new.pop("scope", None)  # (egress-all follows your default again unless the new choice is session)
        if changes["network"] == SESSION_WORD:
            changes["network"], new["scope"] = "full", "session"
        if changes["network"] not in NETWORKS:
            raise ValueError(f"--network must be {NETWORK_CHOICES_TEXT}")
        new["network"] = changes["network"]
        if changes["network"] != "full":
            new.pop("tls_check", None)  # (the check is for the session's servers)
        new.pop("hosts", None)
        if changes["network"] == "allowlist":
            # Its catalog entry's hosts, as add takes them.
            source = entry or catalog_entry_of(name, old, fetch, catalogs)
            if network_value(source.get("network")) != "allowlist" or not source.get("hosts"):
                raise ValueError(f"MCP server {name}: its catalog entry has no hosts to keep it to: --network "
                                 "egress-all (the internet, not your network) or offline")
            new["hosts"] = [str(host) for host in source["hosts"]]
        if changes["network"] == "none":
            for key in ("allow_private", "allow_tcp"):
                if not changes.get(key):
                    new.pop(key, None)
        if changes["network"] != "targets" and not changes.get("allow_hosts"):
            new.pop("allow_hosts", None)  # (names you released: a targets server's alone)
    for key in ("allow_private", "allow_tcp", "allow_hosts"):
        if key in changes:
            new.pop(key, None)
            if changes[key]:
                new[key] = list(changes[key])
    if "tls_check" in changes:  # True, False; None: back to your default
        new.pop("tls_check", None)
        if changes["tls_check"] is not None:
            if new.get("network") != "full":
                raise ValueError(f"MCP server {name}: --tls-check is for a server of the network egress-all or "
                                 "session (its connections are the session's)")
            new["tls_check"] = changes["tls_check"]
    if "vpn" in changes:
        new.pop("vpn", None)
        if changes["vpn"]:
            launcher().load_vpn_module().check_name(changes["vpn"])
            new["vpn"] = changes["vpn"]
    if "mounts" in changes or "env" in changes:
        entry = entry or catalog_entry_of(name, old, fetch, catalogs)
        if "mounts" in changes:
            # Those given; every other one its default (--no-mounts, none given: no folder at all).
            new["mounts"] = entry_mounts(entry, changes["mounts"], local=name, defaults=bool(changes["mounts"]))
        if "env" in changes:
            # All of its variables (as add takes them): NAME, NAME=VALUE (never for a secret one), NAME@SECRET.
            new = {**{key: value for key, value in new.items() if key not in ENV_KEYS},
                   **entry_variables(entry, changes["env"])}
    return old, validated_image(new, f"MCP server {name}")


def set_changes(a):
    """The CHANGES of set_definition from `mcp set`'s arguments A (a limit given as "default": back to the default)."""
    changes = {}
    for key in LIMIT_KEYS:
        value = getattr(a, key)
        if value is not None:
            changes[key] = None if str(value).strip().lower() == "default" else value
    if a.network:
        changes["network"] = a.network
    if getattr(a, "tls_check", None) is not None:
        changes["tls_check"] = TLS_CHECK_WORDS[a.tls_check]
    allowed = {"allow_private": getattr(a, "allow_private", None), "allow_tcp": getattr(a, "allow_tcp", None),
               "allow_hosts": getattr(a, "allow_host", None)}
    if getattr(a, "no_allow", False):
        if any(values is not None for values in allowed.values()):
            raise ValueError("--no-allow takes your network away again; give it or --allow-private/--allow-tcp/"
                             "--allow-host, not both")
        changes.update(allow_private=[], allow_tcp=[], allow_hosts=[])
    for key, values in allowed.items():
        if values is not None:
            changes[key] = list(values)
    for key, values, none in (("mounts", a.mount, a.no_mounts), ("env", a.env, a.no_env)):
        if values is not None and none:
            raise ValueError(f"--no-{key} takes all of them away; give it or the new ones, not both")
        if values is not None or none:
            changes[key] = list(values or [])
    if a.vpn and a.no_vpn:
        raise ValueError("--vpn PROFILE or --no-vpn, not both")
    if a.vpn or a.no_vpn:
        changes["vpn"] = a.vpn or None
    if getattr(a, "recommended", False):
        changes["recommended"] = True
    if getattr(a, "tool_timeout", None) is not None:
        changes["tool_timeout"] = parse_tool_timeout(a.tool_timeout)
    if not changes:
        raise ValueError("give what to change: --memory, --cpus, --pids, --tmp, --recommended, --network, "
                         "--tls-check, --allow-private, --allow-tcp, --allow-host, --no-allow, --mount, --env, --vpn "
                         "or --tool-timeout")
    return changes


def without_option(options, option):
    """OPTIONS without OPTION (OPTION VALUE and OPTION=VALUE)."""
    kept, skip = [], False
    for token in options:
        if skip:
            skip = False
        elif token == option:
            skip = True
        elif not token.startswith(option + "="):
            kept.append(token)
    return kept


def catalog_entry_of(name, definition, fetch=None, catalogs=None):
    """The catalog entry server NAME was added from (its definition's "source" in its "catalog", or CATALOGS): which
    folders and variables it takes. ValueError when the catalog cannot be read or no longer has it."""
    source = definition.get("source")
    if not isinstance(source, str):
        raise ValueError(f"MCP server {name}: it does not say which catalog entry it is, so the folders and variables "
                         "it takes are not known: add it again (sandbox-ai mcp add)")
    sources = catalogs or ([("c0", definition["catalog"])] if isinstance(definition.get("catalog"), str) else None)
    entries, problems = catalog_entries(sources, fetch)
    bare = source.rpartition(":")[2]
    matches = [entry for _prefix, entry in entries if entry.get("id") == source or entry.get("name") == bare]
    if not matches:
        raise ValueError(f"MCP server {name}: its catalog entry {source} cannot be read now"
                         + (f" ({'; '.join(problems)})" if problems else "") + ": the folders and variables it takes "
                         "are not known")
    # As `mcp add` checked it: a server added from a signed catalog takes the entry only with a good signature by a
    # trusted key again (the catalog may have changed since); one that does not verify never; one added unsigned may
    # stay unsigned.
    check_signature(matches[0], unsigned=not definition.get("signed_by"), out=lambda line: None)
    return matches[0]


def set_server(name, changes, stop_running=False, out=print, fetch=None, catalogs=None, allow_given=None):
    """sandbox-ai mcp set NAME: CHANGES (set_definition) written into mcp.json, a writable folder that is not there yet
    created; its running instances are stopped with STOP_RUNNING (a start that uses it starts it again with these
    settings), else they run on as they are until stopped - a start meanwhile gets an instance of its own with the
    new definition (start_instance). {"server", "changed": [keys], "definition", "running": [instances], "stopped": [...],
    "message"}."""
    old, new = set_definition(name, changes, fetch=fetch, catalogs=catalogs)
    if ("env" in changes or "network" in changes) and not any(key in changes for key in OPENED_KEYS):
        # A variable that names its target given now (-e GITEA_HOST=...): proposed for release.
        new = propose_given(name, new, out=out, given=allow_given)
    changed = sorted(key for key in set(old) | set(new) if old.get(key) != new.get(key))
    result = {"server": name, "changed": changed, "definition": new, "running": [], "stopped": []}
    if not changed:
        result["message"] = f"MCP server {name}: nothing changed"
        out(result["message"])
        return result
    if "vpn" in changed:
        checked_behind_tor(name, new, new.get("vpn"), out)
    if {"network", "hosts", "allow_private", "allow_tcp", "allow_hosts"} & set(changed):
        for line in network_said(name, new, given=new.get("network")):
            out(line)
    if "mounts" in changed and ("image" in new or "rootfs" in new):  # (a folder you chose with a risk: said, set)
        check_image_mounts(name, new, remember=False, warn=lambda line: out(f"sandbox-ai mcp: warning: {line}"))
    create_mounts(new, out, name)
    write_definition(name, new)
    running = instances(name)
    result["running"] = running
    text = f"MCP server {name}: {', '.join(changed)} set; limits now {limits_text(default_limits(new))}"
    if "mounts" in changed:
        text += f"; folders now {folders_text(name, new) or 'none'}"
    if running and stop_running:
        for instance in running:
            stop(instance)
        result["stopped"] = running
        text += f". Stopped {', '.join(running)}: the next start that uses it starts it with these settings"
    elif running:
        text += (f". It runs ({', '.join(running)}) as it was until it is stopped; a start meanwhile gets an instance "
                 f"of its own with these settings (sandbox-ai mcp stop {name} ends the old one)")
    result["message"] = text
    out(text)
    return result


def catalog_label(source):
    """A catalog's name for people, from its URL or path: REPO (github.com/OWNER) for a catalog on GitHub,
    NAME (sandbox-ai's copy) for the copy in sandbox-ai's own tree, else the address itself."""
    source = str(source)
    github = re.fullmatch(r"https://(?:raw\.githubusercontent\.com|github\.com)/([^/]+)/([^/]+)/.*", source)
    if github:
        return f"{github[2]} (github.com/{github[1]})"
    path = Path(source)
    if not source.startswith("https://") and path.name == "catalog.json" and \
            path.parent.name in LOCAL_CATALOGS.values() and path.parent.parent.name == "projects":
        return f"{path.parent.name} (sandbox-ai's copy)"
    return source.removeprefix("https://")


def origin(name, definition):
    """Where server NAME's DEFINITION comes from, for mcp list: {"catalog": a name for people, "catalog_source":
    the catalog's URL or path (None if not from a catalog or not known), "signed": True (its catalog's signature
    verified), False (added --unsigned, or built here), None (not from a catalog, or not known), and for an image built
    here (mcp add --build) "built": {commit, repository, path, archive_sha256, at}}. `mcp add` records the catalog
    since 0.1.78; an image server added before says so."""
    if name in BUILTIN and definition == BUILTIN[name]:
        return {"catalog": "built-in", "catalog_source": None, "signed": None}
    if "image" not in definition and "rootfs" not in definition:
        return {"catalog": "team" if name.startswith("team-") else "own (mcp.json)", "catalog_source": None,
                "signed": None}
    signed = (definition["signed_by"] is not None) if "signed_by" in definition else None
    # Built here (mcp add --build): never signed, whatever is said of it - and said so wherever it is shown.
    built = {"built": dict(definition["built"]), "signed": False} if isinstance(definition.get("built"), dict) else {}
    if isinstance(definition.get("catalog"), str):
        return {"catalog": catalog_label(definition["catalog"]), "catalog_source": definition["catalog"],
                "signed": signed, **built}
    return {"catalog": "unknown (added before 0.1.78)", "catalog_source": None, "signed": signed, **built}


def config_file():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "mcp.json"


_team = None  # (the folder it was loaded from, team.py)


def team_definitions():
    """{team-NAME: the board of team NAME} of every team (team.py); a team that cannot be read is left out, never
    a reason for another start to fail."""
    global _team
    try:
        with LOADING:
            if _team is None or _team[0] != HERE:  # (team.py once per copy of this file: definitions() runs it each time)
                spec = importlib.util.spec_from_file_location("team_for_mcp", HERE / "team.py")
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                _team = (HERE, module)
        return _team[1].definitions()
    except (OSError, ValueError, TypeError, KeyError):
        return {}


def definitions(project=None):
    result = {**BUILTIN, **team_definitions()}
    path = config_file()
    if path.is_file():
        try:
            document = json.loads(path.read_text())
        except (ValueError, RecursionError) as exc:
            raise ValueError(f"{path}: invalid JSON: {exc}") from None
        if isinstance(document, dict) and not exchange_settled():
            document = legacy_exchange(document)[0]  # (until a start or a change settles it on disk: settle_exchange)
        result.update(validated(document, path))
    if project:
        result.update(validated(project.get("mcp_servers", {}), "project configuration"))
    return result


# --- the old default of /work (the start's workspace) is the exchange folder now ---------------------------------------
# (user 2026-12-13: "default is b"): a definition of this machine with /work = @workspace was made by the old default (an
# explicit --mount /work=@workspace could not be told from it, and was no usual thing): it becomes the exchange folder at
# the first start after the update (settle_exchange: the file is rewritten once, the marker file says it is done), said
# once per server ("MCP server X now works on an exchange folder; --mcp-mount X:/work=workspace gives it the project
# again"). Everything chosen after that - `mcp set X --mount /work=workspace` - stays as chosen. A project file's
# definitions are the file author's and are not touched.

def exchange_marker():
    """The file whose existence says the old defaults were settled (settle_exchange)."""
    return config_file().parent / "mcp-exchange-settled"


def exchange_notes_file():
    """The servers whose /work settle_exchange changed and that no start has said so for yet."""
    return config_file().parent / "mcp-exchange-notes.json"


def exchange_settled():
    return exchange_marker().exists()


def legacy_exchange(document):
    """(DOCUMENT with every server's /work that is the start's workspace as the exchange folder, [the names changed])."""
    changed, found = {}, []
    for name, definition in document.items():
        mounts = definition.get("mounts") if isinstance(definition, dict) else None
        if isinstance(mounts, list) and any(isinstance(m, dict) and m.get("target") == WORKSPACE_TARGET
                                            and m.get("host") == WORKSPACE_HOST for m in mounts):
            definition = {**definition, "mounts": [
                {**m, "host": EXCHANGE_HOST, "mode": "rw"} if isinstance(m, dict) and m.get("target") == WORKSPACE_TARGET
                and m.get("host") == WORKSPACE_HOST else m for m in mounts]}
            found.append(name)
        changed[name] = definition
    return changed, found


def write_document(path, document):
    """DOCUMENT as the file PATH, replaced in one step (as write_definition)."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".mcp-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(document, stream, indent=2)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def settle_exchange():
    """Rewrite the user's mcp.json once (under config_lock) with the old default of /work as the exchange folder, write
    the marker and remember the servers it changed (exchange_notes_file), unless that was done before. The names
    changed ([] after the first time)."""
    if exchange_settled():
        return []
    with config_lock():
        if exchange_settled():
            return []
        path, document = read_config()
        document, found = legacy_exchange(document)
        if found:
            write_document(path, document)
            with contextlib.suppress(OSError):
                exchange_notes_file().write_text(json.dumps(found))
        with contextlib.suppress(OSError):
            exchange_marker().parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            exchange_marker().write_text("the old default of /work (the start's workspace) is the exchange folder now\n")
        return found


def exchange_migration_notes(names):
    """[text] for each of NAMES whose /work settle_exchange changed, said once (the name is dropped from the file)."""
    try:
        pending = json.loads(exchange_notes_file().read_text())
    except (OSError, ValueError, RecursionError):
        return []
    if not isinstance(pending, list):
        return []
    said = [name for name in dict.fromkeys(names) if name in pending]
    if said:
        rest = [name for name in pending if name not in said]
        with contextlib.suppress(OSError):
            if rest:
                exchange_notes_file().write_text(json.dumps(rest))
            else:
                exchange_notes_file().unlink()
    return [f"MCP server {name} now works on an exchange folder (/mcp/{name} in your sandbox); --mcp-mount "
            f"{name}:/work=workspace gives it the project again" for name in said]


def pod_name(name):
    """Fixed pod name of MCP server NAME, so a stale pod can be found and removed."""
    return f"agent-mcp-{name}"


# What a server's state needs of the launcher, without loading it (`sandbox-ai list` and `mcp list`, which the app
# asks every few seconds): through the launcher once that is loaded, else the same here (a test keeps both the same).
_procinfo = None


def socket_dir(name):
    """launcher().mcp_socket_dir(NAME): the host directory holding the Unix socket of MCP server NAME."""
    if _launcher is not None:
        return _launcher.mcp_socket_dir(name)
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    return state / "sandbox-ai" / "mcp" / name / "sock"


def process_cmdline(pid, start, proc):
    """launcher().process_cmdline."""
    global _procinfo
    if _launcher is not None:
        return _launcher.process_cmdline(pid, start, proc)
    if _procinfo is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_procinfo_for_mcp", HERE / "procinfo.py")
        with LOADING:
            if _procinfo is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _procinfo = loaded
    return _procinfo.recorded_cmdline(pid, start, proc)


def state_dir(name):
    return socket_dir(name).parent


def load_state(name):
    """The state of server NAME's sandbox ({} when there is none, or it is damaged: valid JSON of another shape -
    a list, a number - ended `mcp list` for every server, and `mcp stop`, with an AttributeError)."""
    try:
        state = json.loads((state_dir(name) / "mcp.json").read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    return state if isinstance(state, dict) else {}


def save_state(name, data):
    directory = state_dir(name)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".mcp-", dir=directory)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(data, stream, indent=2)
        os.replace(temporary, directory / "mcp.json")
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)  # (a full disk: no .mcp-* file left in the server's state folder)
        raise


def status(name):
    """running: the supervisor of this server is alive (not a reused PID).

    Decided by the supervisor alone: the socket directory is writable by the
    untrusted server, which could otherwise fake being stopped."""
    state = load_state(name)
    cmdline = process_cmdline(state.get("pid"), state.get("pid_start"), PROC)
    directory = os.fsencode(str(socket_dir(name)))
    return "running" if any(arg == directory or arg == directory + b"/server.sock" for arg in cmdline) else "stopped"


# A line of a server's log that says how its own Tor bootstraps (vpn.mcp_wrapper's "sandbox-ai mcp: vpn: ...", a
# command server's own start "agent-sandbox: vpn: ..."): said by the start that waits for it (wait_for_socket).
TOR_PROGRESS = LazyRegex(r"(?:sandbox-ai mcp|agent-sandbox): (vpn: (?:tor: |Tor bootstrap ).{1,400})")


def wait_for_socket(path, log, process, timeout=READY_TIMEOUT, ready=None, name=None, clock=time.monotonic,
                    sleep=time.sleep, say=None):
    """Until the server's socket PATH is there (READY: macOS, see machine_ready), or the sandbox ended. Past TIMEOUT
    it waits as long as the server's LOG says new lines (progress.StartWatch: a server behind a Tor of its own
    bootstraps for minutes), and what its Tor says of its bootstrap is said here too, as "MCP server NAME: vpn:
    tor: bootstrapped 69% ..." (SAY, default standard error: the start's progress shows it)."""
    progress = progress_module()
    deadline = clock() + timeout
    ready = ready or path.exists
    watch = progress.StartWatch(log, clock, cap=max(progress.START_CAP, timeout))
    position = log.stat().st_size if name and log.exists() else 0
    say = say or (lambda text: print(text, file=sys.stderr, flush=True))

    def relay():
        nonlocal position
        try:
            with open(log, "rb") as stream:
                stream.seek(position)
                chunk = stream.read(1 << 16)
        except OSError:
            return
        complete = chunk[:chunk.rfind(b"\n") + 1]
        position += len(complete)
        for raw in complete.decode(errors="replace").splitlines():
            found = TOR_PROGRESS.fullmatch(raw.strip())
            if found:
                say(f"agent-sandbox: MCP server {progress.shown(name, 80)}: {progress.shown(found[1], 300)}")
    delays = poll_delays()
    while not ready():
        if name:
            relay()
        if process.poll() is not None:
            tail = shown_text(log.read_text(errors="replace")[-3000:]) if log.exists() else ""
            raise RuntimeError(f"MCP server sandbox failed to start (status {process.returncode}):\n{tail}")
        over = watch.over(clock() > deadline)
        if over:
            raise RuntimeError(f"MCP server {name + ' ' if name else ''}did not become ready: {watch.why(over)}; see "
                               f"{log}")
        sleep(next(delays))


def poll_delays(first=0.01, cap=0.2):
    """The waits between two looks at a server's socket: FIRST, doubled each time up to CAP, then CAP for good - a
    socket that is there a few ms after the start is seen then, not after a fixed 0.2 s (that fixed wait cost every
    server, up to 0.2 s each, in front of its tools), and a slow server is looked at every 0.2 s as before."""
    delay = min(first, cap)
    while True:
        yield delay
        delay = min(cap, delay * 2)


def machine_ready(name, a, runner=None):
    """macOS: {"ready": probe} for wait_for_socket - the server's socket lies in a Podman volume in podman machine's
    VM (agent_sandbox.mcp_volume), asked for through podman exec into the server's container; {} elsewhere."""
    if not launcher().on_machine(a):
        return {}
    record = {"pod": pod_name(name), "podman_url": a.podman_url}

    def probe():
        command = launcher().machine_exec(record, ["--internal-attach-probe",
                                                   f"{launcher().MCP_SERVE_DIR}/server.sock"], interactive=False)
        try:
            return (runner or subprocess.run)(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
                                              check=False).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False
    return {"ready": probe}


def definition_digest(definition, backend, podman_url=None):
    """Identity of a server instance: everything that decides what it can reach (its tool_timeout is the agents'
    setting, not the server's: a change of it makes no instance of its own)."""
    definition = {key: value for key, value in definition.items() if key != "tool_timeout"}
    return hashlib.sha256(json.dumps([definition, backend, podman_url], sort_keys=True).encode()).hexdigest()


@contextlib.contextmanager
def server_lock(name, timeout=180):
    """Serialize start and stop of one server: a second agent waits until the first has started it,
    then reuses it, instead of starting another server on the same HOME."""
    if not re.fullmatch(INSTANCE_PATTERN, name):
        raise ValueError(f"Invalid MCP server name: {name!r}")
    directory = state_dir(name)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(directory / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > deadline:
                    raise ValueError(f"MCP server {name} is busy (being started or stopped); try again") from None
                time.sleep(0.2)
        yield
    finally:
        os.close(fd)


def network_of(definition):
    """(reaches the network, its own VPN profile or None) of the server DEFINITION: an image's "network" and "vpn", a
    command's options (--offline, --vpn), a helper (it reaches its provider; its VPN is the one it is started with)."""
    if "image" in definition or "rootfs" in definition:
        return definition.get("network", "none") != "none", definition.get("vpn")
    if "helper" in definition:
        return True, None
    l = launcher()
    options = l.canonical_options(definition.get("options", []))
    # --offline, or --profile offline (modes.mcp_has_network reads both, as the security modes do).
    return l.MODES.mcp_has_network(definition, l), option_value(options, "--vpn")


class LentVpn(str):
    """The name of the VPN profile a server reaches the network through when it borrows its start's tunnel of it
    (vpn.lends: a WireGuard key, Mullvad's too, or a persistent Tailscale node runs in one sandbox at a time, so the
    start lends its tunnel instead of the server bringing up a second one of the same key). A str: compared, saved
    and shown as the profile's name. LENT_BY: the start's run, None while the start does not run (its checks)."""

    def __new__(cls, profile, lent_by=None):
        value = super().__new__(cls, profile)
        value.lent_by = lent_by
        return value


def lent_of(vpn):
    """(True, the run) for a VPN the server borrows (LentVpn), else (False, None). Told by its kind's name and its
    attribute, not by the class: the launcher and this file are each loaded by path, and another copy of this module
    (the launcher's own) makes its LentVpn - a str with lent_by all the same (a plain str has no such attribute)."""
    if isinstance(vpn, str) and type(vpn).__name__ == "LentVpn" and hasattr(vpn, "lent_by"):
        run = vpn.lent_by
        return True, run if isinstance(run, str) else None
    return False, None


def vpn_conflicts(name, definition, vpn, tor, lent=False):
    """Why the command server NAME cannot be started behind the start's VPN (its own start would refuse it, after the
    agent's start had begun), or None: its own resolvers (--nameserver), with Tor or a lent tunnel (LENT) no
    connection proxy (--no-proxy), with Tor the host's ports without --vpn-bypass-host-ports."""
    if "command" not in definition:
        return None
    options = launcher().canonical_options(definition.get("options", []))
    given = {token.split("=", 1)[0] for token in options}
    if "--nameserver" in given:
        return (f"MCP server {name} names resolvers of its own (--nameserver), which conflicts with the start's "
                f"--vpn {vpn}: drop it from its options (the VPN's resolvers answer)")
    if lent and "--no-proxy" in given:
        return (f"MCP server {name} has --no-proxy, and it reaches the network through the start's tunnel of {vpn}, "
                "lent to it: the connection proxy is what hands its connections to the tunnel's relay. Drop it from "
                "its options")
    if not tor and "--vpn-bypass-tcp" in given:
        return (f"MCP server {name} has --vpn-bypass-tcp, which goes with a Tor profile only, and the start's --vpn "
                f"{vpn} is none: drop it from its options")
    if tor and "--no-proxy" in given:
        return (f"MCP server {name} has --no-proxy, and behind the start's Tor profile {vpn} the connection proxy is "
                "what hands its connections to Tor: drop it from its options")
    if tor and "--vpn-bypass-host-ports" not in given:
        # Host ports the options give outright, or bring along (--llm of this host's loopback, a Git login of a
        # server on localhost): read as its own start reads them.
        ports = []
        try:
            parsed = launcher().parse_args([definition.get("agent", "codex"), *options])
            ports = list(launcher().host_ports(parsed))
        except (SystemExit, ValueError, OSError, KeyError, AttributeError):
            ports = ["?"] if "--allow-host-port" in given else []
        if ports:
            return (f"MCP server {name} reaches the host's ports ({', '.join(map(str, ports))}: --allow-host-port, or "
                    f"what opens one), which lie past the start's Tor profile {vpn}: drop what opens them, or give it "
                    "--vpn-bypass-host-ports if you mean it")
    return None


def server_options(definition, vpn):
    """The options a command server's own start gets: --vpn-bypass-host-ports and --vpn-bypass-tcp only with a VPN
    in front (given to this start, or its own --vpn); without one its start refused them and never came up."""
    options = list(definition.get("options", []))
    if vpn or option_value(launcher().canonical_options(options), "--vpn"):
        return options
    kept, skip = [], False
    for token in options:
        if skip:
            skip = False
            continue
        name = token.split("=", 1)[0]
        if name == "--vpn-bypass-tcp" and "=" not in token:
            skip = True  # its value follows
        if name not in ("--vpn-bypass-host-ports", "--vpn-bypass-tcp"):
            kept.append(token)
    return kept


# --- the one place that gives an MCP server its network --------------------------------------------------------
#
# server_network() decides it for every kind of server and every way one comes up (a start's --mcp, a helper, mcp
# start [--vpn] [--for], mcp attach [--live], a team's member, a restart, a server shared by several starts); every
# command that starts a server takes the plan it returns (image_command, connection_command, the launcher's
# options) and nothing else names a network. tests/test_mcp_vpn.py holds every path, server kind and VPN kind to it
# and checks that no other code in this file builds a network option. After the start verify_network() proves what
# the plan asked for (vpn.check_vpn_container, vpn.check_pod_vpn) and stops a server that does not have it.

PLAN_KINDS = ("image", "command", "helper")

# How the signed catalogs' servers fare behind a Tor profile. Tor is transparent there: every TCP connection goes to
# tor's TransPort, which accepts it at once and only then has an exit try the destination; every lookup on port 53
# goes to tor's DNSPort, which answers A, AAAA and PTR questions only; UDP, ICMP and raw sockets do not get past the
# kill switch. A server that only speaks TCP (HTTPS APIs, browsers, whatweb, WHOIS, MTProto) works; one that needs
# other DNS record types works in part; one that judges a port by whether its connection is accepted (a port scan)
# would only be told lies. Every server of both catalogs is held to this in tests/test_mcp_tor_matrix.py. Keyed by
# the catalog entry's id (a definition's "source"); a catalog entry's own "tor" ({"support": "limited"|"no", "note":
# TEXT}) is taken over this table when it has one. Not listed: works behind Tor (or reaches no network at all).
TOR_LIMITS = {
    "hub:nmap": ("no", "its connect scans would see every port open: tor's TransPort accepts each connection before "
                       "an exit tries the target, so every port state it reported through Tor would be wrong"),
    "hub:nuclei": ("limited", "HTTP templates work; DNS templates of record types other than A, AAAA and PTR get no "
                              "answer (tor's resolver answers only those), and templates of the network protocol see "
                              "every port open (tor's TransPort accepts each connection first)"),
    "hub:dnstwist": ("limited", "only A and AAAA lookups work (tor's resolver answers A, AAAA and PTR only): its MX "
                                "and NS checks get no answer, and a scan of hundreds of permutations through Tor is "
                                "slow"),
    "mcp:osint-mcp": ("limited", "dns_lookup of record types other than A, AAAA and PTR (MX, TXT, NS, SOA, CAA ...), "
                                 "email_security and the DNS parts of recon_domain and compare_domains get no answer: "
                                 "tor's resolver answers A, AAAA and PTR only; RDAP, crt.sh, Wayback, RIPEstat, "
                                 "InternetDB, HTTP headers and TLS work"),
    "mcp:openosint": ("limited", "search_dns gets no answer for MX, NS, TXT, CNAME, SOA and DMARC (tor's resolver "
                                 "answers A, AAAA and PTR only); WHOIS and the web lookups work, though some services "
                                 "refuse Tor exits"),
    "mcp:searxng": ("limited", "SEARXNG_URL must be reachable from a Tor exit: a public instance or an .onion "
                               "address; one in your local network or on this host cannot be reached through Tor"),
}
TOR_SUPPORT = ("yes", "limited", "no")


def tor_support(definition, entry=None):
    """(support, note) of the server DEFINITION (or catalog ENTRY) behind a Tor profile: ("yes", "") when it works
    there; ("limited", NOTE) when some of its tools do not; ("no", WHY) when it cannot work behind Tor at all
    (TOR_LIMITS, or the catalog entry's own "tor")."""
    own = (entry or {}).get("tor") if isinstance(entry, dict) else None
    if isinstance(own, dict) and own.get("support") in TOR_SUPPORT:
        return own["support"], shown_text(str(own.get("note") or ""))[:600]
    source = str((entry or {}).get("id") or (definition or {}).get("source") or "")
    return TOR_LIMITS.get(source, ("yes", ""))


def tor_problem(name, definition, profile_name, entry=None):
    """None, or why the server NAME (DEFINITION) cannot work behind the Tor profile PROFILE_NAME (ValueError's
    text); a server that works in part is said by tor_note."""
    support, why = tor_support(definition, entry)
    if support != "no":
        return None
    return (f"MCP server {name} cannot work behind the Tor profile {profile_name}: {why}. Use it without Tor, or "
            f"behind a VPN profile that is no Tor profile")


def tor_note(name, definition, entry=None):
    """What does not work of the server NAME behind Tor ("" when everything does)."""
    support, note = tor_support(definition, entry)
    return f"MCP server {name} behind Tor: {note}" if support == "limited" and note else ""


def checked_behind_tor(name, definition, vpn, out, entry=None):
    """mcp add --vpn and mcp set --vpn: a server that cannot work behind a Tor profile VPN is refused, one that works
    in part is added with what does not work said (OUT)."""
    if not vpn:
        return
    try:
        kind = launcher().load_vpn_module().load_profile(vpn).get("type")
    except (OSError, ValueError):
        return  # (no such profile: the server's start says so)
    if kind != "tor":
        return
    problem = tor_problem(name, definition, vpn, entry)
    if problem:
        LOG.warning("mcp", f"refused: {problem}")
        raise ValueError(problem)
    note = tor_note(name, definition, entry)
    if note:
        LOG.info("mcp", note)
        out(f"sandbox-ai mcp: {note}")


def server_kind(definition):
    return "helper" if "helper" in definition else "image" if "image" in definition or "rootfs" in definition \
        else "command"


def server_network(name, definition, vpn=None, vpn_module=None):
    """The network plan of the MCP server NAME (DEFINITION) started behind VPN (the start's VPN, vpn_for_servers, or
    mcp start --vpn; None: only what the definition says): {"server", "kind" (PLAN_KINDS), "reaches" (the network at
    all), "vpn" (the profile it leaves through, or None), "vpn_type", "own" (that VPN is the definition's own),
    "definition" (as started: with the VPN, an image server in its Podman form), "network" (an image server's
    connections: its one podman --network option), "vpn_container" (theirs), "launcher" (what a command server's or
    helper's launcher gets for it), "lent" (VPN is a LentVpn: the start's tunnel, borrowed - an image server's VPN
    container and a command server's or helper's launcher borrow it from "lent_by", the start's run)}. ValueError for
    a server that would reach the network outside that VPN: a VPN for a server without network, a server under
    Bubblewrap only, a profile that is no way out (vpn.egress_problem), a borrowed tunnel of a profile not lent."""
    l = launcher()
    kind = server_kind(definition)
    reaches, own = network_of(definition)
    chosen = vpn if vpn is not None else own
    lent, lent_by = lent_of(vpn)
    if chosen is not None and vpn_module is None:
        vpn_module = l.load_vpn_module()  # (once; VPN_MODULE where the caller has it already)
    if vpn is not None:
        vpn_module.check_name(vpn)
    plan = {"server": name, "kind": kind, "reaches": bool(reaches), "vpn": chosen, "vpn_type": None,
            "own": chosen is not None and chosen == own and vpn in (None, own) and not lent, "definition": definition,
            "network": None, "vpn_container": None, "launcher": [], "lent": lent, "lent_by": lent_by, "egress": None}
    if lent and not reaches:
        raise ValueError(f"MCP server {name} reaches no network: it borrows no tunnel")
    if lent_by is not None:
        vpn_module.check_run(lent_by)
    if kind == "image":
        if definition.get("service_link") and (chosen is not None and reaches or "image" not in definition):
            # (link_problems said it before the start; here for every other way a server comes up)
            raise ValueError(f"MCP server {name} is linked to the service {definition['service_link']['service']} "
                             "of its start (--mcp-service): a link is made for its Podman containers, not under "
                             "Bubblewrap and not behind a VPN, where its connections share one network namespace")
        if chosen is not None:
            if "image" not in definition:
                raise ValueError(f"MCP server {name} runs under Bubblewrap only, where no VPN can be put in front of "
                                 f"it: with the VPN {chosen} it would leave from your own address. Add its Podman form "
                                 "(sandbox-ai mcp add ... --backend podman)")
            # Its Podman form: the VPN is a container's network namespace (a rootfs beside it is not used).
            podman_form = {key: value for key, value in definition.items() if key != "rootfs"}
            plan["definition"] = validated_image({**podman_form, "vpn": chosen}, f"MCP server {name}")
            plan["vpn_container"] = vpn_module.mcp_container(name)
            plan["network"] = f"--network=container:{plan['vpn_container']}"
        else:
            # full: pasta without the host's loopback or forwarded ports, as the agents' own sandboxes.
            plan["network"] = f"--network={l.POD_NETWORK}" if reaches else "--network=none"
        # What it reaches through that network (mcp_egress.py): the internet, not your network - or only its hosts,
        # or your network too where you chose it. Behind a VPN its VPN container loads the rules.
        plan["egress"] = egress_of(name, plan["definition"], None if chosen is not None else l.POD_NETWORK)
    elif vpn is not None:
        # Behind the start's VPN (or mcp start --vpn): a failed check stops the server, whatever its options say;
        # behind the start's tunnel, lent: borrowed from the start's run (a server's options cannot name that).
        plan["launcher"] = ["--vpn", str(vpn), "--vpn-check", "stop",
                            *(["--vpn-lent-by", lent_by] if lent_by is not None else [])]
    if chosen is not None and reaches:
        try:
            profile = vpn_module.load_profile(chosen)
        except (OSError, ValueError) as exc:
            if lent:
                raise ValueError(f"MCP server {name}: the VPN profile {chosen} of the start's tunnel: {exc}") from None
            LOG.debug("mcp", f"{name}: the VPN profile {chosen} is not read here (its own start refuses it)", exc)
            profile = None  # a missing or damaged profile: the VPN's own start refuses it (nothing starts)
        if profile is not None:
            plan["vpn_type"] = profile.get("type")
            problem = vpn_module.egress_problem(profile, name)
            if problem:
                raise ValueError(problem)
            if lent and not vpn_module.lends(profile):
                raise ValueError(f"MCP server {name}: a start does not lend its tunnel of {chosen} "
                                 f"({profile.get('type')}): the server brings up one of its own")
            if plan["vpn_type"] == "tor":
                # A server that cannot work behind Tor is refused, not started broken (TOR_LIMITS); what does not
                # work of one that works in part is said when it starts (begin_running).
                problem = tor_problem(name, definition, chosen)
                if problem:
                    raise ValueError(problem)
                plan["tor_note"] = tor_note(name, definition)
    return plan


def egress_of(name, definition, network=None):
    """The egress of the image server NAME (DEFINITION) for its plan (mcp_egress.egress_config), or None without
    network; NETWORK: its connections' podman network option (without a VPN)."""
    return egress_module().egress_config(definition, state_dir(name) / "egress-hosts", network, server=name,
                                         state=state_dir(name), session=definition.get("session"),
                                         vpn=network is None)


def checked_plan(plan, kind):
    """(definition, network option) of PLAN, a plan of server_network for a server of KIND; ValueError for anything
    else - a definition handed in without its plan, or a plan whose VPN its network option does not carry."""
    if not isinstance(plan, dict) or plan.get("kind") != kind or "definition" not in plan:
        raise ValueError(f"an MCP server's command is built from its network plan (mcp.server_network), "
                         f"not from {type(plan).__name__}")
    if plan.get("lent") and (not plan.get("vpn") or not isinstance(plan.get("lent_by"), str)):
        # Borrowed from a start that does not run (its checks, a stopped start): nothing to borrow from yet.
        raise ValueError(f"MCP server {plan.get('server')} borrows the tunnel of its start's --vpn {plan.get('vpn')}, "
                         "which lends it only while it runs: the server comes up with that start")
    network = plan.get("network")
    if kind == "image":
        behind = f"--network=container:{plan.get('vpn_container')}"
        if plan.get("vpn") and network != behind or not plan.get("vpn") and network not in (
                "--network=none", f"--network={launcher().POD_NETWORK}") \
                or plan["definition"].get("vpn") != plan.get("vpn"):
            raise ValueError(f"MCP server {plan.get('server')}: its network plan does not hold ({network})")
        wanted = egress_of(plan.get("server"), plan["definition"], None if plan.get("vpn") else
                           launcher().POD_NETWORK) if plan.get("reaches") else None
        if plan.get("egress") != wanted:
            # A server with network reaches it through its egress rules or not at all.
            raise ValueError(f"MCP server {plan.get('server')}: its network plan does not hold (its egress)")
    elif plan.get("vpn") and not plan.get("own") and plan.get("launcher") != [
            "--vpn", plan["vpn"], "--vpn-check", "stop", *(["--vpn-lent-by", plan.get("lent_by")] if plan.get("lent")
                                                           else [])]:
        raise ValueError(f"MCP server {plan.get('server')}: its network plan does not hold (behind {plan['vpn']})")
    return plan["definition"], network


def connection_command(plan, engine="podman"):
    """What the bridge runs for each connection of an image server: its podman run line (image_command), behind a
    VPN through vpn.py's guard, which creates the container in the checked VPN container's namespace (by ID) and
    starts it only then (vpn.mcp_guard); with network but no VPN through mcp_egress.py's guard, which creates it,
    loads its egress rules into its namespace and starts it only then."""
    command = image_command(plan, engine)
    link = plan["definition"].get("service_link")
    if link and not plan["vpn"]:
        # Its link to one port of one service of its start, opened by the guard before the server runs (mcp_link.py);
        # without network the guard loads no rules, its namespace stays one without network.
        config = {**(plan.get("egress") or {"kind": "none", "network": "none"}),
                  "link": {"service": link["service"], "port": link["port"], "run": link["run"]}}
        return [sys.executable, "-I", str(HERE / "mcp_egress.py"), "--internal-egress-guard",
                egress_module().encoded(config), "--", *command]
    if not plan["vpn"]:
        if not plan.get("egress"):
            return command  # (no network)
        # The rules in its namespace before it runs (mcp_egress.guard): the internet, not your network.
        return [sys.executable, "-I", str(HERE / "mcp_egress.py"), "--internal-egress-guard",
                egress_module().encoded(plan["egress"]), "--", *command]
    return [sys.executable, "-I", str(HERE / "vpn.py"), "--internal-mcp-guard", plan["vpn_container"], "--", *command]


def verify_network(name, plan, a, podman_url=None, run=None):
    """After the start of the server NAME (and before one running is used again): what PLAN asked for, proven
    with Podman - an image server's VPN container runs with its kill switch (each connection is checked again by
    vpn.mcp_guard), a command server's or helper's pod has its VPN container with the kill switch, and the server's
    container shares its network namespace (vpn.check_pod_vpn). ValueError when not. Nothing to prove without a
    VPN (no network, or the network the plan gives it)."""
    if not plan.get("vpn") or not plan.get("reaches"):
        return
    vpn_module = launcher().load_vpn_module()
    if plan["kind"] == "image":
        vpn_module.check_vpn_container(["podman"], plan.get("vpn_container") or vpn_module.mcp_container(name),
                                       plan["vpn"], run)
        return
    podman = launcher().podman_command(SimpleNamespace(podman_url=podman_url if podman_url is not None
                                                       else getattr(a, "podman_url", None)))
    vpn_module.check_pod_vpn(podman, pod_name(name), plan["vpn"], run)


def verified_or_stopped(name, plan, a, podman_url=None):
    """verify_network for the server NAME that was just started: one that does not have its VPN is stopped, and
    the start is refused."""
    try:
        verify_network(name, plan, a, podman_url)
    except ValueError as exc:
        LOG.warning("mcp", f"{name}: stopped again - it does not run behind the VPN {plan['vpn']}", exc)
        stop_locked(name)
        raise ValueError(f"MCP server {name} was stopped: it does not run behind the VPN {plan['vpn']} as it must "
                         f"({exc})") from None


def vpn_for_servers(a, names, profile_type=None):
    """{name: the VPN to start the server NAME behind for this start, or None (none needed: its own, or no network)}
    for a start A with --vpn: the servers reach the network behind the start's VPN too - a server outside it (its
    own sandbox, its own network) reached the internet from your address while the agent went through the VPN
    (a Tor start's browser server showed your own IP). A server with a VPN of its own keeps it; with a Tor profile
    it must be Tor too. ValueError for a server that would leave outside Tor. PROFILE_TYPE: the start's profile type
    (read when not given).

    A profile that runs in one sandbox at a time (vpn.lends: a WireGuard key, Mullvad's too, a persistent Tailscale
    node) is never brought up twice: a server behind the start's, or whose own definition names that same profile,
    borrows the start's tunnel (a LentVpn, the start's run) - one key, one tunnel, the agent and its servers behind
    it. A server whose own definition names another profile keeps a tunnel of its own of that one."""
    if not getattr(a, "vpn", None):
        return {name: None for name in names}
    servers = {**definitions(getattr(a, "project_document", None)), **(getattr(a, "helper_definitions", None) or {})}
    vpn_module = launcher().load_vpn_module()
    profile = getattr(a, "vpn_profile", None) or vpn_module.load_profile(a.vpn)
    profile_type = profile_type or profile.get("type")
    lent = LentVpn(a.vpn, getattr(a, "run_id", None)) if vpn_module.lends(profile) else None
    found = {}
    for name in names:
        definition = servers.get(name)
        if definition is None:
            found[name] = None  # (unknown: ensure_running says so)
            continue
        reaches, own = network_of(definition)
        if not reaches:
            found[name] = None
        elif own:
            if profile_type == "tor" and own != a.vpn:
                try:
                    own_type = vpn_module.load_profile(own).get("type")
                except (OSError, ValueError):
                    own_type = None
                if own_type != "tor":
                    raise ValueError(f"MCP server {name} reaches the network through the VPN {own}, not through Tor: "
                                     f"with --vpn {a.vpn} (Tor) every connection must go through Tor. Give it a Tor "
                                     f"profile (sandbox-ai mcp add {name} ... --vpn {a.vpn}) or start without it")
            # Its own profile is the start's, which runs once at a time: the start's tunnel, borrowed (not the same
            # key twice); another profile of its own: a tunnel of its own of that one.
            found[name] = lent if lent is not None and own == a.vpn else None
            conflict = vpn_conflicts(name, definition, a.vpn, False, lent=True) if found[name] else None
            if conflict:
                raise ValueError(conflict)
        else:
            if "rootfs" in definition and "image" not in definition:
                raise ValueError(f"MCP server {name} reaches the network and runs under Bubblewrap only, where no VPN "
                                 f"can be put in front of it: with --vpn {a.vpn} it would leave from your own address. "
                                 "Add its Podman form, or start without it")
            conflict = vpn_conflicts(name, definition, a.vpn, profile_type == "tor", lent=lent is not None)
            if conflict:
                raise ValueError(conflict)
            found[name] = lent if lent is not None else a.vpn
        if lent_of(found[name])[0] and server_kind(definition) == "image" and getattr(a, "podman_url", None) and \
                not launcher().on_machine(a):  # (on macOS a catalog server is refused anyway: start_problems)
            # (its bridge and VPN container run with this host's Podman; the start's tunnel is lent on the other)
            raise ValueError(f"MCP server {name} is a catalog server, whose containers run with this host's Podman, "
                             f"and the start's tunnel of {a.vpn} is lent on the engine of --podman-url: it cannot "
                             f"borrow it. Give it another profile (sandbox-ai mcp set {name} --vpn OTHER) or start "
                             "without --podman-url")
        if reaches:
            # What its start would refuse (a profile that is no way out, a VPN its form cannot take): refused now,
            # before the agent's start has begun.
            server_network(name, definition, found[name], vpn_module)
    return found


def held_elsewhere(name, plan, vpn_module=None):
    """Why the server NAME cannot bring up the tunnel of its own its PLAN asks for (server_network), or None: its
    profile runs in one sandbox at a time (vpn.sharing "once") and another sandbox holds it now (the lock its own VPN
    container would take: refused there too, but late, inside the server's start). A start's own servers borrow its
    tunnel instead (vpn_for_servers); this names the holder and that way."""
    if not plan.get("vpn") or not plan.get("reaches") or plan.get("lent"):
        return None
    vpn_module = vpn_module or launcher().load_vpn_module()
    try:
        profile = {"name": str(plan["vpn"]), **vpn_module.load_profile(plan["vpn"])}
        if vpn_module.sharing(profile) != "once":
            return None
        holder = vpn_module.profile_holder(profile)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None  # (its own start says why: its VPN container takes the profile's lock, or is refused)
    if holder is None:
        return None
    why, fix = vpn_module.sharing_text(profile)
    return (f"MCP server {name} would bring up a tunnel of its own of the VPN profile {plan['vpn']}, which is in use "
            f"by {holder}: {why}. A start's own MCP servers share its tunnel instead - start it with that start "
            f"(sandbox-ai mcp start {server_of(name)} --for START, or sandbox-ai mcp attach {server_of(name)} START "
            f"--live), or give it another profile (sandbox-ai mcp start {server_of(name)} --vpn OTHER; {fix})")


def server_vpn(a, name, explicit=None):
    """The VPN to start the server NAME behind for the start A (vpn_for_servers), with EXPLICIT (mcp start --vpn)
    in its place where given: with a Tor start that one must be a Tor profile too; the start's own profile where
    it lends its tunnel is that tunnel, borrowed (vpn_for_servers). ValueError where the server would leave outside
    the start's VPN."""
    behind = vpn_for_servers(a, [name]).get(name)
    if explicit is None or explicit == behind:
        return behind
    if getattr(a, "vpn", None) and explicit == a.vpn:
        vpn_module = launcher().load_vpn_module()
        profile = getattr(a, "vpn_profile", None) or vpn_module.load_profile(a.vpn)
        if vpn_module.lends(profile):
            return LentVpn(a.vpn, getattr(a, "run_id", None))
    if getattr(a, "vpn", None):
        vpn_module = launcher().load_vpn_module()
        kinds = {}
        for profile in (a.vpn, explicit):
            try:
                kinds[profile] = vpn_module.load_profile(profile).get("type")
            except (OSError, ValueError):
                kinds[profile] = None
        if kinds[a.vpn] == "tor" and kinds[explicit] != "tor":
            raise ValueError(f"--vpn {explicit} is not a Tor profile, and the start goes through Tor (--vpn {a.vpn}): "
                             f"MCP server {name} would leave outside Tor. Leave --vpn out, or name a Tor profile")
    return explicit


def check_running_vpn(name, vpn):
    """A server NAME (an instance: instance_of) that runs already, but not behind VPN (the one the start puts it
    behind, or the one of its own definition: ensure_running hands that in too), is refused: it would serve the start
    from outside that VPN. Nothing to check for VPN None or a server that does not run. An instance that borrows a
    start's tunnel (its state's "lent_by") serves that start alone: never one behind another tunnel (another run's,
    or one of its own) - and for a VPN borrowed (LentVpn) only that run's instance counts (the start gets its own)."""
    lent, run = lent_of(vpn)
    if vpn is not None and status(name) == "running" and load_state(name).get("lent_by") not in (None, run):
        raise ValueError(f"MCP server {name} is running behind the tunnel of the run {load_state(name)['lent_by']}, "
                         f"lent to it, which is not this one's way out; stop it first: sandbox-ai mcp stop {name}")
    if lent and load_state(name).get("lent_by") is None:
        return  # (not the start's own instance: that one is NAME.HASH of its run - ensure_running)
    if vpn is not None and status(name) == "running" and load_state(name).get("vpn") != vpn:
        raise ValueError(f"MCP server {name} is running without the VPN {vpn}"
                         + (f" (it runs behind {load_state(name)['vpn']})" if load_state(name).get("vpn") else "")
                         + f"; stop it first: sandbox-ai mcp stop {name}")


def vpn_starts_reaching(instance, runs=None):
    """[(run name, VPN profile, VPN type)] of the running agent starts with a VPN that reach the MCP server instance
    INSTANCE (run.json: mcp_servers, mcp_instances; a live attach records itself there too). RUNS: net.running()."""
    runs = net_module().running() if runs is None else runs
    found = []
    for run, record in runs.items():
        if not isinstance(record, dict) or record.get("kind") != "agent" or not record.get("vpn_profile"):
            continue
        instances_ = record.get("mcp_instances") if isinstance(record.get("mcp_instances"), dict) else {}
        reached = {instances_.get(name, name) for name in record.get("mcp_servers") or [] if isinstance(name, str)}
        if instance in reached:
            found.append((str(record.get("name") or run), str(record["vpn_profile"]),
                          record.get("vpn_type") or None))
    return found


def check_vpn_starts(instance, plan, runs=None):
    """Before the server INSTANCE is started (anew: it did not run, or it lost its socket or its VPN): a running start
    behind a VPN that reaches it would reach the new one too - on macOS its socket is in the same Podman volume, and
    the next connection of that start goes to whatever serves there - so it must come up behind a VPN as well, behind
    Tor for a Tor start. A start without one (or mcp start without --vpn) that finds such a server gone is refused:
    it would bring it back outside the running start's VPN, from your own address."""
    if not plan.get("reaches"):
        return
    for run, profile, kind in vpn_starts_reaching(instance, runs):
        if plan.get("vpn") is None or kind == "tor" and plan.get("vpn_type") != "tor":
            server = server_of(instance)
            through = f"through {plan['vpn']} ({plan.get('vpn_type') or 'its type unknown'})" if plan.get("vpn") \
                else "without a VPN"
            raise ValueError(
                f"MCP server {instance} serves the running start {shown_text(run)} behind "
                f"{'Tor' if kind == 'tor' else 'the VPN'} {profile}, and would come up {through} now: that start "
                f"would reach it there. Start it behind {profile} (sandbox-ai mcp start {server} --vpn {profile}), "
                f"or end {shown_text(run)} first (sandbox-ai stop {shown_text(run)})")


def start_servers(a):
    """{name: definition} of every server the start A can name (definitions(), its project's, its helpers')."""
    return {**definitions(getattr(a, "project_document", None)), **(getattr(a, "helper_definitions", None) or {})}


# --- the DNS blocklists of a start reach its servers (sandbox-ai dns-lists; 0.2.54) --------------------------------

def start_gave_dns_setting(a):
    """The start A gave a DNS blocklist setting: --dns-lists, --no-dns-lists or your defaults' dns_lists."""
    return not (getattr(a, "dns_lists", None) is None and not getattr(a, "no_dns_lists", False)
                and getattr(a, "dns_lists_default", None) is None)


def start_dns_allow_words(a):
    """--dns-lists-allow NAME for each exception of the start A (`dns-lists allow`: everywhere and for its project):
    those are keyed on the start's workspace, which a server's sandbox (a workspace of its own) never matches (review
    2026-12-02 r4-5). [] where the start has none or its lists were not read."""
    try:
        names = launcher().dns_lists_plan(a).get("exceptions") or []
    except Exception as exc:  # noqa: BLE001 - the lists are not read: the server's own plan holds (the start says it)
        LOG.debug("mcp", "the DNS exceptions of the start were not read for its MCP servers", exc)
        return []
    return [word for name in names for word in ("--dns-lists-allow", str(name))]


def start_dns_words(a):
    """The options that give the servers of the start A the DNS blocklists the start enforces: --dns-lists ID for each
    list, or --no-dns-lists where it enforces none - [] where the start gave no setting (--dns-lists, --no-dns-lists,
    your defaults' dns_lists) or enforces the very lists you ticked: a server's own sandbox enforces those anyway.
    One setting for the whole start."""
    if not start_gave_dns_setting(a):
        return []
    try:
        plan = launcher().dns_lists_plan(a)
    except Exception as exc:  # noqa: BLE001 - the lists are not read: the server's own default holds (the start says it)
        LOG.debug("mcp", "the DNS blocklists of the start were not read for its MCP servers", exc)
        return []
    ids = [str(ident) for ident in plan.get("ids") or []]
    if sorted(ids) == sorted(plan.get("ticked") or []):
        return []
    return [word for ident in ids for word in ("--dns-lists", ident)] or ["--no-dns-lists"]


def without_dns_options(options, setting=True):
    """OPTIONS (a server's own, as written) without its DNS blocklist options (--dns-lists ID, --no-dns-lists, their
    short forms, and --dns-lists-allow NAME, which only the start hands on): where the start gives its setting, the
    server's own gives way. SETTING False: only --dns-lists-allow goes (a server's own exceptions are never taken)."""
    canonical, kept, skip = launcher().canonical_options([str(word) for word in options]), [], False
    for word in canonical:
        if skip:
            skip = False
        elif word == "--dns-lists-allow" or (setting and word == "--dns-lists"):
            skip = True
        elif word.startswith("--dns-lists-allow=") or (setting and (word.startswith("--dns-lists=")
                                                                    or word == "--no-dns-lists")):
            continue
        else:
            kept.append(word)
    return kept


def with_start_dns(a, definition):
    """The command server DEFINITION as the start A runs it: its options with the start's DNS blocklist setting
    (start_dns_words; the server's own gives way). Another setting is another definition - an instance of its own
    (start_instance) - never the one that runs for starts with another. An image server, a helper (helper_command takes
    the setting itself) and a team's board are left as they are."""
    if "command" not in definition or "helper" in definition or "image" in definition or "rootfs" in definition:
        return definition
    words, allow = start_dns_words(a), start_dns_allow_words(a)
    own = definition.get("options") or []
    if not start_gave_dns_setting(a) and not allow and not any(
            str(word).startswith("--dns-lists-allow") for word in own):
        return definition
    # Where the start gave a setting, the server's own DNS options give way whatever it is - also when it is the lists
    # you ticked, which the server enforces by default (review 2026-12-02 r4-5); the exceptions only the start hands on.
    kept = without_dns_options(own, setting=start_gave_dns_setting(a))
    return {**definition, "options": [*kept, *words, *allow]}


def dns_lists_image_note(name, a):
    """What a start says of the image server NAME where DNS blocklists are enforced, else None: a catalog image has
    no DNS stub or proxy of its own - its namespace holds an nftables table and the hosts pinned for it - so the
    lists do not see its lookups."""
    try:
        plan = launcher().dns_lists_plan(a)
    except Exception as exc:  # noqa: BLE001 - nothing known of the lists: nothing said
        LOG.debug("mcp", "the DNS blocklists of the start were not read for an image server", exc)
        return None
    if not plan.get("settings"):
        return None
    return (f"MCP server {name} is a container image: it is not checked against the DNS blocklists of this start (it "
            "has no DNS stub or proxy of its own; its network is an nftables table with the hosts pinned for it). "
            "A server defined with a command is checked.")


def with_start_session(a, definition):
    """The image server DEFINITION with network "full" as the start A runs it: its "session" (the start whose agent it
    serves), so that its network is what that session may reach and a question for the rest (mcp_session_egress.py).
    Another session is another definition - an instance of its own (start_instance) - whose decisions are its own.
    A server started on its own (no start), and every other network, is left as it is."""
    if network_value(definition.get("network")) != "full" or "image" not in definition and "rootfs" not in definition:
        return definition
    kind, key = exchange_key(a)
    if kind is None:
        return definition
    return {**definition, "session": {"key": key, "kind": kind}}


def start_definition(name, a, servers=None):
    """(instance, definition, digest) of server NAME as the start A runs it: instance_for its --mcp-limits,
    --mcp-mount and --mcp-env (NAME, or NAME.HASH), the definition with them, and the digest of what decides what it
    can reach (definition_digest of it with the gateway's rules of A's rulesets, A's backend). ValueError: NAME is not
    defined, or what the start asks for it is not valid."""
    servers = start_servers(a) if servers is None else servers
    if name not in servers:
        raise ValueError(f"Unknown MCP server: {name}; defined: {', '.join(sorted(servers))}; add it with sandbox-ai "
                         "mcp add NAME (sandbox-ai mcp catalog lists the catalogs' servers)")
    limits, mounts = start_change(a, name)
    mounts = start_folders(a, name, servers[name], mounts)
    instance, definition = instance_for(name, servers[name], limits, mounts, start_env(a).get(name))
    definition = with_start_dns(a, definition)  # (the start's DNS blocklists: another setting, another definition)
    definition, link, _note = linked(name, a, definition)
    definition = with_start_session(a, definition)
    gateway = launcher().mcp_gateway(a, name, None, definition=definition)  # (only its rules count for the digest)
    digest = definition_digest({**definition, "gateway": gateway["rules"]} if gateway else definition,
                               a.backend, a.podman_url)
    if link is not None:  # (the run's own: its service is that run's)
        instance = linked_instance(name, digest, link["run"])
    return instance, definition, digest


def separable(name, definition):
    """Whether server NAME (DEFINITION) may run in an instance of a start's own: not a helper (one per start, by its
    own name) and not a team's board (one board the team's members share)."""
    return "helper" not in definition and not name.startswith("team-")


def own_instance(name, digest):
    """NAME.HASH of the instance of server NAME for a start whose definition (its DIGEST, start_definition) differs
    from the one NAME runs with."""
    return f"{name}.{hashlib.sha256(str(digest).encode()).hexdigest()[:8]}"


def start_instance(name, a, servers=None, lent_by=None, stop=False):
    """(instance, definition, digest, note) of server NAME for the start A (start_definition), where an instance of
    the same name runs with another definition or other rules already (another project's server of this name, a
    definition changed by mcp set, another ruleset): an instance of its own for this start, NAME.HASH of what it runs
    - the one running serves its starts on, unchanged, and nothing of it reaches this start. NOTE says so (None: the
    instance is the start's as it is). ValueError for a helper or a team's board (one of each runs) and for an unknown
    server. LENT_BY (the run whose tunnel it borrows, vpn_for_servers): always an instance of that run's own,
    NAME.HASH of the run too - it serves that run alone and goes with it (stop_lent), and no other start, another
    tunnel behind it, ever reaches it (a helper is its start's own already, by its name). STOP: a helper or a team's
    board that no running start reaches is stopped here (ensure_running, begin_running: the start itself); without it
    this only looks and says in NOTE what the start would do (start_problems: the dry run, --fix-plan, the checks of a
    restart or of a swap - review 2026-12-02 r3-4: commit 19fb9514 stopped it in those too)."""
    instance, definition, digest = start_definition(name, a, servers)
    if definition.get("service_link"):
        # Linked to a service of this run: an instance of that run alone, whatever else runs (linked_instance).
        if lent_by is not None:
            raise ValueError(f"MCP server {name} is linked to a service (--mcp-service) and would borrow the start's "
                             "tunnel: a link is not made behind a VPN")
        if status(instance) == "running" and load_state(instance).get("definition") != digest:
            raise ValueError(f"MCP server {instance} is running with a different definition or other rules; stop it "
                             f"first: sandbox-ai mcp stop {instance}")
        return instance, definition, digest, None
    if lent_by is not None:
        launcher().load_vpn_module().check_run(lent_by)
        if "helper" in definition:
            return instance, definition, digest, None
        if not separable(name, definition):
            raise ValueError(f"MCP server {name} is a team's board, which reaches no network: it borrows no tunnel")
        return own_instance(name, f"{digest}|lent-by:{lent_by}"), definition, digest, None
    if status(instance) != "running" or load_state(instance).get("definition") == digest:
        return instance, definition, digest, None
    if not separable(name, definition):
        # One of it runs (a helper, a team's board). Left running by a start that ended (user report 2026-12-01: a
        # session's own board after its run had ended), no running start reaches it: stopped, and started anew for
        # this start. A running start that uses it keeps it: refused, naming that start and both ways out.
        users = board_users(name, instance, a)
        what = "a helper" if "helper" in definition else "a team's board"
        if not users and not stop:
            return instance, definition, digest, (
                f"MCP server {instance} runs with another definition or other rules and no running start reaches it "
                f"any more (left by a start that ended): it would be stopped and started anew as this start has it")
        if not users:
            with server_lock(instance):
                users = board_users(name, instance, a)  # (a start may have come to use it meanwhile)
                if not users:
                    stop_locked(instance, quiet=True)
            if not users:
                LOG.info("mcp", f"{instance}: stopped - it ran with another definition and no running start reached it")
                return instance, definition, digest, (
                    f"MCP server {instance} ran with another definition or other rules and no running start reaches it "
                    f"any more (left by a start that ended): it was stopped and starts again as this start has it")
        printable = shown_text
        shown = ", ".join(printable(user) for user in users)
        raise ValueError(f"MCP server {instance} is running with a different definition or other rules, and {what} "
                         f"runs once: {shown} use{'s' if len(users) == 1 else ''} it now. Stop "
                         + ("that start" if len(users) == 1 else "those starts") + " first ("
                         + "; ".join(f"sandbox-ai stop {printable(user)}" for user in users)
                         + f"), then start again - or stop the board for all of them: sandbox-ai mcp stop {instance}")
    own = own_instance(name, digest)
    if status(own) == "running" and load_state(own).get("definition") != digest:
        raise ValueError(f"MCP server {own} is running with a different definition or other rules; stop it first: "
                         f"sandbox-ai mcp stop {own}")
    return own, definition, digest, (
        f"MCP server {instance} runs with another definition or other rules (another project's server of that name, a "
        f"definition changed since it started, or other MCP rules): this start gets an instance of its own, {own}; "
        f"the running one serves its starts on (sandbox-ai mcp stop {instance} ends it)")


def board_users(name, instance, a):
    """The names of the running (or orphaned: serving_runs) starts that reach INSTANCE of the server NAME - not the run
    of the start A itself that is started again over it (a restart stops that one first: it is no reason to refuse)."""
    own = getattr(a, "start_key", None) or getattr(a, "start_id", None)
    users = []
    for run, record in sorted(serving_runs(name).items()):
        chosen = record.get("mcp_instances") if isinstance(record.get("mcp_instances"), dict) else {}
        if chosen.get(name, name) != instance:
            continue
        if isinstance(own, str) and own and record.get("start") == own:
            continue
        users.append(str(record.get("name") or record.get("run") or run))
    return users


def image_present(image, run=subprocess.run):
    """Whether Podman of this host has IMAGE (`podman image exists`: a server's containers run it with --pull=never);
    None when that cannot be said (no Podman, no answer; SANDBOX_AI_MCP_NO_IMAGE_CHECK=1: not asked - the tests' made-up
    images)."""
    if os.environ.get("SANDBOX_AI_MCP_NO_IMAGE_CHECK") == "1" or not shutil.which("podman"):
        return None
    try:
        return LOG.run("mcp", f"is the server image {image} there", ["podman", "image", "exists", image], runner=run,
                       ok=(0, 1), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=30, check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return None  # (its line in launcher.log says why)


IMAGE_FRESH = 60.0  # seconds: an answer "it is there" of a start's own check is used again by that start's servers


def image_there_before(a, clock=time.monotonic):
    """present(image) for ensure_running_locked of the start A: True for an image the start's own check (start_problems,
    through the start's present function) found there within IMAGE_FRESH seconds - a start with three image servers
    asked Podman for each image a second time, one server after another, milliseconds after it had been asked at
    once - else image_present asks (an image that was not there, or was not asked, a server started on its own: mcp
    start, mcp attach, mcp check)."""
    known = getattr(a, "mcp_images_there", None)

    def present(image):
        found = known.get(image) if isinstance(known, dict) else None
        if found is not None and 0 <= clock() - found <= IMAGE_FRESH:
            return True
        return image_present(image)
    return present


def gone_image_fix(name, image, signed=False, project=False, built=False, mode=None):
    """The fix (fixes.py) for the image IMAGE of the MCP server NAME that Podman no longer has. One pinned by its
    digest is pulled again by that digest: SIGNED (added from a catalog whose signature verified, in your mcp.json) -
    the very image that was added, its signature checked then, offered in every mode; otherwise (added unsigned, or
    PROJECT: a project file names the server, whatever it says of a signature) UNSIGNED - offered, but in the modes
    high and paranoid only shown with its command (fixes.STRICT: never pulled by an offer or --fix there). One BUILT
    here, or named by a tag, is shown with how it is added again."""
    spec = importlib.util.spec_from_file_location("sandbox_ai_fixes_for_mcp", HERE / "fixes.py")
    fixes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixes)
    missing = f"the image of the MCP server {name} ({image}) is not in Podman's store"
    if re.search(r"@sha256:[0-9a-f]{64}$", str(image)) and not built:
        pull = [["podman", "pull", str(image)]]
        if signed and not project:
            return fixes.fix("mcp-image", name, missing, "pull it again by its digest (the very image that was added "
                             "from a signed catalog; its signature was checked then)", pull, duration="a download")
        whose = "a project file names it" if project else "the image that was added unsigned"
        manual = (f"not offered in the security mode {mode}: nobody vouched for this image ({whose}); pull it "
                  f"yourself if you mean it, or start in the mode {fixes.LAXER}" if mode in fixes.STRICT else "")
        return fixes.fix("mcp-image", name, missing, f"pull it again by its digest ({whose}: nobody vouched for it)",
                         pull, duration="a download", unsigned=True, manual=manual)
    return fixes.fix("mcp-image", name, missing, "add it again",
                     [["sandbox-ai", "mcp", "remove", name], ["sandbox-ai", "mcp", "add", name]],
                     manual="it was built here or named by a tag: which image it is again is yours to say (sandbox-ai "
                            "mcp add NAME --build builds one its catalog has no signed image of)")


def server_engine(definition, a):
    """"bwrap" or "podman": how a start A runs the image server DEFINITION - Bubblewrap when its backend is bwrap and
    the rootfs is there, or when there is only the rootfs."""
    return "bwrap" if "rootfs" in definition and (getattr(a, "backend", None) == "bwrap" or "image" not in definition) \
        else "podman"


def runnable_problems(name, definition, a, given=None, present=None):
    """([problem], [fix]) of what would end every connection of the image server NAME (DEFINITION, as the start A runs
    it; GIVEN: its definition as defined, for whose word its image is) before it could answer: its image not in
    Podman's store (its containers run with --pull=never; the fix pulls it again by its digest, gone_image_fix), no
    init for its containers (Podman's --init without the host's catatonit, an image without an init of its own:
    image_init), its rootfs gone. The checks of a start (start_problems) and of every other way a server is started
    or reused (ensure_running: mcp start, mcp start --for, mcp attach --live, mcp check) - one that skipped them let
    each connection end with "ended before it answered"."""
    present = present or image_present
    given = definition if given is None else given
    problems, fixes = [], []
    if ("image" not in definition and "rootfs" not in definition) or is_endpoint(definition):
        # (a server reached at its endpoint - Burp in host mode - runs no container: nothing of this applies)
        return problems, fixes
    if server_engine(definition, a) == "podman":
        there = present(definition["image"])
        if there is False:
            problems.append(f"MCP server {name}: its image {definition['image']} is not there (its containers are not "
                            f"pulled at a start): podman pull {definition['image']}, or add it again (sandbox-ai mcp "
                            "add)")
            # Signed only as your mcp.json has it from a verified catalog: a project file's server of the name (it
            # wins over yours) is someone else's word, whatever "signed_by" it claims.
            project = getattr(a, "project_document", None)
            named = name in ((project.get("mcp_servers") or {}) if isinstance(project, dict) else {})
            fixes.append(ssh_keys_module().image_fix(name) if definition.get("ssh_key") else
                         gone_image_fix(name, definition["image"], signed=origin(name, given)["signed"] is True,
                                        project=named, built="built" in given, mode=getattr(a, "mode", None)))
            if definition.get("ssh_key"):
                problems[-1] = (f"MCP server {name}: the image of the SSH key's server is not built yet: sandbox-ai build "
                                "ssh (Debian's OpenSSH client and Python, nothing else)")
        else:
            try:  # (Podman's --init needs the host's catatonit: said here, before anything is started)
                image_init(name, definition)
            except ValueError as exc:
                problems.append(str(exc))
    elif not Path(str(definition["rootfs"].get("path", ""))).is_dir():
        problems.append(f"MCP server {name}: its rootfs is gone ({definition['rootfs'].get('path')}); add it again: "
                        "sandbox-ai mcp add ... --backend bwrap")
    return problems, fixes


def refused_with(problems, fixes, about):
    """The ValueError a start that is refused for PROBLEMS raises, with FIXES (fixes.py) for what offers them
    (attach_offered, the app's Preparing tab)."""
    error = ValueError(problems_text(problems, about))
    if fixes:
        error.fixes = list(fixes)
    return error


def readonly_project_notes(a, name, definition):
    """[note] where the start A mounts its project read-only (--workspace-ro, -W) and the server NAME (DEFINITION, as
    the start runs it) mounts that project writable (:rw): said, never capped or refused - the human said :rw, and
    the agent can write the project through that server. [] otherwise."""
    if not getattr(a, "workspace_ro", False):
        return []
    roots = []
    for workspace in getattr(a, "workspaces", None) or []:
        with contextlib.suppress(OSError, RuntimeError, TypeError):
            roots.append(Path(os.path.expanduser(workspace)).resolve())
    for mount in definition.get("mounts", []) if isinstance(definition.get("mounts"), list) else []:
        if not isinstance(mount, dict) or mount.get("mode") != "rw" or mount.get("host") in FOLDER_MARKERS:
            continue
        with contextlib.suppress(OSError, RuntimeError, TypeError):
            host = Path(str(mount.get("host"))).resolve()
            if any(host == root or host.is_relative_to(root) for root in roots):
                return [f"note: the agent's project is read-only (-W) but MCP server {server_of(name)} mounts it "
                        f"writable (:rw): the agent can write the project through that server"]
    return []


def start_problems(a, names, servers=None, present=None, fixes=None):
    """([problem], {name: instance}, [note]) of the --mcp servers NAMES of the start A, each checked before anything
    is made or started, every problem with its fix and all of them at once (a start used to fail on the first one,
    late, after its workspace and session were made - and again on the next): what the start asks for them
    (--mcp-limits, --mcp-mount, --mcp-env), their folders (there, or creatable when writable) and the administrator's
    policy, their variables and secrets (run_variables), their image (there: Podman runs it with --pull=never;
    PRESENT(image) -> True, False or None, default image_present) or rootfs, their VPN (their own profile there, the
    start's VPN in front: vpn_for_servers), macOS (no image server yet), and an instance of the same name running with
    another definition (start_instance: an instance of the start's own, said in a note; a helper's or a team's board
    is a problem). The instances: those that are not NAME. Names not in SERVERS are left to the caller (unknown)."""
    with contextlib.suppress(OSError, ValueError):
        settle_exchange()  # (the first start after the update: /work of the old default is the exchange folder)
    servers = start_servers(a) if servers is None else servers
    present = present or image_present
    problems, found, notes = [], {}, []
    notes += exchange_migration_notes(names)
    with contextlib.suppress(ValueError):
        notes += wildcard_notes(a, servers)
    wanted = {}
    for key, parse in (("limits", start_limits), ("mounts", lambda a: start_mounts(a, servers)), ("env", start_env)):
        try:
            wanted[key] = parse(a)
        except ValueError as exc:
            problems.append(str(exc))
            wanted[key] = {}
    l = launcher()
    vpn_module = None
    try:
        links = start_links(a)
    except ValueError:
        links = {}  # (link_problems says what is wrong with it)
    for name in dict.fromkeys(names):
        if name not in servers:
            continue
        own_problems = []
        try:
            _instance, definition = instance_for(name, servers[name], wanted["limits"].get(name),
                                                 start_folders(a, name, servers[name], wanted["mounts"].get(name)),
                                                 wanted["env"].get(name))
            if wanted["mounts"].get(name):
                check_start_mounts(a, {name: servers[name]})
        except ValueError as exc:
            problems.append(str(exc))
            if fixes is not None:  # (a read-only folder that is not there: made, empty, as the sandbox's --mount's is)
                fixes.extend(getattr(exc, "fixes", None) or [])
            continue
        if "image" in definition or "rootfs" in definition:
            if l.on_machine(a):
                own_problems.append(f"MCP server {name} is a container image of a catalog; on macOS such servers are "
                                    "not supported yet: start without it (a server defined with a command works)")
            for mount in definition.get("mounts", []):
                with contextlib.suppress(KeyError):
                    if is_workspace_folder(name, mount["target"], mount["host"]) or is_session_folder(mount["host"]):
                        continue  # (a folder of that workspace's own, or the session's: made before its instance starts)
                    try:
                        mount_host(f"{mount['target']}={mount['host']}:{mount.get('mode', 'ro')}", mount["host"],
                                   mount.get("mode", "ro"))
                    except ValueError as exc:
                        own_problems.append(f"MCP server {name}: {exc} (sandbox-ai mcp set {name} --mount ...)")
                        if fixes is not None:  # (user 2026-12-14: offered made, empty, as a start's --mcp-mount's is
                            fixes.extend(getattr(exc, "fixes", None) or [])  # - not only said)
            if not own_problems:  # (the folders there: the host-path policy its start holds them to, read-only too;
                try:                # a risk you chose is said here, before anything is made - as a note too, which the
                    # start's log, the app and the web show (a warning of the launcher's log alone was seen by nobody)
                    check_image_mounts(name, definition, remember=False,
                                       warn=lambda text: notes.append(f"warning: {text}"))
                except ValueError as exc:
                    own_problems.append(str(exc))
            try:
                check_image_policy(name, definition)
            except ValueError as exc:
                own_problems.append(str(exc))
            own_problems += run_variables(name, definition, notes=notes)[1]
            if is_endpoint(definition) and not endpoint_listening(definition["endpoint"],
                                                                  lan=endpoints_module().is_lan(definition)):
                # Reached at its endpoint from this host (Burp in host mode, x64dbg in your VM): no image runs. It may
                # come up later - a note, not a problem: the relay connects when the agent does.
                notes.append(f"MCP server {name}: nothing answers on {definition['endpoint']} yet - " + (
                    f"start x64dbg with its MCP plugin in your VM (sandbox-ai mcp endpoint {name} check)"
                    if "endpoint_entry" in definition else
                    "start your Burp with the MCP extension enabled (sandbox-ai mcp burp check)"))
            if definition.get("endpoint_token") and secret_value(definition["endpoint_token"]) is None:
                own_problems.append(f"MCP server {name}: its token is not set: sandbox-ai secrets set "
                                    f"{definition['endpoint_token']} (the token of {endpoints_module().label(definition)})")
            found_problems, found_fixes = runnable_problems(name, definition, a, servers[name], present)
            own_problems += found_problems
            if fixes is not None:  # (what makes it: fixes.py - offered with everything else the start lacks)
                fixes += found_fixes
        notes += readonly_project_notes(a, name, definition)
        agent = definition.get("agent", "codex")
        if "command" in definition and getattr(a, "backend", None) == "podman" and agent in l.AUTH_TARGETS and \
                not any(str(option).split("=", 1)[0] in ("--image", "--image-variant", "-i", "-iv")
                        for option in definition.get("options") or []) and \
                present(f"localhost/{agent}-sandbox:latest") is False:
            # A command server (demo, a team's board) runs in an agent's image, codex unless it names another:
            # missing, its sandbox failed later with Podman's bare "image exists" status.
            own_problems.append(f"MCP server {name}: it runs in the image of {agent} (localhost/{agent}-sandbox:"
                                f"latest), which is not built here: sandbox-ai build {agent}")
        own_vpn = network_of(definition)[1]
        if own_vpn and not getattr(a, "vpn", None):
            try:
                vpn_module = vpn_module or l.load_vpn_module()
                vpn_module.load_profile(own_vpn)
            except (OSError, ValueError) as exc:
                own_problems.append(f"MCP server {name}: its VPN: {exc}")
        behind = None
        if getattr(a, "vpn", None):
            try:
                # Behind the start's VPN; where that runs once at a time (WireGuard, Mullvad, a persistent Tailscale
                # node) the start's own tunnel, borrowed - its instance is the run's own, chosen when it starts.
                behind = vpn_for_servers(a, [name]).get(name)
            except (OSError, ValueError) as exc:
                own_problems.append(str(exc))
                if fixes is not None:  # (the start's VPN profile that is not there: what makes it, once)
                    fixes += [item for item in getattr(exc, "fixes", None) or []
                              if item["id"] not in {other["id"] for other in fixes}]
        if not own_problems and lent_of(behind)[0]:
            notes.append(f"MCP server {name} reaches the network through the start's tunnel of {a.vpn}, lent to it "
                         "(one key, one tunnel: no second tunnel of the same profile); it comes up once that tunnel "
                         "is up, and stops with the start")
        elif not own_problems:
            try:
                instance, _definition, _digest, note = start_instance(name, a, servers, stop=False)  # (looks only)
            except ValueError as exc:
                own_problems.append(str(exc))
            else:
                if instance != name:
                    found[name] = instance
                if note:
                    notes.append(note)
        problems += own_problems
        if name in links and not own_problems:  # (--mcp-service: the human's own value of its variable wins: said)
            try:
                note = linked(name, a, start_definition(name, a, servers)[1])[2]
            except ValueError as exc:
                problems.append(str(exc))
            else:
                if note:
                    notes.append(note)
    problems += link_problems(a, names, servers)
    return list(dict.fromkeys(problems)), found, notes


def problems_text(problems, about="the MCP servers of this start"):
    """What a start with PROBLEMS (start_problems) is told: the one problem, else each on a line of its own after how
    many there are (with ABOUT: "this start" when others than its MCP servers' are among them) - none of them is a
    reason to try one at a time."""
    if len(problems) == 1:
        return problems[0]
    return (f"{len(problems)} problems with {about} (nothing was started or made; fix them, then start again):\n"
            + "\n".join(f"  - {problem}" for problem in problems))


def remember_instance(a, name, instance):
    """The instance of server NAME the start A reaches (its socket is mounted, its record names it): a.mcp_instances."""
    found = dict(getattr(a, "mcp_instances", None) or {})
    if instance == name:
        found.pop(name, None)
    else:
        found[name] = instance
    with contextlib.suppress(AttributeError):
        a.mcp_instances = found


def ensure_running(name, a, vpn=None):
    """Start the server sandbox for NAME unless it already runs; returns 'running' or 'started'. VPN (sandbox-ai
    mcp start --vpn) puts that VPN profile in front for this start, whatever the definition says. The instance is
    start_instance's: NAME, NAME.HASH for a start with limits, folders or variables of its own, or one of its own
    where NAME runs with another definition; behind the start's tunnel, borrowed (a LentVpn), the run's own."""
    instance, _definition, _digest, note = start_instance(name, a, lent_by=lent_run(name, vpn), stop=True)
    if note and (getattr(a, "mcp_instances", None) or {}).get(name) != instance:
        print(f"agent-sandbox: {note}", file=sys.stderr)  # (the start's check said it already otherwise)
    remember_instance(a, name, instance)
    with server_lock(instance):
        return ensure_running_locked(name, a, vpn, instance)


def lent_run(name, vpn):
    """The run whose tunnel the server NAME borrows behind VPN (LentVpn), None for any other VPN; ValueError for a
    tunnel borrowed from a start that does not run (nothing lends it yet)."""
    lent, run = lent_of(vpn)
    if lent and run is None:
        raise ValueError(f"MCP server {name} borrows the tunnel of its start's --vpn {vpn}, which lends it only while "
                         "it runs: the server comes up with that start")
    return run


def begin_running(name, a, vpn=None):
    """ensure_running without its wait: the server for NAME started (unless it runs) and left starting; the function
    returned waits until it is ready (its socket, its network checked, "started" said) and returns 'running' or
    'started'. The server's lock is held until then: a start begins each of its servers, then waits for them, so that
    their sandboxes come up side by side instead of one after another."""
    instance, _definition, _digest, note = start_instance(name, a, lent_by=lent_run(name, vpn), stop=True)
    if note and (getattr(a, "mcp_instances", None) or {}).get(name) != instance:
        print(f"agent-sandbox: {note}", file=sys.stderr)  # (the start's check said it already otherwise)
    remember_instance(a, name, instance)
    held = contextlib.ExitStack()
    held.enter_context(server_lock(instance))
    try:
        outcome = ensure_running_locked(name, a, vpn, instance, wait=False)
    except BaseException:
        held.close()
        raise

    def ready():
        with held:
            return outcome() if callable(outcome) else outcome
    return ready


def gateway_arguments(gateway):
    """--gateway CONFIG for the relay (runtime.py --internal-mcp-serve), or nothing without rules."""
    if gateway is None:
        return []
    encoded = base64.urlsafe_b64encode(json.dumps(gateway, separators=(",", ":")).encode()).decode()
    if len(encoded) > GATEWAY_LIMIT:
        raise ValueError(f"The MCP rules for {gateway['server']} are larger than {GATEWAY_LIMIT >> 10} KiB")
    return ["--gateway", encoded]


def helper_command(name, plan, a, directory, sock, gateway):
    """The launcher's command for helper NAME (agent_sandbox.add_helpers; its network PLAN, server_network): the
    agent in a sandbox of its own, with its login, its provider's hosts, kits, rules and hooks (unlike other
    servers), serving agent_mcp.py, which runs the agent for each task the lead gives it."""
    definition, _ = checked_plan(plan, "helper")
    agent = definition["helper"]
    rules = list(definition.get("rules") or [])
    if definition.get("project_rules") is not None:
        # The project's rules hold for the helper's own tools too; its sandbox reads no project file.
        path = directory / "project-rules.json"
        write_private(path, definition["project_rules"])
        rules.append(str(path))
    pod = pod_name(name)
    serve = ["python3", "-I", f"/opt/sandbox-ai/{AGENT_MCP.name}", agent,
             *(["--skip-permissions"] if definition.get("skip_permissions") else []),
             # On the run's LLM server: the options of the agent's command for that model (Codex's profile ...).
             *[word for option in definition.get("agent_options") or [] if isinstance(option, str)
               for word in ("--agent-option", option)]]
    # A helper on the run's LLM server (--llm): that server and model, the run's way to it, no provider host, no
    # login; else its own provider (its login and hosts).
    llm = definition.get("llm") if isinstance(definition.get("llm"), str) else None
    llm_words = ["--llm", llm, *[str(word) for word in definition.get("llm_options") or []]] if llm else []
    return [sys.executable, "-I", str(launcher().launcher_script()), agent,
            "--backend", a.backend, *(["--podman-url", a.podman_url] if a.podman_url else []),
            "--no-config", "--helper-of", name, *[value for path in rules for value in ("--rules", path)],
            *start_dns_words(a), *start_dns_allow_words(a),  # (the starts' DNS blocklists and exceptions: one setting)
            # What narrows the lead narrows its helper: the security mode, a read-only workspace, no login.
            "--mode", definition.get("mode") or "medium", "--telemetry", definition.get("telemetry") or "off",
            *(["--workspace-ro"] if definition.get("workspace_ro") else []),
            *(["--no-auth"] if definition.get("no_auth") else []),
            *(["--dangerously-skip-permissions"] if definition.get("skip_permissions") else []), *llm_words,
            # What narrows the lead on the same /work narrows its helper: what it hides, its budget, its privacy check.
            *[word for glob in definition.get("hide") or [] if isinstance(glob, str) for word in ("--hide", glob)],
            *(["--budget", str(definition["budget"])] if isinstance(definition.get("budget"), str) else []),
            *(["--privacy-check", "always"] if definition.get("privacy_check") == "always" else []),
            *(["--ask", definition["ask"]] if definition.get("ask") in ("on", "off", "allow") and
              definition.get("ask") != "on" else []),
            *(["--identity", definition["identity"]] if isinstance(definition.get("identity"), str) else []),
            *(["--git-identity"] if definition.get("git_identity") is True else []),
            *[word for value in definition.get("toolchains") or [] if isinstance(value, str)
              for word in ("--toolchain", value)],
            # An agent without a login (Goose, OpenHands, nanobot, Letta Code): the lead's keys, its only provider.
            *[word for key in definition.get("api_keys") or [] if isinstance(key, str)
              for word in ("--api-key", key)],
            "--state-dir", str(directory / "home"), "--mcp-socket-dir", str(sock),
            *(["--pod-name", pod] if a.backend == "podman" else []),
            *(["--mcp-approvals-dir", str(directory / "approvals")] if gateway and gateway.get("approvals") else []),
            *plan["launcher"],
            "--mount", f"{AGENT_MCP}:/opt/sandbox-ai/{AGENT_MCP.name}:ro",
            "--workspace", definition["workspace"], "--binary", "python3",
            "--", "-I", "/sandbox/runtime.py", "--internal-mcp-serve", f"{launcher().MCP_SERVE_DIR}/server.sock",
            *gateway_arguments(gateway), "--", *serve]


def started_for(a):
    """The start an MCP server is started for, recorded in its mcp.json (sandbox-ai list shows the server below it):
    {"start": the start directory's id or None, "run": the run id or None}, from the launcher's arguments A (its
    run_id and start key) or from a.started_for (mcp attach sets it); None for a server started on its own."""
    given = getattr(a, "started_for", None)
    if isinstance(given, dict):
        found = {key: given.get(key) if isinstance(given.get(key), str) else None for key in ("start", "run")}
    else:
        start = getattr(a, "start_key", None) or getattr(a, "start_id", None)
        run = getattr(a, "run_id", None)
        found = {"start": start if isinstance(start, str) else None, "run": run if isinstance(run, str) else None}
    if not any(found.values()):
        return None
    if not isinstance(given, dict):  # (the launcher starting it for its own start: it prepares that start until its
        with contextlib.suppress(Exception):  # run is registered - unused_reason keeps the server while it lives)
            found["launcher"] = {"pid": os.getpid(), "pid_start": net_module().process_start(os.getpid())}
    return found


def ensure_running_locked(name, a, vpn=None, instance=None, wait=True):
    """ensure_running under the lock of INSTANCE (start_instance: NAME, NAME.HASH with the start's own limits, folders
    or variables, or one of its own where NAME runs with another definition). WAIT False: a server it starts is left
    starting, and what it returns then is the function that waits until it is ready (begin_running)."""
    servers = start_servers(a)
    if name not in servers:
        raise ValueError(f"Unknown MCP server: {name}; defined: {', '.join(sorted(servers))}; add it with sandbox-ai "
                         "mcp add NAME (sandbox-ai mcp catalog lists the catalogs' servers)")
    limits, mounts = start_change(a, name)
    if mounts:  # the start's own folders: a writable one that is not there yet is made now (as mcp add makes it)
        check_start_mounts(a, {name: servers[name]}, create=True, out=lambda line: print(line, file=sys.stderr))
    mounts = start_folders(a, name, servers[name], mounts)  # (and the start's workspace where it is bound to it)
    make_workspace_folders(name, a, mounts)  # (its own folders of that workspace: there before it starts)
    base, definition = instance_for(name, servers[name], limits, mounts, start_env(a).get(name))
    definition = with_start_dns(a, definition)  # (the start's DNS blocklists: start_definition)
    definition, link, _note = linked(name, a, definition)  # (--mcp-service: the run's own instance, below)
    # What is started is what start_definition names - the session of an egress-all server too (review 0.2.81 e:
    # left out here, the server ran with no session and with another digest than the start's own check reckons).
    definition = with_start_session(a, definition)
    instance = instance if isinstance(instance, str) and server_of(instance) == name and \
        re.fullmatch(INSTANCE_PATTERN, instance) else base
    if link is not None:
        gateway = launcher().mcp_gateway(a, name, None, definition=definition)
        instance = linked_instance(name, definition_digest(
            {**definition, "gateway": gateway["rules"]} if gateway else definition, a.backend, a.podman_url),
            link["run"])
    directory = state_dir(instance)
    # How it is named in what is said: NAME, or NAME.HASH with its limits (an instance of a start's own limits) and
    # the folders of the start's own.
    label = name if instance == name else f"{instance} ({limits_text(default_limits(definition))}" + "".join(
        f"; {m['target']}={m['host']}:{m.get('mode', 'ro')}" for m in definition.get("mounts", [])
        if m["target"] in (mounts or {})) + ")"
    # The relay is the gateway: its rules come from this run's rulesets and are part of what the server is.
    gateway = launcher().mcp_gateway(a, name, directory / "approvals" if "image" in definition or "rootfs" in definition
                                     else launcher().MCP_APPROVALS_DIR, definition=servers[name])
    digest = definition_digest({**definition, "gateway": gateway["rules"]} if gateway else definition,
                               a.backend, a.podman_url)
    # Its network, decided in the one place for it (with VPN: behind that VPN, whatever the definition says).
    plan = server_network(instance, definition, vpn)  # (an instance: its own VPN container and pod)
    if plan.get("tor_note"):  # behind Tor, what of it does not work there (TOR_LIMITS), said as it starts
        LOG.info("mcp", plan["tor_note"])
        print(f"agent-sandbox: {plan['tor_note']}", file=sys.stderr)
    if "image" in definition or "rootfs" in definition:  # (the DNS blocklists see a command server's lookups only)
        dns_note = dns_lists_image_note(name, a)
        if dns_note:
            LOG.info("mcp", dns_note)
            print(f"agent-sandbox: {dns_note}", file=sys.stderr)
    if launcher().on_machine(a) and ("image" in definition or "rootfs" in definition):
        # The bridge of a catalog server runs on this host and listens on a Unix socket there, which the sandboxes in
        # podman machine's VM cannot connect to (TODO.md: macOS support, stage 4).
        raise ValueError(f"MCP server {name} is a container image of a catalog; on macOS such servers are not "
                         "supported yet (their bridge would run on the Mac, out of reach of podman machine's VM). "
                         "A server defined with a command (\"command\" in mcp.json) works.")
    # What would end each of its connections before the server answers (its image gone, no init for its containers,
    # its rootfs gone), refused now with the fix - for every way it is started or reused, as a start's own check
    # refuses it (runnable_problems): a running one too, whose image was removed meanwhile.
    problems, fixes = runnable_problems(name, definition, a, servers[name], image_there_before(a))
    if ("image" in definition or "rootfs" in definition) and plan.get("vpn") and plan.get("reaches") and \
            not plan.get("lent") and not plan.get("vpn_type"):
        # Its VPN profile cannot be read (gone, damaged): said now, as a start's own check says it - not as a VPN
        # container that never comes up. (A command server's launcher refuses it as any start does.)
        try:
            launcher().load_vpn_module().load_profile(plan["vpn"])
        except (OSError, ValueError) as exc:
            problems.append(f"MCP server {name}: its VPN: {exc}")
    if problems:
        LOG.warning("mcp", f"{label}: refused - " + "; ".join(problems))
        raise refused_with(problems, fixes, f"the MCP server {name}")
    if status(instance) == "running":
        if load_state(instance).get("definition") != digest:
            # Another project's definition of this name: its workspace must not reach this agent. Other rules
            # for it: they must not hold for this agent instead of its own.
            LOG.warning("mcp", f"{label}: refused - it runs with another definition or other rules")
            raise ValueError(f"MCP server {label} is running with a different definition or other rules; "
                             f"stop it first: sandbox-ai mcp stop {instance}")
        # Behind the VPN this start puts it behind, or behind its own definition's (vpn None here): a server of
        # that definition started meanwhile with another (mcp start NAME --vpn OTHER) is not this one's way out.
        check_running_vpn(instance, vpn if vpn is not None else plan["vpn"] if plan["reaches"] else None)
        state = load_state(instance)
        try:
            # Shared by several starts: it is used again only while it still has its VPN (the tunnel's container
            # runs, its kill switch is in place, the server is in its namespace).
            verify_network(instance, {**plan, "vpn": state.get("vpn")}, a, state.get("podman_url"))
            usable = machine_ready(instance, a).get("ready",
                                                    (launcher().mcp_socket_dir(instance) / "server.sock").exists)()
        except ValueError as exc:
            print(f"agent-sandbox: MCP server {label} lost its VPN ({exc}); it is started again", file=sys.stderr)
            usable = False
        if usable:
            LOG.info("mcp", f"{label}: runs already (PID {state.get('pid')}); this start uses it")
            note_use_of(a, instance)  # (its run is registered only after its servers are up; a live attach's long ago)
            return "running"
        LOG.info("mcp", f"{label}: runs, but its socket or its VPN is gone; it is stopped and started again")
        stop_locked(instance)  # alive but its socket (or its VPN) is gone: replace it rather than start a second one
    held = held_elsewhere(instance, plan)  # a tunnel of its own of a profile another sandbox holds: said now
    if held:
        LOG.warning("mcp", f"{label}: refused - {held}")
        raise ValueError(held)
    lender = launcher().load_vpn_module() if plan["lent"] else None
    not_lent = lender.lent_tunnel_problem(plan["lent_by"], lender.lends_by_volume(a)) if lender is not None else None
    if not_lent:
        # (a run that ended, or one whose lender could not start: it went on without it and wrote down why)
        LOG.warning("mcp", f"{label}: refused - the run {plan['lent_by']} does not lend its tunnel: {not_lent}")
        raise ValueError(f"MCP server {label} borrows the tunnel of the run {plan['lent_by']} (--vpn {plan['vpn']}), "
                         f"which does not lend it now: {not_lent}")
    check_vpn_starts(instance, plan)  # never back outside the VPN of a running start that reaches it
    sock = launcher().mcp_socket_dir(instance)
    definition = plan["definition"]
    variables = {}
    if "image" in definition or "rootfs" in definition:
        # Its variables (required ones, optional ones there are, plain values, secrets), every problem at once; its
        # containers get exactly these, each --env=NAME with the value in the bridge's environment.
        variables, problems = run_variables(name, definition)
        if problems:
            raise ValueError("; ".join(problems))
        if definition.get("ssh_key"):
            # What an upload is checked against beside keys - the secrets of this run, never kept with the definition
            variables.update(ssh_keys_module().start_variables(definition, a, launcher()))
        definition = run_definition(definition, variables)
        plan = {**plan, "definition": definition}
    # The server sandbox can write its socket directory: start from a fresh one. Questions of an earlier
    # server are void: their asker is gone.
    # Emptied where it is, never replaced (0.2.2): a running start's sandbox has this very folder bound (its relay
    # reaches server.sock in it), so a server restarted in place (mcp restart, mcp update --restart) is reached by
    # that start's next connection; a new folder would leave the start with the old, empty one.
    emptied(sock)
    shutil.rmtree(directory / "approvals", ignore_errors=True)
    for path in (directory, sock, directory / "home", directory / "work", directory / "approvals"):
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.chmod(0o700)
    if "image" in definition or "rootfs" in definition:
        check_image_mounts(name, definition)
        check_image_policy(name, definition)
        # A container (or a Bubblewrap sandbox of the image's rootfs) per connection, started by a small bridge on
        # this host: it brings its own isolation (image_command, mcp_rootfs.bwrap_args); the bridge only connects
        # the socket with its stdio. Bubblewrap when the run's backend is bwrap and the rootfs is there, or when
        # there is only the rootfs.
        # (With a VPN the plan has the Podman form only: a VPN is a container's network namespace.)
        engine = "bwrap" if "rootfs" in definition and (a.backend == "bwrap" or "image" not in definition) else "podman"
        if is_endpoint(definition):
            engine = "host"  # reached at its endpoint on this host: no container (mcp_http.py below)
        unenforced = unenforced_text(label) if engine == "podman" else None
        if unenforced:  # (said as the agent's own limits are: the human decides whether that is enough)
            LOG.info("mcp", unenforced)
            print(f"agent-sandbox: {unenforced}", file=sys.stderr)
        if plan.get("egress") and not plan["vpn"]:
            # Its egress rules are loaded with this host's nft: without it the server would reach your network.
            problem = egress_module().prerequisite_problem(engine)
            if problem:
                LOG.warning("mcp", f"{label}: refused - {problem}")
                raise ValueError(f"MCP server {label}: {problem}")
        bridge = [*cached_script("runtime.py"), "--internal-mcp-serve", str(sock / "server.sock"),
                  *gateway_arguments(gateway), "--"]
        if engine == "host":
            # Burp's MCP extension in your own Burp (burp.py's host mode): for each connection mcp_http.py on this
            # host speaks to its endpoint on loopback, behind the relay - the gateway with this start's MCP rules,
            # the records, the questions. No agent's sandbox reaches the port; this server has no network of its own.
            # An endpoint on a machine of yours (x64dbg's plugin in your VM, endpoints.py): --lan, its one private
            # address; its token from your secrets into mcp_http.py's environment (never an argument).
            cmd = [*bridge, sys.executable, "-I", str(HERE / "mcp_http.py"),
                   *(["--lan"] if endpoints_module().is_lan(definition) else []), definition["endpoint"]]
        elif engine == "bwrap":
            if plan["vpn"]:
                raise ValueError(f"MCP server {name}: no VPN under Bubblewrap")  # (server_network refused it before)
            if not Path(definition["rootfs"]["path"]).is_dir():
                raise ValueError(f"MCP server {name}: its rootfs is gone ({definition['rootfs']['path']}); add it "
                                 "again: sandbox-ai mcp add ... --backend bwrap")
            checked = directory / "rootfs-definition.json"
            # With its egress (mcp_rootfs.run loads the rules into each connection's namespace before it runs).
            write_private(checked, {**definition, "egress": plan.get("egress")})
            # Each connection under the watch (what ends its processes is recorded: watched), Bubblewrap too.
            cmd = [*bridge, *watched(directory, instance, definition,
                                     rootfs_module().bwrap_command(checked, definition, launcher()))]
        elif not plan["vpn"]:
            cmd = [*bridge, *watched(directory, instance, definition, connection_command(plan))]
        else:
            # The VPN's container first (checked; a failure stops the server), then the bridge, whose connections'
            # containers join its network namespace through the guard (connection_command). The wrapper is the
            # supervisor: stopping it takes the tunnel down too, and the tunnel's end stops the server. The watch is
            # outside the guard: it hands the guard's podman run line a --cidfile (podman create takes it), nothing
            # that chooses a network.
            if plan["vpn_type"] == "tor" and not definition.get("mounts"):
                check_tor_image_user(name, definition["image"])  # with mounts it runs as 0:0 anyway
            # Behind the start's tunnel, lent: the VPN container borrows it (no tunnel, no key of its own).
            wrapper = ["--internal-mcp-borrow", str(plan["vpn"]), plan["vpn_container"], str(sock.resolve()),
                       plan["lent_by"]] if plan["lent"] else \
                ["--internal-mcp-vpn", str(plan["vpn"]), plan["vpn_container"], str(sock.resolve())]
            cmd = [sys.executable, "-I", str(HERE / "vpn.py"), *wrapper, "--", *bridge,
                   *watched(directory, instance, definition, connection_command(plan))]
        environment = dict(os.environ)
        environment.update(variables)
        for key in (endpoints_module().TOKEN_ENV, endpoints_module().HINT_ENV):
            environment.pop(key, None)  # (only this server's own, below)
        if engine == "host" and definition.get("endpoint_token"):
            token = secret_value(definition["endpoint_token"])
            if token is None:
                raise ValueError(f"MCP server {name}: its token is not set: sandbox-ai secrets set "
                                 f"{definition['endpoint_token']}")
            environment[endpoints_module().TOKEN_ENV] = token
        if engine == "host" and "endpoint_entry" in definition:
            hint = endpoints_module().guide(definition).get("hint")
            if hint:
                environment[endpoints_module().HINT_ENV] = hint.replace("{name}", name)
        # The bridge compares every folder with what was checked here before each connection's container.
        environment["SANDBOX_AI_MCP_MOUNTS"] = json.dumps(mount_records(definition))
        # What it cannot serve and a server that ended before it answered: said to the agent with the server's name
        # (sandbox-ai mcp show NAME) and recorded beside the container watch's records (last_problem).
        environment.update(SANDBOX_AI_MCP_NAME=name, SANDBOX_AI_MCP_INSTANCE=instance,
                           SANDBOX_AI_MCP_RECORDS=str(directory / WATCH_FILE))
        if plan["vpn"] and plan.get("egress"):
            # Its VPN container loads its egress rules (and pins its hosts through the tunnel); each connection's guard
            # checks them (vpn.mcp_wrapper, vpn.mcp_guard).
            environment[egress_module().EGRESS_ENV] = json.dumps(plan["egress"], sort_keys=True)
        # What was released while an earlier run of it ran (sandbox-ai mcp allow) lasted until that one ended.
        (directory / egress_module().RELEASED_FILE).unlink(missing_ok=True)
        # (and what a server started on its own was answered "for the run"; a session's are its run's)
        egress_module().session_module().forget_decisions(directory)
        egress_module().sweep_instance(instance, directory)  # (questions of a guard that was killed: closed)
        log = directory / "supervisor.log"
        process = start_logged(cmd, directory, cwd=str(directory), env=environment)
        LOG.info("mcp", f"{label}: its bridge starts ({engine}, {'behind the VPN ' + plan['vpn'] if plan['vpn'] else 'no VPN'}"
                        f"), PID {process.pid}; its log: {log}")
        save_state(instance, {"pid": process.pid, "pid_start": launcher().process_start(process.pid, PROC),
                              "server": name, "limits": default_limits(definition),
                              "image": definition.get("image"), "backend": engine, "definition": digest,
                          # The folders it mounts (a start's own, --mcp-mount: shown by mcp list beside its instance).
                          **({"mounts": [{key: m.get(key, "ro") for key in ("target", "host", "mode")}
                                         for m in definition["mounts"]]} if definition.get("mounts") else {}),
                          **({"rootfs": definition["rootfs"]["sha256"]} if engine == "bwrap" else {}),
                          "vpn": plan["vpn"], "lent_by": plan["lent_by"],
                          # Linked to a service of one run (--mcp-service): that run's alone, stopped with it.
                          **({"linked_run": link["run"], "service_link": link} if link else {}),
                          "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                          "started_for": started_for(a)})
        def started():
            waited(instance, lambda: wait_for_socket(sock / "server.sock", log, process, name=label), log)
            verified_or_stopped(instance, plan, a)
            form = (f"Bubblewrap, rootfs {definition['rootfs']['sha256'][:12]}" if engine == "bwrap"
                    else f"reached at {definition['endpoint']} from this host" if engine == "host"
                    else f"container {definition['image']}")
            # What it reaches (the start's summary): its network as this start runs it - a linked one's as targets.
            reach = "" if engine == "host" else f"; network: {network_label(plan['definition'])}"
            print(f"agent-sandbox: MCP server {label} started ({form}){reach}", file=sys.stderr)
            return "started"
        return started() if wait else started
    pod = pod_name(instance)
    if a.backend == "podman" and launcher().remove_stale_pod(a, pod, sock.resolve()):
        print(f"agent-sandbox: removed pod {pod} left behind by an earlier MCP server {instance}", file=sys.stderr)
    if "helper" in definition:
        cmd = helper_command(name, plan, a, directory, sock, gateway)
        process = start_logged(cmd, directory)
        LOG.info("mcp", f"{name}: the helper {definition['helper']} starts in its own sandbox, PID {process.pid}; its "
                        f"log: {directory / 'supervisor.log'}")
        save_state(name, {"pid": process.pid, "pid_start": launcher().process_start(process.pid, PROC),
                          "command": cmd[cmd.index("--", cmd.index("--internal-mcp-serve")) + 1:],
                          "helper": definition["helper"], "backend": a.backend, "podman_url": a.podman_url,
                          "definition": digest, "vpn": plan["vpn"], "lent_by": plan["lent_by"],
                          "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                          "started_for": started_for(a)})
        def started():
            waited(instance, lambda: wait_for_socket(sock / "server.sock", directory / "supervisor.log", process,
                                                     name=name, **machine_ready(name, a)), directory / "supervisor.log")
            verified_or_stopped(instance, plan, a)
            print(f"agent-sandbox: helper {definition['helper']} ({name}) started in its own sandbox", file=sys.stderr)
            return "started"
        return started() if wait else started
    cmd = server_command(instance, plan, a, directory, sock, gateway)
    log = directory / "supervisor.log"
    process = start_logged(cmd, directory)
    LOG.info("mcp", f"{label}: starts in its own sandbox ({a.backend}"
                    f"{', behind the VPN ' + plan['vpn'] if plan['vpn'] else ''}), PID {process.pid}; its log: {log}")
    save_state(instance, {"pid": process.pid, "pid_start": launcher().process_start(process.pid, PROC),
                          "server": name, "limits": default_limits(definition),
                          "command": definition["command"], "backend": a.backend,
                          "podman_url": a.podman_url, "definition": digest, "vpn": plan["vpn"],
                          "lent_by": plan["lent_by"], "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                          "started_for": started_for(a)})
    def started():
        waited(instance, lambda: wait_for_socket(sock / "server.sock", log, process, name=label,
                                                 **machine_ready(instance, a)), log)
        verified_or_stopped(instance, plan, a)
        print(f"agent-sandbox: MCP server {label} started in its own sandbox", file=sys.stderr)
        return "started"
    return started() if wait else started


def emptied(directory):
    """DIRECTORY with nothing in it, the folder itself kept (its inode: a bind mount of it stays valid); a link or a
    file in its place is removed (and the folder made by the caller)."""
    path = Path(directory)
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        with contextlib.suppress(OSError):
            path.unlink()
        return
    if not path.is_dir():
        return
    for child in list(path.iterdir()):
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child, ignore_errors=True)
        else:
            with contextlib.suppress(OSError):
                child.unlink()


def waited(instance, wait, log):
    """WAIT() (a server's socket awaited), with its time and its failure in launcher.log (the server's own log: LOG)."""
    begun = time.monotonic()
    try:
        wait()
    except Exception as exc:
        LOG.warning("mcp", f"{instance}: did not come up after {time.monotonic() - begun:.1f} s (its log: {log})", exc)
        with contextlib.suppress(AttributeError, TypeError):
            exc.launch_logged = True  # (the start's own line names the server without saying all of this again)
        raise
    LOG.info("mcp", f"{instance}: its socket is there after {time.monotonic() - begun:.1f} s")


def server_command(name, plan, a, directory, sock, gateway):
    """The launcher's command for the command server NAME (its network PLAN, server_network): the server in a
    sandbox of its own with no credentials, its own options, and the VPN the plan puts in front."""
    definition, _ = checked_plan(plan, "command")
    return [sys.executable, "-I", str(launcher().launcher_script()), definition.get("agent", "codex"),
            "--backend", a.backend, *(["--podman-url", a.podman_url] if a.podman_url else []),
            "--no-provider-defaults", *server_options(definition, plan["vpn"]), "--no-auth", "--no-config",
            "--state-dir", str(directory / "home"), "--mcp-socket-dir", str(sock),
            *(["--pod-name", pod_name(name)] if a.backend == "podman" else []),
            *(["--mcp-approvals-dir", str(directory / "approvals")] if gateway and gateway.get("approvals") else []),
            *plan["launcher"],
            "--workspace", definition.get("workspace") or str(directory / "work"), "--binary", "python3",
            "--", "-I", "/sandbox/runtime.py", "--internal-mcp-serve", f"{launcher().MCP_SERVE_DIR}/server.sock",
            *gateway_arguments(gateway), "--", *definition["command"]]


def start_logged(cmd, directory, **options):
    """Start a server's supervisor CMD with its output through the log reader (`mcp.py --internal-log DIR`,
    a process of its own: the server outlives this launcher)."""
    read, write = os.pipe()
    try:
        with open(os.devnull, "rb") as null:
            subprocess.Popen([*cached_script("mcp.py"), "--internal-log", str(directory)],
                             stdin=read, stdout=null, stderr=null, start_new_session=True)
        return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=write, stderr=write, start_new_session=True,
                                **options)
    finally:
        os.close(read)
        os.close(write)


def split_log(directory, stream):
    """The supervisor's output from STREAM into DIRECTORY: the relay's tool-call records to mcp-calls.jsonl,
    its questions to approvals/ID.json (and the outcome to ID.done once the call was decided), the rest to
    supervisor.log. The relay writes these lines, never the server: the server's own stderr reaches this
    stream only prefixed, and the relay is not dumpable, so the server cannot write to its stderr."""
    directory = Path(directory)
    approvals = directory / "approvals"
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW
    # A write that fails (a full disk, a quota) loses that line only: the reader goes on reading, else the
    # supervisor's next line found its output closed and the server's relay failed every call from then on, also
    # once there was room again. What was lost is said in the file once a line can be written there again.
    lost = {"supervisor.log": 0, "mcp-calls.jsonl": 0}
    # Each log is rotated at MCP_LOG_PART (statedirs.rotate: renamed, compressed beside it, the oldest parts beyond
    # their limit dropped) - a server that runs for weeks wrote hundreds of MB. The lock, held shared while this runs,
    # tells gc to leave these logs to it.
    lock = None
    with contextlib.suppress(OSError):
        lock = os.open(directory / ".log.lock", os.O_RDONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        fcntl.flock(lock, fcntl.LOCK_SH)
    files, sizes = {}, {}

    def rotated(name):
        with contextlib.suppress(Exception):  # a log that cannot be rotated is written on
            module = statedirs_module()
            if module.rotate(directory / name, module.MCP_ARCHIVE_LIMIT, rotation_time()):
                return True
        return False

    def reopen(name):
        if files.get(name) is not None:
            files.pop(name).close()
        fd = os.open(directory / name, flags, 0o600)
        sizes[name] = os.fstat(fd).st_size
        files[name] = open(fd, "ab", buffering=0)

    def write(name, data):
        if lost[name]:
            why = "not written (the disk was full or not writable)"
            note = json.dumps({"event": "lost", "lines": lost[name], "server": directory.name, "reason": why}) + "\n" \
                if name.endswith(".jsonl") else f"sandbox-ai: {lost[name]} lines of this log were {why}\n"
            data = note.encode() + data
        try:
            if files.get(name) is None:
                reopen(name)
            view = memoryview(data)
            while view:  # (unbuffered: a write cut short by the full disk is finished, or fails, here)
                view = view[files[name].write(view):]
            lost[name] = 0
            sizes[name] += len(data)
            if sizes[name] > MCP_LOG_PART:
                files.pop(name).close()
                if not rotated(name):
                    sizes[name] = -(MCP_LOG_PART // 4)  # tried again after a quarter more
                    files[name] = open(os.open(directory / name, flags, 0o600), "ab", buffering=0)
                else:
                    reopen(name)
        except OSError:
            lost[name] += 1

    def private(path, data):
        with contextlib.suppress(OSError):  # an unwritten question is never answered: its call is refused
            write_private(path, data)

    for name in lost:
        with contextlib.suppress(OSError):
            if os.lstat(directory / name).st_size > MCP_LOG_PART:
                rotated(name)  # (grown before this version, or by a reader of an older one)
        with contextlib.suppress(OSError):
            reopen(name)
    try:
        for line in iter(lambda: stream.readline(1 << 20), b""):
            if len(line) >= 1 << 20 and not line.endswith(b"\n"):
                # A line longer than one read (the relay caps its records far below it: McpGateway.emit; this is the
                # server's own noise, or a relay of another version): its rest is read and dropped - cut into pieces, its
                # second piece was taken for a record of its own, its first one for a record that did not parse.
                size = len(line)
                while True:
                    more = stream.readline(1 << 20)
                    size += len(more)
                    if not more or more.endswith(b"\n"):
                        break
                line = line[:4096] + f"... (a line of {size} bytes, cut here)\n".encode()
            kind, _, rest = line.partition(b" ")
            record = None
            if kind in (b"sandbox-ai-mcp-call", b"sandbox-ai-mcp-ask"):
                try:
                    record = json.loads(rest)
                except (ValueError, RecursionError):
                    pass
            if not isinstance(record, dict):
                write("supervisor.log", line)
                continue
            record.setdefault("server", directory.name)
            if kind == b"sandbox-ai-mcp-ask":
                ident = str(record.get("id", ""))
                if re.fullmatch(r"[0-9]{1,12}-[0-9]{1,10}-[0-9]{1,10}", ident) and approvals.is_dir():
                    private(approvals / f"{ident}.json", record)  # (asked again: the same question, open once more)
                    with contextlib.suppress(OSError):
                        (approvals / f"{ident}.state").unlink(missing_ok=True)
                continue
            write("mcp-calls.jsonl", (json.dumps(record, ensure_ascii=False) + "\n").encode())
            ident = str(record.get("question", ""))
            if re.fullmatch(r"[0-9]{1,12}-[0-9]{1,10}-[0-9]{1,10}", ident) and (approvals / f"{ident}.json").exists():
                approval = record.get("approval") if isinstance(record.get("approval"), dict) else {}
                if str(approval.get("reason") or "").startswith(NOT_ANSWERED):
                    # Nobody answered in time: no decision - the question stays open ("timed out"), answerable.
                    private(approvals / f"{ident}.state", {"state": "timeout", "time": record.get("time")})
                else:
                    private(approvals / f"{ident}.done", {**approval, "id": ident})
    finally:
        for stream_ in files.values():
            with contextlib.suppress(OSError):
                stream_.close()
        if lock is not None:
            os.close(lock)


MCP_LOG_PART = int(os.environ.get("SANDBOX_AI_MCP_LOG_PART") or 32 << 20)  # statedirs.MCP_LOG_PART
NOT_ANSWERED = "not answered yet"  # the start of runtime.NOT_ANSWERED: a call refused while its question stays open
_statedirs = None


def rotation_time():
    """The time a rotated log's older part is named by (tests: their own)."""
    return time.time()


def statedirs_module():
    global _statedirs
    if _statedirs is None:
        spec = importlib.util.spec_from_file_location("statedirs_for_mcp", HERE / "statedirs.py")
        with LOADING:
            if _statedirs is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _statedirs = loaded
    return _statedirs


def write_private(path, data):
    """PATH as JSON DATA that only you can read, replaced in one step (readers never see half a file)."""
    temporary = path.with_name(f".{path.name}.{os.getpid()}")
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600), "w") as stream:
        json.dump(data, stream)
    os.replace(temporary, path)


def log_main(directory):
    """`mcp.py --internal-log DIR`: split the supervisor's output (stdin) until it ends; questions also show up
    as desktop notifications, as an agent's do."""
    stop = threading.Event()
    with contextlib.suppress(Exception):  # notifications are a convenience; the log must be written regardless
        spec = importlib.util.spec_from_file_location("approvals_for_mcp", HERE / "approvals.py")
        approvals = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(approvals)
        threading.Thread(target=approvals.watch, args=(Path(directory) / "approvals", stop), daemon=True).start()
    try:
        split_log(directory, sys.stdin.buffer)
    finally:
        stop.set()
    return 0


def option_value(options, name):
    """The last value of option NAME in OPTIONS (as on a command line), or None."""
    value = None
    for index, token in enumerate(options):
        if token == name and index + 1 < len(options):
            value = options[index + 1]
        elif token.startswith(name + "="):
            value = token.partition("=")[2]
    return value


def stop(name, timeout=30):
    """Stop server NAME: all of its instances (NAME and the NAME.HASH of starts with limits of their own); an instance
    NAME.HASH alone."""
    if "." in name or not re.fullmatch(MCP_NAME_PATTERN, name):
        with server_lock(name):
            return stop_locked(name, timeout)
    others = [instance for instance in instances(name, include_stopped=True)
              if instance != name and status(instance) == "running"]
    with server_lock(name):
        stop_locked(name, timeout, quiet=bool(others))
    for instance in others:
        with server_lock(instance):
            stop_locked(instance, timeout)
    return 0


def stop_locked(name, timeout=30, quiet=False):
    if status(name) != "running":
        if not quiet:  # (QUIET: other instances of it are stopped instead)
            print(f"sandbox-ai mcp: MCP server {name} is not running", file=sys.stderr)
        return 0
    pid = load_state(name)["pid"]
    LOG.info("mcp", f"{name}: stopping its supervisor (PID {pid})")
    with contextlib.suppress(ProcessLookupError):  # it ended right after the check: stopped all the same
        os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + timeout
    while status(name) == "running" and time.monotonic() < deadline:
        time.sleep(0.2)
    if status(name) == "running":
        LOG.warning("mcp", f"{name}: its supervisor (PID {pid}) did not end within {timeout} s of SIGTERM: killed")
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)
        time.sleep(0.5)
        state = load_state(name)
        if state.get("backend") == "podman":
            engine = SimpleNamespace(podman_url=state.get("podman_url"))
            try:
                # Without its supervisor the pod would keep running the server; only our labelled one goes.
                launcher().remove_stale_pod(engine, pod_name(name), launcher().mcp_socket_dir(name).resolve())
            except (ValueError, subprocess.CalledProcessError) as exc:
                LOG.warning("mcp", f"{name}: its pod could not be removed", exc)
                print(f"agent-sandbox: {exc}", file=sys.stderr)
    (launcher().mcp_socket_dir(name) / "server.sock").unlink(missing_ok=True)
    (state_dir(name) / egress_module().RELEASED_FILE).unlink(missing_ok=True)  # (released until it stops)
    egress_module().session_module().forget_decisions(state_dir(name))  # (answered for its run, started on its own)
    egress_module().sweep_instance(name, state_dir(name))  # (questions of a guard that was killed: closed)
    (state_dir(name) / IN_USE_FILE).unlink(missing_ok=True)  # (the note of who reused it goes with it)
    print(f"sandbox-ai mcp: MCP server {name} stopped", file=sys.stderr)
    return 0


# --- a target released while a server runs (sandbox-ai mcp allow; docs/design/mcp-targets.md) --------------------
#
# Each connection's watch (mcp_egress.Watch) reads the instance's egress-released.json every second and opens what is
# new in that connection's rules (their chain "released", after the metadata services' refusal); a new connection
# opens it before the server runs. It lasts until the instance stops (stop_locked, and its next start, remove it);
# --keep writes it into the definition too (mcp set), for every later start. Refused where a start the server serves
# runs in a security mode that refuses opening by options (high, paranoid: modes.runtime_refusal of its run record).

RELEASE_OPTIONS = {"allow_tcp": "--allow-tcp", "allow_private": "--allow-private", "allow_hosts": "--allow-host"}
# The start option each stands for in a run's mode record ("refuses"): what the mode keeps closed for the agent stays
# closed for the servers it reaches.
RELEASE_MODE_OPTIONS = {"allow_tcp": "--allow-tcp", "allow_private": "--allow-net", "allow_hosts": "--allow-host"}


def released_of(instance):
    """What was released for the running INSTANCE (its egress-released.json), {} when nothing."""
    return egress_module().read_released(state_dir(instance) / egress_module().RELEASED_FILE)


def serving_runs(name, runs=None):
    """{run: record} of the running agent starts that reach server NAME (or an instance of it): their run records
    (net.running) - "mcp_servers", "mcp_instances", "mode". Without RUNS, the runs whose launcher was killed while their
    pod still runs (orphaned) count too: their agents reach their servers all the same."""
    if runs is None:
        orphans = {}
        runs = {**net_module().running(orphans)}
        for run, record in orphans.items():
            runs.setdefault(run, record)
    found = {}
    for run, record in runs.items():
        if not isinstance(record, dict) or record.get("kind") == "mcp" or str(run).startswith("mcp-"):
            continue
        servers = [server for server in record.get("mcp_servers") or [] if isinstance(server, str)]
        chosen = record.get("mcp_instances") if isinstance(record.get("mcp_instances"), dict) else {}
        if name in servers or any(isinstance(value, str) and server_of(value) == name for value in chosen.values()):
            found[run] = record
    return found


def release_refusal(name, wanted, runs=None):
    """Why releasing WANTED ({key: [values]}) for server NAME while it runs is refused, or None: a start it serves runs
    in a security mode that refuses the option it stands for (high, paranoid)."""
    options = [RELEASE_MODE_OPTIONS[key] for key in RELEASE_OPTIONS if wanted.get(key)]
    for run, record in sorted(serving_runs(name, runs).items()):
        refused = launcher().MODES.runtime_refusal(record.get("mode"), options, record.get("run", run))
        if refused:
            mode = (record.get("mode") or {}).get("name", "?") if isinstance(record.get("mode"), dict) else "?"
            return (f"MCP server {name} serves {shown_text(str(record.get('run', run)))}, which runs in the "
                    f"security mode {mode}: nothing is opened there while it runs, for the agent or its servers. "
                    f"What holds: the server reaches what its definition released at its start ({refused})")
    return None


def allow_running(name, wanted, keep=False, out=print, runs=None):
    """sandbox-ai mcp allow NAME: WANTED ({"allow_tcp": [IP:PORT], "allow_private": [CIDR], "allow_hosts": [NAME:PORT]})
    opened for the running instances of server NAME now (their connections and the next ones), until each stops;
    KEEP also keeps it in its definition (mcp set) for every later start. {"server", "released": {...}, "instances",
    "kept", "message"}. ValueError for what cannot be released: a server that is no image server with network, a
    value that is not valid (a metadata service, every address), a start it serves in the modes high and paranoid."""
    wanted = {key: list(dict.fromkeys(str(value) for value in wanted.get(key) or [])) for key in RELEASE_OPTIONS}
    if not any(wanted.values()):
        raise ValueError("give what to release: --allow-tcp IP:PORT, --allow-private CIDR or --allow-host NAME:PORT")
    servers = definitions()
    if name not in servers:
        raise ValueError(f"no MCP server {name}; sandbox-ai mcp list shows them")
    definition = servers[name]
    kind = server_kind(definition)
    if kind == "command":
        raise ValueError(f"MCP server {name} runs a command in a sandbox of its own, the run mcp-{name}: open it there "
                         f"with sandbox-ai net allow mcp-{name} --allow-tcp IP:PORT")
    if definition.get("endpoint"):
        raise ValueError(endpoint_refusal(name, definition, "sandbox-ai mcp allow"))
    if kind != "image":
        raise ValueError(f"MCP server {name} has no network of its own to open (a helper)")
    if network_value(definition.get("network", "none")) == "none":  # (a link of its start is no network either)
        raise ValueError(f"MCP server {name} is offline (no network at all): sandbox-ai mcp set {name} --network "
                         "targets --allow-tcp IP:PORT gives it what you release, from its next start")
    rt = egress_module().runtime()
    for key, values in wanted.items():
        for value in values:
            try:
                checked_allowed(key, [value], RELEASE_OPTIONS[key])
                address = rt.egress_endpoint(value)[0] if key == "allow_tcp" else None
                if address is not None and rt.egress_metadata(address):
                    raise ValueError(f"{value} is a cloud's metadata service: never released")
                if key == "allow_private" and any(
                        net.version == meta.version and net.overlaps(meta) for net in
                        [ipaddress.ip_network(value, strict=False)] for meta in rt.EGRESS_METADATA):
                    raise ValueError(f"{value} holds a cloud's metadata service: never released")
            except ValueError as exc:
                raise ValueError(str(exc)) from None
    refused = release_refusal(name, wanted, runs)
    if refused:
        raise ValueError(refused)
    if keep:
        # Checked first, as mcp set checks it (an --allow-host needs --network targets): nothing is released otherwise.
        old_definition = read_config()[1].get(name)
        if not isinstance(old_definition, dict):
            raise ValueError(f"MCP server {name} is not in {config_file()}: only a server of yours keeps what you "
                             "release (--keep)")
        changes = {key: list(dict.fromkeys([*old_definition.get(key, []), *values]))
                   for key, values in wanted.items() if values}
        set_definition(name, changes)
    running = instances(name)
    if not running and not keep:
        raise ValueError(f"MCP server {name} does not run: what you release while it runs lasts until it stops. For "
                         f"every start: sandbox-ai mcp allow {name} ... --keep (or sandbox-ai mcp set {name})")
    for instance in running:
        path = state_dir(instance) / egress_module().RELEASED_FILE
        have = released_of(instance)
        merged = {key: list(dict.fromkeys([*have.get(key, []), *wanted[key]])) for key in RELEASE_OPTIONS}
        write_private(path, {key: values for key, values in merged.items() if values})
    shown = ", ".join(value for values in wanted.values() for value in values)
    result = {"server": name, "released": {key: values for key, values in wanted.items() if values},
              "instances": running, "kept": bool(keep)}
    text = (f"MCP server {name} reaches {shown} now ({', '.join(running)}: its connections and the next ones, within a "
            "second), until it stops" if running else f"MCP server {name} does not run")
    if keep:
        set_server(name, {key: list(dict.fromkeys([*(read_config()[1].get(name) or {}).get(key, []), *values]))
                          for key, values in wanted.items() if values}, out=lambda line: None)
        text += (f"; kept in its definition for every later start (a start from now on gets an instance with it: "
                 f"sandbox-ai mcp show {name})")
    LOG.info("mcp", f"{name}: released while it runs: {shown}" + (" (kept)" if keep else ""))
    result["message"] = text
    out(text)
    return result


def refused_records(name, limit=50):
    """The newest LIMIT refused connections of server NAME and its instances (their egress-refused.jsonl), oldest
    first: [{"time", "server", "address", "protocol", "port", "why", "release"}]."""
    found = [record for instance in instances(name, include_stopped=True) for record in refused_of(instance, limit)]
    return sorted(found, key=lambda record: str(record.get("time", "")))[-limit:]


def refused_of(instance, limit=50):
    """The newest LIMIT refused connections of INSTANCE alone (its egress-refused.jsonl), oldest first."""
    path = state_dir(instance) / egress_module().REFUSED_LOG
    try:
        with open(path, "rb") as stream:
            stream.seek(max(0, stream.seek(0, os.SEEK_END) - (1 << 20)))
            lines = stream.read().decode("utf-8", "replace").splitlines()[-limit:]
    except OSError:
        return []
    found = []
    for line in lines:
        with contextlib.suppress(ValueError, RecursionError):
            record = json.loads(line)
            if isinstance(record, dict) and isinstance(record.get("address"), str):
                found.append(record)
    return found


def lent_instances(run):
    """The running instances that borrow the tunnel of the run RUN (their state's "lent_by")."""
    root = state_dir("x").parent
    try:
        names = sorted(path.name for path in root.iterdir() if path.is_dir() and not path.is_symlink())
    except OSError:
        return []
    return [name for name in names if re.fullmatch(INSTANCE_PATTERN, name) and load_state(name).get("lent_by") == run
            and status(name) == "running"]


def stop_lent(run, timeout=30):
    """When the run RUN ends (agent_sandbox, before its tunnel goes): every server that borrows its tunnel is stopped -
    it served that run alone, and without the tunnel it would reach nothing (its kill switch holds). Returns their
    names; one that cannot be stopped is said and logged, the others are stopped all the same."""
    stopped = []
    for name in lent_instances(run):
        try:
            with server_lock(name):
                stop_locked(name, timeout, quiet=True)
            stopped.append(name)
        except (OSError, ValueError) as exc:
            LOG.warning("mcp", f"{name}: borrowed the tunnel of the run {run}, which ends; it could not be stopped", exc)
            print(f"agent-sandbox: MCP server {name} could not be stopped ({exc}); it reaches nothing without the "
                  f"tunnel of {run} (sandbox-ai mcp stop {name})", file=sys.stderr)
    return stopped


# --- servers nothing uses any more (a run's end, sandbox-ai gc, sandbox-ai list) ----------------------------------
#
# A server started FOR a start (its mcp.json's "started_for": --mcp, a helper, a team's board, mcp attach, a link or a
# lent tunnel) serves the starts that reach it; when the last of them ends, nothing needs it and it is ended
# (stop_unused: at a run's end, by sandbox-ai gc and its daily pass). Who uses it is read from the registry of the
# runs that live (net.running, with those whose launcher is gone but whose pod runs: they reach it all the same),
# never from a counter that can drift. What a person started on its own (sandbox-ai mcp start NAME: no
# "started_for") is theirs and stays until `mcp stop`, as does one started for a kept start that is not running
# (mcp start NAME --for START, mcp attach: it waits for that start's next start).

UNUSED_GRACE = 600  # seconds: a server started or reused this recently may belong to a start that is still preparing
CLOCK_BACK = 86400  # seconds: a time this far ahead is a clock that was wrong, not a start that began a moment ago
IN_USE_FILE = "in-use.json"  # {"uses": [{"run", "time"}], "run", "time" (the last)}: the runs that reused it lately


def recently(then, now=None):
    """Whether the wall-clock time THEN (seconds since the epoch) is within UNUSED_GRACE seconds before NOW - or ahead of
    it, up to CLOCK_BACK: a clock set back is taken as "a moment ago", never as long ago (nothing is ended on it)."""
    delta = (time.time() if now is None else now) - then
    return -CLOCK_BACK <= delta < UNUSED_GRACE


def read_uses(instance):
    """[(run, time)] of the notes in INSTANCE's in-use.json (note_use); [] when there is none or it is damaged."""
    try:
        data = json.loads((state_dir(instance) / IN_USE_FILE).read_text())
        entries = data["uses"] if isinstance(data.get("uses"), list) else [data]  # (the one note of 0.2.73 itself)
        return [(item["run"], float(item["time"])) for item in entries
                if isinstance(item, dict) and isinstance(item.get("run"), str)]
    except (OSError, ValueError, KeyError, TypeError, RecursionError, AttributeError):
        return []


def note_use(instance, run):
    """Note that the start RUN reuses the running INSTANCE now (a start registers its run only after its servers are
    up: until then nothing says it needs them, so another run's end or gc leaves a server used this recently alone).
    Every run that reused it lately stays noted (one that ends must not wipe the note of another that prepares).
    Called under the server's lock. Never an error of the start."""
    if not isinstance(run, str) or not run:
        return
    with contextlib.suppress(OSError, ValueError):
        now = time.time()
        uses = [(other, when) for other, when in read_uses(instance) if other != run and recently(when, now)]
        uses.append((run, now))
        write_private(state_dir(instance) / IN_USE_FILE,
                      {"uses": [{"run": other, "time": when} for other, when in uses], "run": run, "time": now})


def note_use_of(a, instance):
    """note_use for the start A: its run (a.run_id), else the run it was started for (a.started_for: mcp attach --live
    to a run that registered long ago names its server in run.json only once the relay is open)."""
    note_use(instance, getattr(a, "run_id", None) or (started_for(a) or {}).get("run"))


def used_recently(instance, ending=None, now=None):
    """Whether a run other than ENDING reused INSTANCE within UNUSED_GRACE seconds (note_use)."""
    return any(run != ending and recently(when, now) for run, when in read_uses(instance))


def claim_server(instance):
    """`mcp start NAME` on a server that runs already, started for a start: it is the person's now (no "started_for":
    started on its own), and stays when that start ends. Nothing is made for a server that has no state."""
    if not load_state(instance).get("started_for"):
        return
    with server_lock(instance):
        state = load_state(instance)
        if state.get("started_for"):
            state["started_for"] = None
            save_state(instance, state)


def started_epoch(state):
    """The time INSTANCE's state says it was started, in seconds since the epoch, or None."""
    try:
        import calendar  # (here: list and mcp list load no calendar module)
        return calendar.timegm(time.strptime(str(state.get("started")), "%Y-%m-%dT%H:%M:%SZ"))
    except (ValueError, TypeError, OverflowError):
        return None


def live_registry():
    """{run: record} of the runs that live: registered as running, or orphaned (their launcher is gone, their pod
    runs on: their agents reach their servers all the same), or not to be judged now (their launcher is gone and Podman
    does not say whether their pod runs; their run.json is being written): those use everything (instance_users)."""
    orphans, unjudged = {}, {}
    runs = dict(net_module().running(orphans, unjudged))
    for found in (orphans, unjudged):  # (unjudged: Podman did not answer, or run.json is being written: it may use all)
        for run, record in found.items():
            runs.setdefault(run, record)
    return runs


def instance_users(instance, runs, ending=None):
    """The ids of the live runs RUNS ({run: record}, live_registry) that reach INSTANCE of its server, not the run
    ENDING (it is going: its record may still be there)."""
    name = server_of(instance)
    found = []
    for run, record in runs.items():  # (a run that cannot say what it reaches reaches everything: never nothing)
        if not isinstance(record, dict) or record.get("kind") == "mcp" or str(run).startswith("mcp-") or \
                ending is not None and ending in (run, record.get("run")):
            continue
        if record.get("unknown") or record.get("unreadable") or not isinstance(record.get("mcp_servers"), list):
            found.append(run)  # (not judged now, being written, or of a sandbox-ai that did not record its servers)
    for run, record in serving_runs(name, runs).items():
        if ending is not None and ending in (run, record.get("run")):
            continue
        chosen = record.get("mcp_instances") if isinstance(record.get("mcp_instances"), dict) else {}
        if chosen.get(name, name) == instance and run not in found:
            found.append(run)
    return found


def start_exists(start):
    """Whether the kept start START (its id: its session directory) is still there; True when that cannot be told."""
    try:
        sessions = starts_module().module("sessions")
        return (sessions.session_dir(start) / "session.json").is_file()
    except Exception:  # noqa: BLE001 - not told: the server is left alone
        return True


def launcher_lives(given):
    """Whether the launcher GIVEN ({"pid", "pid_start"} of started_for: the one that started the server for its start)
    still runs - that very process (its start time: a reused PID is not it). Anything else: False."""
    if not isinstance(given, dict) or not isinstance(given.get("pid"), int) or isinstance(given.get("pid"), bool):
        return False
    start = given.get("pid_start")
    if not isinstance(start, int) or isinstance(start, bool):
        return False  # (no start time: a reused PID could pass for it - the grace alone holds then)
    try:
        return bool(net_module().alive(given["pid"], start))
    except Exception:  # noqa: BLE001 - not told: the grace alone holds
        return False


def unused_reason(instance, runs, ending=None, now=None):
    """Why the running INSTANCE serves nobody any more, in words - or None: a live run reaches it (RUNS: live_registry,
    without the run ENDING), it was started on its own (a person's: mcp stop ends it), it was started for a start that
    waits for its next start, or it was started or reused so recently that its start may be preparing still."""
    state = load_state(instance)
    if instance_users(instance, runs, ending):
        return None
    owner = state.get("started_for") if isinstance(state.get("started_for"), dict) else {}
    runs_named = [value for value in (state.get("linked_run"), state.get("lent_by"), owner.get("run"))
                  if isinstance(value, str) and value]
    start = owner.get("start") if isinstance(owner.get("start"), str) and owner.get("start") else None
    if not runs_named and start is None:
        return None  # (no owner: started on its own, or before 0.1.78)
    if any(run in runs and run != ending for run in runs_named):
        return None  # (the run it was started for lives: it may still be getting ready to reach it)
    if owner.get("run") != ending and launcher_lives(owner.get("launcher")):
        return None  # (the launcher that started it still prepares its start: its run is not registered yet)
    if used_recently(instance, ending, now):
        return None
    began = started_epoch(state)
    if owner.get("run") != ending and began is not None and recently(began, now):
        return None
    if runs_named:
        return f"the run {shown_text(runs_named[0])} it was started for has ended and no start uses it"
    if not start_exists(start):
        return "the start it was started for was deleted and no start uses it"
    return None  # (kept for a start that does not run: its next start reaches it)


def running_instances():
    """The names of the instances of every server with a state here whose supervisor runs."""
    root = state_dir("x").parent
    try:
        names = sorted(path.name for path in root.iterdir() if path.is_dir() and not path.is_symlink())
    except OSError:
        return []
    return [name for name in names if re.fullmatch(INSTANCE_PATTERN, name) and status(name) == "running"]


def unused_instances(ending=None, reached=(), runs=None):
    """[{"instance", "why"}] of the running instances nobody uses any more: with ENDING (a run that ends), those it
    reached (REACHED: their names) or was the owner of (started for it, linked to its service, borrowing its tunnel);
    without, every one."""
    running = running_instances()
    if not running:
        return []  # (most hosts: nothing to look at, and no registry of runs to read)
    runs = live_registry() if runs is None else runs
    found = []
    for instance in running:
        if ending is not None:
            state = load_state(instance)
            owner = state.get("started_for") if isinstance(state.get("started_for"), dict) else {}
            if instance not in reached and ending not in (state.get("linked_run"), state.get("lent_by"),
                                                           owner.get("run")):
                continue
        why = unused_reason(instance, runs, ending)
        if why:
            found.append({"instance": instance, "why": why})
    return found


def stop_unused(ending=None, reached=(), dry_run=False, timeout=30, runs=None, out=None):
    """End the servers nobody uses any more (unused_instances): at the end of the run ENDING those it reached or
    started, else (sandbox-ai gc) all. DRY_RUN: only list them. Each is checked again under its lock, so a start that
    reaches it meanwhile keeps it; one that cannot be stopped is said and left, the others are stopped all the same.
    Returns [{"instance", "why", "stopped"}]. OUT: where what is said goes (default standard error)."""
    say = out or (lambda line: print(line, file=sys.stderr))
    done = []
    for item in unused_instances(ending, reached, runs):
        instance = item["instance"]
        if dry_run:
            done.append({**item, "stopped": False})
            continue
        try:
            with server_lock(instance):
                if unused_reason(instance, live_registry() if runs is None else runs, ending) is None:
                    continue  # (a start reached it meanwhile)
                LOG.info("mcp", f"{instance}: {item['why']}: it is stopped")
                stop_locked(instance, timeout, quiet=True)
            done.append({**item, "stopped": True})
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            LOG.warning("mcp", f"{instance}: nothing uses it any more; it could not be stopped", exc)
            say(f"agent-sandbox: MCP server {instance} serves nobody any more but could not be stopped ({exc}); "
                f"sandbox-ai mcp stop {instance}")
            done.append({**item, "stopped": False})
    return done


# --- an MCP server for a named start (mcp start NAME --for START, mcp attach NAME START) ---------------------

# Why a running sandbox reaches a new MCP server only after a restart unless it is attached with --live: its agent
# (claude, codex or opencode) reads its MCP servers when it starts (--mcp-config, -c mcp_servers, opencode.json).
LIVE = ("a running sandbox cannot take a new MCP server while it runs unless it is attached with --live: its agent "
        "(claude, codex or opencode) reads its MCP servers when it starts (--mcp-config, -c mcp_servers, "
        "opencode.json); --live opens the server's relay in the running sandbox now (Codex sees it after sandbox-ai "
        "kits restart-agent START, inside its sandbox; OpenCode only after a new start)")

_starts = None


def starts_module():
    global _starts
    if _starts is None:
        spec = importlib.util.spec_from_file_location("starts_for_mcp", HERE / "starts.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _starts is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _starts = loaded
    return _starts


def start_arguments(data, extra=(), run=None):
    """The launcher's arguments of a kept start (its session.json DATA) with EXTRA options, prepared as its next
    start prepares them (preset, project file, security mode) and checked as it checks them: a ValueError names
    what the administrator's policy or the start's security mode refuses (the same words as at a start).

    RUN: the run (run.json, with "directory") of the running sandbox these arguments act on - agents add, a helper,
    mcp attach --live, browser start, kits attach, mcp change, a bridge's side: its project file is the one its START
    read (started_project), never the file as it is now, which its agent can write (/work/.sandbox-ai.json). A file
    that changed since is said in a.project_changed (and recorded as a safeguard of the run), never obeyed. Without
    RUN: a new start's arguments - the file as it is now, trusted or refused (a restart, the next start)."""
    l = launcher()
    sessions = starts_module().module("sessions")
    with sessions.in_directory(data["cwd"]):
        argv, _ = l.load_presets_module().apply(l.canonical_options([data["agent"], *sessions.run_options(data), *extra]),
                                                canonical=l.canonical_options, with_mode=True,
                                                credential=l.copies_credential, private=l.private_source)
        argv = l.canonical_options(argv)
        try:
            a = l.parse_args(argv)
        except SystemExit:
            raise ValueError("the start's saved options no longer parse; start it anew") from None
        if run is not None:
            config_path, document = started_project(a, run, data)
            changed = project_change(a, run, data, config_path)
        else:
            config_path, document = l.load_project_config(a)
            changed = None
        merged = l.merge_config(argv, a, document) if document else argv
        if document:
            a = l.parse_args(merged)
        user_defaults, policy = l.load_user_defaults(a), l.load_policy()
        a = l.MODES.apply(l.launcher_namespace(), merged, a, document, config_path, user_defaults, policy)
        a.project_config, a.project_document = (str(config_path) if config_path else None), document
        a.project_changed = changed
        l.check_policy(a, policy)
        l.MODES.check(l.launcher_namespace(), a, policy)
        a.mcp_workspace = start_workspace(a)  # (its first workspace as its own folder resolves it: start_folders)
    return a


def run_arguments(record):
    """The launcher's arguments of the running sandbox RECORD (run.json, with "directory") from its own record alone:
    the options it started with (start_options: its command line with its project file's options, a value of --env
    left out) and the project file as its start read it (started_project) - for a run whose kept start cannot be read
    where this runs (a bridge's half on another host). ValueError when its run kept neither (an older sandbox-ai):
    nothing is made up for it."""
    l = launcher()
    options, agent = record.get("start_options"), record.get("agent")
    if not isinstance(options, list) or not all(isinstance(word, str) for word in options) or \
            agent not in l.AGENT_PROGRAMS or not isinstance(record.get("project_file"), dict):
        raise ValueError(f"{run_shown(record)}: its run keeps no record of the options it started with (an older "
                         "sandbox-ai)")
    try:
        a = l.parse_args(l.canonical_options([agent, *options]))
    except SystemExit:
        raise ValueError(f"{run_shown(record)}: the options it started with do not parse here") from None
    # (its project file's options are among them already: only the file's other keys - rules, servers, mode)
    config_path, document = started_project(a, record)
    user_defaults, policy = l.load_user_defaults(a), l.load_policy()
    argv = [agent, *options]
    a = l.MODES.apply(l.launcher_namespace(), argv, a, document, config_path, user_defaults, policy)
    a.project_config, a.project_document = (str(config_path) if config_path else None), document
    a.project_changed = None
    l.check_policy(a, policy)
    return a


def run_shown(record, data=None):
    return shown_text(record.get("name") or (data or {}).get("name") or record.get("run") or "the run")


def started_project(a, record, data=None):
    """(path, document) of the project file the running sandbox RECORD (its run.json) started with: its start's
    record of it (agent_sandbox.project_record, in the run's folder, which no sandbox reaches), checked as a start
    checks it - never the file as it is now. A run of an older sandbox-ai kept no such record: one whose rulesets'
    record says it read no project file gets none, as does one whose file is not in your trusted list (a start reads
    only a trusted file, and nothing in a sandbox can take one out of that list: its start read none - or you took
    it out since, your word); else the strictest reading there is - the file now, only while it is exactly what you
    trusted - and a ValueError with the ways out otherwise (never "no project file" for a file you trust)."""
    l = launcher()
    shown = run_shown(record, data)
    if a.no_config:
        return None, None  # (its options say so, as at its start)
    summary = record.get("project_file")
    if isinstance(summary, dict) and isinstance(record.get("directory"), str):
        try:
            kept = l.read_project_record(Path(record["directory"]) / l.PROJECT_RECORD)
        except ValueError as exc:
            raise ValueError(f"{shown}: {exc}; nothing was changed - {shown} runs on; restart it to add this: "
                             f"sandbox-ai resume {shown} --restart") from None
        if kept is not None and kept["path"] == summary.get("path") and kept["path"] is None:
            return None, None
        if kept is not None and kept["path"] == summary.get("path") and kept["text"] is not None:
            path = Path(kept["path"])
            a.project_text, a.project_sha256 = kept["text"], kept["sha256"]
            return path, l.checked_project_document(a, path, kept["text"].encode())
        # (named in run.json, not there or its bytes not known): read as for a run of an older sandbox-ai
    sources = record.get("rules_sources")
    if not isinstance(summary, dict) and isinstance(sources, dict) and "project_config" in sources \
            and sources["project_config"] is None:
        a.project_text = a.project_sha256 = None
        return None, None  # (an older sandbox-ai's run whose start read no project file: its rulesets say so)
    path, now = l.project_file_path(a), None
    trusted = l.trusted_configs(note=lambda text: None)
    if str(path) not in trusted:
        a.project_text = a.project_sha256 = None
        return None, None  # (never trusted: its start did not read it)
    with contextlib.suppress(OSError, ValueError):
        if path.exists() or path.is_symlink():
            now = hashlib.sha256(l.read_config_bytes(path)).hexdigest()
    if now is not None and trusted.get(str(path)) != now:
        raise ValueError(
            f"{shown} was started by an older sandbox-ai, which kept no copy of the project file its start read, and "
            f"{l.printable(path)} is not what you trusted (changed since, or new - its agent may have written it): "
            f"nothing was changed, {shown} runs on. Review the file and trust it once it is right (sandbox-ai wizard "
            f"trust {shlex.quote(str(path))}), or put back the one you trusted")
    try:
        return l.load_project_config(a)
    except ValueError as exc:
        raise ValueError(f"{shown} was started by an older sandbox-ai, which kept no copy of the project file its "
                         f"start read; the file now cannot be used for it: {exc}") from None


def project_note(a, result, out=None):
    """A project file changed under the running sandbox (a.project_changed, started_project): into RESULT's "notes"
    (the app and the web show them), said with OUT. RESULT is returned."""
    text = getattr(a, "project_changed", None)
    if text:
        notes = result.setdefault("notes", [])
        if text not in notes:
            notes.append(text)
            if out is not None:
                out(f"  note: {text}")
    return result


PROJECT_CHANGED = "project-file-changed"  # in a run's folder: the change of its project file reported last


def project_change(a, record, data, recorded):
    """The words for a project file that changed since the running sandbox RECORD started (it appeared, changed or
    was removed) and is not what you trust now - recorded once as a safeguard of the run; None when it is as its
    start read it, or the change is one you trusted (net allow --keep, wizard trust): that one waits for its next
    start. RECORDED: the path its start read (None: none)."""
    l = launcher()
    if a.no_config:
        return None
    path = Path(recorded) if recorded else l.project_file_path(a)
    try:
        now = hashlib.sha256(l.read_config_bytes(path)).hexdigest()
    except FileNotFoundError:
        now = None
    except (OSError, ValueError):
        now = "unreadable"  # (a link, a directory, too large: not what its start read)
    before = getattr(a, "project_sha256", None) if recorded else None
    if now == before or now not in (None, "unreadable") and \
            l.trusted_configs(note=lambda text: None).get(str(path)) == now:
        return None
    shown, shown_path = run_shown(record, data), l.printable(path)
    what = "appeared" if not recorded else "was removed" if now is None else "changed"
    text = (f"the project file {shown_path} of {shown} {what} while it runs (by its agent?): what was added now uses "
            f"the configuration {shown} started with; review the file before its next start")
    report_project_change(record, path, text, now)
    return text


def report_project_change(record, path, text, now):
    """TEXT as a safeguard of the run RECORD (safeguards.jsonl: the app, the web and sandbox-ai safeguards show it),
    once for each content NOW of the file; never fatal."""
    with contextlib.suppress(Exception):
        directory = Path(record["directory"])
        marker = directory / PROJECT_CHANGED
        seen = None
        with contextlib.suppress(OSError):
            seen = launcher().read_config_bytes(marker, 256).decode().strip()
        if seen == str(now):
            return
        guards = starts_module().module("safeguards")
        files = guards.run_files(record)
        if files:
            quoted = shlex.quote(str(path))
            guards.append(files[0], [guards.record(
                "workspace-review", shown_text(path), text,
                f"look at it before the next start: an agent's change is never trusted along - trust it once it is "
                f"right (sandbox-ai wizard trust {quoted}), or remove it", run=record.get("run"), target=str(path))])
        fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(str(now))


def serving(found=None):
    """{server: [start names]}: the agent starts that reach each MCP server now (their run says so), or will at
    their next start (their saved options name it)."""
    found = starts_module().entries(True, prune=False) if found is None else found
    served = {}
    for entry in found:
        if entry.get("kind") == "mcp":
            continue
        for name in dict.fromkeys((entry.get("mcp") or []) + (entry.get("mcp_running") or [])):
            served.setdefault(name, []).append(entry["name"])
    return served


def attach(name, start, restart=False, start_server=False, vpn=None, ask=None, out=print, again=None):
    """Connect the MCP server NAME to the agent start START (by name or id): kept in its options (--mcp NAME, for
    its later starts too), checked as its start checks it (policy, security mode, the server's definition). A
    stopped start reaches it from its next start; a running one only after a restart (LIVE says why), done now
    with RESTART (or when ASK(question) says yes), else named. START_SERVER (mcp start --for): the server is
    started now as that start starts it (its backend and rules). AGAIN: what the restart does with what the run released
    "for the run" (keep.again_at_resume: True, False, a list of ids; None: your again_at_resume - asked on a
    terminal, without one nothing is released again unasked: the caller asks first and says --again, --again-only or
    --no-again). {"server", "start", "state", "attached":
    "already" | "next start" | "restarted" | "after a restart", "server_started": bool, "message"}."""
    printable = shown_text
    starts = starts_module()
    entry = starts.find(start)
    shown = printable(entry["name"])
    if entry["kind"] == "mcp":
        raise ValueError(f"{shown} is an MCP server's sandbox: a server is attached to an agent's start")
    if entry["state"] == "damaged":
        raise ValueError(f"{shown} is damaged (see sandbox-ai list); repair or delete it first")
    if not entry.get("directory"):
        raise ValueError(f"{shown} is a run without a kept start, which keeps nothing to start again with, and {LIVE}; "
                         f"end it (sandbox-ai stop {shown}) and start anew with --mcp {name}")
    sessions = starts.module("sessions")
    key = entry["id"]
    data = sessions.load(key)
    running = entry["state"] in ("running", "paused")
    # Refused what its start would refuse. A running one: with the project file its start read (mcp start --for
    # starts the server for it as it runs; a restart checks its new start as a start: check_restart); a stopped one:
    # as its next start reads the file.
    record = net_module().running().get(entry.get("run") or "") if running else None
    a = start_arguments(data, ["--mcp", name], run=record)
    servers = definitions(a.project_document)
    if name not in servers:
        raise unknown_server(a, name, servers)
    if running and isinstance(entry.get("run"), str):
        a.run_id = entry["run"]  # (the run that lends its tunnel to the start's own servers while it runs)
    if getattr(a, "vpn", None):
        # A server that would leave outside the start's VPN (Tor: outside Tor), or one running already without it, is
        # refused now: not after a restart has stopped the start.
        check_running_vpn(instance_of(a, name), server_vpn(a, name, vpn))
    result = project_note(a, {"server": name, "start": entry["name"], "state": entry["state"], "server_started": False},
                          out)
    named = name in starts.mcp_names(data["options"])
    # A run of a version that did not record its servers (no "mcp_running"): its options are taken for it.
    if named and (not running or name in entry.get("mcp_running", [name])):
        result.update(attached="already", message=f"{shown} uses the MCP server {name} already")
        LOG.info("mcp", f"attach {name} to {entry['name']}: {result['attached']}")
        out(result["message"])
        return result
    if start_server and name in start_links(a):
        raise ValueError(f"MCP server {name} is linked to a service of {shown} (--mcp-service): it comes up with "
                         f"{shown}'s start, not on its own (mcp start --for)")
    if start_server:
        a.started_for = {"start": key, "run": entry.get("run")}
        # As the start starts it: behind its VPN where the server reaches the network (with Tor: Tor only); behind
        # its tunnel, borrowed, where the start lends it - only while it runs (else it comes up with its next start).
        if not running and lent_of(server_vpn(a, name, vpn))[0]:
            out(f"MCP server {name} borrows the tunnel of {shown}'s --vpn {a.vpn} (one key, one tunnel); it comes up "
                f"with {shown}'s next start")
        else:
            result["server_started"] = ensure_running(name, a, server_vpn(a, name, vpn)) == "started"
    if running and not restart and ask is not None:
        restart = ask(f"{shown} runs; {LIVE}. Restart it now with {name}? The agent continues its conversation.")
    if running and restart:
        # Its new start checked first (the server's image, folders, rules, room on the disks): one that would fail
        # leaves it running as it was - stopped first, a server that could not be added ended the session.
        sessions.check_restart(key, mcp=[name])
        why = f"to start it again with the MCP server {name}"
        out(f"{shown}: stopping it {why}")
        # (what it released for the run: kept with the session, offered again at the start below - as every restart
        # does it, resume --restart and agents swap too)
        starts.keep_module().remember_running(entry["name"])
        sessions.stop(key, by=f"sandbox-ai mcp attach {name} {entry['name']} --restart ({why})")
        try:
            with sessions.session_lock(key):
                sessions.resume_locked(key, mcp=[name], again=again)
        except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
            LOG.warning("mcp", f"attach {name} to {entry['name']}: stopped, and its new start failed", exc)
            raise sessions.restart_failed(key, why, exc) from None
        result.update(attached="restarted", state="running",
                      message=f"{shown} runs again with the MCP server {name}; the agent continues its conversation")
        LOG.info("mcp", f"attach {name} to {entry['name']}: {result['attached']}")
        out(result["message"])
        return result
    sessions.add_mcp(key, [name])
    if running:
        result.update(attached="after a restart",
                      message=f"{shown} reaches the MCP server {name} from its next start on, not now: {LIVE}. "
                              f"Restart it now (the agent continues its conversation): sandbox-ai mcp attach {name} "
                              f"{shown} --restart (or: sandbox-ai resume {shown} --restart), or attach it to the "
                              f"running sandbox: sandbox-ai mcp attach {name} {shown} --live")
    else:
        result.update(attached="next start", message=f"{shown} reaches the MCP server {name} from its next start on: "
                                                     f"sandbox-ai resume {shown}")
    LOG.info("mcp", f"attach {name} to {entry['name']}: {result['attached']}")
    out(result["message"])
    return result


# --- an MCP server for a running sandbox, while it runs (mcp attach|detach NAME START --live) ----------------------
#
# The host starts the server if it does not run (as the start would: ensure_running, with the start's own options,
# policy and security mode), opens the server's socket directory (O_PATH) and hands that descriptor to the run's
# supervisor over its control socket (op mcp-open): the supervisor opens a relay for it at /run/sandbox-mcp/NAME, as
# it does at a start for each --mcp server, with the run's broker (questions), taint and mcp-calls.jsonl, behind the
# same gateway (the server's own rules are in the server's relay, as at a start). No mount is made: the agent never
# reaches the server's directory. Then the run records it (run.json mcp_servers), the start keeps it (--mcp NAME, or
# --helper AGENT, for its later starts) and the agent's MCP configuration gets it where the agent reads one at run
# time (LIVE_AGENTS). `detach --live` closes the relay (the agent's connections to it end at once).

# What each agent makes of a server attached while it runs: where it is written for it, and what the human does.
LIVE_AGENTS = {
    "claude": {"config": "~/.claude.json (mcpServers, user scope)", "restart": "maybe",
               "attach": "Claude Code: the server is in the sandbox's ~/.claude.json (user scope). Open /mcp in Claude "
                         "and look for {name}; Claude Code reads its MCP servers when it starts, and whether a "
                         "running one takes up a server added since is not documented: if /mcp does not list it, "
                         "restart the agent: {restart}.",
               "detach": "Claude Code: its connection to {name} ends now and its calls fail; /mcp may still list it "
                         "until the agent restarts ({restart})."},
    "codex": {"config": None, "restart": "required",
              "attach": "Codex reads its MCP servers only when it starts (its -c mcp_servers options): restart the "
                        "agent to use {name}: {restart}. Until then the relay is open, but Codex does not know it.",
              "detach": "Codex: its connection to {name} ends now and its calls fail; it still names the server until "
                        "the agent restarts ({restart})."},
    "opencode": {"config": None, "restart": "required",
                 "attach": "OpenCode reads its MCP servers only when it starts (OPENCODE_CONFIG_CONTENT): restart the "
                           "agent to use {name}: {restart}. Until then the relay is open, but OpenCode does not know "
                           "it.",
                 "detach": "OpenCode: its connection to {name} ends now and its calls fail; it still names the server "
                           "until the agent restarts ({restart})."},
}
AGENT_TITLES = {"hermes": "Hermes", "dsh": "DeepSeek Harness", "qwen": "Qwen Code", "goose": "Goose",
                "openhands": "OpenHands", "nanobot": "nanobot", "letta": "Letta Code", "opencode2": "OpenCode 2",
                "pi": "Pi", "omp": "oh-my-pi", "vibe": "Mistral Vibe", "zcode": "ZCode"}


def live_agent(agent):
    """LIVE_AGENTS' entry of AGENT; for any other agent (each reads its MCP servers only when it starts) one that names
    it by its own name - they were all told they were Codex."""
    if agent in LIVE_AGENTS:
        return LIVE_AGENTS[agent]
    title = AGENT_TITLES.get(agent) or "The agent"
    return {"config": None, "restart": "required",
            "attach": f"{title} reads its MCP servers only when it starts: restart the agent to use {{name}}: "
                      f"{{restart}}. Until then the relay is open, but {title} does not know it.",
            "detach": f"{title}: its connection to {{name}} ends now and its calls fail; it still names the server "
                      "until the agent restarts ({restart})."}


LIVE_ARGS_FILE = "agent-live-mcp.args"  # the launcher's AGENT_LIVE_MCP_FILE, in the run's session folder
LIVE_ARGS_TARGET = f"/sandbox/session/{LIVE_ARGS_FILE}"  # the launcher's AGENT_LIVE_MCP_TARGET: what its script reads


def restart_in_place(record, agent):
    """Whether `sandbox-ai kits restart-agent` starts the agent of the run RECORD again inside its sandbox AND it then
    sees the servers attached live: its run can (a detached tmux session with the agent in it, its restart script in
    its session folder) and AGENT reads them there - Claude Code ~/.claude.json (agent_config), Codex the words its
    restart script takes (live_args; a script of an older sandbox-ai takes none). Any other agent has its MCP servers
    from its start only (OpenCode's OPENCODE_CONFIG_CONTENT, ...): only a new start (resume --restart) gives it one."""
    l = launcher()
    kits = record.get("kits_live")
    session = record.get("session_dir")
    if not (isinstance(kits, dict) and kits.get("restart")) or not isinstance(session, str):
        return False
    script = Path(session) / l.AGENT_RESTART_FILE
    try:
        text = script.read_text() if script.is_file() and not script.is_symlink() else ""
    except OSError:
        return False
    if not text:
        return False
    if agent == "claude":
        return bool(record.get("agent_home"))
    return agent in l.LIVE_MCP_ARG_AGENTS and LIVE_ARGS_TARGET in text


def restart_text(record, agent, start):
    """The restart that gives AGENT of START a server attached (or detached) live: inside its sandbox where it can
    (restart_in_place), else the new start that keeps its session - said as such, before anything is done."""
    if restart_in_place(record or {}, agent):
        return (f"sandbox-ai kits restart-agent {start} (inside its running sandbox: the sandbox, its network and "
                "MCP servers stay; the conversation continues)")
    title = "Claude Code" if agent == "claude" else "Codex" if agent == "codex" else "OpenCode" \
        if agent == "opencode" else AGENT_TITLES.get(agent) or "the agent"
    return (f"it cannot see it after a restart inside its sandbox ({title}: "
            + ("its MCP servers come with its start" if agent not in ("claude", *launcher().LIVE_MCP_ARG_AGENTS) else
               "its run cannot start it again there - started by an older sandbox-ai, as a task or without tmux")
            + f"), so: sandbox-ai resume {start} --restart (its sandbox is started again; its HOME and conversation "
              "are kept, the conversation continues)")


def write_live_args(session, words_of):
    """The session folder SESSION's LIVE_ARGS_FILE: the words of WORDS_OF ({server: [word]}), one per line, for the
    restart script; none: the file goes. Replaced in one step, never through a link (the sandbox reads the folder
    read-only; only the host writes it)."""
    path = Path(session) / LIVE_ARGS_FILE
    words = [word for name in sorted(words_of) for word in words_of[name]]
    if any(not isinstance(word, str) or re.search(r"[\n\r\0]", word) for word in words):
        raise ValueError("a word of the restart's command line has a line break: not written")
    if not words:
        with contextlib.suppress(FileNotFoundError):
            path.unlink()
        return
    temporary = path.with_name(f".{path.name}.{os.getpid()}")
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o644), "w") as stream:
        stream.write("".join(f"{word}\n" for word in words))
    os.replace(temporary, path)


def live_args(record, a, name, add=True):
    """Codex (the launcher's LIVE_MCP_ARG_AGENTS): the words that name the server NAME on its command line (as a start
    gives them: mcp_agent_args, its wait for one call included) added to (or taken out of) those its restart inside the
    sandbox takes (write_live_args); kept in the run's LIVE_STATE ("args"), whose end takes them out
    (forget_live_config). A description of what was done, or None (another agent, no session folder)."""
    l = launcher()
    agent = record.get("agent")
    session = record.get("session_dir")
    if agent not in l.LIVE_MCP_ARG_AGENTS or not isinstance(session, str):
        return None
    state = live_state(record)
    known = state.get("args") if isinstance(state.get("args"), dict) else {}
    words_of = {key: value for key, value in known.items() if key != name and isinstance(value, list)}
    if add:
        one = SimpleNamespace(agent=agent, mcp=[name], project_document=getattr(a, "project_document", None),
                              helper_definitions=getattr(a, "helper_definitions", None))
        words_of[name] = list(l.mcp_agent_args(one))
    elif name not in known:
        return None
    write_live_args(session, words_of)
    write_private(Path(record["directory"]) / LIVE_STATE, {**state, "args": words_of})
    return f"the command line of its restart inside the sandbox ({LIVE_ARGS_FILE})"


LIVE_STATE = "mcp-live.json"  # in the run's directory: what attach --live wrote into the agent's configuration
_net = None


def net_module():
    global _net
    if _net is None:
        spec = importlib.util.spec_from_file_location("net_for_mcp", HERE / "net.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _net is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _net = loaded
    return _net


class NotLive(ValueError):
    """live_target's refusal: REASON ("server", "paused", "not-running", "no-kept-start", "no-run", "too-old",
    "remote") and STATE (the start's, as sandbox-ai list says it) - what callers that add something else than an MCP
    server (sandbox-ai agents, team from-session) say in their own words."""

    def __init__(self, text, reason, state=None):
        super().__init__(text)
        self.reason, self.state = reason, state


def live_target(start):
    """(entry, record, data): the running agent start START (sandbox-ai list), its run (run.json, with "directory")
    and its kept start (session.json); NotLive (a ValueError) when it cannot take a server while it runs."""
    printable = shown_text
    starts = starts_module()
    entry = starts.find(start)
    shown = printable(entry["name"])
    state = entry.get("state")
    if entry["kind"] == "mcp":
        raise NotLive(f"{shown} is an MCP server's sandbox: a server is attached to an agent's start", "server", state)
    if entry["state"] == "paused":
        raise NotLive(f"{shown} is paused: resume it first (sandbox-ai resume {shown}), then attach", "paused", state)
    if entry["state"] != "running":
        raise NotLive(f"{shown} does not run ({entry['state']}): --live is for a running sandbox; without it the "
                      "server is attached for its next start", "not-running", state)
    if not entry.get("directory"):
        raise NotLive(f"{shown} is a run without a kept start, which keeps nothing to check the server against; "
                      f"end it (sandbox-ai stop {shown}) and start anew with --mcp NAME", "no-kept-start", state)
    record = net_module().running().get(entry.get("run") or "")
    if record is None:
        raise NotLive(f"{shown}: its run is not found (has it ended?)", "no-run", state)
    if not record.get("mcp_live") or record.get("kind") != "agent":
        raise NotLive(f"{shown} was started by a version of sandbox-ai that cannot take an MCP server while it "
                      f"runs: restart it with the server (sandbox-ai mcp attach NAME {shown} --restart)", "too-old",
                      state)
    if record.get("podman_url"):
        raise NotLive(f"{shown} runs on another machine (--podman-url): an MCP server's socket on this host does "
                      f"not reach it while it runs; restart it with the server (--restart)", "remote", state)
    return entry, record, starts.module("sessions").load(entry["id"])


def live_arguments(data, record, name=None, helper=None, extra=(), ssh_key=None):
    """(a, server name): the start's arguments with --mcp NAME (or --helper AGENT, with EXTRA: in a run with --llm
    its --llm-for and --yes; or --ssh-key KEY: the server of that SSH key), checked as its start checks them
    (start_arguments: the administrator's policy, the security mode, the project file), and against the security mode
    the run has (run.json) if that is another one now. EXTRA for a server: its --mcp-mount NAME:TARGET=HOST words
    (`mcp attach --live --mount`)."""
    l = launcher()
    if ssh_key:
        a = start_arguments(data, ["--ssh-key", ssh_key], run=record)
        l.add_helpers(a)
        name = a.ssh_key_servers.get(ssh_key) or ssh_keys_module().server_name(ssh_key)
        return a, name
    a = start_arguments(data, ["--helper", helper, *extra] if helper else ["--mcp", name, *extra], run=record)
    if helper and record.get("vpn_profile") and not getattr(a, "vpn", None):
        a.vpn = record["vpn_profile"]  # (what the helper's question says: the run's VPN, its --llm server's too)
    if helper:
        # The helper's name hashes the main workspace as the start resolved it: the same server as its start's.
        a.workspaces = [record.get("workspace") or a.workspaces[0], *a.workspaces[1:]]
        l.add_helpers(a)
        name = l.helper_name(helper, a.workspaces[0])
    if name in start_links(a):
        # Its link is to a service of one run, made when that run starts (its instance goes with it): not live.
        raise ValueError(f"MCP server {name} is linked to a service of the start (--mcp-service): it comes up with "
                         "the start - restart it with the server (sandbox-ai mcp attach NAME START --restart)")
    mode = (record.get("mode") or {}).get("name") if isinstance(record.get("mode"), dict) else None
    if mode in l.MODES.NAMES and mode != a.mode:
        found = l.MODES.widening(l.launcher_namespace(), a, mode)
        if found:
            raise ValueError(f"{found[0][0]} widens the security mode {mode} of this run: {found[0][1]}")
    return a, name


@contextlib.contextmanager
def run_lock(record):
    fd = os.open(Path(record["directory"]) / "mcp.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def record_server(record, name, add=True, instance=None, helper=None, where=None, ssh_key=None):
    """NAME in (or out of) run.json's mcp_servers: sandbox-ai list, mcp list and the front ends show whom it serves;
    INSTANCE, where it is not NAME (the start's own limits), in its mcp_instances (the kill switch finds its sandbox).
    A server attached while it runs is in its mcp_added too ({"name", "helper": AGENT or None}): what `sandbox-ai keep`
    offers for the project file (--mcp NAME, --helper AGENT); the start's own servers are not."""
    path = Path(record["directory"]) / "run.json"
    current = starts_module().read_json(path) or {}
    before = [n for n in current.get("mcp_servers") or [] if isinstance(n, str)]
    servers = [n for n in before if n != name]
    added = [e for e in current.get("mcp_added") or [] if isinstance(e, dict) and isinstance(e.get("name"), str)
             and e["name"] != name]
    if add and name not in before:
        added.append({"name": name, "helper": helper if isinstance(helper, str) else None,
                      # where a helper's model runs (agents list): "local: NAME:MODEL" or "its provider: HOSTS"
                      **({"where": where} if isinstance(where, str) else {}),
                      # the SSH key whose server it is (ssh-keys attach): `sandbox-ai keep` offers --ssh-key KEY
                      **({"ssh_key": ssh_key} if isinstance(ssh_key, str) else {})})
    elif add:  # attached already (at its start, or live before): as it was recorded
        added = [e for e in current.get("mcp_added") or [] if isinstance(e, dict) and isinstance(e.get("name"), str)]
    instances_ = {key: value for key, value in (current.get("mcp_instances") or {}).items()
                  if isinstance(key, str) and isinstance(value, str) and key != name} \
        if isinstance(current.get("mcp_instances"), dict) else {}
    if add and instance and instance != name:
        instances_[name] = instance
    starts_module().rewrite_json(path, {"mcp_servers": servers + ([name] if add else []),
                                        **({"mcp_added": added} if added or "mcp_added" in current else {}),
                                        **({"mcp_instances": instances_} if instances_ or "mcp_instances" in current
                                           else {})})


def live_state(record):
    try:
        data = json.loads((Path(record["directory"]) / LIVE_STATE).read_text())
    except (OSError, ValueError, RecursionError):
        return {"claude": [], "created": False}
    return data if isinstance(data, dict) else {"claude": [], "created": False}


CLAUDE_LOCK_STALE = 10.0  # seconds: proper-lockfile's default; Claude refreshes its lock's mtime meanwhile
CLAUDE_LOCK_WAIT = 15.0  # seconds to wait for Claude to give the lock back


@contextlib.contextmanager
def claude_config_lock(home, wait=CLAUDE_LOCK_WAIT, stale=CLAUDE_LOCK_STALE, clock=time.monotonic, sleep=time.sleep):
    """Hold Claude Code's lock on HOME/.claude.json as Claude takes it (proper-lockfile: the directory
    .claude.json.lock made with mkdir, its mtime refreshed while held, stale once older than STALE seconds, then
    taken over). ValueError when it is not given back within WAIT seconds (the agent may hold it: the file is left
    as it is). Made and removed through HOME's descriptor, never through a link the agent put there."""
    base = os.open(home, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    name = ".claude.json.lock"
    deadline = clock() + wait
    try:
        while True:
            try:
                os.mkdir(name, 0o700, dir_fd=base)
                break
            except FileExistsError:
                try:
                    info = os.stat(name, dir_fd=base, follow_symlinks=False)
                    if stat.S_ISDIR(info.st_mode) and time.time() - info.st_mtime > stale:
                        os.rmdir(name, dir_fd=base)  # stale: its holder is gone (as proper-lockfile takes it over)
                        continue
                except FileNotFoundError:
                    continue
                except OSError:
                    pass
            if clock() >= deadline:
                raise ValueError("Claude Code holds ~/.claude.json's lock (~/.claude.json.lock) for longer than "
                                 f"{int(wait)} s; left as it is")
            sleep(0.1)
        try:
            yield
        finally:
            with contextlib.suppress(OSError):
                os.rmdir(name, dir_fd=base)
    finally:
        os.close(base)


def forget_live_entries(home):
    """At a start: take out of HOME's ~/.claude.json the MCP servers an attach --live of an earlier run wrote there
    (a bridge to the run's relay, exactly as agent_config writes it) and a launcher killed on the way left behind; a
    start names its servers with --mcp-config. The names taken out ([] when nothing was)."""
    l = launcher()
    path = Path(home) / ".claude.json"
    if not path.is_file() or path.is_symlink():
        return []
    removed = []

    def apply(document):
        servers = document.get("mcpServers")
        if not isinstance(servers, dict):
            return False
        for name, value in list(servers.items()):
            if isinstance(name, str) and re.fullmatch(l.MCP_NAME, name) and value == {
                    "type": "stdio", "command": "python3", "args": l.mcp_bridge_args(name), "env": {}}:
                del servers[name]
                removed.append(name)
        return bool(removed)
    try:
        with claude_config_lock(Path(home), wait=2.0):
            l.update_json_defaults(Path(home), ".claude.json", apply, l.CLAUDE_STATE_LIMIT, keep_mode=True)
    except (OSError, ValueError) as exc:
        LOG.warning("mcp", f"the live MCP servers were not taken out of {Path(home) / '.claude.json'}", exc)
    return removed


def bridge_module_mounted(record):
    """Whether the run RECORD's sandbox has /sandbox/mcp_bridge.py (run.json "mcp_bridge_module", written by the
    launchers that mount it, 0.2.68 on); an older run's bridges through its /sandbox/runtime.py, which every sandbox
    has."""
    return isinstance(record, dict) and record.get("mcp_bridge_module") is True


def agent_config(record, name, add=True):
    """Claude: mcpServers[NAME] (the bridge to the run's relay, as --mcp-config names it at a start) added to, or
    taken out of, the sandbox HOME's ~/.claude.json (user scope); a server of that name of its own stays as it is.
    What was written is kept in the run's directory (LIVE_STATE), so that the end of the run takes it out again
    (forget_live_config). Codex and OpenCode read none at run time: None. Returns a short description of what was
    done, or None."""
    l = launcher()
    if record.get("agent") != "claude" or not record.get("agent_home"):
        return None
    home = Path(record["agent_home"])
    wanted = {"type": "stdio", "command": "python3", "args": l.mcp_bridge_args(name), "env": {}}
    # (a run an older sandbox-ai started wrote its entry with the bridge in /sandbox/runtime.py: the same server)
    older = {**wanted, "args": ["-I", "/sandbox/runtime.py", *wanted["args"][2:]]} if wanted["args"][1:2] == [
        l.MCP_BRIDGE_PATH] else wanted
    state = live_state(record)
    created = []

    def apply(document):
        servers = document.get("mcpServers")
        if add:
            if servers is None:
                servers = document["mcpServers"] = {}
                created.append(True)
            if not isinstance(servers, dict):
                raise ValueError("~/.claude.json in the sandbox: mcpServers is no object; left as it is")
            if servers.get(name) in (wanted, older):
                return False
            if name in servers:
                raise ValueError(f"~/.claude.json in the sandbox names an MCP server {name} of its own; left as it is")
            # (a sandbox an older sandbox-ai started has no /sandbox/mcp_bridge.py mounted: its runtime.py bridges)
            servers[name] = wanted if bridge_module_mounted(record) else older
            return True
        if not isinstance(servers, dict) or servers.get(name) not in (wanted, older):
            return False
        del servers[name]
        if not servers and state.get("created"):
            del document["mcpServers"]
        return True
    if not add and not (home / ".claude.json").exists():
        return None
    # Claude Code saves ~/.claude.json under a lock of its own (proper-lockfile: the folder ~/.claude.json.lock):
    # taken here too, so that neither overwrites what the other just wrote; read, changed and replaced (atomically,
    # its mode kept) within it. A Claude that writes without the lock (older versions) can still lose a change
    # made in the moment between the read and the replace.
    with claude_config_lock(home):
        problem = l.update_json_defaults(home, ".claude.json", apply, l.CLAUDE_STATE_LIMIT, keep_mode=True)
    if problem:
        raise ValueError(f"~/.claude.json in the sandbox was left as it is ({problem})")
    names = [n for n in state.get("claude", []) if n != name] + ([name] if add else [])
    state = {**state, "claude": names, "created": bool(state.get("created") or created) and (add or bool(names))}
    write_private(Path(record["directory"]) / LIVE_STATE, state)
    return "~/.claude.json (mcpServers)"


def forget_live_config(directory):
    """At the end of a run (the launcher's cleanup): take out of the agent's configuration what attach --live put
    there (the next start names the servers it keeps with --mcp-config, as always); never raises."""
    with contextlib.suppress(Exception):
        record = {**json.loads((Path(directory) / "run.json").read_text()), "directory": str(directory)}
        for name in live_state(record).get("claude", []):
            with contextlib.suppress(Exception):
                agent_config(record, name, add=False)
        if isinstance(record.get("session_dir"), str):  # Codex's words for its restart (live_args)
            with contextlib.suppress(Exception):
                write_live_args(record["session_dir"], {})


def keep_server(key, name=None, helper=None, add=True, choice=None, ssh_key=None):
    """--mcp NAME (or --helper AGENT, with CHOICE: its --llm-for AGENT=MODEL|provider in a run with --llm; or --ssh-key
    KEY) into (or out of) the saved options of the start KEY; True if they changed."""
    sessions = starts_module().module("sessions")
    with sessions.session_lock(key):
        data = sessions.load(key)
        options = list(data["options"])
        option, value = ("--ssh-key", ssh_key) if ssh_key else ("--helper", helper) if helper else ("--mcp", name)
        short = launcher().SHORT_OPTIONS.get(option)
        given = [i for i, token in enumerate(options) if token in (option, short) and i + 1 < len(options)
                 and options[i + 1] == value]
        given += [i for i, token in enumerate(options) if token == f"{option}={value}"]
        if add and given:
            return False
        if add:
            data["options"] = sessions.added_options(data, mcp=[name]) if not (helper or ssh_key) else [
                *options, option, value, *(["--llm-for", choice] if choice else [])]
        else:
            if not given:
                return False
            for index in sorted(given, reverse=True):
                del options[index:index + (1 if "=" in options[index] else 2)]
            data["options"] = options
        sessions.save(key, data)
    return True


def socket_dir_handle(record, directory, identity):
    """The descriptor handed to the supervisor of the running sandbox RECORD for the server's socket DIRECTORY (still
    IDENTITY: device, inode): a detached read-only clone of that folder alone (workspaces.detached_copy), through
    which nothing else of the host is reached. ValueError when it cannot be made."""
    spec = importlib.util.spec_from_file_location("sandbox_workspaces_for_mcp", HERE / "workspaces.py")
    workspaces = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(workspaces)
    try:
        return workspaces.detached_copy(record, directory, identity)
    except (OSError, ValueError) as exc:
        raise ValueError(f"the server's socket folder could not be handed over on its own ({exc}): restart the start "
                         "with the server instead (sandbox-ai mcp attach NAME START --restart)") from None


def unknown_server(a, name, servers):
    """The refusal of `mcp attach NAME` for a server that is not defined, with what adds it (the launcher's
    mcp_fixes: from its signed catalog, or built here unsigned - as a start offers it, judged by the start A's
    security mode): offered by the command on a terminal (attach_offered)."""
    error = ValueError(f"Unknown MCP server: {name}; defined: {', '.join(sorted(servers))}")
    try:
        l = launcher()
        error.fixes = l.mcp_fixes(a, l.load_mcp_module(), [name])
        error.mode = getattr(a, "mode", None)
    except Exception as exc:  # noqa: BLE001 - only for the offer: the refusal stands as it is without it
        LOG.debug("mcp", f"what adds {name} was not found", exc)
    return error


def attach_offered(attach_once, about):
    """ATTACH_ONCE() - `mcp attach`'s work - and, when it is refused because the server is not defined (its fixes:
    unknown_server), what adds it offered on this terminal (launcher.offer_fixes) and the attach tried again once."""
    try:
        return attach_once()
    except ValueError as exc:
        if not getattr(exc, "fixes", None):
            raise
        launcher().offer_fixes(exc, mode=getattr(exc, "mode", None), about=about, again="attach it again")
        print("sandbox-ai mcp: what the attach lacked is there now: it goes on", file=sys.stderr)
        return attach_once()


def intro_refreshed(record, out=print):
    """The agent's intro (/sandbox/session/INTRO.md) of the running sandbox RECORD written again from what it has now
    (intro.py: its MCP servers are run.json's); never raises."""
    with contextlib.suppress(Exception):
        spec = importlib.util.spec_from_file_location("sandbox_intro_for_mcp", HERE / "intro.py")
        intro = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(intro)
        return intro.refreshed(record, out)
    return False


def stop_unreached(instance, name, record):
    """INSTANCE of server NAME stopped when no running start but the run RECORD's reaches it (an attach started it, and
    the run did not take it); True when it was stopped. Any other start that reaches it keeps it running."""
    for run, other in serving_runs(name).items():
        if run == record.get("run"):
            continue
        chosen = other.get("mcp_instances") if isinstance(other.get("mcp_instances"), dict) else {}
        if chosen.get(name, name) == instance:
            return False
    if status(instance) != "running":
        return False
    with server_lock(instance):
        stop_locked(instance, quiet=True)
    LOG.info("mcp", f"{instance}: stopped again - the attach of it to {record.get('run')} did not complete")
    return True


def attach_live(name, start, helper=None, out=print, extra=(), ssh_key=None):
    """`sandbox-ai mcp attach NAME START --live` (HELPER: --helper AGENT instead of NAME): the server into the
    running sandbox of START now, without a restart. {"server", "start", "run", "state", "attached": "live" |
    "already", "server_started", "kept", "agent", "agent_config", "agent_restart", "restart_in_place" (whether `kits
    restart-agent` gives the agent the server inside its running sandbox: restart_in_place), "relay", "message"}."""
    printable = shown_text
    entry, record, data = live_target(start)
    a, name = live_arguments(data, record, name, helper, extra, ssh_key)
    servers = {**definitions(a.project_document), **(getattr(a, "helper_definitions", None) or {})}
    if name not in servers:
        raise unknown_server(a, name, servers)
    shown = printable(entry["name"])
    net = net_module()
    listed = net.ask(record["directory"], {"op": "mcp-list"})
    if not listed.get("live"):
        raise ValueError(f"{shown} made no place for MCP servers attached while it runs (started by an older version): "
                         f"restart it with the server (sandbox-ai mcp attach {name} {shown} --restart)")
    agent = record.get("agent") if isinstance(record.get("agent"), str) else "codex"
    result = {"server": name, "start": entry["name"], "run": record.get("run"), "state": "running",
              "server_started": False, "agent": agent, "agent_config": None,
              "agent_restart": live_agent(agent)["restart"], "relay": f"{launcher().MCP_AGENT_DIR}/{name}/server.sock"}
    a.started_for = {"start": entry.get("id") if entry.get("directory") else None, "run": record.get("run")}
    if record.get("vpn_profile"):
        # The VPN the run has (its --llm server's, say), whatever its kept options say now; the run that lends its
        # tunnel (vpn.lends) to the servers it reaches.
        a.vpn, a.vpn_profile = record["vpn_profile"], None
        if isinstance(record.get("run"), str):
            a.run_id = record["run"]
    # Its own checks, as at a start; behind the run's VPN where it reaches the network (with Tor: Tor only). A server
    # that runs already without it is refused (ensure_running).
    result["server_started"] = ensure_running(name, a, server_vpn(a, name)) == "started"
    mount_exchange_live(record, a, name, out)  # its exchange folder (made by its start) on /mcp/NAME of the running sandbox
    try:
        with run_lock(record):
            # Read under the run's lock: another attach or detach may have changed it since the look above.
            listed = net.ask(record["directory"], {"op": "mcp-list"})
            if name in listed.get("servers", []):
                result["attached"] = "already"
            else:
                instance = instance_of(a, name)  # the one this start reaches: its own limits (--mcp-limits), if any
                directory = launcher().mcp_socket_dir(instance)
                fd = os.open(directory, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
                tree = None
                try:
                    info = os.fstat(fd)
                    if info.st_uid != os.getuid():
                        raise ValueError(f"{directory} is not yours: not handed to the sandbox")
                    # Never the host directory itself: '..' from its descriptor would reach the host's file system. A
                    # detached clone of the folder alone (socket_dir_handle) is all the supervisor gets.
                    tree = socket_dir_handle(record, directory, (info.st_dev, info.st_ino))
                    answer = net.ask(record["directory"], {"op": "mcp-open", "name": name,
                                                           "relay": launcher().mcp_relay_config(a, name)}, fds=[tree])
                finally:
                    os.close(fd)
                    if tree is not None:
                        os.close(tree)
                result["attached"] = "live" if answer.get("opened") else "already"
            record_server(record, name, instance=instance_of(a, name), helper=helper,
                          where=launcher().agents_live_where(a, helper) if helper else None, ssh_key=ssh_key)
            try:
                # Relayed already: a server of the start is on the agent's command line, one attached live was written
                # then; never twice.
                if result["attached"] == "live":
                    result["agent_config"] = agent_config(record, name) or live_args(record, a, name)
            except (OSError, ValueError) as exc:
                out(f"  the agent's configuration was not changed: {printable(str(exc))}")
    except BaseException:
        # What this attach started and the run did not take (its supervisor refused it, the handover failed) serves
        # nobody: stopped again, as `mcp change` stops the instance it started for a switch that was refused.
        if result["server_started"] and "attached" not in result:
            with contextlib.suppress(Exception):
                stop_unreached(instance_of(a, name), name, record)
        raise
    # The run's kill switch (sandbox-ai net cut) holds for the server it reaches now as well.
    runs = net.running()
    for run, error in net.propagate_cut(runs.get(record.get("run"), record), runs):
        out(f"  {printable(run)}: " + (f"the kill switch of {shown} could not be set there: {printable(error)}"
                                       if error else f"cut as {shown} is (sandbox-ai net cut)"))
    try:
        keep_server(entry["id"], name, helper, choice=next((value for value in extra if str(value).startswith(
            f"{helper}=")), None) if helper else None, ssh_key=ssh_key)  # False: named there already
        result["kept"] = True
    except (OSError, ValueError) as exc:
        result["kept"] = False
        out(f"  not kept for the next start: {printable(str(exc))}")
    # How the agent sees it: inside its sandbox where it can, else the new start that keeps its session - said before
    # anything is restarted (reported live: Codex given a server while it ran, `resume --restart` ended its sandbox).
    result["restart_in_place"] = restart_in_place(record, agent)
    how = live_agent(agent)["attach"].format(name=name, start=shown, restart=restart_text(record, agent, shown))
    result["message"] = (f"{shown} reaches the MCP server {name} now"
                         f"{' (it was attached already)' if result['attached'] == 'already' else ''}"
                         f"{', kept for its later starts' if result['kept'] else ''}. {how}")
    LOG.info("mcp", f"attach {helper and 'the helper ' + helper or name} to {entry['name']} --live: "
                    f"{result['attached']}" + ("" if result["kept"] else "; not kept for its later starts"))
    out(result["message"])
    project_note(a, result, out)
    intro_refreshed(record, out)  # /sandbox/session/INTRO.md names it (a run with an intro)
    return result


def detach(name, start, helper=None, live=False, out=print):
    """`sandbox-ai mcp detach NAME START [--live]`: the server out of the start's options (its later starts); with
    LIVE (a running start) its relay in the sandbox closed now. The server's own sandbox keeps running (other starts
    may use it; sandbox-ai mcp stop NAME ends it). {"server", "start", "run", "state", "detached": "live" |
    "next start" | "not attached", "relay_closed", "removed_from_options" (out of the start's options now), "agent",
    "agent_config", "agent_restart" (as attach_live says it: whether the agent must restart to drop the server from
    its list; None without --live), "message"}."""
    printable = shown_text
    starts = starts_module()
    if live:
        entry, record, data = live_target(start)
    else:
        entry = starts.find(start)
        record, data = None, None
        if entry["kind"] == "mcp":
            raise ValueError(f"{printable(entry['name'])} is an MCP server's sandbox: a server is attached to an "
                             "agent's start")
        if not entry.get("directory"):
            raise ValueError(f"{printable(entry['name'])} is a run without a kept start: it keeps no options to "
                             "take the server out of; --live closes its relay while it runs")
    shown = printable(entry["name"])
    if helper:
        workspace = (record or {}).get("workspace") or entry.get("workspace")
        if not workspace:
            raise ValueError(f"{shown}: its main workspace is not known, so its helper's name is not either")
        name = launcher().helper_name(helper, workspace)
    if not re.fullmatch(launcher().MCP_NAME, name or ""):
        raise ValueError(f"Invalid MCP server name: {name!r}")
    agent = (record or {}).get("agent") if (record or {}).get("agent") in LIVE_AGENTS else entry.get("agent")
    result = {"server": name, "start": entry["name"], "run": (record or {}).get("run") or entry.get("run"),
              "state": entry["state"], "relay_closed": False, "agent": agent, "agent_config": None,
              "agent_restart": live_agent(agent)["restart"] if live else None}
    if live:
        with run_lock(record):
            answer = net_module().ask(record["directory"], {"op": "mcp-close", "name": name})
            result["relay_closed"] = bool(answer.get("closed"))
            record_server(record, name, add=False)
            try:
                result["agent_config"] = agent_config(record, name, add=False) or live_args(record, None, name,
                                                                                            add=False)
            except (OSError, ValueError) as exc:
                out(f"  the agent's configuration was not changed: {printable(str(exc))}")
    try:
        result["removed_from_options"] = keep_server(entry["id"], name, helper, add=False)
    except (OSError, ValueError) as exc:
        result["removed_from_options"] = False
        out(f"  still in its options: {printable(str(exc))}")
    removed = result["removed_from_options"]
    later = ", and its later starts go without it" if removed else ""
    if result["relay_closed"]:
        result["detached"] = "live"
        result["restart_in_place"] = restart_in_place(record, agent)
        how = live_agent(agent)["detach"].format(name=name, start=shown, restart=restart_text(record, agent, shown))
        result["message"] = f"{shown} no longer reaches the MCP server {name}: its relay is closed{later}. {how}"
    elif removed:
        result["detached"] = "next start"
        result["message"] = (f"{shown} goes without the MCP server {name} from its next start on" +
                             (f"; it still reaches it now (sandbox-ai mcp detach "
                              f"{f'--helper {helper} {shown}' if helper else f'{name} {shown}'} --live closes it now)"
                              if entry["state"] in ("running", "paused") and not live else ""))
    else:
        result["detached"] = "not attached"
        result["message"] = f"{shown} does not use the MCP server {name}"
    result["message"] += ". The server's own sandbox keeps running (sandbox-ai mcp stop NAME ends it)" \
        if result["detached"] != "not attached" else ""
    LOG.info("mcp", f"detach {helper and 'the helper ' + helper or name} from {entry['name']}"
                    f"{' --live' if live else ''}: {result['detached']}")
    out(result["message"])
    if live and record:
        intro_refreshed(record, out)
    return result


class LauncherVersion(argparse._VersionAction):
    """-V/--version: sandbox-ai's version, from the launcher, which is loaded only when it is asked for (a listing
    loads none)."""

    @property
    def version(self):
        return f"sandbox-ai {launcher().__version__}"

    @version.setter
    def version(self, value):
        pass


def server_list(served=None):
    """`mcp list --json`: [{"name", "status" (running: one of its instances runs), "command", "serves", "limits" (its
    defaults, for every start; None for a helper), "instances": [{"instance", "status", "limits", "started_for",
    "leftover" (why no start uses it any more, else None)}] (the running ones: NAME, and NAME.HASH of starts with limits
    of their own), "kind" (image, rootfs, command, helper),
    "own" (in your mcp.json: `mcp set` changes it), "definition", "builtin_defaults" (what an empty limit of `mcp set`
    gives), "last_problem" ({time, what, why, fix}: what ended or failed its processes last; None), "below_recommended"
    ({key: value} of the limits below what its catalog entry recommends: `mcp set NAME --recommended`), "newer"
    (newer_pin: the newer image its catalog pins, `mcp update NAME`; None), "catalog", "catalog_source", "signed"}]."""
    served = {} if served is None else served
    found = []
    registry = []  # (the runs that live, read once and only when a server runs)

    def leftover(instance):
        try:
            if not registry:
                registry.append(live_registry())
            return unused_reason(instance, registry[0])
        except Exception:  # noqa: BLE001 - a listing is never refused for it
            return None
    try:
        own = set(read_config()[1])
    except (OSError, ValueError):
        own = set()
    for name, d in sorted(definitions().items()):
        defaults = default_limits(d)
        running = []
        older = older_instances(name, d) if "image" in d or "rootfs" in d else []
        for instance in instances(name):
            state = load_state(instance)
            limits = state.get("limits") if isinstance(state.get("limits"), dict) else \
                defaults if instance == name else None
            running.append({"instance": instance, "status": "running", "limits": limits,
                            "started_for": state.get("started_for"), "last_problem": last_problem(instance),
                            # Why nothing uses it any more (started for a start that has ended), else None.
                            "leftover": leftover(instance),
                            # It runs an older image (or rootfs) than its definition names: mcp restart NAME.
                            "older": any(item["instance"] == instance for item in older),
                            "runs": state.get("image") or state.get("rootfs"),
                            # The VPN it really runs behind (its start's: own, the start's, mcp start --vpn), and since.
                            "vpn": state.get("vpn"), "started": state.get("started"),
                            # The folders an instance of a start's own mounts (--mcp-mount).
                            **({"mounts": state["mounts"]} if isinstance(state.get("mounts"), list)
                               and state["mounts"] and instance != name else {}),
                            # The service of one run it is linked to (--mcp-service): that run's alone.
                            **({"linked": {key: state["service_link"].get(key) for key in ("service", "port", "run")}}
                               if isinstance(state.get("service_link"), dict) else {})})
        # What ended or failed its processes last (mcp.py's watch), of any of its instances, running or not.
        problems = [p for p in (last_problem(i) for i in instances(name, include_stopped=True)) if p]
        problem = max(problems, key=lambda p: str(p.get("time") or "")) if problems else None
        found.append({"name": name, "status": "running" if running else "stopped",
                      "command": (burp_module().label(d) if "burp" in d else
                                  endpoints_module().label(d) if "endpoint_entry" in d else
                                  d["image"] if "image" in d else f"rootfs {d['rootfs']['sha256'][:12]}" if "rootfs" in d
                                  else " ".join(d["command"])) + (f"  (vpn {d['vpn']})" if d.get("vpn") else ""),
                      "serves": served.get(name, []), "limits": defaults, "instances": running,
                      "kind": "image" if "image" in d else "rootfs" if "rootfs" in d else
                      "helper" if "helper" in d else "command", "own": name in own,
                      "definition": {key: value for key, value in d.items() if key != "rootfs"},
                      # Its folders as people read them ("the start's workspace", "its own folder PATH"): folders_of.
                      "folders": folders_of(name, d) if "image" in d or "rootfs" in d else [],
                      "folder_warnings": folder_warnings(name, d) if "image" in d or "rootfs" in d else [],
                      # Its variables, each with where its value comes from (variables_of; a secret's value never).
                      "variables": variables_of(d) if "image" in d or "rootfs" in d else [],
                      "builtin_defaults": default_limits({"image": ""} if "image" in d or "rootfs" in d
                                                         else {"command": []}) if "helper" not in d else None,
                      "last_problem": problem,
                      "below_recommended": below_recommended(d) if "image" in d or "rootfs" in d else {},
                      # The newer image (or rootfs) its catalog pins, as that catalog was last read here: mcp update.
                      "newer": newer_pin(d) if name in own and ("image" in d or "rootfs" in d) else None,
                      # Its running instances that run an older image than it names (updated since): mcp restart.
                      "older": older,
                      # Where it reaches (an image server: network_label; a command server: its sandbox's own
                      # rules), and what to say of it (egress_note).
                      "network": network_label(d) if "image" in d or "rootfs" in d else None,
                      "egress_note": egress_note(name, d, cached_entry(d)) if "image" in d or "rootfs" in d
                      else None,
                      # What its network rules refused last (the newest 5; mcp show: 20) and what was released while
                      # it runs (sandbox-ai mcp allow): the app's Properties show them.
                      "refused": refused_records(name, 5) if "image" in d or "rootfs" in d else [],
                      # (reached at its endpoint: no container, no network of its own - nothing to release)
                      "endpoint": bool(d.get("endpoint")),
                      "released": {i: released_of(i) for i in instances(name) if released_of(i)}
                      if "image" in d or "rootfs" in d else {},
                      **origin(name, d)})
    return found


def show(name, as_json=False, out=print):
    """`mcp show NAME`: server NAME as `mcp list --json` has it (server_list), its folders as people read them - the
    start's workspace, its own folder and where that is - its network, limits and variables. ValueError for a name
    defined nowhere."""
    found = next((entry for entry in server_list() if entry["name"] == name), None)
    if found is None:
        raise ValueError(f"no MCP server {name}; sandbox-ai mcp list shows them")
    if found["kind"] in ("image", "rootfs"):
        found["refused"] = refused_records(name, 20)
    if as_json:
        out(json.dumps(found, indent=2))
        return 0
    printable = shown_text
    lines = [f"{name}: {found['command']} ({found['kind']}, {found['status']})"]
    if found.get("network"):
        lines.append(f"  network: {found['network']}")
    lines.append(f"  limits: {limits_text(found['limits'])}")
    if found["folders"]:
        lines.append("  folders (in its container: on this machine):")
        lines += [f"    {folder['target']}: {folder['shown']}" for folder in found["folders"]]
        if any(folder["default"] == "workspace" for folder in found["folders"]):
            lines.append("    (the start's workspace: the first workspace of the start that uses it, bound at each "
                         "start in an instance of that workspace's own)")
    elif found["kind"] in ("image", "rootfs"):
        lines.append("  folders: none")
    lines += [f"  warning: {text}" for text in found.get("folder_warnings") or []]
    if found.get("variables"):
        lines.append("  variables: " + ", ".join(str(v.get("name")) for v in found["variables"] if isinstance(v, dict)))
    if found.get("newer"):
        lines.append("  " + newer_text(name, found["newer"]))
    if found.get("older"):
        lines.append("  " + older_text(name, found["older"]))
    lines += [f"  instance {i['instance']}: " + ", ".join(f"{m.get('target')}={m.get('host')}:{m.get('mode')}"
                                                         for m in i.get("mounts") or [] if isinstance(m, dict))
              for i in found["instances"] if i["instance"] != name and i.get("mounts")]
    for instance, released in (found.get("released") or {}).items():
        lines.append(f"  released while {instance} runs: " + ", ".join(v for values in released.values() for v in values))
    if found.get("refused"):
        lines.append(f"  refused connections (newest {len(found['refused'])}; its log: "
                     f"{state_dir(name) / egress_module().REFUSED_LOG}):")
        for record in found["refused"]:
            lines.append(f"    {record.get('time')} {record.get('address')}:{record.get('port')}/"
                         f"{record.get('protocol')}: {record.get('why')}"
                         + (f" - {record['release']}" if record.get("release") else ""))
    lines.append(f"  log: {state_dir(name) / 'supervisor.log'}")
    lines += problem_lines(found.get("last_problem"))
    for line in lines:
        out(printable(line))
    return 0


# --- what a server said and what went wrong, in one place (sandbox-ai mcp logs NAME) --------------------------------
#
# The user, 2026-11-29: "wir haben IMMER WIEDER probleme mit unserer mcp servern, aber weder in den mcp logs noch in
# anderen sieht man was das problem ist" (radare2 could open no file, and no log said why). Each instance's state
# directory has it, in three files: supervisor.log (the server's own error output, each line marked mcp-server:, its
# sandbox's starts, refusals and ends), mcp-calls.jsonl (each call, each failed one with its error text "why", each
# end of the server by itself "server-exited") and egress-refused.jsonl (what its rules refused); its last failure is
# the safeguards record (last_problem). `mcp logs` shows them together, newest last.

LOGS_LINES = 40   # lines of supervisor.log shown by default (--lines)
LOGS_CALLS = 20   # failed calls and ends shown of each instance
LOGS_READ = 2 << 20  # bytes of mcp-calls.jsonl read from its end
_logs = None


def logs_module():
    global _logs
    if _logs is None:
        spec = importlib.util.spec_from_file_location("logs_for_mcp", HERE / "logs.py")
        with LOADING:
            if _logs is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _logs = loaded
    return _logs


def call_problems(instance, limit=LOGS_CALLS):
    """([failed call], [end]) of INSTANCE's mcp-calls.jsonl (its last LOGS_READ bytes), the newest LIMIT of each,
    oldest first: a failed call {"time", "tool", "why"}, an end {"time", "why"} - one by itself (server-exited) or a
    connection that ended on an error (connection-ended)."""
    path = state_dir(instance) / "mcp-calls.jsonl"
    try:
        with open(path, "rb") as stream:
            stream.seek(max(0, stream.seek(0, os.SEEK_END) - LOGS_READ))
            lines = stream.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return [], []
    failed, ended = [], []
    for line in lines:
        try:
            record = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(record, dict):
            continue
        if record.get("event") == "result" and record.get("is_error") is True:
            why = record.get("why") or ("the server ended before it answered" if record.get("server_ended") else
                                        "its answer could not be read" if record.get("unread") else
                                        "an error answer (this sandbox-ai's relay did not keep its text)")
            failed.append({"time": record.get("time"), "tool": record.get("tool"), "why": why})
        elif record.get("event") in ("server-exited", "connection-ended"):
            ended.append({"time": record.get("time"), "event": record.get("event"), "why": record.get("why")})
    return failed[-limit:], ended[-limit:]


def log_instances(name):
    """The instances of server NAME whose state directory is here (NAME, NAME.HASH), NAME first. ValueError when
    there is none and NAME is defined nowhere."""
    found = [instance for instance in instances(name, include_stopped=True) if state_dir(instance).is_dir()]
    if found:
        return found
    try:
        known = name in definitions()
    except ValueError:
        known = False
    if not known:
        raise ValueError(f"no MCP server {name}: sandbox-ai mcp list shows them")
    return []


def logs(name, lines=LOGS_LINES, follow=False, as_json=False, out=print, rounds=None, sleep=None):
    """`mcp logs NAME`: for NAME and each of its instances, where its logs are, the newest LINES lines of its
    supervisor.log (secrets masked), its failed tool calls with their error text, its ends with why, the
    connections its rules refused and its last failure. FOLLOW: then NAME's supervisor.log as it is written, until
    Ctrl+C (ROUNDS: that many looks, for tests)."""
    found = log_instances(name)
    module, printable = logs_module(), shown_text
    report = []
    for instance in found:
        directory = state_dir(instance)
        log = directory / "supervisor.log"
        try:
            look = module.tail(log, lines) if lines else {"lines": []}
        except OSError:
            look = {"lines": []}
        failed, ended = call_problems(instance)
        report.append({"instance": instance, "status": status(instance), "supervisor_log": str(log),
                       "calls_log": str(directory / "mcp-calls.jsonl"),
                       "refused_log": str(directory / egress_module().REFUSED_LOG),
                       "lines": look["lines"], "failed_calls": failed, "ended": ended,
                       "refused": refused_of(instance, LOGS_CALLS),
                       "last_problem": last_problem(instance)})
    if as_json:
        out(json.dumps({"name": name, "instances": report}, indent=2))
    else:
        if not report:
            out(printable(f"{name}: no log yet - it has not run on this machine (its log will be "
                          f"{state_dir(name) / 'supervisor.log'})"))
        for item in report:
            out(printable(f"{item['instance']} ({item['status']}):"))
            out(printable(f"  its sandbox and its own error output (marked mcp-server:): {item['supervisor_log']}"))
            if not item["lines"]:
                out("    (nothing written yet)")
            for line in item["lines"]:
                out("    " + printable(line))
            out(printable(f"  failed tool calls (newest {LOGS_CALLS}; every call: {item['calls_log']}):"))
            if not item["failed_calls"]:
                out("    none")
            for call in item["failed_calls"]:
                out(printable(f"    {call['time']} {call['tool']}: {call['why']}"))
            if item["ended"]:
                out("  ended by itself or on an error:")
                for end in item["ended"]:
                    out(printable(f"    {end['time']} {end['why']}"))
            if item["refused"]:
                out(printable(f"  refused connections ({item['refused_log']}):"))
                for record in item["refused"]:
                    out(printable(f"    {record.get('time')} {record.get('address')}:{record.get('port')}/"
                                  f"{record.get('protocol')}: {record.get('why')}"
                                  + (f" - {record['release']}" if record.get("release") else "")))
            for line in problem_lines(item["last_problem"]):
                out(printable(line))
    if not follow or not report:
        return 0
    # Then what NAME's supervisor.log gets, as it comes (rotated: the new file is read from its start).
    path, end, inode, done = Path(report[0]["supervisor_log"]), None, None, 0
    with contextlib.suppress(OSError):
        info = os.stat(path)
        end, inode = info.st_size, info.st_ino
    try:
        while rounds is None or done < rounds:
            done += 1
            (sleep or time.sleep)(module.FOLLOW_SECONDS)
            try:
                look = module.tail(path, 0, since=end, inode=inode)
            except OSError:
                continue
            end, inode = look["end"], look["inode"]
            for line in look["lines"]:
                out(printable(line))
    except KeyboardInterrupt:
        pass
    return 0


def problem_lines(problem):
    """What `mcp show` says of a server's last failure PROBLEM (last_problem): when, what, why, the fix, its log."""
    if not isinstance(problem, dict):
        return []
    return [f"  last failure ({problem.get('time')}): {problem.get('what')}",
            f"    why: {problem.get('why')}", f"    fix: {problem.get('fix')}",
            *([f"    its log: {problem['log']}"] if problem.get("log") else [])]


# --- every server checked as a start would start it (sandbox-ai mcp check) ------------------------------------------
#
# For each defined server: what a start checks (start_problems), its start as a start makes it (ensure_running: its
# definition, limits, folder defaults, VPN), then one connection the way an agent's goes (runtime.py's bridge to its
# socket): MCP initialize and tools/list; then it is stopped again if the check started it. A row per server: ok
# (its tools, the seconds), or the reason and the fix. scripts/live_gaps.py's mcp-live is the deep check (smoke calls,
# a second workspace).

CHECK_SECONDS = 120  # how long one server has for its start and its answers to initialize and tools/list
CHECK_REQUESTS = ({"jsonrpc": "2.0", "id": 1, "method": "initialize",  # the newest handshake revision (mcp_build's)
                   "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                              "clientInfo": {"name": "sandbox-ai-mcp-check", "version": "1"}}},
                  {"jsonrpc": "2.0", "method": "notifications/initialized"},
                  {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})


def check_workspace():
    """The workspace of the check's starts (a server bound to the start's workspace needs one): an empty folder of
    sandbox-ai's state, made 0700."""
    folder = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "mcp-check" / \
        "workspace"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return folder.resolve()


def handshake(sock, timeout=CHECK_SECONDS, popen=subprocess.Popen, calls=()):
    """([tool names], None) of the server whose socket is SOCK - one connection through runtime.py's bridge, as an
    agent's relay makes it: initialize, notifications/initialized, tools/list - or (None, why): the server's own error
    (the relay's "ended before it answered (...)" with its reason), no answer within TIMEOUT seconds, or none at all.
    CALLS ({"tool", "arguments", "expect", ...}: a catalog's smoke calls) are made after tools/list; a call whose
    answer lacks its "expect" text is a (None, why)."""
    process = popen([sys.executable, "-I", str(HERE / "mcp_bridge.py"), "--internal-mcp-bridge", str(sock)],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    lines, errors, refused = queue.Queue(), [], []

    def read():
        with contextlib.suppress(OSError, ValueError):
            for line in iter(lambda: process.stdout.readline(64 << 20), b""):
                lines.put(line)
        lines.put(None)
    threading.Thread(target=read, daemon=True).start()
    threading.Thread(target=lambda: errors.append(process.stderr.read(64 << 10)), daemon=True).start()
    deadline = time.monotonic() + timeout

    def answer(ident):
        while True:
            try:
                line = lines.get(timeout=max(0.1, deadline - time.monotonic()))
            except queue.Empty:
                return None, f"no answer within {timeout} s"
            if line is None:
                said = shown_text(b"".join(errors).decode("utf-8", "replace").strip())[-300:] if errors \
                    else ""
                return None, "its connection ended without an answer" + (f" ({said})" if said else "")
            try:
                message = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(message, dict):
                continue
            if "method" in message and "id" in message:  # a request of the server's (ping, roots/list): answered
                reply = {"jsonrpc": "2.0", "id": message["id"], **({"result": {}} if message["method"] == "ping" else
                                                                   {"error": {"code": -32601, "message": "not here"}})}
                with contextlib.suppress(OSError, ValueError):
                    process.stdin.write((json.dumps(reply) + "\n").encode())
                    process.stdin.flush()
                continue
            if message.get("id") == ident:
                if "error" in message:
                    error = message["error"] if isinstance(message["error"], dict) else {}
                    refused.append(message)
                    text = str(error.get("message") or error)
                    return None, shown_text(text[len("sandbox-ai: "):] if text.startswith("sandbox-ai: ")
                                                      else text)[:600]
                return message.get("result"), None

    def send(request):
        process.stdin.write((json.dumps(request) + "\n").encode())
        process.stdin.flush()
    try:
        send(CHECK_REQUESTS[0])
        _result, why = answer(1)
        modern = None
        if why and refused and refused[-1].get("id") == 1:
            # A server of MCP 2026-07-28 only has no initialize (it answers an error, -32022 with the versions it
            # supports): server/discover with the version in _meta, then the list the same way.
            endpoints = endpoints_module()
            error = refused[-1].get("error") if isinstance(refused[-1].get("error"), dict) else {}
            versions = endpoints.modern_versions(refused[-1])[:3] \
                if error.get("code") in (-32022, -32601, -32602, -32600) else []
            for version in versions:
                send(endpoints.modern_message(3, "server/discover", version, {}))
                found, found_why = answer(3)
                if not found_why and isinstance(found, dict):
                    modern, why = version, None
                    break
        if why:
            return None, why
        if modern:
            send(endpoints.modern_message(2, "tools/list", modern, {}))
        else:
            for request in CHECK_REQUESTS[1:]:
                send(request)
        result, why = answer(2)
        if why:
            return None, f"tools/list: {why}"
        tools = result.get("tools") if isinstance(result, dict) else None
        if not isinstance(tools, list):
            return None, "tools/list: its answer has no list of tools"
        names, seen = [str(tool.get("name")) for tool in tools if isinstance(tool, dict)], set()
        # A server may list its tools in pages (nextCursor): all of them are read (the deadline holds for all).
        while isinstance(result.get("nextCursor"), str) and result["nextCursor"] and \
                result["nextCursor"] not in seen and len(seen) < endpoints_module().TOOL_PAGES - 1:
            cursor = result["nextCursor"]
            seen.add(cursor)
            ident = 100 + len(seen)
            send(endpoints_module().modern_message(ident, "tools/list", modern, {"cursor": cursor}) if modern else
                 {"jsonrpc": "2.0", "id": ident, "method": "tools/list", "params": {"cursor": cursor}})
            result, why = answer(ident)
            if why:
                return None, f"tools/list: {why}"
            if not isinstance(result, dict) or not isinstance(result.get("tools"), list):
                return None, "tools/list: a later page of its answer has no list of tools"
            names += [str(tool.get("name")) for tool in result["tools"] if isinstance(tool, dict)]
        for number, call in enumerate([] if modern else calls):  # (a 2026-07-28 server: the list is the check)
            send({"jsonrpc": "2.0", "id": 200 + number, "method": "tools/call",
                  "params": {"name": call["tool"], "arguments": call.get("arguments") or {}}})
            result, why = answer(200 + number)
            if why:
                return None, f"tools/call {call['tool']}: {why}"
            content = result.get("content") if isinstance(result, dict) and isinstance(result.get("content"), list) \
                else []
            text = "\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
            errored = bool(isinstance(result, dict) and result.get("isError")) and not call.get("expect_error")
            if str(call.get("expect", "")) not in text or errored:
                return None, shown_text(f"tools/call {call['tool']}: expected {call.get('expect', '')!r}, "
                                                  f"got {' '.join(text.split())[:300]!r}")
        return names, None
    except (OSError, ValueError) as exc:
        return None, f"its connection failed: {exc}"
    finally:
        with contextlib.suppress(OSError, ValueError):
            process.stdin.close()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def fix_text(fixes):
    """The commands of FIXES (fixes.py), one after the other ("" without any)."""
    found = []
    for item in fixes or []:
        commands = [" ".join(shlex.quote(word) for word in command) for command in item.get("commands") or []]
        found.append("; ".join(commands) if commands else str(item.get("title") or item.get("why") or ""))
    return " | ".join(text for text in found if text)


def check_server(name, servers, backend="podman", vpn=None, timeout=CHECK_SECONDS, shake=None, out=None,
                 calls=()):
    """The check of server NAME (check_servers): {"server", "kind", "result": "ok" | "failed" | "skipped", "tools",
    "tool_names", "seconds", "instance", "started", "reason", "fix", "log"}. A server whose /work is the exchange or
    the empty folder gets those of a run of the check's own (check-XXXX), removed again."""
    run = "check-" + os.urandom(4).hex()
    try:
        return check_server_run(name, servers, backend, vpn, timeout, shake, out, calls, run)
    finally:
        folder = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "exchange" / run
        if folder.is_dir() and not folder.is_symlink():
            exchange_module().remove_tree(folder)


def check_server_run(name, servers, backend, vpn, timeout, shake, out, calls, run):
    """check_server for the run id RUN (the folders of the session: exchange_base)."""
    shake = shake or handshake
    definition = servers[name]
    kind = "image" if "image" in definition else "rootfs" if "rootfs" in definition else \
        "helper" if "helper" in definition else "command"
    row = {"server": name, "kind": kind, "result": "failed", "tools": None, "tool_names": [], "seconds": 0.0,
           "instance": name, "started": False, "reason": None, "fix": None, "log": str(state_dir(name) / "supervisor.log"),
           "note": None}
    below = below_recommended(definition) if kind in ("image", "rootfs") else {}
    if below:  # (a server added before its catalog named them: Chromium and the JVMs fail later within the defaults)
        row["note"] = (f"below the limits its catalog recommends ({limits_text(below)}): sandbox-ai mcp set {name} "
                       "--recommended")
    if kind == "helper":
        return {**row, "result": "skipped", "reason": "a helper is an agent: it runs with the start that names it "
                                                      "(--helper)"}
    begun = time.monotonic()
    a = launcher().parse_args(["codex", "--backend", backend])
    a.mcp_workspace = str(check_workspace())  # (a server bound to the start's workspace gets the check's own)
    a.run_id = run  # (and its own folders of the session: exchange_base)
    try:
        fixes = []
        problems = [problem for problem in start_problems(a, [name], servers, fixes=fixes)[0]
                    if not (vpn and problem.startswith(f"MCP server {name}: its VPN: "))]
        if problems:
            raise refused_with(problems, fixes, f"the MCP server {name}")
        outcome = ensure_running(name, a, vpn)
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        reason = str(exc)
        return {**row, "seconds": round(time.monotonic() - begun, 1), "reason": shown_text(reason)[:2000],
                "fix": fix_text(getattr(exc, "fixes", None)) or ("see the server's log: sandbox-ai mcp show " + name)}
    instance = (getattr(a, "mcp_instances", None) or {}).get(name, name)
    row.update(instance=instance, started=outcome == "started", log=str(state_dir(instance) / "supervisor.log"))
    try:
        # (smoke CALLS only on a server this check started: one that ran already is asked read-only, tools/list)
        tools, why = shake(launcher().mcp_socket_dir(instance) / "server.sock", timeout,
                           **({"calls": calls} if calls and outcome == "started" else {}))
    finally:
        if outcome == "started":  # (one that ran already serves its starts on)
            with contextlib.redirect_stderr(io.StringIO()):
                stop(instance)
            forget_check_folders(name)
    row["seconds"] = round(time.monotonic() - begun, 1)
    if why:
        problem = last_problem(instance)
        return {**row, "reason": why, "fix": (problem or {}).get("fix") or f"read its log: {row['log']}"}
    return {**row, "result": "ok", "tools": len(tools), "tool_names": tools[:200]}


def forget_check_folders(name):
    """The own folders the check's workspace gave server NAME (start_folders: its .workspaces/KEY), removed - never
    through a link."""
    folder = own_folders_root() / server_of(name) / WORKSPACES_FOLDER / workspace_key(check_workspace())
    if folder.is_dir() and not folder.is_symlink() and not any(part.is_symlink() for part in folder.parents):
        shutil.rmtree(folder, ignore_errors=True)


def check_servers(names=(), backend="podman", vpn=None, timeout=CHECK_SECONDS, out=print, shake=None):
    """`sandbox-ai mcp check [NAME...|--all]`: each server (NAMES; none: every defined one) checked as a start starts
    it (check_server), one after the other; OUT says each as it is done. [row]."""
    servers = definitions()
    unknown = [name for name in names if name not in servers]
    if unknown:
        raise ValueError(f"Unknown MCP server: {', '.join(unknown)}; defined: {', '.join(sorted(servers)) or 'none'}")
    rows = []
    for name in list(dict.fromkeys(names)) or sorted(servers):
        out(f"sandbox-ai mcp check: {name} ...")
        row = check_server(name, servers, backend, vpn, timeout, shake)
        rows.append(row)
        out("  " + check_line(row))
    return rows


def check_line(row):
    """One row of `mcp check` as people read it."""
    printable = shown_text
    note = "\n    " + printable(f"note: {row['note']}") if row.get("note") else ""
    if row["result"] == "ok":
        return printable(f"{row['server']}: ok - {row['tools']} tool{'s' if row['tools'] != 1 else ''}, "
                         f"{row['seconds']:g} s") + note
    if row["result"] == "skipped":
        return printable(f"{row['server']}: skipped - {row['reason']}")
    return printable(f"{row['server']}: FAILED - {row['reason']}") + "\n    " + printable(f"fix: {row['fix']}") + note


SELFTEST_SECONDS = 90  # how long one server has in all for `mcp selftest` (start, answers, smoke calls, stop)


def smoke_calls(name, definition, root=None, environ=None):
    """[call] of server NAME's catalog smoke spec (servers/NAME/smoke.json of a catalog checkout this host has:
    SANDBOX_AI_LOCAL_CATALOGS=1 or =FOLDER, as default_catalogs) that need nothing but the server: no variable
    (fixtures, secrets), none that expects an error. Nothing is downloaded; none without such a checkout."""
    environ = os.environ if environ is None else environ
    wanted = environ.get(LOCAL_CATALOGS_VARIABLE) or ""
    if not (wanted == "1" or os.path.isabs(wanted)):
        return []
    root = Path(root) if root else Path(__file__).resolve().parent.parent
    folder = Path(wanted) if os.path.isabs(wanted) else root / "projects"
    source = definition.get("source") if isinstance(definition.get("source"), str) else name
    for catalog in LOCAL_CATALOGS.values():
        spec_file = folder / catalog / "servers" / re.sub(r"[^A-Za-z0-9_.-]", "", source) / "smoke.json"
        try:
            spec = json.loads(spec_file.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            continue
        calls = spec.get("calls") if isinstance(spec, dict) else None
        return [{key: call[key] for key in ("tool", "arguments", "expect") if key in call}
                for call in calls or [] if isinstance(call, dict) and isinstance(call.get("tool"), str)
                and not call.get("expect_error") and "$" not in json.dumps(call)
                and isinstance(call.get("expect", ""), str)][:3]
    return []


def selftest_server(name, servers, seconds=SELFTEST_SECONDS, shake=None, backend="podman"):
    """The selftest of server NAME: {"name", "ok", "seconds", "tools", "reason", "fix"} - check_server's real start
    and handshake (its smoke calls too), at most SECONDS in all: a server that hangs is stopped and reported, the
    rest goes on. Nothing is asked (a target to release is only said)."""
    box = {}

    def work():
        try:
            box["row"] = check_server(name, servers, backend, None, max(5, seconds - 10), shake,
                                      calls=smoke_calls(name, servers[name]))
        except Exception as exc:  # noqa: BLE001 - one server's surprise is its row, the others go on
            box["row"] = {"result": "failed", "reason": f"{type(exc).__name__}: {exc}", "fix": None}
    was_running = status(name) == "running"
    begun = time.monotonic()
    thread = threading.Thread(target=work, name="mcp-selftest", daemon=True)
    thread.start()
    thread.join(seconds)
    if thread.is_alive():
        if not was_running:
            with contextlib.suppress(Exception), contextlib.redirect_stderr(io.StringIO()):
                stop(name)
        row = {"result": "failed", "reason": f"it did not finish within {seconds} s (stopped again)"
               if not was_running else f"it did not answer within {seconds} s",
               "fix": f"sandbox-ai mcp show {name}; sandbox-ai logs"}
    else:
        row = box.get("row") or {"result": "failed", "reason": "no result", "fix": None}
    printable = shown_text
    ok = row["result"] in ("ok", "skipped")
    return {"name": name, "ok": ok, "seconds": round(time.monotonic() - begun, 1),
            "tools": row.get("tools") if row["result"] == "ok" else None,
            "reason": None if row["result"] == "ok" else printable(str(row.get("reason") or ""))[:2000] or None,
            "fix": None if ok else printable(str(row.get("fix") or f"sandbox-ai mcp show {name}"))[:1000]}


def selftest_servers(names=(), seconds=SELFTEST_SECONDS, out=print, shake=None, backend="podman"):
    """`sandbox-ai mcp selftest [NAME...]`: every server (NAMES; none: all defined ones) really started and asked, one
    after the other (selftest_server). Never an approval question: the human's own command, nothing new opened."""
    servers = definitions()
    unknown = [name for name in names if name not in servers]
    if unknown:
        raise ValueError(f"Unknown MCP server: {', '.join(unknown)}; defined: {', '.join(sorted(servers)) or 'none'}")
    asked = launcher_ask
    globals()["launcher_ask"] = lambda question: False  # (a question stays a "no": never opened for the test)
    try:
        rows = []
        for name in list(dict.fromkeys(names)) or sorted(servers):
            out(f"sandbox-ai mcp selftest: {name} ...")
            rows.append(selftest_server(name, servers, seconds, shake, backend))
            out("  " + selftest_line(rows[-1]))
    finally:
        globals()["launcher_ask"] = asked
    return rows


def selftest_line(row):
    """One row of `mcp selftest` as people read it."""
    printable = shown_text
    if row["ok"] and row.get("tools") is None:
        return printable(f"{row['name']}: skipped - {row.get('reason') or 'not a server to start'}")
    if row["ok"]:
        return printable(f"{row['name']}: ok - {row['tools']} tool{'s' if row['tools'] != 1 else ''}, "
                         f"{row['seconds']:g} s")
    return printable(f"{row['name']}: FAILED - {row['reason']}") + "\n    " + printable(f"fix: {row['fix']}")


def catalog_json(prefix, entry):
    """Catalog ENTRY (of the catalog PREFIX) as `mcp catalog --json` prints it: what the listing says (entry, title,
    network and hosts, published, signature good|bad|none, the catalog's name) and the variables it declares
    ([{name, description, secret, required}]: the web page's add form shows them), its tool_timeout. A catalog may be
    unsigned: every text one printable line, bounded; a variable without a proper name is left out."""
    def shown(text, limit=300):
        return shown_text(" ".join(str(text).split()))[:limit]
    signature = (entry.get("_signature") or {}).get("state")
    variables = [{"name": item["name"], "description": shown(item.get("description") or "", 500),
                  "secret": bool(item.get("secret")), "required": bool(item.get("required"))}
                 for item in entry.get("env", []) if isinstance(item, dict) and isinstance(item.get("name"), str)
                 and ENV_NAME.fullmatch(item["name"])]
    # The folders it takes ([{target, required, description}]): one it requires is asked for before `mcp add` (the
    # app's Board), not left for add to refuse with "needs --mount TARGET=HOST".
    # Each with its default (the add forms show it filled in): "exchange" (/work: the exchange folder of the session; the
    # others are "workspace", "empty" or a folder) or "own" (a folder of the server's own, made by sandbox-ai where it is
    # added), and the mode its entry declares.
    mounts = [{"target": item["target"], "required": bool(item.get("required")),
               "description": shown(item.get("description") or "", 300),
               "default": "exchange" if item["target"] == WORKSPACE_TARGET else "own",
               "mode": "rw" if item["target"] == WORKSPACE_TARGET else declared_mode(entry, item)}
              for item in entry.get("mounts", []) if isinstance(item, dict) and isinstance(item.get("target"), str)
              and item["target"].startswith("/") and item["target"].isprintable() and len(item["target"]) <= 200]
    return {"entry": f"{shown(prefix)}:{shown(entry.get('name'))}", "prefix": shown(prefix),
            "name": shown(entry.get("name")), "title": shown(entry.get("title", "")),
            "network": shown(network_value(entry.get("network", "none"))), "hosts": [shown(host) for host in entry.get("hosts", [])],
            "published": bool(entry.get("digest")), "signature": {"good": "good", "bad": "bad"}.get(signature, "none"),
            # (0.1.232) what it pins (mcp update compares a definition with it) and whether it has a Bubblewrap form
            "digest": catalog_pin(entry)["image"], "bubblewrap": bool(catalog_pin(entry)["rootfs"]),
            # (0.2.80) the size of its rootfs archive in bytes, where the catalog names one: its image takes about
            # three times that (sandbox-ai install --plan)
            "rootfs_size": rootfs_size(entry),
            "catalog": shown(catalog_label(entry["_catalog"])) if isinstance(entry.get("_catalog"), str) else None,
            "env": variables, "mounts": mounts, "tool_timeout": entry_tool_timeout(entry),
            # (0.1.98) what Add… on another host shows as this machine's does: its description and the limits it
            # recommends (recommended_limits: checked, {} when it names none)
            "description": shown(entry.get("description") or "", 1000), "limits": recommended_limits(entry),
            # (0.1.249) whether it works behind Tor (mcp-live --mcp-vpn skips one that cannot)
            "tor": dict(zip(("support", "note"), tor_support({}, entry))),
            # (0.2.25) a server whose target is yours: added with targets, the variables that name its target (the
            # add forms propose what is typed there for release: propose_given)
            "targets": {"from": target_specs({"source": entry.get("id")}, entry)}
            if target_specs({"source": entry.get("id")}, entry) is not None else None,
            # (0.2.54) the license terms you accept before it is added (CodeQL's): the words, where the full text is,
            # whether you accepted them (once per user; mcp_terms.py), and where that is kept
            "terms": terms_json(entry)}


def rootfs_size(entry):
    """The size in bytes of ENTRY's rootfs archive as its catalog names it, else None."""
    rootfs = entry.get("rootfs") if isinstance(entry.get("rootfs"), dict) else {}
    size = rootfs.get("size")
    return size if isinstance(size, int) and not isinstance(size, bool) and size > 0 else None


def terms_json(entry):
    """The license terms of ENTRY as `mcp catalog --json` says them (mcp_terms.public), None for an entry without; one
    whose terms are malformed says so ({"error": ...}): never shown as an entry without terms."""
    try:
        return terms_module().public(terms_module().checked(entry))
    except ValueError as exc:
        return {"error": shown_text(str(exc))[:300]}


_copy = None


def copy_module():
    """mcp_copy.py: mcp export, import and copy (a server of one host taken over by another), with this module's
    names."""
    global _copy
    if _copy is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_copy", HERE / "mcp_copy.py")
        with LOADING:
            if _copy is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                loaded.bind(globals())
                _copy = loaded
    return _copy


_build = None


def build_module():
    """mcp_build.py: mcp add --build (a catalog entry without a signed image, built here from its source), with this
    module's names."""
    global _build
    if _build is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_build", HERE / "mcp_build.py")
        with LOADING:
            if _build is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                loaded.bind(globals())
                _build = loaded
    return _build


_terms = None


def terms_module():
    """mcp_terms.py: the license terms of a catalog entry (CodeQL's), accepted once per user."""
    global _terms
    if _terms is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_terms", HERE / "mcp_terms.py")
        with LOADING:
            if _terms is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _terms = loaded
    return _terms


def build_question(text, yes=False):
    """The human's answer to TEXT (mcp add --build: what is built, from which commit, unsigned): yes with YES
    (--yes: asked already, by the app or the web interface), else asked on a terminal; without one, refused."""
    if yes:
        return True
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        raise ValueError("nothing is built without a yes: run it on a terminal, or look at what would be built "
                         "(--build-plan) and pass --yes with its --commit and --source-sha256")
    print(f"sandbox-ai mcp: {shown_text(text)}", file=sys.stderr)
    try:
        return input("sandbox-ai mcp: build it? [y/N] ").strip().lower() in ("y", "yes", "j", "ja")
    except EOFError:
        return False


def help_style(prog):
    """The layout of this command's help, the one of every command with subcommands (helpstyle.py)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


PINS = {}


_change = None


def change_module():
    """mcp_change.py: `sandbox-ai mcp change` (an attached server's limits and folders while the start runs)."""
    global _change
    with LOADING:
        if _change is None:
            spec = importlib.util.spec_from_file_location("sandbox_mcp_change", HERE / "mcp_change.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _change = loaded
    return _change


def pins_module():
    """mcp_pins.py: the tool definitions pinned per project (sandbox-ai mcp tools)."""
    with LOADING:
        if "mcp_pins" not in PINS:
            spec = importlib.util.spec_from_file_location("sandbox_mcp_pins", HERE / "mcp_pins.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            PINS["mcp_pins"] = loaded
        return PINS["mcp_pins"]


def build_cli(a, sources):
    """mcp add NAME --build | --build-plan (mcp_build.py)."""
    if a.commit is not None and not re.fullmatch(r"[0-9a-f]{40}", a.commit):
        raise ValueError("--commit takes the full commit (40 hex digits)")
    if a.source_sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", a.source_sha256):
        raise ValueError("--source-sha256 takes 64 hex digits")
    if a.no_pull:
        raise ValueError("--no-pull is for an image that is pulled; --build builds one")
    builder = build_module()
    options = {"local": a.local, "mounts": a.mount, "env": a.env, "network": a.network, "memory": a.memory,
               "pids": a.pids, "vpn": a.vpn, "backend": a.backend, "cpus": a.cpus, "tmp": a.tmp,
               "allow_private": a.allow_private, "allow_tcp": a.allow_tcp, "allow_hosts": a.allow_host}
    if a.build_plan:
        found = builder.build_and_add(a.name, options, sources, unsigned=a.unsigned, commit=a.commit,
                                      source_sha256=a.source_sha256, plan_only=True,
                                      out=lambda text: print(text, file=sys.stderr))
        print(json.dumps(found, indent=2))
        return 0
    try:
        builder.build_and_add(a.name, options, sources, unsigned=a.unsigned, commit=a.commit,
                              source_sha256=a.source_sha256, confirm=lambda text: build_question(text, a.yes),
                              accept_terms=a.accept_terms, confirm_terms=terms_module().terminal_question)
    except builder.BuildFailed as exc:
        # The log's end first, then what failed and where the whole log is: the last line (the app shows it).
        if exc.tail:
            print("sandbox-ai mcp: the log's end:\n" + shown_text(exc.tail), file=sys.stderr)
        print(f"sandbox-ai mcp: {exc.summary}" + (f"; the whole log: {exc.log}" if exc.log else ""), file=sys.stderr)
        return 1
    return 0


def endpoint_cli(a):
    """`sandbox-ai mcp endpoint NAME files|check [--json]` (endpoints.py): an endpoint entry's server on a machine of
    yours - its files written with the steps there, or whether it answers."""
    E = endpoints_module()
    definition = definitions().get(a.name)
    if not isinstance(definition, dict) or "endpoint_entry" not in definition:
        raise ValueError(f"no server {a.name} on a machine of yours: sandbox-ai mcp add x64dbg --endpoint "
                         "http://ADDRESS:9094/ (an endpoint entry of the catalog)")
    if a.endpoint_command == "files":
        written = E.files(a.name, definition, destination=a.out)
        steps = E.steps(a.name, definition, written)
        warning = E.bind_warning(definition)
        if a.json:
            print(json.dumps({"name": a.name, "files": written, "steps": steps, "warning": warning}, indent=2))
        else:
            for item in written:
                print(f"{item['path']}\n  SHA-256 {item['sha256']} - for {item['for']}")
            for number, text in enumerate(steps, 1):
                print(f"{number}. {text}")
            if warning:
                print(f"warning: {warning}")
        return 0
    secret = definition.get("endpoint_token")
    token = secret_value(secret) if secret else None
    if secret and token is None:
        text = f"the secret {secret} is not set: sandbox-ai secrets set {secret} (the token of {E.label(definition)})"
        print(json.dumps({"name": a.name, "ok": False, "error": text}, indent=2) if a.json else f"sandbox-ai mcp: {text}")
        return 1
    found = E.probe(definition["endpoint"], lan=E.is_lan(definition), token=token)
    if found["ok"] and a.name in read_config()[1]:
        record = {**definition["endpoint_entry"], "server": found["server"], "tools": len(found["tools"]),
                  "checked": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        write_definition(a.name, validated_image({**definition, "endpoint_entry": record}, a.name))
    if a.json:
        print(json.dumps({"name": a.name, "endpoint": definition["endpoint"], **found,
                          "warning": E.bind_warning(definition)}, indent=2))
    else:
        print(E.probe_text({**definition, "_name": a.name}, found))
    return 0 if found["ok"] else 1


def burp_cli(a):
    """`sandbox-ai mcp burp extension|check [--as NAME] [--json]` (burp.py)."""
    B = burp_module()
    definition = definitions().get(a.local)
    if not B.is_burp(definition):
        raise ValueError(f"no Burp server {a.local}: sandbox-ai mcp add burp (host mode: your own Burp; --burp-mode "
                         "container --burp-jar PATH: your jar in the server's container)")
    record = definition["burp"]
    if a.burp_command == "extension":
        written = B.extension(definition)
        if a.json:
            print(json.dumps({"name": a.local, **written}, indent=2))
        else:
            print(f"{written['path']}\nSHA-256 {written['sha256']} (from {written['image']})\nIn Burp: Extensions, "
                  "Add, Extension type Java, this file; then its MCP tab, Enabled (Server host 127.0.0.1)")
        return 0
    if record["mode"] != "host":
        text = (f"{a.local} runs Burp Suite {B.edition_title(record.get('edition'))} in its container (container "
                "mode): its tools answer once Burp started there, for each connection (sandbox-ai mcp start "
                f"{a.local})")
        print(json.dumps({"name": a.local, "mode": record["mode"], "edition": record.get("edition"), "ok": None,
                          "text": text}, indent=2) if a.json else text)
        return 0
    url = definition["endpoint"]
    found = B.probe(url)
    warning = B.bind_warning(B.http_module().checked_url(url)[1])
    if found["ok"]:
        changed = {**definition, "burp": {**record, "edition": found["edition"],
                                          "checked": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}}
        if a.local in read_config()[1]:
            write_definition(a.local, validated_image(changed, a.local))
    if a.json:
        print(json.dumps({"name": a.local, "mode": "host", "endpoint": url, **found, "warning": warning}, indent=2))
    else:
        print(B.probe_text(url, found))
        if warning:
            print(f"warning: {warning}")
    return 0 if found["ok"] else 1


def parser():
    """The parser of `sandbox-ai mcp` (cli)."""
    parser = argparse.ArgumentParser(prog="sandbox-ai mcp", formatter_class=help_style,
                                     description="Manage local MCP servers that run in their own sandboxes. Agents use "
                                                 "them with --mcp NAME.")
    parser.add_argument("-V", "--version", action=LauncherVersion)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="Defined servers, their status and the starts they serve")
    pinned = commands.add_parser("tools", help="The tool definitions pinned for a project (a change is asked)",
                                 description="The MCP tool definitions pinned for a project: a later change of a "
                                             "server's tools, prompts, resources or resource templates is asked "
                                             "about (approval kind mcp-tools).")
    pinned.add_argument("name", nargs="?", metavar="NAME", help="one server: its pinned tools with their definitions")
    pinned.add_argument("--project", metavar="DIR", default=".", help="the project (its main workspace; default: here)")
    pinned.add_argument("--forget", action="store_true", help="drop NAME's pin: its next list is pinned anew")
    pinned.add_argument("--repin", action="store_true", help="pin the list NAME's relay saw last instead (refused "
                                                             "when the hidden-text checker finds something in it)")
    pinned.add_argument("--all", action="store_true", help="the pins of every project, each with its folder")
    pinned.add_argument("--json", action="store_true", help="as JSON (for programs)")
    listing.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    start = commands.add_parser("start", help="Start a server sandbox now")
    start.add_argument("name")
    start.add_argument("-b", "--backend", choices=["podman", "bwrap"], default="podman", help="the sandbox backend of the server: podman or bwrap")
    start.add_argument("-v", "--vpn", metavar="PROFILE", help="Put this VPN profile in front (sandbox-ai vpn list)")
    start.add_argument("-f", "--for", dest="for_start", metavar="START",
                       help="for this agent start (sandbox-ai list): started as it starts it (its backend and rules) "
                            "and attached to it (as mcp attach)")
    start.add_argument("-r", "--restart", action="store_true",
                       help="with --for: a running start is restarted with it now (the agent continues its "
                            "conversation)")
    start.add_argument("-j", "--json", action="store_true", help="with --for: the result as JSON")
    starts_module().module("sessions").add_again_options(start)  # (with --restart: what the restart does with them)
    attaching = commands.add_parser("attach", help="Connect a server to an agent start (kept for its later starts)",
                                    usage="sandbox-ai mcp attach NAME START [--live | --restart] [--json]\n"
                                          "       sandbox-ai mcp attach --helper AGENT START --live [--json]")
    attaching.add_argument("name", metavar="NAME", help="the server (sandbox-ai mcp list); with --helper: START")
    attaching.add_argument("start", metavar="START", nargs="?", help="the agent start (sandbox-ai list)")
    attaching.add_argument("-H", "--helper", metavar="AGENT", choices=["claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode"],
                           help="the agent AGENT as a helper (an MCP server of its own sandbox), as --helper at a start")
    attaching.add_argument("-r", "--restart", action="store_true",
                           help="a running start is restarted with it now (the agent continues its conversation); "
                                "without it (and without --live) a running start reaches the server from its next "
                                "start")
    attaching.add_argument("-l", "--live", action="store_true",
                           help="into the running sandbox now, without a restart: its relay is opened and the agent's "
                                "MCP configuration updated (Claude Code: /mcp; Codex: after sandbox-ai kits "
                                "restart-agent START, inside its sandbox; OpenCode and the others: their next start, "
                                "or resume START --restart)")
    attaching.add_argument("-m", "--mount", action="append", default=[], metavar="TARGET=HOST[:ro|rw]",
                           help="with --live: a folder of the server's definition from another folder for this "
                                "start, as --mcp-mount NAME:TARGET=HOST takes it - for /work also exchange (a folder "
                                "of the session, the agent's /mcp/NAME; the default), empty (only the server sees "
                                "it) or workspace (the start's project); repeatable")
    attaching.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    starts_module().module("sessions").add_again_options(attaching)  # (with --restart: as resume --restart has them)
    detaching = commands.add_parser("detach", help="take a server from an agent start",
                                              description="Take a server from an agent start (and with --live from "
                                                          "its running sandbox now).",
                                    usage="sandbox-ai mcp detach NAME START [--live] [--json]\n"
                                          "       sandbox-ai mcp detach --helper AGENT START [--live] [--json]")
    detaching.add_argument("name", metavar="NAME", help="the server; with --helper: START")
    detaching.add_argument("start", metavar="START", nargs="?", help="the agent start (sandbox-ai list)")
    detaching.add_argument("-H", "--helper", metavar="AGENT", choices=["claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode"], help="detach from this agent's helper start instead of NAME's start")
    detaching.add_argument("-l", "--live", action="store_true",
                           help="close its relay in the running sandbox now (the agent's connections to it end)")
    detaching.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    checking = commands.add_parser(
        "check", help="Start each server as a start would and ask it for its tools: ok, or why",
        description="Check MCP servers the way a start uses them: each is started as a start starts it (its "
                    "definition, limits, folder defaults and VPN; servers bound to the start's workspace get an "
                    "empty one), answers MCP initialize and tools/list through the same bridge an agent's connection "
                    "takes, and is stopped again if the check started it. One line per server: ok, or the reason and "
                    "the fix. The exit status is 1 when one failed.")
    checking.add_argument("names", nargs="*", metavar="NAME", help="the servers to check (default with --all: every "
                                                                  "defined one)")
    checking.add_argument("-a", "--all", action="store_true", help="every defined server")
    checking.add_argument("-b", "--backend", choices=["podman", "bwrap"], default="podman",
                          help="the sandbox backend to start them with: podman or bwrap")
    checking.add_argument("-v", "--vpn", metavar="PROFILE", help="put this VPN (or Tor) profile in front of each "
                                                                "server that reaches the network")
    checking.add_argument("-t", "--timeout", type=int, default=CHECK_SECONDS, metavar="SECONDS",
                          help=f"how long each server has to start and answer (default {CHECK_SECONDS})")
    checking.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    selftesting = commands.add_parser(
        "selftest", help="Start each server for real and speak MCP to it: ok, or why and the fix",
        description="The real test of MCP servers on this host: each is started as a start starts it (prerequisites "
                    "such as nft and nsenter, its image by its pinned digest, its rules and folders; a folder bound to "
                    "the start's workspace gets an empty temporary one), answers MCP initialize and tools/list "
                    "(and the catalog's own smoke calls when this host has the catalog checkout), and is stopped "
                    "again if the test started it; a running one is only asked for its tools. Nothing is asked and "
                    "nothing new opened. One result per server: ok (tools, seconds) or the reason and the fix. The "
                    "exit status is 0 only if every server passed.")
    selftesting.add_argument("names", nargs="*", metavar="NAME", help="the servers to test (default: every defined one)")
    selftesting.add_argument("-b", "--backend", choices=["podman", "bwrap"], default="podman",
                             help="the sandbox backend to start them with: podman or bwrap")
    selftesting.add_argument("-t", "--timeout", type=int, default=SELFTEST_SECONDS, metavar="SECONDS",
                             help=f"how long each server has in all (default {SELFTEST_SECONDS})")
    selftesting.add_argument("-j", "--json", action="store_true",
                             help='print [{"name", "ok", "seconds", "tools", "reason", "fix"}] (for programs)')
    allowing = commands.add_parser(
        "allow", help="Release a target for a running server now (--keep: every start too)",
        description="Open a target for the running server NAME (and its instances) now: its connections and the next "
                    "ones reach it within a second, until it stops. --keep keeps it in its definition for every later "
                    "start. Never a cloud's metadata service; refused while a start it serves runs in the security "
                    "modes high or paranoid. What its rules refused, and the command that opens it: sandbox-ai mcp "
                    "show NAME, sandbox-ai logs.")
    allowing.add_argument("name", metavar="NAME")
    allowing.add_argument("-at", "--allow-tcp", action=ListAppend, default=[], metavar="IP:PORT",
                          help="An address and TCP port (192.168.1.33:27042, [fd00::7]:8080); repeatable")
    allowing.add_argument("-ap", "--allow-private", action=ListAppend, default=[], metavar="CIDR",
                          help="A network (192.168.1.0/24; an address: 192.168.1.33/32); repeatable")
    allowing.add_argument("-ah", "--allow-host", action=ListAppend, default=[], metavar="NAME:PORT",
                          help="A name and TCP port (gitea.example.org:443): looked up now and pinned, an answer in "
                               "your network too; repeatable")
    allowing.add_argument("-k", "--keep", action="store_true",
                          help="Also keep it in its definition (sandbox-ai mcp set): every later start reaches it")
    allowing.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    changing = commands.add_parser("change", help="An attached server's limits and folders for a running start, now",
                                   description=change_module().DESCRIPTION)
    change_module().add_arguments(changing)
    logging = commands.add_parser(
        "logs", help="What went wrong: its error output, failed calls, ends, refusals",
        description="Server NAME's logs in one place, for it and each of its instances (NAME.HASH): the newest lines "
                    "of its supervisor.log (its sandbox's starts and ends and the server's own error output, each "
                    "line marked mcp-server:), its failed tool calls with their error text and its ends by itself "
                    "(mcp-calls.jsonl), the connections its rules refused (egress-refused.jsonl) and its last "
                    "failure; each file's path (every call, not only the failed ones, is in its mcp-calls.jsonl).")
    logging.add_argument("name", metavar="NAME")
    logging.add_argument("-n", "--lines", type=int, default=LOGS_LINES, metavar="N",
                         help=f"the newest N lines of its supervisor.log (default {LOGS_LINES}; 0: none)")
    logging.add_argument("-f", "--follow", action="store_true",
                         help="then go on printing what its supervisor.log gets (Ctrl+C ends it)")
    logging.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    exchanging = commands.add_parser(
        "exchange", help="A session's MCP folders (exchange, empty): where, how big; --empty empties one",
        description="The folders sandbox-ai makes for a session's MCP servers: the exchange folder (the server's /work, "
                    "the agent's /mcp/NAME) and the empty one (only the server's). Their size, and the free space of "
                    "their disk; with --empty one is emptied (the folder stays). They go with the session.")
    exchanging.add_argument("start", nargs="?", metavar="START", help="only this start's (sandbox-ai list)")
    exchanging.add_argument("server", nargs="?", metavar="NAME", help="only this server's")
    exchanging.add_argument("-e", "--empty", action="store_true", help="empty the folder of START's server NAME now")
    exchanging.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    showing = commands.add_parser("show", help="One server: what it is, its folders, network, limits, variables")
    showing.add_argument("name")
    showing.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    commands.add_parser("stop", help="Stop a server sandbox: all of its instances (NAME.HASH: that one)").add_argument(
        "name")
    setting = commands.add_parser("set", help="change a server of yours (mcp.json)",
                                         description="Change a server of yours (mcp.json): its limits for every "
                                                     "start, its network, folders, variables, VPN; checked as add "
                                                     "checks them.")
    setting.add_argument("name")
    setting.add_argument("-M", "--memory", metavar="SIZE", help="Memory limit, e.g. 2g; default: back to the default")
    setting.add_argument("-C", "--cpus", metavar="N", help="CPU limit, e.g. 2 or 1.5; default: back to the default")
    setting.add_argument("-p", "--pids", metavar="N", help="Process limit, 16-4096; default: back to the default")
    setting.add_argument("-t", "--tmp", metavar="SIZE",
                         help="Size of its /tmp, e.g. 1g (memory: at most the memory limit); default: back to 64m")
    setting.add_argument("-R", "--recommended", action="store_true",
                         help="The limits its catalog entry recommends (those given here win)")
    setting.add_argument("-n", "--network", choices=NetworkChoices((*NETWORK_WORDS.values(), SESSION_WORD)),
                         help="the network of the server: egress-all (your default mcp_egress_default: what its "
                              "session's agent may reach, a question for the rest, or the whole internet), session "
                              "(that, whatever your default says), internet (the whole internet, whatever the session "
                              "allows: a warning), "
                              "allowlist (only the hosts its catalog entry declares), lan (the internet and your local "
                              "network: a warning), targets (only what you release: --allow-tcp, --allow-private, "
                              "--allow-host) or offline; none and full, their older names, are taken too")
    setting.add_argument("--tls-check", choices=tuple(TLS_CHECK_WORDS), metavar="on|off|default",
                         help="the TLS name check of this server's connections (egress-all or session): on - they must name "
                              "(SNI, or a plain request's Host) a host its session allows, else refused and asked; off; default: "
                              "your default mcp_tls_check (off)")
    setting.add_argument("-ap", "--allow-private", action=ListAppend, metavar="CIDR",
                         help="A network of yours the server may reach too (192.168.1.0/24; a warning), all of them; "
                              "one or more, separated by commas or spaces; repeatable")
    setting.add_argument("-at", "--allow-tcp", action=ListAppend, metavar="IP:PORT",
                         help="An address and TCP port of your network it may reach too (192.168.1.20:8080, "
                              "[fd00::7]:8080; a warning), all of them; one or more, separated by commas or spaces; "
                              "repeatable")
    setting.add_argument("-ah", "--allow-host", action=ListAppend, metavar="NAME:PORT",
                         help="A targets server's target by name (gitea.example.org:443): looked up when each "
                              "connection begins and pinned, an answer in your network too; all of them; one or more, "
                              "separated by commas or spaces; repeatable")
    setting.add_argument("--allow-given", dest="allow_given", action="store_const", const="yes",
                         help="Release the target named by a variable you give it (-e GITEA_HOST=...) without "
                              "asking (a targets server)")
    setting.add_argument("--no-allow-given", dest="allow_given", action="store_const", const="no",
                         help="Do not propose the target named by a variable you give it")
    setting.add_argument("--no-allow", action="store_true",
                         help="None of your network again (takes --allow-private, --allow-tcp and --allow-host away)")
    setting.add_argument("-m", "--mount", action="append", metavar="TARGET=HOST[:ro|rw]",
                         help="The folders (TARGET: in the server's container, of those its catalog entry takes; "
                              "HOST: a folder on this machine, a writable one is created; held to the host-path "
                              "policy of its start); one left out gets its default (/work the start's workspace, any "
                              "other one a folder of the server's own; HOST default: back to it); repeatable")
    setting.add_argument("--no-mounts", action="store_true", help="No folders (not even their defaults)")
    setting.add_argument("-e", "--env", action="append", metavar="NAME[=VALUE|@SECRET]",
                         help="The variables, all of them: NAME (your environment's, else the secret NAME), "
                              "NAME=VALUE (a value that is no secret, kept in the definition) or NAME@SECRET (that "
                              "secret of sandbox-ai secrets); repeatable")
    setting.add_argument("--no-env", action="store_true", help="No variables")
    setting.add_argument("-v", "--vpn", metavar="PROFILE", help="Its network only through this VPN profile")
    setting.add_argument("--no-vpn", action="store_true", help="No VPN of its own")
    setting.add_argument("-T", "--tool-timeout", metavar="SECONDS",
                         help="How long an agent waits for one call of it, 10-3600 seconds (a server whose commands "
                              "run long); default: back to sandbox-ai's (660)")
    setting.add_argument("-s", "--stop", action="store_true",
                         help="Stop its running instances now: the next start that uses it starts it with the change")
    setting.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    updating = commands.add_parser("update", help="take the newer image a server's catalog pins (signature checked)",
                                   description="Your servers whose catalog pins a newer image than they run (a "
                                               "definition keeps the digest it was added with) get it: the catalog "
                                               "read now, its signature checked as mcp add checks it, the image "
                                               "pulled by its digest; their folders, variables, limits, network and "
                                               "VPN stay. Asked first.")
    updating.add_argument("names", nargs="*", metavar="NAME", help="these servers (default: every server of yours "
                                                                     "from a catalog)")
    updating.add_argument("--check", action="store_true", help="only say which have a newer image; change nothing")
    updating.add_argument("-y", "--yes", action="store_true", help="without the question (scripts)")
    updating.add_argument("-N", "--no-pull", action="store_true", help="do not pull the new image (it is there)")
    updating.add_argument("-U", "--unsigned", action="store_true",
                          help="a server added unsigned: take its unsigned catalog's image (never in the security "
                               "modes high and paranoid)")
    updating.add_argument("--mode", choices=["lax", "low", "medium", "high", "paranoid"],
                          help="the security mode it is judged in (default: your defaults' mode, else medium)")
    updating.add_argument("-c", "--catalog", action="append", default=[], metavar="FILE_OR_URL",
                          help="read this catalog instead of each server's own; repeatable")
    updating.add_argument("-s", "--stop", action="store_true",
                          help="stop their running instances now: the next start that uses them starts the new image")
    updating.add_argument("-r", "--restart", action="store_true",
                          help="restart their running instances now with the new image: the starts they serve reach "
                               "it at their next connection (their open MCP connections end)")
    restarting = commands.add_parser("restart", help="Restart a server's running instances (after mcp update)",
                                     description="Each running instance of the server is stopped and started again "
                                                 "as it was started (its start's options, its VPN), under its own "
                                                 "name: the starts it serves reach what its definition names now "
                                                 "with their next connection; their open MCP connections end.")
    restarting.add_argument("name", metavar="NAME")
    restarting.add_argument("-o", "--older", action="store_true",
                            help="only the instances that run an older image than its definition names")
    restarting.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    updating.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    catalog = commands.add_parser("catalog", help="Servers of the MCP catalogs (sandbox-ai-mcp, axross-mcp-hub)")
    catalog.add_argument("-c", "--catalog", action="append", default=[], metavar="FILE_OR_URL",
                         help="Read this catalog instead of the default ones; repeatable")
    catalog.add_argument("-j", "--json", action="store_true",
                         help="{entries: [...], problems: [...]}: each entry with the variables its catalog declares")
    added = commands.add_parser("add", help="Add a catalog server: pull its image by digest, write its definition")
    added.add_argument("name", help="Catalog entry, e.g. duckduckgo or hub:binwalk")
    added.add_argument("-a", "--as", dest="local", metavar="NAME", help="Name for --mcp (default: the entry's)")
    added.add_argument("-m", "--mount", action="append", default=[], metavar="TARGET=HOST[:ro|rw]",
                       help="A folder of the server (TARGET: in its container, one its catalog entry takes - "
                            "exiftool's and binwalk's /work, engram's and memory's data; HOST: a folder on this "
                            "machine, a writable one is created); held to the host-path policy of its start before "
                            "anything is pulled (not HOME itself, nothing of sandbox-ai's own); repeatable. A folder "
                            "left out gets its default: /work the workspace of the start that uses the server, any "
                            "other one a folder of the server's own (HOST default: that default)")
    added.add_argument("-e", "--env", action="append", default=[], metavar="NAME[=VALUE|@SECRET]",
                       help="A variable of the entry: NAME passes your environment's NAME, else the secret NAME "
                            "(required where the entry requires it, else only where there is one); NAME=VALUE keeps a "
                            "value that is no secret in the definition (ALLOW_PRIVATE_TARGETS=1; never a secret's); "
                            "NAME@SECRET takes the secret SECRET of sandbox-ai secrets; repeatable")
    added.add_argument("-n", "--network", choices=NetworkChoices((*NETWORK_WORDS.values(), SESSION_WORD)),
                       help="Override the entry's network: egress-all (your default mcp_egress_default: what its "
                            "session's agent may reach, a question for the rest, or the whole internet), session "
                            "(that, whatever your default says), internet (the whole internet: a warning), "
                            "allowlist (only the hosts its entry declares: the default of such an entry), lan (the "
                            "internet and your local network: a warning), targets (only what you release: the "
                            "default of a server whose target is yours - frida, gitea, grafana, kubernetes, imap, "
                            "burp) or offline; none and full, their older names, are taken too")
    added.add_argument("--tls-check", choices=tuple(TLS_CHECK_WORDS), metavar="on|off|default",
                       help="the TLS name check of this server's connections (egress-all or session): on - they must name "
                            "(SNI, or a plain request's Host) a host its session allows, else refused and asked; off; default: "
                            "your default mcp_tls_check (off)")
    added.add_argument("-ap", "--allow-private", action=ListAppend, default=[], metavar="CIDR",
                       help="A network of yours it may reach too, e.g. 192.168.1.0/24 (a warning); one or more, "
                            "separated by commas or spaces; repeatable")
    added.add_argument("-at", "--allow-tcp", action=ListAppend, default=[], metavar="IP:PORT",
                       help="An address and TCP port of your network it may reach too, e.g. 192.168.1.20:8080 "
                            "(SearXNG on your LAN; a warning); one or more, separated by commas or spaces; "
                            "repeatable")
    added.add_argument("-ah", "--allow-host", action=ListAppend, default=[], metavar="NAME:PORT",
                       help="A targets server's target by name, e.g. gitea.example.org:443: looked up when each "
                            "connection begins and pinned (an answer in your network too); one or more, separated "
                            "by commas or spaces; repeatable")
    added.add_argument("--allow-given", dest="allow_given", action="store_const", const="yes",
                       help="Release the target named by a variable you give it (-e GITEA_HOST=...) without asking "
                            "(a targets server: frida, gitea, grafana, imap); on a terminal it is asked, without one "
                            "the command is said")
    added.add_argument("--no-allow-given", dest="allow_given", action="store_const", const="no",
                       help="Do not propose the target named by a variable you give it")
    added.add_argument("-M", "--memory", metavar="SIZE", help="Memory limit, e.g. 2g (default 512m)")
    added.add_argument("-C", "--cpus", metavar="N",
                       help="CPU limit of each connection's container, e.g. 2 or 1.5 (default: half this host's CPUs)")
    added.add_argument("-p", "--pids", type=int, metavar="N", help="Process limit (default 128)")
    added.add_argument("-t", "--tmp", metavar="SIZE",
                       help="Size of its /tmp, e.g. 1g (default 64m; memory, so at most the memory limit)")
    added.add_argument("-c", "--catalog", action="append", default=[], metavar="FILE_OR_URL", help="also read this catalog (a file or an https URL; repeatable)")
    added.add_argument("-N", "--no-pull", action="store_true", help="Do not pull the image (it is there already)")
    added.add_argument("-b", "--backend", choices=["podman", "bwrap", "both"],
                       help="Podman (the image), Bubblewrap (the image's rootfs, checked and unpacked) or both; "
                            "default: Podman when it is there")
    added.add_argument("-U", "--unsigned", action="store_true",
                       help="Take an entry whose catalog is not signed by a trusted key (sandbox/mcp-signers); a "
                            "signature that does not verify is refused anyway")
    added.add_argument("-v", "--vpn", metavar="PROFILE",
                       help="Its network only through this VPN profile, with a kill switch (a server with network)")
    added.add_argument("--burp-mode", choices=list(burp_module().MODES),
                       help="The catalog's burp: host (the default: your own Burp, Community or Professional, loads "
                            "the extension jar - sandbox-ai mcp burp extension - and is reached on 127.0.0.1:9876 from "
                            "this host, never from an agent's sandbox) or container (your Burp jar runs headless in the "
                            "server's container: --burp-jar)")
    added.add_argument("--burp-url", metavar="URL",
                       help="Host mode: your Burp's MCP endpoint if not http://127.0.0.1:9876/mcp (this host's "
                            "loopback only)")
    added.add_argument("--burp-jar", metavar="PATH",
                       help="Container mode: your Burp jar (Community or Professional, PortSwigger's JAR download; "
                            "never passed on): linked into the server's own folder, its SHA-256 recorded and checked "
                            "before every start")
    added.add_argument("--burp-edition", choices=list(burp_module().EDITIONS),
                       help="Container mode: the edition of the jar (default: from its name); professional needs your "
                            "licence key as the secret BURP_LICENSE, activated online once in the container")
    added.add_argument("--endpoint", metavar="URL",
                       help="An endpoint entry (its server runs on a machine of yours: x64dbg in your Windows VM): "
                            "its MCP endpoint, http://ADDRESS:PORT/ - the machine's host-only address as digits (a "
                            "private address, never 0.0.0.0 or a public one); the relay alone reaches it")
    added.add_argument("--endpoint-token", metavar="SECRET",
                       help="An endpoint entry: the sandbox-ai secret with its token (default: the entry's, x64dbg: "
                            "X64DBG_TOKEN; sandbox-ai secrets set NAME), sent by the relay as the Bearer token - the "
                            "agent never sees it")
    added.add_argument("-B", "--build", action="store_true",
                       help="An entry with no signed image yet (not published): build it here with Podman from its "
                            "reviewed source - the catalog's repository at the catalog's exact commit, servers/NAME, "
                            "as its CI builds it - check it with its smoke test, and add it UNSIGNED (built here, not "
                            "signed). Asked first, naming the commit and the source archive's SHA-256")
    added.add_argument("--build-plan", action="store_true",
                       help="What --build would build (catalog, repository, commit, the source archive's SHA-256, the "
                            "question) as JSON; nothing is built")
    added.add_argument("--commit", metavar="SHA",
                       help="With --build: only this commit (the one asked about); refused when the catalog is at "
                            "another one now")
    added.add_argument("--source-sha256", metavar="HEX",
                       help="With --build: only a source archive of this SHA-256 (the one asked about)")
    added.add_argument("-y", "--yes", action="store_true",
                       help="With --build: build without the question (asked already: give --commit and "
                            "--source-sha256 of what was asked)")
    added.add_argument("--accept-terms", action="store_true",
                       help="An entry whose license has terms to accept (CodeQL: GitHub's CodeQL Terms; sandbox-ai mcp "
                            "catalog --json shows them): you have read them and accept - kept once for your user "
                            "(~/.config/sandbox-ai/mcp-terms.json), the server is given the variable its entry names "
                            "(--env CODEQL_TERMS_ACCEPTED=1 says the same). Without it the terms are shown and asked "
                            "on a terminal; elsewhere the command is refused")
    burping = commands.add_parser("burp", help="Burp Suite: its extension jar, its endpoint checked",
                                  description="The catalog's burp (sandbox-ai mcp add burp): host mode reaches the "
                                              "MCP extension in your own Burp from this host, container mode runs "
                                              "your Burp jar headless in the server's container.")
    burp_commands = burping.add_subparsers(dest="burp_command", metavar="COMMAND", required=True)
    for command, text in (("extension", "write the extension jar of the server's signed image for your Burp (sandbox-ai's "
                                        "data folder, burp/burp-mcp-all.jar) and show its path and SHA-256"),
                          ("check", "host mode: does Burp's MCP extension answer on its endpoint, with how many tools, "
                                    "Community or Professional (kept in the definition); a bind address other than "
                                    "loopback is warned about")):
        burp_command = burp_commands.add_parser(command, help=text, description=text[0].upper() + text[1:] + ".")
        burp_command.add_argument("-a", "--as", dest="local", default="burp", metavar="NAME",
                                  help="the server's name (default burp)")
        burp_command.add_argument("-j", "--json", action="store_true", help="the result as JSON")
    endpointing = commands.add_parser("endpoint", help="a server on a machine of yours (x64dbg): its files, its check",
                                      description="An endpoint entry's server (sandbox-ai mcp add x64dbg --endpoint "
                                                  "URL) runs on a machine of yours - x64dbg in your Windows VM - and "
                                                  "is reached by the relay at its address.")
    endpointing.add_argument("name", metavar="NAME", help="the server's name (x64dbg)")
    endpoint_commands = endpointing.add_subparsers(dest="endpoint_command", metavar="COMMAND", required=True)
    for command, text in (("files", "write the files its signed image carries for that machine (x64dbg: the plugin "
                                    ".dp64 and .dp32; default: sandbox-ai's data folder, endpoints/NAME/), each checked "
                                    "against its SHA-256, and show the steps there"),
                          ("check", "does it answer at its endpoint (initialize, tools/list, with its token): its "
                                    "name, its tools (kept in the definition)")):
        endpoint_command = endpoint_commands.add_parser(command, help=text, description=text[0].upper() + text[1:] + ".")
        endpoint_command.add_argument("-j", "--json", action="store_true", help="the result as JSON")
        if command == "files":
            endpoint_command.add_argument("-o", "--out", metavar="DIR", help="write them here instead")
    exporting = commands.add_parser("export", help="what a server of yours is, for another host (no secret's value)",
                                    description="What the server NAME of your mcp.json is, as another host needs to "
                                                "know it (mcp import, mcp copy): a catalog server's entry and the "
                                                "choices you made, a server of your own's definition; the names of the "
                                                "secrets it uses, never a value; its host folders; its image.")
    exporting.add_argument("name")
    exporting.add_argument("-j", "--json", action="store_true", help="the document (what mcp import reads)")
    exporting.add_argument("--image", action="store_true",
                           help="its Podman image as podman save writes it, on standard output (mcp copy "
                                "--copy-image)")

    def resolving(command):
        command.add_argument("-a", "--as", dest="as_name", metavar="NEWNAME", help="under this name there")
        command.add_argument("--replace", action="store_true",
                             help="replace a server of that name there (asked first; --yes when nothing can ask)")
        command.add_argument("-y", "--yes", action="store_true", help="with --replace: without asking")
        command.add_argument("-P", "--path", action="append", default=[], metavar="OLD=NEW",
                             help="the source's folder OLD is NEW there (NEW=OLD keeps it; @workspace: the "
                                  "workspace of the start that uses it); a folder of the source is never mounted "
                                  "there unasked; repeatable")
        command.add_argument("-D", "--drop-path", action="append", default=[], metavar="OLD",
                             help="the source's folder OLD is a path of that machine, which means nothing there: "
                                  "the server's default folder there instead (/work: the start's workspace; any "
                                  "other: a folder of its own made there, new and empty); a command server's option "
                                  "naming OLD is left out; repeatable")
        command.add_argument("--secrets-later", action="store_true",
                             help="copied although a secret it uses is missing there (keep it before it starts)")
        command.add_argument("--pull-image", action="store_true",
                             help="a server of your own whose image is not there: Podman pulls it there by its digest")
        command.add_argument("--no-vpn", action="store_true", help="without the VPN profile it is behind")
        command.add_argument("-U", "--unsigned", action="store_true",
                             help="a catalog server its source took unsigned: take it unsigned there too")
        command.add_argument("--current-pin", action="store_true",
                             help="a catalog server: the image the catalog there pins, where it pins another")
        command.add_argument("-c", "--catalog", action="append", default=[], metavar="FILE_OR_URL",
                             help="the catalog to read there for a catalog server (default: the one it came from)")
        command.add_argument("-n", "--dry-run", action="store_true", help="say what would be done; change nothing")
        command.add_argument("-j", "--json", action="store_true", help="print the result as JSON (for programs)")
    importing = commands.add_parser("import", help="take in a server another host exported (checked as add checks)",
                                    description="Take in the server of an export (sandbox-ai mcp export NAME --json "
                                                "on another host): a catalog server is added from the catalog as "
                                                "this host reads it (its signature checked here), a server of your "
                                                "own's definition is checked as mcp.json is. What this host cannot "
                                                "take as it is - a name it has, a secret it lacks, a folder of the "
                                                "source, an image it lacks, a VPN profile it lacks - is said with "
                                                "how to resolve it, and nothing is written.")
    importing.add_argument("file", metavar="FILE", help="the export (- reads standard input)")
    resolving(importing)
    copying = commands.add_parser("copy", help="copy servers from one host to another (sandbox-ai hosts)",
                                  description="Copy MCP servers from one host to another (sandbox-ai hosts; local: "
                                              "this machine): each exported there (mcp export), checked on the "
                                              "target (mcp import --dry-run: every problem of every server said, "
                                              "nothing written while there is one), then imported there. A catalog "
                                              "server is added from its catalog there (the same pinned image), never "
                                              "copied raw; secrets travel by name only.")
    copying.add_argument("names", nargs="+", metavar="NAME", help="servers of the source host (mcp list there)")
    copying.add_argument("-f", "--from", dest="source", required=True, metavar="HOST",
                         help="the host they are on (local: this machine)")
    copying.add_argument("-t", "--to", dest="target", required=True, metavar="HOST",
                         help="the host to copy them to (local: this machine)")
    copying.add_argument("--attach", metavar="RUN",
                         help="then attach them to this running start of the target (mcp attach --live there)")
    copying.add_argument("--copy-image", action="store_true",
                         help="a server of your own whose image the target lacks: sent from the source (podman save "
                              "| podman load, its size said); used only if it keeps its pinned digest there")
    resolving(copying)
    loading = commands.add_parser("image-load", help="load a server's image from standard input (mcp copy)",
                                  description="Load an image archive from standard input into Podman (what mcp copy "
                                              "--copy-image sends); it counts only when Podman then has REF, the "
                                              "server's pinned image.")
    loading.add_argument("ref", metavar="REF", help="REGISTRY/PATH@sha256:DIGEST")
    return parser


def cli(argv):
    a = parser().parse_args(argv)
    if a.command == "tools":  # mcp_pins.py, with the same options
        return pins_module().main(list(argv[1:]))
    if a.command == "change":  # mcp_change.py, with the same options
        return change_module().main(list(argv[argv.index("change") + 1:]))
    if a.command in ("export", "import", "copy", "image-load"):
        copier = copy_module()
        if a.command == "export":
            if a.image:
                return copier.save_image(a.name)
            document = copier.export(a.name)
            print(json.dumps(document, indent=2) if a.json else copier.export_text(document))
            return 0
        if a.command == "import":
            return copier.import_main(a)
        if a.command == "copy":
            return copier.copy_main(a)
        return copier.load_image(a.ref, out=lambda text: print(text, file=sys.stderr))
    if a.command == "burp":
        return burp_cli(a)
    if a.command == "endpoint":
        return endpoint_cli(a)
    if a.command in ("catalog", "add"):
        sources = [(f"c{index}", value) for index, value in enumerate(a.catalog)] or None
    if a.command == "catalog":
        entries, problems = catalog_entries(sources)
        if a.json:
            print(json.dumps({"entries": [catalog_json(prefix, entry) for prefix, entry in
                                          sorted(entries, key=lambda pe: (pe[0], str(pe[1].get("name"))))],
                              "problems": [shown_text(str(problem))[:600] for problem in problems]},
                             indent=2))
            return 0
        for problem in problems:
            print(f"sandbox-ai mcp: catalog not read: {problem}", file=sys.stderr)
        for prefix, entry in sorted(entries, key=lambda pe: (pe[0], str(pe[1].get("name")))):
            signature = entry.get("_signature") or {}
            state = ("" if entry.get("digest") else "  (not published yet)") + (
                "  signed" if signature.get("state") == "good" else "  SIGNATURE BAD" if signature.get("state") == "bad"
                else "  unsigned")
            network = ("targets" if network_value(entry.get("network")) == "full" and own_target_entry(entry) else
                       str(network_word(network_value(entry.get("network", "none"))))) + (
                f" {','.join(entry.get('hosts', []))}" if entry.get("hosts") else "")
            # One line per entry, whatever a catalog holds: its texts printable (a newline in an unsigned
            # catalog's title would otherwise forge another, "signed" row for the readers of these lines).
            def shown(text):
                return shown_text(" ".join(str(text).split()))
            print(f"{shown(prefix)}:{shown(str(entry.get('name')))}  [{shown(network)}]  "
                  f"{shown(str(entry.get('title', '')))}{state}")
        return 0
    if a.command == "add" and (a.build or a.build_plan):
        return build_cli(a, sources)
    if a.command == "add":
        for option, given in (("--commit", a.commit), ("--source-sha256", a.source_sha256), ("--yes", a.yes)):
            if given:
                raise ValueError(f"{option} is for --build")
        try:
            given = {"mode": a.burp_mode, "url": a.burp_url, "jar": a.burp_jar, "edition": a.burp_edition}
            endpoint = {key: value for key, value in (("url", a.endpoint), ("token_secret", a.endpoint_token)) if value}
            add(a.name, a.local, a.mount, a.env, a.network, a.memory, a.pids, sources, pull=not a.no_pull, vpn=a.vpn,
                unsigned=a.unsigned, backend=a.backend, cpus=a.cpus, tmp=a.tmp, allow_private=a.allow_private,
                allow_tcp=a.allow_tcp, burp={k: v for k, v in given.items() if v} if any(given.values()) else None,
                endpoint=endpoint or None, allow_hosts=a.allow_host, allow_given=a.allow_given,
                accept_terms=a.accept_terms, confirm_terms=terms_module().terminal_question,
                tls_check=TLS_CHECK_WORDS[a.tls_check] if a.tls_check else None)
        except subprocess.CalledProcessError as exc:
            # Its image could not be pulled (its last lines are said above): nothing is added - a message, never a
            # traceback (the app's Preparing tab shows this).
            local = a.local or str(a.name).rpartition(":")[2]
            print(f"sandbox-ai mcp: {shown_text(local)} is not added: pulling its image failed (exit status "
                  f"{exc.returncode}); check the network and Podman (sandbox-ai doctor), then add it again",
                  file=sys.stderr)
            return 1
        return 0
    if a.command == "update":
        say = (lambda text: print(text, file=sys.stderr)) if a.json else print
        result = update_servers(a.names, check=a.check, yes=a.yes, pull=not a.no_pull, unsigned=a.unsigned,
                                mode=a.mode or configured_mode(), stop_running=a.stop, out=say,
                                catalogs=[(f"c{index}", source) for index, source in enumerate(a.catalog)] or None,
                                restart=a.restart)
        if a.json:
            print(json.dumps(result, indent=2))
        return 0
    if a.command == "restart":
        say = (lambda text: print(text, file=sys.stderr)) if a.json else print
        result = restart_instances(a.name, out=say, only_older=a.older)
        if a.json:
            print(json.dumps(result, indent=2))
        return 1 if result["not_restarted"] else 0
    if a.command == "set":
        result = set_server(a.name, set_changes(a), stop_running=a.stop,
                            out=(lambda text: print(text, file=sys.stderr)) if a.json else print,
                            allow_given=a.allow_given)
        if a.json:
            print(json.dumps(result, indent=2))
        return 0
    if a.command == "list":
        try:
            served = serving()
        except (OSError, ValueError) as exc:  # the starts could not be read: the servers are listed anyway
            print(f"sandbox-ai mcp: the starts they serve are unknown: {exc}", file=sys.stderr)
            served = {}
        found = server_list(served)
        if a.json:
            print(json.dumps(found, indent=2))
            return 0
        printable = shown_text
        rows = [["NAME", "STATUS", "LIMITS", "SERVES", "CATALOG", "COMMAND"]]
        notes = []
        for e in found:
            rows.append([e["name"], e["status"] + (" (older image)" if e.get("older") else "")
                         + (" (!)" if e["last_problem"] else ""),
                         limits_text(e["limits"]) + (" (below its catalog's)" if e["below_recommended"] else ""),
                         printable(", ".join(e["serves"]) or "-"),
                         printable(e["catalog"] + (", built here, not signed" if e.get("built") else
                                                   {True: ", signed", False: ", unsigned", None: ""}[e["signed"]])),
                         printable(e["command"])])
            if e["below_recommended"]:
                notes.append(f"{e['name']}: below the limits its catalog recommends ({limits_text(e['below_recommended'])})"
                             f": sandbox-ai mcp set {e['name']} --recommended")
            for i in e["instances"]:
                if i.get("leftover"):
                    notes.append(printable(f"{i['instance']}: {i['leftover']}; sandbox-ai mcp stop {i['instance']} "
                                           "ends it (sandbox-ai gc ends all of them)"))
            if e.get("newer"):
                notes.append(printable(newer_text(e["name"], e["newer"])))
            if e.get("older"):
                notes.append(printable(older_text(e["name"], e["older"])))
            if e.get("egress_note"):
                notes.append(printable(f"{e['name']}: {e['egress_note']}"))
            if e.get("refused"):
                newest = e["refused"][-1]
                notes.append(printable(f"{e['name']}: its network rules refused {newest.get('address')}:"
                                       f"{newest.get('port')}/{newest.get('protocol')} at {newest.get('time')} ("
                                       f"{newest.get('why')})" + (f"; release it: {newest['release']}"
                                                                  if newest.get("release") else "")
                                       + f" - sandbox-ai mcp show {e['name']} lists the newest"))
            if e["last_problem"]:
                problem = e["last_problem"]
                notes.append(printable(f"{e['name']}: {problem.get('time')}: {problem.get('what')}: {problem.get('why')}"
                                       f". Fix: {problem.get('fix')}" + (f" (its log: {problem['log']})"
                                                                         if problem.get("log") else "")))
            # Its instances with limits or folders of their own (--mcp-limits, --mcp-mount), below it.
            rows += [[f"  {i['instance']}", i["status"], limits_text(i["limits"]), "-", "",
                      printable(", ".join([f"{m.get('target')}={m.get('host')}:{m.get('mode')}"
                                           for m in i.get("mounts") or [] if isinstance(m, dict)] + (
                          [f"linked to {i['linked'].get('service')}:{i['linked'].get('port')} of the run "
                           f"{i['linked'].get('run')}"] if isinstance(i.get("linked"), dict) else [])))]
                     for i in e["instances"] if i["instance"] != e["name"]]
        widths = [max(len(row[i]) for row in rows) for i in range(5)]
        for row in rows:
            print(("  ".join(cell.ljust(width) for cell, width in zip(row[:5], widths)) + f"  {row[5]}").rstrip())
        if notes:
            print()
            for note in notes:
                print(note)
        return 0
    if a.command == "exchange":
        return exchange_cli(a)
    if a.command == "show":
        return show(a.name, a.json)
    if a.command == "logs":
        if a.lines < 0:
            raise ValueError("--lines N: 0 or more")
        return logs(a.name, a.lines, a.follow, a.json)
    if a.command == "allow":
        result = allow_running(a.name, {"allow_tcp": a.allow_tcp, "allow_private": a.allow_private,
                                        "allow_hosts": a.allow_host}, keep=a.keep,
                               out=(lambda text: None) if a.json else print)
        if a.json:
            print(json.dumps(result, indent=2))
        return 0
    if a.command == "selftest":
        if not 5 <= a.timeout <= 3600:
            raise ValueError("--timeout must be 5 to 3600 seconds")
        rows = selftest_servers(a.names, a.timeout, out=(lambda text: print(text, file=sys.stderr)) if a.json
                                else print, backend=a.backend)
        if a.json:
            print(json.dumps(rows, indent=2))
        else:
            failed = [row["name"] for row in rows if not row["ok"]]
            print(f"{len(rows) - len(failed)} of {len(rows)} ok" + (f"; failed: {', '.join(failed)}" if failed else ""))
        return 1 if any(not row["ok"] for row in rows) else 0
    if a.command == "check":
        if bool(a.names) == a.all:
            raise ValueError("give the servers to check (NAME ...) or --all")
        if not 5 <= a.timeout <= 3600:
            raise ValueError("--timeout must be 5 to 3600 seconds")
        say = (lambda text: print(text, file=sys.stderr)) if a.json else print
        rows = check_servers(a.names, a.backend, a.vpn, a.timeout, out=say)
        if a.json:
            print(json.dumps(rows, indent=2))
        else:
            failed = [row["server"] for row in rows if row["result"] == "failed"]
            print(f"{len(rows) - len(failed)} of {len(rows)} ok" + (f"; failed: {', '.join(failed)}" if failed else ""))
        return 1 if any(row["result"] == "failed" for row in rows) else 0
    if a.command == "start" and a.for_start is None:
        if a.restart or a.json:
            raise ValueError("--restart and --json go with --for START")
        given = launcher().parse_args(["codex", "--backend", a.backend])
        given.mcp_workspace = None  # (no start's: a server bound to the start's workspace is refused, start_folders)
        if a.name in start_servers(given):
            # What an agent start with --mcp NAME checks first (its image there, its folders, policy, secrets):
            # "started" was said for a server whose every connection would then fail (its image never pulled).
            problems = [problem for problem in start_problems(given, [a.name])[0]  # (--vpn: in front of its own)
                        if not (a.vpn and problem.startswith(f"MCP server {a.name}: its VPN: "))]
            if problems:
                raise ValueError(problems_text(problems, f"the MCP server {a.name}"))
        ensure_running(a.name, given, a.vpn)
        claim_server(instance_of(given, a.name))  # (it runs already for a start: the person's word makes it theirs)
        return 0
    if a.command in ("attach", "detach"):
        if (a.start is None) != bool(a.helper):
            raise ValueError(f"give {'--helper AGENT START' if a.helper else 'NAME START'}")
        name, target = (None, a.name) if a.helper else (a.name, a.start)
        say = (lambda text: print(text, file=sys.stderr)) if a.json else print
        if a.command == "detach" or a.live:
            if a.command == "attach" and a.restart:
                raise ValueError("--live attaches without a restart; --restart restarts: choose one")
            mounts = [word for value in getattr(a, "mount", None) or [] for word in ("--mcp-mount", f"{name}:{value}")]
            result = (detach(name, target, a.helper, a.live, out=say) if a.command == "detach" else
                      attach_offered(lambda: attach_live(name, target, a.helper, out=say, extra=mounts),
                                     f"mcp attach {name}"))
            if a.json:
                print(json.dumps(result, indent=2))
            return 0
        if a.helper:
            # A helper joins a start that runs (--live), or comes with a new start; a stopped start keeps its options.
            raise ValueError(f"--helper AGENT joins a running start: sandbox-ai mcp attach --helper {a.helper} "
                             f"{shown_text(target)} --live while it runs; for a start that does not run, "
                             f"give --helper {a.helper} to a new start (its kept options stay as they are)")
        a.name, a.start = name, target
        if getattr(a, "mount", None):
            raise ValueError("--mount goes with --live (a start that does not run keeps what it has: sandbox-ai mcp "
                             "change NAME START --mount ... --keep, once it runs)")
    if a.command in ("start", "attach"):
        interactive = sys.stdin.isatty() and sys.stdout.isatty() and not a.json

        def ask(question):
            answer = input(f"{shown_text(question)} [y/N] ")
            return answer.strip().lower() in ("y", "yes", "j", "ja")
        say = (lambda text: print(text, file=sys.stderr)) if a.json else print
        if (a.again or a.again_only or a.no_again) and not a.restart:
            raise ValueError("--again, --again-only and --no-again answer the question of a restart: they go with "
                             "--restart")
        result = attach_offered(lambda: attach(a.name, a.for_start if a.command == "start" else a.start,
                                               restart=a.restart, start_server=a.command == "start",
                                               vpn=getattr(a, "vpn", None), ask=ask if interactive else None,
                                               out=say, again=starts_module().module("sessions").again_choice(a)),
                                f"mcp {a.command} {a.name}")
        if a.json:
            print(json.dumps(result, indent=2))
        return 0
    return stop(a.name)


# --- what ended a server's process: its container's out-of-memory kills, its process limit, a full /tmp -------------
#
# Each connection's container (or Bubblewrap scope) runs under `mcp.py --internal-watch DIR INSTANCE TMP -- COMMAND`:
# the command with its stdin and stdout as they are (the MCP connection), and beside it a look at the container's
# cgroup every WATCH_INTERVAL seconds - memory.events (oom_kill), pids.events (max) and memory.stat (shmem: the files
# of its tmpfs /tmp and /dev/shm). What it sees, and an exit that was not asked for, becomes a safeguards record in the
# instance's state directory (DIR/safeguards.jsonl: `sandbox-ai safeguards --all`, `mcp list`, the app's MCP page),
# with the reason and the fix - instead of the agent seeing only "crashed". A renderer the kernel killed inside a
# browser's container is seen even while the server runs on.

WATCH_INTERVAL = 2.0
WATCH_FILE = "safeguards.jsonl"
WATCH_KIND = "mcp-server"
CGROUP_ROOT = Path("/sys/fs/cgroup")
_safeguards = None


def safeguards_module():
    global _safeguards
    if _safeguards is None:
        spec = importlib.util.spec_from_file_location("safeguards_for_mcp", HERE / "safeguards.py")
        with LOADING:
            if _safeguards is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _safeguards = loaded
    return _safeguards


def process_cgroup(pid, proc=None, root=None):
    """The cgroup (v2) directory of process PID, or None: its container's scope (libpod-ID.scope, or a systemd-run
    scope run-*.scope) when it lies in one, never one of this host's own slices."""
    proc, root = proc or PROC, root or CGROUP_ROOT
    try:
        text = (Path(proc) / str(pid) / "cgroup").read_text()
    except OSError:
        return None
    for line in text.splitlines():
        if line.startswith("0::/"):
            path = Path(root) / line[4:]
            for candidate in (path, *path.parents):
                if candidate.name.endswith(".scope") and candidate.name.startswith(("libpod-", "run-")):
                    return candidate
                if candidate == Path(root):
                    break
    return None


def cgroup_counters(directory):
    """{"oom_kill", "pids_max", "shmem", "peak"} of the cgroup DIRECTORY (what it has; {} when it is gone)."""
    found = {}
    for name, key, field in (("memory.events", "oom_kill", "oom_kill"), ("pids.events", "pids_max", "max"),
                             ("memory.stat", "shmem", "shmem")):
        try:
            for line in (Path(directory) / name).read_text().splitlines():
                word, _, value = line.partition(" ")
                if word == field and value.strip().isdigit():
                    found[key] = int(value)
        except OSError:
            continue
    try:
        found["peak"] = int((Path(directory) / "memory.peak").read_text().strip())
    except (OSError, ValueError):
        pass
    return found


def mib_text(count):
    return f"{count / (1 << 20):.0f} MiB"


class ContainerWatch:
    """What happens to one connection's container (or scope): see the module's notes above (--internal-watch)."""

    def __init__(self, directory, instance, tmp, limits=None, clock=time.monotonic):
        self.directory, self.instance, self.tmp = Path(directory), instance, tmp
        self.limits = limits or {}
        self.server = server_of(instance)
        self.seen, self.cgroup, self.tmp_said, self.records = {}, None, False, []
        self.clock = clock

    def record(self, what, why, fix, details=None):
        S = safeguards_module()
        entry = S.record(WATCH_KIND, what, why, fix, run=f"mcp-{self.instance}", target=self.server,
                         details={"instance": self.instance, **(details or {})})
        self.records.append(entry)
        with contextlib.suppress(OSError):
            S.append(self.directory / WATCH_FILE, [entry])
        return entry

    def fix(self, key, value):
        option = {"memory": "--memory", "pids": "--pids", "tmp": "--tmp"}[key]
        return (f"sandbox-ai mcp set {self.server} {option} {value} (every start; the catalog's: --recommended), or for "
                f"one start --mcp-limits {self.server}:{key}={value} (the board: its MCP node)")

    def look(self, counters):
        """Compare COUNTERS (cgroup_counters) with the last look: new kills, the process limit hit, /tmp nearly full."""
        memory, pids = self.limits.get("memory", "?"), self.limits.get("pids", "?")
        kills = counters.get("oom_kill", 0) - self.seen.get("oom_kill", 0)
        if kills > 0:
            bigger = f"{2 * size_mib(memory) // 1024 or 1}g" if size_mib(memory) else "2g"
            self.record(f"out of memory: the kernel ended {kills} process{'es' if kills > 1 else ''} of MCP server "
                        f"{self.instance}", f"its memory limit {memory} is used up (a browser's renderer is the first "
                        "to go: its page crashes, the server says it crashed)" + (
                            f"; its /tmp holds {mib_text(counters['shmem'])} of it" if counters.get("shmem") else ""),
                        self.fix("memory", bigger), {"oom_kills": counters.get("oom_kill", 0), "memory": memory})
        hits = counters.get("pids_max", 0) - self.seen.get("pids_max", 0)
        if hits > 0:
            self.record(f"process limit: MCP server {self.instance} could not start a process or thread",
                        f"its process limit {pids} is reached ({hits} refusal{'s' if hits > 1 else ''}): a program "
                        "that cannot start a thread fails or crashes", self.fix("pids", 512 if str(pids) != "512" else 1024),
                        {"pids_refused": counters.get("pids_max", 0), "pids": pids})
        tmp = size_mib(self.tmp)
        if tmp and not self.tmp_said and counters.get("shmem", 0) >= tmp * (1 << 20) * 0.9:
            self.tmp_said = True
            self.record(f"/tmp full: MCP server {self.instance}'s /tmp ({self.tmp}) is nearly full",
                        f"its /tmp and shared memory hold {mib_text(counters['shmem'])} of {self.tmp}: a program "
                        "writing there (a browser's profile, cache, shared memory, screenshots) fails or crashes",
                        self.fix("tmp", f"{max(256, tmp * 4)}m"), {"shmem": counters["shmem"], "tmp": self.tmp})
        self.seen = {**self.seen, **{k: v for k, v in counters.items() if k in ("oom_kill", "pids_max")}}

    def log_fix(self):
        """Where the server's own output is, as a path that is there: its supervisor.log, else the newest part of it
        rotated away (supervisor.log.TIME[.gz]); else that it has none and why (never a path that is not there: the
        user's `cat .../mcp/binwalk/supervisor.log` said No such file or directory)."""
        log = self.directory / "supervisor.log"
        if log.is_file():
            return f"read the server's log: {log}"
        parts = sorted(self.directory.glob("supervisor.log.*"))
        if parts:
            return f"read the server's log: {parts[-1]} (the newest part kept)"
        space = statedirs_module().space(self.directory)
        return (f"its log was never written in {self.directory} (" + (statedirs_module().space_text(space) if space
                                                                     else "that folder cannot be read")
                + "); the launcher's own log: "
                + str(Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai"
                      / "launcher.log"))

    def ended(self, code, asked, said=""):
        """The command ended with CODE; ASKED: its end was asked for (the connection closed); SAID: the end of what it
        wrote to its error output (Podman's own error line). An end that was not asked for is recorded with what it
        means (137: SIGKILL, mostly the out-of-memory killer; 125: Podman did not start the container - its own line,
        and "no space left on device" named as a full file system)."""
        if asked or code == 0:
            return None
        killed = any(r["kind"] == WATCH_KIND and "out of memory" in r["what"] for r in self.records)
        lines = [line.strip() for line in str(said or "").splitlines() if line.strip()]
        line = next((x for x in reversed(lines) if x.lower().startswith("error")), lines[-1] if lines else "")
        line = shown_text(line)[-400:] if line else ""
        if code == 137:
            why = ("ended by SIGKILL (exit status 137): " + ("the kernel's out-of-memory killer (see above)" if killed
                   else f"most likely the out-of-memory killer, at its memory limit {self.limits.get('memory', '?')}"))
            fix = self.fix("memory", "2g")
        elif code == 125:
            full = "no space left on device" in line.lower() or "disk quota exceeded" in line.lower()
            why = ("podman could not start its container (exit status 125)" + (f": {line}" if line else "")
                   + ("; a file system Podman writes is full - its image store (podman info: GraphRoot) or its run "
                      "directory (RunRoot, under XDG_RUNTIME_DIR: a tmpfs mostly) - or out of inodes" if full else ""))
            fix = (("free space there (df -h and df -i on those folders; sandbox-ai gc --check shows what sandbox-ai "
                    "can free), then use the server again; ") if full else "") + self.log_fix()
        elif re.search(r"cgroup|cannot set limits|controller", line, re.IGNORECASE):
            # Podman (crun) refused a limit this host does not let it set: every connection ends so.
            why = f"podman could not start its container (exit status {code}): {line}"
            fix = ("this host does not let rootless Podman set that limit (sandbox-ai doctor shows the cgroup "
                   "delegation; `loginctl enable-linger` gives a systemd user session); sandbox-ai leaves out the "
                   "limits it knows are not enforced - check it with sandbox-ai mcp check " + self.server)
        else:
            why = f"it ended with exit status {code}" + (f": {line}" if line else "")
            fix = self.log_fix()
        return self.record(f"MCP server {self.instance}'s process ended while it was used", why, fix,
                           {"exit": code})


def container_pid(cidfile, run=None, wait=30.0, sleep=time.sleep):
    """The host PID of the container whose ID podman wrote into CIDFILE (podman inspect), or None."""
    run = run or (lambda command: subprocess.run(command, capture_output=True, text=True, timeout=30))
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        try:
            ident = Path(cidfile).read_text().strip()
        except OSError:
            ident = ""
        if re.fullmatch(r"[0-9a-f]{12,64}", ident):
            try:
                result = run(["podman", "inspect", "--format", "{{.State.Pid}}", ident])
            except (OSError, subprocess.SubprocessError):
                return None
            value = (result.stdout or "").strip()
            if result.returncode == 0 and value.isdigit() and int(value) > 0:
                return int(value)
        sleep(0.5)
    return None


def with_cidfile(command, cidfile):
    """(COMMAND with --cidfile=CIDFILE in its podman run line, CIDFILE), or (COMMAND, None) without one. The run line
    is the command itself, or behind a VPN the one vpn.py's guard runs (as podman create; the guard takes a --cidfile
    as it takes every option that chooses no network)."""
    at = next((index for index in range(len(command) - 1)
               if Path(command[index]).name == "podman" and command[index + 1] == "run"), None)
    if at is None:
        return list(command), None
    return [*command[:at + 2], f"--cidfile={cidfile}", *command[at + 2:]], cidfile


def watch_main(argv):
    """mcp.py --internal-watch DIR INSTANCE TMP MEMORY PIDS -- COMMAND: COMMAND (podman run ..., or the Bubblewrap
    scope's systemd-run) with this process's stdio, watched (ContainerWatch). Its exit status is COMMAND's."""
    if len(argv) < 7 or argv[5] != "--":
        print("usage: mcp.py --internal-watch DIR INSTANCE TMP MEMORY PIDS -- COMMAND", file=sys.stderr)
        return 2
    directory, instance, tmp, memory, pids, command = argv[0], argv[1], argv[2], argv[3], argv[4], argv[6:]
    watch = ContainerWatch(directory, instance, tmp, {"memory": memory, "pids": pids})
    folder = Path(directory) / "watch"
    command, cidfile = with_cidfile(command, folder / f"{os.getpid()}-{time.monotonic_ns()}.cid")
    if cidfile is not None:
        with contextlib.suppress(OSError):
            folder.mkdir(mode=0o700, exist_ok=True)
    # Its error output passed on as it comes (the server's log) and its end kept: Podman's own error line goes into
    # the record of an end that was not asked for (ContainerWatch.ended). Standard input and output stay the MCP
    # connection's.
    child = subprocess.Popen(command, stderr=subprocess.PIPE)
    tail = bytearray()

    def passing():
        while True:
            try:
                chunk = os.read(child.stderr.fileno(), 65536)
            except OSError:
                return
            if not chunk:
                return
            with contextlib.suppress(OSError):
                os.write(2, chunk)
            tail.extend(chunk)
            del tail[:-4096]
    passer = threading.Thread(target=passing, daemon=True, name="mcp-watch-stderr")
    passer.start()
    asked = []

    def forward(signum, _frame):
        asked.append(signum)
        with contextlib.suppress(OSError):
            child.send_signal(signum)
    for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(signum, forward)

    def watching():
        pid = container_pid(cidfile) if cidfile else None
        own = process_cgroup(os.getpid())
        deadline = time.monotonic() + 10
        while child.poll() is None:
            if watch.cgroup is None and (pid or not cidfile):
                found = process_cgroup(pid or child.pid)
                if found is not None and found != own:
                    watch.cgroup = found
                    watch.seen = cgroup_counters(found)  # what was before it is not this connection's
                elif not cidfile and time.monotonic() > deadline:
                    return  # no scope of its own (no systemd): nothing to watch
            elif watch.cgroup is not None:
                counters = cgroup_counters(watch.cgroup)
                if counters:
                    watch.look(counters)
            time.sleep(WATCH_INTERVAL)
    threading.Thread(target=watching, daemon=True, name="mcp-watch").start()
    code = child.wait()
    passer.join(5)  # (what it wrote last; a process it left behind holding the pipe is not waited for)
    if watch.cgroup is not None:  # the last look, when it is still there
        counters = cgroup_counters(watch.cgroup)
        if counters:
            watch.look(counters)
    watch.ended(code if code >= 0 else 128 - code, bool(asked), bytes(tail).decode(errors="replace"))
    if cidfile is not None:
        with contextlib.suppress(OSError):
            cidfile.unlink()
    return code if code >= 0 else 128 - code


def watched(directory, instance, definition, command):
    """COMMAND (one connection's container or Bubblewrap scope) under --internal-watch."""
    limits = default_limits(definition) or {}
    return [*cached_script("mcp.py"), "--internal-watch", str(directory), instance,
            str(limits.get("tmp", "64m")), str(limits.get("memory", "?")), str(limits.get("pids", "?")), "--",
            *command]


def full_text(exc):
    """"; the file system of PATH (...): N free, M inodes free ..." for an OSError EXC that is a full file system
    (ENOSPC, EDQUOT) with a file name - which file system, never "the disk" - else ""."""
    import errno
    if not isinstance(exc, OSError) or exc.errno not in (errno.ENOSPC, errno.EDQUOT) or not exc.filename:
        return ""
    with contextlib.suppress(Exception):
        found = statedirs_module().space(os.fsdecode(exc.filename))
        if found:
            return (f"; the file system of {statedirs_module().space_text(found)}: free space (sandbox-ai gc --check "
                    "shows what can go), then try again")
    return ""


def last_problem(instance):
    """The newest safeguards record of an instance (its state directory's: the container watch's, the bridge's), or
    None: {time, what, why, fix, log} - LOG the server's log (supervisor.log, where its own error output is)."""
    path = state_dir(instance) / WATCH_FILE
    if not path.is_file():
        return None
    records = safeguards_module().read(path, tail=1)
    if not records:
        return None
    entry = records[-1]
    return {**{key: entry.get(key) for key in ("time", "what", "why", "fix")},
            "log": str(state_dir(instance) / "supervisor.log")}


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--internal-log":
        sys.exit(log_main(sys.argv[2]))
    if len(sys.argv) > 2 and sys.argv[1] == "--internal-watch":
        sys.exit(watch_main(sys.argv[2:]))
    try:
        sys.exit(cli(sys.argv[1:]))
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"sandbox-ai mcp: {exc}" + full_text(exc), file=sys.stderr)
        sys.exit(1)
