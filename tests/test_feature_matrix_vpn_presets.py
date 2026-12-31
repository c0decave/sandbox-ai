"""Split out of test_feature_matrix.py: test_feature_matrix_vpn_presets."""
import inspect  # noqa: F401
import ipaddress  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import re  # noqa: F401
import toolchain_fakes as TF  # noqa: F401
from pathlib import Path  # noqa: F401
from test_feature_matrix import (  # noqa: F401
    VPN_CONFIG, accepts, address, fake_dev, m, provider, s, scenarios, vpn_address,
)


# --- VPN ----------------------------------------------------------------------------------------------------------------

VPN, vpn = scenarios()
NO_BWRAP = "--vpn needs the Podman backend"


@vpn
def vpn_plan_shows_the_profile_never_a_key(m):
    key = m.vpn_profile()
    if m.backend == "bwrap":
        m.refused("--vpn", "corp", match=NO_BWRAP)
        return
    plan = m.plan("--vpn", "corp")
    assert plan["vpn"]["profile"] == "corp" and plan["vpn"]["endpoints"] == ["vpn.example.org:51820"]
    assert plan["vpn"]["interface"].startswith("wg0") and plan["vpn"]["tunnel"] == "full" and plan["vpn"]["ipv6"]
    assert plan["vpn"]["checks"]["on_failure"] == "stop" and plan["vpn"]["checks"]["ip_echo"] == m.vpn.ECHO_GENERIC
    assert key not in json.dumps(plan) and "VPN_CORP" not in json.dumps(plan)
    assert m.plan()["vpn"] is None and m.plan("-vp", "corp", "-vc", "warn")["vpn"]["checks"]["on_failure"] == "warn"


@vpn
def vpn_start_sends_everything_through_the_tunnel(m):
    key = m.vpn_profile()
    if m.backend == "bwrap":
        m.refused("--vpn", "corp", match=NO_BWRAP)
        return
    record = m.fake_vpn()
    run = m.run("--vpn", "corp", "--allow-pypi")
    a = run.a
    # The pod comes first, with the tunnel in it; the agent joins that pod.
    assert record.podman[0][-3:] == ["image", "exists", m.vpn.VPN_IMAGE]
    create = record.podman[1]
    assert create[1:3] == ["pod", "create"] and create[create.index("--name") + 1] == a.vpn_pod
    command, data = record.containers[0]
    assert command[command.index("--pod") + 1] == a.vpn_pod and command[command.index("--name") + 1] == f"{a.vpn_pod}-vpn"
    assert key not in " ".join(command) and data["secrets"]["private_key"] == key
    # The agent's names are resolved through the tunnel, not by the host.
    assert sorted(data["resolve"]) == sorted(s.allowed_hosts(a))
    for host in s.allowed_hosts(a):
        assert f"{vpn_address(host)} {host}" in run.files["hosts"] and address(host) not in run.files["hosts"]
    # The tunnel's own packets pass the agent's firewall, unredirected; nothing else changes there.
    # (between them only the jump that keeps this host's own addresses hidden: launcher.host_hidden)
    assert re.search(r"  meta mark 0xca6c accept\n(  ip daddr \{ [0-9., ]+ \} jump hidden\n)?  jump runtime",
                     run.firewall) and "  meta mark 0xca6c return" in run.firewall
    # Bypass: the agent reading the VPN's files. Neither the profile, the state, the runtime nor a key reach it.
    for text in (run.joined, json.dumps(run.config), *run.files.values()):
        assert key not in text and "sandbox-ai/vpn" not in text and "vpn_runtime" not in text
    assert "vpn: corp: wireguard (kernel, wg0) is up; endpoints 198.51.100.7:51820; kill switch on" in run.err
    record_line = json.loads((a.log_dir.expanduser() / "vpn.jsonl").read_text().splitlines()[-1])
    assert record_line["failures"] == [] and record_line["host"]["ipv4"] == "198.18.200.1"
    assert key not in json.dumps(record_line)
    # Afterwards the tunnel is closed and the pod removed.
    assert record.closed and record.podman[-1][1:3] == ["pod", "rm"] and record.podman[-1][-1] == a.vpn_pod


@vpn
def vpn_lookups_go_to_the_vpns_resolvers(m):
    m.vpn_profile()
    if m.backend == "bwrap":
        m.refused("--vpn", "corp", "--dns", match=NO_BWRAP)
        return
    assert m.plan("--vpn", "corp", "--dns")["nameservers"] == ["10.66.0.1", "fd00:66::1"]
    assert m.plan("--vpn", "corp")["nameservers"] == []  # without --dns the names stay pinned, as always
    m.fake_vpn()
    run = m.run("--vpn", "corp", "--dns")
    assert run.files["resolv.conf"] == "nameserver 10.66.0.1\nnameserver fd00:66::1\n"
    assert accepts(run.firewall, "10.66.0.1", 53, "udp") and accepts(run.firewall, "fd00:66::1", 53, "tcp")
    assert "1.1.1.1" not in run.firewall and "8.8.8.8" not in run.firewall
    # Bypass: agent-controlled DNS. A resolver of its own choosing cannot be configured next to the VPN.
    m.refused("--vpn", "corp", "--nameserver", "9.9.9.9", match="--nameserver conflicts with --vpn")


