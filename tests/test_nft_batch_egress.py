"""An MCP server's egress table keeps its pins in sets too (0.2.83): no call to nft grows with them (the reason and the
design: tests/test_nft_batch_size.py)."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]
CALL_LIMIT = 64 * 1024


RUNTIME = importlib.util.module_from_spec(importlib.util.spec_from_file_location(
    "sandbox_runtime_batch_egress", ROOT / "sandbox/runtime.py"))
RUNTIME.__spec__.loader.exec_module(RUNTIME)


def elements_in(call):
    """How many elements the `add element` commands of the call TEXT carry."""
    return sum(line.count(",") + 1 for line in call.splitlines() if " element " in line)


# --- an MCP server's egress table (vpn_runtime.egress_rules): its pins are in sets too -----------------------------------

VPN = importlib.util.module_from_spec(importlib.util.spec_from_file_location(
    "sandbox_vpn_runtime_batch", ROOT / "sandbox/vpn_runtime.py"))
VPN.__spec__.loader.exec_module(VPN)


def egress_pins(count):
    """COUNT public addresses (a pin is never a private or documentation address: those of example.com's range)."""
    v4 = [(f"93.184.{i // 250}.{i % 250 + 1}", 443) for i in range(count)]
    return v4[:max(1, count * 3 // 4)] + [(f"2606:2800:220:{i:x}::1", 443) for i in range(1, count - len(v4[:max(1, count * 3 // 4)]) + 1)]


def test_the_egress_table_of_a_server_with_many_pins_is_loaded_in_small_calls():
    text = VPN.egress_rules("hosts", pins=egress_pins(3000))
    calls = VPN.egress_calls(text)
    assert len(calls) > 10 and all(len(call.encode()) < CALL_LIMIT and elements_in(call) <= VPN.EGRESS_ELEMENTS_PER_CALL
                                   for call in calls)
    assert VPN.EGRESS_ELEMENTS_PER_CALL <= RUNTIME.ELEMENTS_PER_CALL and VPN.EGRESS_TARGET_SETS == ("egress_targets4", "egress_targets6")
    # one rule for each family, whatever the pins: the first call is the same for none and for 3000
    first = lambda text: VPN.egress_calls(text)[0].split("\nadd element")[0]  # noqa: E731
    assert first(text) == first(VPN.egress_rules("hosts", pins=egress_pins(1)))
    assert sum(len(line.split(",")) for line in text.splitlines() if line.startswith("add element")) == 3000


def test_a_failing_later_call_takes_the_egress_table_back_and_a_failing_first_one_deletes_nothing():
    text = VPN.egress_rules("hosts", pins=egress_pins(900))
    sent = []

    def run(command, data):
        sent.append(command)
        if command[:2] == ["nft", "-f"] and len([c for c in sent if c[:2] == ["nft", "-f"]]) == 2:
            raise subprocess.CalledProcessError(1, command)
    with pytest.raises(subprocess.CalledProcessError):
        VPN.load_egress(text, run)
    assert sent[-1] == ["nft", "delete", "table", "inet", VPN.EGRESS_TABLE]
    sent.clear()

    def first_fails(command, data):
        sent.append(command)
        raise subprocess.CalledProcessError(1, command)
    with pytest.raises(subprocess.CalledProcessError):
        VPN.load_egress(text, first_fails)
    assert sent == [["nft", "-f", "-"]]


# --- what is released while a server runs (egress-watch): in calls of bounded size too (0.2.84) ---------------------------
#
# A release opened each pin with a rule of its own, all in ONE call to nft: a "session" server's gate pins again
# everything it looked up when the kill switch is lifted or something was taken back (mcp_session_egress.Gate.repin: a
# request per port with every address of every name), and `sandbox-ai mcp allow --allow-host NAME:PORT` releases every
# address of each name. Some hundred pins made one batch above what the namespace's netlink socket sends ("Message too
# long", as the start's firewall before 0.2.83): the release failed, and was tried again, and failed. Now the rules
# come in calls of at most EGRESS_RULES_PER_CALL rules.

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nft_sim  # noqa: E402
from test_mcp_egress import verdict  # noqa: E402

SMALLEST_WMEM_MAX = 212992      # net.core.wmem_max of a stock kernel (tests/test_nft_batch_size.py)
NETLINK_BOUND = SMALLEST_WMEM_MAX * 3 // 4   # what a call's netlink_estimate (generous) stays below


def big_release():
    """What a busy server's release holds: 300 names with up to 8 addresses each on 443 (a repin), 200 targets of your
    network, 40 networks."""
    pins = [[address, port] for address, port in egress_pins(2400)]
    return {"pins": pins, "allow_tcp": [f"192.168.{i // 200}.{i % 200 + 1}:{8000 + i}" for i in range(200)],
            "allow_private": [f"10.{i}.0.0/16" for i in range(40)]}


def rules_of(text):
    return [line for line in text.splitlines() if line.startswith("add rule ")]


def test_a_release_of_thousands_of_pins_goes_to_nft_in_calls_of_bounded_size():
    release = big_release()
    text = VPN.egress_release_rules(release)
    calls = VPN.egress_calls(text)
    assert len(calls) > 10
    for number, call in enumerate(calls):
        assert len(call.encode()) < CALL_LIMIT, (number, len(call))
        assert nft_sim.netlink_estimate(call) < NETLINK_BOUND, (number, nft_sim.netlink_estimate(call))
        assert len(rules_of(call)) <= VPN.EGRESS_RULES_PER_CALL, number
    # every rule once, none lost (a pin, a target, a network each)
    assert len(rules_of(text)) == len(set(rules_of(text))) == 2400 + 200 + 40
    # and each opens what it did: the oracle of test_mcp_egress, with all the calls' rules in the chain "released"
    released = [line.replace(f"add rule inet {VPN.EGRESS_TABLE} released ", "") for line in rules_of(text)]
    table = VPN.egress_rules("session", own=["198.51.99.4"])
    for address, port in (release["pins"][0], release["pins"][1999], release["pins"][-1], ("192.168.0.1", 8000),
                          ("192.168.0.200", 8199)):
        assert verdict(table, address, "tcp", port, released=released) == "accept", (address, port)
        assert verdict(table, address, "tcp", port + 1, released=released) == "reject", (address, port)
    assert verdict(table, "10.39.7.7", "udp", 5353, released=released) == "accept"
    # a small release is one call, as before
    assert len(VPN.egress_calls(VPN.egress_release_rules({"pins": release["pins"][:3]}))) == 1


def test_the_watch_sends_a_big_release_call_by_call_and_says_a_call_nft_refused():
    sent = []

    def run(command, data=None):
        sent.append(data)
        return subprocess.CompletedProcess(command, 0, "", "")
    lines = iter([[json.dumps({"release": big_release(), "id": 4})], None])
    said = []
    VPN.watch_loop(lambda: set(), lambda seconds: next(lines), 0.01, set(), lambda **fields: said.append(fields), run,
                   {}, threading.Lock())
    assert len(sent) > 10 and all(nft_sim.netlink_estimate(data) < NETLINK_BOUND for data in sent)
    assert sum(len(rules_of(data)) for data in sent) == 2640
    assert said == [{"released": big_release(), "id": 4}]
    # a later call refused: said with which call, what was opened stays (only opens: never more than you released)
    sent.clear()

    def refusing(command, data=None):
        sent.append(data)
        return subprocess.CompletedProcess(command, 1 if len(sent) == 3 else 0, "", "netlink: Error: Message too long")
    lines = iter([[json.dumps({"release": big_release(), "id": 5})], None])
    said.clear()
    VPN.watch_loop(lambda: set(), lambda seconds: next(lines), 0.01, set(), lambda **fields: said.append(fields),
                   refusing, {}, threading.Lock())
    assert len(sent) == 3 and len(said) == 1 and said[0]["id"] == 5
    assert "Message too long" in said[0]["problem"] and "call 3 of" in said[0]["problem"]


EG = importlib.util.module_from_spec(importlib.util.spec_from_file_location(
    "sandbox_mcp_egress_batch", ROOT / "sandbox/mcp_egress.py"))
EG.__spec__.loader.exec_module(EG)


def test_a_call_of_a_long_egress_table_that_nft_refuses_is_named_with_its_size():
    """0.2.84: which call of an MCP server's egress table nft refused, of how many, and its size - in the message."""
    text = VPN.egress_rules("hosts", pins=egress_pins(900))
    calls = VPN.egress_calls(text)

    def run(command, input=None, **options):
        number = len([c for c in sent if c[-2:] == ["-f", "-"]])
        sent.append(command)
        refused = command[-2:] == ["-f", "-"] and number == 2
        return subprocess.CompletedProcess(command, 1 if refused else 0, "", "Error: Message too long" if refused else "")
    sent = []
    with pytest.raises(ValueError) as caught:
        EG.load_into_sandbox(1, text, "hosts", run=run, nft="nft")
    assert str(caught.value).startswith(f"loading the egress rules (call 3 of {len(calls)}, {len(calls[2].encode())} "
                                        "bytes) failed: Error: Message too long")
