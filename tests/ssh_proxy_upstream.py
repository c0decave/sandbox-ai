"""Test-only upstream for the SSH proxy's tests (no OpenSSH sshd is installed where they run): an asyncssh server with public-key
login, real `bash` shells on a PTY, exec with stdin/stdout streams, SFTP and scp chrooted into a folder, and port forwarding.
`--legacy` makes it a legacy target (AES-CTR with HMAC and ECDH/DH only: no curve25519, no AEAD).
  python ssh_proxy_upstream.py PORT HOST_KEY AUTHORIZED_KEYS JAIL [--legacy]"""
import asyncio
import fcntl
import os
import pty
import struct
import sys
import termios

import asyncssh


def make_handler(jail):
    async def handler(process):
        env = dict(os.environ, HOME=jail, PS1="up$ ", **dict(process.env))
        if process.command:
            child = await asyncio.create_subprocess_exec(
                "bash", "-c", process.command, cwd=jail, env=env,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)

            async def feed():
                while True:
                    data = await process.stdin.read(65536)
                    if not data:
                        break
                    child.stdin.write(data)
                    await child.stdin.drain()
                child.stdin.close()

            async def copy(source, sink):
                while True:
                    data = await source.read(65536)
                    if not data:
                        break
                    sink.write(data)
                    await sink.drain()
            feeding = asyncio.ensure_future(feed())
            await asyncio.gather(copy(child.stdout, process.stdout), copy(child.stderr, process.stderr))
            process.exit(await child.wait())
            feeding.cancel()
            return
        master, slave = pty.openpty()
        width, height = process.term_size[:2]
        if width:
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", height, width, 0, 0))
        env["TERM"] = process.term_type or "dumb"
        child = await asyncio.create_subprocess_exec("bash", "--norc", "--noprofile", "-i", cwd=jail, env=env, stdin=slave,
                                                     stdout=slave, stderr=slave, start_new_session=True)
        os.close(slave)
        loop = asyncio.get_running_loop()
        queue = asyncio.Queue()

        def read():
            try:
                queue.put_nowait(os.read(master, 65536))
            except OSError:
                queue.put_nowait(b"")
        loop.add_reader(master, read)

        async def to_pty():
            try:
                while True:
                    data = await process.stdin.read(65536)
                    if not data:
                        break
                    os.write(master, data)
            except asyncssh.Error:
                pass
        typing = asyncio.ensure_future(to_pty())
        while True:
            data = await queue.get()
            if not data:
                break
            process.stdout.write(data)
        loop.remove_reader(master)
        typing.cancel()
        process.exit(await child.wait())
    return handler


class Server(asyncssh.SSHServer):
    def connection_requested(self, dest_host, dest_port, orig_host, orig_port):
        return True

    def server_requested(self, listen_host, listen_port):
        return True


async def main(port, host_key, authorized, jail, legacy=False):
    os.makedirs(jail, exist_ok=True)
    extra = {}
    if legacy:
        extra = dict(kex_algs=["ecdh-sha2-nistp256", "diffie-hellman-group14-sha256"], encryption_algs=["aes256-ctr"],
                     mac_algs=["hmac-sha2-256"])
    server = await asyncssh.create_server(
        Server, "127.0.0.1", port, server_host_keys=[host_key], authorized_client_keys=authorized,
        process_factory=make_handler(jail), sftp_factory=lambda chan: asyncssh.SFTPServer(chan, chroot=jail.encode()),
        allow_scp=True, encoding=None, **extra)
    print("upstream listening", port, flush=True)
    await server.wait_closed()


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4], "--legacy" in sys.argv))
