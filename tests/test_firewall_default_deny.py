"""The firewall a start writes (agent_sandbox.firewall_rules) is default deny, judged on its text (no kernel needed):
every hook drops by policy, and what the output chain accepts before the start's own allowances is a short list of
exact rules - nothing else, in no variant of the options (review 0.2.77 f). The chains of the run's changes
(runtime, cut, mode) are empty here and filled by runtime_rules, cut_rules and mode_rules.

What these texts cannot show - a packet's fate in a kernel, conntrack's state - is stated in
docs/design/network-allowances.md and was not checked on a machine without nft."""
import importlib.util
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_default_deny", ROOT / "sandbox/agent_sandbox.py")
s = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s)

PROXY = {"port": s.PROXY_PORT, "loopback": [8080]}


def chains(text):
    """{chain name: [rule lines]} of a table's text, the chain's own header line first."""
    found, name = {}, None
    for line in text.splitlines():
        match = re.match(r" chain (\w+) \{(.*)$", line)
        if match:
            name = match[1]
            found[name] = [line.strip()]
            if line.rstrip().endswith("}"):
                name = None
        elif name and line.strip() == "}":
            name = None
        elif name:
            found[name].append(line.strip())
    return found


def start_rules(*options, proxy=True, log=True):
    a = s.parse_args(["codex", *options])
    return s.firewall_rules(a.allow, [], log=log, dns=s.nameservers(a), allow_all=a.egress_all_allow,
                            tcp=s.tcp_targets(a), proxy=PROXY if proxy else None)


# What the output chain of a start without any allowance accepts (before the chain "runtime" and the allowances).
UNCONDITIONAL = {
    'oifname "lo" accept',
    # (the SYN gate, 0.2.78: only established TCP and the ICMP errors the kernel answers with pass by state - a revoked
    # UDP, ICMP or SCTP flow does not ride on its conntrack state)
    "ct state established meta l4proto tcp accept",
    "ct state related meta l4proto { 1, 58 } accept",
    "ip6 hoplimit 255 icmpv6 type { nd-router-solicit, nd-neighbor-solicit, nd-neighbor-advert } accept",
    f"ct status dnat ip daddr 127.0.0.1 tcp dport {s.PROXY_PORT} accept",
    f"ct status dnat ip6 daddr ::1 tcp dport {s.PROXY_PORT} accept",
    # (0.2.84: UDP redirected to the relay - only what the udp_relay chain redirects, and a start without --allow-udp
    # redirects nothing)
    *(f"{rule} accept" for rule in s.RUNTIME.udp_relay_passes()),
    # (the start's allow-lists, one rule per named set (0.2.83): they accept only what the sets hold, and a start without
    # allowances adds no element to them - the test below)
    *s.RUNTIME.set_rules("start", "accept"),
}


@pytest.mark.parametrize("options", [(), ("--offline",), ("--allow-host", "example.org"), ("--allow-host-port", "8080")])
@pytest.mark.parametrize("proxy", [True, False])
def test_every_hook_drops_by_policy_and_the_output_chain_accepts_only_the_known_rules(options, proxy):
    table = chains(start_rules(*options, proxy=proxy))
    for name in ("input", "forward", "output"):
        assert "policy drop;" in table[name][0], name
    accepting = [rule for rule in table["output"][1:] if rule.endswith(" accept") or rule == "accept"]
    assert set(accepting) <= UNCONDITIONAL, sorted(set(accepting) - UNCONDITIONAL)
    # no rule of any chain other than the nat chain redirects, and none accepts every packet
    for name, rules in table.items():
        if name == "proxy":
            continue
        assert "accept" not in rules[1:], name
    elements = [line for line in start_rules(*options, proxy=proxy).splitlines() if " element " in line]
    assert all(" start_dns" not in line and " start_tcp" not in line and " start_nets" not in line
               and " start_https" not in line for line in elements), elements
    for rule in table["input"][1:]:
        assert rule in ('iifname "lo" accept', "ct state established,related accept",
                        "ip6 hoplimit 255 icmpv6 type { nd-router-advert, nd-neighbor-solicit, nd-neighbor-advert } "
                        "accept"), rule


def test_the_only_start_that_accepts_everything_is_egress_all():
    assert "  accept" not in chains(start_rules("--allow-host", "example.org"))["output"]
    assert "  accept" in start_rules("--egress-all-allow").splitlines()


def test_the_redirect_takes_every_tcp_connection_but_the_proxys_own_and_the_agents_own_loopback():
    """The proxy chain: its own user returns; the agent's loopback (not a forwarded host port) returns; the rest of TCP,
    every address, IPv4 and IPv6, is redirected to the proxy - a destination is judged there."""
    proxy_chain = chains(start_rules("--allow-host-port", "8080"))["proxy"]
    assert f"meta skuid {s.PROXY_UID} return" in proxy_chain
    assert "ip daddr 127.0.0.0/8 tcp dport != { 8080 } return" in proxy_chain
    assert "ip6 daddr ::1 tcp dport != { 8080 } return" in proxy_chain
    assert proxy_chain[-1] == f"meta l4proto tcp redirect to :{s.PROXY_PORT}"  # (the last rule: all the rest)
    assert not [rule for rule in proxy_chain[1:-1] if rule.endswith("accept")]


def nameserver_elements(text):
    """The `add element` lines of the sets of nameservers (port 53) of the firewall TEXT."""
    return [line for line in text.splitlines() if line.startswith("add element") and " start_dns" in line]


def test_a_start_without_dns_options_opens_no_port_53():
    for options in ((), ("--allow-host", "example.org"), ("--offline",)):
        assert not nameserver_elements(start_rules(*options))
    assert nameserver_elements(start_rules("--dns"))  # (a deliberate widening: the docs say so)
