"""The name before the question (the user's approvals history, 2026-12-21/24): with the sandbox's own DNS the SYN gate
held every connection to an address nobody allowed before it sent a byte, so it was asked "address only" - a name
below an allowed domain or a released name could not cover it, and an address the human then opened was asked about
again for the name its connection sent (two questions for one connection).

Now a connection to HTTPS or HTTP (PEEK_PORTS) reaches the connection proxy, which reads the name the program sends
(TLS server name, Host) before anything is asked: a released name or one below an allowed domain passes by name
(tests/test_domain_allow_wins.py), any other is asked once with its name. Only a connection that sends no name is asked
"address only". A destination the human denied is still reset at its SYN; with address_by_name ask nothing changes."""
import importlib.util
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nft_sim  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("launcher_peek_before_asking", ROOT / "sandbox/agent_sandbox.py")
s = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s)
rt = s.RUNTIME
PROXY = {"port": 3128, "loopback": []}
NOWHERE = "203.0.113.7"   # nobody allowed it


def syn(table, address, port):
    loopback = "127.0.0.1" if ":" not in address else "::1"
    return table.verdict(nft_sim.Packet(loopback, "tcp", 3128, dnat=True, original=(address, port)), detail=True)


def test_the_gate_lets_https_and_http_reach_the_proxy_to_read_their_name():
    gate = s.syn_gate(s.parse_args(["claude"]), "connections.jsonl")
    assert gate.get("peek") == {"agent": True}
    table = nft_sim.Ruleset(s.firewall_rules([], [], proxy=PROXY, gate=gate))
    for address in (NOWHERE, "2001:db8::7"):
        assert syn(table, address, 443) == "accept" and syn(table, address, 80) == "accept"
        assert syn(table, address, 8443) == "drop"  # (another port: held at its SYN and asked, as before)
    # What the human denied is reset at its SYN, before the proxy reads anything.
    denied = nft_sim.Ruleset(s.firewall_rules([], [], proxy=PROXY, gate=gate) + "\n" + rt.gate_rules(
        {"https": [], "nets": [], "tcp": []}, [], [(NOWHERE, 443)]))
    assert syn(denied, NOWHERE, 443) == "reject"


def test_address_by_name_ask_keeps_the_gate_as_it_was():
    gate = s.syn_gate(s.parse_args(["claude", "--address-by-name", "ask"]), "connections.jsonl")
    assert not gate.get("peek")
    table = nft_sim.Ruleset(s.firewall_rules([], [], proxy=PROXY, gate=gate))
    assert syn(table, NOWHERE, 443) == "drop"


def test_an_address_opened_by_name_that_waits_for_dial_first_is_not_asked_address_only(tmp_path):
    """Its next connection waits in the chain "probe" while the proxy dials (the address is open by name, as a TCP
    pair): the socket is in SYN_SENT a moment, and the SYN gate's watch asked "address only" about it - four
    questions in the live check of 2026-12-24 although every connection passed by its name."""
    import test_syn_gate as tg
    network = rt.RuntimeNetwork(tg.START, tmp_path / "allow.json", lambda script: None)
    network.gated = True
    network.allow_by_proof(NOWHERE, 443, "cdn.example.com")
    who, broker = tg.Who([(NOWHERE, 443, "SYN_SENT"), ("198.51.100.9", 443, "SYN_SENT")]), tg.Broker()
    rt.SynWatch(network, broker, who, clock=lambda: 100.0).look()
    assert [q[1]["destination"] for q in broker.questions] == ["198.51.100.9:443"]
