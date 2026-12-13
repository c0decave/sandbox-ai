#!/usr/bin/env python3
"""The SSH proxy of sandbox-ai (variant 3 of "SSH keys the agent never sees", docs/design/ssh-proxy.md): the program that
runs in the proxy container (sandbox/Containerfile.ssh). The host side (the record, the container, the files of the
sandbox, the CLI) is sandbox/ssh_proxy.py.

  agent's ssh/scp/sftp/git  ->  127.0.0.1:PORT of a target  ->  [this proxy: per-run host key, no client login]
                                  ->  [asyncssh client: the real key, the target's pinned host key]  ->  the target

The proxy terminates the agent's SSH and logs in upstream with the key, which only this process holds (read from the
environment at the start, then in memory). It RECORDS EVERYTHING and judges nothing:
  - a shell or an exec: asciicast v2 (a .cast file per session) with "o" (output) and "i" (typed input) events, nothing
    redacted; what the human types into the session (inject) is marked "m" "human" before its "i" event;
  - SFTP and scp: each operation, and each FILE once (path, direction, bytes, how long), not each chunk; content is not kept;
  - port forwards (-L, -D: direct-tcpip, opened from the TARGET's side; -R: tcpip-forward, the target listening and reaching
    into the sandbox's loopback): the request and, when it ends, the bytes each way; the content is not recorded.
Questions (an approval, like the other kinds) only for a target whose host key is not pinned (ssh-pin-host) and for a
legacy target without a modern key exchange or cipher (ssh-legacy-crypto@HOST, asked once per run, then allowed with a
warning in the log). Live: a control socket (JSON lines) lists the sessions, streams one (watch), types into one (inject) and
ends one or all (kill).

Standard library and asyncssh (EPL-2.0 OR GPL-2.0+; sandbox/Containerfile.ssh pins it).
"""
import argparse
import asyncio
import base64
import codecs
import contextlib
import json
import os
import re
import signal
import sys
import time

import asyncssh
import asyncssh.process
import asyncssh.sftp
from asyncssh import kex as _kex

VERSION = 1
# The algorithms, in the order of preference. What this asyncssh cannot do (sntrup761 without liboqs) is left out, and said
# (algorithms()).
WANT_KEX = ["mlkem768x25519-sha256", "sntrup761x25519-sha512", "sntrup761x25519-sha512@openssh.com", "curve25519-sha256"]
WANT_CIPHERS = ["chacha20-poly1305@openssh.com", "aes256-gcm@openssh.com", "aes128-gcm@openssh.com"]
WANT_MACS = ["hmac-sha2-512-etm@openssh.com", "hmac-sha2-256-etm@openssh.com"]   # (only a cipher that is no AEAD uses one: none above)
WANT_HOSTKEYS = ["ssh-ed25519", "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384", "ecdsa-sha2-nistp521",
                 "rsa-sha2-512", "rsa-sha2-256"]
# What a LEGACY target is talked to with once the human allowed it: no AEAD cipher, no curve25519 - still SHA-2, no CBC, no SHA-1.
LEGACY_KEX = ["ecdh-sha2-nistp256", "ecdh-sha2-nistp384", "ecdh-sha2-nistp521", "diffie-hellman-group-exchange-sha256",
              "diffie-hellman-group16-sha512", "diffie-hellman-group14-sha256"]
LEGACY_CIPHERS = ["aes256-ctr", "aes192-ctr", "aes128-ctr"]
LEGACY_MACS = ["hmac-sha2-512", "hmac-sha2-256"]
SESSION_CAP = 16 << 20        # bytes of one session's recording (both directions); the rest is counted, not kept
RUN_CAP = 1 << 30             # bytes of all the run's recordings
EVENTS_CAP = 256 << 20        # bytes of the run's events.jsonl
BACKLOG_CAP = 8 << 20         # what a watcher is sent of a session so far
MAX_CASTS = 5000              # recordings (.cast files) of the run: each session makes one, a file and an inode of its own
MAX_SESSIONS = 20000          # sessions kept in memory (the control socket lists them); the oldest ended ones are let go
MAX_CONNECTIONS = 64          # connections of the agent at once; the next is refused
MAX_READ = 1 << 20            # bytes of one SFTP read the proxy answers with (the client asks again for the rest)
DENIED_SECONDS = 300          # a refused or unanswered host key is not asked about again for this long
KEEPALIVE = 60
ASK_SECONDS = 60
CTL_NAME = "ctl.sock"
HOSTKEY_ENV = "SANDBOX_AI_SSH_HOSTKEY"
KEY_ENV = "SANDBOX_AI_SSH_KEY"
LEGACY_KIND = "ssh-legacy-crypto"
PIN_KIND = "ssh-pin-host"
KILLED = "killed by the human"


def have(wanted):
    known = {a.decode() if isinstance(a, bytes) else a for a in _kex.get_kex_algs()}
    return [a for a in wanted if a in known]


def algorithms(legacy=False):
    """(the asyncssh options of the modern lists - with LEGACY, of what a legacy target is allowed -, the kex names asked for
    that this asyncssh cannot do)."""
    kex = have(WANT_KEX)
    missing = [a for a in WANT_KEX if a not in kex]
    if legacy:
        kex = [*kex, *have(LEGACY_KEX)]
    return dict(kex_algs=kex, encryption_algs=[*WANT_CIPHERS, *(LEGACY_CIPHERS if legacy else [])],
                mac_algs=[*WANT_MACS, *(LEGACY_MACS if legacy else [])], compression_algs=["none"]), missing


def text_of(value):
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).decode("utf-8", "replace")
    return value if isinstance(value, str) else str(value)


# --- the records ---------------------------------------------------------------------------------------------------------

