"""Happy/sad/edge contracts of the launcher and runtime functions 0.2.84 added (the manifest test of
tests/test_agent_sandbox_contracts.py finds them in this file too): the revoke that ends direct TCP flows, and the canary
decision of the pentest presets (canaries=report, user 2026-12-18). Same module objects as there: `s` the launcher,
`rt` the runtime with its parts. The kernel's netlink socket is test_revoke_ends_direct_flows' stand-in."""
import errno
import json
import os
import ipaddress
import socket
import struct
import sys
import time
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


def test_profile_everything(scenario):
    def profile(**more):
        return rt.profile_check({"format": rt.PROFILE_FORMAT, "version": rt.PROFILE_VERSION, "name": "lab-all",
                                 "decide": {}, **more})
    if scenario == "happy":  # "all" with an empty scope: every host, now; its name is the answer
        assert rt.profile_everything(profile(all=True, scope=[]), "app.example") == "lab-all"
        assert rt.profile_everything(profile(all=True, scope=["192.0.2.0/24"]), "other.example", "192.0.2.7") \
            == "lab-all"  # (bare hosts: the proxy server strips the port first)
    elif scenario == "sad":  # no profile, a profile without "all", a host outside its scope, a closed window
        assert rt.profile_everything(None, "app.example") is None
        assert rt.profile_everything(profile(scope=[]), "app.example") is None
        assert rt.profile_everything(profile(all=True, scope=["*.example.org"]), "app.example") is None
        assert rt.profile_everything(profile(all=True, scope=[], window={"from": "2001-01-01T00:00:00+00:00",
                                                                        "until": "2001-01-02T00:00:00+00:00"}),
                                       "app.example") is None
    else:  # no host to judge (empty names): nothing lifted
        assert rt.profile_everything(profile(all=True, scope=[]), "", None) is None
        assert rt.profile_everything(profile(all=True, scope=[])) is None


def test_service_ended(scenario, tmp_path):
    ended = tmp_path / rt.SERVICES_ENDED
    if scenario == "happy":  # the launcher found ARTEX ended: its exit and saved log
        ended.write_text(json.dumps({"artex": {"exit": 3, "log": "/logs/service-artex.log"}}))
        assert rt.service_ended(tmp_path, "artex") == {"exit": 3, "log": "/logs/service-artex.log"}
    elif scenario == "sad":  # no file, a damaged one, another service's entry only
        assert rt.service_ended(tmp_path, "artex") is None
        ended.write_text("{not json")
        assert rt.service_ended(tmp_path, "artex") is None
        ended.write_text(json.dumps({"browser": {"exit": 1}}))
        assert rt.service_ended(tmp_path, "artex") is None
    else:  # a file of another shape: a list, an entry that is no object
        ended.write_text("[]")
        assert rt.service_ended(tmp_path, "artex") is None
        ended.write_text(json.dumps({"artex": "ended"}))
        assert rt.service_ended(tmp_path, "artex") is None


def test_wire_head(scenario, monkeypatch):
    monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", False)
    head = b"POST /x HTTP/1.1\r\nHost: api.example\r\nX-Key: sekret-value\r\nx-dup: 1\r\nx-dup: 2\r\n\r\n"
    if scenario == "happy":  # byte for byte (order, spelling, duplicates), the blank line left to the view
        assert rt.wire_head(head) == (head[:-4].decode("latin-1"), [])
    elif scenario == "sad":  # a credential the proxy put in: stars of the same length, its header named
        text, names = rt.wire_head(head, secrets=(b"sekret-value",))
        assert "X-Key: ************" in text and "sekret-value" not in text and names == ["X-Key"]
    else:  # a too short "secret" is not masked; bytes outside ASCII stay one character each
        text, names = rt.wire_head(b"GET /\xe4 HTTP/1.1\r\nA: b\r\n", secrets=(b"b",))
        assert text == "GET /\xe4 HTTP/1.1\r\nA: b\r\n" and names == []


def test_wire_record(scenario, monkeypatch):
    monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", False)
    head = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n"
    if scenario == "happy":  # the head, what of the body the record kept
        assert rt.wire_record(head, kept=2) == {"head": "HTTP/1.1 200 OK\r\nContent-Length: 2", "kept": 2}
    elif scenario == "sad":  # a masked credential is named
        found = rt.wire_record(b"GET / HTTP/1.1\r\nAuthorization: Bearer tok-1234\r\n\r\n", secrets=(b"tok-1234",))
        assert found["masked"] == ["Authorization"] and "tok-1234" not in found["head"]
    else:  # interim 1xx heads, at most 8 of them
        found = rt.wire_record(head, interim=[b"HTTP/1.1 100 Continue\r\n\r\n"] * 10)
        assert found["interim"] == ["HTTP/1.1 100 Continue"] * 8 and "kept" not in found


# --- ARTEX beside the agent (review round 3 of 0.2.84): its placeholder's paths, its entries, its socket's owner ---

ARTEX_LLM = {"name": "gpu", "placeholder": "sandbox-ai-artex-llm-key-placeholder", "artex": True}
AGENT_LLM = {"name": "gpu", "placeholder": "sandbox-ai-llm-key-placeholder"}


def test_artex_llm_path(scenario):
    if scenario == "happy":  # its inference calls, with or without /v1, below the prefix
        assert rt.artex_llm_path("/v1/chat/completions") and rt.artex_llm_path("/team/v1/models", "/team")
        assert rt.artex_llm_path("/responses") and rt.artex_llm_path("/v1/messages/")
    elif scenario == "sad":  # another API of the server, or outside the prefix
        assert not rt.artex_llm_path("/v1/files") and not rt.artex_llm_path("/v1/chat/completions/x")
        assert not rt.artex_llm_path("/other/v1/models", "/team") and not rt.artex_llm_path("/team", "/team")
    else:  # nothing, a query, a prefix that is a mere start of a segment
        assert not rt.artex_llm_path("") and not rt.artex_llm_path(None)
        assert rt.artex_llm_path("/v1/models?x=1") and not rt.artex_llm_path("/teamx/v1/models", "/team")


