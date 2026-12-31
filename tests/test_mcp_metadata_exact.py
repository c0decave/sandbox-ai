"""A cloud's metadata service named by the human (the user's decisions, 2026-12-27 and 2026-12-28: "the human decides").

`mcp add|set NAME --allow-tcp 169.254.169.254:80` (and `mcp allow`, the app's and the web's release of an address and
port) opens exactly that address and port for the server, with a warning of what it hands the server: this host's
cloud credentials (an EC2 instance role for a terraform or kubernetes server, an IMDS audit). Since 0.2.90 a network
you name that holds one (--allow-private 169.254.0.0/16, the /32 of it, 128.0.0.0/1) and another notation of the
address ([::ffff:169.254.169.254]:80) open it too, with the same warning - as the agent's own --allow-net range always
did (now with that warning as well). What is not the human's explicit choice still never opens it: a kind's own
reach ("lan"), every address, a DNS name that resolves there, a pin, a redirect to it, another port of an address:port,
another metadata service. The human's kill switch (net cut) cuts it as everything else; a refusal record offers no
release."""
import importlib.util
import ipaddress
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_mcp_egress import verdict  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("sandbox_vpn_runtime_metadata_test", "vpn_runtime.py")
eg = load("sandbox_mcp_egress_metadata_test", "mcp_egress.py")
m = load("sandbox_mcp_metadata_test", "mcp.py")
METADATA = ("169.254.169.254", "169.254.170.2", "169.254.170.23", "100.100.100.200", "fd00:ec2::254", "fd00:ec2::23")
KINDS = ("internet", "lan", "targets", "hosts", "session")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()


def rules_of(kind, **given):
    pins = [("93.184.216.34", 443)] if kind == "hosts" else []
    return rt.egress_rules(kind, pins=pins, **given)


def released(text):
    return [line.replace("add rule inet sandbox_ai_mcp_egress released ", "") for line in text.splitlines()
            if line.startswith("add rule ")]


@pytest.mark.parametrize("kind", KINDS)
def test_the_address_and_port_you_name_is_reached_and_nothing_else_of_it(kind):
    rules = rules_of(kind, allow_tcp=["169.254.169.254:80", "[fd00:ec2::254]:80"])
    assert verdict(rules, "169.254.169.254", "tcp", 80) == "accept"
    assert verdict(rules, "fd00:ec2::254", "tcp", 80) == "accept"
    for address, proto, port in (("169.254.169.254", "tcp", 443), ("169.254.169.254", "udp", 80),
                                 ("169.254.169.254", "tcp", 8080), ("169.254.170.2", "tcp", 80),
                                 ("100.100.100.200", "tcp", 80), ("fd00:ec2::23", "tcp", 80)):
        assert verdict(rules, address, proto, port) == "reject", (kind, address, proto, port)


def held(network):
    """The metadata services NETWORK holds (an IPv4-mapped one as its IPv4 network)."""
    net = ipaddress.ip_network(network, strict=False)
    mapped = ipaddress.ip_network("::ffff:0:0/96")
    if net.version == 6 and net.subnet_of(mapped):
        net = ipaddress.ip_network(f"{ipaddress.ip_address(int(net.network_address) & 0xFFFFFFFF)}/{net.prefixlen - 96}")
    return [address for address in METADATA if ipaddress.ip_address(address).version == net.version
            and ipaddress.ip_address(address) in net]


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("network", ["169.254.0.0/16", "169.254.169.254/32", "169.254.169.0/24", "128.0.0.0/1",
                                     "0.0.0.0/1", "fd00::/8", "fd00:ec2::254/128", "::/1", "::ffff:169.254.0.0/112"])
def test_a_network_you_name_that_holds_it_opens_it(kind, network):
    """--allow-private (a range, a wildcard of every address of a half, the /32 of it, an IPv4-mapped notation of it):
    the human's decision (2026-12-28) - every metadata service it holds is reached, on every port, as the rest of it;
    one it does not hold stays refused (0.2.89 refused them all: changed by that decision)."""
    rules = rules_of(kind, allow_private=[network])
    inside = held(network)
    assert inside or network == "::/1"
    for address in METADATA:
        for port in (80, 443):
            want = "accept" if address in inside else "reject"
            assert verdict(rules, address, "tcp", port) == want, (kind, network, address, port)