class Records:
    """The run's recordings: events.jsonl (every event) and one .cast per shell or exec session, in one folder. Everything
    unredacted (the human's decision: everything, no redaction). Sessions are numbered s0001, s0002 ... Caps keep a busy
    session from filling the disk: the part beyond them is counted, not kept (an event says so once)."""

    def __init__(self, directory, run="", key="", clock=time.time, max_casts=None):
        self.dir = directory
        self.run, self.key, self.clock = run, key, clock
        self.max_casts, self.max_sessions, self.casts = max_casts or MAX_CASTS, MAX_SESSIONS, 0
        os.makedirs(directory, mode=0o700, exist_ok=True)
        self.events_file = open(os.path.join(directory, "events.jsonl"), "a", buffering=1, encoding="utf-8")
        self.events_size = 0
        self.size = 0
        self.number = 0
        self.sessions = {}       # id -> Session (every one of the run, live and ended)
        self.connections = {}    # id -> the ProxyServer of a live connection
        self.cap_said = set()

    def next_session(self):
        self.number += 1
        return f"s{self.number:04d}"

    def prune(self):
        """The oldest ENDED sessions let go of when more than max_sessions are kept (a live one never; what they did stays in
        events.jsonl): a hostile agent that opens sessions in a loop does not fill the proxy's memory."""
        extra = len(self.sessions) - self.max_sessions
        if extra <= 0:
            return
        for ident in [i for i, s in self.sessions.items() if s.ended is not None][:extra]:
            del self.sessions[ident]

    def event(self, type_, **fields):
        record = {"ts": round(self.clock(), 3), "run": self.run, "key": self.key, "type": type_}
        record.update({k: v for k, v in fields.items() if v is not None})
        line = json.dumps(record, default=text_of, ensure_ascii=False) + "\n"
        if self.events_size + len(line) > EVENTS_CAP:
            if "events" not in self.cap_said:
                self.cap_said.add("events")
                self.events_file.write(json.dumps({"ts": round(self.clock(), 3), "type": "recording-capped",
                                                   "what": "events.jsonl", "cap": EVENTS_CAP}) + "\n")
            return record
        self.events_size += len(line)
        self.events_file.write(line)
        return record

    def room(self, wanted):
        """Whether WANTED bytes of recording fit in the run's cap."""
        return self.size + wanted <= RUN_CAP

    def close(self):
        with contextlib.suppress(Exception):
            self.events_file.close()


class Cast:
    """An asciicast v2 writer (https://docs.asciinema.org/manual/asciicast/v2/): header, then [seconds, code, data] lines,
    flushed per line (tail -f shows a session as it goes). Codes: "o" output, "i" input (the agent's typing), "m" a marker
    ("human" before the "i" event of what the human injected, "end: ..." at the end), "r" a resize ("COLSxROWS")."""

    def __init__(self, records, session, header):
        self.records, self.session = records, session
        self.path = os.path.join(records.dir, session.id + ".cast")
        self.file = open(self.path, "w", buffering=1, encoding="utf-8")
        self.t0 = records.clock()
        self.size = 0
        self.capped = False
        self.decoders = {}
        self.write_line(json.dumps({**header, "version": 2, "timestamp": int(self.t0)}, ensure_ascii=False))

    def write_line(self, line):
        size = len(line.encode("utf-8")) + 1
        if self.size + size > SESSION_CAP or not self.records.room(size):
            if not self.capped:
                self.capped = True
                self.records.event("recording-capped", session=self.session.id, what="cast", cap=SESSION_CAP)
            return False
        self.size += size
        self.records.size += size
        self.file.write(line + "\n")
        return True

    def text(self, code, data):
        if not isinstance(data, (bytes, bytearray)):
            return data
        decoder = self.decoders.get(code)
        if decoder is None:
            decoder = self.decoders[code] = codecs.getincrementaldecoder("utf-8")("replace")
        return decoder.decode(bytes(data))

    def add(self, code, data, by=None):
        """One event; the watchers get it too (also what the cap kept out of the file)."""
        now = round(self.records.clock() - self.t0, 6)
        text = self.text(code, data)
        if by == "human":
            self.write_line(json.dumps([now, "m", "human"]))
            self.session.publish((now, "m", "human"))
        self.write_line(json.dumps([now, code, text], ensure_ascii=False))
        self.session.publish((now, code, text))

    def close(self):
        with contextlib.suppress(Exception):
            self.file.close()


class Session:
    """A recorded thing of the agent's: a shell or exec (kind "shell"/"exec"), "sftp", "scp", or a "forward". A live one can be
    watched (subscribers), typed into (write_input) and ended (kill)."""

    def __init__(self, records, kind, conn, user, target, peer, command=None, pty=False, size=None, term=None):
        self.records = records
        self.id = records.next_session()
        self.kind, self.conn, self.user, self.target, self.peer = kind, conn, user, target, peer
        self.command, self.pty, self.term = command, pty, term
        self.size = list(size) if size else None
        self.started = records.clock()
        self.ended = None
        self.status = None
        self.reason = None
        self.bytes_in = self.bytes_out = 0
        self.cast = None
        self.subscribers = []
        self.write_input = None      # f(bytes): into the upstream's input (shell, exec)
        self.close_hook = None       # f(): ends the session's channels (kill)
        records.sessions[self.id] = self
        records.prune()

    def start_cast(self):
        header = {"width": (self.size or [80, 24])[0] or 80, "height": (self.size or [80, 24])[1] or 24,
                  "env": {"TERM": self.term or ""}, "title": f"{self.user}@{self.target} {self.command or ''}".strip(),
                  "sandbox_ai": {"session": self.id, "kind": self.kind, "target": self.target, "user": self.user,
                                 "command": self.command, "pty": self.pty, "peer": self.peer, "run": self.records.run}}
        if self.command:
            header["command"] = self.command
        if self.records.casts >= self.records.max_casts:    # (counted, not kept: a file and an inode for each would fill the disk)
            if "casts" not in self.records.cap_said:
                self.records.cap_said.add("casts")
                self.records.event("recording-capped", what="casts", cap=self.records.max_casts)
            return None
        self.records.casts += 1
        self.cast = Cast(self.records, self, header)
        return self.cast

    def publish(self, item):
        for queue in list(self.subscribers):
            queue.put_nowait(item)

    def feed(self, code, data, by="agent"):
        """Output (code "o") or typed input (code "i") of the session; BY "human" marks what a human injected."""
        if code == "o":
            self.bytes_out += len(data)
        elif code == "i":
            self.bytes_in += len(data)
        if self.cast is not None:
            self.cast.add(code, data, by=by if code == "i" else None)

    def resized(self, cols, rows):
        self.size = [cols, rows]
        if self.cast is not None:
            self.cast.add("r", f"{cols}x{rows}")

    def info(self):
        return {"id": self.id, "kind": self.kind, "conn": self.conn, "user": self.user, "target": self.target,
                "peer": self.peer, "command": self.command, "pty": self.pty, "size": self.size, "started": self.started,
                "ended": self.ended, "live": self.ended is None, "status": self.status, "reason": self.reason,
                "bytes_in": self.bytes_in, "bytes_out": self.bytes_out,
                "recording": os.path.basename(self.cast.path) if self.cast is not None else None,
                "input": self.write_input is not None and self.ended is None}

    def finish(self, status=None, reason=None):
        if self.ended is not None:
            return
        self.ended = self.records.clock()
        self.status = status
        self.reason = KILLED if self.reason == KILLED else (reason or self.reason or "closed")
        self.write_input = None
        if self.cast is not None:
            self.cast.add("m", f"end: {self.reason}" + (f" (status {status})" if status is not None else ""))
            self.cast.close()
        self.records.event("session-end", session=self.id, kind=self.kind, status=status, reason=self.reason,
                           bytes_in=self.bytes_in, bytes_out=self.bytes_out, seconds=round(self.ended - self.started, 3))
        for queue in list(self.subscribers):
            queue.put_nowait(None)

    def kill(self, reason=KILLED):
        self.reason = reason
        if self.close_hook is not None:
            self.close_hook()


