"""No call to nft grows with the allow-list (0.2.83).

A session with many allowed names (a CDN answers with dozens of addresses each) could not start: inside the sandbox
`nft -f firewall.nft` failed with "netlink: Error: Could not process rule: Message too long". The firewall had one rule
for each address, and nft sends a whole batch in one message on one netlink socket; for a big batch it raises the
socket's send buffer with SO_SNDBUFFORCE, which needs CAP_NET_ADMIN in the INITIAL user namespace - a rootless
container has none, the buffer stays at net.core.wmem_max (about 208 KiB) and a batch above it fails (EMSGSIZE).

Now the allow-lists are in named sets and each chain has one rule for each set; the addresses come in calls of at most
runtime.ELEMENTS_PER_CALL elements (the file has them after the table, between comment lines), and a change during the
run adds and takes back only what differs. These tests hold the sizes (the text of each call, the elements in it,
the rules that do not depend on the list), that the table and the verdicts are the same as with a rule for each address
(an oracle with the old rules, below), that the changes of a run apply in calls of bounded size and in an order that
never lets through more than the old or the new state, and what happens when a call fails half-way (tests/test_nft_batch_rollback.py). What the kernel
makes of the set syntax: tests/test_nft_batch_live.py (CI)."""
import importlib.util
import ipaddress
from pathlib import Path
import re
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nft_sim  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_nft_batch_size", ROOT / "sandbox/agent_sandbox.py")
s = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s)
rt = s.RUNTIME

CALL_LIMIT = 64 * 1024          # the bound a call's text keeps (a netlink message of it is smaller than three times that)
SMALLEST_WMEM_MAX = 212992      # net.core.wmem_max of a stock kernel: what a rootless container's socket buffer stays at
NETLINK_PER_ELEMENT = 160       # generous: bytes of netlink for one element of the widest key (IPv6 . proto . port)


def many_addresses(count):
    """COUNT distinct addresses of the documentation ranges, none next to another (a list of neighbours collapses to a
    few intervals, which a real allow-list - names behind CDNs - does not)."""
    v4 = [f"{prefix}.{i}" for prefix in ("192.0.2", "198.51.100", "203.0.113") for i in range(1, 256, 2)]
    return (v4 + [f"2001:db8:{i:x}::1" for i in range(1, count - len(v4) + 1)])[:count]


TCP = [(f"192.0.2.{i % 256}", 1000 + i) for i in range(500)] + \
    [(str(ipaddress.ip_address(f"2001:db8:f::{i:x}")), 2000 + i) for i in range(100)]
NETS = ["198.51.100.0/24", "2001:db8:ff00::/40"]
OPTIONS = dict(log=True, dns=["192.0.2.53", "2001:db8::53"], proxy={"port": 3128, "loopback": [8080]},
               gate={"ask": False})


def elements_in(call):
    """How many elements the `add element` / `delete element` commands of the call TEXT carry."""
    return sum(line.count(",") + 1 for line in call.splitlines() if " element " in line)


def big_firewall(count=5000, **more):
    return s.firewall_rules(NETS, many_addresses(count), tcp=TCP, **{**OPTIONS, **more})


# --- the start's firewall: sizes -----------------------------------------------------------------------------------------

def test_5000_addresses_500_pairs_and_networks_come_in_calls_that_stay_small():
    calls = rt.firewall_calls(big_firewall())
    assert len(calls) > 20  # (5000 addresses, 600 pairs: in calls of at most ELEMENTS_PER_CALL)
    for number, call in enumerate(calls):
        assert len(call.encode()) < CALL_LIMIT, (number, len(call))
        assert elements_in(call) <= rt.ELEMENTS_PER_CALL, (number, elements_in(call))
        assert all(len(line) < 8192 for line in call.splitlines()), number  # (no line with a thousand addresses)
    # the numbers behind the bound: a call of the largest number of the widest elements, in netlink bytes, is far below
    # what a rootless container's socket sends (the buffer's cap, SMALLEST_WMEM_MAX)
    assert rt.ELEMENTS_PER_CALL * NETLINK_PER_ELEMENT + rt.CALL_BYTES < SMALLEST_WMEM_MAX // 2
    assert rt.CALL_BYTES <= CALL_LIMIT
    # nothing is lost or doubled: every element is in the file once
    text = "\n".join(calls)
    table = nft_sim.Ruleset(text)
    assert len(table.members["start_https4"]) == 384 and len(table.members["start_https6"]) == 5000 - 384
    assert len(table.members["start_tcp4"]) == 500 and len(table.members["start_tcp6"]) == 100
    assert len(table.members["start_nets4"]) == len(table.members["start_nets6"]) == 1