def test_llm_entries_for(scenario):
    entries = [AGENT_LLM, ARTEX_LLM]
    if scenario == "happy":  # ARTEX's placeholder: its entry only; the agent's: the agent's only
        assert rt.llm_entries_for(entries, [("Authorization", f"Bearer {ARTEX_LLM['placeholder']}")]) == [ARTEX_LLM]
        assert rt.llm_entries_for(entries, [("x-api-key", AGENT_LLM["placeholder"])]) == [AGENT_LLM]
    elif scenario == "sad":  # ARTEX's connection: its entry whatever it sends; without one (no --llm) none
        assert rt.llm_entries_for(entries, [("Authorization", f"Bearer {AGENT_LLM['placeholder']}")], True) == \
            [ARTEX_LLM]
        assert rt.llm_entries_for([AGENT_LLM], [], artex=True) == [] and rt.llm_entries_for(None, [], True) == []
    else:  # the placeholder outside a credential header counts for nothing; no ARTEX: every entry as before
        assert rt.llm_entries_for(entries, [("X-Note", ARTEX_LLM["placeholder"])]) == [AGENT_LLM]
        assert rt.llm_entries_for([AGENT_LLM], None) == [AGENT_LLM]


def test_socket_owner_uid(scenario, tmp_path):
    (tmp_path / "net").mkdir()
    header = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"
    row = "   0: 0F02000A:9C40 0100007F:3A99 01 00000000:00000000 00:00000000 00000000  1000        0 4242 1\n"
    if scenario == "happy":  # 10.0.2.15:40000 to 127.0.0.1:15001: uid 1000
        (tmp_path / "net" / "tcp").write_text(header + row)
        assert rt.socket_owner_uid(("10.0.2.15", 40000), [("127.0.0.1", 15001)], proc=tmp_path) == 1000
        assert rt.socket_owner_uid(("::ffff:10.0.2.15", 40000, 0, 0), [("127.0.0.1", 15001)], proc=tmp_path) == 1000
    elif scenario == "sad":  # another remote end, another local port, no table at all
        (tmp_path / "net" / "tcp").write_text(header + row)
        assert rt.socket_owner_uid(("10.0.2.15", 40000), [("127.0.0.1", 1)], proc=tmp_path) is None
        assert rt.socket_owner_uid(("10.0.2.15", 40001), [("127.0.0.1", 15001)], proc=tmp_path) is None
        assert rt.socket_owner_uid(("10.0.2.15", 40000), [("127.0.0.1", 15001)], proc=tmp_path / "none") is None
    else:  # a malformed line is skipped, an address that is none is None
        (tmp_path / "net" / "tcp").write_text(header + "   1: garbage\n" + row)
        assert rt.socket_owner_uid(("10.0.2.15", 40000), [("127.0.0.1", 15001)], proc=tmp_path) == 1000
        assert rt.socket_owner_uid(("not-an-address", 1), [("127.0.0.1", 15001)], proc=tmp_path) is None


# --- ARTEX review round 2: the targets' TLS (runtime_05, runtime_11) ---------------------------------------------------

def test_address_matches(scenario):
    if scenario == "happy":  # the same address in any form: IPv6 in brackets, written out, IPv4 mapped
        assert rt.address_matches("127.0.0.1", ["example.test", "127.0.0.1"])
        assert rt.address_matches("2001:db8::1", ["[2001:db8:0:0:0:0:0:1]"])
        assert rt.address_matches("192.0.2.7", ["::ffff:192.0.2.7"])
    elif scenario == "sad":  # another address, a name, a wildcard, a network: never
        assert not rt.address_matches("192.0.2.7", ["192.0.2.8", "*.example.test", "192.0.2.0/24", "example.test"])
    else:  # no address at all, junk, no patterns
        assert not rt.address_matches(None, ["127.0.0.1"]) and not rt.address_matches("x", ["x"])
        assert not rt.address_matches("127.0.0.1", [])


# --- ARTEX: the run's session CA in its container (artex_runtime.py, artex.py) -----------------------------------------

def _artex_module(name, relative):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parents[1] / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


artex_rt = _artex_module("artex_runtime_contracts_084", "sandbox/artex_runtime.py")
artex_mod = _artex_module("artex_contracts_084", "sandbox/artex.py")
# A CA whose subject OpenSSL canonicalises (two spaces, leading and trailing ones): `openssl x509 -hash` says f4c1f6c7.
CONTRACT_CA = b"""-----BEGIN CERTIFICATE-----
MIIBszCCAVmgAwIBAgIUXnlzJwwuD3KU3v6ZOedzXxRoM5UwCgYIKoZIzj0EAwIw
LjEUMBIGA1UECgwLU2FuZGJveCAgQUkxFjAUBgNVBAMMDSBDb250cmFjdCBDQSAw
IBcNMjYxMjE5MTQwNzU0WhgPMjEyNjExMjUxNDA3NTRaMC4xFDASBgNVBAoMC1Nh
bmRib3ggIEFJMRYwFAYDVQQDDA0gQ29udHJhY3QgQ0EgMFkwEwYHKoZIzj0CAQYI
KoZIzj0DAQcDQgAEQ1gdvHxMSB9PnXdU9KvzFFOX65iiU0jHmMTFimw92rFH5pUl
FlLX46vwNHcpDREANldgtD/es9N37JWqgUnERqNTMFEwHQYDVR0OBBYEFNm7oO52
rTed1RW5e1LwHiCS2H6KMB8GA1UdIwQYMBaAFNm7oO52rTed1RW5e1LwHiCS2H6K
MA8GA1UdEwEB/wQFMAMBAf8wCgYIKoZIzj0EAwIDSAAwRQIgCui7ywGbXeOpdaJB
zwFq5Oz5+qkVDqkUc6PxrTmT4MsCIQDS/PlXIQMzR3ZsPgqi0y5ogY4o1AMt4RyD
figPz7NTRA==
-----END CERTIFICATE-----
"""
CONTRACT_HASH = "f4c1f6c7"