# --- the questions -------------------------------------------------------------------------------------------------------

class Asker:
    """A question of the human, as the other kinds are (a JSON file in the run's approvals folder, answered by `sandbox-ai
    approvals` or the app). No trust on first use and no silent legacy fallback: no answer within the time is no."""

    def __init__(self, directory, timeout=ASK_SECONDS, clock=time.time, sleep=asyncio.sleep):
        self.directory, self.timeout, self.clock, self.sleep = directory, timeout, clock, sleep
        self.counter = 0

    async def ask(self, kind, **fields):
        """(allowed, reason)."""
        if not self.directory:
            return False, "the human cannot be asked (no approvals folder)"
        self.counter += 1
        ident = f"{int(self.clock())}-{os.getpid()}-{self.counter}"
        question = {"id": ident, "kind": kind, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.clock())),
                    "timeout": self.timeout, **fields}
        if fields.get("host"):      # (the decision's name, as the pushes' is: ssh-legacy-crypto@HOST, ssh-pin-host@HOST)
            question["category"] = f"{kind}@{fields['host']}"
        os.makedirs(self.directory, mode=0o700, exist_ok=True)
        path = os.path.join(self.directory, f"{ident}.json")
        temporary = os.path.join(self.directory, f".{ident}.json")
        with open(temporary, "w") as stream:
            json.dump(question, stream)
        os.replace(temporary, path)
        deadline = self.clock() + self.timeout
        answer = None
        while self.clock() < deadline:
            try:
                with open(os.path.join(self.directory, f"{ident}.answer")) as stream:
                    found = json.load(stream)
            except (OSError, ValueError, RecursionError):
                found = None
            if isinstance(found, dict):
                allowed = found.get("decision") == "allow"
                answer = {"decision": "allow" if allowed else "deny", "scope": "once",
                          "reason": "answered" if allowed else "the human refused"}
                break
            await self.sleep(0.1)
        if answer is None:
            answer = {"decision": "deny", "scope": "once", "reason": f"no answer within {self.timeout} s"}
        with contextlib.suppress(OSError):
            done = os.path.join(self.directory, f".{ident}.done")
            with open(done, "w") as stream:
                json.dump(answer, stream)
            os.replace(done, os.path.join(self.directory, f"{ident}.done"))
        return answer["decision"] == "allow", answer["reason"]


# --- the run's state and the upstream leg ----------------------------------------------------------------------------------

def pins_text(target):
    """The known_hosts text of a target's pinned host keys ("HOST KEYTYPE KEY" lines; a host on another port than 22 is also
    written the way OpenSSH's known_hosts has it, [HOST]:PORT)."""
    lines = []
    for line in target.get("known_hosts") or []:
        parts = line.split()
        if len(parts) < 3:
            continue
        lines.append(line)
        if target["port"] != 22 and not parts[0].startswith("["):
            lines.append(f"[{parts[0]}]:{target['port']} {' '.join(parts[1:])}")
    return "\n".join(lines) + "\n" if lines else ""


