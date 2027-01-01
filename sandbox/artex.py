#!/usr/bin/env python3
"""ARTEX (RuoJi6/ARTEX v0.3.31, AGPL-3.0) in sandbox-ai: an AI penetration-testing platform as a part of its own
beside the agent (--artex), built by sandbox-ai from the reviewed source with sandbox-ai's security patches
(docs/ARTEX.md: the review, the patches, what each closes).

  --artex                       ARTEX in its own container beside the agent; its console on this computer's loopback
                                (its image once: sandbox-ai build artex)
  --artex-data session|fresh    its data (PostgreSQL with its findings, its stores, its skills): kept with the session
                                (the default wherever the start is kept: a Podman volume; its delete asks about it) or
                                fresh (new at every start, in memory; the default of a start that keeps nothing)
  --artex-port PORT             the port of this computer's loopback the console is forwarded to (default: 8787, or the
                                next free one of the 20 after it)

  sandbox-ai artex console [RUN] [--json]   the console's address, user and password of a running ARTEX

The container (POD-service-artex) of localhost/sandbox-ai-artex: ARTEX at the reviewed commit, its self-update
removed at the build, on a Debian base pinned by digest with PostgreSQL, Chromium, nmap, Node and Playwright's MCP and
CLI pinned. It is started like a service (created, initialised, proven to be in the pod's user namespace and, with
--vpn, behind the VPN's kill switch; after the supervisor's firewall and proxy are up), shares the pod's network (the
agent's firewall, allow-list, connection proxy, approvals, kill switch, VPN or Tor), runs as the image's user artex
(1000) without capabilities on a read-only root, and holds no file of the project, no login and no key: the only
folders of this computer in it are read-only files (its runtime, its init pid1.py, its configuration, the sandbox's
resolver and hosts file, the run's CA certificate). Its PID 1 is sandbox-ai's own init (pid1.py), not Podman's --init:
that would be the host's catatonit, which a host need not have. Its data is the session's Podman volume
(sandbox-ai-svc-KEY_artex-0: kept across resumes and restarts; deleting the session asks whether it goes too, sandbox-ai
artex data lists and removes those kept; `podman volume export` backs it up), or a tmpfs with --artex-data fresh and in a start that keeps nothing (--no-keep).

ARTEX listens on the pod's loopback only (127.0.0.1:8787, its recording proxy 127.0.0.1:8788; sandbox-ai's build
refuses any other address). Its admin password is chosen by sandbox-ai at every start and set before ARTEX listens
(the build has no first-caller setup); the console is forwarded to this computer's 127.0.0.1 only, through `podman exec`
of artex_runtime.py connect per connection: no port of the pod is published, nothing listens on another interface.
Its LLM: with --llm, the server sandbox-ai has (its key added by the connection proxy on the wire; ARTEX sees a
placeholder); else whatever you configure in its console, reached only through the allow-list. Its targets: only
what the allow-list opens (--allow-tcp, --allow-host ...: the scope).

Standard library only.
"""
import base64
import contextlib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import threading
import time

REPOSITORY = "https://github.com/RuoJi6/ARTEX"
# Tag v0.3.31 (2026-11-23, the newest tag at least 14 days old on 2026-12-10): v0.3.15 was reviewed line by line and by
# whole-tree scans (docs/ARTEX.md), what changed up to v0.3.31 in docs/design/artex-0.3.31-review.md. Its git tree is
# checked at the build.
COMMIT = "253a8eeac3b278cd4ff383674a31a0edcc34e143"
TREE = "025c3c32839ed2a54c07031d530b69ac395cafc9"
COMMIT_DATE = "2026-11-23"
VERSION = "0.3.31"
NORMA = "github.com/Autumn-27/norma v0.4.3 (320ae32989da, its h1 hash in ARTEX's go.sum)"
LICENSE = "AGPL-3.0"
IMAGE = "localhost/sandbox-ai-artex:latest"
ROLE = "artex"  # the image's label sandbox-ai.role (build_image.sh)
BUILD = "sandbox-ai build artex"
NAME = "artex"  # the container: POD-service-artex (services.container_name)
USER = "1000:1000"  # the image's user artex: PostgreSQL refuses root, and ARTEX's agents get no root
PORT = 8787  # the console and its API, on the pod's loopback
PROXY_PORT = 8788  # ARTEX's recording proxy, on the pod's loopback
SERVER = f"http://127.0.0.1:{PORT}"
HOST_PORT = 8787  # the console on this computer's loopback (--artex-port; else this or one of the next HOST_TRIES)
HOST_TRIES = 20
LIMITS = {"memory": "4g", "cpus": "2", "pids": 2048}
DATA_SIZE = "2g"  # its tmpfs (--artex-data fresh, or a start that keeps nothing)
READY_TIMEOUT = 240  # PostgreSQL's first cluster, then ARTEX's own start
MOUNT = "/sandbox-artex"  # in its container: the runtime, its configuration, the run's CA
DATA = "/var/lib/artex"
CONFIG_FILE = "artex.json"  # in the run's session folder, mounted at MOUNT/config.json
CA_FOLDER = "artex-ca"  # in the run's session folder: the run's CA certificate, mounted at MOUNT/ca
POLICY_FOLDER = "artex-policy"  # in the run's session folder: Chromium's managed policy with the run's CA
POLICY_MOUNT = "/etc/chromium/policies/managed"  # where Debian's Chromium reads it (its NSS store ignores the env)
POLICY_FILE = "sandbox-ai-ca.json"
CA_FILE = "browser-ca.pem"  # what the supervisor puts into the run's directory (runtime.share_browser_ca)
PASSWORD_ENV = "SANDBOX_AI_ARTEX_PASSWORD"  # artex_runtime.PASSWORD_ENV
CONSOLE_USER = "ARTEX"  # ARTEX's one user name (server/auth.go)
CONSOLE_FILE = "console.json"  # in the run's ARTEX folder (console_dir): the console's address and password
STATE_FILE = "state.json"  # in the run's ARTEX folder: {"state": starting|forwarded|not forwarded, "why"}
BUILD_HASH_LABEL = "sandbox-ai.build-hash"  # the image's label: build_hash() of what it was built from
MAX_CONNECTIONS = 64  # console connections at once (each is a podman exec); the rest are answered BUSY
BUSY_TEXT = b"ARTEX's console has too many connections open (each is a podman exec); try again in a moment.\n"
BUSY = (b"HTTP/1.1 503 Service Unavailable\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: "
        + str(len(BUSY_TEXT)).encode() + b"\r\nRetry-After: 2\r\nConnection: close\r\n\r\n" + BUSY_TEXT)
GONE_TEXT = (b"ARTEX's console does not answer: its container cannot be reached (the session is paused - sandbox-ai "
             b"resume NAME -, or ARTEX ended: sandbox-ai artex console says why).\n")
GONE = (b"HTTP/1.1 503 Service Unavailable\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: "
        + str(len(GONE_TEXT)).encode() + b"\r\nConnection: close\r\n\r\n" + GONE_TEXT)
PRESET = "artex-pentest"
OPTIONS = {"--artex-data": "artex_data", "--artex-port": "artex_port"}
DATAS = ("fresh", "session")
BACKUP = "podman volume export {volume} --output artex-data.tar"  # what the start and the console say
TELEMETRY_OFF = ("NORMA_RIPGREP_NO_INSTALL", "NEXT_TELEMETRY_DISABLED", "DO_NOT_TRACK")  # artex_runtime.FIXED
STOP_SECONDS = 25  # podman stop's time for ARTEX at the run's end (its runtime: ARTEX 10 s, then PostgreSQL 8 s)
PG_ENDED_STATUS = 69  # artex_runtime.PG_ENDED_STATUS
LOG_TAIL = "5000"  # lines of its output kept when it ends (services.collect_logs keeps as many)
HERE = Path(__file__).resolve().parent

_launcher = None


