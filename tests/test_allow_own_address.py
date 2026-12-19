"""Review of ARTEX r2 (a suspicion, real): an --allow range that holds an address of this computer itself (a second
address of its LAN card, a container bridge's) let the sandbox reach this computer's services listening there - past
--allow-host-port, the only way meant for them (pasta and podman machine connect from this computer). The start says
so (a warning: the human decides), naming the range and the address; this computer's addresses are read from
/proc/net/fib_trie and if_inet6 on Linux, `ifconfig -a` on macOS. A unit test of the reading, an e2e of a start."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_feature_matrix as F  # noqa: E402

s = F.s

FIB = """Main:
  +-- 0.0.0.0/0 3 0 5
     |-- 0.0.0.0
        /0 universe UNICAST
     +-- 192.168.1.0/24 2 0 2
        |-- 192.168.1.0
           /24 link UNICAST
        |-- 192.168.1.10
           /32 host LOCAL
        |-- 192.168.1.11
           /32 host LOCAL
  +-- 127.0.0.0/8 2 0 2
     |-- 127.0.0.1
        /32 host LOCAL
"""
IF_INET6 = """00000000000000000000000000000001 01 80 10 80       lo
fe8000000000000000f8f2fffe6fea6b 02 40 20 82   enp0s3
20010db8000000000000000000000007 02 40 00 82   enp0s3
"""
IFCONFIG = """lo0: flags=8049<UP,LOOPBACK,RUNNING,MULTICAST> mtu 16384
\tinet 127.0.0.1 netmask 0xff000000
\tinet6 ::1 prefixlen 128
en0: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500
\tinet6 fe80::1c2b:3cff:fe4d:5e6f%en0 prefixlen 64 secured scopeid 0x4
\tinet 10.20.30.40 netmask 0xffffff00 broadcast 10.20.30.255
"""


def test_this_computers_addresses_are_read_on_linux_and_on_macos(tmp_path):
    fib, six = tmp_path / "fib_trie", tmp_path / "if_inet6"
    fib.write_text(FIB)
    six.write_text(IF_INET6)
    # (loopback and link-local left out: the sandbox has its own, never this computer's)
    assert s.host_addresses((fib, six)) == ["192.168.1.10", "192.168.1.11", "2001:db8::7"]
    ran = []

    def ifconfig(argv, **kwargs):
        ran.append(argv)
        return type("Done", (), {"returncode": 0, "stdout": IFCONFIG})()
    assert s.host_addresses((tmp_path / "none", tmp_path / "none6"), run=ifconfig) == ["10.20.30.40"]
    assert ran == [["ifconfig", "-a"]]

    def missing(argv, **kwargs):
        raise FileNotFoundError(argv[0])
    assert s.host_addresses((tmp_path / "none", tmp_path / "none6"), run=missing) == []  # (nothing known: no warning)


def test_an_allowed_range_with_an_address_of_this_computer_is_warned_about(monkeypatch):
    said = []
    a = s.parse_args(["claude", "--allow", "192.168.1.0/24", "--allow", "203.0.113.0/24", "--allow", "2001:db8::/32"])
    s.warn_own_addresses(a, ["192.168.1.11", "10.0.0.1", "2001:db8::7"], warn=said.append)
    assert len(said) == 2 and "--allow 192.168.1.0/24 holds 192.168.1.11, an address of this computer" in said[0]
    assert "--allow-host-port" in said[0] and "2001:db8::7" in said[1]
    said.clear()
    s.warn_own_addresses(s.parse_args(["claude", "--allow", "203.0.113.0/24"]), ["192.168.1.11"], warn=said.append)
    assert said == []


def test_e2e_a_start_with_such_a_range_says_it(tmp_path, monkeypatch, capsys):
    m = F.make_matrix("claude", "podman", tmp_path, monkeypatch, capsys)
    monkeypatch.setattr(F.s, "host_addresses", lambda *args, **kwargs: ["198.51.100.7"])
    said = []
    monkeypatch.setattr(F.s, "warner", lambda warn=None: warn or said.append)
    m.run("--allow", "198.51.100.0/24")
    assert any("--allow 198.51.100.0/24 holds 198.51.100.7, an address of this computer" in text for text in said), said


# CI 13 (run 50498444995, agents-live artex): ARTEX's curl to an --allow-tcp target on the runner's own address got
# "Connection reset by peer", the target saw nothing, the proxy logged one "error". Podman's default network (pasta)
# gives the sandbox this computer's own address: a connection to it stayed inside the sandbox, where nothing listens -
# the proxy's dial was refused, and it reset the client. Where the run allows an address of this computer, the sandbox
# now gets a network of its own (as --subnet would give it), so that pasta makes the connection on this computer.

def pasta_address(network):
    """The sandbox's address in pod_network's value (pasta's -a), or None: pasta's default, this computer's own."""
    options = network.split(":", 1)[1].split(",") if network.startswith("pasta:") else []
    return options[options.index("-a") + 1] if "-a" in options else None


def test_e2e_an_allowed_address_of_this_computer_gets_the_sandbox_a_network_of_its_own(tmp_path, monkeypatch,
                                                                                        capsys):
    m = F.make_matrix("codex", "podman", tmp_path, monkeypatch, capsys)
    monkeypatch.setattr(F.s, "host_addresses", lambda *args, **kwargs: ["198.51.100.7", "2001:db8::7"])
    seen = m.run("--allow-tcp", "198.51.100.7:8080")
    own = pasta_address(s.pod_network(seen.a))
    assert own and s.ipaddress.ip_address(own) != s.ipaddress.ip_address("198.51.100.7")
    assert s.ipaddress.ip_address(own) in s.ipaddress.ip_network(seen.a.subnet)
    assert seen.a.subnet6 is None  # (no IPv6 address of this computer is allowed: that network stays pasta's)
    said = seen.err
    assert f"sandbox network --subnet {seen.a.subnet}" in said and "198.51.100.7" in said, said
    assert "this computer's own address" in said, said


def test_e2e_its_ipv6_address_and_an_allowed_range_holding_one(tmp_path, monkeypatch, capsys):
    m = F.make_matrix("codex", "podman", tmp_path, monkeypatch, capsys)
    monkeypatch.setattr(F.s, "host_addresses", lambda *args, **kwargs: ["198.51.100.7", "2001:db8::7"])
    seen = m.run("--allow", "2001:db8::/48", "--allow-tcp", "[2001:db8::7]:443", "--allow-tcp", "203.0.113.9:443")
    assert seen.a.subnet is None and seen.a.subnet6  # (IPv6 alone: the IPv4 address is not allowed)
    assert not s.ipaddress.ip_network(seen.a.subnet6).overlaps(s.ipaddress.ip_network("2001:db8::/48"))
    assert "--allow-tcp [2001:db8::7]:443 is this computer's own address" in seen.err, seen.err


def test_e2e_a_range_holding_its_address_leaves_the_network_as_it_was(tmp_path, monkeypatch, capsys):
    """(Not named exactly: the host stays hidden there, as the guide says, and the range is warned about.)"""
    m = F.make_matrix("codex", "podman", tmp_path, monkeypatch, capsys)
    monkeypatch.setattr(F.s, "host_addresses", lambda *args, **kwargs: ["198.51.100.7"])
    seen = m.run("--allow", "198.51.100.0/24")
    assert seen.a.subnet is None and pasta_address(s.pod_network(seen.a)) is None


def test_e2e_no_address_of_this_computer_allowed_the_network_stays_pastas(tmp_path, monkeypatch, capsys):
    m = F.make_matrix("codex", "podman", tmp_path, monkeypatch, capsys)
    monkeypatch.setattr(F.s, "host_addresses", lambda *args, **kwargs: ["198.51.100.7"])
    seen = m.run("--allow-tcp", "203.0.113.9:8080")
    assert seen.a.subnet is None and pasta_address(s.pod_network(seen.a)) is None


def test_e2e_a_chosen_network_or_bwrap_is_left_as_it_is(tmp_path, monkeypatch, capsys):
    m = F.make_matrix("codex", "podman", tmp_path, monkeypatch, capsys)
    monkeypatch.setattr(F.s, "host_addresses", lambda *args, **kwargs: ["198.51.100.7"])
    seen = m.run("--allow-tcp", "198.51.100.7:8080", "--subnet", "10.20.0.0/24")
    assert seen.a.subnet == "10.20.0.0/24" and pasta_address(s.pod_network(seen.a)) == "10.20.0.100"
    (tmp_path / "b").mkdir()
    b = F.make_matrix("codex", "bwrap", tmp_path / "b", monkeypatch, capsys)
    seen = b.run("--allow-tcp", "198.51.100.7:8080")
    assert seen.a.subnet is None  # (slirp4netns has a network of its own: 10.0.2.0/24)


def test_e2e_every_private_range_allowed_no_network_fits_and_it_is_said(tmp_path, monkeypatch, capsys):
    m = F.make_matrix("codex", "podman", tmp_path, monkeypatch, capsys)
    monkeypatch.setattr(F.s, "host_addresses", lambda *args, **kwargs: ["10.1.2.3"])
    said = []
    monkeypatch.setattr(F.s, "warner", lambda warn=None: warn or said.append)
    seen = m.run("--allow", "10.0.0.0/8", "--allow", "172.16.0.0/12", "--allow", "192.168.0.0/16",
                 "--allow", "100.64.0.0/10", "--allow-tcp", "10.1.2.3:80")
    assert seen.a.subnet is None
    assert any("10.1.2.3" in text and "--subnet" in text and "stays inside the sandbox" in text for text in said), said


def test_e2e_artexs_syn_to_its_target_on_this_computer_waits_for_the_dial_then_meets_the_proxy(tmp_path, monkeypatch,
                                                                                                 capsys):
    """The firewall was not what reset ARTEX (CI 13, the suspects ruled out with nft_sim): ARTEX's user's SYN to its
    --allow-tcp target waits in the chain "probe" for the proxy's dial and, answered open, goes to the proxy; nothing
    refuses it to user 1000. A SYN to the sandbox's OWN address (oif lo: what pasta's default made of this computer's)
    skipped the SYN gate and met the proxy at once, whose own dial then stayed inside the sandbox: refused, a reset.
    Now that address is not the sandbox's (its network of its own): its SYN leaves by the sandbox's link."""
    import nft_sim
    m = F.make_matrix("codex", "podman", tmp_path, monkeypatch, capsys)
    monkeypatch.setattr(F.s, "host_addresses", lambda *args, **kwargs: ["198.51.100.7"])
    own = F.s.load_artex_module()
    monkeypatch.setattr(own, "image_state", lambda a, l=None, run=None: ("b" * 64, own.build_hash()))
    monkeypatch.setattr(F.s, "load_artex_module", lambda: own)
    seen = m.run("--artex", "--ask", "off", "--allow-tcp", "198.51.100.7:8080")
    assert seen.a.subnet and pasta_address(s.pod_network(seen.a)) != "198.51.100.7"
    syn = dict(dst="198.51.100.7", proto="tcp", dport=8080, uid=1000)
    assert nft_sim.Ruleset(seen.firewall).verdict(nft_sim.Packet(**syn), detail=True) == "drop"  # (the dial first)
    answered = nft_sim.Ruleset(seen.firewall + s.RUNTIME.probe_script([("198.51.100.7", 8080, "open")]))
    assert answered.verdict(nft_sim.Packet(**syn), detail=True) == "accept"  # (redirected: the proxy's port)
    closed = nft_sim.Ruleset(seen.firewall + s.RUNTIME.probe_script([("198.51.100.7", 8080, "closed")]))
    assert closed.verdict(nft_sim.Packet(**syn), detail=True) == "reject"


def test_the_plan_shows_the_network_of_its_own(tmp_path, monkeypatch, capsys):
    m = F.make_matrix("codex", "podman", tmp_path, monkeypatch, capsys)
    monkeypatch.setattr(F.s, "host_addresses", lambda *args, **kwargs: ["198.51.100.7"])
    network = m.plan("--allow-tcp", "198.51.100.7:8080")["sandbox_network"]["ipv4"]
    assert network["subnet"] == "10.231.0.0/24" and network["address"] == "10.231.0.100", network
    assert "198.51.100.7" in network["from"], network


def test_e2e_the_artex_presets_two_ports_with_mode_all_both_wait_for_the_dial_and_closed_is_a_reset(
        tmp_path, monkeypatch, capsys):
    """CI 15 of 0.2.84 (nmap -sT from ARTEX: "42759: filtered"), the firewall ruled out: the start of the ARTEX flow
    (-ps artex-pentest, its target this computer's own address, port and port2, mode=all) holds ARTEX's SYN to either
    port for the proxy's dial - port2 is as dial first as port, --pentest-all and the network of its own change nothing
    of it -, and a closed answer is a TCP reset (ECONNREFUSED: nmap's "closed"), never a drop or an ICMP error. What was
    wrong was the answer's time (tests/test_dial_first.py, nmap -sT's window)."""
    import nft_sim
    m = F.make_matrix("codex", "podman", tmp_path, monkeypatch, capsys)
    monkeypatch.setattr(F.s, "host_addresses", lambda *args, **kwargs: ["198.51.100.7"])
    own = F.s.load_artex_module()
    monkeypatch.setattr(own, "image_state", lambda a, l=None, run=None: ("b" * 64, own.build_hash()))
    monkeypatch.setattr(F.s, "load_artex_module", lambda: own)
    seen = m.run("--ask", "off", "-ps", "artex-pentest", "--preset-value", "target=198.51.100.7",
                 "--preset-value", "port=37089", "--preset-value", "port2=42759", "--preset-value", "mode=all")
    assert seen.a.subnet and pasta_address(s.pod_network(seen.a)) != "198.51.100.7"
    assert seen.proxy["profile"]["all"] is True and seen.proxy["dial_first"] is True
    assert s.RUNTIME.PROBE_VERDICTS["closed"] == "reject with tcp reset" and "tcp reset" in seen.firewall
    for port in (37089, 42759):
        syn = nft_sim.Packet(dst="198.51.100.7", proto="tcp", dport=port, uid=1000)
        assert nft_sim.Ruleset(seen.firewall).verdict(syn, detail=True) == "drop", port  # (held: the dial first)
        for state, verdict in (("open", "accept"), ("closed", "reject")):
            answered = nft_sim.Ruleset(seen.firewall + s.RUNTIME.probe_script([("198.51.100.7", port, state)]))
            assert answered.verdict(syn, detail=True) == verdict, (port, state)
    # Not a port of the preset's: refused at once (--ask off), whatever the proxy answered - an answer opens nothing.
    other = nft_sim.Packet(dst="198.51.100.7", proto="tcp", dport=22, uid=1000)
    assert nft_sim.Ruleset(seen.firewall + s.RUNTIME.probe_script([("198.51.100.7", 22, "open")])).verdict(
        other, detail=True) == "reject"
