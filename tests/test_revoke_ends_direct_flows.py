"""Review of the last 72 hours (2026-12-17), L1: taking a destination back said "a connection open to it now ends too"
(commit 853a6b8aa), true only where the connection proxy carries the agent's TCP (close_revoked). A run started with
--no-proxy lets an established TCP flow pass its firewall (`ct state established meta l4proto tcp accept`), so its open
connection lived on. Now the supervisor deletes the conntrack entries of the run's TCP flows to what the revoke took
back (ctnetlink, in the sandbox's own network namespace) and the firewall answers the flow's next packet, no longer
allowed, with a reset: the connection ends there too. Where the kernel refuses that, the revoke says so."""
import errno
import importlib.util
import ipaddress
import socket
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_revoke_ends_flows", ROOT / "sandbox/agent_sandbox.py")
s = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s)
rt = s.RUNTIME

GET, DELETE = (1 << 8) | 1, (1 << 8) | 2


def attribute(kind, value):
    return struct.pack("=HH", 4 + len(value), kind) + value + b"\0" * (-len(value) % 4)


def entry(seq, family, source, destination, proto, sport, dport, zone=None):
    """A conntrack entry as the kernel dumps it (IPCTNL_MSG_CT_NEW, nested attributes flagged)."""
    v4 = family == socket.AF_INET
    ip = attribute(1 if v4 else 3, ipaddress.ip_address(source).packed) + \
        attribute(2 if v4 else 4, ipaddress.ip_address(destination).packed)
    ports = attribute(1, bytes([proto])) + attribute(2, struct.pack("!H", sport)) + attribute(3, struct.pack("!H", dport))
    original = attribute(1 | 0x8000, ip) + attribute(2 | 0x8000, ports)
    body = struct.pack("=BBH", family, 0, 0) + attribute(1 | 0x8000, original) + \
        attribute(2 | 0x8000, original) + attribute(3, struct.pack("!I", 0x8e)) + \
        (attribute(18, struct.pack("!H", zone)) if zone is not None else b"")
    return struct.pack("=IHHII", 16 + len(body), 1 << 8, 2, seq, 0) + body


def done(seq):
    return struct.pack("=IHHII", 20, 3, 2, seq, 0) + struct.pack("=i", 0)


def error(seq, code):
    return struct.pack("=IHHII", 36, 2, 0, seq, 0) + struct.pack("=i", -code) + b"\0" * 16


class Kernel:
    """A netlink socket of NETLINK_NETFILTER: dumps ENTRIES, answers a delete with an acknowledgement (or GONE's
    errno for a flow that ended meanwhile)."""

    def __init__(self, entries, gone=None):
        self.entries, self.gone, self.sent, self.queue, self.closed = entries, gone, [], [], False

    def settimeout(self, seconds):
        pass

    def bind(self, address):
        pass

    def send(self, data):
        length, kind, flags, seq, _ = struct.unpack_from("=IHHII", data)
        self.sent.append((kind, flags, data[16:length]))
        if kind == GET:
            dump = b"".join(make(seq) for make in self.entries)
            self.queue += [dump, done(seq)]
        else:
            self.queue.append(error(seq, self.gone if self.gone and len(self.sent) == 2 else 0))
        return len(data)

    def recv(self, size):
        return self.queue.pop(0)

    def close(self):
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def deleted(kernel):
    """(family, destination, port) of every delete request the kernel got."""
    found = []
    for kind, _, payload in kernel.sent:
        if kind != DELETE:
            continue
        flow = rt.conntrack_tcp_flow(payload)
        found.append((payload[0], str(flow[1]), flow[2]))
    return found


def test_the_flows_to_what_was_taken_back_are_deleted_and_no_other():
    entries = [
        lambda seq: entry(seq, socket.AF_INET, "10.0.2.15", "203.0.113.5", 6, 40000, 8443),  # the pair taken back
        lambda seq: entry(seq, socket.AF_INET, "10.0.2.15", "203.0.113.5", 6, 40001, 443),  # same address, other port
        lambda seq: entry(seq, socket.AF_INET, "10.0.2.15", "203.0.113.5", 17, 40002, 8443),  # UDP: judged per packet
        lambda seq: entry(seq, socket.AF_INET, "10.0.2.15", "198.51.100.77", 6, 40003, 25),  # in a network taken back
        lambda seq: entry(seq, socket.AF_INET6, "fd00::15", "2001:db8::9", 6, 40004, 443, zone=0),  # HTTPS taken back
        lambda seq: entry(seq, socket.AF_INET6, "fd00::15", "2001:db8::9", 6, 40005, 80),  # HTTPS only: port 443
        lambda seq: entry(seq, socket.AF_INET, "10.0.2.15", "192.0.2.1", 6, 40006, 8443),  # never taken back
    ]
    kernel = Kernel(entries)
    gone = {"nets": {"198.51.100.0/24"}, "https": {"2001:db8::9/128"}, "tcp": {("203.0.113.5", 8443)}}
    assert rt.end_tcp_flows(gone, lambda: kernel) == 3
    assert kernel.sent[0][0] == GET and kernel.sent[0][1] & 0x300 == 0x300, "one dump of every family"
    assert kernel.sent[0][2][0] == socket.AF_UNSPEC
    assert deleted(kernel) == [(socket.AF_INET, "203.0.113.5", 8443), (socket.AF_INET, "198.51.100.77", 25),
                               (socket.AF_INET6, "2001:db8::9", 443)]
    assert all(flags & 0x5 == 0x5 for kind, flags, _ in kernel.sent[1:]), "each delete acknowledged"
    zoned = kernel.sent[3][2]
    assert rt.netlink_attributes(zoned[4:]).get(18) == struct.pack("!H", 0), "the entry's zone goes with its tuple"
    assert kernel.closed


