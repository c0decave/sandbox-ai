"""The UDP relay in the kernel (--allow-udp, 0.2.84: "wenn artex z.b. snmp sprechen will"): tests/udp_relay_probe.py
loads the sandbox's firewall as the launcher writes it for --allow-udp 192.0.2.10:161 in a network namespace of its
own, runs the connection proxy's UDP relay as the proxy's user and a UDP echo server on the target behind a veth pair,
and sends datagrams as the agent's user. The agent's datagram to the pair is redirected to the relay, which sends it on
from its own socket and records it; its answer comes back from the pair's address; every other UDP datagram -
another port, another host, the proxy's own to a port that is no pair - is refused; the kill switch refuses the pair
too. Needs nft, ip, veth and a namespace with CAP_NET_ADMIN and a second user (sudo -n as in CI); skipped without
them. The rules judged by packets without a kernel: tests/test_udp_relay.py."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from test_tor_killswitch_live import PREFIX

ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / "tests" / "udp_relay_probe.py"
LAUNCHER = ROOT / "sandbox" / "agent_sandbox.py"
pytestmark = pytest.mark.skipif(PREFIX is None, reason="needs nft, ip and a network namespace with CAP_NET_ADMIN")


@pytest.fixture(scope="module")
def report():
    done = subprocess.run([*PREFIX, sys.executable, "-I", str(PROBE), str(LAUNCHER)], capture_output=True, text=True,
                          timeout=300)
    if done.returncode == 5:
        pytest.skip(f"the namespace cannot run the probe: {done.stderr.strip()[-300:]}")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)["report"]


def test_the_agents_datagram_to_the_pair_goes_through_the_relay_and_its_answer_comes_back(report):
    relayed = report["relayed"]
    assert isinstance(relayed, dict), relayed
    assert relayed["answer"] == "echo:ping" and relayed["from"] == ["192.0.2.10", 161], relayed
    seen = report["seen by the target"]
    assert [entry[3] for entry in seen] == [b"ping".hex()], seen
    assert seen[0][2] != str(relayed["source"])  # (the relay's own socket sent it, not the agent's)


def test_the_relay_records_the_flow_with_its_datagrams(report):
    records = report["records"]
    assert records and records[0]["destination"] == "192.0.2.10:161" and records[0]["protocol"] == "snmp", records
    assert [chunk["dir"] for chunk in records[0]["chunks"]] == ["out", "in"], records


def test_nothing_else_of_udp_leaves(report):
    assert report["other port"] == "refused", report["other port"]
    assert report["other host"] == "refused", report["other host"]
    assert report["proxy other port"] == "refused", report["proxy other port"]
    assert report["seen on the other port"] == [], report["seen on the other port"]


def test_the_kill_switch_refuses_the_pair_too(report):
    assert report["cut"] in ("refused", "no answer"), report["cut"]
