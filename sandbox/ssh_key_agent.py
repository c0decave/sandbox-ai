#!/usr/bin/env python3
"""SSH keys the agent never sees, variant 1 (`sandbox-ai ssh-keys add NAME ... --mode agent`): a key container with an
SSH agent socket. docs/design/ssh-keys.md has the design; this file is the whole of variant 1.

What it is
  The private key lives in a container of its own (rootless Podman; Bubblewrap where the start uses it): read-only
  root, no capabilities, no network at all, the key only in a tmpfs (a file of mode 0400, handed to ssh-add and
  removed), limits like an MCP server's (smaller). In it runs OpenSSH's own ssh-agent (8.9 or later) holding the one key,
  loaded with `ssh-add -h HOST -H KNOWN_HOSTS`: a destination-constrained key. OpenSSH itself then enforces what the
  design asks for - it signs only on a connection that made a session-bind@openssh.com with a host key of the pinned
  known_hosts, for the login of that very session, and never hands the key out. All the signature work, and the
  verification of the host's bind signature, is ssh-agent's: this file holds no cryptography.
  In front of the real agent socket (private to the container) runs a thin filter in Python, on the socket the
  agent's sandbox gets (the folder with it, read-only, with SSH_AUTH_SOCK set). The filter only reads message framing:

  REQUEST_IDENTITIES        passed to ssh-agent (it answers with the one public key).
  EXTENSION query           answered here: session-bind@openssh.com.
  session-bind@openssh.com  passed to ssh-agent, which verifies the host's signature; the filter keeps the bind (the
                            host key, the session) only when the agent accepted it and the host key is a pinned one;
                            a forwarded bind or another host key is refused here, with a record.
  SIGN_REQUEST              passed to ssh-agent only after a bind of this connection, for data of that session, within
                            the rate limit (SIGN_LIMIT a minute) and, with --confirm, after the human said yes. The
                            result (the agent signed or refused) is logged with the host key of the bind.
  add, remove, remove-all, lock, unlock, smartcards, any other extension: refused here, never passed on.
  Every signature and every refusal goes to the host (the control socket) and into the run's connection log as events
  "ssh-sign" (allowed) and "ssh-refused" (the category variant 2 uses for its refusals); a filter that cannot reach
  the host refuses (fail closed).

The entry point of the start
  prepare_agent_key(run, key_record, secret_bytes) -> {"socket_path", "agent_dir", "agent_socket", "extra_allow_tcp",
                                                       "env", "mounts", "cleanup"}
    run         RunInfo(run_id, backend, image, ...): the start's facts (see RunInfo)
    key_record  {"name", "targets": ["HOST[:PORT]", ...], "known_hosts": ["HOST KEYTYPE BASE64", ...],
                 "confirm": bool}  (record_for() reads it from the shared ssh-keys records)
    secret_bytes  the private key (OpenSSH format, not passphrase protected) from sandbox-ai secrets
  checks that the image (or this host, with Bubblewrap) has ssh-agent and ssh-add of OpenSSH 8.9 or later and refuses
  with a clear message when not (no fallback), starts the container, waits until its socket answers, returns:
    socket_path      the socket on this host (a private folder)
    agent_dir        the folder holding it: bind it read-only into the agent's sandbox at AGENT_DIR (mounts has it)
    agent_socket     where the agent's sandbox finds it (SSH_AUTH_SOCK, also in env)
    extra_allow_tcp  ["HOST:PORT", ...]: what the firewall must allow for the key's targets (allowed_targets)
    cleanup()        ends the container, the host side and the folders (idempotent)
  The launcher's hooks (all in sandbox/agent_sandbox.py, marked "ssh key agent"):
    network_options(a)                 at the options: addresses become --allow-tcp, source "ssh key NAME"
    resolved_network(a, hosts, resolve) once the names are resolved: their addresses on the key's port, pinned
    start_agent_keys(a, cleanup, log_name) after the run's control directory exists: prepare_agent_key for each key
                                       whose mode is agent, its mounts and SSH_AUTH_SOCK (environment(a))

Limits (said in the docs): the SSH session is encrypted, so sandbox-ai cannot see or limit what the agent does on the
target - only variant 2 can.

Standard library only (Python 3.9 and up); the container needs OpenSSH 8.9 or later (ssh-agent, ssh-add).
"""
import argparse
import base64
import binascii
import contextlib
import hashlib
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

# ---------------------------------------------------------------------------------------------------------------------
# The wire: SSH strings and numbers (framing only)
# ---------------------------------------------------------------------------------------------------------------------


class WireError(ValueError):
    """A message that is not well formed."""


def pack_string(data):
    data = data.encode() if isinstance(data, str) else bytes(data)
    return struct.pack(">I", len(data)) + data


def pack_u32(value):
    return struct.pack(">I", value)


class Reader:
    """Reads the fields of a message; WireError for anything short or too long."""

    def __init__(self, data):
        self.data = bytes(data)
        self.at = 0

    def left(self):
        return len(self.data) - self.at

    def take(self, count):
        if count < 0 or self.left() < count:
            raise WireError("message too short")
        chunk = self.data[self.at:self.at + count]
        self.at += count
        return chunk

    def byte(self):
        return self.take(1)[0]

    def u32(self):
        return struct.unpack(">I", self.take(4))[0]

    def string(self):
        return self.take(self.u32())

    def done(self):
        if self.left():
            raise WireError("trailing bytes")


# ---------------------------------------------------------------------------------------------------------------------
# Public keys as they are written down (no cryptography: names, sizes and a hash for the fingerprint)
# ---------------------------------------------------------------------------------------------------------------------

def key_type_of(blob):
    return Reader(blob).string().decode("ascii", "replace")


def fingerprint(blob):
    """SHA256:... of a public key blob, as ssh-keygen -l shows it."""
    return "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")


PEM_BEGIN, PEM_END = "-----BEGIN " + "OPENSSH PRIVATE KEY" + "-----", "-----END " + "OPENSSH PRIVATE KEY" + "-----"
SUPPORTED_KEYS = ("ssh-ed25519", "ssh-rsa", "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384", "ecdsa-sha2-nistp521")


def inspect_private_key(text):
    """{"type", "blob"} (the public key, as the file states it; None for an older PEM form, which does not) of a private
    key file that is not protected by a passphrase and holds one key of a supported type; ValueError says what is wrong
    (never with key material). The private part is not read: ssh-add loads it."""
    text = text.decode("utf-8", "replace") if isinstance(text, (bytes, bytearray)) else str(text)
    match = re.search(PEM_BEGIN + r"\s*([A-Za-z0-9+/=\s]+?)\s*" + PEM_END, text)
    if not match and re.search(r"-----BEGIN (?:RSA |EC )?" + "PRIVATE KEY" + "-----", text):
        return {"type": "pem", "blob": None}  # (the older PEM forms ssh-add reads too: their public key is not stated)
    if not match:
        raise ValueError("not an OpenSSH private key (ssh-keygen -t ed25519 writes one)")
    try:
        raw = base64.b64decode("".join(match.group(1).split()), validate=True)
        if not raw.startswith(b"openssh-key-v1\x00"):
            raise ValueError("not an OpenSSH private key")
        reader = Reader(raw[len(b"openssh-key-v1\x00"):])
        cipher, kdf, _options = reader.string(), reader.string(), reader.string()
        if cipher != b"none" or kdf != b"none":
            raise ValueError("the key is protected by a passphrase: keep it without one in sandbox-ai secrets "
                             "(ssh-keygen -p -N '' -f FILE)")
        if reader.u32() != 1:
            raise ValueError("a file with several keys: keep one key")
        blob = reader.string()
        kind = key_type_of(blob)
    except (WireError, binascii.Error) as exc:
        raise ValueError(f"not a usable OpenSSH private key ({exc})") from None
    if kind not in SUPPORTED_KEYS:
        raise ValueError(f"key type {kind} is not supported (ed25519, ecdsa and rsa are)")
    return {"type": kind, "blob": blob}


