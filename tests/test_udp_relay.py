"""UDP targets of a run (--allow-udp, sandbox-ai net allow --allow-udp): only through the connection proxy's UDP relay,
which records every datagram (runtime_17_udp_relay.py). The firewall judged with tests/nft_sim.py (the agent's
datagrams to an allowed pair are redirected to the relay's loopback port of that pair, nothing else of UDP leaves, the
relay's own datagrams reach the pair and nothing else, the kill switch and a stricter mode hold), the start's options
(ranges, refusals: Tor, --no-proxy, Bubblewrap, --offline, the strict modes), the run-time changes (RuntimeNetwork),
and the relay itself with real UDP sockets on loopback: a round trip through it, its records (the Connections log),
the kill switch, a revoke, the capture limit, the protocol labels. The kernel's own redirect: tests/test_udp_relay_live.py."""
import argparse
import base64
import importlib.util
import json
from pathlib import Path
import socket
import sys
import threading
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nft_sim  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("agent_sandbox_udp", ROOT / "sandbox/agent_sandbox.py")
s = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s)
rt = s.RUNTIME

TARGET = "192.0.2.10"
TARGET6 = "2001:db8::5"
ARTEX_UID = 1000


def firewall(*options, cut=None, runtime=None, network=None, quic=False):
    """The ruleset of the start `codex OPTIONS` as the launcher writes it (with the proxy and the SYN gate), the
    kill switch CUT and the run-time NETWORK's last change applied as the supervisor applies them."""
    a = s.parse_args(["codex", *options])
    text = s.firewall_rules(a.allow, [], log=True, dns=s.nameservers(a), tcp=s.tcp_targets(a), udp=s.udp_targets(a),
                            proxy={"port": s.PROXY_PORT, "loopback": [], **({"quic": rt.QUIC_PORT} if quic else {})},
                            gate={"ask": True},
                            loopback_only=[(ARTEX_UID, (8788,))])
    if network is not None:
        text += "".join(network.applied)
    if cut is not None:
        text += rt.cut_rules(cut)
    return nft_sim.Ruleset(text)


def fate(ruleset, dst, port, proto="udp", uid=0):
    """"relay:PORT" (redirected to the UDP relay's loopback port), "out", "lo", or the drop/reject."""
    packet = nft_sim.Packet(dst, proto, port, uid=uid)
    verdict = ruleset.verdict(packet, detail=True)
    if verdict != "accept":
        return verdict
    if packet.dnat and packet.proto == "udp":
        return f"relay:{packet.dport}"
    if packet.dnat:
        return "proxy"
    return "lo" if packet.oif == "lo" else "out"


# --- the options ---------------------------------------------------------------------------------------------------

def test_allow_udp_takes_pairs_ipv6_and_short_ranges_each_pair_once():
    a = s.parse_args(["codex", "--allow-udp", f"{TARGET}:161,[{TARGET6}]:53", "-u", "198.51.100.1:5060-5062",
                      "--allow-udp", f"{TARGET}:161"])
    assert s.udp_targets(a) == [(TARGET, 161), (TARGET6, 53), ("198.51.100.1", 5060), ("198.51.100.1", 5061),
                                ("198.51.100.1", 5062)]


@pytest.mark.parametrize("value, said", [
    ("192.0.2.10", "IP:PORT"), ("192.0.2.10:0", "out of range"), ("192.0.2.10:70000", "out of range"),
    ("192.0.2.10:200-100", "out of range"), ("192.0.2.10:1000-1064", "at most 64"), ("127.0.0.1:53", "loopback"),
    ("224.0.0.251:5353", "multicast"), ("255.255.255.255:67", "broadcast"), ("example.org:53", "IP:PORT"),
    ("[fe80::1%eth0]:53", "IP:PORT")])
def test_allow_udp_refuses_what_is_no_target(value, said):
    with pytest.raises(ValueError) as found:
        s.udp_targets(s.parse_args(["codex", "--allow-udp", value]))
    assert said in str(found.value)


