"""The name follows its addresses (address_by_name follow, user 2026-12-19: "wenn ein HOSTNAME / DNS name freigegeben
worden ist [soll] die naechste/andere IP auf die er zeigt automatisch erlaubt [werden]"). The supervisor's side: what a
followed name may open (follow_refusal), the real RuntimeNetwork with the firewall judged by nft_sim, the real DNS stub
on a loopback port (a pinned name answered with what it followed to; a forwarded answer opened before it goes out),
the real ApprovalBroker (a connection to an address of a followed name is no question), revoke, prune and the modes."""
import importlib.util
import ipaddress
import json
import socket
import struct
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nft_sim  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("launcher_name_follow", ROOT / "sandbox/agent_sandbox.py")
s = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s)
rt = s.RUNTIME

LAB, CDN, WILD = "lab.example", "cdn.example", "x.wild.example"
LAB_PIN, CDN_PIN = "10.20.0.5", "93.184.216.10"
LAB_MORE = ["10.20.0.6", "10.20.0.7", "fd12:3456::8"]   # a lab target: 3 A records more than pinned + 1 AAAA


class Network:
    """The real RuntimeNetwork: the start's firewall (FIREWALL, as the launcher writes it) and every script the
    supervisor applies after it, judged together by nft_sim; the proxy's allow file in TMP."""

    def __init__(self, tmp_path, https=(CDN_PIN,), tcp=((LAB_PIN, 2222),)):
        self.scripts = []
        self.base = {"nets": [], "https": [f"{a}/32" for a in https], "tcp": [[a, p] for a, p in tcp], "loopback": []}
        self.firewall = s.firewall_rules([], list(https), log=True, tcp=list(tcp))
        self.allow_file = tmp_path / "allow.json"
        self.network = rt.RuntimeNetwork(self.base, self.allow_file, self.scripts.append)

    def verdict(self, address, port):
        return nft_sim.Ruleset(self.firewall + "\n".join(self.scripts)).verdict(nft_sim.Packet(address, "tcp", port))

    def allow(self):
        return json.loads(self.allow_file.read_text())


def hosts(tmp_path, pins):
    path = tmp_path / "hosts"
    path.write_text("127.0.0.1 localhost\n" + "".join(f"{a} {name}\n" for name, found in pins.items() for a in found))
    return path


def follow_for(tmp_path, network, lookup=None, mode=None, explicit=(LAB,), tcp=None, setting="follow"):
    path = hosts(tmp_path, {LAB: [LAB_PIN], CDN: [CDN_PIN]})
    return rt.NameFollow(network, explicit=explicit, tcp={LAB: {2222}} if tcp is None else tcp, lookup=lookup,
                         mode=mode, setting=setting, hosts_file=path)


@pytest.fixture(autouse=True)
def logs(tmp_path, monkeypatch):
    monkeypatch.setattr(rt, "LOG_DIR", tmp_path)


def followed_records(tmp_path):
    path = tmp_path / "dns.jsonl"
    found = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    return [record for record in found if "followed" in record]  # (not the stub's records of its lookups)


# --- what a followed name may open --------------------------------------------------------------------------------

@pytest.mark.parametrize("address,explicit,refused", [
    ("93.184.216.34", False, None), ("2606:2800:220:1::1", False, None),
    ("10.0.0.5", True, None), ("192.168.1.20", True, None), ("fd12::1", True, None), ("100.64.1.1", True, None),
    ("10.0.0.5", False, "not a public address"), ("fd12::1", False, "not a public address"),
    ("169.254.169.254", True, "metadata"), ("fd00:ec2::254", True, "metadata"), ("100.100.100.200", True, "metadata"),
    ("127.0.0.1", True, "loopback"), ("::1", True, "loopback"), ("169.254.1.1", True, "link-local"),
    ("fe80::1", True, "link-local"), ("224.0.0.1", True, "multicast"), ("0.0.0.0", True, "loopback"),
    ("240.0.0.1", True, "reserved"), ("64:ff9b::a00:5", True, "NAT64"), ("::ffff:10.0.0.5", True, "IPv4-mapped")])
def test_what_a_followed_name_may_point_to(address, explicit, refused):
    why = rt.follow_refusal(ipaddress.ip_address(address), explicit)
    assert (why is None) if refused is None else (refused in why), why


