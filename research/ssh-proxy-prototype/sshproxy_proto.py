"""PROTOTYPE (research, not shipped): an SSH proxy that terminates the agent's SSH,
authenticates upstream with a key the client never has, and records everything.

  agent's ssh/scp/sftp/git  ->  [this proxy: per-run host key, no client auth]  ->  real host
                                 records: asciicast v2 (PTY), JSON lines (exec, sftp, scp, forwards)

Built on asyncssh (EPL-2.0 OR GPL-2.0+), used as a library.  Run:

  python sshproxy_proto.py --listen 127.0.0.1:2222 --host-key proxy_host_key \
      --target 10.0.0.5:22 --upstream-key real_key --upstream-known-hosts "10.0.0.5 ssh-ed25519 AAAA..." \
      --record-dir rec/
"""
import argparse
import asyncio
import json
import os
import time

import asyncssh
import asyncssh.process
import asyncssh.sftp
from asyncssh import kex as _kex

# The algorithm policy of the brief.  Anything asyncssh cannot do here is dropped (and said so).
WANT_KEX = ["mlkem768x25519-sha256", "sntrup761x25519-sha512", "curve25519-sha256"]
WANT_CIPHERS = ["chacha20-poly1305@openssh.com", "aes256-gcm@openssh.com", "aes128-gcm@openssh.com"]
WANT_MACS = ["hmac-sha2-512-etm@openssh.com", "hmac-sha2-256-etm@openssh.com"]  # only used by non-AEAD ciphers: none here
WANT_HOSTKEYS = ["ssh-ed25519", "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384", "ecdsa-sha2-nistp521",
                 "rsa-sha2-512", "rsa-sha2-256"]
WANT_SIGS = list(WANT_HOSTKEYS)


def algs():
    have = {a.decode() for a in _kex.get_kex_algs()}
    kex = [a for a in WANT_KEX if a in have]
    return dict(
        kex_algs=kex, encryption_algs=WANT_CIPHERS, mac_algs=WANT_MACS,
        compression_algs=["none"],
    ), [a for a in WANT_KEX if a not in have]


class Recorder:
    """One per proxied connection.  events.jsonl is shared by the run; .cast per shell session."""

    def __init__(self, record_dir, conn_id, peer):
        self.dir = record_dir
        self.conn_id = conn_id
        self.peer = peer
        os.makedirs(record_dir, exist_ok=True)
        self.events = open(os.path.join(record_dir, "events.jsonl"), "a", buffering=1)
        self.n_cast = 0
        self.subscribers = []  # live view: callables(kind, bytes)

    def event(self, type_, **kw):
        rec = {"ts": round(time.time(), 3), "conn": self.conn_id, "peer": self.peer, "type": type_}
        rec.update(kw)
        self.events.write(json.dumps(rec, default=lambda o: o.decode("utf-8", "replace") if isinstance(o, bytes) else str(o)) + "\n")

    def cast(self, term, size, env, command, record_input):
        self.n_cast += 1
        path = os.path.join(self.dir, "%s-%d.cast" % (self.conn_id, self.n_cast))
        return Cast(path, term, size, env, command, record_input, self.subscribers)


class Cast:
    """asciicast v2 writer (https://docs.asciinema.org/manual/asciicast/v2/)."""

    def __init__(self, path, term, size, env, command, record_input, subscribers):
        self.f = open(path, "w", buffering=1)
        self.path = path
        self.t0 = time.time()
        self.record_input = record_input
        self.subs = subscribers
        hdr = {"version": 2, "width": size[0] or 80, "height": size[1] or 24, "timestamp": int(self.t0),
               "env": {"TERM": term or "", "SHELL": (env or {}).get("SHELL", "")}}
        if command:
            hdr["command"] = command
        self.f.write(json.dumps(hdr) + "\n")
        self._dec = {}

    def _write(self, code, data):
        self.f.write(json.dumps([round(time.time() - self.t0, 6), code, data]) + "\n")

    def _text(self, kind, data):
        import codecs
        d = self._dec.setdefault(kind, codecs.getincrementaldecoder("utf-8")("replace"))
        return d.decode(data)

    def out(self, data):
        for s in self.subs:
            s("o", data)
        self._write("o", self._text("o", data))

    def inp(self, data):
        # Off by default: typed input can hold passwords typed at prompts (open question).
        if self.record_input:
            self._write("i", self._text("i", data))

    def resize(self, w, h):
        self._write("r", "%dx%d" % (w, h))

    def close(self):
        self.f.close()


