"""The note "NAME is released for HTTPS (port 443) only: this port asks" of a connection question is about a name the
run released and its public address. The sandbox's /etc/hosts also maps the sandbox's own names (the pod's
hostname agent-..., localhost) to 127.0.0.1 or its own address: a question about 127.0.0.1:15001 said "agent-claude-...
is released for HTTPS only" (review D 2026-12-20, D9). A loopback or other non-public address, and a name of the
sandbox's own (no dot: the pod's hostname), never get the note."""
import importlib.util
import os
from pathlib import Path
import socket

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_runtime_https_only", ROOT / "sandbox/runtime.py")
rt = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rt)

POD = "agent-claude-1a2b3c4d"


@pytest.fixture
def broker(tmp_path):
    hosts = tmp_path / "hosts"
    hosts.write_text(f"127.0.0.1 localhost {POD}\n::1 localhost ip6-localhost\n10.88.0.7 {POD}.dns.podman box\n"
                     f"93.184.216.34 cdn.example.net\n10.20.30.40 intranet.example.org\n"
                     f"127.0.0.1 {socket.gethostname()}\n")
    network = rt.RuntimeNetwork({}, tmp_path / "allow.json", lambda script: None)
    (tmp_path / "approvals").mkdir()
    return rt.ApprovalBroker(tmp_path / "approvals", network, timeout=1, poll=0.02, hosts_file=hosts)


@pytest.mark.parametrize("address, port", [("127.0.0.1", 15001), ("127.0.0.1", 22), ("::1", 8080),
                                           ("10.88.0.7", 8080), ("10.20.30.40", 22)])
def test_no_note_for_the_sandbox_own_names_or_a_non_public_address(broker, address, port):
    assert broker.https_only({"address": address, "port": port, "protocol": "tcp"}) is None


def test_a_released_public_name_still_gets_its_note(broker):
    assert broker.https_only({"address": "93.184.216.34", "port": 80, "protocol": "tcp"}) == "cdn.example.net"
    assert broker.https_only({"address": "93.184.216.34", "port": 443, "protocol": "quic"}) == "cdn.example.net"
    assert broker.https_only({"address": "93.184.216.34", "port": 443, "protocol": "tls"}) is None