class Proxy:
    """The run's state: its targets, the key, the records, the questions, and what was answered (once per host)."""

    def __init__(self, config, records, key, host_key, asker=None):
        self.config, self.records, self.key, self.host_key, self.asker = config, records, key, host_key, asker
        self.targets = {t["listen"]: t for t in config["targets"]}
        self.legacy = {}         # host -> True (allowed for this run) / False (refused)
        self.pins = {}           # "host:port" -> the known_hosts object a question pinned (memory only)
        self.denied = {}         # "host:port" -> when the human refused (or did not answer) about its host key
        self.asking = {}         # question token -> the question being asked (every connection that needs it waits for it)
        self.max_connections = int(config.get("max_connections") or MAX_CONNECTIONS)
        self.counter = 0
        self.servers = []
        self.control = None

    def new_conn(self):
        self.counter += 1
        return f"c{self.counter}"

    def known_hosts(self, target):
        text = pins_text(target)
        if text:
            return asyncssh.import_known_hosts(text)
        return self.pins.get(f"{target['host']}:{target['port']}")

    async def ask(self, kind, **fields):
        if self.asker is None:
            return False, "the human cannot be asked"
        return await self.asker.ask(kind, **fields)

    async def ask_once(self, token, kind, **fields):
        """The question TOKEN asked of the human ONCE at a time: a connection that needs the answer of a question being asked waits
        for that one (an agent that connects a thousand times does not put a thousand questions in front of the human)."""
        pending = self.asking.get(token)
        if pending is None:
            pending = self.asking[token] = asyncio.ensure_future(self.ask(kind, **fields))
            pending.add_done_callback(lambda _done: self.asking.pop(token, None))
        return await asyncio.shield(pending)

    async def pin(self, target, algs):
        """The pinned host key of TARGET: its record's, or - for a target with none - what the human says to a question showing
        the fingerprint (kept in memory for the run; --known-host pins it for good). None: not trusted."""
        label = f"{target['host']}:{target['port']}"
        found = self.known_hosts(target)
        if found is not None:
            return found
        if time.time() - self.denied.get(label, -DENIED_SECONDS) < DENIED_SECONDS:    # (refused a moment ago: not asked again)
            return None
        key = await asyncssh.get_server_host_key(target["host"], target["port"], kex_algs=algs["kex_algs"],
                                                 server_host_key_algs=WANT_HOSTKEYS, config=None)
        if key is None:
            return None
        found = self.pins.get(label)      # (answered while this connection read the key)
        if found is not None:
            return found
        fingerprint = key.get_fingerprint()
        keytype = text_of(key.algorithm)
        allowed, why = await self.ask_once(("pin", label, fingerprint), PIN_KIND, host=target["host"], port=target["port"],
                                           key=self.config.get("key", ""), keytype=keytype, fingerprint=fingerprint)
        self.records.event("pin-asked", target=label, fingerprint=fingerprint, allowed=allowed, why=why)
        if not allowed:
            self.denied[label] = time.time()
            return None
        host = target["host"] if target["port"] == 22 else f"[{target['host']}]:{target['port']}"
        self.pins[label] = asyncssh.import_known_hosts(f"{host} {key.export_public_key().decode().strip()}\n")
        return self.pins[label]

    async def upstream(self, target, username, conn_id):
        """The login upstream, with the key, the host key pinned, modern algorithms only - unless the human allowed legacy for this
        host (asked once per run). Returns (connection, legacy). Raises what failed."""
        host = target["host"]
        legacy = self.legacy.get(host)
        for _ in range(2):
            algs, _missing = algorithms(bool(legacy))
            try:
                known = await self.pin(target, algs)
                if known is None:
                    raise ValueError(f"the host key of {host}:{target['port']} is not pinned and was not trusted")
                conn = await asyncssh.connect(
                    host, target["port"], username=username, client_keys=[self.key], agent_path=None, config=None,
                    known_hosts=known, password=None, preferred_auth="publickey", signature_algs=WANT_HOSTKEYS,
                    server_host_key_algs=WANT_HOSTKEYS, keepalive_interval=KEEPALIVE, keepalive_count_max=3,
                    login_timeout=30, **algs)
                return conn, bool(legacy)
            except asyncssh.KeyExchangeFailed as exc:
                if legacy is not None:    # (asked already: yes and it still failed, or no)
                    raise
                allowed, why = await self.ask_once(("legacy", host), LEGACY_KIND, host=host, port=target["port"],
                                                   key=self.config.get("key", ""), problem=str(exc)[:200], conn=conn_id)
                self.legacy[host] = allowed
                legacy = allowed
                self.records.event("legacy-crypto", target=f"{host}:{target['port']}", problem=str(exc)[:200],
                                   allowed=allowed, why=why, conn=conn_id,
                                   warning="the target offers no modern key exchange or cipher: talked to with SHA-2, "
                                           "ECDH/DH and AES-CTR (the human allowed it)" if allowed else None)
                if not allowed:
                    raise
        raise ValueError("the upstream login did not succeed")


# --- SFTP ----------------------------------------------------------------------------------------------------------------

class Handle:
    """An open remote file of the agent's SFTP: its bytes counted, reported once when it is closed."""

    def __init__(self, up, path, pflags):
        self.up, self.path, self.pflags = up, path, pflags
        self.read = self.written = 0
        self.opened = time.time()


class ProxySFTP(asyncssh.SFTPServer):
    """The agent's SFTP (and scp, both protocols, through allow_scp) served by replaying each operation on an SFTP client of the
    upstream connection. Recorded: each operation, and each file once (not each chunk)."""

    def __init__(self, chan, owner, session):
        super().__init__(chan)
        self.owner = owner       # the ProxyServer of the connection
        self.session = session
        self._up = None
        self._lock = asyncio.Lock()

    @property
    def rec(self):
        return self.owner.records

    async def up(self):
        async with self._lock:
            if self._up is None:
                self._up = await self.owner.upstream.start_sftp_client()
            return self._up

    def op(self, name, path=None, **extra):
        self.rec.event("sftp-op", session=self.session.id, conn=self.owner.conn_id, op=name,
                       path=text_of(path) if path is not None else None, **extra)

    async def open(self, path, pflags, attrs):
        return Handle(await (await self.up()).open(path, pflags, attrs, encoding=None), text_of(path), pflags)

    async def close(self, handle):
        await handle.up.close()
        write = bool(handle.pflags & (asyncssh.FXF_WRITE | asyncssh.FXF_APPEND | asyncssh.FXF_CREAT))
        direction = "upload" if handle.written or (write and not handle.read) else "download"
        self.rec.event("sftp-file", session=self.session.id, conn=self.owner.conn_id, path=handle.path,
                       direction=direction, bytes=handle.written or handle.read, bytes_read=handle.read,
                       bytes_written=handle.written, seconds=round(time.time() - handle.opened, 3))
        self.session.bytes_in += handle.written
        self.session.bytes_out += handle.read

    async def read(self, handle, offset, size):
        # (a request of four gigabytes would be read into the proxy's memory whole: a piece is a legal answer, the client asks on)
        data = await handle.up.read(min(size, MAX_READ), offset)
        handle.read += len(data)
        return data

    async def write(self, handle, offset, data):
        await handle.up.write(data, offset)
        handle.written += len(data)
        return len(data)

    async def fstat(self, handle):
        return await handle.up.stat()

    async def fsetstat(self, handle, attrs):
        await handle.up.setstat(attrs)

    async def fsync(self, handle):
        await handle.up.fsync()

    async def statvfs(self, path):
        return await (await self.up()).statvfs(path)

    async def stat(self, path):
        self.op("stat", path)
        return await (await self.up()).stat(path)

    async def lstat(self, path):
        self.op("lstat", path)
        return await (await self.up()).lstat(path)

    async def setstat(self, path, attrs):
        self.op("setstat", path)
        await (await self.up()).setstat(path, attrs)

    async def scandir(self, path):
        self.op("listdir", path)
        async for entry in (await self.up()).scandir(path):
            yield entry

    async def remove(self, path):
        self.op("remove", path)
        await (await self.up()).remove(path)

    async def mkdir(self, path, attrs):
        self.op("mkdir", path)
        await (await self.up()).mkdir(path, attrs)

    async def rmdir(self, path):
        self.op("rmdir", path)
        await (await self.up()).rmdir(path)

    async def realpath(self, path):
        found = await (await self.up()).realpath(path)
        return found if isinstance(found, bytes) else found.encode()

    async def rename(self, old, new):
        self.op("rename", old, to=text_of(new))
        await (await self.up()).rename(old, new)

    async def posix_rename(self, old, new):
        self.op("rename", old, to=text_of(new))
        await (await self.up()).posix_rename(old, new)

    # What asyncssh's SFTPServer does by itself - on the file system of THIS container (its recordings, the control socket's folder,
    # the questions) - unless it is overridden: the extensions hardlink@openssh.com and lsetstat@openssh.com, fstatvfs, and the
    # byte-range locks. Every operation of the agent goes to the target or is refused here (review 0.2.78 B).
    async def link(self, old, new):
        self.op("link", old, to=text_of(new))
        await (await self.up()).link(old, new)

    async def lsetstat(self, path, attrs):
        self.op("lsetstat", path)
        await (await self.up()).setstat(path, attrs, follow_symlinks=False)

    def fstatvfs(self, handle):
        raise asyncssh.SFTPOpUnsupported("fstatvfs is not supported here")

    def lock(self, handle, offset, length, flags):
        raise asyncssh.SFTPOpUnsupported("byte range locks are not supported here")

    def unlock(self, handle, offset, length):
        raise asyncssh.SFTPOpUnsupported("byte range locks are not supported here")

    async def readlink(self, path):
        self.op("readlink", path)
        found = await (await self.up()).readlink(path)
        return found if isinstance(found, bytes) else found.encode()

    async def symlink(self, old, new):
        self.op("symlink", old, to=text_of(new))
        await (await self.up()).symlink(old, new)

    def exit(self):
        self.owner.live.discard(self.session)
        self.session.finish(0)
        # asyncssh's SFTP subsystem ends without an exit status; OpenSSH's scp (SFTP mode) then exits 1.
        if self.channel.get_subsystem() == "sftp":
            self.channel.exit(0)


