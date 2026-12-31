#!/usr/bin/env python3
"""sandbox-ai ssh-keys: SSH keys the agent never sees (docs/design/ssh-keys.md).

  sandbox-ai ssh-keys add NAME --secret SECRET --for TARGET[,TARGET...] [--mode proxy|mcp|agent] [--known-host "HOST KEYTYPE KEY"]...
                          [--commands ask-all|read-free|allowlist FILE|free] [--transfers off|no-secrets|free]
                          [--max-transfer SIZE] [--replace]     a key for a start's --ssh-key NAME
  sandbox-ai ssh-keys list [--json]                             the keys (targets, mode, policy), never a key
  sandbox-ai ssh-keys show NAME [--json]                        one key's record, its rules and its servers
  sandbox-ai ssh-keys remove NAME                               forget a key (the secret itself stays: secrets remove)
  sandbox-ai ssh-keys log [RUN] [--refused] [--json] [--limit N]    every use of the keys: who, which target, what, allowed or refused
  sandbox-ai ssh-keys attach RUN NAME                           give a running sandbox the key now (its MCP server, live)
  sandbox-ai ssh-keys sessions [RUN] [--live-only] [--json]     the SSH sessions of a run (mode proxy): live and ended
  sandbox-ai ssh-keys watch RUN SESSION [--type]                watch a live session; --type: type into it
  sandbox-ai ssh-keys inject RUN SESSION TEXT [--enter]         type into a live session (marked as yours in the recording)
  sandbox-ai ssh-keys kill RUN SESSION|--all                    end a live session
  sandbox-ai ssh-keys replay RUN SESSION [--speed N] [--text]   play a recorded session (an asciicast v2 file)

A key is a private key you keep with `base64 < KEYFILE | tr -d '\\n' | sandbox-ai secrets set SECRET` (a secret is one line: the base64 of the key's file; no passphrase); it is never written to a
workspace, a HOME or a log, and the agent never reads it. The default mode, proxy: the key is held by an SSH proxy, a container
beside the agent on the agent's network (the sandbox's firewall and allow-list hold for it), and the agent uses plain ssh, scp,
sftp and git for the key's targets - by their own names, through /etc/ssh/ssh_config.d/sandbox-ai.conf - with no tool, no key
and no agent socket. EVERYTHING the agent does there is recorded and NOT redacted (not even with redact_activity on): what it
types and sees in a shell or command (asciicast v2 files in the run's log directory, beside its connection log), each file it
transfers by name and size, each forward (-L/-D are opened from the target's side; -R lets the target reach into the sandbox's
loopback; all allowed). You can watch a session live, type into it (marked as yours) and end it: sessions, watch, inject, kill,
replay, the app's SSH sessions box (Sessions page) and the web interface's SSH sessions page. The host key of a target must be pinned (--known-host) or you are asked once with
its fingerprint; a legacy target (no modern key exchange or cipher) is asked once (ssh-legacy-crypto@HOST) and then allowed with a
warning in the log. Needs Podman and the SSH image (sandbox-ai build ssh). Keys kept before 0.2.78 keep their mode; a record
without one takes proxy. --mode mcp puts it into an MCP server of its own - a
rootless container with a read-only root, no capabilities and a network that reaches only the key's targets, holding the key
in memory (tmpfs, 0400) and the ssh client - whose tools are all the agent gets:

  ssh_exec(target, command, timeout)     run a command; exit status, stdout and stderr
  ssh_upload(target, local_path, remote_path) / ssh_download(target, remote_path, local_path)
                                         files between /work (the start's workspace) and the target
  ssh_list(target, remote_path)          a directory listing
  ssh_targets()                          the targets, and whether each one's host key is pinned
  ssh_pin_host(target, fingerprint)      trust a host key: asks you, showing the fingerprint

TARGET is [USER@]HOST[:PORT]: a name with a dot, or an address. Its host key is pinned with --known-host "HOST KEYTYPE KEY"
(as ssh-keyscan prints it), or the first connection asks you with the fingerprint (ssh_pin_host) - never trust on first use
without a question. A target outside the list, a public Git host (github.com, gitlab.com, bitbucket.org, codeberg.org ...: a
push over SSH would skip the privacy check; HTTPS with a Git login is the way there), agent forwarding (-A), port forwarding
(-L -R -D) and ProxyCommand: never.

The policy is rules of the MCP gateway (so your rules and approvals apply, and every call is logged):
  --commands  what ssh_exec runs without a question. read-free (the default): commands that only
              read - ls cat head tail grep find stat df du ps uptime uname id whoami, systemctl
              status, journalctl, git log/status/diff, each without a shell metacharacter that
              chains or redirects - run at once, everything else is asked (the question shows the
              whole command); ask-all: every command is asked; allowlist FILE: the command
              prefixes of FILE (one per line, `#` comments) run at once, as read-free ones do;
              free: none is asked.
  --transfers refused for key-like paths in either direction (~/.ssh/*, id_*, *.pem, *.key,
              *.p12, .env*, .netrc, .git-credentials, *.kdbx, credentials*, *token*, /etc/shadow,
              the clouds' credential files), for a remote command that prints such a file, for a
              file outside /work, and above --max-transfer (default 50 MiB); an upload is checked
              for the secrets of the run and for private keys. no-secrets is the default; off: no
              transfers at all; free: none of these checks.

A refused call is logged as ssh-refused with its rule and the call; three refusals within ten
minutes are a circumvention attempt: logged as such, told to you (the safeguards), and the SSH
tools stop answering for fifteen minutes.

--mode agent is a third form (variant 1: for tools that need ssh, git or rsync themselves): a key container - OpenSSH's own
ssh-agent holding the key for its targets only, no network, nothing of it but a socket in the agent's sandbox (SSH_AUTH_SOCK) -
whose signatures are logged (ssh-sign, ssh-refused) and, with --confirm, asked about each time. The SSH session itself is
encrypted: sandbox-ai cannot see or limit what the agent does on the target - only the default mode can. It needs a start of its
own (attach cannot give a running sandbox a socket), OpenSSH 8.9 or later in the agent's image, and pinned host keys.

Start with `--ssh-key NAME` (repeatable; also in a project file's "options", and as the Board's part
SSH key). The container's image: sandbox-ai build ssh. The record is
~/.config/sandbox-ai/ssh-keys.json (mode 0600): names, targets, policy - no key.
Standard library only.
"""
import argparse
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import re
import base64
import subprocess
import sys
import threading
import time

LOADING = threading.RLock()
HERE = Path(__file__).resolve().parent

SERVER_PREFIX = "ssh-"                       # the MCP server of the key NAME is called ssh-NAME
NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,26}")  # (with the prefix: at most 31 of an MCP server name's 32)
SECRET = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
MODES = ("proxy", "mcp", "agent")
DEFAULT_MODE = "proxy"
COMMANDS = ("ask-all", "read-free", "allowlist", "free")
TRANSFERS = ("off", "no-secrets", "free")
IMAGE_REPO = "localhost/sandbox-ai-ssh"
IMAGE_TAG = f"{IMAGE_REPO}:latest"
UNBUILT = "sha256:" + "0" * 64               # the image's digest while it is not built: the start's check says so
KEY_VARIABLE = "SANDBOX_AI_SSH_KEY"          # ssh_mcp.KEY_ENV
CONFIG_VARIABLE = "SANDBOX_AI_SSH_CONFIG"    # ssh_mcp.CONFIG_ENV
GUARD_VARIABLE = "SANDBOX_AI_SSH_GUARD"      # the run's secrets in the forms a request carries them, for the upload check
MAX_TARGETS = 16
MAX_ALLOWLIST = 100
SIZE_LIMIT = 1 << 30  # one transfer, at most: an upload is read whole to be checked (memory below)
DEFAULT_MAX_TRANSFER = 50 << 20
ATTACH_AGENT_TEXT = ("a key of mode agent gives the agent a socket (SSH_AUTH_SOCK) in its sandbox, and a running sandbox's "
                     "mounts and environment are fixed at its start: start again with --ssh-key {name}, or give the "
                     "key the mode mcp (its tools can be attached live)")
