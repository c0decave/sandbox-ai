"""The HTTP/3 gateway's own system call filter (runtime_18_quic.py: quic_filter; review of 0.2.84, M1). The gateway
parses what the agent's programs send (aioquic, pylsqpack, OpenSSL: C code): its filter must hold by itself, whatever
the proxy's own filter is (SANDBOX_AI_SYSCALL_FILTER=off switches that one off) - no io_uring (whose IORING_OP_SOCKET
makes a socket no filter of socket() sees), nothing of the container's and the sandbox's lists, no new namespace, a
call number the table does not know answered "no such call", and no socket at all but a connected AF_UNIX pair
(socketpair: it reaches nothing but what its other end is given to). A machine without a table of its calls has no
filter: there the gateway is not started (stage 1 alone), and the gateway itself refuses to run without one.

The programs are run by the BPF interpreter of tests/test_security_review_seccomp.py (judge)."""
import errno
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

import pytest

from test_security_review_seccomp import ARCHS, EVERYDAY, judge, number, refused, rt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ALLOW = rt.SECCOMP_ALLOW


@pytest.mark.parametrize("machine,arch", ARCHS)
def test_the_gateways_filter_refuses_what_the_sandboxs_and_the_containers_refuse(machine, arch):
    program = bytes.fromhex(rt.quic_filter(machine))
    audit = rt.SECCOMP_ARCH[arch]
    table = {**rt.SYSCALL_NUMBERS[arch], **rt.SYSCALL_COMMON}
    for name in ("io_uring_setup", "io_uring_enter", "io_uring_register", "bpf", "userfaultfd", "kexec_load",
                 "perf_event_open", "ptrace", "process_vm_readv", "kcmp", "keyctl", "mount", "setns", "unshare"):
        if name in table:
            assert judge(program, audit, number(arch, name)) & 0xFFFF0000 == rt.SECCOMP_ERRNO, (arch, name)
    for call in EVERYDAY[arch]:
        assert judge(program, audit, call) == ALLOW, (arch, call)


@pytest.mark.parametrize("machine,arch", ARCHS)
def test_an_unknown_call_and_a_new_namespace_are_refused(machine, arch):
    program = bytes.fromhex(rt.quic_filter(machine))
    audit = rt.SECCOMP_ARCH[arch]
    assert judge(program, audit, rt.SYSCALL_TOP + 1) == refused(errno.ENOSYS)
    assert judge(program, audit, number(arch, "clone"), 0x10000000) == refused(errno.EPERM)  # CLONE_NEWUSER
    assert judge(program, audit, number(arch, "clone"), 0x00011) == ALLOW  # (a thread, a fork)
    if "clone3" in rt.SYSCALL_NUMBERS[arch]:
        assert judge(program, audit, number(arch, "clone3")) == refused(errno.ENOSYS)


@pytest.mark.parametrize("machine,arch", ARCHS)
def test_no_socket_but_a_connected_unix_pair(machine, arch):
    program = bytes.fromhex(rt.quic_filter(machine))
    audit = rt.SECCOMP_ARCH[arch]
    for family in (socket.AF_UNIX, socket.AF_INET, socket.AF_INET6, 16, 17, 40):  # (16 netlink, 17 packet, 40 vsock)
        assert judge(program, audit, number(arch, "socket"), family) & 0xFFFF0000 == rt.SECCOMP_ERRNO, (arch, family)
    assert judge(program, audit, number(arch, "socketpair"), socket.AF_UNIX) == ALLOW
    assert judge(program, audit, number(arch, "socketpair"), socket.AF_INET) & 0xFFFF0000 == rt.SECCOMP_ERRNO


def test_no_filter_no_stage_2(tmp_path, monkeypatch):
    """A machine without a table of its calls: quic_filter is "" - the proxy does not listen for QUIC (stage 1)."""
    logged = []
    server = type("Server", (), {"log": lambda self, record: logged.append(record)})()
    monkeypatch.setattr(rt, "quic_ready", lambda extras: True)
    monkeypatch.setattr(rt, "quic_filter", lambda machine=None: "")
    assert rt.quic_serve(server, {"quic": {"port": 0}}, tmp_path) is None
    assert logged and "system call filter" in logged[0]["error"] and not hasattr(server, "quic")


def test_the_gateway_refuses_to_run_without_its_filter(tmp_path):
    mine, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    gateway = rt.quic_module()
    process = subprocess.Popen([sys.executable, "-I", "-S", str(ROOT / "sandbox/quic_gateway.py"), str(theirs.fileno()),
                                str(tmp_path)], pass_fds=(theirs.fileno(),), stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    theirs.close()
    try:
        mine.send(gateway.pack("s", {"key": "", "filter": ""}))
        mine.settimeout(20)
        answer = gateway.receive(mine)
        assert answer is not None and answer[0] == "!" and "filter" in answer[1]["error"], answer
        assert process.wait(20) != 0
    finally:
        mine.close()
        if process.poll() is None:
            process.kill()
        process.wait(5)
        process.stderr.close()