@pytest.mark.parametrize("kind", KINDS)
def test_no_kind_of_its_own_reaches_it(kind):
    """What the human did not name never opens it: a kind's own reach (lan: your whole network) nor a network of
    yours beside it."""
    rules = rules_of(kind, allow_private=["10.0.0.0/8", "169.254.1.0/24"])
    for address in METADATA:
        assert verdict(rules, address, "tcp", 80) == "reject", (kind, address)


def test_every_address_is_no_way_to_it():
    with pytest.raises(ValueError, match="every address"):
        m.checked_allowed("allow_private", ["0.0.0.0/0"], "--allow-private")
    with pytest.raises(ValueError, match="every address"):
        rt.egress_release_rules({"allow_private": ["::/0"]})


@pytest.mark.parametrize("kind", ["hosts", "targets"])
def test_a_name_that_resolves_there_never_opens_it(kind):
    """A name (a catalog host, --allow-host NAME:PORT, a DNS answer rebinding to it) is never pinned to a metadata
    service, whatever it resolved to - also beside one you named exactly."""
    with pytest.raises(ValueError, match="no (usable|public) address"):
        rt.egress_pins(["meta.example.org:80"], {"meta.example.org": ["169.254.169.254"]}, private=kind == "targets")
    pins, names, dropped = rt.egress_pins(["meta.example.org:80"], {"meta.example.org": ["169.254.169.254",
                                                                                        "93.184.216.34"]},
                                          private=kind == "targets")
    assert pins == [("93.184.216.34", 80)] and dropped == ["meta.example.org -> 169.254.169.254"]
    with pytest.raises(ValueError, match="metadata service"):
        rt.egress_rules("targets", pins=[("169.254.169.254", 80)])


def test_a_session_servers_lookup_never_pins_it():
    """A "session" server's names: only public answers are pinned (the gate), so a name that points there opens
    nothing; and a pin of it, as the gate or the repin would send it, is refused by the release."""
    sm = load("sandbox_mcp_session_metadata_test", "mcp_session_egress.py")
    assert not sm.Gate.is_public("169.254.169.254") and not eg.public_for_the_table("169.254.169.254")
    with pytest.raises(ValueError, match="metadata service"):
        rt.egress_release_rules({"pins": [["169.254.169.254", 80]]})


def test_a_release_while_it_runs_opens_what_you_name():
    """mcp allow NAME --allow-tcp 169.254.169.254:80 (the watch's release): that address and port; a network you name
    that holds it and another notation of it too (2026-12-28: the human decides); a pin never - and the kill switch at
    the head of the released chain cuts it."""
    rules = rules_of("internet")
    assert verdict(rules, "169.254.169.254", "tcp", 80) == "reject"
    opened = released(rt.egress_release_rules({"allow_tcp": ["169.254.169.254:80"]}))
    assert verdict(rules, "169.254.169.254", "tcp", 80, released=opened) == "accept"
    assert verdict(rules, "169.254.169.254", "tcp", 81, released=opened) == "reject"
    assert verdict(rules, "169.254.170.2", "tcp", 80, released=opened) == "reject"
    for given, reached in (({"allow_private": ["169.254.169.254/32"]}, ["169.254.169.254"]),
                           ({"allow_private": ["169.254.0.0/16"]}, ["169.254.169.254", "169.254.170.2"]),
                           ({"allow_private": ["::ffff:169.254.169.254/128"]}, ["169.254.169.254"]),
                           ({"allow_private": ["fd00:ec2::/64"]}, ["fd00:ec2::254", "fd00:ec2::23"]),
                           ({"allow_tcp": ["[::ffff:169.254.169.254]:80"]}, ["169.254.169.254"]),
                           ({"allow_tcp": ["[::ffff:a9fe:a9fe]:80"]}, ["169.254.169.254"])):
        opened = released(rt.egress_release_rules(given))
        for address in reached:
            assert verdict(rules, address, "tcp", 80, released=opened) == "accept", (given, address)
        assert verdict(rules, "100.100.100.200", "tcp", 80, released=opened) == "reject", given
    with pytest.raises(ValueError, match="metadata service"):
        rt.egress_release_rules({"pins": [["169.254.169.254", 80]]})
    # The kill switch: the flush empties the released chain and puts its block at the head - before the named one.
    for block in ("all", "local"):
        cut = released(rt.egress_flush_rules({"block": block}))
        cut = [line for line in cut if not line.startswith("flush ")]
        for named in (rules_of("internet", allow_tcp=["169.254.169.254:80"]),
                      rules_of("internet", allow_private=["169.254.0.0/16"])):
            assert verdict(named, "169.254.169.254", "tcp", 80, released=cut) == "reject", block