def parse_known_host(line):
    """({"hosts": [...], "type", "blob", "fingerprint"}) of one `HOST[,HOST] KEYTYPE BASE64 [comment]` line; ValueError
    for anything else (a hashed host name cannot be matched to a target and is refused too)."""
    words = str(line).split()
    if len(words) < 3 or words[0].startswith("|") or words[0].startswith("@"):
        raise ValueError(f"not a known-host line (HOST KEYTYPE BASE64): {str(line)[:80]!r}")
    try:
        blob = base64.b64decode(words[2], validate=True)
        kind = key_type_of(blob)
    except (ValueError, WireError):
        raise ValueError(f"the key in {str(line)[:80]!r} is not valid base64 of a public key") from None
    if kind != words[1]:
        raise ValueError(f"the key type {words[1]} does not match the key ({kind})")
    return {"hosts": words[0].split(","), "type": kind, "blob": blob, "fingerprint": fingerprint(blob)}


# ---------------------------------------------------------------------------------------------------------------------
# The filter in front of ssh-agent
# ---------------------------------------------------------------------------------------------------------------------

FAILURE, SUCCESS = 5, 6
REQUEST_IDENTITIES, IDENTITIES_ANSWER = 11, 12
SIGN_REQUEST, SIGN_RESPONSE = 13, 14
ADD_IDENTITY, REMOVE_IDENTITY, REMOVE_ALL = 17, 18, 19
ADD_SMARTCARD, REMOVE_SMARTCARD, LOCK, UNLOCK = 20, 21, 22, 23
ADD_ID_CONSTRAINED, ADD_SMARTCARD_CONSTRAINED, EXTENSION = 25, 26, 27
MESSAGE_LIMIT = 256 * 1024
BIND_LIMIT = 16
SIGN_LIMIT = 20           # signatures a minute, all connections together
SESSION_BIND = "session-bind@openssh.com"
CATEGORY_REFUSED, CATEGORY_SIGN = "ssh-refused", "ssh-sign"
REFUSED_NAMES = {ADD_IDENTITY: "add", REMOVE_IDENTITY: "remove", REMOVE_ALL: "remove-all", ADD_SMARTCARD: "add-smartcard",
                 REMOVE_SMARTCARD: "remove-smartcard", LOCK: "lock", UNLOCK: "unlock",
                 ADD_ID_CONSTRAINED: "add-constrained", ADD_SMARTCARD_CONSTRAINED: "add-smartcard-constrained"}


def login_fields(data):
    """(session id, user) from the data of a sign request - the leading fields of a public-key login request (RFC 4252
    section 7: string session identifier, byte 50, string user name) - or None where it does not begin like one. Only
    names for the log and the choice of the bind: ssh-agent checks the rest."""
    try:
        reader = Reader(data)
        session = reader.string()
        if reader.byte() != 50:
            return None
        return session, reader.string().decode("utf-8", "replace")
    except WireError:
        return None


class UpstreamSocket:
    """One connection to the real ssh-agent (a filter connection has one of its own: binds are per connection)."""

    def __init__(self, path, timeout=30.0):
        self.stream = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.stream.settimeout(timeout)
        self.stream.connect(path)

    def call(self, message):
        self.stream.sendall(pack_u32(len(message)) + message)
        reply = read_message(self.stream)
        if reply is None:
            raise OSError("the ssh-agent closed the connection")
        return reply

    def close(self):
        with contextlib.suppress(OSError):
            self.stream.close()


class Filter:
    """What the agent's sandbox may say to the real ssh-agent. HOST_KEYS: [{"blob", "fingerprint", "hosts"}] the key's
    pinned host keys. UPSTREAM(): a new connection to the real agent (an object with call(message) -> reply and
    close()). EVENT(dict): told of every refusal (best effort). AUTHORIZE(dict) -> (allowed, reason): asked before
    each signature is passed on (--confirm; a filter that cannot ask refuses). RESULT(dict): told how each signature
    ended (the agent signed, or refused). Thread-safe: connections are served by threads."""

    def __init__(self, upstream, host_keys, name="key", event=None, authorize=None, result=None,
                 sign_limit=SIGN_LIMIT, clock=time.time):
        self.upstream, self.name = upstream, name
        self.pinned = {entry["blob"]: entry for entry in host_keys}
        self.event = event or (lambda record: None)
        self.authorize = authorize or (lambda record: (True, "allowed"))
        self.result = result or (lambda record: None)
        self.sign_limit, self.clock = sign_limit, clock
        self.signed = []
        self.lock = threading.Lock()

    def connection(self):
        return Connection(self)

    def refuse(self, why, counted=True, **details):
        """Tell the host (the log) and answer FAILURE. COUNTED: the refusal counts for the circumvention throttle (the
        host's: refusals of the agent's own doing; not the human's no, a rate limit or an agent that does not answer)."""
        record = {"category": CATEGORY_REFUSED, "verdict": "refused", "reason": why, "key": self.name, "counted": counted,
                  **details}
        with contextlib.suppress(Exception):
            self.event(record)
        return bytes([FAILURE])

    def rate_ok(self):
        now = self.clock()
        with self.lock:
            self.signed = [t for t in self.signed if now - t < 60]
            if len(self.signed) >= self.sign_limit:
                return False
            self.signed.append(now)
            return True


