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
import collections
import contextlib
import errno
import fcntl
import importlib.util
import io
import ipaddress
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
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


def textout():
    """textout.py beside this file (tables, aligned fields, state colours; colour only for a terminal): the one copy
    of this process."""
    loaded = sys.modules.get("sandbox_ai_textout")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_textout", HERE / "textout.py")
        made = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(made)
        loaded = sys.modules.setdefault("sandbox_ai_textout", made)
    return loaded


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
              "endpoint_token", "endpoint_entry", "own_rules", "service_link", "ssh_key", "session", "scope", "tls_check",
              "remote"}
# "remote": a remote MCP server hosted on the internet (mcp_remote.py: {"url", "transport", "login", "client_id",
# "scope", "preset"}), reached by the relay from this host at its "endpoint" (the same URL: mcp_http.py --remote), its
# OAuth login's token sent by the relay alone (mcp_oauth.py); no image, no container, network none.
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
#   lan        the internet and your local network (said with a warning); a metadata service only as you name it
#              (allow_tcp, allow_private: with a warning)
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
# The servers that keep what they are told under a project, by their source, and the variable that names it: a start
# gives it the start's project (project_env) where the human gave none - without it Engram keeps everything under
# "brain", whatever the agent works on (the user's test run, 2026-12-21).
PROJECT_VARIABLES = {"mcp:engram": "ENGRAM_PROJECT"}
PROJECT_FALLBACK = "brain"  # (Engram's own default: a name of which nothing is left)
# The servers that run without what they are made for unless it is given, by their source: (what they need, the
# variables that give it). Such a server starts and answers, but says it cannot work - by design, not a failure: the
# start, the INTRO, mcp list, check and selftest and the app show it in a word ("needs a device", "needs Tor").
LIMITED_SERVERS = {"mcp:frida": ("a device", ("FRIDA_DEVICE", "FRIDA_ADB_SERVER")),
                   "mcp:onion-search": ("Tor", ())}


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
             "--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=64m,notmpcopyup",
             # --read-only's own /run and /var/tmp had no size (half the host's memory each) and /var/tmp ran programs
             # (security review 2026-12-21, R8-05): /var/tmp is bounded as /tmp is, /run is small and never runs any.
             "--tmpfs=/var/tmp:rw,nosuid,nodev,noexec,size=64m,notmpcopyup",
             "--tmpfs=/run:rw,nosuid,nodev,noexec,size=16m,notmpcopyup")
TMP_FOLDERS = ("--tmpfs=/tmp:", "--tmpfs=/var/tmp:")  # sized by its tmp limit (tmp_exec: /tmp alone runs programs)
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

MCP_PARTS = (
    "mcp_01_definitions_egress_checks.py",
    "mcp_02_mounts_images_catalog.py",
    "mcp_03_add_pull_start.py",
    "mcp_04_start_attach.py",
    "mcp_05_list_logs_watch.py",
    "mcp_06_watch_log_reader.py",
)
# What each running server's log reader and each connection's watch run (--internal-log, --internal-watch): the last
# part, a program of its own too - mcp.py with every part is 6 MiB more in each of those processes.
LOG_READER = "mcp_06_watch_log_reader.py"


class McpParts:
    """This file's code is in parts (MCP_PARTS, beside it): each runs in this module's namespace, in order."""

    @staticmethod
    def run_part(file):
        """Run the part FILE in this module's namespace. Its bytecode is cached like an import's (this file is run by
        every connection's watch, from the cached bytecode of runcached.py)."""
        from importlib.machinery import SourceFileLoader
        path = str(Path(__file__).resolve().with_name(file))
        exec(SourceFileLoader(file[:-3], path).get_code(file[:-3]), globals())

    @classmethod
    def run_all(cls):
        for file in MCP_PARTS:
            cls.run_part(file)


McpParts.run_all()




if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--internal-log":
        sys.exit(log_main(sys.argv[2]))
    if len(sys.argv) > 2 and sys.argv[1] == "--internal-watch":
        sys.exit(watch_main(sys.argv[2:]))
    try:
        sys.exit(cli(sys.argv[1:]))
    except BrokenPipeError:
        raise  # (the reader of the output went - mcp catalog | head: the dispatcher ends it without a word)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"sandbox-ai mcp: {exc}" + full_text(exc), file=sys.stderr)
        sys.exit(1)
