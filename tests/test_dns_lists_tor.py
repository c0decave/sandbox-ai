"""The DNS blocklists in a Tor start: the resolver in front of tor (vpn_runtime.TorDnsFront) answers NXDOMAIN for a name
on a list the human ticked - and for a name below one - and does not ask tor; any other question goes to tor as before.
Its search is the one of the agent's container (runtime.DnsList). A hit reaches the launcher as an event, which
records it as the supervisor's own DNS stub does."""
import importlib.util
import json
import random
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


vr = load("sandbox_vpn_runtime_dns", "vpn_runtime.py")
vpn = load("sandbox_vpn_dns", "vpn.py")
dl = load("sandbox_dns_lists_tor", "dns_lists.py")
rt = dl.module("runtime")


def query(name, qtype=1):
    labels = b"".join(bytes([len(part)]) + part.encode() for part in name.split("."))
    return struct.pack("!HHHHHH", 0x4242, 0x0100, 1, 0, 0, 0) + labels + b"\0" + struct.pack("!HH", qtype, 1)


def config(tmp_path, names=("tracker.test", "evil.example"), allow=()):
    (tmp_path / "fake-ads.list").write_bytes(dl.list_bytes(set(names)))
    return {"lists": [{"id": "fake-ads", "name": "Fake ads", "category": "ads-tracking", "kind": "domains",
                       "file": "fake-ads.list"}], "allow": list(allow), "asker": "agent"}


def test_a_listed_name_and_the_names_below_it_get_nxdomain_and_tor_is_not_asked(tmp_path):
    told, asked = [], []
    block = vr.DnsBlock(config(tmp_path), tmp_path, tell=lambda **fields: told.append(fields))
    front = vr.TorDnsFront(ask=lambda query: asked.append(query) or b"answer", blocked=block)
    for name in ("tracker.test", "ads.tracker.test", "deep.ads.tracker.test"):
        answer = front.answer(query(name))
        flags, questions, answers = struct.unpack("!HHH", answer[2:8])
        assert answer[:2] == b"\x42\x42" and flags & 0xF == 3 and flags & 0x8000 and flags & 0x0100
        assert (questions, answers) == (1, 0) and answer.endswith(query(name)[12:])
    assert asked == []
    assert front.answer(query("fine.example.org")) == b"answer" and front.answer(query("tracker.test.evil.io")) == b"answer"
    assert len(asked) == 2
    assert front.answer(query("ads.tracker.test", qtype=28))[3] & 0xF == 3  # (AAAA too)
    assert [item["host"] for item in told] == ["tracker.test", "ads.tracker.test", "deep.ads.tracker.test"]
    assert told[0] == {"host": "tracker.test", "hits": 1, "asker": "agent", "via": "dns", "list": "fake-ads",
                       "list_name": "Fake ads", "category": "ads-tracking", "matched": "tracker.test"}


def test_the_humans_exception_and_a_front_without_lists_pass_everything_to_tor(tmp_path):
    block = vr.DnsBlock(config(tmp_path, allow=["ads.tracker.test"]), tmp_path, tell=lambda **fields: None)
    front = vr.TorDnsFront(ask=lambda query: b"tor", blocked=block)
    assert front.answer(query("ads.tracker.test")) == b"tor"
    assert front.answer(query("sub.ads.tracker.test")) == b"tor"
    assert front.answer(query("other.tracker.test"))[3] & 0xF == 3
    plain = vr.TorDnsFront(ask=lambda query: b"tor")
    assert plain.answer(query("ads.tracker.test")) == b"tor"
    assert not vr.DnsBlock({"lists": [{"id": "x", "file": "../x.list"}, {"id": "y", "file": "gone.list"}]}, tmp_path).lists


def test_a_name_asked_again_and_again_is_told_at_its_first_tenth_and_hundredth_time(tmp_path):
    told = []
    block = vr.DnsBlock(config(tmp_path), tmp_path, tell=lambda **fields: told.append(fields["hits"]))
    front = vr.TorDnsFront(ask=lambda query: b"tor", blocked=block)
    for _ in range(120):
        front.answer(query("ads.tracker.test"))
    assert told == [1, 10, 100]