class Connection:
    """The state of one connection of the agent's sandbox: the sessions bound on it. process(message) -> the reply."""

    def __init__(self, agent):
        self.agent = agent
        self.binds = []  # [(session id, host key blob)] the real agent accepted and the key's pins hold
        self.link = None

    def close(self):
        if self.link is not None:
            self.link.close()

    def forward(self, message):
        """MESSAGE to the real ssh-agent on this connection's own connection to it; OSError when it does not answer."""
        if self.link is None:
            self.link = self.agent.upstream()
        return self.link.call(message)

    def process(self, message):
        agent = self.agent
        if not message:
            return bytes([FAILURE])
        kind = message[0]
        try:
            if kind == REQUEST_IDENTITIES:
                return self.passed(message, "identities")
            if kind == SIGN_REQUEST:
                return self.sign(message)
            if kind == EXTENSION:
                return self.extension(message)
            if kind in REFUSED_NAMES:
                return agent.refuse(f"{REFUSED_NAMES[kind]} is refused: the key container holds one key and nothing "
                                    "changes it", request=REFUSED_NAMES[kind])
            return agent.refuse(f"unknown request {kind}", request=str(kind))
        except WireError as exc:
            return agent.refuse(f"malformed request ({exc})", request=str(kind))

    def passed(self, message, request):
        try:
            return self.forward(message)
        except OSError as exc:
            return self.agent.refuse(f"the ssh-agent does not answer ({exc})", counted=False, request=request)

    def extension(self, message):
        reader = Reader(message[1:])
        name = reader.string().decode("utf-8", "replace")
        if name == "query":
            return bytes([SUCCESS]) + pack_string("query") + pack_string(SESSION_BIND)
        if name != SESSION_BIND:
            return self.agent.refuse(f"the extension {name[:80]} is refused", request="extension")
        hostkey, session, _signature, forwarding = reader.string(), reader.string(), reader.string(), reader.byte()
        reader.done()
        agent = self.agent
        digest = fingerprint(hostkey) if hostkey else "?"
        if len(self.binds) >= BIND_LIMIT:
            return agent.refuse("too many session binds on this connection", request="session-bind", hostkey=digest)
        if forwarding:
            return agent.refuse("a forwarded session bind: this key is never forwarded", request="session-bind",
                                hostkey=digest)
        if hostkey not in agent.pinned:
            return agent.refuse(f"the host key {digest} is not one this key is pinned to", request="session-bind",
                                hostkey=digest)
        try:
            reply = self.forward(message)  # (ssh-agent checks the host's signature over the session identifier)
        except OSError as exc:
            return agent.refuse(f"the ssh-agent does not answer ({exc})", counted=False, request="session-bind",
                                hostkey=digest)
        if reply != bytes([SUCCESS]):
            return agent.refuse("the ssh-agent refused the session bind (the host's signature over the session does "
                                "not verify)", request="session-bind", hostkey=digest)
        self.binds.append((session, hostkey))
        return reply

    def sign(self, message):
        agent = self.agent
        reader = Reader(message[1:])
        _blob, data, _flags = reader.string(), reader.string(), reader.u32()
        reader.done()
        if not self.binds:
            return agent.refuse("no session-bind on this connection: a signature is made for a bound host only",
                                request="sign")
        fields = login_fields(data)
        if fields is None:
            return agent.refuse("the data is not a public-key login request of an SSH session", request="sign")
        session, user = fields
        bound = [hostkey for sid, hostkey in self.binds if sid == session]
        if not bound:
            return agent.refuse("the data names a session that was not bound on this connection", request="sign")
        entry = agent.pinned[bound[0]]
        details = {"hostkey": entry["fingerprint"], "hosts": list(entry["hosts"]), "user": user[:64]}
        if not agent.rate_ok():
            return agent.refuse(f"more than {agent.sign_limit} signatures within a minute", counted=False,
                                request="sign", **details)
        try:
            allowed, reason = agent.authorize({"key": agent.name, "request": "sign", **details})
        except Exception as exc:  # noqa: BLE001 - the host cannot be asked: no signature
            return agent.refuse(f"the host could not be asked ({type(exc).__name__})", counted=False, request="sign",
                                **details)
        if not allowed:
            return agent.refuse(reason or "not allowed", counted=False, request="sign", **details)
        try:
            reply = self.forward(message)
        except OSError as exc:
            return agent.refuse(f"the ssh-agent does not answer ({exc})", counted=False, request="sign", **details)
        signed = bool(reply) and reply[0] == SIGN_RESPONSE
        with contextlib.suppress(Exception):
            agent.result({"key": agent.name, "request": "sign", "ok": signed, **details,
                          "reason": "signed by ssh-agent" if signed else
                          "ssh-agent refused (the destination constraint of the key does not allow this host, or the "
                          "login is not one it signs)"})
        return reply if signed else bytes([FAILURE])


def read_message(connection):
    """One message of a connection (None at its end); WireError for one that is too long."""
    header = _read_exactly(connection, 4)
    if header is None:
        return None
    size = struct.unpack(">I", header)[0]
    if size > MESSAGE_LIMIT:
        raise WireError("message too long")
    body = _read_exactly(connection, size) if size else b""
    if body is None:
        raise WireError("message cut off")
    return body


def _read_exactly(connection, count):
    data = b""
    while len(data) < count:
        chunk = connection.recv(count - len(data))
        if not chunk:
            if data:
                raise WireError("message cut off")
            return None
        data += chunk
    return data


def serve_connection(connection, agent, idle=300):
    """Answer one client until it closes (or idles for IDLE seconds, or sends something that is no message)."""
    state = agent.connection()
    connection.settimeout(idle)
    try:
        while True:
            try:
                message = read_message(connection)
            except (WireError, OSError):
                return
            if message is None:
                return
            reply = state.process(message)
            connection.sendall(pack_u32(len(reply)) + reply)
    except OSError:
        return
    finally:
        state.close()
        with contextlib.suppress(OSError):
            connection.close()


# ---------------------------------------------------------------------------------------------------------------------
# Inside the container
# ---------------------------------------------------------------------------------------------------------------------

AGENT_SOCKET_DIR = "/run/ssh-agent"       # inside the container: the folder the agent's sandbox gets (read-only)
CTL_DIR = "/run/ssh-ctl"                  # inside the container: the host's control socket (the agent never sees it)
KEY_DIR = "/run/sshkey"                   # inside the container: a tmpfs (the key, the pins, the real agent's socket)
SCRIPT_PATH = "/sandbox/ssh_key_agent.py"
AGENT_DIR = "/run/sandbox-ssh-agent"      # in the agent's sandbox: the folder with the socket
SOCKET_NAME = "agent.sock"
CTL_NAME = "ctl.sock"
KEY_FILE_MODE = 0o400
CONNECTION_LIMIT = 32
SOCKET_PATH_LIMIT = 100
MIN_OPENSSH = (8, 9)      # destination constraints (ssh-add -h/-H) and session-bind in ssh-agent
TOOL_PATH = "/usr/bin:/bin"


def store_key(path, text):
    """TEXT into PATH (a tmpfs) as a file of mode 0400 for this user, never replacing one."""
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), KEY_FILE_MODE)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(text if isinstance(text, bytes) else text.encode())


def tool(name):
    """The path of the OpenSSH program NAME (ssh-agent, ssh-add) as the container finds it."""
    found = shutil.which(name, path=TOOL_PATH)
    if not found:
        raise ValueError(f"{name} is not in this image: the key container needs OpenSSH {MIN_OPENSSH[0]}."
                         f"{MIN_OPENSSH[1]} or later (openssh-client)")
    return found


def known_hosts_text(host_keys):
    """The pinned host keys as a known_hosts file for ssh-add -H: one plain host name or address per line (no ports:
    ssh-add looks a destination up by its name)."""
    lines = []
    for entry in host_keys:
        for pattern in entry["hosts"]:
            lines.append(f"{host_of_pattern(pattern)} {entry['type']} {base64.b64encode(entry['blob']).decode()}")
    return "\n".join(lines) + "\n"


def load_key(real_socket, key_path, known_path, destinations):
    """ssh-add the key at KEY_PATH to the agent at REAL_SOCKET as a key for DESTINATIONS only (-h), their host keys the
    known_hosts file KNOWN_PATH (-H); ValueError with ssh-add's last line when it refuses."""
    command = [tool("ssh-add"), "-q", "-H", known_path]
    for destination in dict.fromkeys(destinations):
        command += ["-h", destination]
    command.append(key_path)
    done = subprocess.run(command, env={"PATH": TOOL_PATH, "SSH_AUTH_SOCK": real_socket}, stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=60, check=False)
    if done.returncode != 0:
        lines = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ValueError(f"ssh-add refused the key: {lines[-1][:200] if lines else 'no reason given'}")


class HostLink:
    """The container's line to the host's control socket: JSON lines, one request at a time."""

    def __init__(self, path, timeout=130.0):
        self.lock = threading.Lock()
        self.stream = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.stream.settimeout(timeout)
        self.stream.connect(path)
        self.reader = self.stream.makefile("rb")
        self.counter = 0

    def request(self, record):
        with self.lock:
            self.counter += 1
            self.stream.sendall(json.dumps({**record, "id": self.counter}).encode() + b"\n")
            line = self.reader.readline(1 << 16)
            if not line:
                raise OSError("the host closed the control socket")
            answer = json.loads(line)
            if not isinstance(answer, dict) or answer.get("id") != self.counter:
                raise OSError("the host answered another question")
            return answer

    def event(self, record):
        self.request({"op": "event", **record})

    def result(self, record):
        self.request({"op": "result", **record})

    def authorize(self, record):
        answer = self.request({"op": "sign", **record})
        return answer.get("allow") is True, str(answer.get("reason") or "")

    def close(self):
        with contextlib.suppress(OSError):
            self.stream.close()