class Policy:
    """Hook points; the real product plugs variant 2's rules here (read-free / ask / refuse)."""

    DENY_PATH = ("/.ssh/", "id_rsa", "id_ed25519", ".pem", ".env", ".netrc", "/etc/shadow")

    def __init__(self, deny_exec=(), ask=None):
        self.deny_exec = deny_exec
        self.ask = ask or (lambda kind, what: True)

    def exec(self, command):
        for d in self.deny_exec:
            if d in command:
                return False, "command matches a refused pattern: %s" % d
        return (True, "") if self.ask("exec", command) else (False, "the human said no")

    def sftp(self, op, path):
        p = path.decode("utf-8", "replace") if isinstance(path, bytes) else str(path)
        if op not in ("listdir", "realpath", "mkdir", "rmdir") and any(x in p for x in self.DENY_PATH):
            return False, "key-like path"
        return True, ""


class ProxySFTP(asyncssh.SFTPServer):
    """Terminates the agent's SFTP (and, via allow_scp, `scp` in either protocol) and replays each
    operation on an SFTP client of the upstream connection: every operation is seen, logged, checkable."""

    def __init__(self, chan, ctx):
        super().__init__(chan)
        self.ctx = ctx
        self._up = None
        self._lock = asyncio.Lock()

    async def up(self):
        async with self._lock:
            if self._up is None:
                self._up = await self.ctx.upstream.start_sftp_client()
            return self._up

    def _chk(self, op, path, **kw):
        ok, why = self.ctx.policy.sftp(op, path)
        self.ctx.rec.event("sftp", op=op, path=path, allowed=ok, why=why, **kw)
        if not ok:
            raise asyncssh.SFTPPermissionDenied(why)

    async def open(self, path, pflags, attrs):
        self._chk("open", path, pflags=pflags)
        return await (await self.up()).open(path, pflags, attrs, encoding=None)

    async def close(self, f):
        await f.close()

    async def read(self, f, offset, size):
        self.ctx.rec.event("sftp", op="read", offset=offset, size=size)
        return await f.read(size, offset)

    async def write(self, f, offset, data):
        self.ctx.rec.event("sftp", op="write", offset=offset, size=len(data))
        await f.write(data, offset)
        return len(data)

    async def fstat(self, f):
        return await f.stat()

    async def fsetstat(self, f, attrs):
        self.ctx.rec.event("sftp", op="fsetstat", size=attrs.size, permissions=attrs.permissions)
        await f.setstat(attrs)

    async def fsync(self, f):
        await f.fsync()

    async def statvfs(self, path):
        return await (await self.up()).statvfs(path)

    async def stat(self, path):
        self._chk("stat", path)
        return await (await self.up()).stat(path)

    async def lstat(self, path):
        self._chk("lstat", path)
        return await (await self.up()).lstat(path)

    async def setstat(self, path, attrs):
        self._chk("setstat", path)
        await (await self.up()).setstat(path, attrs)

    async def scandir(self, path):
        self._chk("listdir", path)
        async for name in (await self.up()).scandir(path):
            yield name

    async def remove(self, path):
        self._chk("remove", path)
        await (await self.up()).remove(path)

    async def mkdir(self, path, attrs):
        self._chk("mkdir", path)
        await (await self.up()).mkdir(path, attrs)

    async def rmdir(self, path):
        self._chk("rmdir", path)
        await (await self.up()).rmdir(path)

    async def realpath(self, path):
        r = await (await self.up()).realpath(path)
        return r if isinstance(r, bytes) else r.encode()

    async def rename(self, a, b):
        self._chk("rename", a, to=b)
        await (await self.up()).rename(a, b)

    async def posix_rename(self, a, b):
        self._chk("rename", a, to=b)
        await (await self.up()).posix_rename(a, b)

    async def readlink(self, path):
        self._chk("readlink", path)
        r = await (await self.up()).readlink(path)
        return r if isinstance(r, bytes) else r.encode()

    async def symlink(self, a, b):
        self._chk("symlink", a, to=b)
        await (await self.up()).symlink(a, b)

    def exit(self):
        self.ctx.rec.event("sftp-end")
        # asyncssh's SFTP subsystem ends without an exit status; OpenSSH's scp (SFTP mode) then exits 1.
        if self.channel.get_subsystem() == "sftp":
            self.channel.exit(0)


