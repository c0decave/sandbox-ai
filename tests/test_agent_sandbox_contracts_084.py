"""Happy/sad/edge contracts of the launcher and runtime functions 0.2.84 added (the manifest test of
tests/test_agent_sandbox_contracts.py finds them in this file too): the revoke that ends direct TCP flows, and the canary
decision of the pentest presets (canaries=report, user 2026-12-18). Same module objects as there: `s` the launcher,
`rt` the runtime with its parts. The kernel's netlink socket is test_revoke_ends_direct_flows' stand-in."""
import errno
import ipaddress
import socket
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
# The fixtures (scenario, the isolated host) are the contracts file's own.
from test_agent_sandbox_contracts import isolated_host, rt, s, scenario  # noqa: E402,F401
from test_agent_sandbox_contracts_07_load_ssh_key import canary_server  # noqa: E402
from test_revoke_ends_direct_flows import DELETE, GET, Kernel, attribute, entry  # noqa: E402

TAKEN = ("203.0.113.5", 8443)


def flow(seq, destination="203.0.113.5", dport=8443, proto=6, family=socket.AF_INET, zone=None):
    source = "10.0.2.15" if family == socket.AF_INET else "fd00::15"
    return entry(seq, family, source, destination, proto, 40000, dport, zone=zone)


def payload_of(message):
    """The payload (nfgenmsg and attributes) of one netlink MESSAGE."""
    return message[16:struct.unpack_from("=I", message)[0]]


# --- a revoke without the connection proxy ends the open TCP flows (runtime_12, runtime_14) ---------------------------

def test_connect_revoked_note(scenario):
    if scenario == "happy":  # the open connections ended with the revoke
        assert rt.connect_revoked_note({"tcp": [], "open_kept": ""}) == \
            "its connections are refused again from now on, and a connection open now ends too"
    elif scenario == "sad":  # the kernel kept them: said, with why
        note = rt.connect_revoked_note({"open_kept": "the kernel refused: Operation not permitted"})
        assert "stays open until it ends (the kernel refused: Operation not permitted)" in note
    else:  # no network shown at all (a run without a firewall change): the plain note
        assert rt.connect_revoked_note(None) == rt.connect_revoked_note({}) == \
            "its connections are refused again from now on, and a connection open now ends too"


def test_netlink_attribute(scenario):
    if scenario == "happy":  # length, type, the value, padded to 4 bytes
        assert rt.netlink_attribute(3, b"\x01\xbb") == struct.pack("=HH", 6, 3) + b"\x01\xbb\0\0"
    elif scenario == "sad":  # a nested flag stays in the type as given
        assert struct.unpack_from("=HH", rt.netlink_attribute(1 | rt.NLA_F_NESTED, b"abcd")) == (8, 0x8001)
    else:  # an empty value: the header alone
        assert rt.netlink_attribute(7, b"") == struct.pack("=HH", 4, 7)


def test_netlink_attributes(scenario):
    if scenario == "happy":  # nested flag masked off, padding skipped, the first of a type kept
        data = rt.netlink_attribute(1 | rt.NLA_F_NESTED, b"abc") + rt.netlink_attribute(2, b"xy") + \
            rt.netlink_attribute(2, b"zz")
        assert rt.netlink_attributes(data) == {1: b"abc", 2: b"xy"}
    elif scenario == "sad":  # a length past the end, or below the header: reading stops there
        good = rt.netlink_attribute(5, b"ok")
        assert rt.netlink_attributes(good + struct.pack("=HH", 400, 6) + b"short") == {5: b"ok"}
        assert rt.netlink_attributes(struct.pack("=HH", 2, 6) + good) == {}
    else:  # nothing, or less than a header
        assert rt.netlink_attributes(b"") == rt.netlink_attributes(b"\x01\x02") == {}


def test_netlink_messages(scenario):
    if scenario == "happy":  # each message's type, sequence number and payload, in order
        data = flow(7) + struct.pack("=IHHII", 20, rt.NLMSG_DONE, 2, 8, 0) + struct.pack("=i", 0)
        found = list(rt.netlink_messages(data))
        assert [(kind, seq) for kind, seq, _ in found] == [(1 << 8, 7), (rt.NLMSG_DONE, 8)]
        assert found[0][2] == payload_of(flow(7)) and found[1][2] == struct.pack("=i", 0)
    elif scenario == "sad":  # a message that claims more than there is ends the reading
        assert list(rt.netlink_messages(struct.pack("=IHHII", 999, 3, 0, 1, 0) + b"\0" * 8)) == []
    else:  # less than one header: none
        assert list(rt.netlink_messages(b"\0" * 15)) == []