def listen_unix(path):
    with contextlib.suppress(FileNotFoundError):
        os.unlink(path)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    old = os.umask(0o177)
    try:
        server.bind(path)
    finally:
        os.umask(old)
    os.chmod(path, 0o600)
    server.listen(16)
    return server


def start_agent(real_socket, wait=15.0):
    """OpenSSH's ssh-agent (foreground, a socket of its own in the container, nothing else in its environment)."""
    process = subprocess.Popen([tool("ssh-agent"), "-D", "-a", real_socket],
                               env={"PATH": TOOL_PATH}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + wait
    while not os.path.exists(real_socket):
        if process.poll() is not None or time.monotonic() > deadline:
            process.kill()
            raise ValueError("ssh-agent did not start")
        time.sleep(0.05)
    return process


def serve(config, key_text, link=None, stop=None):
    """The container's main: ssh-agent holds the key from KEY_TEXT as a destination-constrained key, the filter listens
    on config["socket"]; serves until STOP is set, the real agent ends, or the launcher goes away (main: its standard
    input closes - the container ends with its run)."""
    stop = stop or threading.Event()
    key_dir = config.get("key_dir", KEY_DIR)
    key_path, known_path = os.path.join(key_dir, "id"), os.path.join(key_dir, "known_hosts")
    real = os.path.join(key_dir, "agent.sock")
    host_keys = [parse_known_host(line) for line in config.get("known_hosts", [])]
    if not host_keys or not config.get("destinations"):
        raise ValueError("no pinned host key: nothing to sign for")
    process = None
    try:
        store_key(key_path, key_text)
        inspect_private_key(key_text)
        store_key(known_path, known_hosts_text(host_keys))
        process = start_agent(real)
        load_key(real, key_path, known_path, config["destinations"])
        for path in (key_path, known_path):  # (the key is in ssh-agent's memory only from here)
            with contextlib.suppress(OSError):
                os.unlink(path)
        link = link or HostLink(config["ctl"], timeout=float(config.get("ask_timeout", 60)) + 30)
        agent = Filter(lambda: UpstreamSocket(real), host_keys, name=config.get("name", "key"), event=link.event,
                       authorize=link.authorize, result=link.result)
        server = listen_unix(config["socket"])
        server.settimeout(0.5)
        slots = threading.Semaphore(CONNECTION_LIMIT)
        try:
            while not stop.is_set():
                if process.poll() is not None:
                    raise ValueError("ssh-agent ended")
                try:
                    connection, _ = server.accept()
                except socket.timeout:
                    continue
                if not slots.acquire(blocking=False):
                    connection.close()
                    continue

                def run(conn=connection):
                    try:
                        serve_connection(conn, agent)
                    finally:
                        slots.release()
                threading.Thread(target=run, daemon=True).start()
        finally:
            server.close()
            link.close()
    finally:
        for path in (key_path, known_path):
            with contextlib.suppress(OSError):
                os.unlink(path)
        if process is not None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
    return 0


# ---------------------------------------------------------------------------------------------------------------------
# On the host: the key record, its targets, the container's command, the control socket, the questions
# ---------------------------------------------------------------------------------------------------------------------

NAME = re.compile(r"[a-z0-9][a-z0-9_.-]{0,29}")
# Never over SSH: a push there would skip the privacy check (HTTPS with a Git login is the way to them).
PUBLIC_GIT_HOSTS = ("github.com", "gitlab.com", "bitbucket.org", "codeberg.org")
KEY_LIMITS = {"memory": "128m", "cpus": "1", "pids": 64, "tmp": "8m"}   # an MCP server's kinds of limits, smaller
# Said at `ssh-keys add --mode agent` and at every start that uses such a key (the docs say it too).
LIMIT_NOTICE = ("the SSH session itself is encrypted: sandbox-ai cannot see or limit what the agent does or transfers "
                "on the target - only mode mcp (SSH as an MCP server) can")
SOURCE_TEXT = "ssh key {name}"        # the "Allowed now" source of what a key's targets open (reach(): "source")
QUESTION_KIND = "ssh-sign"            # the kind of question --confirm asks (approvals.py words it)
READY_SECONDS = 60.0
TEXT_LIMIT = 300


_siblings = {}


def sibling(name):
    """The module NAME.py beside this file (ssh_keys: the records and their checks, ssh_mcp: the syntax of a target), loaded
    once, as a copy of its own."""
    loaded = _siblings.get(name)
    if loaded is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location(f"sandbox_ai_{name}_for_ssh_key_agent",
                                                      os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                   f"{name}.py"))
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _siblings[name] = loaded
    return loaded


def record_for(name):
    """The record of the key NAME in sandbox-ai ssh-keys' store (ssh_keys.find: one store for both modes); ValueError
    says what is missing."""
    try:
        return sibling("ssh_keys").find(name)
    except ValueError as exc:
        raise ValueError(f"--ssh-key {name}: {exc}") from None


def is_address(host):
    import ipaddress
    try:
        ipaddress.ip_address(str(host).strip("[]"))
    except ValueError:
        return False
    return True


def parse_target(text):
    """{"user", "host", "port", "address"} of [USER@]HOST[:PORT] (a name, an address, [IPv6]:PORT; port 22 where none) as
    sandbox-ai ssh-keys reads it (ssh_mcp.target_parts); ValueError."""
    user, host, port = sibling("ssh_mcp").target_parts(text)
    return {"user": user, "host": host, "port": port, "address": is_address(host)}


def public_git_host(host):
    """Whether HOST is a public Git host, or below one: the four of this module, and every one the SSH MCP server (variant 2)
    and `ssh-keys add` refuse (ssh_mcp.PUBLIC_GIT_HOSTS, the privacy check's list) - one answer for both modes."""
    host = str(host).lower().rstrip(".")
    if any(host == name or host.endswith("." + name) for name in PUBLIC_GIT_HOSTS):
        return True
    return bool(sibling("ssh_mcp").public_git_host(host) or sibling("ssh_keys").public_git_host(host))


def target_text(target):
    host = f"[{target['host']}]" if ":" in target["host"] else target["host"]
    return f"{host}:{target['port']}"


def key_targets(record):
    """The parsed targets of RECORD (ValueError for one that is none, or a public Git host)."""
    found = [parse_target(value) for value in record.get("targets") or []]
    for target in found:
        if public_git_host(target["host"]):
            raise ValueError(f"{target['host']}: SSH to a public Git host is never given a key container (a push "
                             "there would skip the privacy check): use HTTPS with a Git login")
    return found


def destinations(record):
    """["[USER@]HOST", ...] the key is loaded for (ssh-add -h): where the target names a user, only that user's login."""
    return list(dict.fromkeys((f"{target['user']}@" if target["user"] else "") + target["host"]
                              for target in key_targets(record)))


def allowed_targets(record):
    """["HOST:PORT", ...]: what the firewall must allow for the key's targets (22 where no port is given)."""
    return [target_text(target) for target in key_targets(record)]


def host_of_pattern(pattern):
    """The host name or address a known_hosts pattern names ("host", "[host]:port"), lower case."""
    pattern = pattern.lower()
    if pattern.startswith("["):
        return pattern[1:].partition("]")[0]
    return pattern


def pinned_for(record):
    """The parsed known-host entries of RECORD; ValueError when a target has no pinned host key (variant 1 never
    asks the human on a first connection: the container signs for pinned host keys only). A pattern names the
    target's host (with or without [host]:port)."""
    entries = [parse_known_host(line) for line in record.get("known_hosts") or []]
    for target in key_targets(record):
        if not any(host_of_pattern(h) == target["host"] for entry in entries for h in entry["hosts"]):
            raise ValueError(f"the target {target_text(target)} has no pinned host key: ssh-keys add ... "
                             f"--known-host \"{target['host']} ssh-ed25519 AAAA...\" (ssh-keyscan shows it)")
    return entries