def test_der_items(scenario):
    if scenario == "happy":  # two items, the long form of a length too
        long = bytes([0x04, 0x81, 0x80]) + b"x" * 0x80
        assert artex_rt.der_items(b"\x02\x01\x05" + long) == [(0x02, b"\x02\x01\x05", b"\x05"), (0x04, long, b"x" * 0x80)]
    elif scenario == "sad":  # cut short, a length past the end, a multi-byte tag
        for junk in (b"\x30", b"\x30\x05ab", b"\x1f\x01\x00", b"\x30\x85\x00\x00\x00\x00\x01"):
            with pytest.raises(ValueError):
                artex_rt.der_items(junk)
    else:  # nothing: no items; a window of the data only
        assert artex_rt.der_items(b"") == []
        assert artex_rt.der_items(b"\xff\x02\x01\x05\xff", 1, 4) == [(0x02, b"\x02\x01\x05", b"\x05")]


def test_der(scenario):
    if scenario == "happy":
        assert artex_rt.der(0x0c, b"ab") == b"\x0c\x02ab"
    elif scenario == "sad":  # 128 bytes and more: the long form
        assert artex_rt.der(0x04, b"x" * 200)[:3] == b"\x04\x81\xc8"
    else:
        assert artex_rt.der(0x05, b"") == b"\x05\x00" and artex_rt.der(0x04, b"x" * 300)[:4] == b"\x04\x82\x01\x2c"


def test_canonical_value(scenario):
    if scenario == "happy":  # trimmed, one space, lowercase, a UTF8String
        assert artex_rt.canonical_value(0x13, b"  Sandbox \t AI  ") == b"\x0c\x0asandbox ai"
    elif scenario == "sad":  # not a string type: as it is
        assert artex_rt.canonical_value(0x02, b"\x05") == b"\x02\x01\x05"
    else:  # BMPString to UTF-8, non-ASCII kept as it is; only white space: empty
        assert artex_rt.canonical_value(0x1e, "Ä B".encode("utf-16-be")) == b"\x0c\x04" + "Ä b".encode()
        assert artex_rt.canonical_value(0x0c, b" \t ") == b"\x0c\x00"


def test_certificate_der(scenario):
    if scenario == "happy":
        assert artex_rt.certificate_der(CONTRACT_CA)[:2] == b"\x30\x82"
    elif scenario == "sad":  # no PEM, an empty one, not base64
        for junk in (b"cert", b"-----BEGIN CERTIFICATE-----\n-----END CERTIFICATE-----", b"-----BEGIN CERTIFICATE-----\n"
                     b"!!\n-----END CERTIFICATE-----"):
            with pytest.raises(ValueError):
                artex_rt.certificate_der(junk)
    else:  # text, with something before it: the first certificate
        assert artex_rt.certificate_der("note\n" + CONTRACT_CA.decode()) == artex_rt.certificate_der(CONTRACT_CA)


def test_subject_hash(scenario):
    if scenario == "happy":
        assert artex_rt.subject_hash(CONTRACT_CA) == CONTRACT_HASH
    elif scenario == "sad":  # base64 of something that is no certificate
        with pytest.raises(ValueError):
            artex_rt.subject_hash(b"-----BEGIN CERTIFICATE-----\nAgEF\n-----END CERTIFICATE-----\n")
    else:  # a second certificate after it does not count
        assert artex_rt.subject_hash(CONTRACT_CA + b"junk\n" + CONTRACT_CA) == CONTRACT_HASH


def test_trust_store(scenario, tmp_path):
    (tmp_path / "ca").mkdir()
    (tmp_path / "ca" / "ca.pem").write_bytes(CONTRACT_CA)
    (tmp_path / "system.crt").write_bytes(b"SYSTEM")
    if scenario == "happy":  # the system's, then the run's
        bundle = artex_rt.trust_store(tmp_path / "ca", tmp_path / "t", tmp_path / "system.crt")
        assert bundle == tmp_path / "t" / "ca-bundle.pem" and bundle.read_bytes() == b"SYSTEM\n" + CONTRACT_CA
    elif scenario == "sad":  # no run's CA: none
        assert artex_rt.trust_store(tmp_path / "none", tmp_path / "t", tmp_path / "system.crt") is None
        assert not (tmp_path / "t").exists()
    else:  # no system bundle: the run's alone; made again: replaced
        artex_rt.trust_store(tmp_path / "ca", tmp_path / "t", tmp_path / "system.crt")
        bundle = artex_rt.trust_store(tmp_path / "ca", tmp_path / "t", tmp_path / "none")
        assert bundle.read_bytes() == CONTRACT_CA and [p.name for p in (tmp_path / "t").iterdir()] == ["ca-bundle.pem"]


def test_write_shared(scenario, tmp_path):
    (tmp_path / "w").mkdir()
    path = tmp_path / "w" / "f"
    if scenario == "happy":
        artex_mod.write_shared(path, b"x")
        assert path.read_bytes() == b"x" and path.stat().st_mode & 0o777 == 0o644
    elif scenario == "sad":  # no folder: OSError
        with pytest.raises(OSError):
            artex_mod.write_shared(tmp_path / "none" / "f", b"x")
    else:  # replaced whole, no temporary file left
        artex_mod.write_shared(path, b"long text")
        artex_mod.write_shared(path, b"")
        assert path.read_bytes() == b"" and [p.name for p in path.parent.iterdir()] == ["f"]


def test_trust_files(scenario, tmp_path):
    ca, policy = tmp_path / "artex-ca", tmp_path / "artex-policy"
    if scenario == "happy":  # ca.pem, its hash link, Chromium's policy
        assert artex_mod.trust_files(CONTRACT_CA, ca, policy) == (ca, policy)
        assert sorted(p.name for p in ca.iterdir()) == ["ca.pem", f"{CONTRACT_HASH}.0"]
        assert json.loads((policy / artex_mod.POLICY_FILE).read_text())["CACertificates"][0].startswith("MIIB")
    elif scenario == "sad":  # no certificate: ca.pem as given, no link, no policy
        assert artex_mod.trust_files(b"junk", ca, policy) == (ca, None) and not policy.exists()
        assert [p.name for p in ca.iterdir()] == ["ca.pem"]
    else:  # a link of an earlier CA goes
        ca.mkdir()
        (ca / "0badc0de.0").write_text("old")
        artex_mod.trust_files(CONTRACT_CA, ca, policy)
        assert not (ca / "0badc0de.0").exists() and (ca / f"{CONTRACT_HASH}.0").read_bytes() == CONTRACT_CA


