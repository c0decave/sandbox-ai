"""SSH to an address nobody opened is refused at once, without a question, while SSH is blocked (the privacy check of
pushes): an answer opens a destination without SSH (RuntimeNetwork.change(ssh=False), merged_allow's no_ssh), so
every "allow" of such a question was refused afterwards anyway - github.com's addresses were asked about in every
session (review D 2026-12-20, D4). The refusal says how SSH is allowed: --allow-tcp IP:PORT at the start, or
`sandbox-ai net allow RUN --allow-tcp IP:PORT` (--keep: for the next starts too). Where SSH is not blocked the
question stays, and a destination allowed for SSH passes as before."""
import os
from pathlib import Path
import socket
import sys
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_proxy as tp  # noqa: E402
from test_proxy import pki, stop_what_tests_left  # noqa: E402,F401  (fixtures)

rt = tp.rt
GITHUB_OTHER = "20.208.89.80"  # an address of github.com the start did not pin (public_git holds 140.82.121.3)


def proxy(tmp_path, pki, ssh, asked, allow=None, reached=None):
    log = tmp_path / "connections.jsonl"
    fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)

    def connect(target, timeout=30):
        reached.append(target) if reached is not None else None
        raise OSError("no server in this test")
    server = rt.ProxyServer({"body_limit": 65536, "allow": allow or {}, "ssh": ssh}, fd, run_dir=pki["run"],
                            destination=lambda sock: (GITHUB_OTHER, 22), upstream=pki["upstream"],
                            asker=lambda kind, details: asked.append((kind, details)) or {"decision": "allow",
                                                                                           "scope": "run"},
                            connect=connect)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    server.serve([listener])
    tp.LEFT["proxies"].append((server, [listener]))
    tp.LEFT["fds"].append(fd)
    return listener.getsockname()[1], log


def ssh_client(port):
    with socket.create_connection(("127.0.0.1", port)) as client:
        client.sendall(b"SSH-2.0-OpenSSH_9.9\r\n")
        client.settimeout(5)
        try:
            return client.recv(10)
        except (ConnectionResetError, socket.timeout):
            return b""


def denied(log, wait=3.0):
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        records = [r for r in tp.complete_records(log.read_text()) if r.get("event") == "denied"]
        if records:
            return records[0]
        time.sleep(0.05)
    raise AssertionError("no refusal recorded")


BLOCKED = {"block": True, "allowed": [], "allowed_tcp": [], "public_git": ["140.82.121.3"],
           "public_names": ["github.com"]}


def test_ssh_to_an_address_nobody_opened_is_refused_without_a_question(tmp_path, pki):
    asked = []
    port, log = proxy(tmp_path, pki, BLOCKED, asked)
    assert ssh_client(port) == b""
    record = denied(log)
    assert asked == []  # (no question whose "allow" could never open SSH)
    assert record["protocol"] == "ssh" and "approval" not in record
    reason = record["reason"]
    assert "a push over SSH would bypass the privacy check" in reason
    assert f"--allow-tcp {GITHUB_OTHER}:22" in reason and "sandbox-ai net allow" in reason and "--keep" in reason


def test_ssh_to_a_public_git_host_is_refused_without_a_question_and_without_a_way_to_allow_it(tmp_path, pki):
    asked = []
    port, log = proxy(tmp_path, pki, {**BLOCKED, "public_git": [GITHUB_OTHER]}, asked)
    assert ssh_client(port) == b""
    record = denied(log)
    assert asked == [] and "public Git host" in record["reason"] and "--allow-tcp" not in record["reason"]


def test_without_the_ssh_block_the_question_is_asked_as_before(tmp_path, pki):
    asked, reached = [], []
    port, log = proxy(tmp_path, pki, {"block": False}, asked, reached=reached)
    ssh_client(port)
    deadline = time.monotonic() + 3
    while not asked and time.monotonic() < deadline:
        time.sleep(0.05)
    assert [kind for kind, _ in asked] == ["connect"] and asked[0][1]["protocol"] == "ssh"


def test_a_destination_allowed_for_ssh_is_neither_asked_nor_refused(tmp_path, pki):
    asked, reached = [], []
    port, log = proxy(tmp_path, pki, {**BLOCKED, "allowed_tcp": [[GITHUB_OTHER, 22]]}, asked,
                      allow={"tcp": [[GITHUB_OTHER, 22]]}, reached=reached)
    ssh_client(port)
    deadline = time.monotonic() + 3
    while not reached and time.monotonic() < deadline:
        time.sleep(0.05)
    assert asked == [] and reached == [(GITHUB_OTHER, 22)]
