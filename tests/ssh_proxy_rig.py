"""The rig of the SSH proxy's end-to-end tests: a test upstream (asyncssh server), the real proxy program
(sandbox/ssh_proxy_server.py as a process, its own entry point) and the real OpenSSH clients (ssh, scp, sftp) of this machine."""
import base64
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "sandbox" / "ssh_proxy_server.py"
UPSTREAM = Path(__file__).resolve().parent / "ssh_proxy_upstream.py"


def available():
    try:
        import asyncssh  # noqa: F401
    except ImportError:
        return False
    return all(shutil.which(name) for name in ("ssh", "scp", "sftp", "ssh-keygen"))


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def keygen(path, kind="ed25519"):
    if not os.path.exists(path):
        subprocess.run(["ssh-keygen", "-q", "-t", kind, "-N", "", "-f", path], check=True)
    return path


def waits(check, seconds=20.0, what="it"):
    deadline = time.time() + seconds
    while time.time() < deadline:
        value = check()
        if value:
            return value
        time.sleep(0.05)
    raise AssertionError(f"timeout waiting for {what}")


def listening(port):
    with socket.socket() as probe:
        probe.settimeout(0.2)
        return probe.connect_ex(("127.0.0.1", port)) == 0


class Rig:
    """folder/: up (the target's files), keys, rec (the recordings), client (what the agent's side has: a config and a known_hosts -
    never a private key), ctl (the control socket)."""

    def __init__(self, legacy=False, pin=True, approvals=None, user=None):
        self.dir = Path(tempfile.mkdtemp(prefix="sp-", dir="/tmp"))
        self.procs = []
        self.legacy, self.pin, self.approvals, self.user = legacy, pin, approvals, user
        for name in ("up", "keys", "rec", "client", "ctl"):
            (self.dir / name).mkdir()
        self.up_port, self.proxy_port = free_port(), free_port()
        keys = self.dir / "keys"
        keygen(str(keys / "up_host"))
        keygen(str(keys / "real_key"))
        keygen(str(keys / "proxy_host"))
        self.host_pub = (keys / "up_host.pub").read_text().split()
        self.config = {"targets": [{"listen": self.proxy_port, "host": "127.0.0.1", "port": self.up_port, "user": user,
                                    "known_hosts": [f"127.0.0.1 {self.host_pub[0]} {self.host_pub[1]}"] if pin else []}],
                       "rec_dir": str(self.dir / "rec"), "ctl_dir": str(self.dir / "ctl"), "run": "test-run", "key": "k1",
                       "approvals_dir": str(approvals) if approvals else None, "ask_timeout": 5}
        proxy_pub = (keys / "proxy_host.pub").read_text().split()
        (self.dir / "client" / "known_hosts").write_text(f"target {proxy_pub[0]} {proxy_pub[1]}\n")
        (self.dir / "client" / "config").write_text(
            f"Host target\n  HostName 127.0.0.1\n  Port {self.proxy_port}\n  User tester\n  HostKeyAlias target\n"
            f"  UserKnownHostsFile {self.dir}/client/known_hosts\n  GlobalKnownHostsFile /dev/null\n  StrictHostKeyChecking yes\n"
            "  IdentityFile none\n  IdentitiesOnly yes\n  PreferredAuthentications none\n  ForwardAgent no\n  BatchMode yes\n"
            "  ControlMaster no\n  ControlPath none\n")

    @property
    def jail(self):
        return self.dir / "up"

    def spawn(self, argv, env=None):
        process = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                   env={**os.environ, **(env or {})})
        self.procs.append(process)
        return process

    def start(self):
        keys = self.dir / "keys"
        up = self.spawn([sys.executable, str(UPSTREAM), str(self.up_port), str(keys / "up_host"),
                         str(keys / "real_key.pub"), str(self.jail), *(["--legacy"] if self.legacy else [])])
        up.stdout.readline()
        (self.dir / "config.json").write_text(json.dumps(self.config))
        self.proxy = self.spawn([sys.executable, str(SERVER), "serve", "--config", str(self.dir / "config.json")],
                                env={"SANDBOX_AI_SSH_KEY": (keys / "real_key").read_text(),
                                     "SANDBOX_AI_SSH_HOSTKEY": (keys / "proxy_host").read_text()})
        waits(lambda: listening(self.proxy_port) or self.proxy.poll() is not None, 30, "the proxy")
        if self.proxy.poll() is not None:
            raise AssertionError("the proxy ended: " + self.proxy.stdout.read())
        return self

    def stop(self):
        for process in self.procs:
            if process.poll() is None:
                process.terminate()
        for process in self.procs:
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
        for process in self.procs:
            if process.stdout:
                process.stdout.close()
        subprocess.run(["chmod", "-R", "u+w", str(self.dir)], check=False)
        shutil.rmtree(self.dir, ignore_errors=True)

    # -- the clients --

    @property
    def cfg(self):
        return ["-F", str(self.dir / "client" / "config")]

    def run(self, program, *args, input=None, timeout=60):
        extra = self.cfg if program in ("ssh", "scp", "sftp") else []
        return subprocess.run([program, *extra, *args], capture_output=True, text=input is None or isinstance(input, str),
                              input=input, timeout=timeout, env={**os.environ, "SANDBOX_AI_TEST_REAL_SSH": "1"})

    def ssh(self, *args, **kw):
        return self.run("ssh", *args, **kw)

    # -- what was recorded --

    def events(self):
        path = self.dir / "rec" / "events.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def of(self, type_):
        return [e for e in self.events() if e["type"] == type_]

    def casts(self):
        return sorted((self.dir / "rec").glob("*.cast"))

    def cast_events(self, path):
        lines = Path(path).read_text().splitlines()
        return json.loads(lines[0]), [json.loads(line) for line in lines[1:]]

    # -- the control socket --

    def ctl(self, request, lines=1, timeout=10):
        connection = socket.socket(socket.AF_UNIX)
        connection.settimeout(timeout)
        connection.connect(str(self.dir / "ctl" / "ctl.sock"))
        connection.sendall(json.dumps(request).encode() + b"\n")
        stream = connection.makefile("rb")
        out = [json.loads(stream.readline()) for _ in range(lines)]
        connection.close()
        return out[0] if lines == 1 else out


def b64(data):
    return base64.b64encode(data).decode()
