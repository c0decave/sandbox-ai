"""An MCP server's egress table keeps its pins in sets too (0.2.83): no call to nft grows with them (the reason and the
design: tests/test_nft_batch_size.py)."""
import importlib.util
from pathlib import Path
import subprocess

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