@pytest.mark.parametrize("address,explicit,refused", [
    # (review of the feature, L3: these passed as private or public by Python's is_private / is_global)
    ("0.1.2.3", True, "never by name"), ("192.0.2.1", True, "documentation"), ("198.51.100.7", True, "documentation"),
    ("203.0.113.9", True, "documentation"), ("2001:db8::1", True, "documentation"),
    ("2002:a9fe:a9fe::1", True, "6to4"), ("2002:7f00:1::1", True, "6to4"), ("2001:0:a9fe:a9fe::1", True, "Teredo"),
    ("fec0::1", True, "site-local"), ("fec0::1", False, "site-local"), ("198.18.0.1", True, "neither"),
    ("192.0.0.8", True, "neither"),
    ("172.16.0.1", True, None), ("172.31.255.254", True, None), ("100.127.0.1", True, None), ("fc00::1", True, None),
    ("172.32.0.1", False, None)])
def test_only_the_documented_private_ranges_are_private_and_the_tunnels_never_followed(address, explicit, refused):
    why = rt.follow_refusal(ipaddress.ip_address(address), explicit)
    assert (why is None) if refused is None else (why is not None and refused in why), why


def test_the_sandboxs_own_networks_and_gateway_are_never_followed():
    own = [ipaddress.ip_network("10.0.2.0/24"), ipaddress.ip_network("192.168.1.1/32")]
    assert "own network" in rt.follow_refusal(ipaddress.ip_address("10.0.2.3"), True, own)  # (pasta's DNS forwarder)
    assert "own network" in rt.follow_refusal(ipaddress.ip_address("192.168.1.1"), True, own)  # (the gateway: host)
    assert rt.follow_refusal(ipaddress.ip_address("192.168.1.20"), True, own) is None  # (a lab host beside it)


# --- the firewall follows ------------------------------------------------------------------------------------------

def test_a_name_given_with_a_port_opens_every_address_it_points_to_on_that_port(tmp_path):
    net = Network(tmp_path)
    follow = follow_for(tmp_path, net.network)
    assert all(net.verdict(a, 2222) == "drop" for a in LAB_MORE)
    opened = follow.learn(LAB, [LAB_PIN, *LAB_MORE], "resolver")
    assert sorted(opened) == sorted((a, 2222) for a in LAB_MORE)  # (the pin is the start's own)
    assert all(net.verdict(a, 2222) == "accept" for a in LAB_MORE)  # in the firewall at once: no first SYN refused
    assert all(net.verdict(a, 443) == "drop" and net.verdict(a, 22) == "drop" for a in LAB_MORE)  # its port alone
    assert all(rt.allowed_destination(net.allow(), a, 2222) for a in LAB_MORE)  # and the proxy lets them through
    assert [entry[:2] for entry in net.allow()["followed"]] == sorted([a, 2222] for a in LAB_MORE)
    assert net.network.shown()["followed"][0]["names"] == [LAB]
    record = followed_records(tmp_path)[-1]
    assert record["host"] == LAB and record["proof"] == "resolver" and sorted(record["followed"]) == sorted(LAB_MORE)


def test_a_released_https_name_follows_on_443_to_public_addresses_only(tmp_path):
    net = Network(tmp_path)
    follow = follow_for(tmp_path, net.network)  # (cdn.example: pinned, open on 443 - not given by name)
    assert follow.ports(CDN) == {443}
    follow.learn(CDN, ["93.184.216.11", "10.9.9.9", "169.254.169.254"], "stub")
    assert net.verdict("93.184.216.11", 443) == "accept" and net.verdict("93.184.216.11", 80) == "drop"
    assert net.verdict("10.9.9.9", 443) == "drop" and net.verdict("169.254.169.254", 443) == "drop"
    assert "93.184.216.11/32" in net.allow()["https"]  # (as the name's own: a TLS name there must be a run's host)
    refused = {e["address"]: e["why"] for e in followed_records(tmp_path)[-1]["follow_refused"]}
    assert "not a public address" in refused["10.9.9.9"] and "metadata" in refused["169.254.169.254"]


def test_loopback_metadata_and_the_kill_switch_are_never_opened_even_for_a_name_you_gave(tmp_path):
    net = Network(tmp_path)
    follow = follow_for(tmp_path, net.network)
    assert follow.learn(LAB, ["127.0.0.1", "169.254.169.254", "fd00:ec2::254", "fe80::5"], "resolver") == []
    assert net.network.followed == {}
    net.network.cut_refusal = lambda kind, details: "the kill switch holds" if details["address"] == "10.20.0.9" \
        else None
    assert follow.learn(LAB, ["10.20.0.9"], "resolver") == []