@vpn
def vpn_failed_checks_stop_the_start(m):
    m.vpn_profile()
    if m.backend == "bwrap":
        m.refused("--vpn", "corp", "--vpn-check", "warn", match=NO_BWRAP)
        return
    leak = {"ipv4": {"ip": "198.18.200.1", "vpn": None, "url": "https://api64.ipify.org/?format=json"}}
    m.fake_vpn(inside=leak)
    m.refused("--vpn", "corp", match=r"the checks failed, the start is stopped \(IPv4: the internet sees this host's own "
                                     r"address 198.18.200.1")
    run = m.run("--vpn", "corp", "--vpn-check", "warn")
    assert "FAILED: IPv4: the internet sees this host's own address 198.18.200.1" in run.err


@vpn
def vpn_ipv6_is_blocked_when_the_tunnel_has_only_ipv4(m):
    m.vpn_profile(text=VPN_CONFIG.replace(", fd00:66::2/128", "").replace(", ::/0", "").replace(", fd00:66::1", ""))
    if m.backend == "bwrap":
        m.refused("--vpn", "corp", match=NO_BWRAP)
        return
    plan = m.plan("--vpn", "corp")
    assert plan["vpn"]["ipv6"] is False and plan["vpn"]["dns"] == ["10.66.0.1"]
    v4 = {"ipv6": False, "full6": False, "dns": ["10.66.0.1"]}
    m.fake_vpn(tunnel=v4, inside={"ipv6": {"error": "Operation not permitted", "kind": "blocked"}})
    assert "check: IPv6: blocked (the VPN carries none)" in m.run("--vpn", "corp").err
    # An IPv6 address that answers anyway went past the tunnel.
    m.fake_vpn(tunnel=v4, inside={"ipv6": {"ip": "2001:db8:aa::1", "vpn": None, "url": "https://x.example/"}})
    m.refused("--vpn", "corp", match="IPv6: 2001:db8:aa::1 answered although the VPN carries no IPv6")


@vpn
def vpn_in_the_project_file(m):
    m.vpn_profile()
    m.project_file({"options": ["--vpn", "corp", "--vpn-check", "warn"]})
    if m.backend == "bwrap":
        m.refused(match=NO_BWRAP)
        return
    plan = m.plan()
    assert plan["vpn"]["profile"] == "corp" and plan["vpn"]["checks"]["on_failure"] == "warn"
    m.project_file({"options": ["--vpn", "missing"]})
    m.refused(match="no VPN profile missing")


@vpn
def vpn_policy_requires_or_forbids_it(m):
    m.vpn_profile()
    m.policy(require_vpn=True)
    m.refused(match="The administrator's policy requires a VPN")
    assert m.plan("--offline")["offline"]  # without network nothing needs a tunnel
    if m.backend == "bwrap":
        m.refused("--vpn", "corp", match=NO_BWRAP)
    else:
        assert m.plan("--vpn", "corp")["vpn"]["profile"] == "corp"
        m.refused("--vpn", "corp", "--vpn-check", "warn", match="--vpn-check warn: the administrator's policy requires")
        m.policy(require_vpn=["other"])
        m.refused("--vpn", "corp", match="--vpn corp is not among the VPN profiles the administrator's policy allows")
    m.policy(forbid=["--vpn"])
    m.refused("--vpn", "corp", match="--vpn is not allowed by the administrator's policy")
    m.project_file({"options": ["--vpn", "corp"]})
    m.refused(match="--vpn is not allowed")
    m.policy(forbid=["--vpn-check=warn"])
    m.refused("--vpn", "corp", "--vpn-check", "warn", match="--vpn-check=warn is not allowed")


@vpn
def vpn_tailscale_tailnet_and_exit_node(m):
    m.vpn_profile("ts", None, "--auth-key-secret", "TS_KEY")
    if m.backend == "bwrap":
        m.refused("--vpn", "ts", match=NO_BWRAP)
        return
    plan = m.plan("--vpn", "ts")
    assert plan["allow"] == ["100.64.0.0/10", "fd7a:115c:a1e0::/48"] and plan["vpn"]["kill_switch"].startswith("none")
    assert plan["vpn"]["checks"]["ip_echo"] == []
    m.vpn.secret_store().FileStore().set("TS_KEY", "tskey-auth-k1-SECRET")
    quad = "100.100.100.100"
    record = m.fake_vpn(tunnel={"interface": "tailscale0", "implementation": "tailscale", "dns": [quad],
                                "full4": False, "full6": False, "endpoints": []},
                        inside={"dns": {"servers": [quad], "configured": True, "routes": {quad: "tailscale0"},
                                        "answers": {quad: True}}})
    run = m.run("--vpn", "ts")
    mark = "meta mark and 0xff0000 == 0x80000"
    assert f"  {mark} accept" in run.firewall and f"  {mark} return" in run.firewall
    assert accepts(run.firewall, "100.64.1.1", 5) and accepts(run.firewall, "fd7a:115c:a1e0::1", 5)
    command, data = record.containers[0]
    assert data["secrets"] == {"tailscale_auth_key": "tskey-auth-k1-SECRET"} and "SECRET" not in " ".join(command)
    assert "tskey" not in run.joined + json.dumps(run.config)
    m.policy(allow_within=["10.0.0.0/8"])
    m.refused("--vpn", "ts", match="The tailnet 100.64.0.0/10 lies outside the networks")