# --- dial first: a connect scan sees each allowed port's own state (review of ARTEX r2, finding 1) -------------------

def test_gate_lines(scenario):
    if scenario == "happy":  # an address range and an address and port: dialed first; an allowed name's HTTPS: at once
        lines = rt.gate_lines([("gate", False)], probe=True)
        assert any(line.endswith("@gate_nets4 jump probe") for line in lines)
        assert any(line.endswith("@gate_tcp6 jump probe") for line in lines)
        assert any("@gate_https4" in line and line.endswith("accept") for line in lines)
        assert lines.index(next(line for line in lines if "@gate_https4" in line)) < \
            lines.index(next(line for line in lines if "@gate_nets4" in line))
    elif scenario == "sad":  # without dial first: every match accepted, as gate_matches has them
        assert rt.gate_lines([("gate", False)], ports=[8080]) == \
            [f"{match} accept" for match in rt.gate_matches([("gate", False)], ports=[8080])]
        with pytest.raises(KeyError):
            rt.gate_lines([("no such source", False)], probe=True)
    else:  # every destination allowed: dialed first, after the names' HTTPS and the host's ports
        lines = rt.gate_lines([("start", True)], allow_all=True, ports=[8080], probe=True)
        assert lines[-1] == "jump probe" and any("proto-dst { 8080 }" in line and line.endswith("accept")
                                                 for line in lines)
        assert any("@start_dns4" in line and line.endswith("accept") for line in lines)


def test_probe_script(scenario):
    if scenario == "happy":  # out of the other sets, into its own with its time
        text = rt.probe_script([("198.51.100.7", 22, "closed")])
        assert text.splitlines()[-1] == "add element inet agent_sandbox probe_closed4 { 198.51.100.7 . 6 . 22 timeout 30s }"
        assert "delete element inet agent_sandbox probe_open4 { 198.51.100.7 . 6 . 22 }" in text
    elif scenario == "sad":  # no answer, no port, no address: refused before nft sees it
        for bad in ([("198.51.100.7", 22, "filtered")], [("198.51.100.7", 0, "open")], [("x", 22, "open")]):
            with pytest.raises(ValueError):
                rt.probe_script(bad)
    else:  # nothing: nothing to do; an IPv6 address in the sets of IPv6
        assert rt.probe_script([]) == ""
        assert "probe_unreachable6 { 2001:db8::1 . 6 . 80 timeout 30s }" in \
            rt.probe_script([("2001:db8::1", 80, "unreachable")])


# --- ARTEX never reaches the agent's browser's control port (review of ARTEX r2: the pod's loopback) -------------------

def test_refused_loopback(scenario):
    if scenario == "happy":  # a user and a port: as they are
        assert s.refused_loopback([(1000, 9222)]) == [(1000, 9222)]
    elif scenario == "sad":  # anything but two whole numbers in range never reaches a rule
        for bad in ([("1000", 9222)], [(1000, 0)], [(-1, 9222)], [(True, 9222)], [(1000, 70000)]):
            with pytest.raises(ValueError):
                s.refused_loopback(bad)
    else:  # nothing: no rule
        assert s.refused_loopback(()) == [] and s.refused_loopback(None) == []


def test_loopback_refused(scenario):
    import argparse
    artex = s.load_artex_module()
    a = argparse.Namespace(artex_container={"name": "artex"}, browser="chromium", browser_control="agent")
    if scenario == "happy":  # ARTEX and a browser the agent drives: its control port, for ARTEX's user
        assert artex.loopback_refused(a, s) == [(1000, 9222)]
    elif scenario == "sad":  # no ARTEX: nothing refused
        assert artex.loopback_refused(argparse.Namespace(browser="chromium", browser_control="both"), s) == []
    else:  # a browser only the human uses has no control port; no browser at all
        assert artex.loopback_refused(argparse.Namespace(**{**vars(a), "browser_control": None}), s) == []
        assert artex.loopback_refused(argparse.Namespace(**{**vars(a), "browser": None}), s) == []


# --- an --allow range that holds an address of this computer is said at the start (review of ARTEX r2) -----------------

def test_host_addresses(scenario, tmp_path):
    fib, six = tmp_path / "fib_trie", tmp_path / "if_inet6"
    if scenario == "happy":  # the LOCAL /32 entries and the IPv6 addresses
        fib.write_text("  |-- 192.0.2.10\n     /32 host LOCAL\n  |-- 192.0.2.0\n     /24 link UNICAST\n")
        six.write_text("20010db8000000000000000000000001 02 40 00 82   eth0\n")
        assert s.host_addresses((fib, six)) == ["192.0.2.10", "2001:db8::1"]
    elif scenario == "sad":  # neither file nor ifconfig: nothing known
        def missing(argv, **kwargs):
            raise FileNotFoundError(argv[0])
        assert s.host_addresses((tmp_path / "x", tmp_path / "y"), run=missing) == []
    else:  # only loopback and link-local: none of them counts
        fib.write_text("  |-- 127.0.0.1\n     /32 host LOCAL\n")
        six.write_text("00000000000000000000000000000001 01 80 10 80 lo\nfe800000000000000000000000000001 02 40 20 80 e\n")
        assert s.host_addresses((fib, six)) == []


def test_warn_own_addresses(scenario):
    import argparse
    said = []
    if scenario == "happy":  # the range and the address, once per address
        s.warn_own_addresses(argparse.Namespace(allow=["192.0.2.0/24"]), ["192.0.2.10"], warn=said.append)
        assert len(said) == 1 and "192.0.2.0/24 holds 192.0.2.10" in said[0]
    elif scenario == "sad":  # an address outside every range, another IP version: nothing said
        s.warn_own_addresses(argparse.Namespace(allow=["192.0.2.0/24"]), ["198.51.100.1", "2001:db8::1"],
                             warn=said.append)
        assert said == []
    else:  # no --allow at all: this computer's addresses are not even read
        s.warn_own_addresses(argparse.Namespace(allow=[]), None, warn=said.append)
        assert said == []


# --- dial first never holds --llm's server, and is off behind Tor (CI 13) ----------------------------------------------