class ProxyProcess(asyncssh.process.SSHServerProcess):
    """One session channel of the agent: a shell, an exec (also git-over-ssh, legacy scp -t/-f is
    handled by ProxySFTP), or sftp.  Window changes and signals are forwarded."""

    def __init__(self, ctx):
        super().__init__(self._handler, ctx.sftp_factory, asyncssh.sftp.MIN_SFTP_VERSION, True)  # SFTP v3: what OpenSSH, Go and Paramiko clients speak
        self.ctx = ctx
        self.up_proc = None
        self.cast = None

    def exec_requested(self, command):
        if command.startswith('scp '):
            self.ctx.rec.event('scp-legacy', command=command)  # served by ProxySFTP, every file op is logged there
        return True

    def subsystem_requested(self, subsystem):
        # Only sftp (served by ProxySFTP).  Any other subsystem would otherwise fall through to a shell.
        if subsystem != "sftp":
            self.ctx.rec.event("subsystem-refused", subsystem=subsystem)
            return False
        return super().subsystem_requested(subsystem)

    def terminal_size_changed(self, w, h, pw, ph):
        self.ctx.rec.event("pty-resize", cols=w, rows=h)
        if self.cast:
            self.cast.resize(w, h)
        if self.up_proc:
            self.up_proc.change_terminal_size(w, h, pw, ph)

    def signal_received(self, sig):
        self.ctx.rec.event("signal", signal=sig)
        if self.up_proc:
            self.up_proc.send_signal(sig)

    async def _handler(self, process):
        ctx = self.ctx
        command = process.command
        env = dict(process.env)
        pty = process.term_type is not None
        rec = ctx.rec
        if command:
            ok, why = ctx.policy.exec(command)
            rec.event("exec", command=command, pty=pty, allowed=ok, why=why)
            if not ok:
                process.stderr.write(("sshproxy: refused: %s\n" % why).encode())
                process.exit(126)
                return
        else:
            rec.event("shell", pty=pty, term=process.term_type, size=process.term_size[:2])
            self.cast = rec.cast(process.term_type, process.term_size, env, None, ctx.record_input)
            rec.event("recording", path=self.cast.path)
        w, h = process.term_size[:2]
        up = await ctx.upstream.create_process(
            command, encoding=None, request_pty=pty, term_type=process.term_type,
            term_size=(w, h) if pty and w else None, env=env, stderr=asyncssh.PIPE)
        self.up_proc = up

        async def pump(src, dst, kind):
            while True:
                data = await src.read(65536)
                if not data:
                    break
                if self.cast and kind == "o":
                    self.cast.out(data)
                elif self.cast and kind == "i":
                    self.cast.inp(data)
                dst.write(data)
                await dst.drain()
            if kind == "i":
                up.stdin.write_eof()
            return

        async def pump_in():
            try:
                await pump(process.stdin, up.stdin, "i")
            except (asyncssh.Error, ConnectionError):
                pass

        t_in = asyncio.ensure_future(pump_in())
        t_out = asyncio.ensure_future(pump(up.stdout, process.stdout, "o"))
        t_err = asyncio.ensure_future(pump(up.stderr, process.stderr, "e"))
        await asyncio.gather(t_out, t_err)
        await up.wait(check=False)
        t_in.cancel()
        status = up.exit_status if up.exit_status is not None else 255
        rec.event("session-end", exit_status=status, command=command)
        if self.cast:
            self.cast.close()
        process.exit(status)


class Ctx:
    pass