def test_the_search_is_the_one_of_the_agents_container(tmp_path):
    random.seed(7)
    names = {f"h{n}.zone{n % 40}.test" for n in range(3000)} | {"tracker.test", "x.org"}
    (tmp_path / "fake-ads.list").write_bytes(dl.list_bytes(names))
    block = vr.DnsBlock({"lists": [{"id": "fake-ads", "name": "F", "category": "c", "file": "fake-ads.list"}]}, tmp_path)
    runtime_list = rt.DnsList.open(tmp_path / "fake-ads.list")
    probes = [f"{prefix}h{random.randrange(4000)}.zone{random.randrange(60)}.test" for prefix in ("", "a.", "b.c.")]
    probes += ["tracker.test", "a.tracker.test", "trackertest", "x.org", "y.x.org", "org", "x.org.evil", "ünï.test", "é.tracker.test", "a.ü.x.org"]
    for name in probes:
        found = block.find(name)
        assert (found["matched"] if found else None) == runtime_list.matches(name), name


def labels(name):
    return b"".join(bytes([len(part)]) + part.encode() for part in name.split(".")) + b"\0"


def test_a_question_that_cannot_be_read_simply_is_not_handed_to_tor_while_lists_are_loaded(tmp_path):
    """review 2026-12-02 r4-2: two questions, a compression pointer, an opcode and a record beside the question each
    reached tor unchecked - the listed name inside them was never looked at. With lists loaded: FORMERR, no tor."""
    asked = []
    block = vr.DnsBlock(config(tmp_path), tmp_path, tell=lambda **fields: None)
    front = vr.TorDnsFront(ask=lambda query: asked.append(query) or b"tor", blocked=block)
    tail = struct.pack("!HH", 1, 1)
    two = struct.pack("!HHHHHH", 0x4242, 0x0100, 2, 0, 0, 0) + labels("fine.example.org") + tail + labels("tracker.test") + tail
    pointer = struct.pack("!HHHHHH", 0x4242, 0x0100, 1, 0, 0, 0) + struct.pack("!H", 0xC000 | 18) + tail + labels("tracker.test")
    opcode = struct.pack("!HHHHHH", 0x4242, 0x0900, 1, 0, 0, 0) + labels("tracker.test") + tail
    records = struct.pack("!HHHHHH", 0x4242, 0x0100, 1, 1, 0, 0) + labels("tracker.test") + tail + b"\0" * 12
    for shape in (two, pointer, opcode, records):
        answer = front.answer(shape)
        assert answer and answer[:2] == b"\x42\x42" and answer[2] & 0x80 and answer[3] & 0xF == 1, shape
    assert asked == []
    # a response is no question: not answered (no loop between two resolvers), not handed on either
    assert front.answer(struct.pack("!HHHHHH", 0x4242, 0x8100, 1, 0, 0, 0) + labels("tracker.test") + tail) is None
    assert asked == []
    # a plain question with an EDNS record (what resolvers send) still goes through
    edns = struct.pack("!HHHHHH", 0x4242, 0x0100, 1, 0, 0, 1) + labels("fine.example.org") + tail + b"\0\0\x29\x10\0\0\0\0\0\0\0"
    assert front.answer(edns) == b"tor"
    # no list loaded: nothing to check, every shape goes on as before
    plain = vr.TorDnsFront(ask=lambda query: b"tor")
    assert plain.answer(two) == b"tor"