def test_the_administrators_networks_hold_for_followed_addresses(tmp_path):
    net = Network(tmp_path)
    net.network.within = [ipaddress.ip_network("10.20.0.0/24")]
    follow = follow_for(tmp_path, net.network)
    assert follow.learn(LAB, ["10.99.0.1"], "resolver") == []  # (outside allow_within: refused, said)
    assert "outside the networks" in followed_records(tmp_path)[-1]["follow_refused"][0]["why"]
    assert follow.learn(LAB, ["10.20.0.6"], "resolver") == [("10.20.0.6", 2222)]


def test_a_name_follows_at_most_its_share_and_the_run_its_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(rt, "FOLLOW_PER_NAME", 2)
    net = Network(tmp_path)
    follow = follow_for(tmp_path, net.network)
    assert len(follow.learn(LAB, LAB_MORE, "resolver")) == 2
    assert "at most" in followed_records(tmp_path)[-1]["follow_refused"][0]["why"]


def test_names_you_gave_have_a_share_of_their_own_that_no_other_name_uses_up(tmp_path, monkeypatch):
    # (review L2: names below a wildcard, refreshed, filled the run's 2048 and then nothing followed, yours neither)
    monkeypatch.setattr(rt, "FOLLOW_TARGETS_OTHER", 2)
    net = Network(tmp_path)
    follow = follow_for(tmp_path, net.network)
    assert len(follow.learn(CDN, ["93.184.216.11", "93.184.216.12", "93.184.216.13"], "stub")) == 2
    assert "other names" in followed_records(tmp_path)[-1]["follow_refused"][0]["why"]
    assert sorted(follow.learn(LAB, LAB_MORE, "resolver")) == sorted((a, 2222) for a in LAB_MORE)
    assert all(net.verdict(a, 2222) == "accept" for a in LAB_MORE)


def test_an_address_a_name_no_longer_points_to_expires(tmp_path):
    net = Network(tmp_path)
    now = [1000.0]
    follow = rt.NameFollow(net.network, explicit=(LAB,), tcp={LAB: {2222}}, clock=lambda: now[0],
                           hosts_file=hosts(tmp_path, {LAB: [LAB_PIN], CDN: [CDN_PIN]}))
    seen = []
    follow.listeners.append(lambda name, added, removed: seen.append((name, added, removed)))
    follow.learn(LAB, ["10.20.0.6", "10.20.0.7"], "stub")
    now[0] += rt.FOLLOW_KEEP - 10
    follow.learn(LAB, ["10.20.0.7"], "resolver")  # (still one of its addresses: kept on)
    now[0] += 20
    assert follow.expire() == {LAB: ["10.20.0.6"]}
    assert net.verdict("10.20.0.6", 2222) == "drop" and net.verdict("10.20.0.7", 2222) == "accept"
    assert list(follow.learned[LAB]) == ["10.20.0.7"] and seen[-1] == (LAB, [], ["10.20.0.6"])
    assert net.verdict(LAB_PIN, 2222) == "accept"  # (a pin never expires)
    follow.learn(LAB, ["10.20.0.6"], "stub")  # (it points there again: open again)
    assert net.verdict("10.20.0.6", 2222) == "accept"


def test_revoking_the_name_or_its_port_closes_what_it_followed_to(tmp_path):
    net = Network(tmp_path)
    follow = follow_for(tmp_path, net.network)
    follow.learn(LAB, LAB_MORE, "resolver")
    net.network.change({"op": "revoke", "nets": [], "https": [], "tcp": [[LAB_PIN, 2222]],
                        "follow_tcp": {LAB: [2222]}})
    assert net.network.followed == {} and all(net.verdict(a, 2222) == "drop" for a in LAB_MORE)
    assert follow.learned == {} and follow.ports(LAB) == set()