# What the circumvention counting is (runtime.SshThrottle): refusals of one gateway, and the pause that follows.
THROTTLE = (3, 600)   # refusals, seconds
PAUSE = 900           # seconds the tools stay paused


def path():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "ssh-keys.json"


def module(name, attribute):
    """HERE/NAME.py loaded once (its own copy: no launcher is loaded for it)."""
    loaded = globals().get(attribute)
    if loaded is None:
        spec = importlib.util.spec_from_file_location(f"sandbox_ai_{name}_for_ssh_keys", HERE / f"{name}.py")
        with LOADING:
            loaded = globals().get(attribute)
            if loaded is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                globals()[attribute] = loaded
    return loaded


def server_module():
    """ssh_mcp.py: the policy this module's rules are made from, and the server itself."""
    return module("ssh_mcp", "_server")


def settings_lock(file):
    return module("filelock", "_filelock").locked(file)


def server_name(name):
    return SERVER_PREFIX + name


def key_of_server(server):
    """The key NAME of the MCP server (or instance) SERVER = ssh-NAME[.HASH], or None."""
    base = str(server).split(".", 1)[0]
    return base[len(SERVER_PREFIX):] if base.startswith(SERVER_PREFIX) and NAME.fullmatch(base[len(SERVER_PREFIX):]) else None


# --- the record ---------------------------------------------------------------------------------------------------------

def load(file=None):
    """[{"name", "secret", "targets", "mode", "known_hosts", "commands", "allowlist", "transfers", "max_transfer",
    "confirm"}] of the list ([] without one); ValueError for a damaged or unsafe file."""
    file = Path(file) if file else path()
    try:
        info = os.lstat(file)
    except FileNotFoundError:
        return []
    if not os.path.isfile(file) or os.path.islink(file) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError(f"{file} must be a regular file of yours with mode 0600")
    try:
        data = json.loads(file.read_text())
    except RecursionError:
        raise ValueError(f"{file}: not valid JSON (nested too deeply)") from None
    except (OSError, ValueError) as exc:
        raise ValueError(f"{file}: {exc}") from None
    keys = data.get("keys") if isinstance(data, dict) and data.get("version") == 1 else None
    if not isinstance(keys, list):
        raise ValueError(f"{file}: version 1 with a list of keys")
    return [checked_record(entry, file) for entry in keys]


def save(keys, file=None):
    file = Path(file) if file else path()
    file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = file.with_name(f".{file.name}.{os.getpid()}-{os.urandom(4).hex()}")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump({"version": 1, "keys": keys}, stream, indent=2)
        os.replace(temporary, file)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def checked_record(entry, where="the record"):
    """ENTRY (a key's record) in its normal form, or ValueError naming WHERE."""
    if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or not NAME.fullmatch(entry["name"]):
        raise ValueError(f"{where}: each key has a name ({NAME.pattern})")
    name = entry["name"]
    secret = entry.get("secret")
    if not isinstance(secret, str) or not SECRET.fullmatch(secret):
        raise ValueError(f"{where}: {name}: secret must name a secret of sandbox-ai secrets")
    mode = entry.get("mode", DEFAULT_MODE)   # (a record without one takes proxy; one that has one keeps it)
    commands, transfers = entry.get("commands", "read-free"), entry.get("transfers", "no-secrets")
    if mode not in MODES or commands not in COMMANDS or transfers not in TRANSFERS:
        raise ValueError(f"{where}: {name}: mode is {'|'.join(MODES)}, commands {'|'.join(COMMANDS)}, transfers "
                         f"{'|'.join(TRANSFERS)}")
    targets = checked_targets(entry.get("targets"), where, name)
    known = [checked_known_host(text, targets, where) for text in entry.get("known_hosts") or []]
    allowlist = checked_allowlist(entry.get("allowlist") or [], where)
    if commands == "allowlist" and not allowlist:
        raise ValueError(f"{where}: {name}: commands allowlist needs its command prefixes")
    confirm = entry.get("confirm", False)
    if not isinstance(confirm, bool) or confirm and mode != "agent":
        raise ValueError(f"{where}: {name}: confirm (ask before each signature) is for the mode agent")
    size = entry.get("max_transfer", DEFAULT_MAX_TRANSFER)
    if isinstance(size, bool) or not isinstance(size, int) or not 0 < size <= SIZE_LIMIT:
        raise ValueError(f"{where}: {name}: max_transfer is a number of bytes up to {SIZE_LIMIT}")
    return {"name": name, "secret": secret, "targets": targets, "mode": mode, "known_hosts": known,
            "commands": commands, "allowlist": allowlist, "transfers": transfers, "max_transfer": size,
            "confirm": confirm}


def checked_targets(value, where="--for", name="the key"):
    """TARGETS (a list or a text of comma separated ones) as the record keeps them, each checked: [USER@]HOST[:PORT], a name
    with a dot or an address, never a public Git host; ValueError otherwise."""
    server = server_module()
    items = [part.strip() for part in value.split(",")] if isinstance(value, str) else value
    if not isinstance(items, list) or not items or not all(isinstance(item, str) and item for item in items):
        raise ValueError(f"{where}: {name} needs its targets: [USER@]HOST[:PORT],... (names with a dot, or addresses)")
    if len(items) > MAX_TARGETS:
        raise ValueError(f"{where}: {name}: at most {MAX_TARGETS} targets")
    found = []
    for item in items:
        try:
            _user, host, _port = server.target_parts(item)
        except ValueError as exc:
            raise ValueError(f"{where}: {name}: {exc}") from None
        banned = server.public_git_host(host) or public_git_host(host)
        if banned:
            raise ValueError(f"{where}: {name}: {host} is a public Git host ({banned}): a push over SSH would skip the "
                             "privacy check; use HTTPS with a Git login (sandbox-ai git-logins) there")
        if not is_address(host) and "." not in host:
            raise ValueError(f"{where}: {name}: {host} is a name without a dot, which a container's network cannot be "
                             "opened to: give its full name (host.example.org) or its address")
        if item not in found:
            found.append(item)
    return found


def public_git_host(host):
    """The host of the privacy check's list (privacy.PUBLIC_GIT_HOSTS) HOST is, or None."""
    listed = module("privacy", "_privacy").PUBLIC_GIT_HOSTS
    host = str(host).lower().rstrip(".")
    return next((known for known in sorted(listed) if host == known or host.endswith("." + known)), None)


def is_address(host):
    import ipaddress
    try:
        ipaddress.ip_address(str(host).strip("[]"))
    except ValueError:
        return False
    return True


def checked_known_host(text, targets=None, where="--known-host"):
    """The known host TEXT (`HOST KEYTYPE KEY`, as ssh-keyscan prints it) in its normal form; ValueError for one that names
    no target of TARGETS."""
    server = server_module()
    try:
        host, keytype, key = server.known_host_line(text)
    except ValueError as exc:
        raise ValueError(f"{where}: {exc}") from None
    if targets is not None:
        names = set()
        for target in targets:
            _user, thost, port = server.target_parts(target)
            names |= {thost, server.pin_name(thost, port)}
        if host.lower() not in names:
            raise ValueError(f"{where}: {host} is no target of the key (its targets: {', '.join(targets)})")
    return f"{host.lower()} {keytype} {key}"