def test_a_non_ascii_label_below_a_listed_name_is_still_found(tmp_path):
    """review 2026-12-02 r4-2: DnsBlock.find gave up at the first non-ASCII name before it looked at the parents, the
    agent's container's DnsList.matches checks each parent by itself."""
    block = vr.DnsBlock(config(tmp_path), tmp_path, tell=lambda **fields: None)
    runtime_list = rt.DnsList.open(tmp_path / "fake-ads.list")
    for name in ("\u00e9x.tracker.test", "a.\u00fc.tracker.test", "\u00e9x.fine.example"):
        found = block.find(name)
        assert (found["matched"] if found else None) == runtime_list.matches(name), name
    assert block.find("\u00e9x.tracker.test")["matched"] == "tracker.test"
    front = vr.TorDnsFront(ask=lambda query: b"tor", blocked=block)
    pkt = struct.pack("!HHHHHH", 0x4242, 0x0100, 1, 0, 0, 0) + b"\x03\xc3\xa9x" + labels("tracker.test") + struct.pack("!HH", 1, 1)
    assert front.answer(pkt)[3] & 0xF == 3


def test_the_container_gets_the_lists_read_only_for_tor_only_and_the_payload_carries_them():
    tor = {"type": "tor", "name": "tor"}
    settings = {"lists": [], "allow": [], "asker": "agent"}
    command = vpn.container_command(["podman"], "c", tor, pod="p", dns_lists="/home/me/.local/share/sandbox-ai/dns-lists")
    assert "type=bind,src=/home/me/.local/share/sandbox-ai/dns-lists,dst=/vpn/dns-lists,ro" in command
    assert not any("dns-lists" in str(part) for part in vpn.container_command(["podman"], "c", tor, pod="p"))
    wireguard = {"type": "wireguard", "name": "w", "wireguard": {}}
    assert not any("dns-lists" in str(part) for part in vpn.container_command(["podman"], "c", wireguard, pod="p",
                                                                              dns_lists="/x/dns-lists"))
    borrowed = vpn.container_command(["podman"], "c", tor, pod="p", lend=("borrower", "run1"),
                                     dns_lists="/x/dns-lists")  # (a borrower has no resolver of tor's)
    assert not any("dns-lists" in str(part) for part in borrowed)
    assert "dns_lists" in vpn.payload.__code__.co_varnames


def test_a_hit_reported_by_the_container_is_recorded_like_the_supervisors_own(tmp_path, monkeypatch):
    a = type("A", (), {"log_dir": tmp_path})()
    monkeypatch.setattr(vpn, "launcher", lambda: type("L", (), {"RUNTIME": rt})())
    vpn.dns_list_hit(a, {"event": "dns-list", "host": "ads.tracker.test", "hits": 10, "asker": "agent", "via": "dns",
                         "list": "fake-ads", "list_name": "Fake ads", "category": "ads-tracking",
                         "matched": "tracker.test"})
    record = json.loads((tmp_path / "egress-denied.jsonl").read_text())
    assert record["host"] == "ads.tracker.test" and record["reason"] == "on the DNS blocklist Fake ads (ads-tracking)"
    assert record["dns_list"]["hits"] == 10 and record["dns_list"]["via"] == "dns"
    safeguards = load("sandbox_safeguards_tor", "safeguards.py")
    entry = safeguards.from_egress(record, "r1", safeguards.Redactor())
    assert entry["kind"] == "dns-list" and entry["details"]["hits"] == 10
    vpn.dns_list_hit(type("A", (), {"log_dir": tmp_path / "missing"})(), {"event": "dns-list"})  # (never raises)


def test_a_name_the_start_allowed_exactly_passes_alone_not_the_names_below_it(tmp_path):
    """review 2026-12-02 r4-4: the front's DnsBlock reads the start's "allow_exact" as the agent's container does."""
    settings = {**config(tmp_path, allow=["ads.tracker.test"]), "allow_exact": ["tracker.test"]}
    block = vr.DnsBlock(settings, tmp_path, tell=lambda **fields: None)
    guard = rt.DnsBlocklists(settings, tmp_path)
    for name, passes in (("tracker.test", True), ("sub.tracker.test", False), ("ads.tracker.test", True),
                         ("x.ads.tracker.test", True)):
        assert (block.find(name) is None) == passes == (guard.find(name) is None), name
