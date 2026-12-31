"""--allow-net IP_OR_CIDR is "every port and protocol of an address or network" (the user 2026-12-30: "ich habe eine ip mit
allow-net mehrfach freigegeben, sollte jetzt nicht der ganze host also alle ports erreichbar sein???"). Every layer a
connection to an allowed address meets, through real entry points:

- the firewall as a start writes it (main() with the fakes of test_feature_matrix, judged by nft_sim) and as a live
  `net allow --allow-net` changes it (RuntimeNetwork.change, the same IP given 3 times, plain, /32 and inside a CIDR):
  UDP and ICMP pass at once, every TCP port waits for the proxy's dial (dial first) and then gets the destination's own
  answer (open: on to the proxy; closed: a reset) - public, private (10/8, 192.168/16), link-local and IPv6 alike;
- the connection proxy (the real ProxyServer of tests/test_proxy.py): raw TCP, SSH and a server that speaks first pass
  on any port of the address; another protocol on 80/443 is refused WITH the human's switch (parse-safety@ADDRESS=off),
  which then relays it raw;
- this computer's own address: Podman's network (pasta) gives the sandbox that very address, so every connection to it
  stayed inside the sandbox and every port was refused - a start with --allow-net of exactly that address now gets the
  sandbox a network of its own (as --allow-tcp did), and a live `net allow` of it onto a run without one says so and
  offers the restart that gets it (never a "done" with every port closed);
- `net show` lists an address given several times once."""
import contextlib
import json
import socket
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nft_sim  # noqa: E402
import test_feature_matrix as F  # noqa: E402
import test_net as tn  # noqa: E402
import test_proxy as tp  # noqa: E402
from test_allow_own_address import pasta_address  # noqa: E402
from test_net import no_login_runtime, sandbox  # noqa: E402,F401 - fixtures by name
from test_proxy import pki, stop_what_tests_left  # noqa: E402,F401 - fixtures by name

s = F.s
rt = s.RUNTIME
PROBED = (22, 80, 443, 5432, 8443)


def judge(text, address):
    """{(protocol, port): verdict} of a firewall TEXT for ADDRESS: UDP and ICMP as they come, TCP as its first SYN meets it
    and after the proxy's dial answered open ("tcp-open") or closed ("tcp-closed")."""
    icmp = "icmpv6" if ":" in address else "icmp"
    found = {(proto, port): nft_sim.Ruleset(text).verdict(nft_sim.Packet(address, proto, port), detail=True)
             for proto, port in [*(("tcp", p) for p in PROBED), ("udp", 53), ("udp", 161), ("udp", 5353), (icmp, 0)]}
    for state in ("open", "closed"):
        probed = nft_sim.Ruleset(text + rt.probe_script([(address, port, state) for port in PROBED]))
        found.update({(f"tcp-{state}", port): probed.verdict(nft_sim.Packet(address, "tcp", port), detail=True)
                      for port in PROBED})
    return found


def every_port(found):
    """The verdicts of judge() for an address the run allows whole."""
    assert all(found[("tcp", port)] == "drop" for port in PROBED), found       # (held for the proxy's dial)
    assert all(found[("tcp-open", port)] == "accept" for port in PROBED), found
    assert all(found[("tcp-closed", port)] == "reject" for port in PROBED), found
    assert all(verdict == "accept" for (proto, _), verdict in found.items() if proto in ("udp", "icmp", "icmpv6")), found


@pytest.fixture
def m(tmp_path, monkeypatch, capsys):
    return F.make_matrix("claude", "podman", tmp_path, monkeypatch, capsys)


ADDRESSES = ["203.0.113.10", "192.168.1.50", "10.1.2.3", "169.254.10.10", "2001:db8::10", "fd00::5"]