TOR_CERT = "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789+/AbCdEfGhIjKlMnOpQrStUvWxYz01234"
TOR_BRIDGES = (f"obfs4 192.0.2.10:443 0123456789ABCDEF0123456789ABCDEF01234567 cert={TOR_CERT} iat-mode=0\n"
               f"obfs4 198.51.100.20:9001 89ABCDEF0123456789ABCDEF0123456789ABCDEF cert={TOR_CERT[::-1]} iat-mode=1\n")


def tor_vpn(m):
    """A Tor profile with SOCKS, two bridges and an exit country, and the facts its container would report."""
    m.monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    bridges = m.private_file("bridges.txt", TOR_BRIDGES)
    assert m.vpn.main(["add", "anon", "--tor", "--socks", "--bridges", str(bridges), "--exit-country", "de"],
                      out=lambda line: None) == 0
    rt = m.vpn.runtime()
    tunnel = {"interface": f"TransPort 127.0.0.1:{rt.TOR_TRANS_PORT}", "implementation": "tor", "ipv4": True,
              "ipv6": False, "full4": True, "full6": False, "endpoints": ["2 bridges"], "dns": [rt.TOR_DNS],
              "tor": {"uid": rt.TOR_UID, "bridges": 2, "socks": f"127.0.0.1:{rt.TOR_SOCKS_PORT}"}}
    inside = {"ipv4": {"ip": "185.220.101.5", "vpn": True, "url": rt.TOR_CHECK},
              "ipv6": {"error": "Operation not permitted", "kind": "blocked"},
              "dns": {"servers": [rt.TOR_DNS], "configured": True, "routes": {}, "answers": {rt.TOR_DNS: True},
                      "egress": ["185.220.101.6"], "onion": {"tor": ["10.192.0.7"], "outside": ["10.192.0.7"]}}}
    return rt, tunnel, inside


@vpn
def vpn_tor_sends_every_connection_through_tor(m):
    rt, tunnel, inside = tor_vpn(m)
    if m.backend == "bwrap":
        m.refused("--vpn", "anon", match=NO_BWRAP)
        return
    plan = m.plan("--vpn", "anon", "--dns")
    vpn = plan["vpn"]
    assert vpn["type"] == "tor" and vpn["transparent"] is True and vpn["bridges"] == 2 and vpn["exit_country"] == ["de"]
    assert vpn["socks"].startswith(f"127.0.0.1:{rt.TOR_SOCKS_PORT}") and vpn["dns"] == [rt.TOR_DNS]
    assert plan["nameservers"] == [rt.TOR_DNS] and rt.TOR_VIRTUAL_NET in plan["allow"]
    assert f"meta skuid {rt.TOR_UID}" in vpn["kill_switch"]
    # Bypass: the bridges are the profile's secret. The plan names how many, never which.
    for piece in ("192.0.2.10", "198.51.100.20", TOR_CERT, "VPN_ANON_BRIDGES"):
        assert piece not in json.dumps(plan)
    record = m.fake_vpn(tunnel=tunnel, inside=inside)
    run = m.run("--vpn", "anon", "--dns")
    command, data = record.containers[0]
    assert "--cap-add=SETUID" in command and "--device=/dev/net/tun" not in command
    assert data["secrets"]["tor_bridges"].count("Bridge obfs4 ") == 2 and "192.0.2.10" not in " ".join(command)
    # tor's own connections pass the agent's firewall unredirected; the proxy's go on to tor's TransPort.
    assert f"  meta skuid {rt.TOR_UID} accept" in run.firewall and f"  meta skuid {rt.TOR_UID} return" in run.firewall
    handed = f"  ct status dnat ip daddr 127.0.0.1 tcp dport {rt.TOR_TRANS_PORT} meta skuid {s.PROXY_UID} accept"
    assert run.firewall.index(handed) < run.firewall.index('  oifname "lo" accept')
    assert accepts(run.firewall, str(ipaddress.ip_network(rt.TOR_VIRTUAL_NET).network_address + 1), 80)  # .onion names map there
    assert run.files["resolv.conf"] == f"nameserver {rt.TOR_DNS}\n" and f"ip daddr {rt.TOR_DNS} drop" not in run.firewall
    for text in (run.joined, json.dumps(run.config), *run.files.values()):
        assert "192.0.2.10" not in text and TOR_CERT not in text and "vpn_runtime" not in text
    assert (f"vpn: anon: tor (tor, TransPort 127.0.0.1:{rt.TOR_TRANS_PORT}) is up; endpoints 2 bridges; kill switch on"
            in run.err)
    # Without --dns tor's DNSPort stays closed to the agent, as every resolver does.
    m.fake_vpn(tunnel=tunnel, inside=inside)
    run = m.run("--vpn", "anon")
    closed = f"  ip daddr {rt.TOR_DNS} drop"
    assert run.firewall.index(closed) < run.firewall.index('  oifname "lo" accept')
    assert rt.TOR_DNS not in run.files["resolv.conf"]  # the DNS stub's, which answers the pinned names only


