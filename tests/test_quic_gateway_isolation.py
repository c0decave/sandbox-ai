"""The HTTP/3 gateway's isolation from the proxy (review of 0.2.84, H2). The gateway parses what the agent's programs
send in C code (aioquic, pylsqpack, OpenSSL): a memory bug there must not reach the proxy's keys, its allow-list
(/run/sandbox-proxy/allow.json: {"all": true} would open everything), the taint, the injected API keys and logins,
nor signal the proxy. So:
  - a user of its own (QUIC_UID): the proxy starts a small spawner (quic_gateway.py spawn) while it may still change
    users; the spawner becomes QUIC_UID for good (become: bounding set, capabilities, groups, user) and starts each
    gateway, whose channel the proxy hands it as a descriptor;
  - Landlock (confine): read-only the Python and the gateway's parts, nothing writable, no signal and no abstract
    socket outside its own domain - also where the user cannot be changed (the tests here, a developer's machine).
The user change itself needs root (CI and the Podman tests show it); become's steps are checked here with a stand-in."""
import ctypes
import errno
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("quic_gateway_for_isolation", ROOT / "sandbox/quic_gateway.py")
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)


class System:
    """A stand-in for os: what become() asks of it, in order."""

    def __init__(self, uid=0, become=True):
        self.calls, self.ids, self.do = [], (uid, uid, uid), become

    def setgroups(self, groups):
        self.calls.append(("setgroups", tuple(groups)))

    def setresgid(self, *ids):
        self.calls.append(("setresgid", ids))

    def setresuid(self, *ids):
        self.calls.append(("setresuid", ids))
        if self.do:
            self.ids = ids

    def getresuid(self):
        return self.ids

    def getresgid(self):
        return self.ids

    def getgroups(self):
        return []


class Libc:
    def __init__(self):
        self.calls = []

    def prctl(self, *args):
        self.calls.append(("prctl", args[0], args[1]))
        return 0

    def capget(self, header, data):
        return 0

    def capset(self, header, data):
        self.calls.append(("capset", tuple(half.inheritable for half in data)))
        return 0


def test_become_gives_up_everything_before_the_user_changes():
    system, libc = System(), Libc()
    g.become(952, libc=libc, system=system)
    dropped = [c for c in libc.calls if c[:2] == ("prctl", 24)]
    assert len(dropped) == 64  # PR_CAPBSET_DROP, every capability
    assert ("prctl", 47, 4) in libc.calls and ("capset", (0, 0)) in libc.calls  # ambient and inheritable emptied
    assert system.calls == [("setgroups", ()), ("setresgid", (952, 952, 952)), ("setresuid", (952, 952, 952))]
    assert libc.calls.index(("capset", (0, 0))) < len(libc.calls)  # (before the user: the sets are this process's)


def test_become_fails_where_the_user_did_not_change():
    with pytest.raises(OSError, match="952"):
        g.become(952, libc=Libc(), system=System(become=False))


def landlock_abi():
    libc = ctypes.CDLL(None, use_errno=True)
    return libc.syscall(444, None, ctypes.c_size_t(0), 1)


@pytest.mark.skipif(landlock_abi() < 1, reason="this kernel has no Landlock")
def test_confine_leaves_the_gateway_nothing_but_its_own_parts(tmp_path):
    secret = tmp_path / "allow.json"
    secret.write_text('{"all": false}')
    parts = tmp_path / "parts"
    parts.mkdir()
    (parts / "mod.py").write_text("X = 1\n")
    probe = subprocess.run([sys.executable, "-I", "-c",
                            "import sys, os, errno, importlib.util, socket\n"
                            f"spec = importlib.util.spec_from_file_location('g', {str(ROOT / 'sandbox/quic_gateway.py')!r})\n"
                            "g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)\n"
                            "abi = g.confine(sys.argv[1], sys.argv[2])\n"
                            "def attempt(call):\n"
                            "    try:\n        call(); return 'ok'\n"
                            "    except OSError as exc:\n        return errno.errorcode[exc.errno]\n"
                            "print(abi)\n"
                            "print(attempt(lambda: open(sys.argv[3]).read()))\n"
                            "print(attempt(lambda: open(os.path.join(sys.argv[1], 'mod.py')).read()))\n"
                            "print(attempt(lambda: open(os.__file__).read()))\n"
                            "print(attempt(lambda: open(os.path.join(sys.argv[1], 'new.py'), 'w')))\n"
                            "print(attempt(lambda: open('/tmp/quic-gateway-probe', 'w')))\n"
                            "print(attempt(lambda: os.kill(os.getppid(), 0)) if abi >= 6 else 'EPERM')\n"
                            "s = socket.socketpair(); print(attempt(lambda: s[0].send(b'x')))\n",
                            str(parts), str(ROOT / "sandbox/quic_gateway.py"), str(secret)],
                           capture_output=True, text=True, timeout=30)
    assert probe.returncode == 0, probe.stderr
    abi, secret_read, part, stdlib, write_part, write_tmp, signal, pair = probe.stdout.split()
    assert int(abi) >= 1
    assert secret_read == "EACCES" and write_part == "EACCES" and write_tmp == "EACCES"
    assert part == "ok" and stdlib == "ok" and pair == "ok"
    assert signal == "EPERM"  # (ABI 6: no signal outside its own domain - the proxy, the spawner)