@pytest.mark.parametrize("mode", [None, "lax", "open"])
@pytest.mark.parametrize("address", ADDRESSES)
def test_e2e_a_start_with_allow_net_reaches_every_port_udp_and_icmp_of_it(m, address, mode):
    run = m.run("--allow-net", address, *(["--mode", mode] if mode else []))
    every_port(judge(run.firewall, address))
    assert run.proxy["ssh"]["allowed"] == [str(s.ipaddress.ip_network(address))]  # (SSH too: the human named it)


@pytest.mark.parametrize("given", [["192.168.1.50"], ["192.168.1.50", "192.168.1.50/32", "192.168.1.50"],
                                   ["192.168.0.0/16", "192.168.1.50"], ["10.0.0.0/8", "10.1.2.3/32"],
                                   ["2001:db8::10", "2001:db8::10/128"], ["203.0.113.10"]])
def test_e2e_a_live_allow_net_given_again_and_again_reaches_every_port(m, given):
    """sandbox-ai net allow RUN --allow-net ADDRESS onto a run that started without it: the supervisor's RuntimeNetwork as
    the run's config.json sets it up (SYN gate, dial first, proxy), each value given three times."""
    run = m.run("--allow-host", "example.org")
    applied = []
    network = rt.RuntimeNetwork(run.proxy["allow"], None, applied.append)
    network.gated, network.proxied = bool(run.config.get("gate")), True
    network.dial_first = run.config.get("dial_first", True)
    assert network.gated and network.dial_first
    for value in given:
        for _ in range(3):
            shown = network.change({"op": "allow", "nets": [value], "https": [], "tcp": []})
    address = given[-1].split("/")[0]
    every_port(judge(run.firewall + "".join(applied), address))
    assert len(shown["nets"]) == len(set(shown["nets"])) == len({str(s.ipaddress.ip_network(v, strict=False))
                                                                  for v in given})
    assert network.allows(address, 22) and network.allows(address, 65535) and network.allows_directly(address, 8443)


# --- the connection proxy: every protocol of an allowed address -----------------------------------------------------

ADDRESS = "192.168.1.50"


def target(behaviour):
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(16)

    def run():
        while True:
            try:
                connection, _ = sock.accept()
            except OSError:
                return
            threading.Thread(target=behaviour, args=(connection,), daemon=True).start()
    threading.Thread(target=run, daemon=True).start()
    return sock


def echo(connection):
    with connection:
        connection.settimeout(5)
        with contextlib.suppress(OSError):
            connection.sendall(connection.recv(100).upper())


def greets(banner):
    def behaviour(connection):
        with connection:
            connection.settimeout(5)
            connection.sendall(banner)
            with contextlib.suppress(OSError):
                connection.sendall(connection.recv(100).upper())
    return behaviour


def allowed_proxy(tmp_path, pki, upstream, port, decide=None):
    """The real proxy with ADDRESS opened as --allow-net opens it (proxy.json's allow-list and SSH as the launcher writes
    them); the connection is the agent's to ADDRESS:PORT and really goes to the local UPSTREAM."""
    proxy = tp.Proxy(tmp_path, pki, upstream, {
        "allow": {"nets": [f"{ADDRESS}/32"], "https": [], "tcp": [], "loopback": []},
        "ssh": {"block": True, "allowed": [f"{ADDRESS}/32"], "allowed_tcp": []}, **({"decide": decide} if decide else {})})
    proxy.server.destination = lambda sock: (ADDRESS, port)
    proxy.server.connect = lambda where, timeout=None: socket.create_connection(("127.0.0.1", upstream), timeout)
    return proxy


def exchange(proxy, send, first=False):
    got = b""
    with socket.create_connection(("127.0.0.1", proxy.port), timeout=10) as client:
        client.settimeout(5)
        if first:
            with contextlib.suppress(OSError):
                got += client.recv(100)
        client.sendall(send)
        with contextlib.suppress(OSError):
            while len(got) < len(send) + (len(got) if first else 0):
                chunk = client.recv(1000)
                if not chunk:
                    break
                got += chunk
    return got