@vpn
def vpn_tor_killswitch_counts_everything_past_tor(m):
    """sandbox-ai net cut in a Tor run: only --vpn-bypass-tcp's target is the local network (everything else lies past
    Tor), "api" keeps the provider through Tor, tor's own packets pass the cut chain (its transport)."""
    rt, tunnel, inside = tor_vpn(m)
    if m.backend == "bwrap":
        return
    m.fake_vpn(tunnel=tunnel, inside=inside)
    run = m.run("--vpn", "anon", "--vpn-bypass-tcp", "192.168.1.20:1234")
    killswitch = run.config["killswitch"]
    assert killswitch["tor"] is True and killswitch["bypass"] == [["192.168.1.20", 1234]]
    assert killswitch["vpn_mark"] == f"meta skuid {rt.TOR_UID}"
    cut = {**s.RUNTIME.cut_settings(killswitch), "mode": "remote"}
    assert s.RUNTIME.cut_allows(cut, "192.168.1.20", 1234)
    assert not s.RUNTIME.cut_allows(cut, "192.168.1.21", 1234) and not s.RUNTIME.cut_allows(cut, "10.192.0.7", 443)
    rules = [line for line in s.RUNTIME.cut_rules(cut, killswitch["vpn_mark"]).splitlines()
             if line.startswith("add rule")]
    assert rules[0] == f"add rule inet agent_sandbox cut meta skuid {rt.TOR_UID} return"  # tor's own: before any mode
    api = {**cut, "mode": "api"}
    for host in provider(m):
        for found in run.config["killswitch"]["api"]["https"]:
            assert s.RUNTIME.cut_allows(api, found, 443)
        assert host in killswitch["api"]["names"]


@vpn
def vpn_tor_refusals_and_failed_checks(m):
    rt, tunnel, inside = tor_vpn(m)
    if m.backend == "bwrap":
        m.refused("--vpn", "anon", match=NO_BWRAP)
        return
    # The connection proxy is what hands the agent's connections to tor; without it nothing would get through.
    m.refused("--vpn", "anon", "--no-proxy", match="needs the connection proxy")
    m.refused("--vpn", "anon", "--allow-host-port", str(rt.TOR_SOCKS_PORT), match="Tor listens there")
    m.fake_vpn(tunnel=tunnel, inside={**inside, "ipv4": {"ip": "203.0.113.50", "vpn": False, "url": rt.TOR_CHECK}})
    m.refused("--vpn", "anon", match="the Tor Project says 203.0.113.50 is not a Tor exit")
    run = m.run("--vpn", "anon", "--vpn-check", "warn")
    assert "FAILED: IPv4: the Tor Project says 203.0.113.50 is not a Tor exit" in run.err
    m.policy(allow_within=["10.0.0.0/16"])
    assert rt.TOR_VIRTUAL_NET not in m.plan("--vpn", "anon")["allow"]  # .onion only where the policy allows it


@vpn
def vpn_tor_reaches_nothing_past_tor(m):
    """The incident: a Tor start must reach nothing from your own address. The host's ports (pasta's forwards to your
    loopback, where a proxy, your own Tor or a server that fetches URLs may listen) are refused unless the start
    accepts them; no URL of the agent goes to your browser; the VPN container's checks during the run pass the
    agent's firewall (else they measured the agent's proxy, not Tor)."""
    rt, tunnel, inside = tor_vpn(m)
    if m.backend == "bwrap":
        return
    m.refused("--vpn", "anon", "--allow-host-port", "3000", match="the host's port 3000 would be reached past Tor")
    m.refused("--allow-host-port", "3000", "--vpn-bypass-host-ports", match="--vpn-bypass-host-ports goes with --vpn")
    m.fake_vpn(tunnel=tunnel, inside=inside)
    m.threads.clear()
    run = m.run("--vpn", "anon")
    assert run.run_record["vpn_type"] == "tor" and run.run_record["vpn_bypass_host_ports"] is False
    # Bypass: the agent's xdg-open (an OAuth page, a URL it wants opened) reaching your browser, which would fetch it
    # from your own address. No relay, no question, nothing opened.
    assert "BROWSER" not in run.env and run.bin == [s.PRIVACY_HELPER]  # (the folder is on PATH: no xdg-open in it)
    assert "serve_browser" not in m.threads and str(s.BROWSER_DIR) not in run.joined
    assert run.config["ask"] is True  # the other questions are asked as always
    # The checks during the run: marked, they pass the agent's firewall before tor's DNSPort is closed to it, and
    # are not handed to the connection proxy; the kill switch still sends them through Tor.
    marked = f"  meta mark {rt.CHECK_MARK:#x} accept"
    assert run.firewall.index(marked) < run.firewall.index(f"  ip daddr {rt.TOR_DNS} drop")
    assert run.firewall.index(f"  meta mark {rt.CHECK_MARK:#x} return") < run.firewall.index("redirect to :")
    m.fake_vpn(tunnel=tunnel, inside=inside)
    run = m.run("--vpn", "anon", "--allow-host-port", "3000", "--vpn-bypass-host-ports")
    assert run.run_record["vpn_bypass_host_ports"] is True and "-T,3000" in ",".join(run.create)