def test_another_notation_of_it_is_the_same_address():
    """[::ffff:169.254.169.254]:80 is 169.254.169.254:80 as you wrote it (2026-12-28: any notation you name is your
    decision): kept, and the rules open the address itself (an IPv4 packet's destination). What is no address at all
    stays refused, as for any other address."""
    for value in ("[::ffff:169.254.169.254]:80", "[::ffff:a9fe:a9fe]:80"):
        assert m.checked_allowed("allow_tcp", [value], "--allow-tcp") == [value]
        rules = rt.egress_rules("internet", allow_tcp=[value])
        assert verdict(rules, "169.254.169.254", "tcp", 80) == "accept", value
        assert verdict(rules, "169.254.169.254", "tcp", 81) == "reject", value
    for value in ("0xa9.254.169.254:80", "169.254.169.254.:80", "2852039166:80", "169.254.169.254:0"):
        with pytest.raises(ValueError):
            m.checked_allowed("allow_tcp", [value], "--allow-tcp")


def test_a_redirect_to_it_is_a_connection_the_rules_refuse():
    """A redirect (an HTTP 30x from a public server to http://169.254.169.254/...) is the server's own new connection
    to that address: judged by the table like any other - refused unless that very address and port was named."""
    public = rules_of("internet", allow_tcp=["10.0.0.7:8080"])
    assert verdict(public, "93.184.216.34", "tcp", 80) == "accept"  # (the first answer, the redirect, comes from here)
    assert verdict(public, "169.254.169.254", "tcp", 80) == "reject"
    lan = rules_of("lan")
    assert verdict(lan, "169.254.169.254", "tcp", 80) == "reject"


def test_no_release_is_offered_for_it_when_the_server_tried_it():
    """What the server reached for on its own (a refusal record) never gets a one-click release: only you name it."""
    record = eg.refusal({"kind": "internet", "server": "fetch"}, "169.254.169.254", "tcp", 80)
    assert record["release"] is None and "name it exactly" in record["why"]


# --- through `sandbox-ai mcp` ------------------------------------------------------------------------------------

DIGEST = "sha256:" + "a" * 64


WARNED = "is a cloud's metadata service: the server reaches it and can take this host's cloud credentials there"
HELD = "holds a cloud's metadata service ({held}): the server reaches it and can take this host's cloud credentials there"


def test_mcp_set_keeps_it_with_a_warning_of_what_it_hands_the_server(capsys, monkeypatch):
    monkeypatch.setenv("SANDBOX_AI_NOTES", "1")  # (the risk of a network you chose: a note of mcp set, debug mode)
    config = m.config_file()
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps({"tf": {"image": f"ghcr.io/x/terraform@{DIGEST}", "network": "targets"}}))
    assert m.cli(["set", "tf", "--allow-tcp", "169.254.169.254:80"]) == 0
    said = capsys.readouterr()
    text = said.out + said.err
    assert f"WARNING: 169.254.169.254:80 {WARNED}" in text, text
    assert "never reached" not in text
    assert m.definitions()["tf"]["allow_tcp"] == ["169.254.169.254:80"]
    # A network that holds it: kept, opened, said with the same warning (0.2.89 said it stayed refused).
    assert m.cli(["set", "tf", "--allow-private", "169.254.0.0/16"]) == 0
    said = capsys.readouterr()
    text = said.out + said.err
    assert "WARNING: 169.254.0.0/16 " + HELD.format(held="169.254.169.254, 169.254.170.2, 169.254.170.23") in text, text
    assert "stays refused" not in text
    assert m.definitions()["tf"]["allow_private"] == ["169.254.0.0/16"]
    # Another notation of it: kept as you wrote it, with the warning (0.2.89 refused it).
    assert m.cli(["set", "tf", "--allow-tcp", "[::ffff:169.254.169.254]:80"]) == 0
    said = capsys.readouterr()
    assert f"WARNING: [::ffff:169.254.169.254]:80 {WARNED}" in said.out + said.err
    # A network that holds none: nothing said of it.
    assert m.cli(["set", "tf", "--allow-private", "10.0.0.0/8"]) == 0
    said = capsys.readouterr()
    assert "10.0.0.0/8 holds" not in said.out + said.err