# --- a session channel -----------------------------------------------------------------------------------------------------

class ProxyProcess(asyncssh.process.SSHServerProcess):
    """One session channel of the agent: a shell or an exec (also git over ssh) piped to the same on the upstream connection and
    recorded, window changes and signals forwarded; sftp and legacy scp are ProxySFTP's."""

    def __init__(self, owner):
        # SFTP version 3: what OpenSSH, Go and Paramiko clients speak.
        super().__init__(self._handler, owner.make_sftp, asyncssh.sftp.MIN_SFTP_VERSION, True)
        self.owner = owner
        self.up = None
        self.session = None

    def exec_requested(self, command):
        return True

    def subsystem_requested(self, subsystem):
        # Only sftp; any other subsystem would fall through to a shell.
        if subsystem != "sftp":
            self.owner.records.event("refused", conn=self.owner.conn_id, what="subsystem", subsystem=subsystem)
            return False
        return super().subsystem_requested(subsystem)

    def terminal_size_changed(self, width, height, pixwidth, pixheight):
        self.owner.records.event("pty-resize", conn=self.owner.conn_id, session=self.session.id if self.session else None,
                                 cols=width, rows=height)
        if self.session is not None:
            self.session.resized(width, height)
        if self.up is not None:
            self.up.change_terminal_size(width, height, pixwidth, pixheight)

    def signal_received(self, name):
        self.owner.records.event("signal", conn=self.owner.conn_id, session=self.session.id if self.session else None,
                                 signal=name)
        if self.up is not None:
            with contextlib.suppress(Exception):
                self.up.send_signal(name)

    async def _handler(self, process):
        owner = self.owner
        records = owner.records
        command = process.command
        pty = process.term_type is not None
        width, height = process.term_size[:2]
        session = Session(records, "exec" if command else "shell", owner.conn_id, owner.user, owner.target_label,
                          owner.peer, command=command, pty=pty, size=(width, height) if width else None,
                          term=process.term_type)
        self.session = session
        records.event("session-start", session=session.id, conn=owner.conn_id, kind=session.kind, command=command, pty=pty,
                      term=process.term_type, size=[width, height] if width else None, user=owner.user,
                      target=owner.target_label, env=dict(process.env) or None)
        session.start_cast()
        owner.live.add(session)
        try:
            self.up = await owner.upstream.create_process(
                command, encoding=None, request_pty=pty, term_type=process.term_type,
                term_size=(width, height) if pty and width else None, env=dict(process.env), stderr=asyncssh.PIPE)
        except (asyncssh.Error, OSError) as exc:
            message = f"sshproxy: the target refused the session: {exc}"
            records.event("session-failed", session=session.id, error=str(exc))
            session.feed("o", (message + "\r\n").encode())
            owner.live.discard(session)
            session.finish(255, "the target refused the session")
            process.stderr.write((message + "\n").encode())
            process.exit(255)
            return
        up = self.up

        async def pump(source, sink, code, eof=False):
            try:
                while True:
                    data = await source.read(65536)
                    if not data:
                        break
                    session.feed(code, data)
                    sink.write(data)
                    await sink.drain()
            except (asyncssh.Error, ConnectionError, OSError):
                pass
            if eof:
                with contextlib.suppress(Exception):
                    sink.write_eof()

        def type_in(data):
            """What the human types: into the upstream's input, recorded as the human's."""
            session.feed("i", data, by="human")
            up.stdin.write(data)

        def end_it():
            with contextlib.suppress(Exception):
                up.close()
            with contextlib.suppress(Exception):
                process.channel.close()
        session.write_input = type_in
        session.close_hook = end_it
        t_in = asyncio.ensure_future(pump(process.stdin, up.stdin, "i", eof=True))
        t_out = asyncio.ensure_future(pump(up.stdout, process.stdout, "o"))
        t_err = asyncio.ensure_future(pump(up.stderr, process.stderr, "o"))
        await asyncio.gather(t_out, t_err, return_exceptions=True)
        with contextlib.suppress(Exception):
            await asyncio.wait_for(up.wait(check=False), 10)
        t_in.cancel()
        status = up.exit_status if up.exit_status is not None else 255
        killed = session.reason == KILLED
        owner.live.discard(session)
        session.finish(status, KILLED if killed else "closed")
        if up.exit_signal and not killed:
            with contextlib.suppress(Exception):
                process.exit_with_signal(up.exit_signal[0], bool(up.exit_signal[1]), up.exit_signal[2])
                return
        process.exit(status)