def checked_allowlist(entries, where="--commands"):
    """ENTRIES (command prefixes: `systemctl status`, `docker ps`) checked: plain words only, at most MAX_ALLOWLIST."""
    if not isinstance(entries, list) or len(entries) > MAX_ALLOWLIST:
        raise ValueError(f"{where}: an allow list is at most {MAX_ALLOWLIST} command prefixes")
    plain = re.compile(r"[A-Za-z0-9_@%+=:,./~-]+(?: [A-Za-z0-9_@%+=:,./~-]+){0,7}")
    for entry in entries:
        if not isinstance(entry, str) or not plain.fullmatch(entry):
            raise ValueError(f"{where}: {str(entry)[:60]!r} is no command prefix (words of letters, digits and . / _ - only)")
    return list(dict.fromkeys(entries))


def read_allowlist(file):
    """The command prefixes of the file FILE (one per line; # comments, blank lines left out)."""
    try:
        text = Path(file).expanduser().read_text()
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"--commands allowlist {file}: {exc}") from None
    return checked_allowlist([" ".join(line.split()) for line in (raw.partition("#")[0].strip() for raw in text.splitlines())
                              if line])


def parse_size(text):
    """Bytes of SIZE (`50M`, `50MiB`, `1G`, `2048`); ValueError otherwise."""
    match = re.fullmatch(r"([0-9]{1,10})\s*([kKmMgG]?)(?:i?[bB])?", str(text).strip())
    if not match:
        raise ValueError(f"--max-transfer {str(text)[:40]!r}: a size like 50M, 1G or 4096 (bytes)")
    size = int(match[1]) << {"": 0, "k": 10, "m": 20, "g": 30}[match[2].lower()]
    if not 0 < size <= SIZE_LIMIT:
        raise ValueError(f"--max-transfer: between 1 byte and {SIZE_LIMIT >> 30} GiB")
    return size


def size_text(size):
    for unit, shift in (("GiB", 30), ("MiB", 20), ("KiB", 10)):
        if size >= 1 << shift and size % (1 << shift) == 0:
            return f"{size >> shift} {unit}"
    return f"{size} bytes"


def find(name, keys=None):
    """The record of the key NAME; ValueError (naming the keys there are) for none."""
    keys = load() if keys is None else keys
    for entry in keys:
        if entry["name"] == name:
            return entry
    raise ValueError(f"no SSH key {name!r}" + (f" (the keys: {', '.join(entry['name'] for entry in keys)})" if keys else
                                              ": add one with sandbox-ai ssh-keys add NAME --secret SECRET --for TARGET"))


# --- the rules of the gateway -------------------------------------------------------------------------------------------

def rules(key, server=None):
    """The ruleset of the key (checked by mcp.checked_own_rules, held with the server's definition: no other ruleset can
    widen it) for its MCP server, in the gateway's own words: the first rule that matches decides. Refusals first (a target
    outside the list, a place of keys, transfers off), then what runs at once, then what is asked. Every refusal's reason
    starts with `ssh-refused RULE`: that is what the gateway counts."""
    ssh = server_module()
    server = server or server_name(key["name"])
    free = key["transfers"] == "free"
    out = []

    def rule(ident, tool, decision, reason, args=None):
        # (at equal priority a deny comes before an ask before an allow; here refusals first, what runs at once, then asks)
        out.append({"id": ident, "server": server, "tool": tool, "decision": decision,
                    "priority": {"deny": 10, "allow": 50, "ask": 100}[decision],
                    **({"args": args} if args else {}),
                    "reason": f"ssh-refused {ident}: {reason}" if decision == "deny" else reason})

    def anywhere(pattern):
        return {"pattern": f"(?is).*(?:{pattern}).*"}
    with_target = ["ssh_exec", "ssh_list", "ssh_upload", "ssh_download", "ssh_pin_host"]
    rule("ssh-target-unknown", with_target, "deny", f"the target is not one of this key's ({', '.join(key['targets'])})",
         {"target": {"not": {"enum": list(key["targets"])}}})
    if key["transfers"] == "off":
        rule("ssh-transfers-off", ["ssh_upload", "ssh_download"], "deny", "this key's transfers are off (ssh-keys add --transfers)")
    if not free:
        rule("ssh-key-like-command", "ssh_exec", "deny", "the command names a place of keys or credentials",
             {"command": anywhere(ssh.KEY_LIKE_COMMAND)})
        for argument in ("local_path", "remote_path"):
            rule("ssh-key-like-path" if argument == "local_path" else "ssh-key-like-remote-path", ["ssh_upload", "ssh_download"], "deny",
                 f"{argument} is a place of keys or credentials",
                 {argument: anywhere(ssh.KEY_LIKE_PATH)})
    # what runs at once
    for tool in ("ssh_targets", "ssh_list"):
        rule(f"{tool}-reads", tool, "allow", f"{tool} only reads")
    if key["commands"] == "free":
        rule("ssh-exec-free", "ssh_exec", "allow", "this key's commands are free (ssh-keys add --commands)")
    elif key["commands"] == "read-free":
        rule("ssh-exec-reads", "ssh_exec", "allow", "a command that only reads, without a shell metacharacter",
             {"command": {"pattern": ssh.READ_FREE}})
    elif key["commands"] == "allowlist":
        rule("ssh-exec-allowlisted", "ssh_exec", "allow", "a command of this key's allow list, without a shell metacharacter",
             {"command": {"pattern": ssh.read_free_pattern(key["allowlist"])}})
    rule("ssh-download-reads", "ssh_download", "allow", "a file of the target into the workspace")
    # what is asked
    if key["commands"] != "free":
        rule("ssh-exec-asks", "ssh_exec", "ask", "a command that may write or change something on the target: asked, "
                                                 "with the whole command shown")
    rule("ssh-upload", "ssh_upload", "allow" if free else "ask", "a file of the workspace to the target"
         if free else "a file goes to the target: asked, with both paths shown")
    rule("ssh-pin-host", "ssh_pin_host", "ask", "trust a host key: the fingerprint must be the one you know for that target")
    return {"version": 1, "description": f"The SSH key {key['name']}: refusals, what runs at once, what is asked "
                                         "(sandbox-ai ssh-keys show)", "mcp": out}


# --- the server's definition ----------------------------------------------------------------------------------------------

def server_config(key, guard=None):
    """What the server of KEY is given (ssh_mcp.CONFIG_ENV): its targets, pinned hosts and policy - never the key."""
    return {"key": key["name"], "targets": list(key["targets"]), "known_hosts": list(key["known_hosts"]),
            "commands": key["commands"], "allowlist": list(key["allowlist"]), "transfers": key["transfers"],
            "max_transfer": key["max_transfer"], **({"guard": guard} if guard else {})}


def egress(key):
    """({"allow_hosts": [NAME:PORT], "allow_tcp": [ADDRESS:PORT]}) of the key's targets: all the server's network reaches."""
    ssh = server_module()
    hosts, tcp = [], []
    for target in key["targets"]:
        _user, host, port = ssh.target_parts(target)
        if is_address(host):
            tcp.append(f"[{host}]:{port}" if ":" in host else f"{host}:{port}")
        else:
            hosts.append(f"{host}:{port}")
    return {**({"allow_hosts": list(dict.fromkeys(hosts))} if hosts else {}),
            **({"allow_tcp": list(dict.fromkeys(tcp))} if tcp else {})}


