"""This host's loopback and gateways stay hidden in every security mode but open (0.2.90, the user 2026-12-28): on a Mac
a sandbox in mode lax reached the Mac's 127.0.0.1 at podman machine's 192.168.127.254 and gvproxy's API at its gateway
192.168.127.1, although --egress-all-allow "keeps the host's loopback hidden". Now the firewall refuses the host's
addresses of each backend - podman machine's host and gateway, Podman's host.containers.internal (pasta's
--map-guest-addr 169.254.1.2), slirp4netns's gateway (10.0.2.2, the .2 of --subnet) - to everything that opens
"everything" (--egress-all-allow, a range such as 0.0.0.0/0 at the start or during the run), the proxy's own dial too;
only a pair the human names (--allow-tcp, a question answered, net allow --allow-tcp) and --allow-host-port reach one.
The mode open opens them all.

The fixture `m` is the feature matrix's (tests/test_feature_matrix.py); the firewall is judged by nft_sim."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nft_sim  # noqa: E402
import test_feature_matrix as fm  # noqa: E402
from test_feature_matrix import m  # noqa: E402,F401  (fixture)

s = fm.s
rt = s.RUNTIME
MAC_HOST, MAC_GATEWAY, GUEST = "192.168.127.254", "192.168.127.1", "169.254.1.2"


def proxy_dial(firewall, address, port, proto="tcp", mark=0, extra=""):
    """The verdict of the firewall for the proxy's own connection (its user) to ADDRESS:PORT."""
    return nft_sim.Ruleset(firewall + extra).verdict(
        nft_sim.Packet(address, proto, port, uid=s.PROXY_UID, mark=mark))


def hidden_of(m):
    """The host's addresses a start of M's backend must keep hidden (on Linux)."""
    return [GUEST] if m.backend == "podman" else ["10.0.2.2"]


@pytest.fixture
def mac(m, monkeypatch):
    """M's start as on a Mac: in podman machine's VM (Podman only)."""
    if m.backend != "podman":
        pytest.skip("podman machine: Podman only")
    monkeypatch.setattr(s, "on_machine", lambda a: True)
    return m


@pytest.mark.parametrize("mode", ["lax", "low", "medium"])
def test_every_mode_but_open_keeps_the_hosts_addresses_hidden(m, mode):
    run = m.run("--mode", mode)
    for address in hidden_of(m):
        for port in (22, 80, 8080):
            assert proxy_dial(run.firewall, address, port) in ("reject", "drop"), (mode, address, port)
            assert not rt.allowed_destination(run.proxy["allow"], address, port), (mode, address, port)
        assert proxy_dial(run.firewall, address, 53, "udp") in ("reject", "drop")
    assert run.proxy["allow"]["hidden"] == hidden_of(m)
    if mode == "lax":  # (everything else stays open)
        assert proxy_dial(run.firewall, "192.168.1.10", 22) == "accept"
        assert proxy_dial(run.firewall, "8.8.8.8", 443) == "accept"


@pytest.mark.parametrize("mode", ["lax", "medium"])
def test_on_a_mac_the_macs_loopback_and_gvproxys_api_are_hidden(mac, mode):
    run = mac.run("--mode", mode)
    for address, port in ((MAC_HOST, 18765), (MAC_HOST, 22), (MAC_GATEWAY, 80), (GUEST, 22)):
        assert proxy_dial(run.firewall, address, port) in ("reject", "drop"), (mode, address, port)
        assert not rt.allowed_destination(run.proxy["allow"], address, port), (mode, address, port)
    assert run.proxy["allow"]["hidden"] == [MAC_HOST, MAC_GATEWAY, GUEST]


def test_a_range_of_everything_during_the_run_leaves_them_hidden(m):
    # (`sandbox-ai mode RUN lax` from medium opens 0.0.0.0/0 with net allow: the runtime chain)
    run = m.run("--mode", "medium")
    state = {"nets": {"0.0.0.0/0"}, "https": set(), "tcp": set(), "dns": set()}
    extra = rt.runtime_rules(state)
    for address in hidden_of(m):
        assert proxy_dial(run.firewall, address, 8080, extra=extra) in ("reject", "drop")
    assert proxy_dial(run.firewall, "192.168.1.10", 8080, extra=extra) == "accept"
    # ... and a range at the start too.
    run = m.run("--mode", "medium", "--allow", "0.0.0.0/0")
    for address in hidden_of(m):
        assert proxy_dial(run.firewall, address, 8080) in ("reject", "drop")


