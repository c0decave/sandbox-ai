"""Tor Browser (--browser torbrowser) end to end: the real ./sandbox-ai with only Podman faked (live_fakes.py), a Tor
profile made with `sandbox-ai vpn add`, and - for a start that runs - the real vpn_runtime.py in its Tor container with
a fake tor. What is checked: the dry run's plan and notes (not inspected, said), the refusals as the user sees them,
the torrc the Tor container writes (Tor Browser's SocksPort only for such a start) and the agent's firewall the start
gives the supervisor (the port only for Tor Browser's group). What only a real Tor Browser behind a real Tor proves is
tests/test_torbrowser_live.py."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from live_fakes import Host  # noqa: E402

TOR_IMAGE = "localhost/sandbox-ai-tor:latest"
TB_IMAGE = "localhost/sandbox-ai-torbrowser:latest"
DONE = [[[1, 50, "Loading relay descriptors"], [3, 100, "Done"]]]
TOR_RUN = {"FAKE_TOR_SCHEDULE": json.dumps(DONE), "FAKE_TOR_SPEED": "20", "FAKE_TOR_DNS": "{}"}


@pytest.fixture
def host(tmp_path):
    made = Host(tmp_path)
    made.add_image(TOR_IMAGE, "localhost/claude-sandbox:latest")
    made.add_image(TB_IMAGE, labels={"sandbox-ai.role": "torbrowser"})
    added = made.run("vpn", "add", "tor-test", "--tor", "--check-url", "https://check.torproject.org/api/ip",
                     "--no-dns-probe")
    assert added.returncode == 0, added.stderr
    return made


def plan_of(host, *options):
    result = host.run("claude", *options, "--dry-run")
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout), result.stderr


def test_e2e_the_dry_run_plans_tor_browser_on_its_own_socks_port_not_inspected(host):
    plan, err = plan_of(host, "--vpn", "tor-test", "--browser", "torbrowser", "--browser-tor-security", "safest")
    browser, vpn = plan["browser"], plan["vpn"]
    assert browser["kind"] == "torbrowser" and browser["name"] == "Tor Browser" and browser["control"] == "human"
    assert browser["image"] == TB_IMAGE and browser["build"] == "sandbox-ai build torbrowser"
    assert browser["user"] == "0:951" and browser["ca"] is None and browser["cdp"] is None
    assert browser["config"]["security"] == "safest" and browser["config"]["socks_port"] == 9150
    assert browser["tor_browser"]["inspected"] is False and browser["tor_browser"]["socks"] == "127.0.0.1:9150"
    assert "127.0.0.1:9150" in vpn["tor_browser"] and "group 951" in vpn["tor_browser"]
    # Said before it runs: what passes it is not inspected, what does not apply, that the kill switch holds.
    for words in ("Tor Browser 16.0.1", "not inspected", "the privacy check does not see what you upload",
                  "approvals and canaries do not apply", "The kill switch (sandbox-ai net cut) still stops it"):
        assert words in err, words
    assert "not Tor Browser" not in err


def test_e2e_without_a_tor_profile_it_is_refused_with_the_reason(host):
    result = host.run("claude", "--browser", "torbrowser", "--dry-run")
    assert result.returncode != 0
    assert "needs a Tor profile as --vpn" in result.stderr and "never starts a tor of its own" in result.stderr


def test_e2e_the_agent_drives_it_when_you_choose_so_said_never_refused(host):
    """User (2026-11-29): 'warum kann nicht firefox oder tor-browser vom agent gesteuert werden??' - a note, no gate:
    the start goes on and says what it means; its firewall lets Tor Browser's group answer on its control port."""
    result = host.run("claude", "--vpn", "tor-test", "--browser", "torbrowser", "--browser-control", "both",
                      "--dry-run")
    assert result.returncode == 0, result.stderr
    said = " ".join(result.stderr.split())
    for words in ("the agent drives Tor Browser", "not inspected by the connection proxy either",
                  "navigator.webdriver", "Keep its security level"):
        assert words in said, words
    browser = json.loads(result.stdout)["browser"]
    assert browser["bidi"] == "ws://127.0.0.1:9222/session" and browser["config"]["cdp_port"] == 9222
    keep = host.directory / "kept"
    host.run("claude", "--vpn", "tor-test", "--browser", "torbrowser", "--browser-control", "agent", env={
        "FAKE_PODMAN_RUN": "0:0", "FAKE_PODMAN_KEEP": str(keep), **TOR_RUN})
    output = (keep / "session" / "firewall.nft").read_text()
    assert "ip saddr 127.0.0.1 ip daddr 127.0.0.1 tcp sport 9222 ct direction reply meta skgid 951 accept" in output
    assert (keep / "session" / "browser_mcp.py").is_file()