def test_revoking_the_host_closes_https_alone_and_the_start_given_name_stops_following_there(tmp_path):
    # (review L4, L5: --allow-host NAME given at the start stayed released - its pin, its 443 - so it followed on; and
    # the host's revoke closed what the name followed to on its --allow-tcp ports too)
    net = Network(tmp_path, https=(CDN_PIN, LAB_PIN))  # (lab.example: --allow-host and --allow-tcp :2222)
    follow = follow_for(tmp_path, net.network)
    assert follow.ports(LAB) == {443, 2222}
    follow.learn(LAB, ["10.20.0.6"], "resolver")
    assert net.verdict("10.20.0.6", 443) == "accept" and net.verdict("10.20.0.6", 2222) == "accept"
    net.network.change({"op": "revoke", "nets": [], "https": [], "tcp": [], "follow_names": [LAB]})
    assert follow.ports(LAB) == {2222} and LAB in follow.explicit  # (its --allow-tcp stays: a name you gave)
    assert net.verdict("10.20.0.6", 443) == "drop" and net.verdict("10.20.0.6", 2222) == "accept"
    follow.learn(LAB, ["10.20.0.7"], "stub")
    assert net.verdict("10.20.0.7", 443) == "drop" and net.verdict("10.20.0.7", 2222) == "accept"
    # Allowed again: it follows on 443 again.
    net.network.change({"op": "allow", "nets": [], "https": [], "tcp": [], "follow_names": [LAB]})
    assert follow.ports(LAB) == {443, 2222}


def test_a_start_given_https_name_revoked_follows_no_more(tmp_path):
    net = Network(tmp_path, https=(CDN_PIN, LAB_PIN))
    follow = follow_for(tmp_path, net.network, tcp={})
    follow.learn(LAB, ["10.20.0.6"], "resolver")
    net.network.change({"op": "revoke", "nets": [], "https": [], "tcp": [], "follow_names": [LAB]})
    assert follow.ports(LAB) == set() and LAB not in follow.explicit and LAB not in follow.names()
    assert net.verdict("10.20.0.6", 443) == "drop" and follow.learn(LAB, ["10.20.0.7"], "stub") == []


def test_revoking_the_last_port_of_a_tcp_name_leaves_it_no_name_you_gave(tmp_path):
    net = Network(tmp_path)
    follow = follow_for(tmp_path, net.network, explicit=(LAB, "db.lab.example"),
                        tcp={LAB: {2222}, "db.lab.example": {5432}})
    follow.hosts_given = set()  # (both given by --allow-tcp NAME:PORT alone)
    net.network.change({"op": "revoke", "nets": [], "https": [], "tcp": [], "follow_tcp": {"db.lab.example": [5432]}})
    assert "db.lab.example" not in follow.explicit and LAB in follow.explicit


def test_allowing_a_port_more_opens_the_addresses_it_followed_to_there_too(tmp_path):
    net = Network(tmp_path)
    follow = follow_for(tmp_path, net.network)
    follow.learn(LAB, LAB_MORE, "resolver")
    net.network.change({"op": "allow", "nets": [], "https": [], "tcp": [[LAB_PIN, 8443]], "follow_tcp": {LAB: [8443]}})
    assert all(net.verdict(a, 8443) == "accept" and net.verdict(a, 2222) == "accept" for a in LAB_MORE)


def test_a_name_taken_out_of_etc_hosts_stops_following(tmp_path):
    net = Network(tmp_path)
    follow = follow_for(tmp_path, net.network, tcp={})
    follow.learn(CDN, ["93.184.216.11"], "stub")
    assert net.verdict("93.184.216.11", 443) == "accept"
    time.sleep(0.01)
    hosts(tmp_path, {LAB: [LAB_PIN]})  # (net revoke --allow-host cdn.example unpinned it)
    assert follow.prune() == [CDN] and net.verdict("93.184.216.11", 443) == "drop"


def test_paranoid_and_a_narrowed_run_follow_nothing_and_the_setting_verified_neither(tmp_path):
    net = Network(tmp_path)
    assert follow_for(tmp_path, net.network, mode={"name": "paranoid"}).learn(LAB, LAB_MORE, "resolver") == []
    assert follow_for(tmp_path, net.network, setting="verified").learn(LAB, LAB_MORE, "resolver") == []
    follow = follow_for(tmp_path, net.network)
    follow.learn(LAB, LAB_MORE, "resolver")
    net.network.mode_base = {"all": False}  # (sandbox-ai mode narrowed what the start opened)
    assert sorted(follow.prune()) == [LAB] and net.network.followed == {}


# --- the DNS stub ---------------------------------------------------------------------------------------------------

