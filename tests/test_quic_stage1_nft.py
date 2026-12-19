"""QUIC, stage 1 (0.2.84; standard library, every backend, without the HTTP/3 gateway's parts): UDP to port 443 that the
run does not allow is REJECTED (ICMP port unreachable), not dropped in silence, so that a program that tries HTTP/3
first (curl --http3, a browser) falls back to HTTPS over TCP at once - where the connection proxy sees it and the
approvals work. The attempt is recorded as any refused packet is (the denied sets: egress-denied.jsonl), named "quic".
Stage 2 (the gateway's parts present: firewall_rules' PROXY with "quic"): UDP/443 goes to the proxy's QUIC port
instead. Judged with tests/nft_sim.py (no kernel)."""
import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import nft_sim  # noqa: E402

SPEC = importlib.util.spec_from_file_location("sandbox_quic_stage1", ROOT / "sandbox/agent_sandbox.py")
s = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s)

PROXY = {"port": s.PROXY_PORT, "loopback": []}


def table(*options, proxy=PROXY, log=True):
    a = s.parse_args(["codex", *options])
    return nft_sim.Ruleset(s.firewall_rules(a.allow, ["192.0.2.10"], log=log, dns=s.nameservers(a),
                                            allow_all=a.egress_all_allow, tcp=s.tcp_targets(a), proxy=proxy))


def test_udp_443_is_rejected_at_once_so_the_program_falls_back_to_tcp():
    for proxy in (PROXY, None):
        rules = table(proxy=proxy)
        for address in ("198.51.100.7", "192.0.2.10", "2001:db8::5"):
            assert rules.verdict(nft_sim.Packet(address, "udp", 443), detail=True) == "reject", (proxy, address)


def test_tcp_443_and_other_udp_are_as_before():
    rules = table()
    assert rules.verdict(nft_sim.Packet("192.0.2.10", "tcp", 443)) == "accept"  # (to the proxy)
    assert rules.verdict(nft_sim.Packet("198.51.100.7", "udp", 53), detail=True) == "drop"
    assert rules.verdict(nft_sim.Packet("198.51.100.7", "udp", 4433), detail=True) == "drop"


def test_the_attempt_is_recorded_in_the_denied_set():
    rules = table()
    rules.verdict(nft_sim.Packet("198.51.100.7", "udp", 443))
    assert ("198.51.100.7", "udp", "443") in {tuple(map(str, key)) for key in rules.sets["denied4"]}


def test_udp_443_the_human_allowed_still_passes():
    assert table("--egress-all-allow").verdict(nft_sim.Packet("198.51.100.7", "udp", 443)) == "accept"
    assert table("--allow", "198.51.100.0/24").verdict(nft_sim.Packet("198.51.100.7", "udp", 443)) == "accept"


def test_stage_2_sends_udp_443_to_the_proxys_quic_port():
    rules = table(proxy={**PROXY, "quic": s.RUNTIME.QUIC_PORT})
    packet = nft_sim.Packet("198.51.100.7", "udp", 443)
    assert rules.verdict(packet) == "accept"
    assert packet.dnat and packet.dport == s.RUNTIME.QUIC_PORT and packet.original == ("198.51.100.7", 443)
    # (the proxy's own UDP is not redirected; other UDP is not either)
    assert table(proxy={**PROXY, "quic": s.RUNTIME.QUIC_PORT}).verdict(
        nft_sim.Packet("198.51.100.7", "udp", 53), detail=True) == "drop"
    own = nft_sim.Packet("198.51.100.7", "udp", 443, uid=s.PROXY_UID)
    assert rules.verdict(own, detail=True) == "reject" and not own.dnat


def test_poll_denied_names_udp_443_quic():
    assert s.RUNTIME.denied_note("udp", 443) == {"quic": True}
    assert s.RUNTIME.denied_note("tcp", 443) == {} and s.RUNTIME.denied_note("udp", 53) == {}


def test_the_gateways_own_user_has_no_network_at_all():
    """Review of 0.2.84 (H2): the HTTP/3 gateway runs as a user of its own (QUIC_UID), never the proxy's: the firewall
    drops every packet of that user - neither the proxy's exemption from the redirect nor the agent's allowances, nor
    the loopback."""
    uid = s.RUNTIME.QUIC_UID
    assert uid not in (0, s.PROXY_UID)
    rules = table(proxy={**PROXY, "quic": s.RUNTIME.QUIC_PORT})
    for packet in (nft_sim.Packet("192.0.2.10", "tcp", 443, uid=uid), nft_sim.Packet("198.51.100.7", "udp", 443, uid=uid),
                   nft_sim.Packet("127.0.0.1", "tcp", s.PROXY_PORT, uid=uid, oif="lo"),
                   nft_sim.Packet("127.0.0.1", "udp", s.RUNTIME.QUIC_PORT, uid=uid, oif="lo")):
        assert rules.verdict(packet) == "drop", packet
    assert uid in s.nested_reserved_ids()