def test_the_rules_do_not_depend_on_how_long_the_lists_are():
    """The first call (the table) is the same for 5000 addresses as for none: one rule for each set."""
    small = s.firewall_rules(NETS, [], tcp=TCP[:1], **OPTIONS)
    big = big_firewall()
    first = lambda text: rt.firewall_calls(text)[0].split("\nadd element")[0]  # noqa: E731
    assert first(small) == first(big)
    assert first(big).count("\n") < 200 and len(first(big)) < 16384


def test_a_start_that_fits_one_call_is_one_call_as_before():
    """A short allow-list: the table and its elements are loaded in one call - nothing is loaded when anything is wrong."""
    text = s.firewall_rules(NETS, many_addresses(100), tcp=TCP[:5], **OPTIONS)
    assert len(rt.firewall_calls(text)) == 1 and rt.CALL_MARK not in text
    assert len(rt.firewall_calls(big_firewall())) > 1


def test_every_address_is_accepted_where_it_was_and_nowhere_else():
    """The big firewall's verdicts, by packets (nft_sim): the listed addresses at port 443, the pairs at their port, the
    networks at any port, the nameservers at 53 - and no address next to them."""
    addresses = many_addresses(5000)
    # (dial first, review of ARTEX r2: a pair's or a network's port is held until the proxy's own dial answered it -
    # held here, open once the dial found it open; an allowed name's HTTPS and the nameservers are never held)
    held = nft_sim.Ruleset(big_firewall())
    assert held.verdict(nft_sim.Packet(TCP[0][0], "tcp", TCP[0][1])) == "drop"
    dialed = [(address, port, "open") for address, port in (TCP[0], TCP[499], TCP[-1])]
    dialed += [(address, 1, "open") for address in ("198.51.100.77", "2001:db8:ff00:1::5")]
    table = nft_sim.Ruleset(big_firewall() + rt.probe_script(dialed))
    for address in (addresses[0], addresses[383], addresses[384], addresses[2500], addresses[-1]):
        assert table.verdict(nft_sim.Packet(address, "tcp", 443)) == "accept", address
        assert table.verdict(nft_sim.Packet(address, "tcp", 80)) == "drop", address
        assert table.verdict(nft_sim.Packet(address, "udp", 443)) == "drop", address
    for address, port in (TCP[0], TCP[499], TCP[-1]):
        assert table.verdict(nft_sim.Packet(address, "tcp", port)) == "accept", (address, port)
        assert table.verdict(nft_sim.Packet(address, "tcp", port + 1)) == "drop", (address, port)
    for address in ("198.51.100.77", "2001:db8:ff00:1::5"):
        assert table.verdict(nft_sim.Packet(address, "tcp", 1)) == "accept", address
    for address in ("192.0.2.53", "2001:db8::53"):
        assert [table.verdict(nft_sim.Packet(address, proto, 53)) for proto in ("udp", "tcp")] == ["accept"] * 2
    for address in ("192.0.2.2", "203.0.113.254", "2001:db8:1::2", "1.1.1.1", "2001:4860:4860::8888"):
        assert table.verdict(nft_sim.Packet(address, "tcp", 443)) == "drop", address


# --- the elements ----------------------------------------------------------------------------------------------------------