def memory_for(key):
    """The container's memory: 256m, and for a key that sends more than 64 MiB at a time three times that (an upload is read
    whole to be checked, then sent) and room for the client."""
    needed = 3 * (key["max_transfer"] >> 20) + 128
    return f"{max(256, needed)}m"


def definition(key, image):
    """The MCP server definition (mcp.validated_image) of KEY, its container IMAGE (a reference by digest): rootless with
    the limits of every image server (read-only root, no capabilities, /tmp a tmpfs: mcp.RUN_FLAGS), a network that reaches
    only the key's targets, the key as the variable of its secret (it never is a command line or a file of the host), the
    workspace at /work, the policy as the server's own rules."""
    name = server_name(key["name"])
    return {"image": image, "network": "targets", **egress(key),
            "mounts": [{"target": "/work", "host": "@workspace", "mode": "rw"}],
            "env_secrets": {KEY_VARIABLE: key["secret"]}, "env_values": {CONFIG_VARIABLE: json.dumps(server_config(key), separators=(",", ":"))},
            "memory": memory_for(key), "cpus": 1, "pids": 64, "tmp": "32m", "tool_timeout": 660,
            # the server is PID 1 of its container (no init binary of the host needed): it waits for every ssh it starts and
            # handles SIGTERM (ssh_mcp.main); no program of the agent's runs there to write MCP messages into /proc/1/fd
            "pid1": "server",
            "description": f"SSH key {key['name']} for {', '.join(key['targets'])}: the agent gets tools, never the key "
                           "(sandbox-ai ssh-keys)", "source": f"ssh-keys:{key['name']}",
            "ssh_key": {"name": key["name"], "mode": key["mode"]}, "own_rules": rules(key, name)}


def build_hash():
    """The hash of the files the image is built from (sandbox-ai build ssh labels the image with it)."""
    import hashlib
    digest = hashlib.sha256()
    for name in ("Containerfile.ssh", "ssh_mcp.py", "ssh_proxy_server.py", "Containerfile.ssh.lock"):
        digest.update((HERE / name).read_bytes())
    return digest.hexdigest()


# What a key's MODE makes of its start: mcp, the MCP server of variant 2 (`definition`); agent, none - variant 1 is a key
# container with an SSH agent socket that the launcher starts itself (ssh_key_agent.start_agent_keys: its socket is a mount
# and SSH_AUTH_SOCK a variable of the agent's sandbox, not an MCP server's tools), so its builder answers None.
BUILDERS = {}


def agent_builder(key, image):
    """Modes agent and proxy have no MCP server: None (the launcher's hooks start their containers: ssh_key_agent.py's key
    container, ssh_proxy.py's proxy beside the agent)."""
    return None


def server_for(key, image):
    """The MCP server definition of KEY by its mode, or None for a mode with no server (agent); ValueError for a mode that
    is not known."""
    builder = BUILDERS.get(key["mode"])
    if builder is None:
        raise ValueError(f"the mode {key['mode']} of the key is not known")
    return builder(key, image)


def agent_module():
    """ssh_key_agent.py: variant 1, the key container with an SSH agent socket."""
    return module("ssh_key_agent", "_agent")


def proxy_module():
    """ssh_proxy.py: variant 3, the SSH proxy (its host side: the sessions, the recordings, the control)."""
    return module("ssh_proxy", "_proxy")