def check_record(record):
    """ValueError when RECORD cannot be a key container (not mode agent, a bad name, no target, an unpinned one)."""
    if not NAME.fullmatch(str(record.get("name"))):
        raise ValueError(f"a key's name is lower case letters, digits, . _ - (at most 30): {record.get('name')!r}")
    if record.get("mode") != "agent":
        raise ValueError(f"--ssh-key {record['name']}: its mode is {record.get('mode')}, not agent")
    if not record.get("targets"):
        raise ValueError(f"--ssh-key {record['name']}: no targets (ssh-keys add ... --for TARGET)")
    pinned_for(record)


def one_line(value, limit=TEXT_LIMIT):
    text = "".join(c if c.isprintable() else "?" for c in str(value))
    return text[:limit]


def append_log(path, record):
    """RECORD as a line of the run's connection log (JSON lines, appended under the file's lock, as the proxy's
    records are)."""
    import fcntl
    line = (json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    descriptor = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with contextlib.suppress(OSError):
            fcntl.flock(descriptor, fcntl.LOCK_EX)
        view = memoryview(line)
        while view:
            view = view[os.write(descriptor, view):]
    finally:
        os.close(descriptor)


class RunInfo:
    """What the start tells prepare_agent_key about itself (every field has a default except RUN_ID):
    run_id          the run's id (names the container and the log's records)
    backend         "podman" or "bwrap"
    image           the image of the container (an image of the agent's own: it has python3 and OpenSSH), Podman
    podman_command  f(*args) -> the podman command line (the start's: --url ...); default podman
    approvals_dir   the run's approvals folder (--confirm's questions); None: --confirm cannot be asked, so refused
    log_path        the run's connection log (a file); None: a log of its own beside the sockets is kept
    ask_timeout     seconds a question waits for the human (the start's --ask-timeout)
    state_dir       a private folder for this key's sockets (default: XDG_RUNTIME_DIR or the temp folder)
    limits          the container's limits (memory, cpus, pids, tmp), KEY_LIMITS where not given
    skipped_limits  limits this host cannot enforce (mcp.unenforced_limits()[0]): left out, as an MCP server's are
    prefix          Bubblewrap: a command that puts it in a systemd scope with its limits (mcp_rootfs.limits_prefix)
    notify          f(title, text): a desktop notification when --confirm asks (approvals.desktop_notification)
    on_machine      the start runs through a podman machine (macOS) or another Podman service: no socket crosses
    probe           f(argv) -> (exit status, output): runs a command to look at the image or host (check_openssh)
    throttle        runtime.SshThrottle (the class): where the key's refusals are counted as variant 2's gateway counts its
                    refused calls; None: not counted
    """

    def __init__(self, run_id, backend="podman", image=None, podman_command=None, approvals_dir=None, log_path=None,
                 ask_timeout=60, state_dir=None, limits=None, skipped_limits=(), prefix=(), notify=None,
                 on_machine=False, python="/usr/bin/python3", script=None, probe=None, throttle=None):
        self.run_id, self.backend, self.image = str(run_id), backend, image
        self.podman_command = podman_command or (lambda *args: ["podman", *args])
        self.approvals_dir, self.log_path, self.ask_timeout = approvals_dir, log_path, ask_timeout
        self.state_dir, self.limits, self.skipped_limits = state_dir, limits, tuple(skipped_limits)
        self.prefix, self.notify, self.on_machine, self.python = list(prefix), notify, on_machine, python
        self.script = script or os.path.abspath(__file__)
        self.probe = probe or run_probe
        self.throttle = throttle


def run_probe(argv):
    """(exit status, standard output and error) of ARGV, for a look at an image or this host."""
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=120, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, str(exc)
    return done.returncode, (done.stdout + done.stderr).decode("utf-8", "replace")


def openssh_version(text):
    """(major, minor) of the first "OpenSSH_9.2p1" in TEXT (ssh -V), or None."""
    found = re.search(r"OpenSSH_(\d+)\.(\d+)", text)
    return (int(found[1]), int(found[2])) if found else None


def check_openssh(run, name):
    """ValueError, with what is missing and the way out, unless the image (this host, with Bubblewrap) has ssh-agent and
    ssh-add of OpenSSH 8.9 or later: the key container needs the agent's destination constraints (ssh-add -h/-H) and
    session-bind. No other agent is used instead."""
    where = f"the image {run.image}" if run.backend == "podman" else "this host"
    script = "command -v ssh-agent && command -v ssh-add && ssh -V 2>&1"
    if run.backend == "podman":
        argv = [*run.podman_command("run"), "--rm", "--pull=never", "--network=none", "--cap-drop=all", "--read-only",
                "--entrypoint=/bin/sh", run.image, "-c", script]
    else:
        argv = ["/bin/sh", "-c", script]
    status, output = run.probe(argv)
    version = openssh_version(output)
    if status != 0 or version is None:
        raise ValueError(f"--ssh-key {name}: {where} has no ssh-agent and ssh-add (OpenSSH {MIN_OPENSSH[0]}."
                         f"{MIN_OPENSSH[1]} or later), which the key container runs: install openssh-client in the "
                         "image (sandbox-ai images new --base) or give the key the default mode mcp"
                         + (f" ({one_line(output.strip().splitlines()[-1], 120)})" if output.strip() else ""))
    if version < MIN_OPENSSH:
        raise ValueError(f"--ssh-key {name}: {where} has OpenSSH {version[0]}.{version[1]}; the key container needs "
                         f"{MIN_OPENSSH[0]}.{MIN_OPENSSH[1]} or later (destination-constrained keys): update "
                         "openssh-client in the image or give the key the default mode mcp")
    return version


def container_name(run, name):
    return f"sandbox-ai-sshkey-{name}-{re.sub(r'[^A-Za-z0-9_.-]', '', run.run_id)[:40]}"


def container_argv(run, name, agent_dir, ctl_dir):
    """The podman command that runs the key container: a read-only root, no capabilities, no new privileges, no network
    at all, the key's folder a tmpfs (the key is written there as a file of mode 0400 and removed once read), the
    limits of an MCP server's kind, the socket's folder and the host's control socket the only mounts besides this
    file (read-only). Standard input stays open: the key and the config arrive there, and its end ends the container."""
    limits = {**KEY_LIMITS, **(run.limits or {})}
    skipped = set(run.skipped_limits)
    command = [*run.podman_command("run"), "--rm", "-i", f"--name={container_name(run, name)}", "--pull=never",
               "--log-driver=none", "--cap-drop=all", "--security-opt=no-new-privileges", "--read-only",
               "--network=none", "--label=sandbox-ai.role=ssh-key", f"--label=sandbox-ai.run={run.run_id}",
               f"--label=sandbox-ai.ssh-key={name}",
               f"--tmpfs=/tmp:rw,nosuid,nodev,noexec,size={limits['tmp']},notmpcopyup",
               f"--tmpfs={KEY_DIR}:rw,nosuid,nodev,noexec,mode=0700,size=1m,notmpcopyup"]
    if "pids" not in skipped:
        command.append(f"--pids-limit={limits['pids']}")
    if "memory" not in skipped:
        command.append(f"--memory={limits['memory']}")
    if "cpus" not in skipped:
        command.append(f"--cpus={min(float(limits['cpus']), float(os.cpu_count() or 1)):g}")
    command += ["--user=0:0",  # (the mounted folders belong to you, who are root in rootless Podman)
                f"--volume={agent_dir}:{AGENT_SOCKET_DIR}:rw", f"--volume={ctl_dir}:{CTL_DIR}:rw",
                f"--volume={run.script}:{SCRIPT_PATH}:ro", "--entrypoint=/usr/bin/python3", run.image,
                "-I", "-S", SCRIPT_PATH, "serve"]
    return command


def bwrap_argv(run, name, agent_dir, ctl_dir):
    """The Bubblewrap command of the key container: every namespace new (so no network), no capabilities, the host's
    /usr read-only, a tmpfs for the key, the same two folders and this file."""
    command = [*run.prefix, "bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL",
               "--clearenv", "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib",
               "/lib"]
    if os.path.isdir("/usr/lib64"):
        command += ["--symlink", "usr/lib64", "/lib64"]
    command += ["--proc", "/proc", "--dev", "/dev", "--size", str(8 << 20), "--tmpfs", "/tmp", "--perms", "0700",
                "--size", str(1 << 20), "--tmpfs", KEY_DIR, "--bind", str(agent_dir), AGENT_SOCKET_DIR, "--bind",
                str(ctl_dir), CTL_DIR, "--ro-bind", run.script, SCRIPT_PATH, "--setenv", "PATH", "/usr/bin", "--",
                run.python, "-I", "-S", SCRIPT_PATH, "serve"]
    return command


def key_config(run, record, entries):
    """The config the container gets with the key on its standard input (paths as the container sees them)."""
    return {"name": record["name"], "socket": f"{AGENT_SOCKET_DIR}/{SOCKET_NAME}", "ctl": f"{CTL_DIR}/{CTL_NAME}",
            "key_dir": KEY_DIR, "known_hosts": [line for line in record["known_hosts"] if line],
            "confirm": record.get("confirm") is True, "ask_timeout": int(run.ask_timeout),
            "destinations": destinations(record)}


class Asker:
    """--confirm: a question of kind ssh-sign in the run's approvals folder (sandbox-ai approvals and the app answer
    it as they answer every question), waited for. Every answer counts for this one signature."""

    def __init__(self, directory, timeout, notify=None, clock=time.monotonic, sleep=time.sleep, stopping=None):
        self.directory, self.timeout, self.notify = directory, timeout, notify
        self.clock, self.sleep, self.stopping = clock, sleep, stopping or threading.Event()
        self.counter, self.lock = 0, threading.Lock()

    def ask(self, info):
        """(allowed, reason) for the signature described by INFO ({"key", "hosts", "hostkey", "user"})."""
        if not self.directory:
            return False, "the human cannot be asked (no approvals folder)"
        with self.lock:
            self.counter += 1
            number = self.counter
        ident = f"{int(time.time())}-{os.getpid()}-{number}"
        directory = self.directory
        os.makedirs(directory, mode=0o700, exist_ok=True)
        question = {"id": ident, "kind": QUESTION_KIND, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "timeout": self.timeout, "key": one_line(info.get("key"), 40),
                    "hosts": [one_line(h, 200) for h in (info.get("hosts") or [])[:5]],
                    "hostkey": one_line(info.get("hostkey"), 80), "user": one_line(info.get("user"), 64)}
        path = os.path.join(directory, f"{ident}.json")
        temporary = os.path.join(directory, f".{ident}.json")
        with open(temporary, "w") as stream:
            json.dump(question, stream)
        os.replace(temporary, path)
        if self.notify:
            with contextlib.suppress(Exception):
                self.notify(f"sandbox-ai: sign in with SSH key {question['key']}?",
                            f"to {', '.join(question['hosts']) or question['hostkey']}\nsandbox-ai approvals allow "
                            f"{ident}")
        deadline = self.clock() + self.timeout
        answer = None
        while self.clock() < deadline and not self.stopping.is_set():
            try:
                with open(os.path.join(directory, f"{ident}.answer")) as stream:
                    found = json.load(stream)
            except (OSError, ValueError, RecursionError):
                found = None
            if isinstance(found, dict):
                allowed = found.get("decision") == "allow"
                answer = {"decision": "allow" if allowed else "deny", "scope": "once",
                          "reason": "answered" if allowed else "the human refused"}
                break
            self.sleep(0.1)
        if answer is None:
            answer = {"decision": "deny", "scope": "once",
                      "reason": "the run ended" if self.stopping.is_set() else f"no answer within {self.timeout} s"}
        with contextlib.suppress(OSError):
            with open(os.path.join(directory, f".{ident}.done"), "w") as stream:
                json.dump(answer, stream)
            os.replace(os.path.join(directory, f".{ident}.done"), os.path.join(directory, f"{ident}.done"))
        return answer["decision"] == "allow", answer["reason"]


class HostSide:
    """The host's end of the container's control socket (a thread of the launcher): writes what the container reports
    into the run's connection log and answers each signature's question. LOG(record) writes one record."""

    def __init__(self, ctl_dir, name, log, asker=None, confirm=False, now=time.time, throttle=None):
        self.path = os.path.join(ctl_dir, CTL_NAME)
        self.name, self.log, self.asker, self.confirm, self.now = name, log, asker, confirm, now
        # THROTTLE: runtime.SshThrottle's class (the one variant 2's gateway counts its refused calls with): refusals
        # of the agent's own doing count in it, three within ten minutes are a circumvention attempt - an event
        # "ssh-circumvention" in the connection log (the safeguards tell the human) - and every signature is refused
        # for fifteen minutes.
        self.throttle = throttle(LogShim(self)) if throttle is not None else None
        self.server = listen_unix(self.path)
        self.server.settimeout(0.3)
        self.stop = threading.Event()
        self.threads = []
        self.thread = threading.Thread(target=self.accept_loop, daemon=True)
        self.thread.start()

    def close(self):
        self.stop.set()
        self.thread.join(5)
        with contextlib.suppress(OSError):
            self.server.close()

    def accept_loop(self):
        while not self.stop.is_set():
            try:
                connection, _ = self.server.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            thread = threading.Thread(target=self.serve, args=(connection,), daemon=True)
            thread.start()
            self.threads.append(thread)

    def entry(self, record, event, verdict, reason):
        hosts = [one_line(h, 200) for h in record.get("hosts") or [] if isinstance(h, str)][:5]
        return {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.now())), "event": event,
                "category": event, "verdict": verdict, "ssh_key": self.name,
                "host": hosts[0] if hosts else one_line(record.get("hostkey") or "?", 100),
                "hostkey": one_line(record.get("hostkey"), 80), "user": one_line(record.get("user"), 64),
                "request": one_line(record.get("request"), 40), "reason": one_line(reason, 300),
                "mode": "agent"}

    def record(self, entry):
        with contextlib.suppress(Exception):  # (a log that cannot be written never stops the run)
            self.log(entry)

    def count(self, request):
        """A refusal that is the agent's doing: counted by the throttle (a pause may begin)."""
        if self.throttle is not None:
            with contextlib.suppress(Exception):
                self.throttle.counted(self.name, one_line(request.get("request") or "sign", 40))

    def serve(self, connection):
        stream = connection.makefile("rwb")
        try:
            for line in stream:
                try:
                    request = json.loads(line)
                except (ValueError, RecursionError):
                    break
                if not isinstance(request, dict):
                    break
                answer = {"id": request.get("id"), "ok": True}
                if request.get("op") == "event":
                    self.record(self.entry(request, CATEGORY_REFUSED, "refused", request.get("reason")))
                    if request.get("counted") is not False:
                        self.count(request)
                elif request.get("op") == "sign":  # (before ssh-agent is asked: --confirm, or a pause, can say no here)
                    allowed, reason = True, "allowed"
                    paused = self.throttle.paused() if self.throttle is not None else None
                    if paused:  # (what the paused SSH tools of variant 2 say: until when and why, no rule)
                        allowed, reason = False, self.throttle.refusal("sign", paused)
                    elif self.confirm:
                        allowed, reason = (self.asker.ask(request) if self.asker else (False, "no question can be asked"))
                    if not allowed:
                        self.record(self.entry(request, CATEGORY_REFUSED, "refused", reason))
                    answer.update(allow=allowed, reason=reason)
                elif request.get("op") == "result":  # (how ssh-agent answered the signature that was passed on)
                    if request.get("ok") is True:
                        self.record(self.entry(request, CATEGORY_SIGN, "allowed", one_line(request.get("reason"))
                                               + (" (the human said yes)" if self.confirm else "")))
                    else:
                        self.record(self.entry(request, CATEGORY_REFUSED, "refused", request.get("reason")))
                        self.count(request)  # (ssh-agent refused what the filter let through: the destination did not fit)
                else:
                    answer = {"id": request.get("id"), "ok": False}
                stream.write(json.dumps(answer).encode() + b"\n")
                stream.flush()
        except OSError:
            pass
        finally:
            with contextlib.suppress(OSError):
                stream.close()
                connection.close()