def test_elements_never_overlap_in_an_interval_set_and_a_set_of_everything_is_two_halves():
    elements = rt.set_elements("https", 4, ["192.0.2.0/24", "192.0.2.7", "192.0.2.0/25", "198.51.100.1", "2001:db8::1"])
    assert elements == ["192.0.2.0/24", "198.51.100.1"]
    assert rt.set_elements("nets", 4, ["10.0.0.0/25", "10.0.0.128/25", "10.0.0.5"]) == ["10.0.0.0/25", "10.0.0.128/25"]
    assert rt.set_elements("nets", 4, ["0.0.0.0/0"]) == ["0.0.0.0/1", "128.0.0.0/1"]
    assert rt.set_elements("nets", 6, ["::/0", "2001:db8::/32"]) == ["::/1", "8000::/1"]
    assert rt.set_elements("tcp", 6, [("2001:db8::5", 22), ("192.0.2.1", 22)]) == ["2001:db8::5 . 6 . 22"]
    assert rt.set_elements("dns", 4, ["192.0.2.2", "2001:db8::2", "192.0.2.2"]) == ["192.0.2.2"]
    with pytest.raises(ValueError):
        rt.set_elements("dns", 4, ["192.0.2.2; accept"])


def test_no_start_rule_names_an_address():
    """The text of the table has no address of the lists in a rule of any chain: they are in sets."""
    table = rt.firewall_calls(big_firewall())[0].split("\nadd element")[0]
    rules = [line for line in table.splitlines() if "daddr" in line]
    assert rules and not [line for line in rules if "@" not in line and "127." not in line and "::1" not in line]
    assert not [line for line in table.splitlines()
                if any(address in line for address in ("192.0.2.", "198.51.100.", "203.0.113.", "2001:db8:"))]


# --- the oracle: a rule for each address, as before 0.2.83 ---------------------------------------------------------------

def legacy_table(networks, addresses, tcp, dns, gate):
    """The output chain (and, with GATE, the chain the redirect to the proxy jumps to) as 0.2.82 wrote it: one rule for
    each address. The sets' firewall must judge every packet the same."""
    def family(net):
        return "ip" if net.version == 4 else "ip6"
    output, proxied = [], []
    for raw in networks:
        net = ipaddress.ip_network(raw, strict=False)
        output.append(f"{family(net)} daddr {net} accept")
        proxied.append(f"ct original {family(net)} daddr {net} accept")
    for raw in sorted(set(addresses)):
        net = ipaddress.ip_network(raw, strict=False)
        dest = net.network_address if net.num_addresses == 1 else net
        output.append(f"{family(net)} daddr {dest} tcp dport 443 accept")
        proxied.append(f"ct original {family(net)} daddr {net} meta l4proto tcp ct original proto-dst 443 accept")
    for raw, port in tcp:
        addr = ipaddress.ip_address(raw)
        output.append(f"{family(addr)} daddr {addr} tcp dport {port} accept")
        proxied.append(f"ct original {family(addr)} daddr {addr} meta l4proto tcp ct original proto-dst {port} accept")
    for raw in dns:
        addr = ipaddress.ip_address(raw)
        output += [f"{family(addr)} daddr {addr} {proto} dport 53 accept" for proto in ("udp", "tcp")]
        proxied.append(f"ct original {family(addr)} daddr {addr} meta l4proto tcp ct original proto-dst 53 accept")
    lines = ["table inet agent_sandbox {", " chain proxied {", *[f"  {rule}" for rule in proxied], "  drop", " }",
             " chain output { type filter hook output priority 0; policy drop;"]
    if gate:
        lines.append("  ct status dnat ip daddr 127.0.0.1 tcp dport 3128 jump proxied")
        lines.append("  ct status dnat ip6 daddr ::1 tcp dport 3128 jump proxied")
    lines += [f"  {rule}" for rule in output] + [" }", "}", ""]
    return "\n".join(lines)


SMALL = {"networks": ["198.51.100.0/28", "2001:db8:a::/48", "192.0.2.128/25"],
         "addresses": ["203.0.113.9", "203.0.113.16/30", "2001:db8:b::7", "2001:db8:c::/64", "192.0.2.130"],
         "tcp": [("192.0.2.1", 8080), ("192.0.2.1", 8081), ("2001:db8:d::1", 22)],
         "dns": ["192.0.2.53", "2001:db8::53"]}
