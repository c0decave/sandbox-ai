"""Protocol names in the generated nftables rules must load in every image (CI 0.2.81: agents-live).

nft looks a protocol name up in /etc/protocols; the images carry no netbase, so that file is missing and only the few
names nft knows by itself resolve (tcp, udp, icmp). `ipv6-icmp` did not: "Could not resolve protocol name", the
firewall did not load and no sandbox and no MCP server started. Every other protocol is written as its number."""
import importlib.util
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_protocol_names", ROOT / "sandbox/agent_sandbox.py")
s = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s)
rt = s.RUNTIME

# The names nft resolves without /etc/protocols (what loaded in the CI's images); anything else as a number.
BUILT_IN = {"tcp", "udp", "icmp"}
PROTOCOL_MATCH = re.compile(r"(?:meta l4proto|ip protocol|ip6 nexthdr)\s+(\{\{?[^}]*\}\}?|\S+)")


def names(text):
    found = set()
    for match in PROTOCOL_MATCH.finditer(text):
        for word in match.group(1).strip("{} ").split(","):
            word = word.strip("{} ")
            if re.fullmatch(r"[a-z][a-z0-9-]*", word):  # (not a number, a set, a variable or a concatenation's ".")
                found.add(word)
    return found


@pytest.mark.parametrize("options", [(), ("--offline",), ("--allow-host", "example.org"), ("--allow-host-port", "8080")])
def test_a_starts_firewall_names_only_protocols_nft_knows_without_etc_protocols(options):
    a = s.parse_args(["codex", *options])
    text = s.firewall_rules(a.allow, [], log=True, dns=s.nameservers(a), allow_all=a.egress_all_allow,
                            tcp=s.tcp_targets(a), proxy={"port": s.PROXY_PORT, "loopback": [8080]})
    assert "l4proto" in text
    assert names(text) <= BUILT_IN, sorted(names(text) - BUILT_IN)


def test_the_kill_switch_names_only_protocols_nft_knows_without_etc_protocols():
    cut = {**rt.cut_settings({}), "modes": list(rt.CUT_MODES)}
    text = rt.cut_rules(cut)
    assert "l4proto" in text
    assert names(text) <= BUILT_IN, sorted(names(text) - BUILT_IN)


@pytest.mark.parametrize("source", sorted((ROOT / "sandbox").glob("*.py")), ids=lambda p: p.name)
def test_no_rule_generator_writes_a_protocol_name_from_etc_protocols(source):
    """The permanent guard: a name in a generator's text (an f-string's {{ }} included) is one nft knows by itself."""
    text = source.read_text(encoding="utf-8")
    code = "\n".join(line.split("  #")[0] for line in text.splitlines() if not line.lstrip().startswith("#"))
    unknown = names(code) - BUILT_IN
    assert not unknown, sorted(unknown)