class LogShim:
    """What the throttle writes its events to (the "server" of runtime.SshThrottle): records of the run's connection log."""

    def __init__(self, side):
        self.side = side

    def log(self, record):
        self.side.record({"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.side.now())), "ssh_key": self.side.name,
                          "mode": "agent", **record})


class Container:
    """The running key container: its process, the host side, the folders. stop() ends all of it (idempotent)."""

    def __init__(self, process, host_side, directory, name_of_container=None, stop_command=None):
        self.process, self.host_side, self.directory = process, host_side, directory
        self.container, self.stop_command = name_of_container, stop_command
        self.stopped = False

    def stop(self):
        if self.stopped:
            return
        self.stopped = True
        if self.host_side is not None:
            self.host_side.stop.set()
            if self.host_side.asker is not None:
                self.host_side.asker.stopping.set()
        if self.process is not None:
            with contextlib.suppress(Exception):
                self.process.stdin.close()  # (its end ends the container)
            try:
                self.process.wait(timeout=5)
            except Exception:  # noqa: BLE001
                if self.stop_command:
                    with contextlib.suppress(Exception):
                        subprocess.run(self.stop_command, stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
                                       check=False)
                with contextlib.suppress(Exception):
                    self.process.kill()
                    self.process.wait(timeout=5)
        if self.host_side is not None:
            self.host_side.close()
        shutil.rmtree(self.directory, ignore_errors=True)