def query(name, qtype=1, ident=0x4242):
    labels = b"".join(bytes([len(part)]) + part.encode() for part in name.split("."))
    return struct.pack("!HHHHHH", ident, 0x0100, 1, 0, 0, 0) + labels + b"\0" + struct.pack("!HH", qtype, 1)


def answer(packet, addresses):
    """A nameserver's reply to PACKET with ADDRESSES (A, AAAA)."""
    end = 12
    while packet[end]:
        end += 1 + packet[end]
    records = b""
    for address in addresses:
        ip = ipaddress.ip_address(address)
        records += struct.pack("!HHHIH", 0xC00C, 1 if ip.version == 4 else 28, 1, 60, len(ip.packed)) + ip.packed
    return packet[:2] + b"\x81\x80" + struct.pack("!HHHH", 1, len(addresses), 0, 0) + packet[12:end + 5] + records


class Stub:
    """rt.dns_logger on a free loopback port with the run's NameFollow, its pins (/etc/hosts) and a nameserver of
    `net allow --dns` on another port that answers FORWARDED's names."""

    def __init__(self, tmp_path, follow, forwarded=None):
        self.stop, self.upstream = threading.Event(), socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.upstream.bind(("127.0.0.1", 0))
        self.upstream.settimeout(0.2)
        self.forwarded, self.seen = forwarded or {}, []
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        pins = rt.HostsPins(tmp_path / "hosts")
        self.threads = [threading.Thread(target=self.nameserver, daemon=True), threading.Thread(
            target=rt.dns_logger, args=(set(), self.port, self.stop, None, (), None, None,
                                        lambda: ["127.0.0.1"] if self.forwarded else [],
                                        self.upstream.getsockname()[1], lambda: set(), pins, None, None, None, follow),
            daemon=True)]
        for thread in self.threads:
            thread.start()
        time.sleep(0.2)

    def nameserver(self):
        while not self.stop.is_set():
            try:
                packet, peer = self.upstream.recvfrom(512)
            except OSError:
                continue
            name, _ = rt.dns_reply(packet)
            self.seen.append(name)
            self.upstream.sendto(answer(packet, self.forwarded.get(name, [])), peer)

    def ask(self, name, qtype=1):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            client.settimeout(3)
            client.sendto(query(name, qtype), ("127.0.0.1", self.port))
            return rt.dns_answer_addresses(client.recv(4096))

    def close(self):
        self.stop.set()
        for thread in self.threads:
            thread.join(3)
        self.upstream.close()


def test_e2e_the_stub_answers_a_pinned_name_with_what_it_followed_to_and_asks_this_host_again(tmp_path):
    net = Network(tmp_path)
    asked, answered = [], threading.Event()

    def lookup(name):
        asked.append(name)
        answered.wait(5)  # (this host answers only after the stub did: the stub never waits for it - CI 15, 3.9)
        return {LAB: [LAB_PIN, *LAB_MORE]}.get(name)
    follow = follow_for(tmp_path, net.network, lookup=lookup)
    stub = Stub(tmp_path, follow)
    try:
        assert stub.ask(LAB) == [LAB_PIN]  # the first answer: its pin; this host is asked in the background
        answered.set()
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and len(follow.learned.get(LAB, {})) < 3:
            time.sleep(0.02)
        assert asked == [LAB]
        # 3 A records and 1 AAAA beyond the pin: all reachable on the allowed port, no question
        assert all(net.verdict(a, 2222) == "accept" for a in LAB_MORE)
        assert sorted(stub.ask(LAB)) == sorted([LAB_PIN, *LAB_MORE[:2]])  # (A: the IPv4 ones)
        assert stub.ask(LAB, qtype=28) == [LAB_MORE[2]]  # (AAAA)
        assert asked == [LAB]  # (this host is asked once a minute at most)
    finally:
        stub.close()


def test_e2e_a_forwarded_answer_for_a_followed_name_is_opened_before_it_goes_out(tmp_path):
    net = Network(tmp_path)
    follow = follow_for(tmp_path, net.network, tcp={"db.lab.example": {5432}}, explicit=("db.lab.example",))
    stub = Stub(tmp_path, follow, forwarded={"db.lab.example": ["10.30.0.1", "10.30.0.2", "10.30.0.3", "fd30::4"],
                                             "evil.example": ["10.30.0.9"]})
    try:
        got = stub.ask("db.lab.example")
        assert got == ["10.30.0.1", "10.30.0.2", "10.30.0.3", "fd30::4"]  # (3 A records and 1 AAAA)
        # (opened before the answer went out: the client's first SYN finds them open)
        assert all(net.verdict(a, 5432) == "accept" for a in got)
        assert stub.ask("evil.example") == ["10.30.0.9"] and net.verdict("10.30.0.9", 5432) == "drop"  # (no name
        # that follows: forwarded, nothing opened)
        assert followed_records(tmp_path)[-1]["proof"] == "stub"
    finally:
        stub.close()