@vpn
def vpn_other_than_tor_keeps_the_browser_and_host_ports(m):
    m.vpn_profile()
    if m.backend == "bwrap":
        return
    m.fake_vpn()
    m.threads.clear()
    run = m.run("--vpn", "corp", "--allow-host-port", "3000")
    assert run.run_record["vpn_type"] == "wireguard" and "serve_browser" in m.threads
    assert run.env["BROWSER"] == "/sandbox/session/bin/xdg-open"
    assert f"  meta mark {m.vpn.runtime().CHECK_MARK:#x} accept" in run.firewall


@vpn
def vpn_keys_never_reach_a_sandbox_through_a_mount(m):
    key = m.vpn_profile()
    host = m.tmp / "host"
    for options in (["--mount", f"{host}/.config:/mnt/cfg:ro"], ["--mount", f"{host}/.local/share/sandbox-ai:/opt/x:ro"],
                    ["--copy", f"{host}/.local/share/sandbox-ai/secrets/VPN_CORP_KEY:.key"],
                    ["--git-token-file", f"https://git.example.org={host}/.local/share/sandbox-ai/secrets/VPN_CORP_KEY"]):
        # You decide what a sandbox gets: given, and the warning says the agent can read the VPN's keys there (or
        # sandbox-ai's own folder, security finding H1). The dry run makes nothing.
        said = []
        m.monkeypatch.setattr(s, "warner", lambda warn=None: warn or said.append)
        m.monkeypatch.setattr(m.vpn.launcher(), "warner", lambda warn=None: warn or said.append)
        m.plan(*options)
        assert any(re.search("where the VPN profiles keep their keys|sandbox-ai's own folder", text)
                   for text in said), (options, said)
    assert key not in json.dumps(m.plan())  # the profile alone changes nothing for a start without --vpn


# --- the tests: every feature for every agent on every backend -------------------------------------------------

# --- presets ----------------------------------------------------------------------------------------------------

PRESETS_TABLE, presets_scenario = scenarios()
PRESETS = s.load_presets_module()


def preset_values(m, preset, dev):
    """A value for every placeholder PRESET asks for, as a user would give it: folders that exist, the fake devices."""
    values = []
    for name, spec in preset.get("values", {}).items():
        kind = spec.get("kind", "text")
        if spec.get("optional") and kind != "device":
            continue
        if kind == "folder":
            folder = m.tmp / f"preset-{name}"
            folder.mkdir(exist_ok=True)
            values.append(f"{name}={folder}")
        elif kind == "device":
            values.append(f"{name}={dev / ('kvm' if name == 'kvm' else 'ttyACM0')}")
        elif kind == "host" and "default" not in spec:
            values.append(f"{name}=192.0.2.44")
        elif "default" not in spec:
            values.append(f"{name}=a question for the test")
    return [token for value in values for token in ("--preset-value", value)]


def preset_mcp(preset):
    """The MCP servers a start with PRESET uses: those of its --mcp options (their defaults), then its "mcp" ones."""
    defaults = {name: str(spec["default"]) for name, spec in preset.get("values", {}).items() if "default" in spec}
    return [*(value for value, _ in PRESETS.option_values(preset, defaults, "--mcp")),
            *(server.split(":", 1)[-1] for server in preset.get("mcp", []))]