async def pipe(reader, writer, counter, key):
    try:
        while True:
            data = await reader.read(65536)
            if not data:
                break
            counter[key] += len(data)
            writer.write(data)
            await writer.drain()
    except (asyncssh.Error, ConnectionError, OSError):
        pass
    finally:
        with contextlib.suppress(Exception):
            writer.write_eof()


async def pump_both(first, second, counter):
    """Bytes both ways between two (reader, writer) pairs until both ends are done; "out" counts FIRST's bytes into SECOND."""
    await asyncio.gather(pipe(first[0], second[1], counter, "out"), pipe(second[0], first[1], counter, "in"),
                         return_exceptions=True)
    for _reader, writer in (first, second):
        with contextlib.suppress(Exception):
            writer.close()


# --- a connection of the agent ---------------------------------------------------------------------------------------------

class ProxyServer(asyncssh.SSHServer):
    """One connection of the agent's ssh (one per ssh/scp/sftp/git, or one for all with ControlMaster)."""

    def __init__(self, proxy, target):
        self.proxy, self.target = proxy, target
        self.records = proxy.records
        self.conn_id = proxy.new_conn()
        self.target_label = f"{target['host']}:{target['port']}"
        self.user = None
        self.upstream = None
        self.legacy = False
        self.peer = "?"
        self.live = set()
        self.listeners = []
        self.conn = None
        self.refused = False

    def make_sftp(self, chan):
        command = chan.get_command()
        kind = "scp" if command else "sftp"
        session = Session(self.records, kind, self.conn_id, self.user, self.target_label, self.peer, command=command)
        session.close_hook = chan.close
        self.live.add(session)
        self.records.event("session-start", session=session.id, conn=self.conn_id, kind=kind, command=command,
                           user=self.user, target=self.target_label)
        return ProxySFTP(chan, self, session)

    def connection_made(self, conn):
        self.conn = conn
        peer = conn.get_extra_info("peername") or ("?", 0)
        self.peer = f"{peer[0]}:{peer[1]}"
        if len(self.records.connections) >= self.proxy.max_connections:    # (a flood would hold the proxy's memory and the target's logins)
            self.records.event("refused", conn=self.conn_id, what="connection", peer=self.peer,
                               cap=self.proxy.max_connections)
            self.refused = True
            conn.abort()
            return
        self.records.connections[self.conn_id] = self
        self.records.event("connection", conn=self.conn_id, peer=self.peer, target=self.target_label)

    def connection_lost(self, exc):
        if self.refused:
            return
        for session in list(self.live):
            session.finish(None, "the connection ended")
        for listener in self.listeners:
            with contextlib.suppress(Exception):
                listener.close()
        if self.upstream is not None:
            self.upstream.close()
        self.records.connections.pop(self.conn_id, None)
        self.records.event("connection-end", conn=self.conn_id, error=str(exc) if exc else None)

    async def begin_auth(self, username):
        """The agent needs no login (it listens only where the agent's own sandbox reaches it); the login upstream is made here with
        the real key, so a failing upstream is a failing login for the agent."""
        target = self.target
        self.user = target.get("user") or username
        self.records.event("login", conn=self.conn_id, user=self.user, target=self.target_label, agent_user=username)
        try:
            self.upstream, self.legacy = await self.proxy.upstream(target, self.user, self.conn_id)
        except Exception as exc:  # noqa: BLE001 - whatever it is, the agent's login fails and the human can read why
            self.records.event("upstream-failed", conn=self.conn_id, target=self.target_label,
                               error=f"{type(exc).__name__}: {exc}")
            raise asyncssh.DisconnectError(asyncssh.DISC_NO_MORE_AUTH_METHODS_AVAILABLE,
                                           f"the login to {self.target_label} failed") from None
        up = self.upstream
        self.records.event("upstream-ok", conn=self.conn_id, target=self.target_label, user=self.user, legacy=self.legacy,
                           kex=text_of(getattr(up, "_kex_alg", None) or "") or None, cipher=text_of(up.get_extra_info("send_cipher")),
                           mac=text_of(up.get_extra_info("send_mac")),
                           server_version=text_of(up.get_extra_info("server_version")),
                           warning="legacy cryptography (the human allowed it)" if self.legacy else None)
        return False

    def session_requested(self):
        return ProxyProcess(self)

    # -- forwards: all allowed, recorded --

    def forward_session(self, kind, summary, **fields):
        session = Session(self.records, "forward", self.conn_id, self.user, self.target_label, self.peer, command=summary)
        self.live.add(session)
        self.records.event("forward", session=session.id, conn=self.conn_id, kind=kind, summary=summary, **fields)
        return session

    def end_forward(self, session, counter, reason="closed"):
        session.bytes_in, session.bytes_out = counter.get("in", 0), counter.get("out", 0)
        self.live.discard(session)
        session.finish(None, session.reason if session.reason == KILLED else reason)

    def connection_requested(self, dest_host, dest_port, orig_host, orig_port):
        """-L and -D: the connection is opened FROM THE TARGET's side (the upstream connection), not from the sandbox."""
        owner = self
        label = f"{dest_host}:{dest_port}"

        async def handler(reader, writer):
            session = owner.forward_session("direct-tcpip", f"-L/-D to {label}, opened from the target's side",
                                            dest=label, orig=f"{orig_host}:{orig_port}", opened_from="the target")
            counter = {"in": 0, "out": 0}
            session.close_hook = writer.close
            try:
                up_reader, up_writer = await owner.upstream.open_connection(dest_host, dest_port, orig_host, orig_port)
            except (asyncssh.Error, OSError) as exc:
                owner.records.event("forward-failed", session=session.id, dest=label, error=str(exc))
                owner.end_forward(session, counter, f"the target could not reach {label}: {exc}")
                writer.close()
                return
            session.close_hook = lambda: (writer.close(), up_writer.close())
            await pump_both((reader, writer), (up_reader, up_writer), counter)
            owner.end_forward(session, counter)
        return handler

    def server_requested(self, listen_host, listen_port):
        """-R: the TARGET listens, each connection to it reaches into the agent's sandbox (what the agent's ssh connects to on its
        side). The request is a recorded "forward" session, each connection it brings another."""
        owner = self
        label = f"{listen_host}:{listen_port}"

        async def listen():
            session = owner.forward_session("tcpip-forward", f"-R {label}: the target listens, its connections reach into "
                                            "the sandbox", listen=label, opened_from="the target listens")

            def make_handler(orig_host, orig_port):
                async def handler(reader, writer):
                    inner = owner.forward_session("forwarded-tcpip", f"-R connection from {orig_host}:{orig_port} on the "
                                                  "target, into the sandbox", listen=label, orig=f"{orig_host}:{orig_port}",
                                                  opened_from="the target; reaching into the sandbox")
                    counter = {"in": 0, "out": 0}
                    try:
                        down = await owner.conn.open_connection(listen_host, listen_port, orig_host, orig_port)
                    except (asyncssh.Error, OSError) as exc:
                        owner.records.event("forward-failed", session=inner.id, error=str(exc))
                        owner.end_forward(inner, counter, f"the sandbox side refused: {exc}")
                        writer.close()
                        return
                    inner.close_hook = lambda: (writer.close(), down[1].close())
                    await pump_both((reader, writer), down, counter)
                    owner.end_forward(inner, counter)
                return handler
            try:
                listener = await owner.upstream.start_server(make_handler, listen_host, listen_port)
            except (asyncssh.Error, OSError) as exc:
                owner.records.event("forward-failed", session=session.id, listen=label, error=str(exc))
                owner.end_forward(session, {}, f"the target refused the listener: {exc}")
                return None
            session.close_hook = listener.close
            owner.listeners.append(listener)
            return listener
        return listen()

    def unix_connection_requested(self, dest_path):
        owner = self

        async def handler(reader, writer):
            session = owner.forward_session("direct-streamlocal", f"-L to the socket {dest_path} on the target",
                                            dest=dest_path, opened_from="the target")
            counter = {"in": 0, "out": 0}
            try:
                up_reader, up_writer = await owner.upstream.open_unix_connection(dest_path)
            except (asyncssh.Error, OSError) as exc:
                owner.records.event("forward-failed", session=session.id, dest=dest_path, error=str(exc))
                owner.end_forward(session, counter, f"the target could not open {dest_path}: {exc}")
                writer.close()
                return
            session.close_hook = lambda: (writer.close(), up_writer.close())
            await pump_both((reader, writer), (up_reader, up_writer), counter)
            owner.end_forward(session, counter)
        return handler

    def unix_server_requested(self, listen_path):
        self.records.event("refused", conn=self.conn_id, what="streamlocal-forward", listen=listen_path)
        return False


