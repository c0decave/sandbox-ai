"""The SYN gate in the kernel (review 2026-12-10, "es soll auch kein established machen dürfen wenn es nicht freigegeben
ist"): tests/syn_gate_probe.py loads the sandbox's firewall as the launcher writes it - the connection proxy's redirect
and the gate - in a network namespace of its own and connects to allowed and to other destinations. What is not
allowed never completes a handshake with the proxy: its SYN is dropped while the human is asked ("held"), or answered
with a reset (not asked, or denied); what the human allows meanwhile goes through. Needs nft, ip and a namespace with
CAP_NET_ADMIN (an unprivileged user namespace, or sudo -n as in CI); skipped without them. The rules judged by packets
without a kernel: tests/test_agent_sandbox.py (EgressDefaultDenyTests)."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from test_tor_killswitch_live import PREFIX

ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / "tests" / "syn_gate_probe.py"
LAUNCHER = ROOT / "sandbox" / "agent_sandbox.py"
pytestmark = pytest.mark.skipif(PREFIX is None, reason="needs nft, ip and a network namespace with CAP_NET_ADMIN")

ALLOWED = {"allowed address 192.0.2.10:443", "allowed network 198.51.100.7:25", "allowed target 10.0.0.5:11434"}


@pytest.fixture(scope="module")
def report():
    done = subprocess.run([*PREFIX, sys.executable, "-I", str(PROBE), str(LAUNCHER)], capture_output=True, text=True,
                          timeout=600)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)["report"]


def test_what_is_allowed_reaches_the_proxy_and_nothing_else_does_while_the_human_is_asked(report):
    found = report["asking"]
    assert {name for name, outcome in found.items() if outcome == "proxy"} == ALLOWED, found
    assert {outcome for name, outcome in found.items() if name not in ALLOWED} == {"held"}, found


def test_without_questions_a_destination_that_is_not_allowed_is_a_closed_port(report):
    found = report["not asking"]
    assert {name for name, outcome in found.items() if outcome == "proxy"} == ALLOWED, found
    assert {outcome for name, outcome in found.items() if name not in ALLOWED} == {"refused"}, found


REFUSED_ADDRESSES = ["tcp 1.1.1.1:443", "tcp 169.254.169.254:80", "tcp 192.0.2.10:80", "tcp 192.168.1.20:22",
                     "tcp 203.0.113.9:443", "tcp [2001:db8::9]:443", "tcp [fd00:1::20]:22"]


def test_without_questions_every_refusal_is_recorded_with_the_destination_the_agent_meant(report):
    """No question and no proxy handshake: the connection proxy's log cannot hold the refusal, so the firewall records
    it (the denied sets: the connection's original destination, never the proxy's loopback port) and the supervisor's
    reader writes it to egress-denied.jsonl, which the timeline, the log views and the report read."""
    assert sorted(report["not asking recorded"]) == sorted(REFUSED_ADDRESSES), report["not asking recorded"]
    assert not [entry for entry in report["not asking recorded"] if "127.0.0.1" in entry or "::1" in entry]


def test_with_questions_the_chain_records_nothing_the_question_is_the_record(report):
    assert report["asking recorded"] == [], report["asking recorded"]


def test_what_the_human_denied_is_a_closed_port_and_the_rest_stays_held(report):
    found = report["denied"]
    assert found["internet 203.0.113.9:443"] == found["internet6 [2001:db8::9]:443"] == "refused", found
    assert found["resolver 1.1.1.1:443"] == found["lan 192.168.1.20:22"] == "held", found
    assert {name for name, outcome in found.items() if outcome == "proxy"} == ALLOWED, found


def test_what_the_human_allows_meanwhile_goes_through(report):
    assert report["allowed meanwhile"] == {"internet 203.0.113.9:443": "proxy", "resolver 1.1.1.1:443": "held"}


def test_dial_first_a_scan_of_an_allowed_address_sees_each_ports_own_state(report):
    """Review of ARTEX r2, finding 1: what an address range or an address and port let through is held until the
    proxy's own dial answered (nmap -sT saw every allowed port open before), then the destination's answer: open
    reaches the proxy, closed is ECONNREFUSED, unreachable EHOSTUNREACH, not answered stays held (filtered). An allowed
    name's HTTPS is not dialed first; an answer never opens what is not allowed."""
    before = report["dial first, nothing answered"]
    assert before["allowed address 192.0.2.10:443"] == "proxy", before
    assert {outcome for name, outcome in before.items() if name != "allowed address 192.0.2.10:443"} == {"held"}, before
    found = report["dial first"]
    assert found == {"open 198.51.100.7:25": "proxy", "closed 198.51.100.7:23": "refused",
                     "unreachable 198.51.100.8:80": "error EHOSTUNREACH", "not answered 198.51.100.7:24": "held",
                     "closed target 10.0.0.5:11434": "refused", "allowed address 192.0.2.10:443": "proxy",
                     "not allowed, answered open 203.0.113.9:443": "held"}, found


def test_dial_first_switched_off_lets_what_is_allowed_through_as_before(report):
    found = report["dial first off"]
    assert found["not allowed, answered open 203.0.113.9:443"] == "held", found
    assert {outcome for name, outcome in found.items() if name != "not allowed, answered open 203.0.113.9:443"} == \
        {"proxy"}, found