def test_mcp_add_says_it_too(capsys):
    """The same warning where the server is added with it (mcp add's lines of what it reaches)."""
    lines = m.metadata_said({"allow_private": ["0.0.0.0/1"], "allow_tcp": ["10.0.0.7:80"]})
    assert lines == ["WARNING: 0.0.0.0/1 " + HELD.format(held="100.100.100.200")
                     + " (its instance role, tokens)"], lines
    assert m.metadata_said({"allow_private": ["::/1", "10.0.0.0/8"]}) == []


def test_each_start_says_it_for_a_network_too():
    """Each start says what its definition hands the server: an address:port of it and a network that holds one (the
    start passes both to metadata_said, whose lines are tested above)."""
    source = (ROOT / "sandbox" / "mcp_04_start_attach.py").read_text()
    start = source[source.index("plan = server_network(instance, definition, vpn)"):]
    start = start[:start.index("if plan.get(\"tor_note\")")]
    assert "metadata_said(" in start and '"allow_private"' in start and '"allow_tcp"' in start, start


def test_mcp_allow_releases_it_for_the_running_instance(monkeypatch, capsys):
    config = m.config_file()
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps({"tf": {"image": f"ghcr.io/x/terraform@{DIGEST}", "network": "targets"}}))
    monkeypatch.setattr(m, "instances", lambda name, include_stopped=False: ["tf"])
    monkeypatch.setattr(m, "release_refusal", lambda name, wanted, runs=None: None)
    m.state_dir("tf").mkdir(parents=True)  # (as its start made it)
    said = []
    result = m.allow_running("tf", {"allow_tcp": ["169.254.169.254:80"]}, out=said.append)
    assert result["released"] == {"allow_tcp": ["169.254.169.254:80"]}
    assert m.released_of("tf") == {"allow_tcp": ["169.254.169.254:80"]}
    assert any("can take this host's cloud credentials" in line for line in said), said
    # A network that holds it: released too, with the warning (0.2.89 refused it: "never released as a network").
    said.clear()
    result = m.allow_running("tf", {"allow_private": ["169.254.169.254/32"]}, out=said.append)
    assert result["released"] == {"allow_private": ["169.254.169.254/32"]}
    assert m.released_of("tf")["allow_private"] == ["169.254.169.254/32"]
    assert any("169.254.169.254/32 " + HELD.format(held="169.254.169.254") in line for line in said), said
    with pytest.raises(ValueError, match="every address"):
        m.allow_running("tf", {"allow_private": ["0.0.0.0/0"]}, out=said.append)


def test_the_agents_own_allow_tcp_gets_the_same_warning():
    """Parity: the agent's --allow-tcp (and net allow --allow-tcp) of a metadata service is opened as before, now with
    the same warning; by a name it is still never followed."""
    l = m.launcher()
    assert l.metadata_warnings([("169.254.169.254", 80)]) == [
        "--allow-tcp 169.254.169.254:80 is a cloud's metadata service: the sandbox reaches it and can take this host's "
        "cloud credentials there (its instance role, tokens)"]
    assert l.metadata_warnings([("fd00:ec2::254", 80)]) and not l.metadata_warnings([("10.0.0.7", 80)])
    # (since mode open, 3fcb5050d: the refusal says what allows it)
    assert l.RUNTIME.follow_refusal(ipaddress.ip_address("169.254.169.254"), True).startswith(
        "a cloud's metadata service: never by name")


def test_the_agents_own_allow_net_range_gets_the_same_warning():
    """Parity (2026-12-28): the agent's --allow-net range that holds a metadata service stays open as before and is now
    said with the same warning (the start, net allow)."""
    l = m.launcher()
    assert l.metadata_warnings([], ["169.254.0.0/16"]) == [
        "--allow-net 169.254.0.0/16 holds a cloud's metadata service (169.254.169.254, 169.254.170.2, 169.254.170.23): "
        "the sandbox reaches it and can take this host's cloud credentials there (its instance role, tokens)"]
    for value in ("169.254.169.254", "128.0.0.0/1", "fd00::/8", "::ffff:169.254.169.254/128", "100.64.0.0/10"):
        assert len(l.metadata_warnings([], [value])) == 1, value
    for value in ("10.0.0.0/8", "::/1", "169.254.1.0/24", "not a network"):
        assert l.metadata_warnings([], [value]) == [], value