# --- the control socket ---------------------------------------------------------------------------------------------------

class Control:
    """JSON lines on a unix socket (only the host's folder holds it; the agent's sandbox has no way to it):
      {"op":"hello"}                       -> {"ok":true,"version":1,"run":...,"key":...,"targets":[...]}
      {"op":"sessions"}                    -> {"ok":true,"sessions":[...]}
      {"op":"watch","session":ID}          -> {"ok":true,"session":{...}}, then {"event":[t,code,text]} lines (what is recorded so
                                              far, then live), then {"end":{...}}
      {"op":"inject","session":ID,"data":BASE64} -> {"ok":true}   (typed into the session; recorded as the human's)
      {"op":"kill","session":ID|"all"}     -> {"ok":true,"killed":[ids]}
    """

    def __init__(self, proxy, path):
        self.proxy, self.path = proxy, path
        self.server = None

    async def start(self):
        with contextlib.suppress(FileNotFoundError):
            os.unlink(self.path)
        old = os.umask(0o177)
        try:
            self.server = await asyncio.start_unix_server(self.handle, self.path)
        finally:
            os.umask(old)
        os.chmod(self.path, 0o600)

    async def stop(self):
        if self.server is not None:
            self.server.close()
        with contextlib.suppress(OSError):
            os.unlink(self.path)

    @staticmethod
    def send(writer, document):
        writer.write(json.dumps(document, default=text_of, ensure_ascii=False).encode() + b"\n")

    async def handle(self, reader, writer):
        try:
            while True:
                line = await reader.readline()
                if not line:
                    break
                try:
                    request = json.loads(line)
                except (ValueError, RecursionError):
                    self.send(writer, {"ok": False, "error": "not JSON"})
                    continue
                if not isinstance(request, dict):
                    self.send(writer, {"ok": False, "error": "not an object"})
                    continue
                if request.get("op") == "watch":
                    await self.watch(request, writer)
                    break
                self.send(writer, self.answer(request))
                await writer.drain()
        except (ConnectionError, asyncio.IncompleteReadError, OSError):
            pass
        finally:
            with contextlib.suppress(Exception):
                writer.close()

    def answer(self, request):
        records = self.proxy.records
        op = request.get("op")
        if op == "hello":
            return {"ok": True, "version": VERSION, "run": records.run, "key": records.key,
                    "targets": [f"{t['host']}:{t['port']}" for t in self.proxy.targets.values()]}
        if op == "sessions":
            return {"ok": True, "sessions": [s.info() for s in records.sessions.values()]}
        ident = request.get("session")
        if op == "inject":
            session = records.sessions.get(ident)
            if session is None:
                return {"ok": False, "error": f"no session {ident!r}"}
            if session.ended is not None:
                return {"ok": False, "error": f"the session {ident} has ended"}
            if session.write_input is None:
                return {"ok": False, "error": f"the session {ident} ({session.kind}) takes no typing"}
            try:
                data = base64.b64decode(request.get("data") or "", validate=True)
            except (ValueError, TypeError):
                return {"ok": False, "error": "data is base64"}
            session.write_input(data)
            records.event("inject", session=ident, by="human", bytes=len(data), data=data)
            return {"ok": True, "bytes": len(data)}
        if op == "kill":
            if ident == "all":
                victims = [s for s in records.sessions.values() if s.ended is None]
            else:
                session = records.sessions.get(ident)
                if session is None:
                    return {"ok": False, "error": f"no session {ident!r}"}
                victims = [session] if session.ended is None else []
            for session in victims:
                session.kill()
                records.event("kill", session=session.id, by="human")
            if ident == "all":     # a connection with nothing left to end (a login that waits): ended too
                for connection in list(records.connections.values()):
                    if not connection.live and connection.conn is not None:
                        with contextlib.suppress(Exception):
                            connection.conn.close()
            return {"ok": True, "killed": [s.id for s in victims]}
        return {"ok": False, "error": f"unknown op {op!r}"}

    async def watch(self, request, writer):
        records = self.proxy.records
        session = records.sessions.get(request.get("session"))
        if session is None:
            self.send(writer, {"ok": False, "error": f"no session {request.get('session')!r}"})
            return
        # Subscribed and the backlog read in one step (no await between): nothing is missed, nothing doubled.
        queue = asyncio.Queue()
        backlog = []
        if session.cast is not None:
            if not session.cast.file.closed:    # (an ended session's recording is closed: read as it is)
                session.cast.file.flush()
            with open(session.cast.path, encoding="utf-8") as stream:
                lines = stream.read()[-BACKLOG_CAP:].split("\n")    # (not splitlines(): U+2028, U+2029, U+0085 are in a JSON line as they are)
            for line in lines[1:]:
                with contextlib.suppress(ValueError):
                    backlog.append(json.loads(line))
        if session.ended is None:
            session.subscribers.append(queue)
        self.send(writer, {"ok": True, "session": session.info(), "backlog": len(backlog)})
        for item in backlog:
            self.send(writer, {"event": item})
        await writer.drain()
        try:
            if session.ended is None:
                while True:
                    item = await queue.get()
                    if item is None:
                        break
                    self.send(writer, {"event": list(item)})
                    await writer.drain()
            self.send(writer, {"end": session.info()})
            await writer.drain()
        finally:
            with contextlib.suppress(ValueError):
                session.subscribers.remove(queue)