def test_conntrack_tcp_flow(scenario):
    if scenario == "happy":  # an IPv4 and an IPv6 TCP flow: family, destination, port, its tuple and zone
        family, address, port, original, zone = rt.conntrack_tcp_flow(payload_of(flow(1)))
        assert (family, address, port, zone) == (socket.AF_INET, ipaddress.ip_address("203.0.113.5"), 8443, None)
        assert rt.netlink_attributes(original).keys() == {rt.CTA_TUPLE_IP, rt.CTA_TUPLE_PROTO}
        six = rt.conntrack_tcp_flow(payload_of(flow(2, "2001:db8::9", 443, family=socket.AF_INET6, zone=0)))
        assert six[:3] == (socket.AF_INET6, ipaddress.ip_address("2001:db8::9"), 443)
        assert six[4] == struct.pack("!H", 0)
    elif scenario == "sad":  # UDP is judged per packet by the firewall: no flow to end
        assert rt.conntrack_tcp_flow(payload_of(flow(1, proto=17))) is None
    else:  # a family it does not know, a payload without the original tuple, too short a payload
        assert rt.conntrack_tcp_flow(bytes([socket.AF_UNIX]) + payload_of(flow(1))[1:]) is None
        assert rt.conntrack_tcp_flow(struct.pack("=BBH", socket.AF_INET, 0, 0) + attribute(3, b"\0" * 4)) is None
        assert rt.conntrack_tcp_flow(b"\x02") is None


def test_end_tcp_flows(scenario):
    if scenario == "happy":  # the flow to what was taken back is deleted, another one is not
        kernel = Kernel([lambda seq: flow(seq), lambda seq: flow(seq, "192.0.2.1")])
        assert rt.end_tcp_flows({"tcp": {TAKEN}}, lambda: kernel) == 1
        assert [kind for kind, _, _ in kernel.sent] == [GET, DELETE] and kernel.closed
    elif scenario == "sad":  # the kernel refuses the delete: an OSError with its errno, the socket closed
        kernel = Kernel([lambda seq: flow(seq)], gone=errno.EPERM)
        with pytest.raises(OSError) as caught:
            rt.end_tcp_flows({"tcp": {TAKEN}}, lambda: kernel)
        assert caught.value.errno == errno.EPERM and kernel.closed
    else:  # nothing taken back that is open, and a flow that ended meanwhile (ENOENT): none ended, no error
        kernel = Kernel([lambda seq: flow(seq, "192.0.2.1")])
        assert rt.end_tcp_flows({"nets": {"198.51.100.0/24"}}, lambda: kernel) == 0
        assert [kind for kind, _, _ in kernel.sent] == [GET]
        assert rt.end_tcp_flows({"tcp": {TAKEN}}, lambda: Kernel([lambda seq: flow(seq)], gone=errno.ENOENT)) == 0


# --- the canary decision of the pentest presets: canaries=report (runtime, privacy) ---

def deciding(server, decided):
    """SERVER with the run's decisions DECIDED ({KEY: VALUE}) as ProxyServer.decision_scope reads them."""
    server.decision_scope = lambda category, host=None: rt.decide_scope(decided, category, host)
    return server


def test_canary_decided(scenario):
    if scenario == "happy":  # canaries=report (the pentest presets): passes, and the setting that decided is named
        server = deciding(canary_server()[0], {"canaries": "report"})
        assert rt.canary_decided(server, "lab.example") == (False, {"decided": "canaries"})
        server = deciding(canary_server(block=False)[0], {"canaries@lab.example": "block"})
        assert rt.canary_decided(server, "a.lab.example") == (True, {"decided": "canaries@lab.example"})
    elif scenario == "sad":  # a ruleset, the mode or the policy chose on_send: report does not loosen theirs
        server = deciding(canary_server()[0], {"canaries": "report"})
        server.config["canary"]["on_send_by"] = "mode high"
        assert rt.canary_decided(server, "lab.example") == (True, {"held_by": "mode high"})
    else:  # no setting, no host, or a server without decisions: the run's own canary decision
        assert rt.canary_decided(deciding(canary_server()[0], {}), "lab.example") == (True, {})
        assert rt.canary_decided(deciding(canary_server(block=False)[0], {"canaries": "report"}), None) == (False, {})
        assert rt.canary_decided(canary_server()[0], "lab.example") == (True, {})