def test_dial_first_named(scenario):
    if scenario == "happy":  # every address of the server on its port
        assert rt.dial_first_named([{"addresses": ["10.0.0.5", "2001:db8::5"], "port": 11434}]) == \
            [("10.0.0.5", 11434), ("2001:db8::5", 11434)]
    elif scenario == "sad":  # no port, no address, not a list: nothing
        assert rt.dial_first_named([{"addresses": ["10.0.0.5"]}, {"addresses": ["x"], "port": 1}, "y"]) == []
        assert rt.dial_first_named("nonsense") == []
    else:  # the loopback (a host port: never through the proxy's dial), and the same pair twice: once
        assert rt.dial_first_named([{"addresses": ["127.0.0.1", "10.0.0.5", "10.0.0.5"], "port": 8000}]) == \
            [("10.0.0.5", 8000)]


def test_probe_named(scenario):
    if scenario == "happy":  # into the open set of its version, for good (no timeout)
        assert rt.probe_named([("10.0.0.5", 11434)]) == \
            "add element inet agent_sandbox probe_open4 { 10.0.0.5 . 6 . 11434 }\n"
    elif scenario == "sad":  # not an address: refused before nft sees it
        with pytest.raises(ValueError):
            rt.probe_named([("x", 1)])
    else:  # nothing named: nothing to do; IPv6 into the set of IPv6
        assert rt.probe_named([]) == "" and "probe_open6 { 2001:db8::5 . 6 . 22 }" in rt.probe_named([("2001:db8::5", 22)])


def test_llm_named(scenario):
    import argparse
    if scenario == "happy":  # the server's addresses on its port (the store's endpoint, as the start selected it)
        a = argparse.Namespace(llm="gpu", llm_addresses=["10.0.0.5"])
        found = {"parsed": {"address": "10.0.0.5", "port": 11434}}
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(s, "load_llm_module", lambda: argparse.Namespace(selection=lambda a: (found, None)))
            assert s.llm_named(a) == [("10.0.0.5", 11434)]
    elif scenario == "sad":  # an endpoint the start cannot select: nothing (validate says why)
        def refuse(a):
            raise ValueError("no such endpoint")
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(s, "load_llm_module", lambda: argparse.Namespace(selection=refuse))
            assert s.llm_named(argparse.Namespace(llm="gone")) == []
    else:  # no --llm
        assert s.llm_named(argparse.Namespace(llm=None)) == []


def test_own_address_subnets(scenario):
    a = s.parse_args(["codex", "--allow-tcp", "198.51.100.7:8080"])
    a.backend, said = "podman", []
    if scenario == "happy":  # an allowed address of this computer: a network of the sandbox's own, said why
        chosen = s.own_address_subnets(a, own=["198.51.100.7"], warn=said.append)
        assert chosen == {"subnet": a.subnet} and a.subnet in s.OWN_ADDRESS_SUBNETS[4] and said == []
        assert "198.51.100.7" in a.subnet_origin["subnet"] and a.subnet6 is None
    elif scenario == "sad":  # every network of sandbox-ai's own is allowed too: none chosen, said with --subnet
        a = s.parse_args(["codex", "--allow", "10.0.0.0/8", "--allow", "172.16.0.0/12", "--allow", "192.168.0.0/16",
                          "--allow", "100.64.0.0/10", "--allow-tcp", "10.1.2.3:80"])
        a.backend = "podman"
        assert s.own_address_subnets(a, own=["10.1.2.3"], warn=said.append) == {} and a.subnet is None
        assert len(said) == 1 and "10.1.2.3" in said[0] and "--subnet" in said[0]
    else:  # only a range holds it (the host stays hidden), a network chosen already: nothing chosen, nothing read
        ranged = s.parse_args(["codex", "--allow", "198.51.100.0/24"])
        ranged.backend = "podman"
        assert s.own_address_subnets(ranged, own=["198.51.100.7"], warn=said.append) == {} and ranged.subnet is None
        a.network = "mine"
        assert s.own_address_subnets(a, own=None, warn=said.append) == {} and a.subnet is None and said == []
        a.network, a.backend = None, "bwrap"
        assert s.own_address_subnets(a, own=None, warn=said.append) == {} and a.subnet is None


def test_sandbox_own_address(scenario):
    if scenario == "happy":  # an address of this machine's own (the route's source), if it has one besides loopback
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                probe.connect(("192.0.2.1", 9))
                address = probe.getsockname()[0]
        except OSError:
            pytest.skip("no route: no address of this machine's own")
        if address.startswith("127."):
            pytest.skip("no address of this machine's own besides loopback")
        assert rt.sandbox_own_address(address) is True
        assert "is the sandbox's own address" in rt.OWN_ADDRESS_REASON.format(address=address)
    elif scenario == "sad":  # another machine's (TEST-NET), not an address at all
        assert rt.sandbox_own_address("192.0.2.77") is False and rt.sandbox_own_address("not an address") is False
    else:  # loopback, unspecified, multicast: never "the sandbox's own" in this sense
        assert not any(rt.sandbox_own_address(a) for a in ("127.0.0.1", "::1", "0.0.0.0", "::", "224.0.0.1"))


# --- ARTEX reaches only its own ports of the pod's loopback (review of ARTEX r5, finding 6) ------------------------------

def test_only_loopback(scenario):
    if scenario == "happy":  # a user and its ports: sorted, each once
        assert s.only_loopback([(1000, (8788, 53, 8787, 53))]) == [(1000, (53, 8787, 8788))]
    elif scenario == "sad":  # anything but a uid and whole port numbers never reaches a rule
        for bad in ([("1000", (53,))], [(1000, ())], [(1000, (0,))], [(1000, ("53",))], [(True, (53,))],
                    [(1000, 53)], [(-1, (53,))]):
            with pytest.raises(ValueError):
                s.only_loopback(bad)
    else:  # nothing: no rule
        assert s.only_loopback(()) == [] and s.only_loopback(None) == []