# --- the program ------------------------------------------------------------------------------------------------------------

async def serve(config, key_text, host_key_text, stop=None, asker=None, ready=None):
    """Start everything: the run's records, one listener per target, the control socket. Returns when STOP (an asyncio.Event) is
    set."""
    records = Records(config["rec_dir"], run=config.get("run", ""), key=config.get("key", ""),
                      max_casts=int(config.get("max_casts") or 0) or None)
    key = asyncssh.import_private_key(key_text)
    host_key = asyncssh.import_private_key(host_key_text)
    if asker is None and config.get("approvals_dir"):
        asker = Asker(config["approvals_dir"], int(config.get("ask_timeout") or ASK_SECONDS))
    proxy = Proxy(config, records, key, host_key, asker)
    algs, missing = algorithms()
    records.event("proxy-start", version=VERSION, listen=[t["listen"] for t in config["targets"]], kex=algs["kex_algs"],
                  ciphers=algs["encryption_algs"], missing=missing or None, asyncssh=asyncssh.__version__)
    for target in config["targets"]:
        server = await asyncssh.create_server(
            lambda target=target: ProxyServer(proxy, target), config.get("bind", "127.0.0.1"), target["listen"],
            server_host_keys=[host_key], encoding=None, agent_forwarding=False, x11_forwarding=False,
            line_editor=False, login_timeout=30, keepalive_interval=KEEPALIVE, signature_algs=WANT_HOSTKEYS, **algs)
        proxy.servers.append(server)
    control = Control(proxy, os.path.join(config.get("ctl_dir", "/run/ssh-ctl"), CTL_NAME))
    await control.start()
    proxy.control = control
    if ready is not None:
        ready(proxy)
    try:
        await (stop or asyncio.Event()).wait()
    finally:
        for server in proxy.servers:
            server.close()
        for connection in list(records.connections.values()):
            with contextlib.suppress(Exception):
                connection.conn.close()
        for session in list(records.sessions.values()):
            session.finish(None, "the proxy ended")
        await control.stop()
        records.event("proxy-end")
        records.close()
    return proxy


def bridge(path):
    """ctl: standard input to the control socket and its answers to standard output (`podman exec -i` from a host where a socket does
    not cross to the container: macOS), until either side ends."""
    import socket
    import threading
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    connection.connect(path)

    def upstream():
        try:
            while True:
                data = sys.stdin.buffer.read1(65536)
                if not data:
                    break
                connection.sendall(data)
        except OSError:
            pass
        with contextlib.suppress(OSError):
            connection.shutdown(socket.SHUT_WR)
    threading.Thread(target=upstream, daemon=True).start()
    try:
        while True:
            data = connection.recv(65536)
            if not data:
                break
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()
    except OSError:
        pass
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="sandbox-ai's SSH proxy (runs in its container, started by sandbox-ai)")
    parser.add_argument("command", choices=["serve", "ctl"])
    parser.add_argument("--config", help="serve: the run's configuration (JSON): targets, folders; no key")
    parser.add_argument("--ctl-dir", default="/run/ssh-ctl", help="ctl: the folder of the control socket")
    args = parser.parse_args(argv)
    if args.command == "ctl":
        return bridge(os.path.join(args.ctl_dir, CTL_NAME))
    if not args.config:
        parser.error("serve needs --config")
    with open(args.config) as stream:
        config = json.load(stream)
    key_text = os.environ.pop(KEY_ENV, "")
    host_key_text = os.environ.pop(HOSTKEY_ENV, "")
    if not key_text or not host_key_text:
        print(f"ssh proxy: the key ({KEY_ENV}) and the host key ({HOSTKEY_ENV}) are given in the environment", file=sys.stderr)
        return 2

    async def run():
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for name in (signal.SIGTERM, signal.SIGINT):
            with contextlib.suppress(NotImplementedError):
                loop.add_signal_handler(name, stop.set)
        await serve(config, key_text, host_key_text, stop=stop)
    try:
        asyncio.run(run())
    except (ValueError, OSError, asyncssh.Error) as exc:
        print(f"ssh proxy: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
