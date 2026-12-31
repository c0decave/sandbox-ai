#!/usr/bin/env python3
"""SSH keys the agent never sees, variant 3 (`sandbox-ai ssh-keys add NAME ... --mode proxy`, the default): an SSH proxy
(docs/design/ssh-proxy.md). This is its host side; the proxy itself, which runs in the container, is ssh_proxy_server.py.

What it is
  The agent runs plain `ssh`, `scp`, `sftp`, `git` over ssh, `rsync -e ssh` - no tool, no key, no agent socket. Beside the
  agent, in its sandbox's pod and on its network (so the sandbox's firewall, allow-list, kill switch and VPN hold for the
  proxy's connections to the targets as for the agent's own), runs a container of sandbox-ai's SSH image: an SSH server on
  the pod's loopback, one port per target (127.0.0.1:221NN), which logs in to the target with the real key. The key lives in
  that container's memory only; the agent's sandbox gets two read-only files: /etc/ssh/ssh_config.d/sandbox-ai.conf (each
  target's name -> 127.0.0.1:PORT, strict host key checking, no key, no agent) and /etc/ssh/ssh_known_hosts (the proxy's
  per-run host key), so `ssh HOST`, `scp`, `git clone ssh://HOST/...` work unchanged, by the target's own name.
  Everything the agent does there is RECORDED and nothing is judged (the human's decision, 2026-12-12): typed input and
  output of every session (asciicast v2), exec commands with their output, SFTP and scp per file, forwards (-L -D -R); no
  redaction. The human can watch a session live, type into it and end it: `sandbox-ai ssh-keys sessions|watch|inject|kill|
  replay`, the app's SSH sessions box (Sessions page) and the web interface's SSH sessions page.

The entry points (all in sandbox/agent_sandbox.py, marked "ssh proxy")
  check(a)                  at the options: the keys of mode proxy -> a.ssh_proxy_members (members of services.members)
  network_options / resolved_network   the targets' addresses open on their ports (--allow-tcp, source "ssh key NAME")
  prepare_run(a, session, cleanup, log_name)   at a real start: the run's folders, the host key, the two files and the
                            proxy's configuration; the agent's mounts (a.kit_mounts)
  create_command(...)       services.prepare_member's podman create line of the proxy's container
  ready_fixes(a) / prepare(a)   the SSH image there: its fix (sandbox-ai build ssh) in the start's plan, else refused with it
  record(a) / plan(a) / notes(a)   run.json, the dry run, what a start says

Standard library only (Python 3.9 and up).
"""
import base64
import collections
import contextlib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import struct
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
MODE = "proxy"
MEMBER_PREFIX = "sp-"                 # the container: POD-service-sp-NAME (services.container_name)
PORT_BASE = 22101                     # the first listening port on the sandbox's loopback; one per target, upward
PORT_LIMIT = 22400
SERVER_PATH = "/opt/sandbox-ai/ssh_proxy_server.py"   # in the image (sandbox/Containerfile.ssh)
PYTHON = "/opt/sshproxy/bin/python"                   # the image's virtual environment with asyncssh
CONFIG_PATH = "/sandbox-ssh/config.json"
REC_DIR = "/rec"                      # in the container: the run's recordings (a folder of the log directory)
CTL_DIR = "/run/ssh-ctl"              # in the container: the control socket's folder (the host's, 0700)
APPROVALS_DIR = "/run/ssh-approvals"  # in the container: its folder of questions (QuestionRelay carries them on)
CONFIG_FILE = "ssh-proxy-{name}.json"
AGENT_CONFIG = "ssh-proxy-ssh_config.conf"
AGENT_KNOWN = "ssh-proxy-known_hosts"
AGENT_CONFIG_TARGET = "/etc/ssh/ssh_config.d/sandbox-ai.conf"
AGENT_KNOWN_TARGET = "/etc/ssh/ssh_known_hosts"
KEY_ENV = "SANDBOX_AI_SSH_KEY"
HOSTKEY_ENV = "SANDBOX_AI_SSH_HOSTKEY"
LIMITS = {"memory": "512m", "cpus": "1", "pids": 256}
READY_TIMEOUT = 60
SOURCE_TEXT = "ssh key {name}"
SERVER = "sshproxy"
RECORDING_PREFIX = "ssh-"             # the recordings' folder in the log directory: ssh-TIME-RUN
ASK_TIMEOUT_DEFAULT = 60
TEXT_LIMIT = 300
# Said at `ssh-keys add` and in the docs, with the same words.
RECORDING_NOTICE = ("everything the agent types and everything it sees in an SSH session, every command it runs there, every "
                    "file it transfers (by name and size) and every forward it opens is RECORDED and NOT redacted - not "
                    "even with redact_activity on: passwords typed at a prompt are not in it (a terminal does not echo "
                    "them), a secret the target prints is")
WATCH_NOTICE = "you can watch a session live, type into it and end it: sandbox-ai ssh-keys sessions|watch|inject|kill|replay"
FORWARD_NOTICE = ("-L/-D forwards are opened from the TARGET's side (not from the sandbox); -R lets the target reach into the "
                  "sandbox's loopback: both are allowed and recorded")

_siblings = {}