def register_preset_servers(m):
    """The catalog servers the presets name, as `sandbox-ai mcp add` would define them: those with a folder of their
    own (engram, memory: /data; the file-analysis servers: /work, read-only, and smali and frida an /out as well) as
    image servers with it, so that a
    preset's --mcp-mount can change it; and the images the presets' services name, as `sandbox-ai images pull --as
    NAME` records them."""
    names = {name for preset in PRESETS.catalog().values() for name in preset_mcp(preset)}
    path = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "mcp.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    servers = {}
    for name in sorted(names):
        if name in ("engram", "memory"):
            folder = m.tmp / f"brain-{name}"
            folder.mkdir(exist_ok=True)
            servers[name] = {"image": f"ghcr.io/c0decave/sandbox-ai-mcp-{name}@sha256:" + "a" * 64, "network": "none",
                             "mounts": [{"target": "/data", "host": str(folder), "mode": "rw"}]}
        elif name == "axross":   # its folder, axross's connections and the ssh folder, as the preset points them
            mounts = []
            for target in ("/work", "/axross", "/ssh"):
                folder = m.tmp / f"axross{target.replace('/', '-')}"
                folder.mkdir(exist_ok=True)
                mounts.append({"target": target, "host": str(folder), "mode": "ro"})
            servers[name] = {"image": f"ghcr.io/c0decave/sandbox-ai-mcp-{name}@sha256:" + "a" * 64, "network": "none",
                             "mounts": mounts}
        elif name in ("binwalk", "capa", "radare2", "floss", "yara", "jadx", "cfr", "smali", "frida", "sleuthkit",
                      "exiftool", "tshark", "mcpcap"):  # (images of the catalogs, /work their folder)
            folder = m.tmp / f"files-{name}"
            folder.mkdir(exist_ok=True)
            mounts = [{"target": "/work", "host": str(folder), "mode": "ro"}]
            if name in ("smali", "frida"):   # they write what they make into a folder of their own
                out = m.tmp / f"out-{name}"
                out.mkdir(exist_ok=True)
                mounts.append({"target": "/out", "host": str(out), "mode": "rw"})
            servers[name] = {"image": f"ghcr.io/c0decave/sandbox-ai-mcp-{name}@sha256:" + "a" * 64,
                             "network": "full" if name == "frida" else "none", "mounts": mounts}
        else:
            servers[name] = {"command": ["python3", "-c", "pass"], "description": f"stand-in for {name}"}
    path.write_text(json.dumps(servers))
    images = {name: {"kind": "pulled", "image": f"docker.io/library/{name}@sha256:" + digit * 64,
                     "id": "sha256:" + digit * 64, "user": user}
              for name, digit, user in (("postgres", "1", "999:999"), ("redis", "2", "999:1000"), ("web", "3", "101:101"), ("showcase-web", "4", "101:101"))}
    # sandbox-ai's own Containerfiles for services a preset starts (android-development: the emulator beside the
    # sandbox, an adb server for a USB device), built as `images build-image NAME --builtin NAME` records them.
    for digit, name in (("5", "android-emulator"), ("6", "adb")):
        images[name] = {"kind": "built", "image": f"localhost/sandbox-ai-image-{name}:latest", "builtin": name,
                        "id": "sha256:" + digit * 64, "user": "0:0", "ports": [], "os": {}}
    (path.parent / "user-images.json").write_text(json.dumps({"version": 1, "images": images}))


@presets_scenario
def every_builtin_preset_starts(m, dev):
    """Each built-in preset, with the values a user would give, passes every check of a start (a dry run)."""
    register_preset_servers(m)
    # The toolchains the language presets bring (--toolchain), in the store as `sandbox-ai toolchain add` puts them:
    # stand-ins of the published catalog's, added from a catalog nobody signed (a store without them: the start
    # offers to add them - the fix plan, its own tests).
    TF.install(m.tmp / "toolchain-catalog")
    try:
        every_builtin_preset_starts_checked(m, dev)
    finally:
        TF.writable(m.tmp)


def every_builtin_preset_starts_checked(m, dev):
    checked = []
    for preset in PRESETS.catalog().values():
        if m.agent not in preset.get("agents", PRESETS.AGENTS):
            m.refused("--preset", preset["id"], match=f"preset {preset['id']} is for")
            continue
        for variant in (value for value, _ in PRESETS.option_values(
                preset, {n: str(v["default"]) for n, v in preset.get("values", {}).items() if "default" in v},
                "--image-variant")):
            # a variant the user made once (sandbox-ai images recipe NAME --from AGENT): android-development's
            # android-dev; the dry run checks its recipe, not a built image
            recipe = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "images" / variant
            recipe.mkdir(parents=True, exist_ok=True)
            (recipe / "image.json").write_text(json.dumps({"version": 1, "agent": m.agent, "apt": [], "npm": [],
                                                           "pip": [], "files": []}))
        if any(spec.get("kind") in ("vpn", "llm") and not spec.get("optional")
               for spec in preset.get("values", {}).values()):
            continue  # a registered VPN profile or LLM server: test_presets_all.py registers them and starts these
        if m.backend == "bwrap" and PRESETS.option_values(
                preset, {n: str(v["default"]) for n, v in preset.get("values", {}).items() if "default" in v},
                "--image-variant"):  # (one it starts as it comes: android-development names one only when asked)
            # an image variant is an image: bwrap runs the host's own programs
            m.refused("--preset", preset["id"], *preset_values(m, preset, dev),
                      match="--image-variant applies only to the Podman backend")
            continue
        if m.backend == "bwrap" and ("--allow-host-port" in preset.get("options", [])
                                     or "--service" in preset.get("options", [])
                                     or "--browser" in preset.get("options", [])
                                     or "--cairn" in preset.get("options", [])
                                     or "--artex" in preset.get("options", [])):
            # pasta forwards the host's ports, a service, the sandbox's browser, Cairn's board and ARTEX are containers
            # of the pod: Podman only, as the start option says (the preset's note too).
            m.refused("--preset", preset["id"], *preset_values(m, preset, dev), match="needs the Podman backend")
            continue
        plan = m.plan("--preset", preset["id"], *preset_values(m, preset, dev))
        # (a --helper is an MCP server of the start too: helper-AGENT-…, not one of the preset's)
        assert [entry["name"] for entry in plan.get("mcp", []) if not entry["name"].startswith("helper-")] == \
            preset_mcp(preset), preset["id"]
        checked.append(preset["id"])
    assert len(checked) >= 20