def launcher():
    global _launcher
    if _launcher is None:
        spec = importlib.util.spec_from_file_location("agent_sandbox_for_artex", HERE / "agent_sandbox.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _launcher = loaded
    return _launcher


def textout():
    """textout.py beside this file (aligned tables, state colours only for a terminal): the one copy of this process."""
    loaded = sys.modules.get("sandbox_ai_textout")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_textout", HERE / "textout.py")
        made = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(made)
        loaded = sys.modules.setdefault("sandbox_ai_textout", made)
    return loaded


def given(a):
    return [option for option, dest in OPTIONS.items() if getattr(a, dest, None) not in (None, False)]


def parse_port(value):
    """--artex-port's PORT (1024-65535), or ValueError."""
    text = str(value).strip()
    if not text.isdigit() or not 1024 <= int(text) <= 65535:
        raise ValueError(f"--artex-port is a TCP port from 1024 to 65535: {value!r}")
    return int(text)


def check(a, l=None):
    """--artex and its options, checked; a.artex_container gets ARTEX's container (a member of services.members).
    ValueError for whatever the launcher refuses."""
    a.artex_container = None
    if not getattr(a, "artex", False):
        if given(a):
            raise ValueError(f"{given(a)[0]} sets an option of ARTEX; add --artex")
        return None
    l = l or launcher()
    if a.backend != "podman":
        raise ValueError("--artex needs the Podman backend: ARTEX is a container of its own in the sandbox's Podman "
                         "pod, beside the agent; Bubblewrap has no pod and no container engine: start with --backend "
                         "podman")
    if a.podman_url:
        raise ValueError("--artex with --podman-url: its console would be forwarded from that machine's engine; start "
                         "it there (sandbox-ai hosts run HOST -- ...)")
    if getattr(a, "mcp_socket_dir", None) or getattr(a, "helper_of", None):
        raise ValueError("--artex is for an agent's start; an MCP server's or helper's sandbox has none")
    asked = getattr(a, "artex_data", None)
    if asked not in (None, *DATAS):
        raise ValueError(f"--artex-data is fresh or session: {asked!r}")
    services = l.load_services_module()
    kept = services.volume_key(a) is not None
    if asked == "session" and not kept:
        raise ValueError("--artex-data session keeps ARTEX's data with the session, but this start keeps none (its "
                         "HOME is discarded: --no-keep, the administrator's forbid_keep): add --artex-data fresh, or "
                         "start a session that is kept")
    # Kept with the session wherever there is one to keep it with (0.2.84: "wir brauchen artex mit persistenten
    # sessions"); fresh on request, and in a start that keeps nothing.
    data = asked or ("session" if kept else "fresh")
    a.artex_data_kind = data
    a.artex_port = parse_port(a.artex_port) if getattr(a, "artex_port", None) not in (None, "") else None
    for port in (PORT, PROXY_PORT):
        if port in l.host_ports(a):
            raise ValueError(f"--artex: ARTEX listens on port {port} of the sandbox's loopback, which is a port of the "
                             f"host here (--allow-host-port {port})")
    for service in getattr(a, "services", None) or []:
        if service["name"] == NAME:
            raise ValueError(f"--service {NAME}: that name is ARTEX's (--artex); name it otherwise")
        for port in (PORT, PROXY_PORT):
            if port in service.get("ports", []):
                raise ValueError(f"--service {service['name']}: port {port} is ARTEX's (--artex)")
        uid = str(service.get("user") or "").partition(":")[0]
        if uid.isdigit() and int(uid) == int(USER.partition(":")[0]):  # (its connections are told apart by it)
            raise ValueError(f"--service {service['name']}: user {int(uid)} is ARTEX's (--artex); choose another one "
                             "(user=UID[:GID])")
    a.artex_container = {
        "name": NAME, "artex": True, "image": ROLE, "user": USER, "ports": [PORT, PROXY_PORT], "ready": PORT,
        "ready_timeout": READY_TIMEOUT, "env": [], "secrets": [], "data": [DATA], "keep": data == "session",
        "read_only": True, "board": data, **LIMITS, "record": {"image": IMAGE, "id": None, "kind": "sandbox-ai"}}
    return a.artex_container


def data_kind(a):
    """This start's ARTEX data: "session" (the session's Podman volume) or "fresh" (a tmpfs), as check decided it."""
    container = getattr(a, "artex_container", None)
    if container and container.get("board") in DATAS:
        return container["board"]
    return getattr(a, "artex_data_kind", None) or getattr(a, "artex_data", None) or "fresh"


def volume(a, l=None):
    """The Podman volume ARTEX's data is kept in (the session's), or None (fresh: a tmpfs)."""
    container = getattr(a, "artex_container", None)
    if not container or data_kind(a) != "session":
        return None
    (_, kind, name), = (l or launcher()).load_services_module().data_mounts(a, container)
    return name if kind == "volume" else None


def llm_environment(a, l=None):
    """ARTEX's LLM from --llm (its environment: ARTEX's FromEnv; a profile saved in its console wins): the server's
    OpenAI-compatible API at the address the sandbox reaches it, its model, and the placeholder the connection proxy
    swaps for the key. Nothing secret; {} without --llm."""
    if not getattr(a, "llm", None):
        return {}
    llm = (l or launcher()).load_llm_module()
    found, model = llm.selection(a)
    return {"ARTEX_LLM_PROVIDER": "openai", "ARTEX_LLM_BASE_URL": llm.agent_url(found),
            "ARTEX_LLM_MODEL": model or "",
            # ARTEX's own (proxy_llm_entries): the proxy swaps it on ARTEX's inference calls only.
            "OPENAI_API_KEY": ARTEX_PLACEHOLDER,
            **llm_window(a, llm, found, model)}


# ARTEX's placeholder for the --llm key (review round 3 of 0.2.84): ARTEX shares the agent's network, and the agent's
# placeholder got the key on every path of the server. With its own the proxy knows ARTEX's model traffic: the key on
# Chat Completions, Responses, Messages and the model list only (runtime.ARTEX_LLM_PATHS), without the coding agent's
# loop guard (ARTEX's workers run on their own and repeat a scan on purpose).
ARTEX_PLACEHOLDER = "sandbox-ai-artex-llm-key-placeholder"


def proxy_llm_entries(a, entries):
    """proxy.json's "llm" for a start with ARTEX: ENTRIES (llm.proxy_entry, the agent's) and ARTEX's own - the same
    server and key, ARTEX_PLACEHOLDER, "artex" true (runtime.llm_entries_for, llm_head), the loop guard off, no
    OpenCode title. ENTRIES as they are without ARTEX."""
    if not getattr(a, "artex_container", None) or not entries:
        return entries
    own = {key: value for key, value in entries[0].items() if key != "title"}
    return [*entries, {**own, "placeholder": ARTEX_PLACEHOLDER, "artex": True,
                       "loop": {**(own.get("loop") or {}), "enabled": False}}]


def proxy_config(a):
    """proxy.json's "artex" (runtime ProxyServer.artex_client): ARTEX's user, which its connections are told apart by
    (the pod's user namespace is ARTEX's too: services.check_userns) - no Git login, no --api-key, the --llm key only
    for its own placeholder. None without ARTEX."""
    if not getattr(a, "artex_container", None):
        return None
    return {"uid": int(USER.split(":", 1)[0])}


def loopback_refused(a, l=None):
    """[(uid, port)]: ports of the pod's loopback the firewall refuses to ARTEX's user (launcher firewall_rules). ARTEX
    shares the pod's loopback with the agent: its autonomous agents reached --browser's control port (DevTools/BiDi:
    the whole browser, its logins too) - review of ARTEX r2. [] without ARTEX or without that port."""
    if not getattr(a, "artex_container", None):
        return []
    browser = (l or launcher()).load_browser_module()
    if not getattr(a, "browser", None) or not browser.agent_drives(a):
        return []
    return [(int(USER.split(":", 1)[0]), browser.CDP_PORT)]


def loopback_allowed(a, l=None):
    """[(uid, ports)]: the only ports of the pod's loopback the firewall lets ARTEX's user reach (launcher
    firewall_rules' LOOPBACK_ONLY) - its own (its console, its recording proxy), the connection proxy's (its redirect
    target) and the DNS stub's (53); what the proxy's NAT redirects there passes too. ARTEX shares the pod's loopback
    with the agent: its agents reached every listener on it, a --service's, the agent's dev server (review r5-6). Its
    PostgreSQL is a Unix socket. [] without ARTEX."""
    if not getattr(a, "artex_container", None):
        return []
    proxy_port = int((l or launcher()).PROXY_PORT)
    return [(int(USER.split(":", 1)[0]), tuple(sorted({53, PORT, PROXY_PORT, proxy_port})))]


# ARTEX compacts as if a window were at least this many tokens (agent/provider.go minWindowK, 32 x 1000): below it
# its own prompts and tools leave too little room, and it overflows before it compacts.
ARTEX_MIN_WINDOW = 32768


def llm_window(a, llm, found, model):
    """ARTEX_LLM_CONTEXT_K and ARTEX_LLM_MAX_TOKENS (patch 0013: ARTEX's FromEnv reads them; review round 3 of 0.2.84,
    it assumed 200K and never compacted for an 8K-32K local model): the window the agents are told (llm.start_context:
    num_ctx, else what the server has the model loaded with or reports) in K tokens as ARTEX counts them (x 1000,
    never above the real one), and the answer limit (the max_tokens ceiling, at most a quarter of the window, else
    a quarter at most llm.OUTPUT_LIMIT). {} when the window is not known (ARTEX's own default then). A window below
    ARTEX's floor is warned about."""
    context = llm.context_value(llm.start_context(a, found, model)) if model else None
    if not context:
        return {}
    ceiling = llm.effective_params(found, model, llm.start_params(a, found)[0])[0].get("max_tokens")
    output = max(256, min(int(ceiling), context // 4)) if ceiling else llm.output_limit(context)
    if context < ARTEX_MIN_WINDOW:
        print(f"agent-sandbox: WARNING: --artex: {model} has a context window of {context} tokens; ARTEX needs "
              f"{ARTEX_MIN_WINDOW} or more (its prompts and tools take most of a smaller one, and it compacts as if "
              f"it had {ARTEX_MIN_WINDOW}): load the model with a larger context (LM Studio: Context Length)",
              file=sys.stderr)
    return {"ARTEX_LLM_CONTEXT_K": str(max(1, context // 1000)), "ARTEX_LLM_MAX_TOKENS": str(output)}


def config(a, l=None):
    """MOUNT/config.json of ARTEX's runtime (artex_runtime.py). Its LLM is kept on A too (the forward's check of a
    profile saved in ARTEX's console: warn_saved_profile)."""
    a._artex_llm = llm_environment(a, l)
    return {"port": PORT, "proxy_port": PROXY_PORT, "data": DATA, "llm": a._artex_llm}


def saved_profile_warning(url, password, env, tries=10, wait=3.0, sleep=time.sleep):
    """The line that says ARTEX uses a model profile saved in its console instead of --llm (review round 3 of 0.2.84:
    its database's active profile wins over its environment, server/server.go; in a kept session it stays), or None:
    no --llm (ENV, llm_environment's), no active profile, the active one is --llm's (its server, model and ARTEX's
    placeholder: saved again through the console), or ARTEX's API at URL (the forwarded console) did not say. Asked
    with the console's PASSWORD; TRIES times WAIT seconds apart while nothing answers."""
    import urllib.error
    import urllib.request
    if not env.get("ARTEX_LLM_BASE_URL"):
        return None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def call(path, body=None, token=None):
        request = urllib.request.Request(url + path, data=json.dumps(body).encode() if body is not None else None,
                                         headers={"Content-Type": "application/json",
                                                  **({"Authorization": f"Bearer {token}"} if token else {})})
        with opener.open(request, timeout=10) as answer:
            return json.loads(answer.read(1 << 20))
    for attempt in range(tries):
        try:
            token = call("/api/auth/login", {"username": CONSOLE_USER, "password": password}).get("token")
            profiles = call("/api/llm/profiles", token=token).get("profiles") or []
            break
        except urllib.error.HTTPError:
            return None  # (an answer: ARTEX refused, nothing to tell)
        except (OSError, ValueError, AttributeError):
            if attempt + 1 < tries:
                sleep(wait)
    else:
        return None
    active = next((p for p in profiles if isinstance(p, dict) and p.get("is_default")), None)
    if not active:
        return None
    if str(active.get("base_url") or "").rstrip("/") == env["ARTEX_LLM_BASE_URL"].rstrip("/") and \
            active.get("model") == env.get("ARTEX_LLM_MODEL") and active.get("api_key_hint") == "…" + \
            ARTEX_PLACEHOLDER[-4:]:
        return None
    name, model, base = (shown(str(active.get(key) or "?"))[:80] for key in ("name", "model", "base_url"))
    return (f'WARNING: artex: ARTEX uses the model profile "{name}" saved in its console ({model} at {base}), not '
            "--llm: delete it in ARTEX's settings (LLM profiles) for --llm to apply")


def warn_saved_profile(url, password, env, out):
    """saved_profile_warning, said through OUT when there is something to say (the forward's thread)."""
    text = saved_profile_warning(url, password, env)
    if text:
        out(text)


MACHINE_OWN_MIB = 1024  # podman machine's VM itself (doctor's check_machine counts the same)


def mebibytes(size):
    """MiB of a --memory SIZE (4g, 512m, 1048576k, bytes), or None."""
    match = re.fullmatch(r"([0-9]+)([kmg]?)", str(size or "").strip().lower())
    if not match:
        return None
    return int(match[1]) * {"": 1, "k": 1 << 10, "m": 1 << 20, "g": 1 << 30}[match[2]] // (1 << 20)


def machine_warning(a, l=None):
    """macOS: a warning when podman machine's VM has less memory than the agent's limit, ARTEX's and the VM's own
    (review round 4 of 0.2.84: `doctor` cannot know a start's options), else None. Never a refusal."""
    if sys.platform != "darwin" or getattr(a, "podman_url", None):
        return None
    l = l or launcher()
    try:
        machine = l.podman_machine() or {}
        limit = l.resource_limits(a).get("memory")
    except (OSError, ValueError, AttributeError):
        return None
    memory = (machine.get("Resources") or {}).get("Memory")  # MiB
    need = (mebibytes(limit) or 0) + mebibytes(LIMITS["memory"]) + MACHINE_OWN_MIB
    if not isinstance(memory, int) or memory <= 0 or memory >= need:
        return None
    gib = -(-need // 1024)
    return shown(f"artex: warning: podman machine {machine.get('Name') or 'default'} has {round(memory / 1024)} GiB; "
                 f"this start needs about {gib} GiB (the agent's --memory {limit or 'none'}, ARTEX's "
                 f"{LIMITS['memory']}, the VM's own): out of memory, ARTEX or the agent is killed. Give it more: "
                 f"podman machine stop; podman machine set --memory {(gib + 1) * 1024}; podman machine start (or a "
                 f"smaller --memory)")


def notes(a, l=None):
    """What a start with ARTEX says about it before it runs (a warning first)."""
    if not getattr(a, "artex_container", None):
        return []
    warning = machine_warning(a, l)
    found = ([warning] if warning else []) + [f"artex: ARTEX in its own container beside the agent, on the agent's network (firewall, allow-list, "
             f"proxy, approvals, kill switch): its targets are only what this start's allow-list opens",
             f"artex: its console is forwarded to this computer's 127.0.0.1:{a.artex_port} once it runs; user "
             f"{CONSOLE_USER}, its password: sandbox-ai artex console" if a.artex_port else
             f"artex: its console is forwarded to this computer's 127.0.0.1:{HOST_PORT} (or the next free port) once "
             f"it runs; user {CONSOLE_USER}, its password: sandbox-ai artex console",
             "artex: ARTEX's agents run shell commands, scanners and a browser on their own, without asking (its "
             "design): this sandbox's firewall, proxy and approvals hold, and nothing of your project is in its "
             "container",
             f"artex: {LICENSE}, built by {BUILD} from {REPOSITORY} at {COMMIT[:10]} with sandbox-ai's security "
             "patches (docs/ARTEX.md)"]
    if getattr(a, "llm", None):
        found.append("artex: its LLM is the --llm server (the connection proxy adds its key; ARTEX sees a placeholder)")
    else:
        found.append("artex: no --llm: configure ARTEX's model in its console; its provider is reached only if the "
                     "allow-list opens it, and a key you type there is stored in ARTEX's database")
    if os.environ.get("SSH_CONNECTION"):
        # Started over SSH (hosts run, the app's or the web's start on a host): "this computer" is this host, whatever
        # turned ARTEX on - the start's words, its project file, a preset (review round 4 of 0.2.84).
        port = a.artex_port or HOST_PORT
        found.append(f"artex: you are connected over SSH: its console is on this host's 127.0.0.1:{port}, not your "
                     f"computer's. From yours: ssh -N -L {port}:127.0.0.1:{port} (this host), or sandbox-ai hosts run "
                     f"HOST --artex-tunnel -- artex console NAME")
    kept = volume(a)
    if kept:
        found.append(f"artex: its data (PostgreSQL with its findings, its skills) is kept with the session in the "
                     f"Podman volume {kept} (deleting the session asks whether it goes too); back it up with: "
                     f"{BACKUP.format(volume=kept)}")
    else:
        found.append("artex: ARTEX's data is new at every start (a tmpfs, gone with the run)"
                     + ("" if getattr(a, "artex_data", None) == "fresh" else
                        ": this start keeps nothing; a kept session keeps it"))
    return found


def console_dir(a, l=None):
    """The run's ARTEX folder on this computer (beside the run's directory, only yours): console.json."""
    if getattr(a, "control_dir", None):
        return Path(a.control_dir).with_name(Path(a.control_dir).name + ".artex")
    return (l or launcher()).runs_dir() / f"{a.run_id}.artex"


def prepare_folders(a, l=None, token=None):
    """At a real start: the run's ARTEX folder (0700; removed with the run by the caller) and the admin password of
    this start (a.artex_password: never on a command line, never in a file of the sandbox's)."""
    folder = console_dir(a, l)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder.chmod(0o700)
    # A start that crashed left its console.json (the address and password of a console that is gone): never shown
    # again (review round 1 of 0.2.84).
    with contextlib.suppress(FileNotFoundError):
        (folder / CONSOLE_FILE).unlink()
    a.artex_password = (token or secrets.token_urlsafe)(24)
    write_state(folder, "starting")
    return folder


def write_private(path, document):
    """PATH (0600), replaced whole: never half written."""
    path = Path(path)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as handle:
        json.dump(document, handle)
    os.replace(temporary, path)
    return path


def write_console(folder, url, password, container, port):
    """FOLDER/console.json (0600): what `sandbox-ai artex console` shows."""
    return write_private(Path(folder) / CONSOLE_FILE, {"url": url, "user": CONSOLE_USER, "password": password,
                                                       "container": container, "port": port})


def write_state(folder, state, why=None):
    """FOLDER/state.json: where the console's forward is - "starting" (ARTEX starts: its database, then its console),
    "forwarded", or "not forwarded" with WHY - so that a failure never looks like "not running" (`sandbox-ai artex
    console` and the app say it). Never fails the forward (the folder may be gone with the run)."""
    with contextlib.suppress(OSError):
        write_private(Path(folder) / STATE_FILE, {"state": state, "why": why})


def build_hash(root=None):
    """The SHA-256 of what `sandbox-ai build artex` builds ARTEX's image from: Containerfile.artex and every file of
    artex-build/ (its patches, its removals, its pinned tools), each with its name. The build labels the image with it
    (BUILD_HASH_LABEL); a start refuses an image of another hash: its security patches may not be this version's."""
    root = Path(root) if root else HERE
    digest = hashlib.sha256()
    files = [root / "Containerfile.artex"]
    files += sorted((path for path in (root / "artex-build").rglob("*") if path.is_file()
                     and "__pycache__" not in path.parts and path.suffix != ".pyc"),
                    key=lambda path: path.relative_to(root).as_posix())
    for path in files:
        digest.update(path.relative_to(root).as_posix().encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


INSPECT_FORMAT = '{{.Id}} {{index .Labels "sandbox-ai.role"}} {{index .Labels "%s"}}' % BUILD_HASH_LABEL


def read_image(words):
    """(ID, build hash or None) of `podman image inspect --format INSPECT_FORMAT`'s words, or None when they are not
    sandbox-ai's ARTEX image (its label sandbox-ai.role must be artex)."""
    if len(words) not in (2, 3) or words[1] != ROLE or not re.fullmatch(r"(?:sha256:)?[0-9a-f]{64}", words[0]):
        return None
    built = words[2].strip() if len(words) == 3 else ""  # (Podman's "<no value>": built before the label)
    built = built if re.fullmatch(r"[0-9a-f]{64}", built) else None
    return words[0][len("sha256:"):] if words[0].startswith("sha256:") else words[0], built


def tools_missing(l, tools):
    """The refusal for host TOOLS that are not installed, with the package fix of the launcher's fix plan
    (fixes.tools_missing: asked about with everything else the start lacks)."""
    fixes = getattr(l, "FIXES", None)
    return fixes.tools_missing(tools) if fixes else ValueError(f"Required tool missing: {tools[0]}")


def image_state(a, l=None, run=None):
    """(ID, build hash or None: built before the label) of sandbox-ai's ARTEX image in this machine's Podman, or None
    (not there, or not sandbox-ai's)."""
    l = l or launcher()
    run = run or subprocess.run
    try:
        done = run(l.podman_command(a, "image", "inspect", "--format", INSPECT_FORMAT, IMAGE),
                   stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    except FileNotFoundError:
        raise tools_missing(l, ["podman"]) from None
    return read_image((done.stdout or "").split(None, 2)) if done.returncode == 0 else None


def image_id(a, l=None, run=None):
    """The ID of sandbox-ai's ARTEX image in this machine's Podman, or None (not there, or not sandbox-ai's)."""
    found = image_state(a, l, run)
    return found[0] if found else None


def image_outdated(run=None):
    """sandbox-ai outdated: the ID of this machine's ARTEX image when it was built from other files than this
    version's (build_hash), else None (current, or not built)."""
    run = run or subprocess.run
    try:
        done = run(["podman", "image", "inspect", "--format", INSPECT_FORMAT, IMAGE], stdin=subprocess.DEVNULL,
                   capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    found = read_image((done.stdout or "").split(None, 2)) if done.returncode == 0 else None
    return found[0] if found and found[1] != build_hash() else None


def prepare(a, l=None, run=None):
    """At a real start: ARTEX's image is there and built from this version's files (its security patches); its ID is
    what the container is made of. ValueError naming the build otherwise: an image without this version's patch
    fixes never runs silently (review round 1 of 0.2.84)."""
    container = getattr(a, "artex_container", None)
    if not container:
        return None
    found = image_state(a, l, run)
    # Over SSH (hosts run, the app's or the web's start on a host) the build is this host's (review round 4 of
    # 0.2.84: `sandbox-ai build artex` alone, typed on the user's computer, builds there).
    build = (f"{BUILD} on this host (from your computer: sandbox-ai hosts run HOST -- build artex)"
             if os.environ.get("SSH_CONNECTION") else BUILD)
    if found is None:
        raise ValueError(f"--artex: sandbox-ai's ARTEX image {IMAGE} is not there (nothing is pulled at a start); "
                         f"build it once: {build}")
    if found[1] != build_hash():
        raise ValueError("--artex: ARTEX's image is outdated (built from other files than this sandbox-ai's: its "
                         f"security patches may differ); build it again: {build}")
    container["record"]["id"] = found[0]
    return found[0]


def read_ca(control_dir):
    """The run's CA certificate the supervisor put into the run's directory (browser.read_ca's checks), or None."""
    spec = importlib.util.spec_from_file_location("browser_for_artex", HERE / "browser.py")
    browser = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(browser)
    return browser.read_ca(control_dir)


def write_shared(path, data):
    """PATH (0644) replaced whole with DATA."""
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_bytes(data)
    temporary.chmod(0o644)
    os.replace(temporary, path)


def trust_files(data, ca, policy):
    """The run's CA (DATA, PEM) for ARTEX's container: CA/ca.pem and CA/<subject hash>.0 (OpenSSL's lookup in
    SSL_CERT_DIR: curl, Python, nmap), and POLICY/POLICY_FILE (Chromium's managed policy CACertificates: its NSS store
    takes no environment). Files of an earlier CA go. (CA folder, POLICY folder or None when DATA is no certificate.)"""
    ca, policy = Path(ca), Path(policy)
    ca.mkdir(mode=0o755, parents=True, exist_ok=True)
    ca.chmod(0o755)
    for stale in ca.iterdir():
        if stale.name != "ca.pem":
            stale.unlink()
    write_shared(ca / "ca.pem", data)
    spec = importlib.util.spec_from_file_location("artex_runtime_for_artex", HERE / "artex_runtime.py")
    runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runtime)
    try:
        link, der = runtime.subject_hash(data), runtime.certificate_der(data)
    except ValueError:
        return ca, None
    write_shared(ca / f"{link}.0", data)
    policy.mkdir(mode=0o755, parents=True, exist_ok=True)
    policy.chmod(0o755)
    write_shared(policy / POLICY_FILE, json.dumps({"CACertificates": [base64.b64encode(der).decode()]}).encode())
    return ca, policy


def mounts(a, session, ca=None, policy=None):
    """[(host path, container path, mode)] of ARTEX's container: read-only files only (its data apart)."""
    session = Path(session)
    found = [(session / "resolv.conf", "/etc/resolv.conf", "ro"), (session / "hosts", "/etc/hosts", "ro"),
             (HERE / "artex_runtime.py", f"{MOUNT}/artex_runtime.py", "ro"),
             (HERE / "pid1.py", f"{MOUNT}/pid1.py", "ro"),  # its PID 1: sandbox-ai's own init, nothing of the host
             (session / CONFIG_FILE, f"{MOUNT}/config.json", "ro")]
    if ca is not None:
        found.append((ca, f"{MOUNT}/ca", "ro"))
    if policy is not None:
        found.append((policy, POLICY_MOUNT, "ro"))
    return found


def data_option(a, service, l=None):
    """Its data folder: the session's Podman volume (--artex-data session; made by services.launch) or a tmpfs; both
    owned by its user (U), executables allowed (a tester's tools), no setuid, no devices."""
    services = (l or launcher()).load_services_module()
    (path, kind, volume), = services.data_mounts(a, service)
    if kind == "volume":
        return ["--volume", f"{volume}:{path}:rw,nosuid,nodev,U"]
    return ["--tmpfs", f"{path}:rw,exec,nosuid,nodev,size={DATA_SIZE},mode=0700,U"]


def create_command(a, pod, service, session, l=None, limits=None):
    """(podman create command, its environment) of ARTEX's container in POD: created only (services.launch proves its
    namespaces before it starts it). The admin password goes in podman's environment (--env NAME), never on the
    command line. The run's CA, when the proxy made one, is copied into SESSION/artex-ca with its hash link, and
    Chromium's policy with it into SESSION/artex-policy (trust_files), both mounted read-only."""
    l = l or launcher()
    services = l.load_services_module()
    limits = services.enforceable(a, l) if limits is None else limits
    image = (service.get("record") or {}).get("id")
    if not image:
        raise ValueError(f"ARTEX's image was not checked ({BUILD})")
    password = getattr(a, "artex_password", None)
    if not password:
        raise ValueError("ARTEX's admin password was not made (artex.prepare_folders)")
    ca = policy = None
    data = read_ca(a.control_dir) if getattr(a, "control_dir", None) else None
    if data is not None:
        ca, policy = trust_files(data, Path(session) / CA_FOLDER, Path(session) / POLICY_FOLDER)
    argv = l.podman_command(a, "create", "--pull=never", "--pod", pod, "--name", services.container_name(pod, service),
                            "--label", f"{l.RUN_LABEL}={a.run_id}", "--label", f"{services.SERVICE_LABEL}={NAME}",
                            "--user", USER, "--cap-drop=ALL", "--security-opt=no-new-privileges",
                            # (no --init: that is the host's catatonit, which a host need not have - its PID 1 is
                            # sandbox-ai's own init, pid1.py, run by the image's python3: the entrypoint below)
                            "--read-only", "--log-driver=k8s-file", "--log-opt", "max-size=10mb",
                            "--image-volume=tmpfs",
                            # PostgreSQL's socket, Chromium's and the tools' temporary files.
                            "--tmpfs", "/tmp:rw,nosuid,nodev,size=1g,mode=1777",
                            # A /dev/shm of its own: the pod's (its IPC namespace's) is the agent's too.
                            "--tmpfs", "/dev/shm:rw,nosuid,nodev,noexec,size=512m",
                            "--env", "HOME=/tmp/home", "--env", PASSWORD_ENV)
    argv += data_option(a, service, l)
    if "memory" in limits:
        argv += ["--memory", service["memory"]]
    if "cpus" in limits:
        argv += ["--cpus", str(service["cpus"])]
    if "pids" in limits:
        argv += ["--pids-limit", str(service["pids"])]
    for source, target, mode in mounts(a, session, ca, policy):
        argv += l.mount_option(source, target, mode)
    return argv + ["--entrypoint", "/usr/bin/python3", image, "-I", f"{MOUNT}/pid1.py", "/usr/bin/python3", "-I",
                   f"{MOUNT}/artex_runtime.py", "serve"], {PASSWORD_ENV: password}


def plan(a, l=None):
    """The dry run's account of ARTEX, or None without it."""
    if not getattr(a, "artex_container", None):
        return None
    l = l or launcher()
    pod = l.pod_name(a, getattr(a, "run_id", None))
    data = data_kind(a)
    kept = volume(a, l)
    return {"container": f"{pod}-service-{NAME}", "image": IMAGE, "build": BUILD, "source": REPOSITORY,
            "commit": COMMIT, "tree": TREE, "version": VERSION, "licence": LICENSE, "user": USER,
            "listens": [f"127.0.0.1:{PORT} (console and API)", f"127.0.0.1:{PROXY_PORT} (its recording proxy)"],
            "console": {"host": f"http://127.0.0.1:{a.artex_port or HOST_PORT}",
                        "port": a.artex_port or f"{HOST_PORT}, or the next free of the {HOST_TRIES} after it",
                        "user": CONSOLE_USER, "password": "chosen at every start, set before ARTEX listens: "
                                                          "sandbox-ai artex console",
                        "how": "this computer's 127.0.0.1 only, a podman exec of artex_runtime.py connect per "
                               "connection; no port of the pod is published"},
            "network": "the pod's own, which is the agent's: its firewall, allow-list (the scope), connection proxy, "
                       "approvals, kill switch and VPN or Tor",
            "llm": {key: value for key, value in llm_environment(a, l).items()} or
            "none from sandbox-ai: configure it in ARTEX's console (only what the allow-list opens is reached)",
            "capabilities": "none (--cap-drop=ALL, no-new-privileges)", "read_only": True, "limits": dict(LIMITS),
            "data": {"kind": data, "volume": kept, "where": f"the Podman volume {kept}, kept with the session (its delete asks about it)"
                     if kept else "a tmpfs in its container: new at every start, gone with the run"},
            "host_files": [target for _, target, _ in mounts(a, Path("SESSION"),
                                                             Path("SESSION") / CA_FOLDER
                                                             if l.proxy_enabled(a) else None)],
            "self_update": "removed at the build (the selfupdate package, its routes, its start-time install)"}


def record(a, pod):
    """ARTEX in run.json: sandbox-ai list and the app show it."""
    if not getattr(a, "artex_container", None):
        return None
    return {"server": SERVER, "container": f"{pod}-service-{NAME}", "console": "sandbox-ai artex console",
            "data": data_kind(a), "volume": volume(a)}


def agent_environment(a):
    """What the agent is told of ARTEX: its API's address in the pod."""
    return {"SANDBOX_AI_ARTEX": SERVER} if getattr(a, "artex_container", None) else {}


# -- the console's forward to this computer's loopback --

def answers(port, connect=socket.create_connection):
    """Something accepts connections on 127.0.0.1:PORT."""
    try:
        connect(("127.0.0.1", port), timeout=0.5).close()
    except OSError:
        return False
    return True


def bind(port=None, tries=HOST_TRIES, make=socket.socket):
    """A listening socket on 127.0.0.1 (never another address): PORT, or HOST_PORT or one of the TRIES after it."""
    candidates = [port] if port else list(range(HOST_PORT, HOST_PORT + tries + 1))
    last = None
    for candidate in candidates:
        listener = make(socket.AF_INET, socket.SOCK_STREAM)
        try:
            # A start again at once (a restart, a resume) finds the last forward's closed connections in TIME_WAIT:
            # without this its port was taken, the console moved to the next port (another origin: its login lost)
            # or, with --artex-port, was not forwarded at all. A port another program listens on stays refused (on
            # Linux by bind; macOS lets it bind beside a listener on 0.0.0.0, so it is asked there first).
            if sys.platform == "darwin" and answers(candidate):
                raise OSError(f"127.0.0.1:{candidate} is in use")
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind(("127.0.0.1", candidate))
            listener.listen(32)
            return listener
        except OSError as exc:
            last = exc
            listener.close()
    raise OSError(f"no free port of 127.0.0.1 among {candidates[0]}"
                  f"{'-' + str(candidates[-1]) if len(candidates) > 1 else ''} ({last})")


def exec_command(a, container, l=None):
    """The podman exec line of one console connection: ARTEX's runtime pipes it to the console in the pod."""
    return (l or launcher()).podman_command(a, "exec", "-i", container, "/usr/bin/python3", "-I",
                                            f"{MOUNT}/artex_runtime.py", "connect")


def pump(source, sink):
    """Bytes from SOURCE (a read(n) callable) to SINK (a write(data) callable) until either ends."""
    try:
        while True:
            data = source(65536)
            if not data:
                break
            sink(data)
    except (OSError, ValueError):
        pass


def relay(connection, argv, popen=subprocess.Popen):
    """One browser connection to the console through its own podman exec, until either side closes."""
    try:
        child = popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
    except OSError:
        connection.close()
        return

    sent = []

    def counted(data):
        sent.append(len(data))
        connection.sendall(data)

    def down():
        pump(child.stdout.read, counted)
        # Not a byte, and podman exec failed (the pod paused by sandbox-ai pause, the container gone): said, never an
        # empty answer (review round 4 of 0.2.84).
        if not sent:
            with contextlib.suppress(subprocess.TimeoutExpired):
                if child.wait(timeout=10) not in (0, None):
                    with contextlib.suppress(OSError):
                        connection.sendall(GONE)
        with contextlib.suppress(OSError):
            connection.shutdown(socket.SHUT_WR)
    reader = threading.Thread(target=down, daemon=True)
    reader.start()

    def write(data):
        child.stdin.write(data)
        child.stdin.flush()
    pump(connection.recv, write)
    with contextlib.suppress(OSError, ValueError):
        child.stdin.close()
    reader.join(timeout=30)
    with contextlib.suppress(OSError):
        connection.close()
    if child.poll() is None:
        child.terminate()
        with contextlib.suppress(subprocess.TimeoutExpired):
            child.wait(timeout=5)


def started(control_dir, l):
    """Whether ARTEX is up: True once the supervisor found its console accepting connections (SERVICES_READY in the
    run's directory names it), False when the launcher's answer (SERVICES_STARTED) says the start failed, None while
    neither is known. Started is not enough: PostgreSQL's cluster and ARTEX take seconds more, and a console named
    then closed a browser's first connections without an answer (agents-live of 0.2.84)."""
    directory = Path(control_dir)
    try:
        answer = json.loads((directory / l.RUNTIME.SERVICES_STARTED).read_text())
    except (OSError, ValueError, RecursionError):  # (a deeply nested damaged file: as a damaged one)
        return None
    if not isinstance(answer, dict):
        return None
    if not answer.get("ok") or NAME not in (answer.get("services") or []):
        return False
    try:
        ready = json.loads((directory / l.RUNTIME.SERVICES_READY).read_text())
    except (OSError, ValueError, RecursionError):
        return None
    return True if isinstance(ready, dict) and NAME in (ready.get("ready") or []) else None


def start_error(control_dir, l):
    """What the launcher's answer (SERVICES_STARTED) says of a start that failed, or ''."""
    with contextlib.suppress(OSError, ValueError, RecursionError):
        answer = json.loads((Path(control_dir) / l.RUNTIME.SERVICES_STARTED).read_text())
        if isinstance(answer, dict) and isinstance(answer.get("error"), str):
            return answer["error"].strip()[:500]
    return ""


def refuse(connection):
    """A connection beyond MAX_CONNECTIONS: answered BUSY and closed, no podman exec started for it."""
    with contextlib.suppress(OSError):
        connection.settimeout(2)
        connection.sendall(BUSY)
        connection.shutdown(socket.SHUT_WR)
    with contextlib.suppress(OSError):
        connection.close()


def forward(a, pod, alive, l=None, popen=subprocess.Popen, sleep=time.sleep, out=None, make=socket.socket,
            limit=MAX_CONNECTIONS):
    """The console's forward, for as long as the run lives (ALIVE()): once ARTEX accepts connections, this computer's
    127.0.0.1:PORT, each connection to ARTEX's console through its own podman exec (at most LIMIT at once; the rest
    are answered 503). Writes console.json; says where. Keeps its state in ARTEX's folder (write_state). Returns the
    port, or None (the run ended first, ARTEX did not start, or no port was free)."""
    l = l or launcher()
    out = out or (lambda text: print(f"agent-sandbox: {text}", file=sys.stderr))
    folder = console_dir(a, l)
    while True:
        state = started(a.control_dir, l)
        if state is not None:
            break
        if not alive():
            return None
        sleep(0.2)
    if not state:
        said = start_error(a.control_dir, l)
        write_state(folder, "not forwarded", "ARTEX's container did not start" + (f": {said}" if said else ""))
        return None
    try:
        listener = bind(getattr(a, "artex_port", None), make=make)
    except OSError as exc:
        write_state(folder, "not forwarded", str(exc))
        out(f"error: ARTEX's console is not forwarded: {exc}; start again with --artex-port PORT (a free one)")
        return None
    port = listener.getsockname()[1]
    container = l.load_services_module().container_name(pod, a.artex_container)
    url = f"http://127.0.0.1:{port}"
    write_console(folder, url, a.artex_password, container, port)
    write_state(folder, "forwarded")
    out(f"artex: the console is at {url} (user {CONSOLE_USER}; the password: sandbox-ai artex console)")
    if getattr(a, "llm", None) and getattr(a, "_artex_llm", None):  # (a profile saved in its console wins: said)
        threading.Thread(target=warn_saved_profile, args=(url, a.artex_password, a._artex_llm, out), daemon=True).start()
    argv = exec_command(a, container, l)
    slots = threading.BoundedSemaphore(limit)

    def serve(connection):
        try:
            relay(connection, argv, popen)
        finally:
            slots.release()
    listener.settimeout(0.5)
    try:
        while alive() and not getattr(a, "artex_ended", None):  # (ended: no connection it can only drop)
            try:
                connection, _ = listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            if not slots.acquire(blocking=False):
                threading.Thread(target=refuse, args=(connection,), daemon=True).start()
                continue
            connection.settimeout(None)
            threading.Thread(target=serve, args=(connection,), daemon=True).start()
    finally:
        listener.close()
    return port


# -- ARTEX watched: its end in the middle of a run said, its output kept; its clean stop at the run's end --

ENDED_WHY = {PG_ENDED_STATUS: "its database, PostgreSQL, ended", 137: "killed: out of memory, or by Podman",
             143: "stopped from outside"}


def ended_text(status, log):
    """What the start says when ARTEX ended with STATUS (its output kept in LOG, or None)."""
    why = ENDED_WHY.get(status)
    return (f"error: ARTEX ended (exit {status}{': ' + why if why else ''})"
            + (f"; its output: {log}" if log else "; its output was not kept"))


def save_log(a, container, l=None, run=None):
    """CONTAINER's output (its last LOG_TAIL lines) into the start's log folder (services.collect_logs' file:
    service-artex-RUN.log), or into the run's ARTEX folder without one: its path, or None."""
    l = l or launcher()
    run = run or subprocess.run
    try:
        done = run(l.podman_command(a, "logs", "--tail", LOG_TAIL, container), stdin=subprocess.DEVNULL,
                   capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    data = (done.stdout or b"") + (done.stderr or b"")
    data = data if isinstance(data, bytes) else str(data).encode()
    folder = Path(a.log_dir).expanduser() if getattr(a, "log_dir", None) else console_dir(a, l)
    target = folder / f"service-{NAME}-{a.run_id}.log"
    try:
        l.load_services_module().images_module().write_private(target, data[-(4 << 20):])
    except OSError:
        return None
    return str(target)


def mark_ended(folder, status, log):
    """console.json (when there is one) marked "state": "ended", with the exit status and the kept output."""
    path = Path(folder) / CONSOLE_FILE
    try:
        entry = json.loads(path.read_text())
    except (OSError, ValueError, RecursionError):
        return False
    if not isinstance(entry, dict):
        return False
    entry.update({"state": "ended", "exit": status, "log": log})
    temporary = path.with_name(f".{CONSOLE_FILE}.{os.getpid()}.ended.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as handle:
        json.dump(entry, handle)
    os.replace(temporary, path)
    return True


def watch(a, pod, alive, l=None, run=None, sleep=time.sleep, out=None):
    """For as long as the run lives (ALIVE()): once ARTEX's container started, `podman wait` for its end. When it
    ends while the run goes on (not at the run's end, nor when the launcher stops it: a.artex_stopping), its output
    is kept at once (save_log), the start says so (ended_text), console.json is marked ended, the forward stops
    (a.artex_ended), and the supervisor is told (SERVICES_ENDED in the run's directory: a start still waiting for
    its console fails at once). Returns {"exit", "log"}, or None."""
    l = l or launcher()
    run = run or subprocess.run
    out = out or (lambda text: print(f"agent-sandbox: {text}", file=sys.stderr))
    directory = Path(a.control_dir)
    while True:
        try:
            answer = json.loads((directory / l.RUNTIME.SERVICES_STARTED).read_text())
        except (OSError, ValueError, RecursionError):
            answer = None
        if isinstance(answer, dict):
            break
        if not alive():
            return None
        sleep(0.2)
    if not answer.get("ok") or NAME not in (answer.get("services") or []):
        return None
    container = l.load_services_module().container_name(pod, a.artex_container)
    try:
        done = run(l.podman_command(a, "wait", container), stdin=subprocess.DEVNULL, capture_output=True, text=True)
    except (OSError, subprocess.SubprocessError):
        return None
    words = (done.stdout or "").split()
    sleep(0.5)  # (the run's own end: its agent's container ends first; a moment for the launcher to notice)
    if done.returncode != 0 or not words or not words[-1].lstrip("-").isdigit() or not alive() or \
            getattr(a, "artex_stopping", False):
        return None  # (no such container: the pod went; or the run's own end)
    status = int(words[-1])
    log = save_log(a, container, l, run)
    found = {"exit": status, "log": log}
    a.artex_ended = found
    out(ended_text(status, log))
    with contextlib.suppress(Exception):  # (launcher.log: the end kept beside the start's other events)
        l.LOG.error(NAME, f"{getattr(a, 'run_id', None) or pod}: {ended_text(status, log)}")
    out("artex: its console is no longer forwarded; the agent runs on. A new ARTEX: start the session again (its "
        "kept data stays)")
    with contextlib.suppress(OSError):
        mark_ended(console_dir(a, l), status, log)
    target = directory / l.RUNTIME.SERVICES_ENDED
    temporary = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    with contextlib.suppress(OSError):
        temporary.write_text(json.dumps({NAME: found}))
        os.replace(temporary, target)
    return found


def stop_container(a, pod, l=None, run=None):
    """At the run's end, before its pod is removed (with --time 0, which kills at once): ARTEX's container stopped
    cleanly (`podman stop --time STOP_SECONDS`: its runtime ends ARTEX, then PostgreSQL's fast shutdown). True when
    it was stopped; False without ARTEX."""
    container = getattr(a, "artex_container", None)
    if not container:
        return False
    l = l or launcher()
    run = run or subprocess.run
    a.artex_stopping = True  # (watch: no error for this end)
    name = l.load_services_module().container_name(pod, container)
    try:
        done = run(l.podman_command(a, "stop", "--time", str(STOP_SECONDS), name), stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=STOP_SECONDS + 30)
    except (OSError, subprocess.SubprocessError):
        return False
    return getattr(done, "returncode", 1) == 0


# -- sandbox-ai artex console --

_net = None


def run_alive(record):
    """The launcher of run.json's RECORD still runs (net.alive: its PID and that process's start time; unknown counts
    as alive)."""
    global _net
    if _net is None:
        spec = importlib.util.spec_from_file_location("net_for_artex", HERE / "net.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _net = loaded
    return bool(_net.alive(record.get("pid"), record.get("pid_start")))


def artex_runs(runs=None, alive=None):
    """[(run, run.json's record, the run's ARTEX folder)] of the running starts with ARTEX (their launcher alive: a
    run that crashed left its files, never shown)."""
    runs = Path(runs) if runs is not None else launcher().runs_dir()
    alive = alive or run_alive
    found = []
    for record_path in sorted(runs.glob("*/run.json")):
        try:
            record = json.loads(record_path.read_text())
        except (OSError, ValueError, RecursionError):
            continue
        if not isinstance(record, dict) or not record.get("artex") or not alive(record):
            continue
        found.append((record_path.parent.name, record,
                      record_path.parent.with_name(record_path.parent.name + ".artex")))
    return found


def read_json(path):
    try:
        found = json.loads(Path(path).read_text())
    except (OSError, ValueError, RecursionError):
        return None
    return found if isinstance(found, dict) else None


def consoles(runs=None, alive=None):
    """[{"run", "name", "url", "user", "password", "container", "data", "volume"}] of the running starts with ARTEX's
    console forwarded (their run.json and their ARTEX folder's console.json): "data" session or fresh, "volume" the
    Podman volume its data is kept in (None: fresh)."""
    found = []
    for run, record, folder in artex_runs(runs, alive):
        entry = read_json(folder / CONSOLE_FILE)
        if entry is None:
            continue
        artex = record["artex"] if isinstance(record["artex"], dict) else {}
        kept = artex.get("volume") if isinstance(artex.get("volume"), str) else None
        found.append({"run": run, "name": record.get("name") or run,
                      **{key: entry.get(key) for key in ("url", "user", "password", "container")},
                      **({"state": "ended", "exit": entry.get("exit"), "log": entry.get("log")}
                         if entry.get("state") == "ended" else {}),
                      "data": artex.get("data") if artex.get("data") in DATAS else "session" if kept else "fresh",
                      "volume": kept})
    return found


def pending(runs=None, alive=None):
    """[{"run", "name", "state", "why"}] of the running starts with ARTEX whose console is not forwarded (yet): state
    "starting" or "not forwarded" (WHY), as the forward keeps it (write_state)."""
    found = []
    for run, record, folder in artex_runs(runs, alive):
        if (folder / CONSOLE_FILE).exists():
            continue
        state = read_json(folder / STATE_FILE) or {}
        found.append({"run": run, "name": record.get("name") or run,
                      "state": "not forwarded" if state.get("state") == "not forwarded" else "starting",
                      "why": str(state.get("why") or "")[:500] or None})
    return found


def restart_offered(name, more=()):
    """The session NAME started again for a new ARTEX (sandbox-ai resume NAME --restart [MORE]: its conversation
    continues), asked on a terminal (fixes.restart_offered); its exit status, None when nobody was asked or it was
    declined."""
    spec = importlib.util.spec_from_file_location("sandbox_ai_fixes_for_artex", HERE / "fixes.py")
    fixes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixes)
    return fixes.restart_offered(None, ["resume", name, "--restart", *more])


def without_artex(name, runs=None, alive=None):
    """The start's name of the running start NAME (its name or run) that has no ARTEX - one start only - or None."""
    folder = Path(runs) if runs is not None else launcher().runs_dir()
    found = []
    for record_path in sorted(folder.glob("*/run.json")):
        record = read_json(record_path)
        if record is None or record.get("artex") or record.get("kind", "agent") != "agent" or \
                not (alive or run_alive)(record):
            continue
        start = record.get("start") if isinstance(record.get("start"), str) else None
        if name in (record_path.parent.name, record.get("run"), start, record.get("name")) and start:
            found.append(start)
    return found[0] if len(set(found)) == 1 else None


def ended_console_text(entry):
    """What `artex console` says of a start whose ARTEX ended (consoles' ENTRY, "state" ended): the error first, its
    output's file, how to get a new ARTEX (review round 4 of 0.2.84: it looked usable, its error last, exit 0)."""
    name = entry["name"]
    return shown(f"error: {name}: {ended_text(entry.get('exit'), entry.get('log'))[len('error: '):]}; restart the "
                 f"session for a new ARTEX (sandbox-ai stop {name}, then sandbox-ai resume {name})"
                 + ("; its kept data stays" if entry.get("volume") else ""))


def shown(text):
    """TEXT on one line of printable characters."""
    return "".join(character if character.isprintable() else " " for character in str(text))


def pending_text(entry):
    """What `artex console` says of a start whose console is not there (pending's ENTRY)."""
    if entry["state"] == "not forwarded":
        return shown(f"error: {entry['name']}: ARTEX's console is not forwarded: {entry['why'] or 'see the start'}")
    return shown(f"{entry['name']}: ARTEX is starting (its database, then its console); ask again in a moment")


# -- sandbox-ai artex data: ARTEX's data kept in Podman volumes --

def data_volumes(l=None, run=None, sizes=False):
    """[{"volume", "key", "session", "state", "deleted", "bytes"}] of the volumes of ARTEX's data of this sandbox-ai
    state (never another installation's: services.STATE_LABEL): "session" the name of the session it belongs to
    (None: none is there), "state" "in use" (its session is there and made it) or "kept" (its session was deleted,
    ARTEX's data kept: "deleted" says when, "session" its name then) or "left" (no record of its session, or one an
    earlier session of that key left); "bytes" its size with SIZES (None: not told). ValueError when Podman does not
    answer (never "none" then)."""
    l = l or launcher()
    sessions, services = l.load_sessions_module(), l.load_services_module()
    kept = sessions.artex_kept()
    try:
        listed = services.artex_volumes(run=run, state=services.state_id(sessions.root()), strict=True)
    except services.VolumesUnknown as exc:
        raise ValueError(f"Podman did not answer ({exc}): which volumes of ARTEX's data there are cannot be told; "
                         "try again once it answers") from None
    measured = services.volume_sizes([entry["volume"] for entry in listed], run=run) if sizes else {}
    found = []
    for entry in listed:
        key, record = entry["key"], kept.get(entry["volume"]) or {}
        data = sessions.artex_volume_session(entry)
        if data is not None:
            item = {"volume": entry["volume"], "key": key, "session": sessions.display(key, data),
                    "state": "in use", "deleted": None}
        else:
            item = {"volume": entry["volume"], "key": key, "session": record.get("name"),
                    "state": "kept" if record else "left", "deleted": record.get("deleted")}
        found.append({**item, "bytes": measured.get(entry["volume"])})
    return found


def size_words(size):
    """A volume's size in words, as 1.2 GiB, 340 MiB, 12 KiB or 5 B (None: not told here)."""
    if size is None:
        return "size unknown"
    for unit, shift in (("TiB", 40), ("GiB", 30), ("MiB", 20), ("KiB", 10)):
        if size >= 1 << shift:
            value = size / (1 << shift)
            return f"{value:.1f} {unit}" if value < 100 else f"{value:.0f} {unit}"
    return f"{size} B"


def data_command(args, out=print, l=None, run=None, ask=None):
    """sandbox-ai artex data list [--json] | delete VOLUME... [--yes]: the volumes of ARTEX's data (its findings)
    and their sessions; one kept after its session was deleted removed (never one whose session is there: that goes
    with sandbox-ai delete SESSION --artex-data delete)."""
    l = l or launcher()
    found = data_volumes(l, run, sizes=args.action == "list")
    if args.action == "list":
        if args.json:
            out(json.dumps(found, indent=2))
            return 0
        if not found:
            out("no volume of ARTEX's data on this machine")
            return 0
        t = textout()
        t.grid(["VOLUME", "SIZE", "STATE", "SESSION"],
               [[entry["volume"], "-" if entry["bytes"] is None else size_words(entry["bytes"]), t.state(entry["state"]),
                 {"in use": f"{entry['session']}",
                  "kept": f"{entry['session']} (deleted {str(entry['deleted'])[:16].replace('T', ' ')})",
                  "left": "gone"}[entry["state"]]] for entry in found], right=(1,), out=out, indent=0)
        if any(entry["state"] != "in use" for entry in found):
            t.prose(f"back one up: {BACKUP.format(volume='VOLUME')}; remove one: sandbox-ai artex data delete VOLUME",
                    out, "muted")
        return 0
    by_name = {entry["volume"]: entry for entry in found}
    for volume in args.volume:
        entry = by_name.get(volume)
        if entry is None:
            raise ValueError(f"{volume} is no volume of ARTEX's data here (sandbox-ai artex data list)")
        if entry["state"] == "in use":
            raise ValueError(f"{volume} is the data of the session {entry['session']}: it goes with the session "
                             f"(sandbox-ai delete {entry['session']} --yes --artex-data delete)")
    if not args.yes:
        if ask is None and not (sys.stdin.isatty() and sys.stderr.isatty()):
            raise ValueError(f"Deleting removes ARTEX's data (its findings) in {', '.join(args.volume)} for good; "
                             "repeat with --yes")
        if ask is None:
            def ask(text):
                print(text, end="", file=sys.stderr, flush=True)
                return sys.stdin.readline()
        answer = ask(f"Delete ARTEX's data (its findings) in {', '.join(args.volume)} for good? Back it up first: "
                     f"{BACKUP.format(volume=args.volume[0])}\n[y/N] ")
        if str(answer or "").strip().lower() not in ("y", "yes", "j", "ja"):
            out("nothing deleted")
            return 1
    services, failed, room = l.load_services_module(), 0, None
    for volume in args.volume:
        if room is not None:  # (a full disk: each later one fails the same way - said once, not tried)
            failed += 1
            continue
        removed, said = services.remove_volume(volume, run=run)
        if not removed and services.DISK_FULL.search(said or ""):
            room = volume
            print(f"sandbox-ai artex: error: the disk is full - Podman cannot write its state: {volume}"
                  + (f" and the {len(args.volume) - args.volume.index(volume) - 1} after it"
                     if volume != args.volume[-1] else "") + " not removed (sandbox-ai gc --check shows what can be "
                  "freed)", file=sys.stderr)
            failed += 1
            continue
        if removed:
            out(f"removed ARTEX's data: {volume}")
            try:
                l.load_sessions_module().forget_artex_record([volume])
            except ValueError as exc:
                print(f"sandbox-ai artex: error: {exc}", file=sys.stderr)
                failed += 1
        else:
            failed += 1
            print(f"sandbox-ai artex: error: {volume} not removed: {said or 'Podman refused it'}", file=sys.stderr)
    return 1 if failed else 0


def carry_command(args, out=print, l=None):
    """sandbox-ai artex data send SESSION | receive SESSION (artex_carry.py): ARTEX's data of a session to standard
    output (exit status 3: it has none), or from standard input into the stopped session's own volume."""
    from importlib import util
    l = l or launcher()
    spec = util.spec_from_file_location("sandbox_ai_artex_carry", HERE / "artex_carry.py")
    carry = util.module_from_spec(spec)
    spec.loader.exec_module(carry)
    sessions = l.load_sessions_module()
    if args.action == "send":
        if sys.stdout.isatty():
            raise ValueError("send writes ARTEX's data to standard output: pipe it (| sandbox-ai artex data receive "
                             "SESSION)")
        if carry.send(sessions, args.session, sys.stdout.buffer) is None:
            print(f"sandbox-ai artex: no ARTEX data of {l.printable(args.session)} here", file=sys.stderr)
            return carry.NONE
        return 0
    out(carry.receive(sessions, args.session, sys.stdin.buffer))
    return 0


def console_command(argv, out=print, runs=None):
    import argparse
    parser = argparse.ArgumentParser(prog="sandbox-ai artex", description="ARTEX beside an agent (--artex): its "
                                     "console's address, user and password; its kept data")
    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser("console", help="The console of a running ARTEX: its address, user and password",
                               description="The console of a running ARTEX: its address, user and password. With "
                               "--json: RUN named, its object {run, name, url, user, password, container, data, "
                               "volume} (a name several starts have: exit status 2, naming their runs); no RUN, a "
                               "list of those objects, [] when none runs. Not forwarded (yet): exit status 1, what "
                               "it is said on stderr (starting, or not forwarded and why); ARTEX ended: exit "
                               "status 1, the error and its output's file on stderr (the object of RUN still has "
                               "\"state\": \"ended\").")
    show.add_argument("run", nargs="?", metavar="RUN", help="the start (its name or run); default: the only one")
    show.add_argument("--json", action="store_true", help="as JSON: RUN named, its object; no RUN, a list")
    data = commands.add_parser("data", help="ARTEX's kept data (findings): list its volumes, remove one of a "
                                            "deleted session")
    actions = data.add_subparsers(dest="action", required=True)
    listing = actions.add_parser("list", help="every volume of ARTEX's data and its session")
    listing.add_argument("--json", action="store_true", help="as JSON")
    removing = actions.add_parser("delete", help="remove volumes of ARTEX's data whose session was deleted")
    removing.add_argument("volume", nargs="+", metavar="VOLUME", help="a volume, as sandbox-ai artex data list names it")
    removing.add_argument("-y", "--yes", action="store_true", help="without asking")
    # (the two ends of ARTEX's data going along with a copy or move of its session: artex_carry.py)
    sending = actions.add_parser("send", help="ARTEX's data of SESSION to standard output (a copy or move sends it)")
    sending.add_argument("session", metavar="SESSION")
    taking = actions.add_parser("receive", help="ARTEX's data from standard input as the data of the stopped "
                                                "SESSION (a copy or move sends it, before its first start)")
    taking.add_argument("session", metavar="SESSION")
    args = parser.parse_args(argv)
    if args.command == "data" and args.action in ("send", "receive"):
        try:
            return carry_command(args, out)
        except ValueError as exc:
            print(f"sandbox-ai artex: {exc}", file=sys.stderr)
            return 2
    if args.command == "data":
        try:
            return data_command(args, out)
        except ValueError as exc:
            print(f"sandbox-ai artex: {exc}", file=sys.stderr)
            return 2
    # The shapes of --json stay as they are for scripts (review round 1 of 0.2.84): RUN named, always its object;
    # no RUN, always a list ([] when none). A name several starts have is refused naming their runs: never a list
    # for a name, never silently the first.
    found, waiting = consoles(runs), pending(runs)
    if args.run:
        found = [entry for entry in found if args.run in (entry["run"], entry["name"])]
        waiting = [entry for entry in waiting if args.run in (entry["run"], entry["name"])]
        matches = [entry["run"] for entry in found + waiting]
        if len(matches) > 1:
            print(shown(f"sandbox-ai artex: error: several starts are named {args.run}; name one by its run: "
                        + ", ".join(sorted(matches))), file=sys.stderr)
            return 2
    elif args.json:
        for entry in waiting:
            print(f"sandbox-ai artex: {pending_text(entry)}", file=sys.stderr)
        for entry in found:
            if entry.get("state") == "ended":
                print(f"sandbox-ai artex: {ended_console_text(entry)}", file=sys.stderr)
        out(json.dumps(found, indent=2))
        return 0
    elif len(found) + len(waiting) > 1:
        # Several starts with ARTEX, one still starting (or not forwarded) among them: never the one forwarded taken
        # silently (review round 4 of 0.2.84).
        print(shown("sandbox-ai artex: error: several starts run ARTEX; name one: "
                    + ", ".join(f"{e['name']} ({e['run']}" + (f", {e['state']})" if e.get("state") else ")")
                                for e in sorted(found + waiting, key=lambda e: e["run"]))), file=sys.stderr)
        return 2
    if not found:
        for entry in waiting:
            print(f"sandbox-ai artex: {pending_text(entry)}", file=sys.stderr)
        if not waiting:
            print(shown("sandbox-ai artex: no running start with ARTEX's console"
                        + (f" named {args.run}" if args.run else "") + " (start one with --artex)"), file=sys.stderr)
            # (a start of that name runs without ARTEX: its restart with it asked - No first - and done here; the
            # conversation continues - dead-end round R10)
            start = without_artex(args.run, runs) if args.run and not args.json else None
            if start:
                status = restart_offered(start, ["--artex"])
                return 1 if status is None else status
        return 1
    entry = found[0]
    if entry.get("state") == "ended":
        # The error alone, first, exit status 1 (a named --json: still its object, for scripts).
        print(f"sandbox-ai artex: {ended_console_text(entry)}", file=sys.stderr)
        if args.json:
            out(json.dumps(entry, indent=2))
            return 1
        # (the session's restart for a new ARTEX asked and done here - dead-end r9 s5a: stop, then resume, to type)
        status = restart_offered(entry["name"])
        return 1 if status is None else status
    if args.json:
        out(json.dumps(entry, indent=2))
        return 0
    data = (f"kept with the session in the Podman volume {entry['volume']} (back it up: "
            f"{BACKUP.format(volume=entry['volume'])})" if entry["volume"] else
            "kept with the session (its Podman volume)" if entry["data"] == "session" else
            "new at every start (gone with the run)")
    t = textout()
    t.section(f"{entry['name']}: {entry['url']}", out)
    t.pairs([("user", entry["user"]), ("password", entry["password"]), ("data", data)], out)
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["build-hash"]:  # (build_image.sh: the image's label sandbox-ai.build-hash)
        print(build_hash())
        return 0
    return console_command(argv)


if __name__ == "__main__":
    sys.exit(main())