# --- a connection to an address nobody allowed -----------------------------------------------------------------------

def test_a_connection_to_an_address_this_hosts_resolver_gives_a_followed_name_is_no_question(tmp_path):
    net = Network(tmp_path)
    follow = follow_for(tmp_path, net.network, lookup={LAB: [LAB_PIN, *LAB_MORE], CDN: [CDN_PIN]}.get)
    broker = rt.ApprovalBroker(tmp_path / "approvals", net.network, timeout=2)
    answer = broker.ask("connect", {"destination": "10.20.0.7:2222", "address": "10.20.0.7", "port": 2222,
                                    "protocol": "tcp"}, wait=False)
    assert answer["decision"] == "allow" and answer["followed"] == LAB and "follows" in answer["reason"]
    assert not list((tmp_path / "approvals").glob("*.json"))  # (nobody was asked)
    assert net.verdict("10.20.0.7", 2222) == "accept" and net.verdict("fd12:3456::8", 2222) == "accept"
    # Another address: no followed name points there - asked, as before.
    assert broker.ask("connect", {"destination": "10.20.0.99:2222", "address": "10.20.0.99", "port": 2222,
                                  "protocol": "tcp"}, wait=False) is None
    assert len(list((tmp_path / "approvals").glob("*.json"))) == 1


def test_a_denial_for_the_run_holds_over_following(tmp_path):
    net = Network(tmp_path)
    follow_for(tmp_path, net.network, lookup={LAB: LAB_MORE}.get)
    broker = rt.ApprovalBroker(tmp_path / "approvals", net.network, timeout=2)
    details = {"destination": "10.20.0.7:2222", "address": "10.20.0.7", "port": 2222, "protocol": "tcp"}
    broker.decided[broker.key("connect", details)] = {"decision": "deny", "scope": "run"}
    assert broker.ask("connect", details, wait=False)["decision"] == "deny"
    assert net.network.followed == {}


def deny_for_run(broker, address, port):
    details = {"destination": f"{address}:{port}", "address": address, "port": port, "protocol": "tcp"}
    broker.decided[broker.key("connect", details)] = {"decision": "deny", "scope": "run"}


def test_a_denial_for_the_run_holds_over_what_the_stub_and_this_hosts_resolver_bring(tmp_path):
    # (review M1: learn - the stub's answer, the refresh, a claim of another address - never asked about the denial)
    net = Network(tmp_path)
    broker = rt.ApprovalBroker(tmp_path / "approvals", net.network, timeout=2)
    follow = rt.NameFollow(net.network, explicit=(LAB,), tcp={LAB: {2222}}, lookup={LAB: LAB_MORE}.get,
                           hosts_file=hosts(tmp_path, {LAB: [LAB_PIN]}), broker=broker)
    deny_for_run(broker, "10.20.0.7", 2222)
    follow.learn(LAB, ["10.20.0.7"], "stub")
    assert net.verdict("10.20.0.7", 2222) == "drop" and not net.network.allows("10.20.0.7", 2222)
    assert "denied" in followed_records(tmp_path)[-1]["follow_refused"][0]["why"]
    # A connection to another of its addresses: this host's answer (all of them) opens the rest, not the denied one.
    answer = broker.ask("connect", {"destination": "10.20.0.6:2222", "address": "10.20.0.6", "port": 2222,
                                    "protocol": "tcp"}, wait=False)
    assert answer["decision"] == "allow" and net.verdict("10.20.0.6", 2222) == "accept"
    assert net.verdict("10.20.0.7", 2222) == "drop" and "10.20.0.7" not in follow.learned.get(LAB, {})
    assert not rt.allowed_destination(net.allow(), "10.20.0.7", 2222)  # (nor the proxy's allow-list)
    # "Block always" (the project's) holds the same way.
    broker.blocked_tcp.add("[fd12:3456::9]:2222")
    follow.learn(LAB, ["fd12:3456::9"], "stub")
    assert net.verdict("fd12:3456::9", 2222) == "drop"