PROBE_ADDRESSES = ["198.51.100.3", "198.51.100.17", "2001:db8:a::99", "2001:db9:a::99", "192.0.2.129", "192.0.2.5",
                   "192.0.2.130", "203.0.113.9", "203.0.113.10", "203.0.113.17", "203.0.113.20", "2001:db8:b::7",
                   "2001:db8:b::8", "2001:db8:c::ffff", "2001:db8:c:1::1", "192.0.2.1", "2001:db8:d::1", "192.0.2.53",
                   "2001:db8::53", "2001:db8::54", "1.1.1.1"]
PROBE_PORTS = (443, 80, 53, 22, 8080, 8081, 8082)


@pytest.mark.parametrize("gate", [False, True])
def test_the_sets_judge_every_packet_as_a_rule_for_each_address_did(gate):
    options = {"proxy": {"port": 3128, "loopback": []}, "gate": {"ask": False}} if gate else {}
    # (dial first: with the gate, every destination as the proxy's dial found it open - what the old table let through)
    dialed = rt.probe_script([(address, port, "open") for address in PROBE_ADDRESSES for port in PROBE_PORTS]) \
        if gate else ""
    new = nft_sim.Ruleset(s.firewall_rules(SMALL["networks"], SMALL["addresses"], dns=SMALL["dns"],
                                           tcp=SMALL["tcp"], **options) + dialed)
    old = nft_sim.Ruleset(legacy_table(**SMALL, gate=gate))
    judged = 0
    for address in PROBE_ADDRESSES:
        for protocol in ("tcp", "udp"):
            for port in PROBE_PORTS:
                packets = [nft_sim.Packet(address, protocol, port)]
                if gate and protocol == "tcp":  # (the proxy's redirect: its loopback port, the destination meant in ct original)
                    loopback = "127.0.0.1" if ":" not in address else "::1"
                    packets = [nft_sim.Packet(loopback, "tcp", 3128, dnat=True, original=(address, port))]
                for packet in packets:
                    other = nft_sim.Packet(packet.dst, packet.proto, packet.dport, dnat=packet.dnat,
                                           original=packet.original)
                    assert new.verdict(packet) == old.verdict(other), (address, protocol, port, gate)
                    judged += 1
    assert judged == len(PROBE_ADDRESSES) * len(PROBE_PORTS) * 2


# --- the changes of a run ----------------------------------------------------------------------------------------------------

START = {"https": ["192.0.2.10/32"], "nets": [], "tcp": [], "loopback": [8080]}
SETTINGS = {"host_ports": [8080], "api": {"https": ["192.0.2.10"], "tcp": [["10.0.0.5", 11434]], "loopback": [],
                                          "names": []}, "tor": False, "bypass": [], "machine_host": None}


def start_table(addresses=("192.0.2.10",)):
    return s.firewall_rules([], list(addresses), log=True, proxy={"port": 3128, "loopback": [8080]}, gate={"ask": False})


class Kernel:
    """What nft would hold: the start's table and every call applied to it (nft_sim checks each one as nft does - a set
    that is not declared, an element that is not there, an interval that overlaps - and the ordering of a call's lines).
    Each call's text is kept; a call with more than the bound is a failure here as it is in the container."""

    def __init__(self, fail_at=None, start=("192.0.2.10",)):
        self.calls, self.table, self.fail_at = [], nft_sim.Ruleset(start_table(start)), fail_at

    def __call__(self, script):
        assert len(script.encode()) < CALL_LIMIT, len(script)
        assert elements_in(script) <= rt.ELEMENTS_PER_CALL, elements_in(script)
        if self.fail_at is not None and len(self.calls) == self.fail_at:
            raise OSError("nft said no")
        self.table.parse(script)
        self.calls.append(script)


def network(kernel, start=("192.0.2.10/32",)):
    found = rt.RuntimeNetwork({**START, "https": list(start)}, None, kernel)
    found.gated, found.proxied = True, True
    found.cut_settings = rt.cut_settings(SETTINGS)
    found.start_base = rt.mode_base({"all": False, "nets": [], "https": list(start), "tcp": [], "dns": [],
                                     "loopback": [8080], "passes": s.firewall_passes({"port": 3128}), "log": True})
    return found