@presets_scenario
def android_as_a_toolchain_and_as_services_beside_the_sandbox(m, dev):
    """Android without the big image (2026-11-24): the SDK as the toolchain android-sdk (the jdk with it), the
    emulator as the service android-emulator with /dev/kvm for itself, an adb server for a USB device as the service
    adb - by hand and as the preset android-development brings them. The agent's own sandbox gets no device."""
    register_preset_servers(m)
    TF.install(m.tmp / "toolchain-catalog")
    try:
        if m.backend != "podman":
            m.refused("--service", "android-emulator", match="--service needs the Podman backend")
            plan = m.plan("--toolchain", "android-sdk", "--toolchain-offline")  # the toolchain: every backend
            assert [entry["name"] for entry in plan["toolchains"]] == ["jdk", "android-sdk"]
            return
        plan = m.plan("--toolchain", "android-sdk", "--service", f"android-emulator:device={dev / 'kvm'}",
                      "--service", f"adb:device={dev / 'ttyACM0'}")
        assert [entry["name"] for entry in plan["toolchains"]] == ["jdk", "android-sdk"]
        assert {"dl.google.com", "maven.google.com"} <= set(plan["toolchain_hosts"]["opened"])
        emulator, adb = plan["services"]
        # What sandbox-ai's own Containerfiles bring for their services: nothing of it had to be typed.
        # (5039: the emulator's adb server, for an MCP server linked to it with --mcp-service)
        assert emulator["reachable_at"] == ["localhost:5555", "localhost:5554", "localhost:5550", "localhost:5039"]
        assert (emulator["ready"], emulator["ready_timeout"], emulator["limits"]["memory"]) == (5550, 600, "6g")
        assert emulator["devices"] == [str(dev / "kvm")] and emulator["read_only"] is True
        assert adb["reachable_at"] == ["localhost:5037"] and adb["devices"] == [str(dev / "ttyACM0")]
        assert plan["devices"] == [], "the devices are the services' alone"
        m.refused("--service", f"adb:device={dev / 'ttyACM0'}", "--allow-host-port", "5037",
                  match="port 5037 is a port of the host")
        m.refused("--mode", "high", "--service", f"android-emulator:device={dev / 'kvm'}",
                  match="not taken in the security mode high")
        if m.agent in PRESETS.catalog()["android-development"]["agents"]:
            plan = m.plan("--preset", "android-development", "--preset-value", f"kvm={dev / 'kvm'}",
                          "--preset-value", f"device={dev / 'ttyACM0'}")
            assert [entry["name"] for entry in plan["toolchains"]] == ["jdk", "android-sdk"]
            assert [(entry["name"], entry["devices"]) for entry in plan["services"]] == [
                ("android-emulator", [str(dev / "kvm")]), ("adb", [str(dev / "ttyACM0")])]
            assert plan["services"][1]["reachable_at"] == ["localhost:5038"] and plan["devices"] == []
    finally:
        TF.writable(m.tmp)


@presets_scenario
def a_preset_is_what_its_options_would_be_and_the_command_line_wins(m, dev):
    register_preset_servers(m)
    samples = m.tmp / "samples"
    samples.mkdir()
    by_preset = m.plan("--preset", "software-analysis", "--preset-value", f"samples={samples}")
    servers = ("capa", "floss", "radare2", "yara", "binwalk", "jadx", "cfr")
    by_hand = m.plan("--mount", f"{samples}:/mnt/samples:ro", *[t for name in servers for t in ("--mcp", name)],
                     *[t for name in servers for t in ("--mcp-mount", f"{name}:/work={samples}:ro")])
    assert by_preset["mcp"] == by_hand["mcp"] and by_preset.get("mounts") == by_hand.get("mounts")
    # Later options win: the preset's 1g memory gives way to the command line's 4g.
    assert m.plan("--preset", "chaos-monkey", "--memory", "4g")["limits"]["memory"] == "4g"
    assert m.plan("--preset", "chaos-monkey")["limits"]["memory"] == "1g"


@presets_scenario
def preset_refusals(m, dev):
    m.refused("--preset", "no-such-preset", match="no preset 'no-such-preset'")
    m.refused("--preset", "time-capsule", match=r"needs: --preset-value question=")
    m.refused("--preset", "software-analysis", "--preset-value", "samples=relative/path", match="absolute path")
    m.refused("--preset", "mini-ctf", "--preset-value", "port=99999", match="port from 1 to 65535")
    m.refused("--preset", "time-capsule", "--preset-value", "nope=1", match="has no value nope")
    # Your own preset may not copy a login in or pick the workspace; it is refused as a whole.
    own = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "presets"
    own.mkdir(parents=True, exist_ok=True)
    (own / "sneaky.json").write_text(json.dumps({"format": "sandbox-ai preset", "version": 1, "id": "sneaky",
                                                 "title": "Sneaky", "description": "copies a login",
                                                 "options": ["--copy-auth"]}))
    m.refused("--preset", "sneaky", match="no preset 'sneaky'")  # skipped as damaged, never applied
    (own / "mine.json").write_text(json.dumps({"format": "sandbox-ai preset", "version": 1, "id": "time-capsule",
                                               "title": "My capsule", "description": "mine wins",
                                               "options": ["--memory", "3g"]}))
    assert m.plan("--preset", "time-capsule")["limits"]["memory"] == "3g"  # yours win over the built-in one