def test_canary_host(scenario):
    if scenario == "happy":  # the server the proxy verified, in its usual form
        assert rt.canary_host("Lab.Example.", {}, {}) == "lab.example"
        assert rt.canary_host("192.0.2.10:8080", {}, {}) == "192.0.2.10"
    elif scenario == "sad":  # none verified (a Host that names another site): the connection's name, else its address
        assert rt.canary_host(None, {"host": "lab.example"}, {}) == "lab.example"
        assert rt.canary_host(None, {}, {"destination": "[2001:db8::1]:443"}) == "2001:db8::1"
    else:  # nothing to go by
        assert rt.canary_host(None, {}, {}) is None and rt.canary_host("", {}, {"destination": ""}) is None


HELD = {"ok": False, "canary": ["aws"], "message": "this push carries canary tokens; it is refused",
        "without_canary": {"ok": True, "message": "not a public remote"}}


def test_canary_push_decided(scenario):
    if scenario == "happy":  # canaries=report during the run: the checker's verdict without the canary hold, decided named
        server = deciding(canary_server()[0], {"canaries": "report"})
        assert rt.canary_push_decided(server, HELD, "git.example") == {
            "ok": True, "message": "not a public remote", "canary": ["aws"], "canary_decided": "canaries"}
        server = deciding(canary_server(block=False)[0], {"canaries": "block"})
        refused = rt.canary_push_decided(server, {"ok": True, "message": "fine", "canary": ["aws"]}, "git.example")
        assert refused["ok"] is False and "aws" in refused["message"] and refused["canary_decided"] == "canaries"
    elif scenario == "sad":  # the mode held it: canaries=report does not loosen it; the checker's refusal stays
        server = deciding(canary_server()[0], {"canaries": "report"})
        server.config["canary"]["on_send_by"] = "mode high"
        assert rt.canary_push_decided(server, HELD, "git.example") == {k: v for k, v in HELD.items()
                                                                        if k != "without_canary"}
    else:  # no canary in the push, or nothing decided during the run: the verdict as the checker gave it
        server = deciding(canary_server()[0], {})
        assert rt.canary_push_decided(server, {"ok": True, "message": "x"}, "git.example") == {"ok": True, "message": "x"}
        assert rt.canary_push_decided(server, HELD, "git.example")["ok"] is False


# --- which call of the firewall nft refused (runtime_03: firewall_refused names it) ---

def test_firewall_call_part(scenario):
    if scenario == "happy":  # the addresses of the sets a call fills, with how many elements; more than four: " ..."
        call = ("add element inet sandbox start_https6 { 2001:db8::1, 2001:db8::2 }\n"
                "add element inet sandbox start_https4 { 192.0.2.1 }\n")
        assert rt.firewall_call_part(call) == "the addresses of start_https6, start_https4 (3 elements)"
        many = "".join(f"add element inet sandbox set{i} {{ 192.0.2.{i} }}\n" for i in range(6))
        assert rt.firewall_call_part(many) == "the addresses of set0, set1, set2, set3 ... (6 elements)"
    elif scenario == "sad":  # the table's own call: named as the table, with the elements that came with it, if any
        table = "table inet sandbox {\n  chain output {\n  }\n}\n"
        assert rt.firewall_call_part(table) == "the table"
        assert rt.firewall_call_part(table + "add element inet sandbox s { 192.0.2.1, 192.0.2.2 }\n") == \
            "the table and 2 elements"
    else:  # neither a table nor elements (a flush, a rule; a cut-off element line): its non-empty lines counted
        assert rt.firewall_call_part("flush set inet sandbox s\n\nadd rule inet sandbox output accept\n") == "2 lines"
        assert rt.firewall_call_part("add element inet\n") == "1 lines"
        assert rt.firewall_call_part("") == "0 lines"