def collapsed(addresses):
    """The networks an interval set holds for the addresses (one inside another is not held twice)."""
    return {ipaddress.ip_network(element) for version in (4, 6) for element in rt.set_elements("https", version, addresses)}


def held(table, prefix):
    """(the networks the sets nets and https of PREFIX hold, the (address, port) pairs of its tcp sets)."""
    return ({net for kind in ("nets", "https") for v in (4, 6) for (net,) in table.members.get(f"{prefix}_{kind}{v}", ())},
            {(str(addr.network_address), port) for v in (4, 6)
             for addr, _, port in table.members.get(f"{prefix}_tcp{v}", ())})


def test_5000_addresses_allowed_in_one_request_go_to_nft_in_small_calls_and_arrive():
    kernel = Kernel()
    run = network(kernel)
    wanted = many_addresses(5000)
    run.change({"op": "allow", "https": wanted, "tcp": [list(pair) for pair in TCP]})
    assert len(kernel.calls) > 20
    https, pairs = held(kernel.table, "run")
    assert https == collapsed(wanted) and pairs == set(TCP)
    # the gate looks at the same: the start's own, and what is allowed now
    assert held(kernel.table, "gate")[0] == collapsed([*wanted, "192.0.2.10"])
    for address in (wanted[0], wanted[-1]):
        assert kernel.table.verdict(nft_sim.Packet(address, "tcp", 443)) == "accept", address
        assert kernel.table.verdict(nft_sim.Packet(address, "tcp", 80)) == "drop", address
    # again: nothing to send but the rules (a change of one address is one call, and says only that address)
    kernel.calls.clear()
    run.change({"op": "allow", "https": ["203.0.113.78"]})
    assert len(kernel.calls) == 1 and "add element inet agent_sandbox run_https4 { 203.0.113.78 }" in kernel.calls[0]
    assert elements_in(kernel.calls[0]) == 2  # (the run's set and the gate's: not the 5000 again)


def test_a_revoke_of_thousands_takes_back_exactly_those_and_never_opens_more_than_either_state():
    kernel = Kernel()
    run = network(kernel)
    wanted = many_addresses(3000)
    run.change({"op": "allow", "https": wanted})
    gone, kept = wanted[:2000], wanted[2000:]
    kernel.calls.clear()
    seen = []
    original = kernel.__call__

    def watched(script):
        original(script)
        seen.append({address: kernel.table.verdict(nft_sim.Packet(address, "tcp", 443)) for address in (gone[5], kept[5])})
    run.apply_rules = watched
    run.change({"op": "revoke", "https": gone})
    assert len(kernel.calls) > 1
    https, _ = held(kernel.table, "run")
    assert https == collapsed(kept)
    assert all(kernel.table.verdict(nft_sim.Packet(address, "tcp", 443)) == "drop" for address in gone[:50])
    assert all(kernel.table.verdict(nft_sim.Packet(address, "tcp", 443)) == "accept" for address in kept[:50])
    # (a revoke takes back first: no step lets an address through that the old and the new state both refuse, and the one
    # it keeps is let through at every step - the sets it looks in only lose elements)
    assert all(step[kept[5]] == "accept" for step in seen) and seen[-1][gone[5]] == "drop"


def test_a_mode_that_starts_has_its_sets_before_its_rules_so_no_allowed_destination_is_cut_for_a_moment():
    """The mode chain drops what it does not return: its sets are filled in calls before the call with the rules - an
    allowed address is let through at every step; one the mode takes away is let through until the rules call, never after."""
    start = [*many_addresses(1500), "192.0.2.10"]
    kernel = Kernel(start=start)
    run = network(kernel, start)
    kept, taken = many_addresses(1500)[3], many_addresses(1500)[900]
    narrowed = {"all": False, "nets": [], "https": [*many_addresses(1500)[:700], "192.0.2.10/32"], "tcp": [], "dns": [],
                "loopback": [8080]}
    assert kept in narrowed["https"] and taken not in narrowed["https"]
    steps = []
    original = kernel.__call__

    def watched(script):
        original(script)
        steps.append(([kernel.table.verdict(nft_sim.Packet(a, "tcp", 443)) for a in (kept, taken)],
                      "add rule inet agent_sandbox mode drop" in script))
    run.apply_rules = watched
    run.set_base(narrowed)
    assert len(steps) > 2
    assert all(step[0][0] == "accept" for step in steps)  # the kept one at every step
    first_rules = next(number for number, step in enumerate(steps) if step[1])
    assert first_rules > 0  # (the sets came first)
    assert all(step[0][1] == "accept" for step in steps[:first_rules])
    assert all(step[0][1] == "drop" for step in steps[first_rules:])


