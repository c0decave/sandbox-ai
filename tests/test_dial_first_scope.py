"""Where dial first holds a SYN, and where it must not (CI 13 of 0.2.84, after review r2 finding 1).

- A run behind Tor: the proxy's dial goes on to tor's TransPort like every connection of the proxy, which completes the
  handshake itself - every port would be "open", and each first SYN held a second for nothing. No probe chain there,
  no dial: the proxy reaches nothing outside the tunnel either way.
- --llm's server by address (or a name pinned on its port): the model's connection is the run's own, never a scan
  target; it passes at once, and no dial of the proxy (nor a refused connection) ever holds or resets it.
- A VPN (WireGuard, tailscale): dial first stays - the proxy's dial takes the tunnel as its connections do.
The firewall by nft_sim, the proxy's SynProbe and the supervisor's ProbeResults, and whole starts through main()."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nft_sim  # noqa: E402
import test_feature_matrix as F  # noqa: E402
from test_dial_first import Server, probe  # noqa: E402
from test_feature_matrix_display_policy_llm import llm_endpoint  # noqa: E402
from test_feature_matrix_vpn_presets import tor_vpn  # noqa: E402

s = F.s
rt = s.RUNTIME
LLM = [{"name": "gpu", "scheme": "http", "host": "10.0.0.5", "port": 11434, "addresses": ["10.0.0.5"]},
       {"name": "name", "scheme": "https", "host": "llm.example.org", "port": 8443, "addresses": ["203.0.113.244"]},
       {"name": "here", "scheme": "http", "host": "127.0.0.1", "port": 8000, "addresses": ["127.0.0.1"]}]


def verdict(text, address, port):
    return nft_sim.Ruleset(text).verdict(nft_sim.Packet(address, "tcp", port), detail=True)


def test_the_llm_servers_addresses_and_ports_are_named():
    assert rt.dial_first_named(LLM) == [("10.0.0.5", 11434), ("203.0.113.244", 8443)]  # (not the loopback's)
    assert rt.dial_first_named(None) == [] and rt.dial_first_named([{"addresses": ["x"], "port": 1}]) == []


def test_a_named_pair_passes_at_once_and_an_other_pair_waits_for_its_dial():
    text = s.firewall_rules([], [], tcp=[("10.0.0.5", 11434), ("192.0.2.7", 5432)], log=True,
                            proxy={"port": s.PROXY_PORT, "loopback": []}, gate={"ask": True},
                            named=[("10.0.0.5", 11434)])
    assert verdict(text, "10.0.0.5", 11434) == "accept"  # (no dial answered)
    assert verdict(text, "192.0.2.7", 5432) == "drop"     # (held until the proxy dialed it)
    # An answer for the named one never closes it (the proxy and the supervisor drop such answers - see below).
    assert verdict(text + rt.probe_script([("192.0.2.7", 5432, "open")]), "192.0.2.7", 5432) == "accept"


def test_without_dial_first_there_is_no_probe_chain_and_what_is_allowed_passes():
    text = s.firewall_rules(["198.51.100.0/24"], [], tcp=[("192.0.2.7", 5432)], log=True,
                            proxy={"port": s.PROXY_PORT, "loopback": []}, gate={"ask": True, "dial_first": False})
    assert "chain probe" not in text and "jump probe" not in text and "probe_open" not in text
    assert verdict(text, "192.0.2.7", 5432) == "accept" and verdict(text, "198.51.100.9", 1) == "accept"
    assert verdict(text, "203.0.113.1", 443) == "drop"  # (the SYN gate stays: nobody allowed it)
    rules, _ = rt.gate_parts({"nets": ["198.51.100.0/24"], "tcp": [["192.0.2.7", 5432]]}, probe=False)
    assert not any("jump probe" in rule for rule in rules)
    network = rt.RuntimeNetwork({"nets": [], "https": [], "tcp": [], "loopback": []}, None)
    assert network.dial_first is True  # (the default: config.json without "dial_first")


def test_the_proxy_never_dials_or_corrects_a_named_destination_and_the_supervisor_drops_its_answers():
    server = Server({"nets": [], "tcp": [["10.0.0.5", 11434]]})
    server.config = {"llm": LLM}
    found, reports = probe(server)
    assert ("10.0.0.5", 11434) in found.named
    found.correct("10.0.0.5", 11434)
    assert reports == [] and ("10.0.0.5", 11434) not in found.known
    applied = []
    results = rt.ProbeResults(None, apply=applied.append, named=[("10.0.0.5", 11434)])
    assert results.put({"address": "10.0.0.5", "port": 11434, "state": "closed"}) is False
    assert results.put({"address": "192.0.2.7", "port": 5432, "state": "closed"}) is True


@pytest.fixture
def m(tmp_path, monkeypatch, capsys):
    return F.make_matrix("claude", "podman", tmp_path, monkeypatch, capsys)


def test_e2e_the_llm_server_passes_at_once_and_an_allow_tcp_pair_waits(m):
    llm_endpoint(m)
    run = m.run("--llm", "gpu", "--no-provider-defaults", "--allow-tcp", "192.0.2.7:5432")
    assert verdict(run.firewall, "10.0.0.5", 11434) == "accept"
    assert verdict(run.firewall, "192.0.2.7", 5432) == "drop"
    assert run.proxy["dial_first"] is True and run.config["dial_first"] is True


def test_e2e_a_run_behind_tor_has_no_dial_first(m):
    rt_vpn, tunnel, inside = tor_vpn(m)
    m.fake_vpn(tunnel=tunnel, inside=inside)
    run = m.run("--vpn", "anon", "--dns", "--allow", "198.51.100.0/24")
    assert "chain probe" not in run.firewall and "jump probe" not in run.firewall
    assert "dial_first" not in run.proxy and run.config["dial_first"] is False
    assert verdict(run.firewall, "198.51.100.9", 22) == "accept"  # (on to tor's TransPort, as every connection)