def sibling(name):
    """The module NAME.py beside this file, loaded once, as a copy of its own."""
    loaded = _siblings.get(name)
    if loaded is None:
        spec = importlib.util.spec_from_file_location(f"sandbox_ai_{name}_for_ssh_proxy", HERE / f"{name}.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _siblings[name] = loaded
    return loaded


_launcher = None


def launcher():
    global _launcher
    if _launcher is None:
        spec = importlib.util.spec_from_file_location("agent_sandbox_for_ssh_proxy", HERE / "agent_sandbox.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _launcher = loaded
    return _launcher


def one_line(value, limit=TEXT_LIMIT):
    return "".join(c if c.isprintable() else "?" for c in str(value))[:limit]


# --- the per-run host key (an Ed25519 key without any library: RFC 8032) ---------------------------------------------------

_P = 2 ** 255 - 19
_D = -121665 * pow(121666, -1, _P) % _P
_Q = 2 ** 252 + 27742317777372353535851937790883648493
_BY = 4 * pow(5, -1, _P) % _P


def _x_of(y, sign):
    x2 = (y * y - 1) * pow(_D * y * y + 1, -1, _P) % _P
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P:
        x = x * pow(2, (_P - 1) // 4, _P) % _P
    if x & 1 != sign:
        x = _P - x
    return x


_B = (_x_of(_BY, 0), _BY, 1, _x_of(_BY, 0) * _BY % _P)


def _add(p, q):
    a, b = (p[1] - p[0]) * (q[1] - q[0]) % _P, (p[1] + p[0]) * (q[1] + q[0]) % _P
    c, d = 2 * p[3] * q[3] * _D % _P, 2 * p[2] * q[2] % _P
    e, f, g, h = b - a, d - c, d + c, b + a
    return (e * f % _P, g * h % _P, f * g % _P, e * h % _P)


def _scalar(point, scalar):
    result = (0, 1, 1, 0)
    while scalar:
        if scalar & 1:
            result = _add(result, point)
        point = _add(point, point)
        scalar >>= 1
    return result


def ed25519_public(seed):
    """The public key (32 bytes) of the Ed25519 SEED (32 bytes)."""
    digest = hashlib.sha512(seed).digest()
    a = int.from_bytes(digest[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    x, y, z, _t = _scalar(_B, a)
    zinv = pow(z, -1, _P)
    x, y = x * zinv % _P, y * zinv % _P
    return (y | ((x & 1) << 255)).to_bytes(32, "little")


def _string(data):
    data = data.encode() if isinstance(data, str) else bytes(data)
    return struct.pack(">I", len(data)) + data


def host_key(seed=None, comment="sandbox-ai-ssh-proxy"):
    """(the private key as an OpenSSH file's text, the public key as `ssh-ed25519 BASE64`) of a new Ed25519 key (of SEED: tests)."""
    seed = seed or secrets.token_bytes(32)
    public = ed25519_public(seed)
    blob = _string("ssh-ed25519") + _string(public)
    check = secrets.token_bytes(4)
    body = check + check + _string("ssh-ed25519") + _string(public) + _string(seed + public) + _string(comment)
    body += bytes(range(1, 8 - len(body) % 8 + 1)) if len(body) % 8 else b""
    raw = b"openssh-key-v1\0" + _string("none") + _string("none") + _string("") + struct.pack(">I", 1) + _string(blob) + _string(body)
    encoded = base64.b64encode(raw).decode()
    lines = [encoded[i:i + 70] for i in range(0, len(encoded), 70)]
    begin, end = "-----BEGIN " + "OPENSSH PRIVATE KEY" + "-----", "-----END " + "OPENSSH PRIVATE KEY" + "-----"
    return "\n".join([begin, *lines, end]) + "\n", "ssh-ed25519 " + base64.b64encode(blob).decode()


# --- the records and the targets -------------------------------------------------------------------------------------------

def key_names(a):
    names = getattr(a, "ssh_key", None) or []
    names = [names] if isinstance(names, str) else list(names)
    return list(dict.fromkeys(str(n) for n in names))


def proxy_records(a, lookup=None):
    """[record] of the --ssh-key keys whose mode is proxy (ValueError for one that does not exist)."""
    lookup = lookup or (lambda name: sibling("ssh_keys").find(name))
    found = []
    for name in key_names(a):
        try:
            record = lookup(name)
        except ValueError as exc:
            raise ValueError(f"--ssh-key {name}: {exc}") from None
        if record.get("mode") == MODE:
            found.append(record)
    return found


def targets_of(record):
    """[{"user", "host", "port", "address", "text"}] of the record's targets (public Git hosts never)."""
    agent = sibling("ssh_key_agent")
    return [{**target, "text": agent.target_text(target)} for target in agent.key_targets(record)]


def pinned_lines(record, target):
    """The "HOST KEYTYPE KEY" lines of the record's pinned host keys that name TARGET (a plain host: any port; [HOST]:PORT: that one)."""
    found = []
    for line in record.get("known_hosts") or []:
        pattern = line.split()[0].lower()
        if pattern.startswith("["):
            host, _, rest = pattern[1:].partition("]")
            port = int(rest[1:]) if rest.startswith(":") and rest[1:].isdigit() else 22
            if host == target["host"] and port == target["port"]:
                found.append(line)
        elif pattern.split(",")[0] == target["host"] or target["host"] in pattern.split(","):
            found.append(line)
    return found


def member_name(record):
    return MEMBER_PREFIX + record["name"]


def allocate(a, records, taken=()):
    """{(key name, target text): port}: one listening port per target, from PORT_BASE up, none that is reserved (the connection
    proxy's, DNS, Tor, a port of the host, a --service's or ARTEX's)."""
    used = set(taken)
    for service in getattr(a, "services", None) or []:
        used |= set(service.get("ports", []))
    try:
        l = launcher()
        used |= set(l.load_services_module().reserved_ports(l, a))
    except Exception:  # noqa: BLE001 - the launcher's list is a refinement; the base ports are mostly free anyway
        pass
    ports, port = {}, PORT_BASE
    for record in records:
        for target in targets_of(record):
            while port in used:
                port += 1
            if port > PORT_LIMIT:
                raise ValueError("--ssh-key: no free port for the SSH proxy's targets")
            ports[(record["name"], target["text"])] = port
            used.add(port)
    return ports


# --- the files of the agent's sandbox ---------------------------------------------------------------------------------------

def agent_config(entries):
    """The text of /etc/ssh/ssh_config.d/sandbox-ai.conf: each target's name (and its address form) -> the proxy's port on the
    loopback, the proxy's host key checked strictly against /etc/ssh/ssh_known_hosts, no key, no agent, no forwarding of either."""
    lines = ["# sandbox-ai: the SSH proxy (read-only; sandbox-ai ssh-keys). Your ssh logs in to these hosts through it, by their",
             "# own names; the real key is not here. Everything done there is recorded and the human can watch it.", ""]
    for entry in entries:
        lines += [f"Host {entry['host']}", "    HostName 127.0.0.1", f"    Port {entry['listen']}",
                  f"    HostKeyAlias {entry['host']}", "    HostKeyAlgorithms ssh-ed25519",
                  "    StrictHostKeyChecking yes", "    UserKnownHostsFile /dev/null",
                  f"    GlobalKnownHostsFile {AGENT_KNOWN_TARGET}", "    ForwardAgent no", "    ForwardX11 no",
                  "    IdentityFile none", "    IdentitiesOnly yes", "    PreferredAuthentications none",
                  "    ProxyCommand none", "    ProxyJump none", "    CanonicalizeHostname no"]
        if entry.get("user"):
            lines.append(f"    User {entry['user']}")
        lines.append("")
    return "\n".join(lines)


def agent_known_hosts(entries, public):
    """/etc/ssh/ssh_known_hosts: the proxy's per-run host key for every target name."""
    names = list(dict.fromkeys(entry["host"] for entry in entries))
    return "".join(f"{name} {public}\n" for name in names)


def agent_entries(a, records, ports):
    """[{"host", "listen", "user", ...}] for the agent's config: one per target, in the record's order. The same host named by two
    targets (two ports) is given the first one's port: a name is one place for the agent's ssh."""
    found, seen = [], set()
    for record in records:
        for target in targets_of(record):
            if target["host"] in seen:
                continue
            seen.add(target["host"])
            found.append({"host": target["host"], "listen": ports[(record["name"], target["text"])], "user": target["user"],
                          "key": record["name"]})
    return found


def server_config(a, record, ports, run, rec_dir, ask_timeout):
    """The proxy container's configuration for the key RECORD (no secret in it)."""
    targets = []
    for target in targets_of(record):
        targets.append({"listen": ports[(record["name"], target["text"])], "host": target["host"], "port": target["port"],
                        "user": target["user"], "known_hosts": pinned_lines(record, target)})
    return {"key": record["name"], "run": run, "targets": targets, "rec_dir": REC_DIR, "ctl_dir": CTL_DIR,
            "approvals_dir": APPROVALS_DIR, "ask_timeout": ask_timeout, "bind": "127.0.0.1"}


# --- check, network ---------------------------------------------------------------------------------------------------------

def check(a, l=None, lookup=None, ports_only=False):
    """The keys of mode proxy of --ssh-key: a.ssh_proxy_members gets one member per key (services.members), a.ssh_proxy_names their
    names. ValueError for whatever the launcher refuses."""
    a.ssh_proxy_members = []
    a.ssh_proxy_names = []
    records = proxy_records(a, lookup)
    if not records:
        return []
    l = l or launcher()
    first = records[0]["name"]
    if a.backend != "podman":
        raise ValueError(f"--ssh-key {first}: the SSH proxy is a container in the sandbox's Podman pod, beside the agent; "
                         "Bubblewrap has no pod: give the key the mode mcp (an MCP server) or agent (a key container with an "
                         "SSH agent socket)")
    if a.podman_url:
        raise ValueError(f"--ssh-key {first}: the SSH proxy's recordings and control socket are folders of this computer; "
                         "with --podman-url use the mode mcp, or start it on that machine (sandbox-ai hosts run HOST -- ...)")
    if getattr(a, "mcp_socket_dir", None) or getattr(a, "helper_of", None):
        raise ValueError("--ssh-key is for an agent's start; an MCP server's or helper's sandbox has none")
    if a.offline:
        raise ValueError(f"--ssh-key {first} needs the network to its targets; drop --offline")
    for record in records:
        targets_of(record)       # (a public Git host or a bad target stops the start here)
    ports = allocate(a, records)
    a.ssh_proxy_ports = ports
    for record in records:
        a.ssh_proxy_members.append({
            "name": member_name(record), "ssh_proxy": True, "key": record["name"], "image": "ssh", "user": "0:0",
            "ports": [port for (name, _), port in ports.items() if name == record["name"]],
            "ready": min(port for (name, _), port in ports.items() if name == record["name"]),
            "ready_timeout": READY_TIMEOUT, "env": [], "secrets": [], "data": [], "keep": False, "read_only": True,
            **LIMITS, "record": {"image": None, "id": None, "kind": "sandbox-ai"}})
        a.ssh_proxy_names.append(record["name"])
    return a.ssh_proxy_members


def network_options(a, lookup=None):
    """At the options: the targets that are addresses become --allow-tcp ADDRESS:PORT (source "ssh key NAME"); names are opened
    once resolved (resolved_network)."""
    try:
        records = proxy_records(a, lookup)
    except ValueError:
        return
    if a.offline:
        return
    for record in records:
        for target in targets_of(record):
            if target["address"]:
                if target["text"] not in a.allow_tcp:
                    a.allow_tcp.append(target["text"])
                a.implied_allows.setdefault(f"tcp:{target['text']}", SOURCE_TEXT.format(name=record["name"]))


def resolved_network(a, hosts, resolve_names, lookup=None):
    """After the launcher resolved its hosts: each target that is a name is resolved, pinned ({name: addresses} goes to /etc/hosts
    and the resolver) and opened on its port alone (--allow-tcp ADDRESS:PORT; source "ssh key NAME")."""
    try:
        records = proxy_records(a, lookup)
    except ValueError:
        return {}
    if a.offline:
        return {}
    agent = sibling("ssh_key_agent")
    pins = {}
    for record in records:
        for target in targets_of(record):
            if target["address"]:
                continue
            addresses = (hosts or {}).get(target["host"])
            if addresses is None:
                addresses = resolve_names([target["host"]])[target["host"]]
                pins[target["host"]] = addresses
            if not addresses:
                raise ValueError(f"--ssh-key {record['name']}: {target['host']} does not resolve")
            for address in addresses:
                text = agent.target_text({"host": address, "port": target["port"]})
                if text not in a.allow_tcp:
                    a.allow_tcp.append(text)
                a.implied_allows.setdefault(f"tcp:{text}", SOURCE_TEXT.format(name=record["name"]))
    return pins


# --- the run's folders and files ---------------------------------------------------------------------------------------------

def run_folder(a, l=None):
    """The run's SSH folder on this computer (beside the run's directory, only yours): ctl/ (the control socket)."""
    l = l or launcher()
    if getattr(a, "control_dir", None):
        return Path(a.control_dir).with_name(Path(a.control_dir).name + ".ssh")
    return l.runs_dir() / f"{a.run_id}.ssh"


def recordings_folder(a, log_name):
    """Where the run's recordings are: SSH-TIME-RUN in the run's log directory (beside connections-TIME-RUN.jsonl, which the
    agent's sandbox cannot read either: Firejail hides the log directory from the agent)."""
    stem = re.sub(r"^connections-", "", re.sub(r"\.jsonl$", "", log_name or f"{time.strftime('%Y%m%d-%H%M%S')}-{a.run_id}"))
    return Path(os.path.expanduser(str(a.log_dir))) / f"{RECORDING_PREFIX}{stem}"


def write_private(path, text, mode=0o600):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), mode)
    with os.fdopen(descriptor, "w") as stream:
        stream.write(text)
    os.chmod(path, mode)
    return path


QUESTION_KINDS = ("ssh-legacy-crypto", "ssh-pin-host")   # what the proxy asks (ssh_proxy_server.py); no other kind passes
QUESTION_ID = re.compile(r"[0-9]{1,12}-[0-9]{1,10}-[0-9]{1,10}")
QUESTION_BYTES = 1 << 14                                  # one question, answer or result
QUESTIONS_OPEN = 64                                       # questions of one proxy asked at once
QUESTIONS_SEEN = 4096                                     # IDs of one proxy looked at in a run; no more are taken


class QuestionRelay:
    """The proxy container's questions to the human (review 0.2.80 B: the container had the run's whole approvals folder,
    read-write, and could answer the questions of the connection proxy and the supervisor). The container has a folder of
    its own (OWN, mounted at APPROVALS_DIR); this thread of the launcher - the run's supervisor on the host - carries
    only its questions of the kinds QUESTION_KINDS into the run's approvals folder (SHARED) under IDs it makes itself, the
    human's answer to such a question back into OWN and the container's result (.done) to SHARED. The container names
    no file of SHARED: an answer, a result or a question it writes for anything else goes nowhere."""

    def __init__(self, own, shared, interval=0.2, clock=time.time):
        self.own, self.shared, self.interval, self.clock = Path(own), Path(shared), interval, clock
        self.open = {}          # the container's ID -> [the run's ID, the answer given back]
        self.seen = set()       # the container's IDs looked at (carried or not): once
        self.counter = 1000000
        self.stopping, self.thread = threading.Event(), None

    @staticmethod
    def read(path):
        """The JSON object in PATH (a regular file of at most QUESTION_BYTES; a link is not followed), or None."""
        try:
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
        except OSError:
            return None
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                return None
            data = os.read(descriptor, QUESTION_BYTES + 1)
        except OSError:
            return None
        finally:
            os.close(descriptor)
        if len(data) > QUESTION_BYTES:
            return None
        try:
            found = json.loads(data)
        except (ValueError, RecursionError):
            return None
        return found if isinstance(found, dict) else None

    @staticmethod
    def put(path, document, new=False):
        """DOCUMENT as the file PATH, atomically; with NEW only when PATH does not exist (False when it does)."""
        # (a file of its own, made here: the folder may be the container's, and a link it left under a name it can
        # tell - the old ".NAME.relay" - was written through, into a file of the host: review 0.2.80 f)
        for _ in range(100):
            temporary = path.with_name(f".{path.name}.{os.urandom(8).hex()}.relay")
            try:
                descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                                     | getattr(os, "O_CLOEXEC", 0), 0o600)
                break
            except FileExistsError:
                continue
        else:
            raise FileExistsError(str(path))
        with os.fdopen(descriptor, "w") as stream:
            json.dump(document, stream)
        try:
            if new:
                os.link(temporary, path)
            else:
                os.replace(temporary, path)
            return True
        except FileExistsError:
            return False
        finally:
            with contextlib.suppress(OSError):
                os.unlink(temporary)

    def step(self):
        """One look: new questions out, answers in, results out."""
        try:
            names = sorted(name for name in os.listdir(self.own) if name.endswith(".json"))[:4 * QUESTIONS_OPEN]
        except OSError:
            names = []
        for name in names:
            ident = name[:-5]
            if ident in self.seen or not QUESTION_ID.fullmatch(ident):
                continue
            if len(self.open) >= QUESTIONS_OPEN or len(self.seen) >= QUESTIONS_SEEN:
                break  # (a container that makes IDs without end never grows what the launcher keeps of them)
            self.seen.add(ident)
            question = self.read(self.own / name)
            if question is None or question.get("kind") not in QUESTION_KINDS:
                continue
            while True:  # an ID of the run's own: no question of the connection proxy or the supervisor is ever named
                self.counter += 1
                mine = f"{int(self.clock())}-{os.getpid()}-{self.counter}"
                if self.put(self.shared / f"{mine}.json", {**question, "id": mine}, new=True):
                    break
            self.open[ident] = [mine, False]
        for ident, state in list(self.open.items()):
            mine = state[0]
            if not state[1]:
                answer = self.read(self.shared / f"{mine}.answer")
                if answer is not None:
                    self.put(self.own / f"{ident}.answer", answer)
                    state[1] = True
            result = self.read(self.own / f"{ident}.done")
            if result is not None:
                self.put(self.shared / f"{mine}.done", result, new=True)
                del self.open[ident]

    def start(self):
        def loop():
            while not self.stopping.wait(self.interval):
                with contextlib.suppress(Exception):  # a look that fails is made again
                    self.step()
        self.thread = threading.Thread(target=loop, name="ssh-proxy-questions", daemon=True)
        self.thread.start()
        return self

    def stop(self):
        self.stopping.set()
        if self.thread is not None:
            self.thread.join(5)
        with contextlib.suppress(Exception):
            self.step()  # what the container concluded last still reaches the human's list


def prepare_run(a, session, cleanup, log_name=None, secret=None, key_of=None):
    """At a real start (after the run's control directory exists): for each key of mode proxy its recordings and control folders,
    the proxy's configuration, the per-run host key, and the agent's two read-only files (mounted at AGENT_CONFIG_TARGET and
    AGENT_KNOWN_TARGET). Raises ValueError, saying why (a secret missing, a key that is none). Returns the notes' facts."""
    members = getattr(a, "ssh_proxy_members", None) or []
    a.ssh_proxy = None
    if not members:
        return None
    l = launcher()
    if not getattr(a, "log_dir", None):
        raise ValueError(f"--ssh-key {members[0]['key']}: the SSH proxy's recordings go to the run's log directory "
                         "(--log-dir): the proxy needs one to keep them")
    get = secret or sibling("ssh_key_agent")._secret_value
    mcp = sibling("ssh_mcp")
    records = proxy_records(a)
    folder = run_folder(a, l)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder.chmod(0o700)
    cleanup.callback(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
    recordings = recordings_folder(a, log_name)
    recordings.mkdir(mode=0o700, parents=True, exist_ok=True)
    recordings.chmod(0o700)
    ctl = folder / "ctl"
    ctl.mkdir(mode=0o700, exist_ok=True)
    ctl.chmod(0o700)
    approvals = Path(a.control_dir) / "approvals"
    approvals.mkdir(mode=0o700, exist_ok=True)
    questions = folder / "questions"  # each container's own folder below it: it never sees the run's approvals
    questions.mkdir(mode=0o700, exist_ok=True)
    questions.chmod(0o700)
    private, public = (key_of or host_key)()
    keys, ports = {}, getattr(a, "ssh_proxy_ports")
    for record in records:
        value = get(record["secret"])
        if value is None:
            raise ValueError(f"--ssh-key {record['name']}: no secret {record['secret']}; keep one with: sandbox-ai secrets "
                             f"set {record['secret']}")
        try:
            text = mcp.key_text(value)
        except ValueError as exc:
            raise ValueError(f"--ssh-key {record['name']}: the secret {record['secret']}: {exc}") from None
        keys[record["name"]] = text
        document = server_config(a, record, ports, a.run_id, str(recordings), int(getattr(a, "ask_timeout", None) or ASK_TIMEOUT_DEFAULT))
        write_private(Path(session) / CONFIG_FILE.format(name=record["name"]), json.dumps(document, indent=2), 0o644)
    entries = agent_entries(a, records, ports)
    write_private(Path(session) / AGENT_CONFIG, agent_config(entries), 0o644)
    write_private(Path(session) / AGENT_KNOWN, agent_known_hosts(entries, public), 0o644)
    a.kit_mounts = [*getattr(a, "kit_mounts", []), (Path(session) / AGENT_CONFIG, AGENT_CONFIG_TARGET, "ro"),
                    (Path(session) / AGENT_KNOWN, AGENT_KNOWN_TARGET, "ro")]
    own, relays = {}, []
    for record in records:
        own[record["name"]] = questions / record["name"]
        own[record["name"]].mkdir(mode=0o700, exist_ok=True)
        relays.append(QuestionRelay(own[record["name"]], approvals).start())
        cleanup.callback(relays[-1].stop)  # (before the folder goes: callbacks run last first)
    a.ssh_proxy = {"folder": folder, "ctl": ctl, "recordings": recordings, "approvals": approvals, "session": Path(session),
                   "host_key": private, "public": public, "keys": keys, "entries": entries, "questions": own,
                   "relays": relays}
    amend_run_record(a, l)
    return a.ssh_proxy


def amend_run_record(a, l=None):
    """The run's run.json (written when the run was registered, before these folders were made) gets "ssh_proxy": the control socket's
    folder, the recordings' folder and the containers - where `sandbox-ai ssh-keys sessions`, the app and the web interface find the
    running proxy. No run.json (a test without a registered run): nothing."""
    l = l or launcher()
    path = Path(a.control_dir) / "run.json"
    try:
        document = json.loads(path.read_text())
    except (OSError, ValueError, RecursionError):
        return False
    document["ssh_proxy"] = record(a, l.pod_name(a, a.run_id))
    temporary = path.with_name(f".run.json.{os.getpid()}.tmp")
    write_private(temporary, json.dumps(document))
    os.replace(temporary, path)
    return True


# --- the container -----------------------------------------------------------------------------------------------------------

def tools_missing(l, tools):
    """The refusal for host TOOLS that are not installed, with the package fix of the launcher's fix plan
    (fixes.tools_missing: asked about with everything else the start lacks)."""
    fixes = getattr(l, "FIXES", None)
    return fixes.tools_missing(tools) if fixes else ValueError(f"Required tool missing: {tools[0]}")


def image_facts(a, l=None, run=None):
    """(the ID of sandbox-ai's SSH image in this machine's Podman, the hash of the files it was built from), or None (not there, or
    not sandbox-ai's: its label sandbox-ai.role must be ssh)."""
    l = l or launcher()
    run = run or subprocess.run
    keys = sibling("ssh_keys")
    try:
        done = run(l.podman_command(a, "image", "inspect", "--format",
                                    '{{.Id}} {{index .Labels "sandbox-ai.role"}} {{index .Labels "sandbox-ai.build-hash"}}',
                                    keys.IMAGE_TAG), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    except FileNotFoundError:
        raise tools_missing(l, ["podman"]) from None
    words = (done.stdout or "").split()
    if done.returncode != 0 or len(words) < 2 or words[1] != "ssh" or not re.fullmatch(r"(?:sha256:)?[0-9a-f]{64}", words[0]):
        return None
    return (words[0][len("sha256:"):] if words[0].startswith("sha256:") else words[0]), (words[2] if len(words) > 2 else "")


def image_id(a, l=None, run=None):
    """The ID of sandbox-ai's SSH image in this machine's Podman, or None (see image_facts)."""
    found = image_facts(a, l, run)
    return found[0] if found else None


def image_problem(a, l=None, run=None):
    """(the SSH image's ID, None) when it is there and built from this sandbox-ai's files, else (None, why not: the
    refusal's text)."""
    members = getattr(a, "ssh_proxy_members", None) or []
    found = image_facts(a, l, run)
    keys = sibling("ssh_keys")
    if found is None:
        return None, (f"--ssh-key {members[0]['key']}: sandbox-ai's SSH image {keys.IMAGE_TAG} is not there (nothing "
                      "is pulled at a start); build it once: sandbox-ai build ssh (it holds the SSH proxy: asyncssh "
                      "and liboqs)")
    if found[1] != keys.build_hash():
        return None, (f"--ssh-key {members[0]['key']}: the SSH image {keys.IMAGE_TAG} was built from other files than "
                      "this sandbox-ai's (one from before the SSH proxy has neither its program nor asyncssh): build it "
                      "again with sandbox-ai build ssh")
    return found[0], None


def ready_fixes(a, l=None, run=None):
    """[the fix that builds the SSH image] when a start with keys of mode proxy lacks it (ssh_keys.image_fix, id
    image:ssh), else []: the start's plan lists it (launcher late_fixes), a terminal is asked, the app has a button."""
    if not getattr(a, "ssh_proxy_members", None):
        return []
    found, why = image_problem(a, l, run)
    if found is not None:
        return []
    return [sibling("ssh_keys").image_fix("ssh", missing=why, ident="image:ssh")]


def prepare(a, l=None, run=None):
    """At a real start: the SSH image is there (sandbox-ai build ssh) and was built from this sandbox-ai's files (the label
    sandbox-ai.build-hash: a build from before the proxy has neither its program nor asyncssh); its ID is what the containers are
    made of. Not: a ValueError with its fix (ready_fixes)."""
    members = getattr(a, "ssh_proxy_members", None) or []
    if not members:
        return None
    found, why = image_problem(a, l, run)
    if found is None:
        refusal = ValueError(why)
        refusal.fixes = [sibling("ssh_keys").image_fix("ssh", missing=why, ident="image:ssh")]
        raise refusal
    for member in members:
        member["record"]["id"] = found
    return found


def mounts(a, session, member):
    """[(host path, container path, mode)] of the proxy's container."""
    state = a.ssh_proxy
    return [(Path(session) / "resolv.conf", "/etc/resolv.conf", "ro"), (Path(session) / "hosts", "/etc/hosts", "ro"),
            (Path(session) / CONFIG_FILE.format(name=member["key"]), CONFIG_PATH, "ro"),
            (state["recordings"], REC_DIR, "rw"), (state["ctl"], CTL_DIR, "rw"),
            (state["questions"][member["key"]], APPROVALS_DIR, "rw")]


def create_command(a, pod, service, session, l=None, limits=None):
    """(podman create command, its environment) of the proxy's container in POD: created only (services.launch proves its
    namespaces before it starts it). The key and the host key go in podman's environment (--env NAME), never on a command line or
    into a file of this computer."""
    l = l or launcher()
    services = l.load_services_module()
    limits = services.enforceable(a, l) if limits is None else limits
    image = (service.get("record") or {}).get("id")
    if not image:
        raise ValueError("the SSH image was not checked (sandbox-ai build ssh)")
    state = a.ssh_proxy
    if not state:
        raise ValueError("the SSH proxy's folders were not made (ssh_proxy.prepare_run)")
    argv = l.podman_command(a, "create", "--pull=never", "--pod", pod, "--name", services.container_name(pod, service),
                            "--label", f"{l.RUN_LABEL}={a.run_id}", "--label", f"{services.SERVICE_LABEL}={service['name']}",
                            "--user", "0:0", "--cap-drop=ALL", "--security-opt=no-new-privileges", "--init", "--read-only",
                            "--log-driver=k8s-file", "--log-opt", "max-size=10mb", "--image-volume=tmpfs",
                            "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=32m", "--env", KEY_ENV, "--env", HOSTKEY_ENV)
    if "memory" in limits:
        argv += ["--memory", service["memory"]]
    if "cpus" in limits:
        argv += ["--cpus", str(service["cpus"])]
    if "pids" in limits:
        argv += ["--pids-limit", str(service["pids"])]
    machine = l.on_machine(a)
    for source, target, mode in mounts(a, session, service):
        if machine and target == CTL_DIR:
            continue
        argv += l.mount_option(source, target, mode)
    if machine:  # (macOS: no socket can be made in a folder of the Mac shared into podman machine's VM - EINVAL; the
        # host reaches the control socket through podman exec of the server's ctl instead: link_for)
        argv += ["--tmpfs", f"{CTL_DIR}:rw,nosuid,nodev,noexec,mode=0700,size=1m"]
    return argv + ["--entrypoint", PYTHON, image, "-I", SERVER_PATH, "serve", "--config", CONFIG_PATH], \
        {KEY_ENV: state["keys"][service["key"]], HOSTKEY_ENV: state["host_key"]}


def plan(a, l=None):
    """The dry run's account of the SSH proxy, or None without one."""
    members = getattr(a, "ssh_proxy_members", None) or []
    if not members:
        return None
    ports = getattr(a, "ssh_proxy_ports", {})
    return {"containers": [{"container": f"POD-service-{member['name']}", "key": member["key"], "user": "0:0 (in the pod's user "
                            "namespace: the host user)", "capabilities": "none (--cap-drop=ALL, no-new-privileges)",
                            "read_only": True, "limits": dict(LIMITS),
                            "listens": [f"127.0.0.1:{port} -> {target}" for (name, target), port in ports.items()
                                        if name == member["key"]]} for member in members],
            "agent_files": {AGENT_CONFIG_TARGET: "each target's name -> 127.0.0.1:PORT, strict host key checking, no key",
                            AGENT_KNOWN_TARGET: "the proxy's host key of this run"},
            "network": "the pod's own, which is the agent's: its firewall, allow-list, kill switch and VPN (the targets are "
                       "opened on their ports: source \"ssh key NAME\")",
            "recorded": RECORDING_NOTICE, "live": WATCH_NOTICE, "forwards": FORWARD_NOTICE,
            "key": "in the container's memory only (the environment of its start); never a file of this computer or of the agent's "
                   "sandbox"}


def notes(a):
    """What a start with a proxy key says about it before it runs."""
    members = getattr(a, "ssh_proxy_members", None) or []
    if not members:
        return []
    ports = getattr(a, "ssh_proxy_ports", {})
    found = []
    for member in members:
        shown = ", ".join(f"{target} (127.0.0.1:{port})" for (name, target), port in ports.items() if name == member["key"])
        found.append(f"ssh key {member['key']}: the SSH proxy (a container beside the agent) holds the key; the agent's plain ssh, "
                     f"scp, sftp and git reach {shown} through it - no key, no tool, no agent socket")
    found.append(f"ssh proxy: {RECORDING_NOTICE}; {WATCH_NOTICE}")
    found.append(f"ssh proxy: {FORWARD_NOTICE}")
    return found


def record(a, pod):
    """The proxy in run.json (the CLI, the app and the web interface find the run's sessions here)."""
    members = getattr(a, "ssh_proxy_members", None) or []
    state = getattr(a, "ssh_proxy", None)
    if not members or not state:
        return None
    services = launcher().load_services_module()
    return {"keys": [{"key": member["key"], "container": services.container_name(pod, member)} for member in members],
            "ctl": str(state["ctl"]), "recordings": str(state["recordings"]), "folder": str(state["folder"]),
            "python": PYTHON, "server": SERVER_PATH}


# --- the control socket: from the host (a unix socket; podman exec where a socket does not cross) ------------------------------

class Link:
    """One line-oriented conversation with a running proxy's control socket."""

    def __init__(self, socket_path=None, exec_argv=None, timeout=15.0):
        self.socket_path, self.exec_argv, self.timeout = socket_path, exec_argv, timeout
        self.stream = None
        self.process = None
        self.connection = None

    def open(self):
        if self.socket_path and os.path.exists(self.socket_path):
            try:
                self.connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.connection.settimeout(self.timeout)
                self.connection.connect(str(self.socket_path))
                self.stream = self.connection.makefile("rwb")
                return self
            except OSError:    # (a socket file that no one listens behind: on macOS the VM's socket seen in a shared folder)
                self.connection.close()
                self.connection = None
                if not self.exec_argv:
                    raise
        if self.exec_argv:
            self.process = subprocess.Popen(self.exec_argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=subprocess.DEVNULL, bufsize=0)
            self.stream = _Pair(self.process.stdout, self.process.stdin)
        else:
            raise OSError("the proxy's control socket is not there (the run has ended, or it has no SSH proxy)")
        return self

    def send(self, document):
        self.stream.write(json.dumps(document).encode() + b"\n")
        self.stream.flush()

    def read(self):
        line = self.stream.readline(1 << 24)
        if not line:
            return None
        return json.loads(line)

    def request(self, document):
        self.send(document)
        answer = self.read()
        if answer is None:
            raise OSError("the proxy closed the control socket")
        return answer

    def close(self):
        with contextlib.suppress(Exception):
            if self.stream:
                self.stream.close()
        with contextlib.suppress(Exception):
            if self.connection:
                self.connection.close()
        if self.process is not None:
            with contextlib.suppress(Exception):
                self.process.terminate()
                self.process.wait(timeout=5)

    def __enter__(self):
        return self.open()

    def __exit__(self, *exc):
        self.close()


class _Pair:
    def __init__(self, source, sink):
        self.source, self.sink = source, sink

    def readline(self, limit=-1):
        return self.source.readline(limit)

    def write(self, data):
        self.sink.write(data)

    def flush(self):
        self.sink.flush()

    def close(self):
        with contextlib.suppress(Exception):
            self.sink.close()


# --- finding a run ---------------------------------------------------------------------------------------------------------

def running_runs(runs=None):
    """[{"run", "name", "ssh_proxy": {...}}] of the running sandboxes that have an SSH proxy (their run.json)."""
    if runs is None:
        runs = sibling("ssh_keys").mcp_module().net_module().running()
    found = []
    for run, record in runs.items():
        if isinstance(record, dict) and isinstance(record.get("ssh_proxy"), dict):
            found.append({"run": run, "name": record.get("name") or run, "ssh_proxy": record["ssh_proxy"],
                          "podman_url": record.get("podman_url"), "pod": record.get("pod")})
    return found


def choose_run(runs, wanted=None):
    """The one of RUNS (running_runs) named WANTED (its run or name); without a name the only one. ValueError, saying what
    there is, otherwise."""
    if wanted:
        for found in runs:
            if wanted in (found["run"], found["name"]):
                return found
        raise ValueError(f"no running sandbox {wanted!r} with an SSH proxy" +
                         (f" (those with one: {', '.join(r['name'] for r in runs)})" if runs else ""))
    if not runs:
        raise ValueError("no running sandbox has an SSH proxy (start one with --ssh-key NAME, a key of mode proxy)")
    if len(runs) > 1:
        raise ValueError("several sandboxes have an SSH proxy; name one: " + ", ".join(r["name"] for r in runs))
    return runs[0]


def link_for(found, key=None):
    """A Link to the proxy of the run FOUND (running_runs' entry): its unix socket, or podman exec where the socket does not cross
    (macOS: the engine's machine)."""
    state = found["ssh_proxy"]
    containers = state.get("keys") or []
    chosen = next((c for c in containers if c["key"] == key), None) if key else (containers[0] if containers else None)
    argv = None
    if chosen:
        url = found.get("podman_url")
        argv = ["podman", *(["--remote", "--url", url] if url else []), "exec", "-i", chosen["container"], state.get("python", PYTHON),
                "-I", state.get("server", SERVER_PATH), "ctl"]
    return Link(os.path.join(state.get("ctl", ""), "ctl.sock"), argv)


# --- the recordings on this computer ---------------------------------------------------------------------------------------

def recording_folders(directory):
    """The run recordings' folders (ssh-TIME-RUN) in the log directory DIRECTORY, newest first."""
    found = []
    with contextlib.suppress(OSError):
        for path in Path(directory).iterdir():
            if path.is_dir() and not path.is_symlink() and path.name.startswith(RECORDING_PREFIX):
                found.append(path)
    return sorted(found, key=lambda p: p.name, reverse=True)


def read_events(folder, limit=100000):
    """The events (JSON lines) of a recordings FOLDER's events.jsonl (its last LIMIT lines)."""
    events = []
    try:
        with open(Path(folder) / "events.jsonl", "rb") as stream:   # (line by line: the file may be 256 MiB, the last LIMIT lines are kept)
            lines = collections.deque((raw.decode("utf-8", "replace") for raw in stream), maxlen=limit)
    except OSError:
        return []
    for line in lines:
        with contextlib.suppress(ValueError, RecursionError):
            item = json.loads(line)
            if isinstance(item, dict):
                events.append(item)
    return events


def sessions_of(folder):
    """[{"id", "kind", "target", "user", "command", "started", "ended", "status", "reason", "bytes_in", "bytes_out", "recording",
    "live"}] of a recordings FOLDER (read from its events: what the proxy recorded, running or not)."""
    found = {}
    for event in read_events(folder):
        ident, kind = event.get("session"), event.get("type")
        if not ident or not isinstance(ident, str):
            continue
        item = found.setdefault(ident, {"id": ident, "kind": None, "target": None, "user": None, "command": None, "started": None,
                                        "ended": None, "status": None, "reason": None, "bytes_in": 0, "bytes_out": 0,
                                        "recording": None, "live": True, "peer": None})
        if kind in ("session-start", "forward"):
            item.update({"kind": event.get("kind") if kind == "session-start" else "forward",
                         "target": event.get("target") or item["target"], "user": event.get("user") or item["user"],
                         "command": event.get("command") or event.get("summary") or item["command"],
                         "started": event.get("ts"), "forward_kind": event.get("kind") if kind == "forward" else None})
            if kind == "session-start" and event.get("kind") in ("shell", "exec"):
                item["recording"] = f"{ident}.cast"
        elif kind == "session-end":
            item.update({"ended": event.get("ts"), "status": event.get("status"), "reason": event.get("reason"),
                         "bytes_in": event.get("bytes_in") or 0, "bytes_out": event.get("bytes_out") or 0, "live": False})
    ordered = sorted(found.values(), key=lambda s: s["id"])
    for item in ordered:     # (a forward's target is the connection's: filled from the connection when the event had none)
        if item["target"] is None:
            item["target"] = ""
    return ordered


def cast_events(path):
    """(header, [[t, code, text], ...]) of an asciicast FILE."""
    # (cut at "\n" alone: json.dumps leaves U+2028, U+2029 and U+0085 in a line as they are, and splitlines() would cut there)
    lines = Path(path).read_text(encoding="utf-8", errors="replace").split("\n")
    if lines and not lines[-1]:
        lines.pop()
    if not lines:
        raise ValueError(f"{path}: empty")
    header = json.loads(lines[0])
    events = []
    for line in lines[1:]:
        with contextlib.suppress(ValueError):
            item = json.loads(line)
            if isinstance(item, list) and len(item) == 3:
                events.append(item)
    return header, events


# --- what a terminal gets of a recording --------------------------------------------------------------------------------------

class TerminalScreen:
    """What a terminal gets of a recording: the sandbox's own terminal filter (runtime.TerminalFilter, strict: no query
    and no clipboard at all) in ONE stream per replay, watch or transcript - a sequence cut between two recorded chunks
    (an ESC at the end of one, "]52;..." at the start of the next) is judged whole, and the C1 controls (U+0080-U+009F,
    which some terminals take as CSI, OSC, DCS) never pass. What the target (or the agent) printed passes as text, the
    colours, the cursor moves and the erasing; no title, no clipboard, no link, no device control string, no report
    that a terminal would answer into the session (`watch --type` would type it there), no answerback (ENQ)."""

    def __init__(self):
        self.filter = launcher().RUNTIME.TerminalFilter(strict=True)

    def __call__(self, text):
        return self.filter.feed(str(text).encode("utf-8", "replace")).decode("utf-8", "replace")


def terminal_safe(text):
    """TEXT of a recording for the human's own terminal, as one whole (TerminalScreen; a sequence not complete at its end is
    left out). `replay --raw` writes it as it is."""
    return TerminalScreen()(text)


def log_dirs():
    """The log directories of this user's starts (where recordings of ended runs are)."""
    root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "logs"
    found = []
    with contextlib.suppress(OSError):
        for directory in sorted(root.iterdir()):
            if directory.is_dir() and not directory.is_symlink():
                found.append(directory)
    return found


def resolve_recordings(target, runs=None, directories=None):
    """The recordings folder TARGET names: a folder with events.jsonl (or a .cast file in one), a running sandbox's name or run (its
    folder, from its run.json), or a run (or part of its id) of the log directories. ValueError otherwise."""
    path = Path(str(target)).expanduser()
    if path.is_file():
        return path.parent
    if path.is_dir() and (path / "events.jsonl").exists():
        return path
    for found in running_runs(runs):
        if str(target) in (found["run"], found["name"]):
            return Path(found["ssh_proxy"]["recordings"])
    for directory in directories if directories is not None else log_dirs():
        for folder in recording_folders(directory):
            if str(target) in folder.name:
                return folder
    raise ValueError(f"no recordings for {target!r}: a running sandbox or run (sandbox-ai list), a folder ssh-TIME-RUN of a log "
                     "directory, or a .cast file")


def newest_recordings(runs=None, directories=None):
    """The recordings of the only running sandbox with an SSH proxy, else the newest folder of the log directories."""
    live = running_runs(runs)
    if len(live) == 1:
        return Path(live[0]["ssh_proxy"]["recordings"])
    if len(live) > 1:
        raise ValueError("several sandboxes have an SSH proxy; name one: " + ", ".join(r["name"] for r in live))
    folders = [folder for directory in (directories if directories is not None else log_dirs())
               for folder in recording_folders(directory)]
    if not folders:
        raise ValueError("no SSH recordings: a start with --ssh-key NAME (a key of mode proxy) records them")
    return sorted(folders, key=lambda p: p.name, reverse=True)[0]


# --- the commands (sandbox-ai ssh-keys sessions | watch | inject | kill | replay) -----------------------------------------------

def when(value):
    try:
        return time.strftime("%H:%M:%S", time.localtime(value)) if isinstance(value, (int, float)) else "-"
    except (OverflowError, OSError, ValueError):   # (a time no calendar has)
        return "-"


def describe(item):
    """One line of `ssh-keys sessions` for the session ITEM. Every word of it is shown, none acts on the terminal: why a
    forward ended names what the agent asked for and what the target answered, as its command and its user do."""
    what = one_line(item.get("command") or "", 80)
    ended = "live" if item.get("live") else f"ended {one_line(item.get('reason') or '', 200)}".strip()
    return (f"{one_line(item.get('id') or '?', 40)}  {one_line(item.get('kind') or '?', 12):7} {when(item.get('started'))}  "
            f"{one_line(item.get('user') or '', 24)}@{one_line(item.get('target') or '', 40)}  {ended}  "
            f"in {one_line(item.get('bytes_in', 0), 20)} out {one_line(item.get('bytes_out', 0), 20)}  {what}").rstrip()


def live_sessions(found):
    with link_for(found) as link:
        answer = link.request({"op": "sessions"})
    if not answer.get("ok"):
        raise ValueError(one_line(answer.get("error") or "the proxy did not answer"))
    return [item for item in answer.get("sessions") or [] if isinstance(item, dict)]


def sessions_command(args, out=print, runs=None, directories=None):
    """ssh-keys sessions [RUN]: the sessions of a running sandbox (live, from the proxy) or of recordings."""
    live = running_runs(runs)
    found, several = None, False
    if args.run:
        found = next((r for r in live if args.run in (r["run"], r["name"])), None)
    elif live:  # no RUN: every running sandbox with a proxy, each session with its run and name
        items, several = [], len(live) > 1
        for one in live:
            try:
                mine = live_sessions(one)
            except (OSError, ValueError):
                mine = sessions_of(one["ssh_proxy"]["recordings"])
            items += [{**item, "run": one["run"], "name": one["name"]} for item in mine]
        origin = ", ".join(one["name"] for one in live)
    if found is not None:
        try:
            items = live_sessions(found)
        except OSError:
            items = sessions_of(found["ssh_proxy"]["recordings"])
        origin = found["name"]
    elif args.run or not live:
        try:
            folder = resolve_recordings(args.run, runs, directories) if args.run else newest_recordings(runs, directories)
        except ValueError:
            if args.run or not args.json:
                raise
            folder = None  # (for a program that asks every sandbox: none has a proxy, nothing was recorded)
        items = sessions_of(folder) if folder is not None else []
        origin = folder.name if folder is not None else ""
    if getattr(args, "live_only", False):
        items = [item for item in items if item.get("live")]
    if args.json:
        out(json.dumps(items, indent=2))
        return 0
    t = textout()
    if not items:
        t.paragraph(f"no SSH sessions recorded ({origin})", "muted", out)
        return 0
    # (a table, the state in its colour and the command last - before: describe()'s one line per session)
    t.table([*(["RUN"] if several else []), "ID", "KIND", "STARTED", "USER@TARGET", "STATE", "IN", "OUT", "WHAT"],
            [[*([one_line(item["name"], 60)] if several else []), one_line(item.get("id") or "?", 40),
              one_line(item.get("kind") or "?", 12), when(item.get("started")),
              f"{one_line(item.get('user') or '', 24)}@{one_line(item.get('target') or '', 40)}",
              t.style("live", "ok") if item.get("live") else t.style("ended", "muted"),
              bytes_shown(item.get("bytes_in", 0)), bytes_shown(item.get("bytes_out", 0)),
              " - ".join(part for part in (one_line(item.get("command") or "", 80), "" if item.get("live") else
                                           f"ended {one_line(item.get('reason') or '', 200)}".strip()) if part)
              or "-"] for item in items], out, indent=0)
    return 0


def bytes_shown(value):
    """A count of bytes as a size ("512 B", "1.5 KiB"); any other value as one line."""
    if not isinstance(value, int) or isinstance(value, bool):
        return one_line(value, 20)
    for unit, shift in (("GiB", 30), ("MiB", 20), ("KiB", 10)):
        if value >= 1 << shift:
            return f"{value / (1 << shift):.1f} {unit}"
    return f"{value} B"


def textout():
    """textout.py, loaded once (the layout of every command's tables)."""
    loaded = globals().get("_textout")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_textout_for_ssh_proxy", HERE / "textout.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        globals()["_textout"] = loaded
    return loaded


def decode_text(text):
    """What a person typed as an argument, with backslash escapes read (\\n, \\r, \\t, \\xNN: a Ctrl-C is \\x03)."""
    return text.encode("utf-8").decode("unicode_escape").encode("latin-1", "replace") if "\\" in text else text.encode()


def inject_command(args, out=print, runs=None, data=None):
    """ssh-keys inject RUN SESSION [TEXT]: type TEXT into the live session (recorded as the human's)."""
    found = choose_run(running_runs(runs), args.run)
    if data is None:
        if args.stdin:
            data = sys.stdin.buffer.read()
        elif args.text is None:
            raise ValueError("what to type: inject RUN SESSION TEXT (\\n is Enter, \\x03 is Ctrl-C), or --stdin")
        else:
            data = decode_text(args.text)
    if args.enter:
        data += b"\n"
    if not data:
        raise ValueError("nothing to type")
    with link_for(found) as link:
        answer = link.request({"op": "inject", "session": args.session, "data": base64.b64encode(data).decode()})
    if not answer.get("ok"):
        raise ValueError(one_line(answer.get("error") or "the proxy refused"))
    out(f"typed {one_line(answer.get('bytes', len(data)), 20)} bytes into {one_line(args.session, 40)} (recorded as yours)")
    return 0


def kill_command(args, out=print, runs=None):
    """ssh-keys kill RUN [SESSION|--all]: end a live session (or every live one)."""
    found = choose_run(running_runs(runs), args.run)
    if not args.session and not args.all:
        raise ValueError("which session: kill RUN SESSION, or --all for every live one (sandbox-ai ssh-keys sessions)")
    with link_for(found) as link:
        answer = link.request({"op": "kill", "session": "all" if args.all else args.session})
    if not answer.get("ok"):
        raise ValueError(one_line(answer.get("error") or "the proxy refused"))
    killed = answer.get("killed") if isinstance(answer.get("killed"), list) else []
    out("ended: " + (", ".join(one_line(ident, 40) for ident in killed) if killed else "nothing was live"))
    return 0


def watch_command(args, out=print, runs=None, write=None):
    """ssh-keys watch RUN SESSION: what the session shows, from its start and then live, until it ends (Ctrl-C leaves it running).
    --type: what you type goes into the session (recorded as yours; Ctrl-] ends the watch)."""
    found = choose_run(running_runs(runs), args.run)
    write = write or (lambda text: (sys.stdout.write(text), sys.stdout.flush()))
    restore = None
    with link_for(found) as link:
        link.send({"op": "watch", "session": args.session})
        head = link.read()
        if not head or not head.get("ok"):
            raise ValueError(one_line((head or {}).get("error") or "the proxy did not answer"))
        if getattr(args, "type", False):
            restore = start_typing(found, args.session)
        screen = TerminalScreen()
        try:
            while True:
                item = link.read()
                if item is None:
                    break
                if "event" in item:
                    _t, code, text = item["event"]
                    if code == "o":
                        write(text if getattr(args, "raw", False) else screen(text))
                elif "end" in item:
                    ended = item["end"] if isinstance(item["end"], dict) else {}
                    # (the reason of a forward names what the agent asked for and what the target answered: shown, as
                    # the session's output is, never acting on this terminal - also with --raw, which is the output's)
                    write(f"\r\n[session {one_line(ended.get('id'), 40)} ended: {one_line(ended.get('reason'), 200)}"
                          + (f", status {one_line(ended['status'], 20)}" if ended.get("status") is not None else "") + "]\r\n")
                    break
        except KeyboardInterrupt:
            write("\r\n[watch ended; the session goes on]\r\n")
        finally:
            if restore is not None:
                restore()
    return 0


def start_typing(found, session):
    """For watch --type: the terminal in raw mode, what is typed sent as injects (each on a connection of its own); returns the
    function that puts the terminal back. Ctrl-] ends the watch."""
    if not sys.stdin.isatty():
        return None
    import termios
    import tty
    descriptor = sys.stdin.fileno()
    saved = termios.tcgetattr(descriptor)
    tty.setraw(descriptor)
    stop = threading.Event()

    def loop():
        while not stop.is_set():
            data = os.read(descriptor, 1024)
            if not data or b"\x1d" in data:
                stop.set()
                os.kill(os.getpid(), 2)
                return
            with link_for(found) as other:
                other.request({"op": "inject", "session": session, "data": base64.b64encode(data).decode()})
    threading.Thread(target=loop, daemon=True).start()

    def restore():
        stop.set()
        termios.tcsetattr(descriptor, termios.TCSADRAIN, saved)
    return restore


def transcript(events, raw=False):
    """The lines of a recording for a reader: what the session printed, and what was typed, by whom (what the human injected is
    marked)."""
    lines, human, screen = [], False, TerminalScreen()
    for t, code, text in events:
        if code == "m":
            human = text == "human"
            continue
        if code == "i":
            lines.append(f"[{t:9.3f}] {'human' if human else 'agent'} typed: {text!r}")
            human = False
        elif code == "o":
            lines.append(f"[{t:9.3f}] {text if raw else screen(text)}")
    return lines


def replay_command(args, out=print, runs=None, directories=None, write=None, sleep=time.sleep):
    """ssh-keys replay RUN SESSION: a recording played in this terminal at its own speed (--speed N; --max-idle S cuts long pauses),
    or as a transcript with the typed input marked (--text)."""
    folder = resolve_recordings(args.target, runs, directories)
    name = args.session if args.session.endswith(".cast") else args.session + ".cast"
    path = folder / name
    if not path.is_file():
        raise ValueError(f"no recording {name} in {folder.name} (sandbox-ai ssh-keys sessions {args.target}: shells and commands "
                         "have one)")
    header, events = cast_events(path)
    if getattr(args, "json", False):    # (what the web interface's player and other programs read: the recording as it is)
        out(json.dumps({"session": name[:-len(".cast")], "header": header, "events": events}))
        return 0
    if args.text:
        for line in transcript(events, args.raw):
            out(line)
        return 0
    write = write or (lambda text: (sys.stdout.write(text), sys.stdout.flush()))
    previous, screen = 0.0, TerminalScreen()
    speed = max(0.1, float(args.speed))
    for t, code, text in events:
        if code != "o":
            continue
        delay = min(max(0.0, t - previous), args.max_idle) / speed
        if delay:
            sleep(delay)
        previous = t
        write(text if args.raw else screen(text))
    write("\r\n")
    return 0


def command(args, out=print):
    """The `sandbox-ai ssh-keys` subcommands of the proxy (ssh_keys.main hands them over)."""
    return {"sessions": sessions_command, "watch": watch_command, "inject": inject_command, "kill": kill_command,
            "replay": replay_command}[args.command](args, out)


def add_arguments(commands):
    """The subparsers sessions, watch, inject, kill, replay of `sandbox-ai ssh-keys` (ssh_keys.parser)."""
    listed = commands.add_parser("sessions", help="the SSH sessions of a run: live and ended",
                                 description="The sessions the SSH proxy of a run recorded: shells, commands (exec), SFTP and scp "
                                             "transfers, forwards - live ones from the proxy, ended ones from the recordings "
                                             "(also after the run ended). RUN: a running sandbox (sandbox-ai list), an ended "
                                             "run, or a recordings folder; without one, every running sandbox with a proxy "
                                             "(--json: each session with its run and name).")
    listed.add_argument("run", nargs="?", metavar="RUN")
    listed.add_argument("--live-only", action="store_true", help="only the live ones")
    listed.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    watched = commands.add_parser("watch", help="watch a live session (what it shows, from its start)",
                                  description="Watch the session SESSION of a running sandbox: what the agent's ssh shows, from "
                                              "the start of the session and then as it goes, until it ends. --type: what you "
                                              "type goes into the session (marked as yours in the recording); Ctrl-] ends it.")
    watched.add_argument("run", metavar="RUN")
    watched.add_argument("session", metavar="SESSION")
    watched.add_argument("--type", action="store_true", help="type into the session (needs a terminal)")
    watched.add_argument("--raw", action="store_true", help="write the session's output as it is (a terminal may be made to do "
                                                            "things by it: titles, the clipboard)")
    injected = commands.add_parser("inject", help="type into a live session (recorded as yours)")
    injected.add_argument("run", metavar="RUN")
    injected.add_argument("session", metavar="SESSION")
    injected.add_argument("text", nargs="?", metavar="TEXT", help="what to type; \\n is Enter, \\x03 is Ctrl-C")
    injected.add_argument("--enter", action="store_true", help="and Enter after it")
    injected.add_argument("--stdin", action="store_true", help="type what is read from standard input")
    killed = commands.add_parser("kill", help="end a live session (or all)")
    killed.add_argument("run", metavar="RUN")
    killed.add_argument("session", nargs="?", metavar="SESSION")
    killed.add_argument("--all", action="store_true", help="every live session of the run")
    replayed = commands.add_parser("replay", help="play a recorded session",
                                   description="Play the recording of a shell or command session (SESSION: s0001 ...) in this "
                                               "terminal at its own speed, or as a transcript with what was typed marked "
                                               "(--text; what you injected is marked as yours). The recording is a standard "
                                               "asciicast v2 file (asciinema play FILE).")
    replayed.add_argument("target", metavar="RUN", help="a running or ended run, a recordings folder, or a .cast file")
    replayed.add_argument("session", metavar="SESSION")
    replayed.add_argument("--speed", type=float, default=1.0, metavar="N", help="faster (2) or slower (0.5)")
    replayed.add_argument("--max-idle", type=float, default=2.0, metavar="S", help="cut pauses longer than S seconds (default 2)")
    replayed.add_argument("--text", action="store_true", help="a transcript instead of a replay")
    replayed.add_argument("--raw", action="store_true", help="the output as it is (see watch --raw)")
    replayed.add_argument("--json", action="store_true", help="print the recording as JSON (for programs): its header and events")
    return commands


def recording_folders_of_all(directories=None):
    """Every run's recordings folder of the log directories, newest first."""
    found = [folder for directory in (directories if directories is not None else log_dirs())
             for folder in recording_folders(directory)]
    return sorted(found, key=lambda p: p.name, reverse=True)


def log_entry(event, stamp):
    """An event of a recording as a line of `ssh-keys log` ({"time", "key", "tool", "target", "what", "outcome", "reason"}), or None
    for one that is no use of the key (a resize, a signal, a chunk)."""
    kind, key = event.get("type"), event.get("key")
    base = {"time": stamp, "key": key, "target": str(event.get("target") or ""), "rule": None, "mode": MODE}

    def item(tool, what, outcome="allowed", reason=None):
        return {**base, "tool": tool, "what": one_line(what or ""), "outcome": outcome, "reason": reason}
    if kind == "login":
        return item("login", f"as {event.get('user')}")
    if kind == "upstream-failed":
        return item("login", event.get("error"), "refused", event.get("error"))
    if kind == "session-start":
        return item(event.get("kind") or "session", event.get("command") or "")
    if kind == "sftp-file":
        return item("sftp-" + str(event.get("direction")), f"{event.get('path')} ({event.get('bytes')} bytes)")
    if kind == "sftp-op" and event.get("op") in ("remove", "rename", "mkdir", "rmdir", "symlink", "setstat"):
        return item("sftp-" + str(event.get("op")), event.get("path"))
    if kind == "forward":
        return item("forward", event.get("summary") or event.get("kind"))
    if kind == "legacy-crypto":
        return item("legacy-crypto", event.get("problem"),
                    "allowed after a question" if event.get("allowed") else "not allowed by you", event.get("warning"))
    if kind == "pin-asked":
        return item("pin-host", event.get("fingerprint"),
                    "allowed after a question" if event.get("allowed") else "not allowed by you")
    if kind in ("inject", "kill"):
        return item(kind, f"{event.get('session')} by the human")
    return None