class ProxyServer(asyncssh.SSHServer):
    def __init__(self, cfg, counter):
        self.cfg = cfg
        self.conn_id = "c%d-%d" % (int(time.time()), next(counter))

    def connection_made(self, conn):
        self.conn = conn
        peer = conn.get_extra_info("peername")
        self.ctx = Ctx()
        self.ctx.rec = Recorder(self.cfg["record_dir"], self.conn_id, "%s:%s" % peer[:2])
        self.ctx.policy = self.cfg["policy"]
        self.ctx.record_input = self.cfg["record_input"]
        self.ctx.sftp_factory = lambda chan: ProxySFTP(chan, self.ctx)
        self.ctx.upstream = None

    def connection_lost(self, exc):
        if self.ctx.upstream:
            self.ctx.upstream.close()
        self.ctx.rec.event("connection-end", error=str(exc) if exc else None)

    async def begin_auth(self, username):
        """The agent needs no credentials for the proxy (it listens only where the agent's sandbox reaches it);
        the upstream login happens HERE, with the real key, so a failing upstream = a failing login for the agent."""
        t = self.cfg["target"]
        user = t.get("user") or username
        self.ctx.rec.event("login", user=user, target="%s:%s" % (t["host"], t["port"]))
        try:
            self.ctx.upstream = await asyncssh.connect(
                t["host"], t["port"], username=user, client_keys=[t["key"]], agent_path=None, config=None,
                known_hosts=t["known_hosts"], password=None, preferred_auth="publickey",
                signature_algs=WANT_SIGS, server_host_key_algs=WANT_HOSTKEYS, **self.cfg["algs"])
        except Exception as e:  # noqa: BLE001
            self.ctx.rec.event("upstream-failed", error=str(e))
            raise asyncssh.DisconnectError(asyncssh.DISC_NO_MORE_AUTH_METHODS_AVAILABLE, "upstream refused")
        up = self.ctx.upstream
        self.ctx.rec.event("upstream-ok", kex_offered=self.cfg["algs"]["kex_algs"],
                           cipher=up.get_extra_info("send_cipher"), mac=up.get_extra_info("send_mac"))
        return False

    def session_requested(self):
        return ProxyProcess(self.ctx)

    # Port forwarding: refused and logged (policy decides later).
    def connection_requested(self, dest_host, dest_port, orig_host, orig_port):
        self.ctx.rec.event("forward-refused", kind="direct-tcpip", dest="%s:%s" % (dest_host, dest_port))
        return False

    def server_requested(self, listen_host, listen_port):
        self.ctx.rec.event("forward-refused", kind="tcpip-forward", listen="%s:%s" % (listen_host, listen_port))
        return False

    def unix_connection_requested(self, dest_path):
        self.ctx.rec.event("forward-refused", kind="direct-streamlocal", dest=dest_path)
        return False

    def unix_server_requested(self, listen_path):
        self.ctx.rec.event("forward-refused", kind="streamlocal-forward", listen=listen_path)
        return False


async def serve(listen, host_key_path, target, record_dir, record_input=False, policy=None):
    import itertools
    a, dropped = algs()
    host_key = asyncssh.read_private_key(host_key_path)
    cfg = dict(target=target, record_dir=record_dir, record_input=record_input, policy=policy or Policy(), algs=a)
    counter = itertools.count(1)
    host, port = listen
    srv = await asyncssh.create_server(
        lambda: ProxyServer(cfg, counter), host, port, server_host_keys=[host_key], encoding=None,
        agent_forwarding=False, x11_forwarding=False, line_editor=False, login_timeout=30,
        **a, signature_algs=WANT_SIGS)
    return srv, dropped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--listen", default="127.0.0.1:2222")
    ap.add_argument("--host-key", required=True)
    ap.add_argument("--target", required=True)
    ap.add_argument("--user")
    ap.add_argument("--upstream-key", required=True)
    ap.add_argument("--upstream-known-hosts", required=True, help="known_hosts line(s), pinned")
    ap.add_argument("--record-dir", required=True)
    ap.add_argument("--record-input", action="store_true")
    ap.add_argument("--deny-exec", action="append", default=[])
    a = ap.parse_args()
    lh, lp = a.listen.rsplit(":", 1)
    th, tp = a.target.rsplit(":", 1)
    target = dict(host=th, port=int(tp), user=a.user, key=asyncssh.read_private_key(a.upstream_key),
                  known_hosts=asyncssh.import_known_hosts(a.upstream_known_hosts))

    async def run():
        srv, dropped = await serve((lh, int(lp)), a.host_key, target, a.record_dir, a.record_input,
                                   Policy(deny_exec=a.deny_exec))
        print("listening", a.listen, "dropped algs:", dropped, flush=True)
        await srv.wait_closed()

    asyncio.run(run())


if __name__ == "__main__":
    main()