def test_a_pair_the_human_names_reaches_a_hidden_address(mac):
    run = mac.run("--mode", "lax", "--allow-tcp", f"{MAC_HOST}:5000")
    assert proxy_dial(run.firewall, MAC_HOST, 5000) == "accept"
    assert rt.allowed_destination(run.proxy["allow"], MAC_HOST, 5000)
    assert proxy_dial(run.firewall, MAC_HOST, 5001) in ("reject", "drop")
    assert not rt.allowed_destination(run.proxy["allow"], MAC_HOST, 5001)
    # One allowed during the run (an answered question, net allow --allow-tcp): the runtime chain's pair.
    state = {"nets": set(), "https": set(), "tcp": {(MAC_HOST, 6000)}, "dns": set()}
    assert proxy_dial(run.firewall, MAC_HOST, 6000, extra=rt.runtime_rules(state)) == "accept"


def test_dial_first_dials_a_hidden_address_so_that_the_client_meets_a_closed_port():
    """The SYN gate holds every destination of "everything" for the proxy's dial (dial first): a hidden address must
    be dialed too - the firewall refuses that dial, the client's next SYN gets a reset - or it waited for nothing
    (found live on the Mac: curl timed out instead of "connection refused")."""
    allow = {"all": True, "nets": [], "https": [], "tcp": [], "hidden": [MAC_HOST]}
    assert rt.SynProbe.wanted(MAC_HOST, 18765, allow) and not rt.allowed_destination(allow, MAC_HOST, 18765)
    assert rt.SynProbe.wanted(MAC_HOST, 18765, {**allow, "all": False, "nets": ["0.0.0.0/0"]})
    assert not rt.SynProbe.wanted(MAC_HOST, 18765, {**allow, "all": False})  # (nothing holds it for a dial: asked)


def test_allow_host_port_still_reaches_the_macs_loopback(mac):
    run = mac.run("--mode", "lax", "--allow-host-port", "18765")
    # (the supervisor's relay connects to the Mac with its mark: runtime.PortRelay)
    assert proxy_dial(run.firewall, MAC_HOST, 18765, mark=rt.HOST_RELAY_MARK) == "accept"
    assert 18765 in run.proxy["allow"]["loopback"]
    assert rt.allowed_destination(run.proxy["allow"], "127.0.0.1", 18765)


def test_open_reaches_them_all(m):
    run = m.run("--mode", "open")
    assert "hidden" not in run.proxy["allow"]
    for address in [*hidden_of(m), run.config["env"]["SANDBOX_AI_HOST_LOOPBACK"]]:
        assert proxy_dial(run.firewall, address, 8080) == "accept"
        assert rt.allowed_destination(run.proxy["allow"], address, 8080)


def test_open_on_a_mac_reaches_the_macs_loopback(mac):
    run = mac.run("--mode", "open")
    for address, port in ((MAC_HOST, 18765), (MAC_GATEWAY, 80)):
        assert proxy_dial(run.firewall, address, port) == "accept"
        assert rt.allowed_destination(run.proxy["allow"], address, port)


def test_bubblewrap_hides_the_gateway_of_its_own_subnet(m):
    if m.backend != "bwrap":
        pytest.skip("slirp4netns: Bubblewrap only")
    run = m.run("--mode", "lax", "--subnet", "10.77.0.0/24")
    assert run.proxy["allow"]["hidden"] == ["10.77.0.2"]
    assert proxy_dial(run.firewall, "10.77.0.2", 8080) in ("reject", "drop")
    assert "--disable-host-loopback" in run.slirp


def test_the_sessions_mcp_servers_follow_it(tmp_path):
    """A catalog MCP server follows the agent's rules (mcp_session_egress.Policy): the start's "all" does not open this
    host's addresses to it either, a pair named does."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("mcp_session_egress_for_hidden",
                                                  Path(__file__).resolve().parents[1] / "sandbox/mcp_session_egress.py")
    sm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sm)
    shown = {"nets": [], "tcp": [], "start_allow": {"all": True, "nets": [], "https": [], "tcp": [[MAC_HOST, 5000]],
                                                    "hidden": [MAC_HOST, MAC_GATEWAY]}}
    found = sm.session_reader({"directory": str(tmp_path), "show": lambda: shown})()
    policy = sm.Policy(lambda: found, kept=lambda: {})
    assert policy.allows_address("192.168.1.10", 22) and policy.allows_address("8.8.8.8", 443)
    assert not policy.allows_address(MAC_HOST, 18765) and not policy.allows_address(MAC_GATEWAY, 80)
    assert policy.allows_address(MAC_HOST, 5000)


def test_the_supervisor_names_them_to_the_sessions_servers():
    text = (Path(__file__).resolve().parents[1] / "sandbox/runtime_13_mode_killswitch_control.py").read_text()
    assert '"hidden": [str(h) for h in started["hidden"]]' in text


def test_the_docs_say_it():
    for path, words in (("docs/guide/network.md", "host.containers.internal"),
                        ("docs/guide/de/network.md", "host.containers.internal")):
        text = (Path(__file__).resolve().parents[1] / path).read_text()
        assert words in text and "192.168.127.1" in text, path