def test_more_pairs_than_the_relay_serves_are_refused():
    values = [f"10.0.{n // 64}.{n % 64 + 1}:161-162" for n in range(rt.UDP_RELAY_PAIRS // 2 + 1)]
    with pytest.raises(ValueError, match=f"at most {rt.UDP_RELAY_PAIRS}"):
        s.udp_targets(s.parse_args(["codex", *[t for v in values for t in ("--allow-udp", v)]]))


def test_allow_udp_needs_the_proxy_and_the_network():
    with pytest.raises(ValueError, match="UDP relay"):
        s.check_udp_targets(s.parse_args(["codex", "--allow-udp", f"{TARGET}:161", "--no-proxy"]))
    with pytest.raises(ValueError, match="offline"):
        s.validate(s.parse_args(["codex", "--allow-udp", f"{TARGET}:161", "--offline"]))
    a = s.parse_args(["codex", "--allow-udp", f"{TARGET}:161"])
    a.backend = "bwrap"
    with pytest.raises(ValueError, match="Bubblewrap"):
        s.check_udp_targets(a)
    assert s.check_udp_targets(s.parse_args(["codex", "--allow-udp", f"{TARGET}:161"])) == [(TARGET, 161)]


def test_tor_carries_no_udp_and_says_so():
    vpn = s.load_vpn_module()
    a = s.parse_args(["codex", "--allow-udp", f"{TARGET}:161"])
    with pytest.raises(ValueError, match="Tor carries no UDP"):
        vpn.validate_tor(a, {"type": "tor", "tor": {}}, "--vpn", s)


def test_the_strict_modes_refuse_udp_as_they_refuse_tcp():
    a = s.parse_args(["codex", "--allow-udp", "192.0.2.1:161"])
    for name in s.MODES.STRICT:
        assert ("--allow-udp 192.0.2.1:161", "it opens UDP ports") in s.MODES.widening(s, a, name), name
    assert not [given for given, _ in s.MODES.widening(s, a, "medium") if "udp" in given]
    assert "--allow-udp" in s.MODES.WEAKENING_OPTIONS
    assert ("udp", "--allow-udp") in rt.NET_OPTIONS
    assert rt.mode_refusal({"refuses": ["--allow-udp"]}, {"op": "allow", "udp": [[TARGET, 161]]}) is not None


# --- the firewall --------------------------------------------------------------------------------------------------

def test_an_allowed_pair_goes_to_the_relay_and_nothing_else_of_udp_leaves():
    rules = firewall("--allow-udp", f"{TARGET}:161,[{TARGET6}]:53")
    assert fate(rules, TARGET, 161) == f"relay:{rt.UDP_RELAY_FIRST}"
    assert fate(rules, TARGET6, 53) == f"relay:{rt.UDP_RELAY_FIRST + 1}"
    assert fate(rules, TARGET, 161, uid=ARTEX_UID) == f"relay:{rt.UDP_RELAY_FIRST}"  # ARTEX's too
    for dst, port in ((TARGET, 162), (TARGET, 53), ("192.0.2.11", 161), ("1.1.1.1", 53), (TARGET6, 161)):
        assert fate(rules, dst, port) == "drop", (dst, port)
        assert fate(rules, dst, port, uid=ARTEX_UID) == "drop", (dst, port)
    # The TCP of the same pair is not opened by it (the SYN is held for a question).
    assert fate(rules, TARGET, 161, proto="tcp") == "drop"


def test_the_relays_own_datagrams_reach_the_pairs_and_nothing_else():
    rules = firewall("--allow-udp", f"{TARGET}:161,[{TARGET6}]:53")
    assert fate(rules, TARGET, 161, uid=s.PROXY_UID) == "out"
    assert fate(rules, TARGET6, 53, uid=s.PROXY_UID) == "out"
    assert fate(rules, TARGET, 162, uid=s.PROXY_UID) == "drop"
    assert fate(rules, "192.0.2.11", 161, uid=s.PROXY_UID) == "drop"


@pytest.mark.parametrize("uid", [0, ARTEX_UID])
def test_nobody_but_the_relay_answers_from_its_loopback_ports(uid):
    # (review L1: a socket the agent bound to a relay port first got ARTEX's redirected datagrams and answered as
    # the target; the relay binds its ports first - UdpRelay.reserve - and the firewall drops any other answer)
    rules = firewall("--allow-udp", f"{TARGET}:161")
    for dst in ("127.0.0.1", "::1"):
        for sport in (rt.UDP_RELAY_FIRST, rt.UDP_RELAY_FIRST + rt.UDP_RELAY_PAIRS - 1):
            packet = nft_sim.Packet(dst, "udp", 40000, sport=sport, oif="lo", uid=uid)
            assert rules.verdict(packet) == "drop", (dst, sport)
            relay = nft_sim.Packet(dst, "udp", 40000, sport=sport, oif="lo", uid=s.PROXY_UID)
            assert rules.verdict(relay) == "accept"
    if uid == ARTEX_UID:
        return  # (ARTEX reaches only its own loopback ports anyway)
    # The agent's own loopback UDP elsewhere is untouched (its DNS stub, a local server).
    assert rules.verdict(nft_sim.Packet("127.0.0.1", "udp", 53, sport=40000, oif="lo", uid=uid)) == "accept"
    assert rules.verdict(nft_sim.Packet("127.0.0.1", "udp", 40000, sport=rt.UDP_RELAY_FIRST - 1, oif="lo",
                                        uid=uid)) == "accept"


def test_without_udp_targets_no_udp_is_redirected_and_the_chain_is_empty():
    rules = firewall()
    assert rules.chains[rt.UDP_RELAY_CHAIN] == []
    assert fate(rules, TARGET, 161) == "drop"
    assert fate(rules, TARGET, 161, uid=s.PROXY_UID) == "drop"


def test_an_allowed_network_still_passes_udp_directly_unrecorded():
    """--allow-net opens every port and protocol of a network at the firewall (the documented choice: the relay needs
    a loopback port of its own per pair); a pair inside it goes through the relay all the same."""
    rules = firewall("--allow-net", "198.51.100.0/24", "--allow-udp", "198.51.100.7:161")
    assert fate(rules, "198.51.100.7", 161) == f"relay:{rt.UDP_RELAY_FIRST}"
    assert fate(rules, "198.51.100.8", 161) == "out"


@pytest.mark.parametrize("mode", ["all", "api", "remote"])
def test_the_kill_switch_drops_a_pair_on_the_internet_both_ways(mode):
    cut = {"mode": mode, "host_ports": [], "api": {"https": [], "tcp": [], "loopback": [], "names": []}}
    rules = firewall("--allow-udp", f"{TARGET}:161", cut=cut)
    assert fate(rules, TARGET, 161) == "reject"
    assert fate(rules, TARGET, 161, uid=s.PROXY_UID) == "reject"
    assert not rt.cut_allows(cut, TARGET, 161, "udp")


def test_the_remote_cut_keeps_a_pair_in_the_local_network_and_the_local_cut_does_not():
    remote = {"mode": "remote", "host_ports": []}
    local = {"mode": "local", "host_ports": []}
    rules = firewall("--allow-udp", "192.168.1.20:161", cut=remote)
    assert fate(rules, "192.168.1.20", 161) == f"relay:{rt.UDP_RELAY_FIRST}"
    assert fate(rules, "192.168.1.20", 161, uid=s.PROXY_UID) == "out"
    rules = firewall("--allow-udp", "192.168.1.20:161", cut=local)
    assert fate(rules, "192.168.1.20", 161) == "reject"
    assert fate(rules, "192.168.1.20", 161, uid=s.PROXY_UID) == "reject"


@pytest.mark.parametrize("quic", [False, True])
def test_a_pair_on_port_443_is_the_relays_and_other_udp_443_is_quics(quic):
    """An --allow-udp pair on 443 goes through the UDP relay as raw datagrams, recorded (the human named that pair):
    the relay's redirect comes before the HTTP/3 gateway's (runtime_18_quic: stage 2 redirects the rest of UDP/443 to
    its port; stage 1 rejects it with port unreachable, so the program falls back to TCP at once)."""
    rules = firewall("--allow-udp", f"{TARGET}:443", quic=quic)
    assert fate(rules, TARGET, 443) == f"relay:{rt.UDP_RELAY_FIRST}"
    assert fate(rules, TARGET, 443, uid=s.PROXY_UID) == "out"
    assert fate(rules, "192.0.2.11", 443) == (f"relay:{rt.QUIC_PORT}" if quic else "reject")


def test_the_proxys_allow_list_names_each_pair_with_its_relay_port_and_the_mode_base_its_pairs():
    a = s.parse_args(["codex", "--allow-udp", f"{TARGET}:161,[{TARGET6}]:53"])
    allow = s.proxy_allow(a, {})
    assert allow["udp"] == [[TARGET, 161, rt.UDP_RELAY_FIRST], [TARGET6, 53, rt.UDP_RELAY_FIRST + 1]]
    assert [TARGET, 161] not in allow["tcp"]
    assert not s.RUNTIME.allowed_destination(allow, TARGET, 161)  # (no TCP through the proxy)
    assert rt.mode_base({"udp": [[TARGET, 161]]})["udp"] == [[TARGET, 161]]
    assert "udp" not in rt.mode_base({})


# --- during the run ------------------------------------------------------------------------------------------------

def runtime_network(tmp_path, *options):
    a = s.parse_args(["codex", *options])
    network = rt.RuntimeNetwork(s.proxy_allow(a, {}), tmp_path / "allow.json", lambda script: network.applied.append(script))
    network.applied, network.proxied = [], True
    return network


def test_net_allow_udp_opens_a_pair_through_the_relay_and_a_revoke_closes_it(tmp_path):
    network = runtime_network(tmp_path, "--allow-udp", f"{TARGET}:161")
    shown = network.change({"op": "allow", "udp": [["192.0.2.20", 53]]})
    assert shown["udp"] == [["192.0.2.20", 53]]
    allow = json.loads((tmp_path / "allow.json").read_text())
    assert allow["udp"] == [[TARGET, 161, rt.UDP_RELAY_FIRST], ["192.0.2.20", 53, rt.UDP_RELAY_FIRST + 1]]
    rules = firewall("--allow-udp", f"{TARGET}:161", network=network)
    assert fate(rules, "192.0.2.20", 53) == f"relay:{rt.UDP_RELAY_FIRST + 1}"
    assert fate(rules, "192.0.2.20", 53, uid=s.PROXY_UID) == "out"
    assert fate(rules, TARGET, 161) == f"relay:{rt.UDP_RELAY_FIRST}"
    # A third pair keeps the second one's port (its flows go on).
    network.change({"op": "allow", "udp": [["192.0.2.1", 123]]})
    network.change({"op": "revoke", "udp": [["192.0.2.1", 123]]})
    network.change({"op": "allow", "udp": [["192.0.2.30", 69]]})
    allow = json.loads((tmp_path / "allow.json").read_text())
    assert ["192.0.2.20", 53, rt.UDP_RELAY_FIRST + 1] in allow["udp"]
    network.change({"op": "revoke", "udp": [["192.0.2.20", 53]]})
    rules = firewall("--allow-udp", f"{TARGET}:161", network=network)
    assert fate(rules, "192.0.2.20", 53) == "drop"
    assert fate(rules, "192.0.2.20", 53, uid=s.PROXY_UID) == "drop"
    assert fate(rules, TARGET, 161) == f"relay:{rt.UDP_RELAY_FIRST}"


def test_a_run_without_the_proxy_opens_no_udp_pair(tmp_path):
    network = runtime_network(tmp_path)
    network.proxied = False
    with pytest.raises(ValueError, match="UDP relay"):
        network.change({"op": "allow", "udp": [[TARGET, 161]]})


def test_net_allow_takes_allow_udp_into_its_request():
    spec = importlib.util.spec_from_file_location("sandbox_net_udp", ROOT / "sandbox/net.py")
    net = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(net)
    args = argparse.Namespace(allow_host=[], presets=[], allow=[], allow_tcp=[], allow_udp=[f"{TARGET}:161-162"],
                              allow_host_port=[], nameserver=[], dns=False)
    request, _, _ = net.request_for(args, "allow", lambda hosts: {})
    assert request["udp"] == [[TARGET, 161], [TARGET, 162]]


def test_a_stricter_mode_drops_the_relayed_pairs_it_does_not_keep(tmp_path):
    network = runtime_network(tmp_path, "--allow-udp", f"{TARGET}:161")
    start = rt.mode_base({**network.base, "dns": [], "passes": s.firewall_passes({"port": s.PROXY_PORT}), "log": False,
                          "udp": [[TARGET, 161]], "tcp": []})
    network.start_base = start
    network.set_base({"all": False, "nets": [], "https": [], "tcp": [], "dns": [], "loopback": []})
    rules = firewall("--allow-udp", f"{TARGET}:161", network=network)
    assert fate(rules, TARGET, 161) == "drop"
    assert fate(rules, TARGET, 161, uid=s.PROXY_UID) == "drop"
    assert json.loads((tmp_path / "allow.json").read_text()).get("udp") == []
    network.set_base({"all": False, "nets": [], "https": [], "tcp": [], "dns": [], "loopback": [],
                      "udp": [[TARGET, 161]]})
    rules = firewall("--allow-udp", f"{TARGET}:161", network=network)
    assert fate(rules, TARGET, 161) == f"relay:{rt.UDP_RELAY_FIRST}"
    assert fate(rules, TARGET, 161, uid=s.PROXY_UID) == "out"
    with pytest.raises(ValueError, match="UDP 192.0.2.99:161"):
        rt.mode_base_within({"udp": [["192.0.2.99", 161]]}, start)


# --- the relay -----------------------------------------------------------------------------------------------------

class FakeServer:
    """What the relay uses of the connection proxy: its allow file, its log, its connection numbers."""

    def __init__(self, allow):
        self.allowed, self.records, self.lock, self.counter = allow, [], threading.Lock(), 0
        self.stopped = threading.Event()
        self.config = {}
        self.who = None

    def allow(self):
        return self.allowed

    def log(self, record):
        self.records.append(record)


def loopback_pair(address, port):
    return str(address), int(port)


def echo_server(address="127.0.0.1", answer=None):
    """A UDP server on loopback that answers each datagram (ANSWER(data) -> bytes, default: the same back)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((address, 0))
    sock.settimeout(0.2)
    stop = threading.Event()

    def serve():
        while not stop.is_set():
            try:
                data, peer = sock.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError:
                return
            reply = answer(data) if answer else data
            if reply is not None:
                sock.sendto(reply, peer)
    threading.Thread(target=serve, daemon=True).start()
    return sock, stop


def free_port(address):
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    probe.bind((address, 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


@pytest.fixture
def relay():
    """A relay listening on 127.0.0.1 at the pair's port (not one of the run's: a test may run beside a sandbox)."""
    made = []

    def make(target, capture=None, quiet=0.2, answer=None):
        server_sock, stop = echo_server(answer=answer)
        pair = server_sock.getsockname()
        server = FakeServer({})
        found = rt.UdpRelay(server, capture=capture, quiet=quiet, check=loopback_pair)
        local = free_port("127.0.0.1")
        found.relay_port = local
        server.allowed = {"udp": [[pair[0], pair[1], rt.UDP_RELAY_FIRST]]}
        # (the relay listens on its own port number: the test's port stands in for UDP_RELAY_FIRST)
        found.listen(local, pair)
        found.server, found.pair, found.echo = server, pair, server_sock
        thread_stop = threading.Event()
        thread = threading.Thread(target=lambda: [found.step(0.05) for _ in iter(lambda: thread_stop.is_set(), True)],
                                  daemon=True)
        thread.start()
        writer = threading.Thread(target=found.write_records, args=(thread_stop,), daemon=True)
        writer.start()
        made.append((found, stop, thread_stop, thread, server_sock))
        return found
    yield make
    for found, stop, thread_stop, thread, server_sock in made:
        thread_stop.set()
        thread.join(2)
        found.close()
        stop.set()
        server_sock.close()


def ask(local, data, timeout=2.0, client=None):
    sock = client or socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    sock.sendto(data, ("127.0.0.1", local))
    try:
        return sock.recvfrom(65535)
    finally:
        if client is None:
            sock.close()


def wait_for(condition, seconds=5.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        found = condition()
        if found:
            return found
        time.sleep(0.05)
    return condition()


SNMP_GET = bytes.fromhex("302902010104067075626c6963a01c02040b1d6e8b020100020100300e300c06082b060102010101000500")


def test_a_datagram_goes_through_the_relay_and_its_answer_comes_back_from_the_relay_port(relay):
    found = relay(None)
    data, peer = ask(found.relay_port, SNMP_GET)
    assert data == SNMP_GET and peer == ("127.0.0.1", found.relay_port)


def test_each_flow_is_recorded_with_its_datagrams_both_ways_and_what_it_speaks(relay):
    found = relay(None, answer=lambda data: b"\x30\x03\x02\x01\x01" if data == SNMP_GET else None)
    client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        ask(found.relay_port, SNMP_GET, client=client)
        records = wait_for(lambda: [r for r in found.server.records if r.get("event") == "udp"])
        source = client.getsockname()
    finally:
        client.close()
    record = records[0]
    assert record["protocol"] == "snmp" and record["transport"] == "udp"
    assert record["destination"] == f"{found.pair[0]}:{found.pair[1]}"
    assert record["source"] == f"127.0.0.1:{source[1]}"
    assert record["datagrams_out"] == record["datagrams_in"] == 1
    assert record["bytes_out"] == len(SNMP_GET) and record["bytes_in"] == 5
    assert [c["dir"] for c in record["chunks"]] == ["out", "in"]
    assert base64.b64decode(record["chunks"][0]["base64"]) == SNMP_GET
    assert base64.b64decode(record["chunks"][1]["base64"]) == b"\x30\x03\x02\x01\x01"
    assert isinstance(record["connection"], int) and record["part"] == 1


def test_the_capture_keeps_at_most_its_limit_each_way_and_counts_the_rest(relay):
    found = relay(None, capture=10)
    client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        for n in range(3):
            ask(found.relay_port, bytes([n]) * 8, client=client)
        records = wait_for(lambda: [r for r in found.server.records if r.get("event") == "udp"])
    finally:
        client.close()
    record = records[0]
    kept_out = b"".join(base64.b64decode(c["base64"]) for c in record["chunks"] if c["dir"] == "out")
    assert kept_out == b"\0" * 8 + b"\1" * 2
    assert any(c.get("cut") for c in record["chunks"])
    assert record["not_kept"] >= 2 and record["capture_limit"] == 10
    assert record["datagrams_out"] == 3 and record["bytes_out"] == 24


def test_the_kill_switch_ends_a_flow_and_refuses_its_next_datagram(relay, monkeypatch):
    # (the test's target is on loopback, which the kill switch keeps: here every cut forbids it)
    monkeypatch.setattr(rt, "cut_allows", lambda cut, address, port, protocol="tcp": not cut)
    found = relay(None)
    client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        ask(found.relay_port, b"one", client=client)
        found.server.allowed = {**found.server.allowed, "cut": {"mode": "all", "host_ports": []}}
        with pytest.raises(socket.timeout):
            ask(found.relay_port, b"two", client=client, timeout=0.5)
        denied = wait_for(lambda: [r for r in found.server.records if r.get("event") == "denied"])
    finally:
        client.close()
    assert "kill switch" in denied[0]["reason"] and denied[0]["transport"] == "udp"
    flows = [r for r in found.server.records if r.get("event") == "udp"]
    assert flows and flows[-1].get("ended") == "cut"


def test_a_revoke_ends_the_pairs_listener_and_flows(relay):
    found = relay(None)
    client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        ask(found.relay_port, b"one", client=client)
        found.stop_listening(found.relay_port, "revoked")
        records = wait_for(lambda: [r for r in found.server.records if r.get("ended") == "revoked"])
        assert records
        with pytest.raises((socket.timeout, ConnectionRefusedError)):
            ask(found.relay_port, b"two", client=client, timeout=0.5)
    finally:
        client.close()


def flow_of(relay, number=1, port=40000):
    return rt.UdpFlow(number, rt.UDP_RELAY_FIRST, ("127.0.0.1", port), (TARGET, 161), None, 0.0)


def drain(relay, stop=None):
    """The writer's work, at once: the records queued go to the server's log."""
    stop = stop or threading.Event()
    stop.set()
    relay.wake.set()
    relay.write_records(stop)
    return relay.server.records


def test_a_flow_keeps_at_most_udp_chunks_datagrams_and_counts_the_rest():
    # (review M2: each one-byte datagram was a dict of its own: 262144 of them filled a flow's 256 KiB - ~62 MB)
    relay = rt.UdpRelay(FakeServer({}), check=loopback_pair)
    flow = flow_of(relay)
    for _ in range(rt.UDP_CHUNKS + 100):
        relay.keep(flow, "out", b"x", 0.0)
    assert len(flow.chunks) == rt.UDP_CHUNKS and flow.not_kept == 100
    relay.record(flow)
    record = drain(relay)[-1]
    assert len(record["chunks"]) == rt.UDP_CHUNKS and record["not_kept"] == 100
    assert record["chunks"][0] == {"dir": "out", "ms": 0, "size": 1, "base64": "eA=="}
    assert record["datagrams_out"] == rt.UDP_CHUNKS + 100


def test_the_relay_holds_at_most_its_budget_of_datagrams_for_every_flow_together_and_gets_it_back_when_written():
    relay = rt.UdpRelay(FakeServer({}), check=loopback_pair, budget=rt.CaptureBudget(10 * (100 + rt.UDP_CHUNK_COST)))
    first, second = flow_of(relay, 1, 40000), flow_of(relay, 2, 40001)  # (a new source port: no budget of its own)
    for _ in range(8):
        relay.keep(first, "out", b"a" * 100, 0.0)
    for _ in range(5):
        relay.keep(second, "out", b"b" * 100, 0.0)
    assert len(first.chunks) == 8 and len(second.chunks) == 2 and second.not_kept == 3
    relay.record(first)
    relay.record(second)
    assert relay.budget.used == relay.budget.total  # (queued for the writer: still held)
    records = drain(relay)
    assert records[-1]["capture_budget"] == relay.budget.total and records[-1]["not_kept"] == 3
    assert relay.budget.used == 0
    relay.keep(second, "out", b"c" * 100, 0.0)  # (written: room again)
    assert len(second.chunks) == 1


def test_a_record_the_writer_cannot_take_gives_its_datagrams_budget_back(monkeypatch):
    monkeypatch.setattr(rt, "UDP_RECORDS", 1)
    relay = rt.UdpRelay(FakeServer({}), check=loopback_pair)
    first, second = flow_of(relay, 1, 40000), flow_of(relay, 2, 40001)
    relay.keep(first, "out", b"a" * 100, 0.0)
    relay.keep(second, "out", b"b" * 100, 0.0)
    relay.record(first)
    relay.record(second)  # (lost: counted)
    assert relay.records_lost == 1 and relay.budget.used == 100 + rt.UDP_CHUNK_COST


def test_a_flood_of_tiny_datagrams_on_many_flows_stays_within_bounded_memory():
    import tracemalloc
    relay = rt.UdpRelay(FakeServer({}), check=loopback_pair)
    flows = [flow_of(relay, n, 40000 + n) for n in range(rt.UDP_FLOWS)]
    tracemalloc.start()
    try:
        for flow in flows:
            for _ in range(600):
                relay.keep(flow, "out", b"x", 0.0)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 2 * rt.UDP_BUDGET + (8 << 20), peak
    assert sum(len(flow.chunks) for flow in flows) <= rt.UDP_BUDGET // (1 + rt.UDP_CHUNK_COST)


def test_the_relay_binds_its_loopback_ports_before_anyone_else_can(relay):
    # (review L1: listen() bound a port only once its pair came - the agent could bind it before)
    found = relay(None)
    port = free_port("127.0.0.1")
    other = rt.UdpRelay(FakeServer({}), check=loopback_pair)
    try:
        assert other.reserve(port, 1) >= 1  # (127.0.0.1, and ::1 where the host has IPv6)
        thief = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        with pytest.raises(OSError):
            thief.bind(("127.0.0.1", port))
        thief.close()
        # A datagram to a reserved port of no pair: read and dropped, nothing relayed or recorded.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            client.sendto(b"nobody", ("127.0.0.1", port))
        other.step(0.2)
        assert not other.flows and not other.records
        # Its pair comes: the reserved socket relays; the pair revoked: the port stays the relay's.
        other.listen(port, found.pair)
        stop = threading.Event()
        loop = threading.Thread(target=lambda: [other.step(0.05) for _ in iter(stop.is_set, True)], daemon=True)
        loop.start()
        try:
            data, peer = ask(port, SNMP_GET)
            assert data == SNMP_GET and peer == ("127.0.0.1", port)
            other.stop_listening(port, "revoked")
            thief = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            with pytest.raises(OSError):
                thief.bind(("127.0.0.1", port))
            thief.close()
        finally:
            stop.set()
            loop.join(2)
    finally:
        other.close()
    thief = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    thief.bind(("127.0.0.1", port))  # (closed with the relay)
    thief.close()


def test_sync_listens_on_the_allow_lists_pairs_and_leaves_others():
    server = FakeServer({"udp": [[TARGET, 161, rt.UDP_RELAY_FIRST], ["127.0.0.1", 53, rt.UDP_RELAY_FIRST + 1],
                                 ["not an address", 1, rt.UDP_RELAY_FIRST + 2], [TARGET, 162, 99]]})
    found = rt.UdpRelay(server, host4="127.0.0.1")
    opened = []
    found.listen = lambda local, pair: (opened.append((local, pair)),
                                        found.listeners.__setitem__(local, {"sock": socket.socket(socket.AF_INET, socket.SOCK_DGRAM), "target": pair}))
    found.sync()
    assert opened == [(rt.UDP_RELAY_FIRST, (TARGET, 161))]  # (loopback, a bad address, a port not the relay's: none)
    server.allowed = {}
    found.sync()
    assert found.listeners == {}


def test_who_the_client_is_is_asked_as_a_udp_socket():
    asked = []

    class Channel:
        def request(self, kind, details):
            asked.append((kind, details))
            return None
    server = FakeServer({})
    server.who = Channel()
    rt.UdpRelay(server).who("10.0.2.100", 40000)
    assert asked == [("who", {"peer": ["10.0.2.100", 40000], "protocol": "udp"})]


def test_a_udp_client_bound_to_every_address_is_found_and_artex_s_is_artex(tmp_path):
    (tmp_path / "net").mkdir()
    header = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode ref pointer drops\n"
    (tmp_path / "net" / "udp").write_text(header + "   1: 00000000:9C40 00000000:0000 07 00000000:00000000 00:00000000 "
                                          f"00000000  {ARTEX_UID}        0 4242 2 0000000000000000 0\n")
    who = rt.Attribution(proc=tmp_path, artex_uid=ARTEX_UID)
    found = who.lookup("udp", "10.0.2.100", 40000)
    assert found["process"].get("artex") is True and found["sandbox"]["agent"] == "artex"
    assert who.lookup("tcp", "10.0.2.100", 40000)["process"].get("unknown")


# --- what a datagram speaks ----------------------------------------------------------------------------------------

DNS_QUERY = bytes.fromhex("123401000001000000000000076578616d706c65036f72670000010001")


@pytest.mark.parametrize("data, port, label", [
    (SNMP_GET, 161, "snmp"),
    (DNS_QUERY, 53, "dns"), (DNS_QUERY, 5300, "dns"),
    (bytes([0x23]) + bytes(47), 123, "ntp"),
    (b"\0\x01boot.img\0octet\0", 69, "tftp"),
    (b"OPTIONS sip:100@192.0.2.10 SIP/2.0\r\nVia: x\r\n\r\n", 5060, "sip"), (b"SIP/2.0 200 OK\r\n\r\n", 5060, "sip"),
    (bytes(8) + bytes(8) + bytes([0x21, 0x20, 0x22, 0x08]) + bytes(8), 500, "ike"),
    (bytes(4) + bytes(16) + bytes([0x21, 0x20, 0x22, 0x08]) + bytes(8), 4500, "ike"),
    (bytes([0x16, 0xfe, 0xfd]) + bytes(10), 4433, "dtls"),
    (bytes([0xc3, 0, 0, 0, 1, 8]) + bytes(20), 443, "quic"),
    (b"hello", 9999, None)])
def test_what_a_datagram_speaks_is_labelled(data, port, label):
    assert rt.udp_protocol(data, port) == label


def test_snmp_versions_are_told_by_their_version_field():
    for version in (0, 1, 3):
        data = bytes([0x30, 0x06, 0x02, 0x01, version, 0x04, 0x01, 0x61])
        assert rt.udp_protocol(data, 161) == "snmp"
    assert rt.udp_protocol(bytes([0x30, 0x06, 0x02, 0x01, 2, 0x04, 0x01, 0x61]), 161) is None


def test_a_flow_whose_datagrams_say_nothing_clear_is_labelled_by_its_port(relay):
    found = relay(None)
    # (the echo's port is no known one: neither the datagrams nor the port say what it speaks)
    client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        ask(found.relay_port, b"hello", client=client)
        records = wait_for(lambda: [r for r in found.server.records if r.get("event") == "udp"])
    finally:
        client.close()
    assert records[0]["protocol"] == "udp" and "protocol_by" not in records[0]
    assert rt.UDP_PORT_PROTOCOLS[161] == "snmp" and rt.UDP_PORT_PROTOCOLS[53] == "dns"


def test_the_capture_limit_is_the_proxys_one_for_every_capture():
    assert rt.udp_capture_limit({}) == rt.UDP_CAPTURE == 256 << 10
    assert rt.udp_capture_limit({"capture_limit": 4096}) == 4096
    assert rt.udp_capture_limit({"capture_limit": 0}) == 0
    for wrong in (-1, "big", True, 1 << 40):
        assert rt.udp_capture_limit({"capture_limit": wrong}) == rt.UDP_CAPTURE


# --- the view: datagram_view ---------------------------------------------------------------------------------------

DV_SPEC = importlib.util.spec_from_file_location("datagram_view_t", ROOT / "sandbox/datagram_view.py")
dv = importlib.util.module_from_spec(DV_SPEC)
DV_SPEC.loader.exec_module(dv)
SNMP_ANSWER = bytes.fromhex("303802010104067075626c6963a22b02040b1d6e8b0201000201003"
                            "01d301b06082b06010201010100040f4c696e75782072756e6e6572203132")


def udp_record(chunks, **extra):
    return {"connection": 7, "event": "udp", "transport": "udp", "source": "10.0.2.100:40000",
            "destination": f"{TARGET}:161", "protocol": "snmp", "part": 1, "datagrams_out": 1, "datagrams_in": 1,
            "bytes_out": 0, "bytes_in": 0, "ms": 3,
            "chunks": [{"dir": way, "ms": ms, "size": len(data), "base64": base64.b64encode(data).decode()}
                       for way, ms, data in chunks], **extra}


def test_snmp_is_read_community_pdu_and_oids():
    found = dv.read("snmp", SNMP_GET)
    assert found["version"] == "v2c" and found["community"] == "public" and found["pdu"] == "get"
    assert found["bindings"] == [{"oid": "1.3.6.1.2.1.1.1.0", "value": None}]
    answer = dv.read("snmp", SNMP_ANSWER)
    assert answer["pdu"] == "response" and answer["bindings"][0]["value"] == "Linux runner 12"
    assert dv.read("snmp", b"garbage") is None and dv.read("ntp", SNMP_GET) is None


def test_dns_is_read_question_and_answers():
    asked = dv.read("dns", DNS_QUERY)
    assert asked["questions"] == [{"name": "example.org", "type": "A"}] and not asked["response"]
    answer = (bytes.fromhex("123481800001000100000000") + DNS_QUERY[12:] +
              bytes.fromhex("c00c000100010000003c0004c0000201"))  # (the name a pointer to the question's)
    read = dv.read("dns", answer)
    assert read["response"] and read["rcode"] == "NOERROR"
    assert read["answers"] == [{"name": "example.org", "type": "A", "ttl": 60, "data": "192.0.2.1"}]


def test_the_view_shows_each_datagram_raw_and_parsed_on_request():
    record = udp_record([("out", 0, SNMP_GET), ("in", 4, SNMP_ANSWER)])
    assert [(w, ms) for w, ms, _ in dv.turns(record)] == [("out", 0), ("in", 4)]
    shown = dv.message(record, "request")
    assert shown["source"] == "udp" and "client -> target" in shown["body"]["text"]
    assert "70 75 62 6c 69 63" in shown["body"]["text"] and "public" in shown["body"]["text"]
    assert dv.message(record, "response")["source"] == "none"
    lines = dv.parsed("snmp", dv.turns(record))
    assert "community 'public' get" in lines[0] and "1.3.6.1.2.1.1.1.0" in lines[0]
    assert "Linux runner 12" in lines[1]
    assert dv.parsed_record(record)["datagrams"][0]["parsed"]["community"] == "public"


def test_the_python_export_sends_the_clients_datagrams_again(tmp_path):
    server_sock, stop = echo_server(answer=lambda data: b"pong:" + data)
    try:
        address, port = server_sock.getsockname()
        record = udp_record([("out", 0, b"ping1"), ("in", 1, b"x"), ("out", 20, b"ping2")],
                            destination=f"{address}:{port}")
        script = dv.python_script(record)
        compile(script, "export.py", "exec")
        path = tmp_path / "export.py"
        path.write_text(script)
        import subprocess
        out = subprocess.run([sys.executable, "-I", str(path)], capture_output=True, text=True, timeout=30).stdout
    finally:
        stop.set()
        server_sock.close()
    assert out.count("-> 5 bytes") == 2
    assert (b"pong:ping1").hex() in out and (b"pong:ping2").hex() in out
    assert "target -> client" in dv.hex_text(record)
    with pytest.raises(ValueError):
        dv.python_script({"event": "connect"})


def test_the_notes_name_the_limit_and_the_icmp_errors():
    record = udp_record([("out", 0, b"ab")], not_kept=3, capture_limit=2,
                        errors=[{"ms": 5, "error": "port unreachable"}], ended="idle")
    record["chunks"][0]["cut"] = True
    kinds = [n["kind"] for n in dv.notes(record)]
    assert kinds == ["udp-cut", "udp-icmp", "udp-ended"]
    assert dv.notes(record)[0]["cut"] == 1 and dv.notes(record)[0]["not_kept"] == 3


# --- the readers: sandbox-ai logs --connections, its search and filters, the exports --------------------------------

def load_sandbox(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def connection_log(tmp_path, records):
    folder = tmp_path / "logs"
    folder.mkdir()
    (folder / "connections-20261219-100000-run-1.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
    return folder


HTTP_RECORD = {"time": "2026-12-19T10:15:00Z", "connection": 1, "event": "http", "method": "GET",
               "url": "https://api.example.org/", "status": 200, "bytes_out": 10, "bytes_in": 10,
               "request": {"headers": [["Host", "api.example.org"]], "body": None}}


def test_logs_connections_shows_a_udp_flow_its_datagrams_and_finds_it_by_what_it_says(tmp_path, capsys):
    logs = load_sandbox("sandbox_logs_udp_t", "logs.py")
    flow = udp_record([("out", 0, SNMP_GET), ("in", 4, SNMP_ANSWER)], time="2026-12-19T10:16:00Z")
    folder = connection_log(tmp_path, [HTTP_RECORD, flow])
    assert logs.cli([str(folder), "--connections"]) == 0
    out = capsys.readouterr().out
    assert f"=== 2026-12-19T10:16:00Z udp snmp {TARGET}:161 [7.1]" in out
    assert "--- datagrams (snmp) (not byte for byte)" in out and "client -> target" in out
    for wanted in ("public", "1.3.6.1.2.1.1.1.0", "Linux runner"):
        assert logs.cli([str(folder), "--connections", "--wire", "--grep", wanted]) == 0
        lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
        assert [line["event"] for line in lines] == ["udp"], wanted
        assert lines[0]["protocol"] == "snmp" and lines[0]["request"]["source"] == "udp"
    assert logs.cli([str(folder), "--connections", "--wire", "--host", TARGET, "--outcome", "allowed"]) == 0
    assert [json.loads(line)["event"] for line in capsys.readouterr().out.splitlines()] == ["udp"]
    assert logs.cli([str(folder), "--connections", "--as", "python", "--id", "7.1"]) == 0
    out = capsys.readouterr().out
    assert f"# --- udp flow 7.1: snmp {TARGET}:161" in out and SNMP_GET.hex() in out
    assert SNMP_ANSWER.hex() not in out  # (the target's answer is not sent)
    assert logs.cli([str(folder), "--connections", "--as", "curl", "--id", "7.1"]) == 1
    assert "copy it as a Python script" in capsys.readouterr().err


def test_the_replay_export_takes_a_udp_flow_as_python_only():
    exports = load_sandbox("sandbox_replay_udp_t", "replay_export.py")
    flow = udp_record([("out", 0, SNMP_GET)])
    assert "bytes.fromhex" in exports.export(flow, "python")
    assert "target -> client" not in exports.export(flow, "hex") and "client -> target" in exports.export(flow, "hex")
    for kind in ("curl", "ruby"):
        with pytest.raises(ValueError):
            exports.export(flow, kind)
    with pytest.raises(ValueError):
        exports.request_of(flow)  # (no HTTP request: the app offers only the Python script)


def test_the_web_card_shows_a_udp_flow_its_datagrams_parsed_on_request_and_copies_it_as_python():
    script = (ROOT / "sandbox/web/app.js").read_text()
    card = script[script.index("function requestsCard("):script.index("// What a privacy check found")]
    for needle in ('const udp = x.event === "udp"', 'N_("Datagrams")', 'udp ? UDP_EXPORTS : REQUEST_EXPORTS',
                   '(captured || udp) && Array.isArray(view.parsed)', 'el("summary", {}, t("Parsed"))'):
        assert needle in card, needle
    assert 'const UDP_EXPORTS = CAPTURE_EXPORTS' in script
    assert 'const CAPTURE_EXPORTS = REQUEST_EXPORTS.filter(([kind]) => kind === "python" || kind === "hex")' in script
    for kind in ("udp-cut", "udp-icmp", "udp-port", "udp-ended"):
        assert f'"{kind}": (n) =>' in script, kind


# --- the presets: a value of kind "ports" (artex-pentest, pentest-lab: --preset-value udp=161,53) ------------------

def test_the_pentest_presets_open_the_udp_ports_given_and_none_without():
    presets = load_sandbox("sandbox_presets_udp_t", "presets.py")
    for name in ("artex-pentest", "pentest-lab"):
        preset = presets.load(name)
        options = presets.expand(preset, {"target": TARGET, "udp": "161, 53 161"})
        at = options.index("--allow-udp")
        assert options[at + 1] == f"{TARGET}:161,{TARGET}:53"
        assert s.udp_targets(s.parse_args(["codex", "--allow-udp", options[at + 1]])) == [(TARGET, 161), (TARGET, 53)]
        assert "--allow-udp" not in presets.expand(preset, {"target": TARGET})
        for bad in ("0", "70000", "snmp", ",".join(str(port) for port in range(1, 70))):
            with pytest.raises(ValueError):
                presets.expand(preset, {"target": TARGET, "udp": bad})