def test_loopback_only_rules(scenario):
    if scenario == "happy":  # its ports, DNS over UDP, the redirected, then the rest refused - in that order
        rules = s.loopback_only_rules([(1000, (53, 8787))])
        assert rules[0].endswith("ct status dnat accept") and "tcp dport { 53, 8787 } accept" in rules[1]
        assert "udp dport 53 accept" in rules[2] and rules[-2].endswith("reject with tcp reset") and \
            rules[-1].endswith("ct state new reject")
        assert all(rule.startswith('meta skuid 1000 oifname "lo" ') for rule in rules)
    elif scenario == "sad":  # a bad pair: refused, no rule
        with pytest.raises(ValueError):
            s.loopback_only_rules([(1000, ("8787; flush ruleset",))])
    else:  # no port 53: no UDP rule; nothing: no rule
        assert not any("udp" in rule for rule in s.loopback_only_rules([(1000, (8787,))]))
        assert s.loopback_only_rules(()) == []


def test_loopback_allowed(scenario):
    import argparse
    artex = s.load_artex_module()
    if scenario == "happy":  # ARTEX: its two ports, the proxy's and the DNS stub's
        assert artex.loopback_allowed(argparse.Namespace(artex_container={"name": "artex"}), s) == \
            [(1000, tuple(sorted({53, artex.PORT, artex.PROXY_PORT, s.PROXY_PORT})))]
    elif scenario == "sad":  # no ARTEX: nothing
        assert artex.loopback_allowed(argparse.Namespace(), s) == []
    else:  # an ARTEX of none (None): nothing either
        assert artex.loopback_allowed(argparse.Namespace(artex_container=None), s) == []


# --- `approvals all RUN on` is never unscoped (review of ARTEX r5, finding 1) --------------------------------------------

def test_pentest_targets(scenario):
    if scenario == "happy":  # --allow-tcp's addresses, --allow-net's networks, --allow-domain's domains: each once
        assert rt.pentest_targets([("192.0.2.10", 80), ("192.0.2.10", 22)], ["198.51.100.0/24"], ["*.lab.example"]) == \
            ["192.0.2.10", "198.51.100.0/24", "lab.example"]
    elif scenario == "sad":  # the model provider, an --llm server, a keyed host: never; a bad item: left out
        assert rt.pentest_targets([("192.0.2.30", 1234)], ["not-a-net"], ["llm.example"],
                                  protected=["192.0.2.30", "llm.example."]) == []
    else:  # nothing: no target; one address as a network: the address
        assert rt.pentest_targets() == [] and rt.pentest_targets(nets=["192.0.2.7/32"]) == ["192.0.2.7"]


def test_with_pentest_targets(scenario):
    import argparse
    a = argparse.Namespace(allow_tcp=["192.0.2.10:80", "192.0.2.30:1234"], allow=["198.51.100.0/24"],
                           allow_domain=["lab.example"], llm_pins={"llm.lab": ["192.0.2.30"]})
    if scenario == "happy":  # the run's own targets, the --llm server's address left out
        config = s.with_pentest_targets({"providers": ["api.anthropic.com"], "llm": []}, a)
        assert config["pentest_targets"] == ["192.0.2.10", "198.51.100.0/24", "lab.example"]
    elif scenario == "sad":  # a keyed host and an --llm entry's own address: left out too
        config = s.with_pentest_targets({"llm": [{"host": "lab.example", "addresses": ["192.0.2.10"]}],
                                         "api_keys": [{"host": "198.51.100.0/24"}]}, a)
        assert config["pentest_targets"] == []
    else:  # no target at all: [] (the start's own config is kept as it is)
        config = s.with_pentest_targets({"port": 1}, argparse.Namespace(allow_tcp=[], allow=[], allow_domain=[]))
        assert config == {"port": 1, "pentest_targets": []}


def test_all_scope(scenario):
    import importlib.util
    spec = importlib.util.spec_from_file_location("approvals_all_scope",
                                                  Path(__file__).resolve().parents[1] / "sandbox/approvals.py")
    ap = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ap)
    listed = {"profile": None, "derived": {"kept": ["192.0.2.10"], "targets": ["192.0.2.10", "192.0.2.20"]}}
    if scenario == "happy":  # the profile's own scope first, then the kept one, then the run's targets
        assert ap.all_scope({**listed, "profile": {"scope": ["lab.example"]}}) == ["lab.example"]
        assert ap.all_scope(listed) == ["192.0.2.10"]
        assert ap.all_scope({"derived": {"kept": [], "targets": ["192.0.2.20"]}}) == ["192.0.2.20"]
        assert ap.all_scope(listed, "lab.example") == ["lab.example"]  # (given: it wins)
    elif scenario == "sad":  # nothing to derive it from: refused, naming --scope
        with pytest.raises(ValueError, match="--scope PATTERNS"):
            ap.all_scope({"profile": {"scope": []}, "derived": {"kept": [], "targets": []}})
        with pytest.raises(ValueError, match="--scope PATTERNS"):
            ap.all_scope(None)  # (an older supervisor: no "derived")
    else:  # the human's explicit word for every host
        for every in ("all", "*", "none", "ALL"):
            assert ap.all_scope(None, every) == []


# --- the capture of connections that are no HTTP (runtime_16_tcp_capture.py) ----------------------------------------

def test_capture_name(scenario):
    if scenario == "happy":  # beside the run's connection log
        assert rt.capture_name("connections-20261219-101010-run1.jsonl") == "capture-20261219-101010-run1.bin"
    elif scenario == "sad":  # another log, a path, nothing
        assert rt.capture_name("spend-20261219-101010-run1.jsonl") is None
        assert rt.capture_name("../connections-x.jsonl") is None and rt.capture_name(None) is None
    else:  # a rotated part is no run's log name
        assert rt.capture_name("connections-20261219-101010-run1.jsonl.1.gz") is None


def test_capture_limit_of(scenario):
    if scenario == "happy":
        assert rt.capture_limit_of({"capture_limit": 4096}) == 4096
    elif scenario == "sad":  # not a number, beyond the range, a bool: the default
        for value in ("1", -1, (rt.CAPTURE_LIMIT_RANGE[1] << 10) + 1, True):
            assert rt.capture_limit_of({"capture_limit": value}) == rt.CAPTURE_LIMIT
        assert rt.capture_limit_of(None) == rt.CAPTURE_LIMIT
    else:  # 0: nothing captured
        assert rt.capture_limit_of({"capture_limit": 0}) == 0