def spawn_process(argv, payload, mounts):
    """The default spawner: ARGV started with PAYLOAD (one line of JSON: the config and the key) on its standard
    input, which stays open. MOUNTS is for test spawners (container path -> host path)."""
    process = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                               start_new_session=True)
    process.stdin.write(payload + b"\n")
    process.stdin.flush()
    return process


def identities_answer(path, timeout=3.0):
    """The public key blob the agent at PATH answers REQUEST_IDENTITIES with, or None."""
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    connection.settimeout(timeout)
    try:
        connection.connect(path)
        connection.sendall(pack_u32(1) + bytes([REQUEST_IDENTITIES]))
        reply = read_message(connection)
        reader = Reader(reply or b"")
        if reader.byte() != IDENTITIES_ANSWER or reader.u32() != 1:
            return None
        return reader.string()
    except (OSError, WireError):
        return None
    finally:
        connection.close()


def ready(answer, expected):
    """Whether the socket's answer to REQUEST_IDENTITIES is the key: its blob (EXPECTED; any one where the file does not
    state it)."""
    return answer is not None and (expected is None or answer == expected)


def prepare_agent_key(run, key_record, secret_bytes, spawn=None, sleep=time.sleep, clock=time.monotonic):
    """Start the key container of KEY_RECORD (mode agent) for the start RUN (RunInfo) with the private key
    SECRET_BYTES; see the top of this file for what comes back. ValueError says why it cannot be (before anything
    starts: the record, the host, the image); RuntimeError when the container does not come up. SPAWN(argv, payload,
    mounts) -> process: a seam for tests."""
    check_record(key_record)
    name = key_record["name"]
    if run.on_machine:
        raise ValueError(f"--ssh-key {name}: a key container with an agent socket needs a Linux host (a socket does not "
                         "cross a Podman machine or --podman-url); give the key the default mode mcp")
    if run.backend == "podman" and not run.image:
        raise ValueError(f"--ssh-key {name}: no image to run the key container in")
    entries = pinned_for(key_record)
    expected = inspect_private_key(secret_bytes)["blob"]  # (a key that cannot be used stops the start now)
    check_openssh(run, name)
    base = run.state_dir or os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    if len(os.path.join(base, "sai-ssh-xxxxxxxx", "agent", SOCKET_NAME)) > SOCKET_PATH_LIMIT:
        base = tempfile.gettempdir()  # (a Unix socket's path is at most about 108 bytes)
    os.makedirs(base, mode=0o700, exist_ok=True)
    directory = tempfile.mkdtemp(prefix="sai-ssh-", dir=base)
    os.chmod(directory, 0o700)
    agent_dir, ctl_dir = os.path.join(directory, "agent"), os.path.join(directory, "ctl")
    os.mkdir(agent_dir, 0o700)
    os.mkdir(ctl_dir, 0o700)
    log_path = run.log_path or os.path.join(directory, "ssh-key.jsonl")
    asker = Asker(os.fspath(run.approvals_dir) if run.approvals_dir else None, run.ask_timeout, run.notify)
    host_side = HostSide(ctl_dir, name, lambda entry: append_log(log_path, {**entry, "run": run.run_id}),
                         asker, confirm=key_record.get("confirm") is True, throttle=run.throttle)
    handle = Container(None, host_side, directory)
    try:
        argv = (container_argv if run.backend == "podman" else bwrap_argv)(run, name, agent_dir, ctl_dir)
        payload = json.dumps({"config": key_config(run, key_record, entries),
                              "key": bytes(secret_bytes).decode("utf-8")}).encode()
        mounts = {AGENT_SOCKET_DIR: agent_dir, CTL_DIR: ctl_dir}
        handle.process = (spawn or spawn_process)(argv, payload, mounts)
        if run.backend == "podman":
            handle.stop_command = run.podman_command("rm", "-f", container_name(run, name))
        socket_path = os.path.join(agent_dir, SOCKET_NAME)
        deadline = clock() + READY_SECONDS
        while not ready(identities_answer(socket_path), expected):
            if getattr(handle.process, "poll", lambda: None)() is not None:
                raise RuntimeError(f"the key container for {name} ended before it was ready"
                                   f"{_stderr_tail(handle.process)}")
            if clock() >= deadline:
                raise RuntimeError(f"the key container for {name} did not answer within {READY_SECONDS:.0f} s"
                                   f"{_stderr_tail(handle.process)}")
            sleep(0.1)
    except BaseException:
        handle.stop()
        raise
    return {"socket_path": socket_path, "agent_dir": agent_dir, "agent_socket": f"{AGENT_DIR}/{SOCKET_NAME}",
            "extra_allow_tcp": allowed_targets(key_record), "env": {"SSH_AUTH_SOCK": f"{AGENT_DIR}/{SOCKET_NAME}"},
            "mounts": [(agent_dir, AGENT_DIR, "ro")], "cleanup": handle.stop, "log_path": log_path,
            "container": container_name(run, name)}


def _stderr_tail(process):
    try:
        text = process.stderr.read(2000).decode("utf-8", "replace") if process.stderr is not None else ""
    except Exception:  # noqa: BLE001 - its output gone: the exit status alone is said
        text = ""
    text = one_line(text.strip().splitlines()[-1] if text.strip() else "", 200)
    return f": {text}" if text else ""


