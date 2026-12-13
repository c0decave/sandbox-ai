"""Test-only upstream SSH server (no OpenSSH sshd is installed in this sandbox): asyncssh server with
public-key login, real `bash` shells on a PTY, exec, SFTP + scp chrooted into a directory."""
import asyncio
import os
import pty
import sys
import fcntl
import struct
import termios

import asyncssh


def make_handler(jail):
    async def handler(process):
        env = dict(os.environ, HOME=jail, PS1="up$ ", **dict(process.env))
        if process.command:
            p = await asyncio.create_subprocess_exec(
                "bash", "-c", process.command, cwd=jail, env=env,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)

            async def feed():
                while True:
                    d = await process.stdin.read(65536)
                    if not d:
                        break
                    p.stdin.write(d)
                    await p.stdin.drain()
                p.stdin.close()

            async def copy(src, dst):
                while True:
                    d = await src.read(65536)
                    if not d:
                        break
                    dst.write(d)
                    await dst.drain()

            f = asyncio.ensure_future(feed())
            await asyncio.gather(copy(p.stdout, process.stdout), copy(p.stderr, process.stderr))
            process.exit(await p.wait())
            f.cancel()
            return
        # interactive shell on a PTY
        m, s = pty.openpty()
        w, h = process.term_size[:2]
        if w:
            fcntl.ioctl(s, termios.TIOCSWINSZ, struct.pack("HHHH", h, w, 0, 0))
        env["TERM"] = process.term_type or "dumb"
        p = await asyncio.create_subprocess_exec("bash", "--norc", "--noprofile", "-i", cwd=jail, env=env,
                                                 stdin=s, stdout=s, stderr=s, start_new_session=True)
        os.close(s)
        loop = asyncio.get_running_loop()
        q = asyncio.Queue()
        loop.add_reader(m, lambda: q.put_nowait(_read(m)))

        def _read(fd):
            try:
                return os.read(fd, 65536)
            except OSError:
                return b""

        async def to_pty():
            try:
                while True:
                    d = await process.stdin.read(65536)
                    if not d:
                        break
                    os.write(m, d)
            except asyncssh.Error:
                pass

        t = asyncio.ensure_future(to_pty())
        while True:
            d = await q.get()
            if not d:
                break
            process.stdout.write(d)
        loop.remove_reader(m)
        t.cancel()
        process.exit(await p.wait())
    return handler


class Srv(asyncssh.SSHServer):
    pass


async def main(port, host_key, authorized, jail):
    os.makedirs(jail, exist_ok=True)
    srv = await asyncssh.create_server(
        Srv, "127.0.0.1", port, server_host_keys=[host_key], authorized_client_keys=authorized,
        process_factory=make_handler(jail), sftp_factory=lambda chan: asyncssh.SFTPServer(chan, chroot=jail.encode()),
        allow_scp=True, encoding=None)
    print("upstream listening", port, flush=True)
    await srv.wait_closed()


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]))