def test_e2e_a_missing_image_names_its_build(host, tmp_path):
    other = Host(tmp_path / "other")
    other.add_image(TOR_IMAGE, "localhost/claude-sandbox:latest")
    assert other.run("vpn", "add", "tor-test", "--tor", "--check-url", "https://check.torproject.org/api/ip",
                     "--no-dns-probe").returncode == 0
    result = other.run("claude", "--vpn", "tor-test", "--browser", "torbrowser",
                       env={"SANDBOX_AI_NO_AUTO_BUILD": "1", **TOR_RUN})
    assert result.returncode != 0 and "sandbox-ai build torbrowser" in result.stderr


def test_e2e_its_tor_opens_its_socks_port_and_the_firewall_keeps_it_its_own(host):
    """A start that runs (FAKE_PODMAN_RUN): the Tor container's real vpn_runtime.py writes Tor Browser's SocksPort
    into its torrc, and the supervisor's configuration holds the agent's firewall rules that keep it Tor Browser's."""
    keep = host.directory / "kept"
    result = host.run("claude", "--vpn", "tor-test", "--browser", "torbrowser", env={
        "FAKE_PODMAN_RUN": "0:0", "FAKE_PODMAN_KEEP": str(keep), **TOR_RUN})
    torrc = (host.directory / "tor-container" / "run" / "torrc").read_text().splitlines()
    assert "SocksPort 127.0.0.1:9150 IPv6Traffic PreferIPv6 KeepAliveIsolateSOCKSAuth" in torrc, result.stderr
    assert "SocksPort 0" not in torrc and "ControlPort 0" in torrc  # (tor refuses "SocksPort 0" beside a SocksPort)
    # The agent's firewall (the supervisor loads it before anything of the pod starts): the port only for Tor
    # Browser's group, refused to everyone else, nothing else of that group - after the kill switch's chain, before
    # loopback is accepted.
    output = (keep / "session" / "firewall.nft").read_text().split(" chain output {")[1].split("\n }")[0]
    lines = [line.strip() for line in output.splitlines()]
    rules = ["ip saddr 127.0.0.1 tcp sport 9150 meta skuid ne 950 reject with tcp reset",
             "ip daddr 127.0.0.1 tcp dport 9150 meta skgid 951 accept",
             "ip daddr 127.0.0.1 tcp dport 9150 reject with icmpx type admin-prohibited",
             "meta skgid 951 reject with icmpx type admin-prohibited"]
    assert lines.index("jump cut") < lines.index(rules[0]) < lines.index(rules[1]) < lines.index(rules[2]) < \
        lines.index(rules[3]) < lines.index('oifname "lo" accept')
    config = json.loads((keep / "session" / "config.json").read_text())
    assert config["killswitch"]["tor_browser_socks"] == 9150  # sandbox-ai net cut stops it
    assert json.loads((keep / "session" / "browser.json").read_text())["kind"] == "torbrowser"
    # The connection proxy writes its one record (Tor Browser, not inspected) from this.
    assert json.loads((keep / "proxy" / "proxy.json").read_text())["tor_browser"] == {"socks_port": 9150}
    # The supervisor waits for no CA for it (it trusts none of the run's).
    assert [entry for entry in config["services"] if entry["name"] == "browser"][0].get("ca") is None


def test_e2e_a_plain_tor_start_has_its_socks_port_ready_and_kept_its_own(host):
    """Every Tor start has Tor Browser's SocksPort ready (`sandbox-ai browser start NAME torbrowser` takes it while it
    runs, no restart), guarded as with Tor Browser: only its group reaches it - which nothing of the pod has while no
    Tor Browser runs -, only tor answers there, the kill switch covers it."""
    keep = host.directory / "kept"
    result = host.run("claude", "--vpn", "tor-test", env={"FAKE_PODMAN_RUN": "0:0", "FAKE_PODMAN_KEEP": str(keep),
                                                          **TOR_RUN})
    torrc = (host.directory / "tor-container" / "run" / "torrc").read_text().splitlines()
    assert "SocksPort 127.0.0.1:9150 IPv6Traffic PreferIPv6 KeepAliveIsolateSOCKSAuth" in torrc, result.stderr
    assert not any(line.startswith("SocksPort 127.0.0.1:9050") for line in torrc), "no --socks: 9050 stays closed"
    output = (keep / "session" / "firewall.nft").read_text()
    assert "ip daddr 127.0.0.1 tcp dport 9150 meta skgid 951 accept" in output
    assert "meta skgid 951 reject with icmpx type admin-prohibited" in output
    assert "ip saddr 127.0.0.1 tcp sport 9150 meta skuid ne 950 reject with tcp reset" in output
    config = json.loads((keep / "session" / "config.json").read_text())
    assert config["killswitch"]["tor_browser_socks"] == 9150
    assert "tor_browser" not in json.loads((keep / "proxy" / "proxy.json").read_text()), "no Tor Browser: no record"


def test_e2e_a_start_without_tor_has_no_such_port(host):
    keep = host.directory / "kept"
    host.run("claude", env={"FAKE_PODMAN_RUN": "0:0", "FAKE_PODMAN_KEEP": str(keep)})
    assert "9150" not in (keep / "session" / "firewall.nft").read_text()
