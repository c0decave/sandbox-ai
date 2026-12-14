"""A connection the SYN gate refuses is seen (0.2.81, "you see everything"): without questions (--ask off, mode lax)
the gate answers the SYN of a destination the run does not allow with a TCP reset, in the firewall's chain "proxied",
before the connection proxy ever sees it - so the proxy's connections-*.jsonl has no record of it. The chain therefore
puts the destination the agent MEANT (ct original, not the proxy's loopback port the redirect made of it) into the
denied sets before the reset; the supervisor reads those sets (runtime.poll_denied) into egress-denied.jsonl, which
the activity timeline, `sandbox-ai` log views, the safeguards and the report read. With questions the question is the
record: the chain only drops the SYN, as before.

The generated text; tests/nft_sim.py runs it (a refused SYN ends with the destination in the set); the readers turn the
set's elements into the records the views show. The same rules in a kernel: tests/test_syn_gate_live.py (CI)."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nft_sim  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("sandbox_syn_record_launcher", ROOT / "sandbox/agent_sandbox.py")
rt = s.RUNTIME
activity = load("sandbox_syn_record_activity", ROOT / "sandbox/activity.py")
logs = load("sandbox_syn_record_logs", ROOT / "sandbox/logs.py")
approvals = load("sandbox_syn_record_approvals", ROOT / "sandbox/approvals.py")

PROXY = {"port": s.PROXY_PORT, "loopback": []}
RECORD4 = "meta nfproto ipv4 add @denied4 { ct original ip daddr . meta l4proto . ct original proto-dst }"
RECORD6 = "meta nfproto ipv6 add @denied6 { ct original ip6 daddr . meta l4proto . ct original proto-dst }"


def firewall(ask, log=True, **more):
    return s.firewall_rules([], ["192.0.2.10"], log=log, proxy=PROXY, gate={"ask": ask}, **more)


def chain(text, name):
    """The rules of the chain NAME in TEXT, stripped."""
    lines = [line.strip() for line in text.splitlines()]
    start = next(n for n, line in enumerate(lines) if line.startswith(f"chain {name} {{"))
    return lines[start + 1:lines.index("}", start)]


# --- (a) the generated text ----------------------------------------------------------------------------------------

def test_without_questions_the_destination_is_recorded_in_chain_proxied_right_before_the_reset():
    rules = chain(firewall(ask=False), "proxied")
    assert rules[-3:] == [RECORD4, RECORD6, rt.GATE_RESET]
    assert rules[-4] == "jump refused"


def test_with_questions_the_chain_only_drops_and_the_question_is_the_record():
    rules = chain(firewall(ask=True), "proxied")
    assert rules[-1] == "drop" and not [rule for rule in rules if "denied" in rule]


def test_the_recording_keys_have_the_types_of_the_sets_they_go_into():
    text = firewall(ask=False)
    assert "set denied4 { type ipv4_addr . inet_proto . inet_service; flags dynamic;" in text
    assert "set denied6 { type ipv6_addr . inet_proto . inet_service; flags dynamic;" in text
    # (the same triple as the output chain's own recording, whose destination is the packet's: here the connection's)
    assert "add @denied4 { ip daddr . meta l4proto . th dport }" in text and RECORD4 in text


def test_without_the_logs_there_are_no_sets_and_the_chain_names_none():
    text = firewall(ask=False, log=False)
    assert "denied" not in text and chain(text, "proxied")[-1] == rt.GATE_RESET


# --- (b) what the kernel's rules do, as nft_sim runs them ------------------------------------------------------------

def refuse(table, dst, port=443):
    """A TCP SYN of the agent to DST:PORT through the table: the verdict, with the set elements it left."""
    packet = nft_sim.Packet(dst, "tcp", port)
    return table.verdict(packet, detail=True)


def test_a_refused_syn_ends_with_the_destination_it_meant_in_the_denied_set_and_is_answered_with_a_reset():
    table = nft_sim.Ruleset(firewall(ask=False))
    assert refuse(table, "203.0.113.9", 8443) == "reject"
    assert refuse(table, "2001:db8::9", 22) == "reject"
    assert table.sets["denied4"] == [("203.0.113.9", "tcp", 8443)]  # never 127.0.0.1 and the proxy's port
    assert table.sets["denied6"] == [("2001:db8::9", "tcp", 22)]
    assert refuse(table, "203.0.113.9", 8443) == "reject" and len(table.sets["denied4"]) == 1  # (a set: once)


def test_what_the_start_allows_is_not_recorded_and_still_reaches_the_proxy():
    table = nft_sim.Ruleset(firewall(ask=False))
    assert refuse(table, "192.0.2.10", 443) == "accept"
    assert table.sets["denied4"] == [] and table.sets["denied6"] == []


def test_with_questions_the_syn_is_dropped_and_nothing_is_recorded_by_the_chain():
    table = nft_sim.Ruleset(firewall(ask=True))
    assert refuse(table, "203.0.113.9") == "drop"
    assert table.sets["denied4"] == []


def test_a_destination_the_human_allowed_during_the_run_passes_and_is_not_recorded():
    allow = {"nets": [], "https": ["192.0.2.10/32", "203.0.113.9/32"], "tcp": []}
    table = nft_sim.Ruleset(firewall(ask=False) + rt.gate_rules(allow))
    assert refuse(table, "203.0.113.9") == "accept" and table.sets["denied4"] == []
    assert refuse(table, "203.0.113.9", 22) == "reject" and table.sets["denied4"] == [("203.0.113.9", "tcp", 22)]


def test_the_simulation_refuses_a_key_that_does_not_fit_its_set():
    """Faithful to nft: a rule that names an undeclared set, or whose key has other types, does not load."""
    bad = firewall(ask=False).replace("add @denied4 { ct original ip daddr", "add @denied4 { ct original ip6 daddr")
    with pytest.raises(ValueError):
        refuse(nft_sim.Ruleset(bad), "203.0.113.9")
    undeclared = firewall(ask=False).replace("add @denied6", "add @denied7")
    with pytest.raises(ValueError):
        refuse(nft_sim.Ruleset(undeclared), "2001:db8::9")


# --- (c) the readers: the set's elements become the record the views show ----------------------------------------------

def test_the_supervisor_reads_the_gates_entry_into_egress_denied_and_the_views_show_it(tmp_path, monkeypatch):
    table = nft_sim.Ruleset(firewall(ask=False))
    refuse(table, "203.0.113.9", 8443)
    refuse(table, "2001:db8::9", 22)
    monkeypatch.setattr(rt, "LOG_DIR", tmp_path)
    monkeypatch.setattr(rt, "denied_documents", lambda: [table.denied("denied4"), table.denied("denied6")])

    class Who:
        def by_remote(self, protocol, address, port):
            return {"process": {"pid": 77, "comm": "curl"}}
    assert rt.poll_denied(set(), Who()) is True
    records = [json.loads(line) for line in (tmp_path / "egress-denied.jsonl").read_text().splitlines()]
    assert [(r["address"], r["protocol"], r["port"]) for r in records] == [("203.0.113.9", "tcp", 8443),
                                                                          ("2001:db8::9", "tcp", 22)]
    # the activity timeline (the app's Connections page, `sandbox-ai` views): a denied network event of the firewall
    events = activity.EgressDenied(tmp_path, True).poll([1 << 20], 1000.0, final=True)
    assert [event["summary"] for event in events] == ["denied: tcp to 203.0.113.9:8443 (curl)",
                                                      "denied: tcp to 2001:db8::9:22 (curl)"]
    assert all(event["details"]["verdict"] == "denied" and event["details"]["by"] == "firewall" for event in events)
    # the refusal list and the summary of the log views
    shown = logs.refusals(tmp_path)
    assert [entry["what"] for entry in shown] == ["tcp 203.0.113.9 8443", "tcp 2001:db8::9 22"]
    # the list of what was blocked (the app's Blocked page, `sandbox-ai blocked`): with the way to allow it
    record = {"run": "claude-1", "directory": str(tmp_path / "run"), "log_dir": str(tmp_path)}
    blocked = approvals.blocked_of_run("claude-1", record)
    assert sorted((entry["what"], entry["source"], str(entry["target"])) for entry in blocked) == [
        ("tcp to 2001:db8::9:22", "firewall", "{'tcp': '[2001:db8::9]:22'}"),
        ("tcp to 203.0.113.9:8443", "firewall", "{'tcp': '203.0.113.9:8443'}")]
    targets = dict(logs.summarize(tmp_path)["targets"])
    assert any(key.startswith("tcp 203.0.113.9:8443") for key in targets), targets


# --- the mode chain (sandbox-ai mode): what a stricter mode takes away is recorded as the destination it was ------------

def stricter_mode(ask):
    start = rt.mode_base({"all": False, "nets": [], "https": ["192.0.2.10/32", "192.0.2.11/32"], "tcp": [], "dns": [],
                          "loopback": [], "passes": s.firewall_passes({"port": s.PROXY_PORT}), "log": True})
    narrowed = rt.mode_base_within({"https": ["192.0.2.10/32"]}, start)
    state = {"nets": set(), "https": set(), "tcp": set(), "dns": set()}
    return nft_sim.Ruleset(s.firewall_rules([], ["192.0.2.10", "192.0.2.11"], log=True, proxy=PROXY, gate={"ask": ask})
                           + rt.mode_rules(narrowed, state, start))


def test_a_destination_a_stricter_mode_took_away_is_recorded_as_the_agent_meant_it_not_as_the_proxys_port():
    for ask in (True, False):
        table = stricter_mode(ask)
        assert refuse(table, "192.0.2.10") == "accept" and table.sets["denied4"] == []
        assert refuse(table, "192.0.2.11") == "drop"  # (the mode drops: no reset, no question)
        assert table.sets["denied4"] == [("192.0.2.11", "tcp", 443)], (ask, table.sets["denied4"])


def test_what_the_mode_chain_drops_that_was_never_redirected_is_recorded_by_its_own_destination_as_before():
    table = stricter_mode(False)
    packet = nft_sim.Packet("203.0.113.5", "udp", 53)
    assert table.verdict(packet) == "drop" and table.sets["denied4"] == [("203.0.113.5", "udp", 53)]