def test_taking_back_the_cut_and_a_mode_empties_their_sets_after_the_rules():
    kernel = Kernel()
    run = network(kernel)
    run.set_cut("api")
    api = {"cut_api_https4": {("192.0.2.10",)}}
    assert {name: {tuple(str(part.network_address) for part in key) for key in found}
            for name, found in kernel.table.members.items() if name == "cut_api_https4"} == api
    kernel.calls.clear()
    run.set_cut("off")
    assert not any(kernel.table.members[name] for name in rt.cut_sets(None))
    assert "delete element inet agent_sandbox cut_api_https4 { 192.0.2.10 }" in kernel.calls[-1]
    # the rules (the chain emptied) come before the elements go: the cut is not weaker for a moment than it was
    script = kernel.calls[-1]
    assert script.index("flush chain inet agent_sandbox cut\n") < script.index("delete element")


# --- the bootstrap ------------------------------------------------------------------------------------------------------------

class FakeNft:
    def __init__(self, fail_call=None):
        self.calls, self.fail_call = [], fail_call

    def __call__(self, command, **kwargs):
        self.calls.append((command, kwargs.get("input")))
        loading = command[:3] == ["nft", "-f", "-"]
        if loading and self.fail_call == sum(1 for c, _ in self.calls if c[:3] == ["nft", "-f", "-"]) - 1:
            raise subprocess.CalledProcessError(1, command, stderr="Error: Could not process rule: Message too long")
        return subprocess.CompletedProcess(command, 0, "", "")


def test_the_bootstrap_loads_the_table_and_then_the_elements_each_in_a_call_of_bounded_size(monkeypatch):
    fake = FakeNft()
    monkeypatch.setattr(rt.subprocess, "run", fake)
    text = big_firewall()
    rt.load_firewall(text)
    loads = [data for command, data in fake.calls]
    assert len(loads) == len(rt.firewall_calls(text)) > 20 and all(len(data.encode()) < CALL_LIMIT for data in loads)
    assert loads[0].startswith("table inet agent_sandbox {") and "add element" not in loads[0].split("\n}\n")[0]
    # every command is one the table accepts, in the order the file has them (the table, then the elements)
    nft_sim.Ruleset("".join(loads))


def test_a_call_that_nft_refuses_after_the_first_deletes_the_table_so_that_nothing_is_half_loaded(monkeypatch):
    fake = FakeNft(fail_call=3)
    monkeypatch.setattr(rt.subprocess, "run", fake)
    with pytest.raises(subprocess.CalledProcessError):
        rt.load_firewall(big_firewall())
    assert fake.calls[-1][0] == ["nft", "delete", "table", "inet", "agent_sandbox"]
    # the first call failing: nothing was loaded, nothing to delete
    fake = FakeNft(fail_call=0)
    monkeypatch.setattr(rt.subprocess, "run", fake)
    with pytest.raises(subprocess.CalledProcessError):
        rt.load_firewall(big_firewall())
    assert len(fake.calls) == 1



# --- a session with everything (0.2.84): no call above what a rootless container's socket sends ---------------------------
#
# The numbers above are by the text; here every call of the start and of a run's changes, for a session with all there
# is at once, by a generous estimate of its netlink (nft_sim.netlink_estimate: about ten bytes for a character of a rule,
# NETLINK_PER_ELEMENT for an element), against the smallest socket buffer. What grows with an input is in sets (the
# addresses, the pairs, the networks, the nameservers, what the human denied); the rest is bounded by the run's own
# limits: the host ports a kill switch tells apart (runtime.CUT_PORTS), the ports relayed at a time (RELAY_PORTS).