@pytest.mark.parametrize("port,behaviour,send,first,expect", [
    (5432, echo, b"\x00\x00\x00\x08\x04\xd2\x16\x2f", False, b"\x00\x00\x00\x08\x04\xd2\x16\x2f"),
    (6379, echo, b"PING\r\n", False, b"PING\r\n"),
    (25, greets(b"220 smtp ready\r\n"), b"quit", True, b"220 smtp ready\r\nQUIT"),
    (22, greets(b"SSH-2.0-OpenSSH_9\r\n"), b"SSH-2.0-client\r\n", True, b"SSH-2.0-OpenSSH_9\r\nSSH-2.0-CLIENT\r\n"),
    (2222, greets(b"SSH-2.0-OpenSSH_9\r\n"), b"SSH-2.0-client\r\n", True, b"SSH-2.0-OpenSSH_9\r\nSSH-2.0-CLIENT\r\n"),
], ids=["binary-5432", "redis-6379", "smtp-25", "ssh-22", "ssh-2222"])
def test_raw_tcp_ssh_and_server_first_protocols_pass_on_any_port_of_an_allowed_address(tmp_path, pki, port, behaviour,
                                                                                         send, first, expect):
    upstream = target(behaviour)
    proxy = allowed_proxy(tmp_path, pki, upstream.getsockname()[1], port)
    try:
        assert exchange(proxy, send, first).upper() == expect.upper()
        assert [r["event"] for r in proxy.records(wait=3)] == ["tcp"]
    finally:
        proxy.close()
        upstream.close()


@pytest.mark.parametrize("port", [80, 443])
def test_another_protocol_on_80_or_443_is_refused_with_the_switch_and_passes_raw_with_it(tmp_path, pki, port):
    upstream = target(echo)
    proxy = allowed_proxy(tmp_path, pki, upstream.getsockname()[1], port)
    try:
        assert exchange(proxy, b"\x00\x01binary") == b""
        denied = [r for r in proxy.records(wait=3) if r["event"] == "denied"]
        assert denied and denied[0]["reason"].startswith(f"neither HTTP nor TLS on port {port}"), denied
        assert f"sandbox-ai approvals kinds RUN parse-safety@{ADDRESS}=off" in denied[0]["reason"], denied
    finally:
        proxy.close()
    (tmp_path / "off").mkdir()
    proxy = allowed_proxy(tmp_path / "off", pki, upstream.getsockname()[1], port, decide={f"parse-safety@{ADDRESS}": "off"})
    try:  # (the switch it names: relayed raw, byte for byte)
        assert exchange(proxy, b"\x00\x01binary") == b"\x00\x01BINARY"
        assert [r["event"] for r in proxy.records(wait=3)] == ["raw"]
    finally:
        proxy.close()
        upstream.close()


# --- this computer's own address ------------------------------------------------------------------------------------

@pytest.mark.parametrize("value", ["198.51.100.7", "198.51.100.7/32"])
def test_e2e_allow_net_of_this_computers_own_address_gets_the_sandbox_a_network_of_its_own(tmp_path, monkeypatch,
                                                                                         capsys, value):
    m = F.make_matrix("codex", "podman", tmp_path, monkeypatch, capsys)
    monkeypatch.setattr(F.s, "host_addresses", lambda *args, **kwargs: ["198.51.100.7", "2001:db8::7"])
    said = []
    monkeypatch.setattr(F.s, "warner", lambda warn=None: warn or said.append)
    seen = m.run("--allow-net", value)
    own = pasta_address(s.pod_network(seen.a))
    assert own and s.ipaddress.ip_address(own) != s.ipaddress.ip_address("198.51.100.7")  # (pasta's copy is gone)
    assert seen.a.subnet and seen.a.subnet6 is None
    assert f"--allow-net {value} is this computer's own address" in seen.err, seen.err
    assert any(f"--allow-net {value} is 198.51.100.7, an address of this computer: the sandbox reaches every port"
               in text for text in said), said
    every_port(judge(seen.firewall, "198.51.100.7"))