def test_wire_protocol(scenario):
    if scenario == "happy":  # the first bytes say it
        assert rt.wire_protocol(9000, b"*1\r\n$4\r\nPING\r\n") == ("redis", "bytes")
    elif scenario == "sad":  # nothing says it
        assert rt.wire_protocol(9000, b"\x01\x02\x03") == ("tcp", None)
    else:  # only the port says it
        assert rt.wire_protocol(3306) == ("mysql", "port")


def test_protocol_of_server(scenario):
    if scenario == "happy":
        assert rt.protocol_of_server(1143, b"* OK ready\r\n") == "imap"
    elif scenario == "sad":
        assert rt.protocol_of_server(80, b"HTTP/1.1 200 OK\r\n") is None
    else:  # a bare 220 banner: the client's command decides
        assert rt.protocol_of_server(9000, b"220 hi\r\n", b"EHLO x\r\n") == "smtp"
        assert rt.protocol_of_server(9000, b"220 hi\r\n", b"USER a\r\n") == "ftp"


def test_protocol_of_client(scenario):
    if scenario == "happy":
        assert rt.protocol_of_client(struct.pack(">II", 8, 80877103)) == "postgres"
    elif scenario == "sad":
        assert rt.protocol_of_client(b"hello") is None
    else:  # empty
        assert rt.protocol_of_client(b"") is None


def test_ldap_message(scenario):
    if scenario == "happy":  # a simple bind
        assert rt.ldap_message(bytes.fromhex("300c020101600702010304008000"))
    elif scenario == "sad":  # a SEQUENCE without a message id
        assert not rt.ldap_message(bytes.fromhex("300c040101600702010304008000"))
    else:  # too short, a long length form that is too wide
        assert not rt.ldap_message(b"\x30\x01") and not rt.ldap_message(bytes.fromhex("3085000000000c020101600700"))


def test_mask_values(scenario):
    if scenario == "happy":
        streams = [bytearray(b"key=sk-12345 and sk-12345"), bytearray(b"none")]
        assert rt.mask_values(streams, ["sk-12345"]) == 2 and streams[0] == bytearray(b"key=******** and ********")
    elif scenario == "sad":  # values too short to mask are left
        streams = [bytearray(b"abc")]
        assert rt.mask_values(streams, ["abc", "", None]) == 0 and streams[0] == bytearray(b"abc")
    else:  # no values
        assert rt.mask_values([bytearray(b"x")], ()) == 0


def test_redacted_block(scenario, monkeypatch):
    capture = rt.TcpCapture(100, budget=None)
    capture.outbound(b"password=hunter2hunter2 ")
    block = capture.block(1)
    if scenario == "happy":  # a pattern of redact_activity changes the turn
        monkeypatch.setattr(rt, "record_text", lambda text: text.replace("hunter2hunter2", "[redacted]"))
        changed, done = rt.redacted_block(block)
        assert done and b"[redacted]" in changed and b"hunter2" not in changed
    elif scenario == "sad":  # nothing to redact: the same block
        monkeypatch.setattr(rt, "record_text", lambda text: text)
        assert rt.redacted_block(block) == (block, False)
    else:  # a block without turns
        empty = rt.TcpCapture(100, budget=None).block(2)
        assert rt.redacted_block(empty) == (empty, False)


def test_open_capture_file(scenario, tmp_path):
    if scenario == "happy":
        fd = rt.open_capture_file({"capture": "capture-20261219-101010-run1.bin"}, tmp_path)
        try:
            assert fd is not None and (tmp_path / "capture-20261219-101010-run1.bin").exists()
        finally:
            os.close(fd)
    elif scenario == "sad":  # a name that is none, a path
        assert rt.open_capture_file({"capture": "../x.bin"}, tmp_path) is None
        assert rt.open_capture_file({}, tmp_path) is None
    else:  # no log directory
        assert rt.open_capture_file({"capture": "capture-a.bin"}, tmp_path / "missing") is None