NETLINK_BOUND = SMALLEST_WMEM_MAX * 3 // 4


def everything():
    """300 allowed names with 40 addresses each (20 IPv4, 20 IPv6), 200 --allow-tcp pairs, 70 networks, three
    nameservers, CUT_PORTS host ports; a VPN's marks, the lent tunnel, the Mac's address, the SYN gate, the log."""
    names = {f"n{i}.example.com": [f"203.0.{i // 2 % 256}.{(i % 2) * 120 + j + 1}" for j in range(20)] +
             [f"2001:db8:{i:x}:{j:x}::1" for j in range(20)] for i in range(300)}
    addresses = [address for found in names.values() for address in found]
    tcp = [(f"192.0.2.{i % 250 + 1}", 1000 + i) for i in range(150)] + \
        [(f"2001:db8:ff::{i:x}", 2000 + i) for i in range(50)]
    nets = [f"198.51.{i}.0/24" for i in range(50)] + [f"2001:db8:{i:x}00::/40" for i in range(1, 21)]
    ports = list(range(3000, 3000 + rt.CUT_PORTS))
    return addresses, tcp, nets, ports


def test_every_call_of_a_session_with_everything_stays_below_the_socket():
    addresses, tcp, nets, ports = everything()
    text = s.firewall_rules(nets, addresses, log=True, dns=["192.0.2.53", "2001:db8::53", "198.51.100.53"], tcp=tcp,
                            proxy={"port": 3128, "loopback": ports}, vpn_mark="meta mark 0xca6c", check_mark=0xca6d,
                            lend_mark=0xca6e, machine_host="192.168.127.254", gate={"ask": False})
    calls = rt.firewall_calls(text)
    assert len(calls) > 40
    sizes = [nft_sim.netlink_estimate(call) for call in calls]
    assert max(sizes) < NETLINK_BOUND, sizes
    assert sum(len(found) for found in nft_sim.Ruleset(text).members.values()) > 12000  # (all of it is there)


def test_every_change_of_a_run_with_everything_stays_below_the_socket():
    addresses, tcp, nets, ports = everything()
    sent = []

    class Relay:
        def __init__(self, port, directory, **options):
            self.port, self.allowed = port, None

        def close(self):
            pass

        def __getattr__(self, name):  # (what a cut asks of a relay: nothing to do here)
            return lambda *args, **kwargs: None
    run = rt.RuntimeNetwork({"https": addresses[:3000], "nets": [], "tcp": [], "loopback": ports}, None, sent.append)
    run.gated, run.proxied, run.relay_dir, run.relay_factory = True, True, "/nonexistent", Relay
    run.cut_settings = rt.cut_settings({"host_ports": ports, "api": {
        "https": addresses[:rt.CUT_API_LIMIT], "tcp": [list(pair) for pair in tcp], "loopback": ports[:8], "names": []},
        "tor": False, "bypass": [], "machine_host": "192.168.127.254"})
    run.vpn_mark, run.lend_mark = "meta mark 0xca6c", 0xca6e
    run.start_base = rt.mode_base({"all": False, "nets": nets, "https": addresses[:3000], "tcp": [list(p) for p in tcp],
                                   "dns": ["192.0.2.53"], "loopback": ports, "passes": s.firewall_passes({"port": 3128}),
                                   "log": True})
    run.change({"op": "allow", "https": addresses, "tcp": [list(pair) for pair in tcp], "nets": nets,
                "host_ports": list(range(4000, 4000 + rt.RELAY_PORTS))})
    run.set_refused([(address, 443) for address in addresses[:3000]])
    for cut in ("api", "remote", "local", "all", "off"):
        run.set_cut(cut)
    run.set_base({"all": False, "nets": nets[:5], "https": addresses[:100], "tcp": [], "dns": [], "loopback": ports[:3]})
    run.change({"op": "revoke", "https": addresses[:6000]})
    assert len(sent) > 100
    sizes = [nft_sim.netlink_estimate(call) for call in sent]
    assert max(sizes) < NETLINK_BOUND, max(sizes)