def test_e2e_allow_net_of_its_ipv6_address_and_a_range_holding_its_ipv4_one(tmp_path, monkeypatch, capsys):
    m = F.make_matrix("codex", "podman", tmp_path, monkeypatch, capsys)
    monkeypatch.setattr(F.s, "host_addresses", lambda *args, **kwargs: ["198.51.100.7", "2001:db8::7"])
    seen = m.run("--allow-net", "2001:db8::7", "--allow-net", "198.51.100.0/24")
    assert seen.a.subnet is None and seen.a.subnet6  # (the range leaves the host hidden, as before)
    assert "--allow-net 2001:db8::7 is this computer's own address" in seen.err, seen.err


def own_record(sandbox, **fields):
    """The registered run of test_net's sandbox as a Podman run on this Linux host's default network."""
    path = sandbox["run"] / "run.json"
    record = json.loads(path.read_text())
    record.update({"backend": "podman", "podman_url": None, "start": "web", "subnets": [], "start_options": [],
                   **fields})
    path.write_text(json.dumps(record))


@pytest.mark.parametrize("option", [["--allow-net", "198.51.100.7"], ["--allow-net", "198.51.100.7/32"],
                                    ["--allow-tcp", "198.51.100.7:8080"], ["--allow-udp", "198.51.100.7:161"]])
def test_a_live_allow_of_this_computers_own_address_offers_the_restart_and_changes_nothing(sandbox, monkeypatch,
                                                                                          capsys, option):
    own_record(sandbox)
    monkeypatch.setattr(tn.net.launcher(), "host_addresses", lambda *args, **kwargs: ["198.51.100.7"])
    offered = []
    monkeypatch.setattr(tn.net.fixes_module(), "restart_offered", lambda error, *a, **k: offered.append(
        getattr(error, "restart", None)))
    status, _ = tn.run_net(["allow", *option])
    err = capsys.readouterr().err
    assert status == 1 and "198.51.100.7 is this computer's own address" in err and "every port" in err, err
    assert offered == [["resume", "web", "--restart", *option]], offered
    assert sandbox["applied"] == []  # (never a "done" that leaves every port closed)


def test_a_live_allow_of_it_goes_through_where_the_run_has_a_network_of_its_own_or_is_elsewhere(sandbox, monkeypatch):
    monkeypatch.setattr(tn.net.launcher(), "host_addresses", lambda *args, **kwargs: ["198.51.100.7", "203.0.113.4"])
    own_record(sandbox, subnets=["10.231.0.0/24"])
    assert tn.run_net(["allow", "--allow-net", "198.51.100.7"])[0] == 0
    own_record(sandbox, backend="bwrap")  # (slirp4netns: a network of its own, 10.0.2.0/24)
    assert tn.run_net(["allow", "--allow-net", "203.0.113.4"])[0] == 0
    own_record(sandbox, start_options=["--network", "lab"])  # (a Podman network of the human's: not pasta's copy)
    assert tn.run_net(["allow", "--allow-tcp", "198.51.100.7:8080"])[0] == 0
    own_record(sandbox)  # (a range holding it: the host stays hidden there, as at the start)
    assert tn.run_net(["allow", "--allow-net", "198.51.100.0/24"])[0] == 0
    status, lines = tn.run_net(["show", "--json"])
    assert status == 0


def test_net_show_lists_an_address_given_several_ways_once(sandbox):
    for value in ("192.0.2.77", "192.0.2.77/32", "192.0.2.77"):
        assert tn.run_net(["allow", "--allow-net", value])[0] == 0
    status, lines = tn.run_net(["show", "--json"])
    shown = json.loads("\n".join(lines))
    assert status == 0 and json.dumps(shown["all_ports"]).count("192.0.2.77") == 1, shown["all_ports"]
    assert json.loads(sandbox["allow"].read_text())["nets"] == ["192.0.2.77/32"]