def test_proxy_capture_file(scenario, tmp_path):
    fd = os.open(tmp_path / "capture-a.bin", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        if scenario == "happy":
            found = rt.proxy_capture_file({"capture_file": "capture-a.bin"}, {rt.CAPTURE_ENV: str(fd)})
            assert found.name == "capture-a.bin" and found.fd == fd
        elif scenario == "sad":  # no descriptor, or no name
            assert rt.proxy_capture_file({"capture_file": "capture-a.bin"}, {}) is None
            assert rt.proxy_capture_file({}, {rt.CAPTURE_ENV: str(fd)}) is None
        else:  # the setting 0: no capture
            assert rt.proxy_capture_file({"capture_file": "capture-a.bin", "capture_limit": 0},
                                         {rt.CAPTURE_ENV: str(fd)}) is None
    finally:
        os.close(fd)


def test_rotate_capture_files(scenario, tmp_path):
    def made(name, size, age):
        path = tmp_path / name
        path.write_bytes(b"x" * size)
        os.utime(path, (time.time() - age, time.time() - age))
        return path
    old = made("capture-20261001-100000-run1.bin", 60, 7200)
    newer = made("capture-20261002-100000-run2.bin", 60, 7200)
    if scenario == "happy":  # over the limit: the oldest run's goes
        assert s.rotate_capture_files(tmp_path, limit=100) == [old.name] and newer.exists()
    elif scenario == "sad":  # a live run's and one written within the hour stay
        fresh = made("capture-20261003-100000-run3.bin", 60, 0)
        assert s.rotate_capture_files(tmp_path, limit=10, live={"run1"}) == [newer.name]
        assert old.exists() and fresh.exists()
    else:  # under the limit, other files, a missing folder: nothing
        made("connections-20261001-100000-run1.jsonl", 500, 7200)
        assert s.rotate_capture_files(tmp_path, limit=1000) == []
        assert s.rotate_capture_files(tmp_path / "missing") == []
# --- the name follows its addresses (runtime_16, launcher_02; user 2026-12-19) -------------------------------------------

def test_follow_refusal(scenario):
    ip = ipaddress.ip_address
    if scenario == "happy":  # public for any name; private for a name the human gave
        assert rt.follow_refusal(ip("93.184.216.10"), False) is None
        assert rt.follow_refusal(ip("10.20.0.6"), True) is None and rt.follow_refusal(ip("fd12::8"), True) is None
    elif scenario == "sad":  # private for a name nobody gave by name, metadata and loopback for any
        assert "DNS rebinding" in rt.follow_refusal(ip("10.20.0.6"), False)
        assert "metadata" in rt.follow_refusal(ip("169.254.169.254"), True)
        assert "never by name" in rt.follow_refusal(ip("127.0.0.1"), True)
    else:  # the sandbox's own network, a mapped and a reserved address: never
        own = [ipaddress.ip_network("10.88.0.0/24")]
        assert "own network" in rt.follow_refusal(ip("10.88.0.1"), True, own)
        assert "IPv4-mapped" in rt.follow_refusal(ip("::ffff:10.0.0.1"), True)
        assert rt.follow_refusal(ip("240.0.0.1"), True) is not None


def test_own_routes(scenario, tmp_path):
    proc = tmp_path / "proc"
    (proc / "net").mkdir(parents=True)
    if scenario == "happy":  # an IPv6 address, the IPv4 gateway and the IPv4 address of the sandbox
        (proc / "net/if_inet6").write_text("fd0000000000000000000000000000ab 02 40 00 00 eth0\n"
                                           "00000000000000000000000000000001 01 80 10 80 lo\n")
        (proc / "net/route").write_text("Iface Destination Gateway\neth0 00000000 0100580A 0003\n")
        (proc / "net/fib_trie").write_text("Local:\n  +-- 10.88.0.0/24\n     |-- 10.88.0.5\n        /32 host LOCAL\n")
        found = [str(net) for net in rt.own_routes(proc)]
        assert found == ["10.88.0.1/32", "10.88.0.5/32", "fd00::ab/128"]
    elif scenario == "sad":  # nothing to read
        assert rt.own_routes(tmp_path / "none") == []
    else:  # loopback alone, a route without gateway: nothing
        (proc / "net/if_inet6").write_text("00000000000000000000000000000001 01 80 10 80 lo\n")
        (proc / "net/route").write_text("Iface Destination Gateway\neth0 0000580A 00000000 0001\n")
        assert rt.own_routes(proc) == []


def test_follow_names(scenario):
    if scenario == "happy":
        assert rt.follow_names(["DB.Lab.Example.", "git.lab.example"]) == ["db.lab.example", "git.lab.example"]
    elif scenario == "sad":  # an address or no list
        with pytest.raises(ValueError):
            rt.follow_names(["10.0.0.1"])
        with pytest.raises(ValueError):
            rt.follow_names("db.lab.example")
    else:  # none given
        assert rt.follow_names(None) == [] and rt.follow_names([]) == []


def test_follow_ports(scenario):
    if scenario == "happy":
        assert rt.follow_ports({"DB.lab.example": [5432, 6432]}) == {"db.lab.example": {5432, 6432}}
    elif scenario == "sad":  # a port out of range, a name that is none
        with pytest.raises(ValueError):
            rt.follow_ports({"db.lab.example": [70000]})
        with pytest.raises(ValueError):
            rt.follow_ports({"10.0.0.1": [22]})
    else:
        assert rt.follow_ports(None) == {} and rt.follow_ports({}) == {}


def test_split_tcp_names(scenario):
    import argparse
    if scenario == "happy":
        a = argparse.Namespace(allow_tcp=["Db.Lab.example:5432", "192.0.2.7:22"])
        assert s.split_tcp_names(a) == [("db.lab.example", 5432)] and a.allow_tcp == ["192.0.2.7:22"]
    elif scenario == "sad":  # localhost and a port out of range stay for tcp_targets to refuse
        a = argparse.Namespace(allow_tcp=["localhost:22", "db.example:0"])
        assert s.split_tcp_names(a) == [] and a.allow_tcp == ["localhost:22", "db.example:0"]
    else:  # the same name and port twice: once; IPv6 stays
        a = argparse.Namespace(allow_tcp=["db.example:22", "db.example.:22", "[2001:db8::1]:22"])
        assert s.split_tcp_names(a) == [("db.example", 22)] and a.allow_tcp == ["[2001:db8::1]:22"]


def test_follow_tcp_network(scenario):
    a = s.parse_args(["claude", "--allow-tcp", "db.lab.example:5432"])
    said = []
    if scenario == "happy":
        pins = s.follow_tcp_network(a, {}, lambda names: {n: ["10.20.0.5", "10.20.0.6"] for n in names}, said.append)
        assert pins == {"db.lab.example": ["10.20.0.5", "10.20.0.6"]}
        assert a.allow_tcp == ["10.20.0.5:5432", "10.20.0.6:5432"]
    elif scenario == "sad":  # only loopback: refused
        with pytest.raises(ValueError, match="never opened by name"):
            s.follow_tcp_network(a, {}, lambda names: {n: ["127.0.0.1"] for n in names}, said.append)
    else:  # resolved already (HOSTS): opened, not pinned again
        assert s.follow_tcp_network(a, {"db.lab.example": ["10.20.0.5"]}, None, said.append) == {}
        assert a.allow_tcp == ["10.20.0.5:5432"]


def test_follow_config(scenario):
    if scenario == "happy":
        a = s.parse_args(["claude", "--allow-tcp", "db.lab.example:5432", "--allow-host", "git.lab.example"])
        a.start_tokens = ["--allow-tcp", "db.lab.example:5432", "--allow-host", "git.lab.example"]
        assert s.follow_config(a) == {"explicit": ["db.lab.example", "git.lab.example"],
                                      "tcp": {"db.lab.example": [5432]}, "own": []}
    elif scenario == "sad":  # a wildcard and a name no option of yours gave: not explicit
        a = s.parse_args(["claude", "--allow-host", "*.lab.example,other.example"])
        a.start_tokens = ["--allow-host", "*.lab.example"]
        assert s.follow_config(a)["explicit"] == []
    else:  # nothing given
        a = s.parse_args(["claude"])
        assert s.follow_config(a) == {"explicit": [], "tcp": {}, "own": []}