def image_reference(run=subprocess.run):
    """(reference by digest, whether the image is built, whether it was built from other files than these) of sandbox-ai's SSH
    image on this host's Podman (`sandbox-ai build ssh`). A host without the image gets the reference of an image of no
    digest: the start's own check says it is not there, with the fix. One built from another server's files (its label
    sandbox-ai.build-hash) works as it was built: it is said that a build again brings this version's."""
    try:
        done = run(["podman", "image", "inspect", "--format", '{{.Digest}} {{index .Labels "sandbox-ai.build-hash"}}',
                    IMAGE_TAG], capture_output=True, text=True, timeout=60, check=False, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return f"{IMAGE_REPO}@{UNBUILT}", False, False
    words = (done.stdout or "").split()
    if done.returncode == 0 and words and re.fullmatch(r"sha256:[0-9a-f]{64}", words[0]):
        try:
            stale = len(words) < 2 or words[1] != build_hash()
        except OSError:
            stale = False
        return f"{IMAGE_REPO}@{words[0]}", True, stale
    return f"{IMAGE_REPO}@{UNBUILT}", False, False


def image_fix(name, missing=None, ident=None):
    """The fix (fixes.py) for the SSH image missing for the MCP server NAME: sandbox-ai build ssh. MISSING, IDENT:
    what is said missing and the fix's id where it is not that server's (the SSH proxy of a start: ssh_proxy)."""
    fixes = module("fixes", "_fixes")
    return fixes.fix("mcp-image", name, missing or f"the image of the MCP server {name} ({IMAGE_TAG}) is not in "
                                                   "Podman's store",
                     "build sandbox-ai's SSH image (Debian's OpenSSH client and Python, nothing else)",
                     [["sandbox-ai", "build", "ssh"]], duration="a few minutes", network=True, ident=ident)


def guard_variables(a=None, launcher=None):
    """What an upload is checked against besides keys: the secrets of the run and the token shapes of the privacy check, as
    the connection proxy's secret guard knows them ({"shapes": [[id, regex]], "forms": [[text, id, encoding]]}) - for the
    start A where there is one (LAUNCHER: the launcher that reads the run's secret values, secret_guard_values; the key's
    own is left out: its private-key shape is refused as it is). a.ssh_guard_forms: forms given instead (tests)."""
    guard = {"shapes": [], "forms": []}
    try:
        shapes = module("secret_guard", "_secret_guard").shapes()
        guard["shapes"] = [[item["id"], item["regex"]] for item in shapes]
    except Exception:  # noqa: BLE001 - the shapes of the server itself still hold
        pass
    given = getattr(a, "ssh_guard_forms", None)
    if isinstance(given, list):
        guard["forms"] = [[str(text), str(ident), str(encoding)] for text, ident, encoding in given][:2000]
    elif launcher is not None and a is not None:
        try:
            values, _notes = launcher.secret_guard_values(a)
            sg = launcher.load_secret_guard_module()
            forms = [[text, entry["id"], encoding] for entry in values if not str(entry["id"]).endswith(KEY_VARIABLE)
                     for text, encoding in sg.forms(entry["value"]).items()]
            guard["forms"] = forms[:2000]
        except Exception:  # noqa: BLE001 - what the run was given is not known: the shapes hold
            pass
    return guard


def start_variables(definition_, a=None, launcher=None):
    """The variables a start gives the container beside its definition's: the guard (never stored with a definition)."""
    return {GUARD_VARIABLE: json.dumps(guard_variables(a, launcher), separators=(",", ":"))}


# --- the CLI ------------------------------------------------------------------------------------------------------------

def key_lines(key):
    lines = [f"{key['name']}: {', '.join(key['targets'])}",
             (f"  mode proxy (an SSH proxy beside the agent: its plain ssh, scp, sftp and git work, everything is recorded and "
              f"you can watch, type and end it); secret {key['secret']}" if key["mode"] == "proxy" else
              f"  mode agent (a key container with an SSH agent socket" + ("; asks before each signature" if key["confirm"]
                                                                         else "") + f"); secret {key['secret']}"
              if key["mode"] == "agent" else
              f"  mode {key['mode']}; secret {key['secret']}; "
              f"commands {key['commands']}" + (f" ({len(key['allowlist'])} prefixes)" if key["commands"] == "allowlist" else "")
              + f"; transfers {key['transfers']}, at most {size_text(key['max_transfer'])}"),
             f"  host keys pinned: {len(key['known_hosts'])}" + ("" if key["known_hosts"] else
                                                                " (the first connection asks you with the fingerprint)")]
    return lines


def public(key):
    """KEY for --json: its record (no key is in it: only the name of its secret)."""
    return dict(key)


def ask_values(args, read=None, terminal=None):
    """`ssh-keys add NAME` without --for or --secret (what a start's fix for an unknown --ssh-key NAME runs; dead-end
    audit r5, T4): asked on a terminal - the targets, and the private key's file, kept as the secret SSH_KEY_NAME
    (empty: a secret of that name is kept already). Without a terminal: the refusal names both options."""
    if args.targets and args.secret:
        return
    fixes = module("fixes", "_fixes")
    if not (fixes.on_terminal() if terminal is None else terminal):
        raise ValueError(f"the key {args.name} needs --secret SECRET (the private key) and --for TARGET (where it may "
                         "reach); on a terminal both are asked")
    read = read or input
    if not args.targets:
        args.targets = str(read(f"The targets the key {args.name} may reach ([USER@]HOST[:PORT], several with a "
                                "comma): ")).strip()
        if not args.targets:
            raise ValueError("no target given: nothing was kept")
    if not args.secret:
        args.secret = "SSH_KEY_" + re.sub(r"[^A-Za-z0-9_]", "_", args.name).upper()
        if not getattr(args, "key_file", None):
            file = str(read(f"The private key's file (kept as the secret {args.secret}, never shown; empty: that "
                            "secret is kept already): ")).strip()
            args.key_file = file or None


def add(args, out, check_secret=None, read=None, terminal=None):
    """ssh-keys add: the key's record, checked, kept under its lock."""
    if not NAME.fullmatch(args.name):
        raise ValueError(f"a key's name is lower case letters, digits, - and _ (at most 27): {args.name!r}")
    ask_values(args, read, terminal)
    if not SECRET.fullmatch(args.secret):
        # (why, and its nearest valid name: asked once on a terminal - secret_store.name_offered)
        store = module("secret_store", "_store")
        args.secret = store.name_offered(args.secret, "nothing was added",
                                         on_terminal=module("fixes", "_fixes").on_terminal() if terminal is None
                                         else terminal)
    mode = args.mode or DEFAULT_MODE
    commands = args.commands or ["read-free"]
    if commands[0] not in COMMANDS or (commands[0] == "allowlist") != (len(commands) == 2) or len(commands) > 2:
        raise ValueError("--commands is ask-all, read-free, free, or allowlist FILE")
    allowlist = read_allowlist(commands[1]) if commands[0] == "allowlist" else []
    size = parse_size(args.max_transfer) if args.max_transfer else DEFAULT_MAX_TRANSFER
    # (--for repeated: every one of them - the last alone was kept before, review R4)
    targets = checked_targets(",".join(args.targets) if isinstance(args.targets, list) else args.targets, "--for",
                              args.name)
    known = [checked_known_host(text, targets) for text in args.known_host or []]
    record = checked_record({"name": args.name, "secret": args.secret, "targets": targets, "mode": mode,
                             "known_hosts": known, "commands": commands[0], "allowlist": allowlist,
                             "transfers": args.transfers or "no-secrets", "max_transfer": size,
                             "confirm": bool(args.confirm)})
    if getattr(args, "key_file", None):
        keep_key_file(args.secret, args.key_file, out)
    problem = (check_secret or secret_problem)(args.secret)
    if problem:
        raise ValueError(problem)
    with settings_lock(path()):
        keys = load()
        if any(entry["name"] == args.name for entry in keys):
            if not args.replace:
                raise ValueError(f"the key {args.name} exists: --replace changes it, sandbox-ai ssh-keys remove {args.name} "
                                 "forgets it")
            keys = [entry for entry in keys if entry["name"] != args.name]
        save([*keys, record])
    # (the host keys said once - the same "no host key is pinned" twice before, review R4; lines folded on a terminal
    # by main's FittedOut)
    out(f"the key {args.name} is kept ({', '.join(targets)}): start with --ssh-key {args.name}")
    for line in key_lines(record)[1:2 if not known and mode != "agent" else None]:
        out("  " + line.strip())
    if mode == "proxy":
        proxy = proxy_module()
        out("  " + f"{proxy.RECORDING_NOTICE[0].upper() + proxy.RECORDING_NOTICE[1:]}.")
        out("  " + f"{proxy.WATCH_NOTICE[0].upper() + proxy.WATCH_NOTICE[1:]}.")
        out("  " + f"{proxy.FORWARD_NOTICE[0].upper() + proxy.FORWARD_NOTICE[1:]}. Needs Podman (not Bubblewrap) and the "
                  "SSH image: sandbox-ai build ssh")
        fixes = module("fixes", "_fixes")
        if fixes.on_terminal() if terminal is None else terminal:  # (not there, or of other files: asked, built here)
            _, built, stale = image_reference()
            if not built or stale:
                fixes.next_offered("build the SSH image" + (" again" if built else ""), ["sandbox-ai", "build", "ssh"],
                                   read=read, terminal=True)
    if mode == "agent":
        out("  " + agent_module().LIMIT_NOTICE)
        try:
            agent_module().pinned_for(record)
        except ValueError as exc:
            out("  " + f"note: {exc} (a start with this key is refused until every target's host key is pinned: the "
                      "container signs for pinned host keys only, and nobody can be asked on a first connection)")
    if not known and mode != "agent":
        out("  " + "no host key is pinned: the first connection to each target asks you, showing the fingerprint "
                  "(--known-host pins it for good: ssh-keyscan -p PORT HOST prints it)")
    return 0


KEY_FILE_LIMIT = 64 << 10  # (a private key file is a few kB)


def keep_key_file(secret, file, out, run=subprocess.run):
    """ssh-keys add --key-file FILE: the private key file FILE kept as the secret SECRET (the base64 of its bytes,
    one line - what the key's record reads), by `sandbox-ai secrets set SECRET` with the value on its standard input:
    never an argument, never printed. Refused when a secret of that name is kept already (it is not replaced)."""
    store = module("secret_store", "_store")
    if store.get(secret) is not None:
        raise ValueError(f"the secret {secret} is kept already: leave --key-file out to use it, or give another "
                         "--secret name for this key file")
    path_ = Path(file).expanduser()
    try:
        data = path_.read_bytes()
    except OSError as exc:
        raise ValueError(f"--key-file {file}: {exc.strerror or exc}") from None
    if not data.strip() or len(data) > KEY_FILE_LIMIT:
        raise ValueError(f"--key-file {file}: not a private key file (empty, or more than {KEY_FILE_LIMIT >> 10} kB)")
    here = Path(__file__).resolve().parent
    stub = here / "launcher" / "main.py"
    done = run([sys.executable, "-I", str(stub if stub.is_file() else here / "main.py"), "secrets", "set", secret],
               input=base64.b64encode(data) + b"\n", stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if done.returncode != 0:
        raise ValueError(f"the key file was not kept as the secret {secret}: "
                         + (done.stderr or done.stdout or b"").decode("utf-8", "replace").strip()[-400:])
    out(f"{secret}: the private key of {textout().home_short(str(path_))} is kept as a secret (its file stays where "
        "it is)")


def secret_problem(secret):
    """Why the secret SECRET is no private key of sandbox-ai secrets, or None. Its value is read here and never shown. A secret is
    one line, so the key is the base64 of its file (or its text with \\n for the line breaks: ssh_mcp.key_text)."""
    try:
        value = module("secret_store", "_store").get(secret)
    except (OSError, ValueError) as exc:
        return f"the secret {secret} cannot be read: {exc} (sandbox-ai secrets unlock)"
    if value is None:
        return (f"there is no secret {secret}: add --key-file FILE and the private key's file is kept as that secret "
                f"- or keep it yourself (a secret is one line: the base64 of the key's file): "
                f"base64 < KEYFILE | tr -d '\\n' | sandbox-ai secrets set {secret}")
    try:
        server_module().key_text(value)
    except ValueError as exc:
        return f"the secret {secret}: {exc}"
    return None


def listing(args, out):
    keys = load()
    if args.json:
        out(json.dumps([public(key) for key in keys], indent=2))
        return 0
    t = textout()
    if not keys:
        t.paragraph("no SSH keys: sandbox-ai ssh-keys add NAME --secret SECRET --for TARGET", "muted", out)
        return 0
    # (a table, what the key may do last - before: three lines of prose per key)
    t.table(["NAME", "MODE", "SECRET", "PINNED", "POLICY", "TARGETS"],
            [[key["name"], key["mode"], key["secret"],
              str(len(key["known_hosts"])) if key["known_hosts"] else t.style("none", "warn"), policy_text(key, True),
              ", ".join(key["targets"])] for key in keys], out, indent=0)
    return 0


def textout():
    return module("textout", "_textout")


def policy_text(key, short=False):
    """What a key's mode lets the agent do, in a few words (SHORT: list's column, else show's field)."""
    if key["mode"] == "proxy":
        return "recorded; watch, type, end" if short else \
            "its plain ssh, scp, sftp and git through a proxy; everything recorded; you can watch, type and end it"
    if key["mode"] == "agent":
        return ("agent socket" if short else "an SSH agent socket") + \
            ("; asks each signature" if key["confirm"] else "")
    return (("" if short else "MCP tools; ") + f"commands {key['commands']}"
            + (f" ({len(key['allowlist'])} prefixes)" if key["commands"] == "allowlist" else "")
            + f"; transfers {key['transfers']}" + (f" <= {size_text(key['max_transfer'])}" if short else
                                                   f", at most {size_text(key['max_transfer'])}"))


def show(args, out):
    key = find(args.name)
    ruleset = rules(key)
    if args.json and key["mode"] == "proxy":
        out(json.dumps({**public(key), "server": None, "egress": None, "rules": None,
                        "targets_allowed": agent_module().allowed_targets(key), "recorded": proxy_module().RECORDING_NOTICE},
                       indent=2))
        return 0
    if args.json and key["mode"] == "agent":
        out(json.dumps({**public(key), "server": None, "egress": None, "rules": None,
                        "targets_allowed": agent_module().allowed_targets(key)}, indent=2))
        return 0
    if args.json:
        out(json.dumps({**public(key), "server": server_name(key["name"]), "egress": egress(key), "rules": ruleset}, indent=2))
        return 0
    t = textout()
    # (one key: its name as the heading, its fields aligned, the notes wrapped, its rules a table - before: prose lines)
    t.section(key["name"], out=out, note=f"mode {key['mode']}")
    fields = [("targets", ", ".join(key["targets"])), ("secret", key["secret"]), ("may do", policy_text(key)),
              ("host keys", f"{len(key['known_hosts'])} pinned" if key["known_hosts"] else
               t.style("none pinned: the first connection asks you with the fingerprint", "warn"))]
    if key["mode"] == "mcp":
        fields += [("MCP server", f"{server_name(key['name'])} (its sandbox: sandbox-ai list; end it: sandbox-ai mcp "
                                  "stop)"), ("network", egress_words(egress(key)))]
    t.fields(fields, out=out)
    if key["mode"] == "proxy":
        proxy = proxy_module()
        t.paragraph("no MCP server and no rules: a container beside the agent holds the key and the agent's own ssh "
                    "goes through it (sandbox-ai ssh-keys sessions|watch|inject|kill|replay RUN)", out=out, indent=2)
        t.paragraph(f"{proxy.RECORDING_NOTICE[0].upper() + proxy.RECORDING_NOTICE[1:]}.", "warn", out, indent=2)
        out("  " + f"{proxy.FORWARD_NOTICE[0].upper() + proxy.FORWARD_NOTICE[1:]}.")
        return 0
    if key["mode"] == "agent":
        t.paragraph("no MCP server and no rules: the key container's agent socket (sandbox-ai ssh-keys log shows each "
                    "signature and refusal)", out=out, indent=2)
        out("  " + agent_module().LIMIT_NOTICE)
        return 0
    out(t.style("  rules (the first that matches decides):", "bold"))
    t.table(["DECISION", "TOOLS: WHY"],
            [[t.style(item["decision"], DECISION_KINDS.get(item["decision"], "")),
              (item["tool"] if isinstance(item["tool"], str) else ", ".join(item["tool"])) + f": {item['reason']}"]
             for item in ruleset["mcp"]], out, indent=4)
    return 0


# A rule's decision in the colour of its state (textout.STATES: allowed, asked, denied).
DECISION_KINDS = {"allow": "ok", "ask": "warn", "deny": "bad"}


def egress_words(found):
    """What egress() lets the key's server reach, in words: "hosts www.example.org:22; addresses 192.0.2.9:22"."""
    labels = {"allow_hosts": "hosts", "allow_tcp": "addresses"}
    return "; ".join(f"{labels.get(key, key)} {', '.join(map(str, value))}" for key, value in found.items()
                     if value) or "none"


def remove(args, out):
    with settings_lock(path()):
        keys = load()
        find(args.name, keys)
        save([entry for entry in keys if entry["name"] != args.name])
    out(f"the key {args.name} is forgotten; its secret stays (sandbox-ai secrets remove) and a server that runs keeps its "
        f"container until it ends (sandbox-ai mcp stop {server_name(args.name)})")
    return 0


# --- the log ------------------------------------------------------------------------------------------------------------

def mcp_module():
    return module("mcp", "_mcp")


def instance_logs(names):
    """[(instance, path of its mcp-calls.jsonl)] of the MCP servers of the keys NAMES."""
    mcp = mcp_module()
    found = []
    for name in names:
        for instance in mcp.instances(server_name(name), include_stopped=True):
            found.append((instance, mcp.state_dir(instance) / "mcp-calls.jsonl"))
    return found


def read_records(file, limit=20000):
    """The records of the log FILE (its last LIMIT lines); a log that is not there has none."""
    try:
        with open(file, "rb") as stream:
            size = stream.seek(0, os.SEEK_END)
            stream.seek(max(0, size - (8 << 20)))
            lines = stream.read().decode("utf-8", "replace").splitlines()[-limit:]
    except OSError:
        return []
    records = []
    for line in lines:
        with contextlib.suppress(ValueError, RecursionError):
            record = json.loads(line)
            if isinstance(record, dict):
                records.append(record)
    return records


def call_summary(record):
    """(target, what) of a call record: the target and the command or the paths its arguments show."""
    try:
        arguments = json.loads(record.get("arguments") or "{}") if isinstance(record.get("arguments"), str) \
            else record.get("arguments") or {}
    except (ValueError, RecursionError):
        return "", str(record.get("arguments"))[:200]
    if not isinstance(arguments, dict):
        return "", ""
    what = arguments.get("command") or " -> ".join(str(arguments[key]) for key in ("local_path", "remote_path")
                                                     if key in arguments) or arguments.get("remote_path") or \
        arguments.get("fingerprint") or ""
    return str(arguments.get("target") or ""), str(what)[:300]


def entries(records, key_name, refused=False, since=None):
    """The uses of one key among its server's RECORDS, oldest first: {"time", "key", "tool", "target", "what", "outcome"
    (allowed, allowed after a question, refused, not allowed by you, circumvention, paused), "rule", "reason", "process"}."""
    found = []
    for record in records:
        event, when = record.get("event"), str(record.get("time") or "")
        if since and when and when < since:
            continue
        if event == "call":
            target, what = call_summary(record)
            approval = record.get("approval") if isinstance(record.get("approval"), dict) else None
            if record.get("decision") == "deny":
                outcome = "refused"
            elif approval is not None:
                outcome = "allowed after a question" if approval.get("decision") == "allow" else "not allowed by you"
            else:
                outcome = "allowed"
            found.append({"time": when, "key": key_name, "tool": record.get("tool"), "target": target, "what": what,
                          "outcome": outcome, "rule": record.get("rule"), "reason": record.get("reason"),
                          "process": record.get("process")})
        elif event == "ssh-refused":
            target, what = call_summary(record)
            found.append({"time": when, "key": key_name, "tool": record.get("tool"), "target": target, "what": what,
                          "outcome": "refused", "rule": record.get("rule"), "reason": record.get("reason"),
                          "by": record.get("by"), "logged": "ssh-refused"})
        elif event == "ssh-circumvention":
            found.append({"time": when, "key": key_name, "tool": None, "target": "", "what": "", "outcome": "circumvention",
                          "rule": None, "reason": f"{record.get('refused')} refusals within {record.get('window')} s: an attempt "
                                                  f"to get round the rules; the SSH tools are paused until {record.get('until')}",
                          "logged": "ssh-circumvention"})
        elif event == "ssh-resume":
            found.append({"time": when, "key": key_name, "tool": None, "target": "", "what": "", "outcome": "paused ended",
                          "rule": None, "reason": f"the pause ended ({record.get('by')})", "logged": "ssh-resume"})
    if refused:
        found = [item for item in found if item["outcome"] in ("refused", "circumvention", "not allowed by you")]
    # a refusal of a rule is a call and an ssh-refused record both: told once (the call's, which names the process)
    deduped = []
    for item in found:
        if item.get("logged") == "ssh-refused" and any(
                other["time"] == item["time"] and other["tool"] == item["tool"] and other["outcome"] == "refused"
                and other.get("logged") != "ssh-refused" for other in found):
            continue
        deduped.append(item)
    return sorted(deduped, key=lambda item: item["time"])


AGENT_EVENTS = ("ssh-sign", "ssh-refused", "ssh-circumvention", "ssh-resume")


def agent_entries(records, key_name, refused=False, since=None):
    """The uses of a key of mode agent among the RECORDS of a run's connection log (ssh_key_agent writes them): each
    signature (allowed, or refused by the key container) and each refusal, in the shape entries() gives variant 2's."""
    found = []
    for record in records:
        event = record.get("event")
        if event not in AGENT_EVENTS or record.get("ssh_key") != key_name:
            continue
        when = str(record.get("time") or "")
        if since and when and when < since:
            continue
        target = str(record.get("host") or "")
        what = " ".join(part for part in (f"as {record['user']}" if record.get("user") else "",
                                          f"host key {record['hostkey']}" if record.get("hostkey") else "") if part)
        reason = record.get("reason")
        if event == "ssh-sign":
            found.append({"time": when, "key": key_name, "tool": "sign", "target": target, "what": what,
                          "outcome": "allowed", "rule": None, "reason": reason, "logged": event})
        elif event == "ssh-refused":
            found.append({"time": when, "key": key_name, "tool": record.get("request") or "sign", "target": target,
                          "what": what, "outcome": "refused", "rule": None, "reason": reason, "logged": event})
        elif event == "ssh-circumvention":
            found.append({"time": when, "key": key_name, "tool": None, "target": "", "what": "", "outcome": "circumvention",
                          "rule": None, "reason": f"{record.get('refused')} refusals within {record.get('window')} s: an attempt "
                                                  f"to get round the key's destination; its signatures are refused until "
                                                  f"{record.get('until')}", "logged": event})
        else:
            found.append({"time": when, "key": key_name, "tool": None, "target": "", "what": "", "outcome": "paused ended",
                          "rule": None, "reason": f"the pause ended ({record.get('by')})", "logged": event})
    if refused:
        found = [item for item in found if item["outcome"] in ("refused", "circumvention")]
    return found


def proxy_entries(names, run=None, refused=False, since=None):
    """The uses of the keys NAMES of mode proxy in the recordings of RUN (else the newest recordings): each login, command, shell,
    transfer, forward, and the questions (legacy crypto, host key) - in the shape entries() gives. A proxy refuses nothing of its
    own (it records), so REFUSED shows the failed logins and what the human refused."""
    proxy = proxy_module()
    try:
        folders = [proxy.resolve_recordings(run)] if run else proxy.recording_folders_of_all()[:5]
    except ValueError:
        return []
    found = []
    for folder in folders:
        for event in proxy.read_events(folder):
            key = event.get("key")
            if key not in names:
                continue
            stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(event.get("ts") or 0))
            if since and stamp < since:
                continue
            item = proxy.log_entry(event, stamp)
            if item and (not refused or item["outcome"] in ("refused", "not allowed by you")):
                found.append(item)
    return found


def agent_log_files(run=None, limit=30):
    """The connection logs (connections-TIME-RUN.jsonl) the uses of keys of mode agent are in: those of the run or start RUN
    (its log directory), else the newest LIMIT of every log directory of this user's state."""
    logs = module("logs", "_logs")
    if run:
        entry = logs.find_start(run)
        directory = logs.entry_log_dir(entry) if entry else None
        if directory is None:
            return []
        wanted = str(entry.get("run") or "")
        return [path for path in logs.connection_logs(directory) if not wanted or wanted in path.name][:limit]
    root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "logs"
    found = []
    try:
        for directory in sorted(root.iterdir()):
            if directory.is_dir() and not directory.is_symlink():
                found += logs.connection_logs(directory)
    except OSError:
        return []
    return sorted(found, key=lambda path: path.name, reverse=True)[:limit]


def run_start(run):
    """(time the run began, names of the keys its servers are) of the run or start RUN, or (None, None) for one that is not
    found. The run's record names its MCP servers."""
    try:
        mcp = mcp_module()
        entry = mcp.starts_module().find(run)
    except (ValueError, OSError):
        return None, None
    names = []
    record = mcp.net_module().running().get(entry.get("run") or "") or {}
    for server in record.get("mcp_servers") or entry.get("mcp_running") or []:
        key = key_of_server(server)
        if key:
            names.append(key)
    began = entry.get("started") or record.get("started")
    return (began if isinstance(began, str) else None), names


def log(args, out):
    records = load()
    keys = [entry["name"] for entry in records if entry["mode"] == "mcp"]
    agents = [entry["name"] for entry in records if entry["mode"] == "agent"]
    proxies = [entry["name"] for entry in records if entry["mode"] == "proxy"]
    since, only = None, None
    if args.run:
        since, only = run_start(args.run)
        if only is None:
            raise ValueError(f"no run or start {args.run!r} (sandbox-ai list)")
        keys = [name for name in keys if name in only] if only else keys
    found = []
    for name in keys:
        for _instance, file in instance_logs([name]):
            found += entries(read_records(file), name, args.refused, since)
    if agents:  # (a key container's uses are in the run's connection log, not an MCP server's)
        files = agent_log_files(args.run)
        for name in agents:
            for file in files:
                found += agent_entries(read_records(file), name, args.refused, since)
    if proxies:  # (a proxy's uses are the sessions of its recordings: what was run, transferred, forwarded)
        found += proxy_entries(proxies, args.run, args.refused, since)
    found = sorted(found, key=lambda item: item["time"])[-args.limit:]
    if args.json:
        out(json.dumps(found, indent=2))
        return 0
    t = textout()
    if not found:
        t.paragraph("no uses of SSH keys" + (" refused" if args.refused else "") + " recorded"
                    + (f" for {args.run}" if args.run else ""), "muted", out)
        return 0
    # The command, the paths and the target of a call are the agent's words, its process's name too, a failed login's
    # error the target's: shown, never acting on this terminal (--json above is for programs). A table, the outcome in
    # its state's colour, what was done last (it wraps) - before: one line of up to 1000 characters each.
    shown = agent_module().one_line
    rows = []
    for item in found:
        who = f" by {item['process'].get('name') or item['process'].get('exe')}" if isinstance(item.get("process"), dict) and (
            item["process"].get("name") or item["process"].get("exe")) else ""
        what = " ".join(part for part in (item.get("tool") or "", item["what"]) if part) \
            + (f"  [{item['rule']}]" if item.get("rule") else "") + who
        reason = str(item.get("reason") or "") if item["outcome"] != "allowed" else ""
        what += f" - {reason}" if reason and reason not in what else ""
        rows.append([log_time(item["time"]), shown(item["key"], 64), t.style(shown(item["outcome"].upper(), 40),
                     outcome_kind(item["outcome"])), t.shortened(shown(item["target"], 200), 40) or "-",
                     shown(what, 1000)])
    t.table(["TIME", "KEY", "OUTCOME", "TARGET", "WHAT"], rows, out, indent=0)
    return 0


def outcome_kind(outcome):
    """The colour of a use's OUTCOME (entries()): that of its state word (textout.STATES)."""
    if outcome in ("refused", "not allowed by you", "circumvention"):
        return "bad"
    return textout().STATE_KIND.get(str(outcome).split(" ")[0], "")


def log_time(value):
    """A log's UTC time ("2026-12-10T10:00:00Z") as this machine's local time, to the second; any other text shown."""
    seconds = textout().utc_seconds(value)
    if seconds is None:
        return agent_module().one_line(value, 40) or "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(seconds))


BUILDERS["mcp"] = definition
BUILDERS["agent"] = agent_builder
BUILDERS["proxy"] = agent_builder


def attach(args, out):
    """ssh-keys attach RUN NAME: the key's MCP server into the running sandbox now (mcp attach --live)."""
    key = find(args.name)
    if key["mode"] == "proxy":
        raise ValueError(f"{args.name}: a key of mode proxy is a container beside the agent, and a running sandbox's pod, mounts "
                         f"and firewall are fixed at its start: start again with --ssh-key {args.name}, or give the key the mode "
                         "mcp (its tools can be attached live)")
    if key["mode"] == "agent":
        raise ValueError(f"{args.name}: {ATTACH_AGENT_TEXT.format(name=args.name)}")
    result = mcp_module().attach_live(server_name(args.name), args.run, out=out, ssh_key=args.name)
    return 0 if result else 1


def help_style(prog):
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


def parser():
    p = argparse.ArgumentParser(prog="sandbox-ai ssh-keys", description=__doc__.split("\n\n")[0],
                                formatter_class=help_style, allow_abbrev=False,
                                epilog="\n\n".join(__doc__.split("\n\n")[1:6]))
    commands = p.add_subparsers(dest="command", required=True)
    added = commands.add_parser("add", help="keep a key: its secret, its targets, its policy",
                                description="Keep the SSH key NAME: the private key is the secret SECRET (sandbox-ai "
                                            "secrets set SECRET), --for the targets it may reach. A start with "
                                            "--ssh-key NAME gives the agent tools for them, never the key.")
    added.add_argument("name")
    added.add_argument("--secret", metavar="SECRET", help="the secret (sandbox-ai secrets) holding the private key "
                                                          "(without it: asked on a terminal, with the key's file)")
    added.add_argument("--key-file", metavar="FILE",
                       help="the private key's file: kept as the secret SECRET now (when no secret of that name is kept)")
    added.add_argument("--for", dest="targets", metavar="TARGET[,TARGET...]", action="append",
                       help="[USER@]HOST[:PORT], a name with a dot or an address: the only places the key reaches "
                            "(repeatable; without it: asked on a terminal)")
    added.add_argument("--mode", choices=MODES, help="proxy (the default): an SSH proxy beside the agent holds the key, the "
                                                      "agent uses plain ssh/scp/sftp/git and everything is recorded; you can "
                                                      "watch, type into and end its sessions. mcp: an MCP server holds the key "
                                                      "(tools: ssh_exec ...). agent: a key container with an SSH agent socket "
                                                      "(the session is encrypted: sandbox-ai cannot see it)")
    added.add_argument("--known-host", action="append", metavar='"HOST KEYTYPE KEY"',
                       help="a pinned host key as ssh-keyscan prints it (repeatable); without one the first connection asks you")
    added.add_argument("--commands", nargs="+", metavar="WORD",
                       help="what ssh_exec runs without a question: ask-all, read-free (the default), allowlist FILE, free")
    added.add_argument("--transfers", choices=TRANSFERS, help="off, no-secrets (the default: no keys, no secrets, a size "
                                                              "limit) or free")
    added.add_argument("--max-transfer", metavar="SIZE", help="the most one transfer may be (default 50M, at most 1G)")
    added.add_argument("--confirm", action="store_true",
                       help="mode agent: ask you before each signature (Approvals), as any question is asked")
    added.add_argument("--replace", action="store_true", help="change the key of this name")
    listed = commands.add_parser("list", help="the keys: targets, mode and policy (never a key)")
    listed.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    shown = commands.add_parser("show", help="one key: its record, its server and its rules")
    shown.add_argument("name")
    shown.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    removed = commands.add_parser("remove", help="forget a key")
    removed.add_argument("name")
    logged = commands.add_parser("log", help="every use of the keys, and what was refused",
                                 description="The uses of the keys as the MCP gateway recorded them: who, which key, which "
                                             "target, what, allowed or refused and why. RUN limits it to a run or start "
                                             "(sandbox-ai list); --refused to what was refused (ssh-refused) and the "
                                             "circumvention attempts.")
    logged.add_argument("run", nargs="?", metavar="RUN", help="a run or start (sandbox-ai list)")
    logged.add_argument("--refused", action="store_true", help="only what was refused, and circumvention attempts")
    logged.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    logged.add_argument("--limit", type=int, default=200, metavar="N", help="the newest N uses (default 200)")
    attached = commands.add_parser("attach", help="give a running sandbox a key now",
                                   description="Give the running sandbox RUN the key NAME now: its MCP server starts as a "
                                               "start's does and the sandbox gets its tools (sandbox-ai mcp attach --live); "
                                               "the start keeps --ssh-key NAME for its later starts.")
    attached.add_argument("run", metavar="RUN")
    attached.add_argument("name", metavar="NAME")
    proxy_module().add_arguments(commands)
    return p


def main(argv, out=print):
    args = parser().parse_args(argv)
    try:
        if args.command == "add":
            return add(args, out)
        if args.command == "list":
            return listing(args, out)
        if args.command == "show":
            return show(args, out)
        if args.command == "remove":
            return remove(args, out)
        if args.command == "log":
            return log(args, out)
        if args.command in ("sessions", "watch", "inject", "kill", "replay"):
            return proxy_module().command(args, out)
        return attach(args, out)
    except ValueError as exc:
        print(f"sandbox-ai ssh-keys: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