def test_a_denial_after_the_name_followed_there_closes_it(tmp_path):
    net = Network(tmp_path)
    broker = rt.ApprovalBroker(tmp_path / "approvals", net.network, timeout=2)
    follow = rt.NameFollow(net.network, explicit=(LAB,), tcp={LAB: {2222}},
                           hosts_file=hosts(tmp_path, {LAB: [LAB_PIN]}), broker=broker)
    follow.learn(LAB, LAB_MORE, "stub")
    assert net.verdict("10.20.0.6", 2222) == "accept"
    deny_for_run(broker, "10.20.0.6", 2222)  # (approvals deny, the SYN gate's question answered "deny")
    stop = threading.Event()
    watcher = threading.Thread(target=follow.watch, args=(stop, 0.02), daemon=True)
    watcher.start()
    try:
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and net.verdict("10.20.0.6", 2222) != "drop":
            time.sleep(0.02)
    finally:
        stop.set()
        watcher.join(2)
    assert net.verdict("10.20.0.6", 2222) == "drop" and not rt.allowed_destination(net.allow(), "10.20.0.6", 2222)
    assert "10.20.0.6" not in follow.learned[LAB] and net.verdict("10.20.0.7", 2222) == "accept"
    assert ("10.20.0.6", 2222) not in net.network.followed


def test_the_gates_refusals_take_a_followed_pair_back_at_once(tmp_path):
    applied = []
    network = rt.RuntimeNetwork({"https": [], "nets": [], "tcp": [], "loopback": []}, tmp_path / "allow.json",
                                applied.append)
    network.gated = True
    follow = rt.NameFollow(network, explicit=(LAB,), tcp={LAB: {2222}}, hosts_file=hosts(tmp_path, {LAB: [LAB_PIN]}))
    follow.learn(LAB, ["10.20.0.6", "10.20.0.7"], "stub")
    assert network.allows("10.20.0.6", 2222)
    assert network.set_refused([("10.20.0.6", 2222)]) is True  # (SynWatch: the human denied it)
    assert not network.allows("10.20.0.6", 2222) and network.allows("10.20.0.7", 2222)
    assert ("10.20.0.6", 2222) not in network.followed
    assert follow.learn(LAB, ["10.20.0.6"], "stub") == [] and not network.allows("10.20.0.6", 2222)


def test_without_this_hosts_resolver_only_what_was_learned_counts(tmp_path):
    net = Network(tmp_path)
    follow = follow_for(tmp_path, net.network)  # (--ask off: no launcher answers lookups)
    assert follow.claim({"address": "10.20.0.6", "port": 2222}) is None
    follow.learn(LAB, ["10.20.0.6"], "stub")
    assert follow.claim({"address": "10.20.0.6", "port": 2222}) == LAB


def test_claims_are_bounded_and_rank_the_hinted_and_near_names_first(tmp_path, monkeypatch):
    monkeypatch.setattr(rt, "FOLLOW_CLAIM_NAMES", 2)
    net = Network(tmp_path)
    follow = follow_for(tmp_path, net.network, tcp={LAB: {2222}, "a.example": {2222}, "z.example": {2222}})
    assert follow.candidates("10.20.0.200", 2222) == [LAB, "a.example"]  # (near its pin, then by name)
    assert follow.candidates("10.20.0.200", 2222, hints=["z.example"])[0] == "z.example"


def test_the_runs_follow_names_come_from_its_configuration(tmp_path):
    network = rt.RuntimeNetwork({}, None, lambda script: None)
    follow = rt.NameFollow.from_config({"address_by_name": "follow", "follow": {
        "explicit": ["Lab.Example."], "tcp": {"lab.example": [22, 2222]}, "own": ["10.0.2.0/24"]}}, network,
        proc=tmp_path, broker="the broker")
    assert network.follow is follow and follow.explicit == {LAB} and follow.tcp == {LAB: {22, 2222}}
    assert follow.broker == "the broker"  # (its denials hold over following)
    assert ipaddress.ip_network("10.0.2.0/24") in follow.own
    with pytest.raises(ValueError):
        rt.follow_ports({"lab.example": [0]})
    with pytest.raises(ValueError):
        rt.follow_names(["10.0.0.1"])