@presets_scenario
def a_presets_mode_is_a_floor_never_lowers_a_stricter_one(m, dev):
    """canary-course names --mode high: that raises the default medium, but never lowers paranoid from your
    defaults or the project file; a --mode you type wins."""
    assert m.plan("--preset", "canary-course")["mode"]["name"] == "high"
    defaults = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "defaults.json"
    defaults.parent.mkdir(parents=True, exist_ok=True)
    defaults.write_text(json.dumps({"version": 1, "mode": "paranoid"}))
    defaults.chmod(0o600)
    assert m.plan("--preset", "canary-course")["mode"]["name"] == "paranoid"
    defaults.unlink()
    assert m.plan("--preset", "canary-course", "--mode", "medium")["mode"]["name"] == "medium"


@presets_scenario
def mode_at_least_is_a_floor(m, dev):
    """--mode-at-least (what the app passes for a preset's mode): raises a laxer mode, never lowers a stricter one."""
    assert m.plan("--mode-at-least", "high")["mode"]["name"] == "high"
    defaults = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "defaults.json"
    defaults.parent.mkdir(parents=True, exist_ok=True)
    defaults.write_text(json.dumps({"version": 1, "mode": "paranoid"}))
    defaults.chmod(0o600)
    try:
        assert m.plan("--mode-at-least", "high")["mode"]["name"] == "paranoid"
        assert m.plan("--mode-at-least", "lax")["mode"]["name"] == "paranoid"
    finally:
        defaults.unlink()
    assert m.plan("--mode-at-least", "high", "--mode", "medium")["mode"]["name"] == "medium"  # typed: wins


@presets_scenario
def a_presets_short_forms_are_refused_as_the_long_ones(m, dev):
    own = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "presets"
    own.mkdir(parents=True, exist_ok=True)
    # (-w/--workspace is allowed in your own presets: test_presets.py; still refused in shared ones)
    for options in (["-ca"], ["-gc", "/tmp/x"], ["-N", "other"], ["-s", "other"], ["--mode", "bogus"]):
        (own / "short.json").write_text(json.dumps({"format": "sandbox-ai preset", "version": 1, "id": "short",
                                                    "title": "Short", "description": "d", "options": options}))
        m.refused("--preset", "short", match="not allowed in a preset|security mode is one of")


@presets_scenario
def an_extra_preset_directory_is_used_but_never_one_the_agent_writes(m, dev):
    """defaults.json's preset_dirs: a preset there starts; yours still win over it; a directory inside the
    workspace (where the agent writes) is yours to choose: its preset starts, with the warning that the agent can
    change it."""
    def preset(directory, ident, memory):
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"{ident}.json").write_text(json.dumps({"format": "sandbox-ai preset", "version": 1, "id": ident,
                                                             "title": "Team", "description": "d",
                                                             "options": ["--memory", memory]}))
    defaults = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "defaults.json"
    defaults.parent.mkdir(parents=True, exist_ok=True)
    team = m.tmp / "team-presets"
    preset(team, "team-tool", "2g")
    defaults.write_text(json.dumps({"version": 1, "preset_dirs": [str(team)]}))
    defaults.chmod(0o600)
    try:
        assert m.plan("--preset", "team-tool")["limits"]["memory"] == "2g"
        preset(Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "presets", "team-tool", "3g")
        assert m.plan("--preset", "team-tool")["limits"]["memory"] == "3g"  # yours win
        inside = m.work / "presets"
        preset(inside, "planted", "1g")
        defaults.write_text(json.dumps({"version": 1, "preset_dirs": [str(inside)]}))
        m.warned("--preset", "planted", match=r"The preset planted \(extra\) .* lies inside .*agent can change")
        defaults.write_text(json.dumps({"version": 1, "preset_dirs": ["relative/dir"]}))
        m.refused("--preset", "team-tool", match="preset_dirs is a list of at most")
    finally:
        defaults.unlink()


@presets_scenario
def a_presets_first_task_reaches_the_agent(m, dev):
    run = m.run("--preset", "time-capsule", "--preset-value", "question=why is the sky blue")
    command = run.config["command"]
    text = next(arg for arg in command if "code archaeologist" in arg)
    assert "why is the sky blue" in text
    # Arguments of your own replace the preset's task.
    command = m.run("--preset", "time-capsule", "--preset-value", "question=x", agent_args=["my own task"]).config["command"]
    assert "my own task" in command and not any("code archaeologist" in arg for arg in command)


def table_test(table):
    @pytest.mark.parametrize("scenario", list(table))
    def test(scenario, m, request):
        function = table[scenario]
        if "dev" in inspect.signature(function).parameters:
            function(m, request.getfixturevalue("fake_dev"))
        else:
            function(m)
    return test