# ---------------------------------------------------------------------------------------------------------------------
# The launcher's hooks (sandbox/agent_sandbox.py calls these three and agent_environment's one line)
# ---------------------------------------------------------------------------------------------------------------------

def key_names(a):
    """The names given with --ssh-key (the shared option; dest ssh_key), without repeats."""
    names = getattr(a, "ssh_key", None) or []
    names = [names] if isinstance(names, str) else list(names)
    return list(dict.fromkeys(str(n) for n in names))


def agent_records(a, lookup=None):
    """[record] of the --ssh-key keys whose mode is agent (the others are variant 2's); ValueError for a key that
    does not exist or cannot be a container."""
    lookup = lookup or record_for
    found = []
    for name in key_names(a):
        record = lookup(name)
        if record.get("mode") == "agent":
            check_record(record)
            found.append(record)
    if len(found) > 1:
        raise ValueError("--ssh-key: one key with mode agent per start (SSH_AUTH_SOCK names one socket): "
                         + ", ".join(r["name"] for r in found) + "; give the others the default mode mcp")
    return found


def network_options(a, lookup=None):
    """At the options: the targets that are addresses become --allow-tcp ADDRESS:PORT, with the source "ssh key
    NAME" in reach(); names are opened once resolved (resolved_network). Errors are left to start_agent_keys."""
    try:
        records = agent_records(a, lookup)
    except ValueError:
        return
    if a.offline:
        return
    for record in records:
        for target in key_targets(record):
            if target["address"]:
                text = target_text(target)
                if text not in a.allow_tcp:
                    a.allow_tcp.append(text)
                a.implied_allows.setdefault(f"tcp:{text}", SOURCE_TEXT.format(name=record["name"]))


def resolved_network(a, hosts, resolve_names, lookup=None):
    """After the launcher resolved its hosts: each target that is a name is resolved (RESOLVE_NAMES({names}) ->
    {name: [addresses]}), pinned (the {name: addresses} returned goes to /etc/hosts and the resolver) and opened on
    the key's port alone (--allow-tcp ADDRESS:PORT; source "ssh key NAME"). A name that does not resolve stops the
    start, as a --llm server's does."""
    try:
        records = agent_records(a, lookup)
    except ValueError:
        return {}
    if a.offline:
        return {}
    pins = {}
    for record in records:
        for target in key_targets(record):
            if target["address"]:
                continue
            addresses = (hosts or {}).get(target["host"])
            if addresses is None:
                addresses = resolve_names([target["host"]])[target["host"]]
                pins[target["host"]] = addresses
            if not addresses:
                raise ValueError(f"--ssh-key {record['name']}: {target['host']} does not resolve")
            for address in addresses:
                text = target_text({"host": address, "port": target["port"]})
                if text not in a.allow_tcp:
                    a.allow_tcp.append(text)
                a.implied_allows.setdefault(f"tcp:{text}", SOURCE_TEXT.format(name=record["name"]))
    return pins


def start_agent_keys(a, cleanup, log_name=None, lookup=None, secret=None, spawn=None, probe=None, throttle=None):
    """After the run's control directory exists: the key container of each --ssh-key key of mode agent, ended with
    the run (CLEANUP is the start's ExitStack). Its folder is mounted read-only in the agent's sandbox
    (a.kit_mounts) and SSH_AUTH_SOCK is set there (a.ssh_agent_env, agent_environment). ValueError stops the start,
    saying why: the secret is missing, the record is wrong, --offline."""
    a.ssh_agent_env = {}
    records = agent_records(a, lookup)
    if not records:
        return
    record = records[0]
    if a.offline:
        raise ValueError(f"--ssh-key {record['name']} needs the network to its targets; drop --offline")
    get = secret or _secret_value
    value = get(record["secret"])
    if value is None:
        raise ValueError(f"--ssh-key {record['name']}: no secret {record['secret']}; keep one with: sandbox-ai "
                         f"secrets set {record['secret']}")
    log_dir = getattr(a, "log_dir", None)
    log_path = os.path.join(os.path.expanduser(str(log_dir)), log_name) if log_dir and log_name else None
    control = getattr(a, "control_dir", None)
    run = RunInfo(a.run_id, backend=a.backend, image=getattr(a, "image", None),
                  podman_command=_podman_command(a), approvals_dir=os.path.join(str(control), "approvals")
                  if control else None, log_path=log_path, ask_timeout=int(getattr(a, "ask_timeout", None) or 60),
                  on_machine=bool(getattr(a, "podman_url", None) or sys.platform != "linux"), probe=probe,
                  throttle=throttle, **_limit_facts(a))
    try:
        text = sibling("ssh_mcp").key_text(value)  # (a secret is one line: the base64 of the key's file, as for mode mcp)
    except ValueError as exc:
        raise ValueError(f"--ssh-key {record['name']}: the secret {record['secret']}: {exc}") from None
    started = prepare_agent_key(run, record, text.encode(), spawn=spawn)
    cleanup.callback(started["cleanup"])
    a.kit_mounts = [*getattr(a, "kit_mounts", []), *started["mounts"]]
    a.ssh_agent_env = dict(started["env"])
    print(f"agent-sandbox: SSH key {record['name']}: its container holds the key; the agent's ssh reaches only its "
          f"socket ({AGENT_DIR}/{SOCKET_NAME}), which signs for {', '.join(started['extra_allow_tcp'])} (pinned host "
          f"keys, session-bound); {LIMIT_NOTICE}", file=sys.stderr)


def environment(a):
    """{SSH_AUTH_SOCK: ...} for the agent's environment (agent_environment): the socket of the key container."""
    return dict(getattr(a, "ssh_agent_env", None) or {})


def _secret_value(name):
    import importlib.util
    here = os.path.dirname(os.path.abspath(__file__))
    module = sys.modules.get("sandbox_ai_secret_store")
    if module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_secret_store_for_ssh", os.path.join(here,
                                                                                                     "secret_store.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module.get(name)


def _podman_command(a):
    url = getattr(a, "podman_url", None)
    return lambda *args: ["podman", *(["--remote", "--url", url] if url else []), *args]


def _limit_facts(a):
    """RunInfo's limits and prefix as this host can enforce them (as an MCP server's are: mcp.unenforced_limits,
    mcp_rootfs.limits_prefix); nothing known is no limit left out."""
    facts = {}
    try:
        import importlib.util
        here = os.path.dirname(os.path.abspath(__file__))
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_for_ssh", os.path.join(here, "mcp.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        facts["skipped_limits"] = tuple(module.unenforced_limits()[0])
    except Exception:  # noqa: BLE001 - not told: all the limits are asked for
        pass
    return facts


def main(argv=None):
    parser = argparse.ArgumentParser(description="the key container's ssh-agent server (started by sandbox-ai)")
    parser.add_argument("command", choices=["serve"])
    args = parser.parse_args(argv)
    del args
    first = sys.stdin.buffer.readline(1 << 20)  # {"config": {...}, "key": "..."}: the key never in an argument or file
    document = json.loads(first)
    config, key_text = document["config"], document["key"]

    stop = threading.Event()

    def watch_stdin():  # the launcher holds our standard input open: its end is ours (serve ends ssh-agent first)
        while sys.stdin.buffer.read(4096):
            pass
        stop.set()
        time.sleep(15)
        os._exit(0)  # (serve did not end in time)
    threading.Thread(target=watch_stdin, daemon=True).start()
    try:
        return serve(config, key_text, stop=stop)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f"ssh key agent: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)  # (the thread that watches standard input is blocked in a read: no interpreter shutdown)