def test_a_flow_that_ended_meanwhile_is_no_failure():
    kernel = Kernel([lambda seq: entry(seq, socket.AF_INET, "10.0.2.15", "203.0.113.5", 6, 40000, 8443)],
                    gone=errno.ENOENT)
    assert rt.end_tcp_flows({"tcp": {("203.0.113.5", 8443)}}, lambda: kernel) == 0


def test_a_kernel_that_refuses_says_why():
    kernel = Kernel([lambda seq: entry(seq, socket.AF_INET, "10.0.2.15", "203.0.113.5", 6, 40000, 8443)],
                    gone=errno.EPERM)
    try:
        rt.end_tcp_flows({"tcp": {("203.0.113.5", 8443)}}, lambda: kernel)
    except OSError as exc:
        assert exc.errno == errno.EPERM
    else:
        raise AssertionError("a refused delete is an error")


def network(proxied):
    found = rt.RuntimeNetwork({}, None, lambda script: None)
    found.proxied = proxied
    found.ended = []
    found.end_flows = lambda gone: found.ended.append(gone) or 1
    return found


def test_a_revoke_without_the_proxy_ends_the_open_flows_to_what_it_took_back():
    net = network(False)
    net.change({"op": "allow", "tcp": [["203.0.113.5", 8443]], "nets": ["198.51.100.0/24"]})
    assert net.ended == [], "an allow ends nothing"
    shown = net.change({"op": "revoke", "tcp": [["203.0.113.5", 8443]]})
    assert net.ended == [{"nets": set(), "https": set(), "tcp": {("203.0.113.5", 8443)}}]
    assert "open_kept" not in shown
    net.change({"op": "revoke", "tcp": [["192.0.2.1", 22]]})
    assert len(net.ended) == 1, "nothing taken back that was given: nothing to end"


def test_with_the_proxy_the_proxy_ends_them():
    net = network(True)
    net.change({"op": "allow", "tcp": [["203.0.113.5", 8443]]})
    net.change({"op": "revoke", "tcp": [["203.0.113.5", 8443]]})
    assert net.ended == []


def test_a_revoke_whose_flows_the_kernel_keeps_says_so_and_still_closes():
    net = network(False)

    def refuse(gone):
        raise OSError(errno.EPROTONOSUPPORT, "Protocol not supported")
    net.end_flows = refuse
    net.change({"op": "allow", "tcp": [["203.0.113.5", 8443]]})
    shown = net.change({"op": "revoke", "tcp": [["203.0.113.5", 8443]]})
    assert shown["tcp"] == [] and "Protocol not supported" in shown["open_kept"]


def test_the_approvals_note_says_what_happened_to_the_open_connection():
    assert rt.connect_revoked_note({"tcp": []}) == \
        "its connections are refused again from now on, and a connection open now ends too"
    note = rt.connect_revoked_note({"tcp": [], "open_kept": "the kernel refused: Operation not permitted"})
    assert note.startswith("its connections are refused again from now on; a connection open now stays open until it "
                           "ends") and "Operation not permitted" in note


def test_the_firewall_without_the_proxy_resets_a_tcp_packet_it_no_longer_tracks():
    """The flow's next packet after its entry was deleted is no SYN: once nothing allows it, a reset ends the agent's
    socket at once (dropped, it would hang for minutes). With the proxy nothing changes."""
    direct = s.firewall_rules(["198.51.100.0/24"], [], log=True, dns=[], tcp=[])
    output = direct.split(" chain output ")[1].split("\n }")[0].splitlines()
    assert output[-1].strip() == rt.FLOW_RESET, output[-3:]
    assert "tcp flags & syn != syn" in rt.FLOW_RESET and rt.FLOW_RESET.endswith("reject with tcp reset")
    proxied = s.firewall_rules(["198.51.100.0/24"], [], log=True, dns=[], tcp=[],
                               proxy={"port": s.PROXY_PORT, "loopback": []})
    assert rt.FLOW_RESET not in proxied
