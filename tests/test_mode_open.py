"""The security mode open (0.2.90, the user 2026-12-28: "haben wir einen modus in dem alles erlaubt ist? ... wir bauen
hier keine nanny software"): everything allowed in one switch - lax, and no request filtering (--pentest-all), the URL
guard's kinds allowed, no privacy check, the guards report only (a known malicious package version too), and what no
other mode opens: private addresses by any name, link-local, the clouds' metadata services (said once), this host's
loopback. Telemetry stays off. Only the administrator's policy holds something back, and the start says what.

The fixture `m` is the feature matrix's (tests/test_feature_matrix.py); the firewall is judged by nft_sim."""
import importlib.util
import ipaddress
import json
from pathlib import Path
import re
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nft_sim  # noqa: E402
import test_feature_matrix as fm  # noqa: E402
from test_feature_matrix import m  # noqa: E402,F401  (fixture)

ROOT = Path(__file__).resolve().parents[1]
s = fm.s
MODES = s.MODES
rt = s.RUNTIME


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


OPEN_DECIDE = {"exfil": "allow", "relays": "allow", "proxy-requests": "allow", "address-names": "allow",
               "embedded-urls": "allow", "canaries": "report", "young-packages": "allow", "new-packages": "allow"}


# --- the mode itself ---------------------------------------------------------------------------------------------

def test_open_is_the_laxest_mode_and_says_what_it_does():
    assert MODES.NAMES == ("open", "lax", "low", "medium", "high", "paranoid") and MODES.DEFAULT == "medium"
    assert MODES.rank("open") < MODES.rank("lax") and "open" not in MODES.STRICT
    mode = MODES.MODES["open"]
    assert mode["network"] == ["--egress-all-allow"] and mode["ask"] == "off" and mode["privacy_check"] == "off"
    assert "--pentest-all" in mode["flags"] and "--log-debug" in mode["flags"]
    assert mode["decide"] == OPEN_DECIDE
    assert mode["canaries"] == {"on_read": "report", "on_send": "report"}
    assert mode["packages_base"] == {"min_age": "report", "new_names": "report", "malicious": "report"}
    assert mode["secrets"] == {"on_send": "report", "on_shape": "report"}
    assert mode["addresses"] == "open"
    summary = mode["summary"]
    for words in ("everything allowed", "--pentest-all", "metadata", "loopback", "malicious", "telemetry stays off"):
        assert words in summary, words
    # The other modes are as they were.
    assert MODES.MODES["lax"]["network"] == ["--egress-all-allow"] and "addresses" not in MODES.MODES["lax"]
    assert [line.split(":")[0] for line in MODES.summaries()] == list(MODES.NAMES)
    # Every key of the mode says how it changes for a running sandbox (mode_cmd).
    for key in mode:
        assert key in MODES.SWITCH, key
    assert MODES.SWITCH["decide"][0] == "live" and MODES.SWITCH["addresses"][0] == "restart"


def test_every_copy_of_the_mode_names_has_open_first():
    assert rt.MODE_NAMES == MODES.NAMES
    web = load("webui_for_open", "sandbox/webui.py")
    assert tuple(web.MODE_NAMES) == MODES.NAMES and tuple(web.MODE_ORDER) == MODES.NAMES
    assert 'const MODE_NAMES = ["open", "lax", "low", "medium", "high", "paranoid"];' in \
        (ROOT / "sandbox/web/app.js").read_text()
    assert 'mode: ["open", "lax", "low", "medium", "high", "paranoid"]' in (ROOT / "sandbox/web/app.js").read_text()
    mode_cmd = load("mode_cmd_for_open", "sandbox/mode_cmd.py")
    assert "open, lax, low, medium, high, paranoid" in mode_cmd.__doc__


def test_the_policy_minimum_refuses_open_as_any_mode_below_it(m):
    m.policy(min_mode="lax")
    m.refused("--mode", "open", match=r"below the administrator's minimum, lax")


# --- a start in open -----------------------------------------------------------------------------------------------

def test_plan_open(m):
    plan = m.plan("--mode", "open")
    options = plan["mode"]["options"]
    for token in ("--egress-all-allow", "--ask=off", "--privacy-check=off", "--log-debug", "--pentest-all"):
        assert token in options, token
    for kind, value in OPEN_DECIDE.items():
        assert f"--decide={kind}={value}" in options
    assert plan["egress_all_allow"] and plan["log_debug"] and plan["privacy_check"] == "off"
    assert plan["proxy"]["enabled"]  # everything still passes the proxy, and is logged
    loopback = plan["host_loopback"]
    assert loopback["address"] == ("169.254.1.3" if m.backend == "podman" else "10.0.2.2")
    run = m.run("--mode", "open")
    assert run.config["ask"] is False and run.config["log_debug"]
    packages = run.proxy["packages"]
    assert (packages["malicious"], packages["min_age"], packages["new_names"]) == ("report", "report", "report")
    assert run.proxy["profile"]["all"] and run.config["follow"]["open"] is True
    assert run.env["SANDBOX_AI_HOST_LOOPBACK"] == loopback["address"]
    # The kill switch counts it as the host (net cut cuts it as it cuts the host's ports).
    cut = rt.cut_settings(run.config["killswitch"])
    assert cut["machine_host"] == loopback["address"] and rt.cut_class(cut, loopback["address"], 8080) == "host"
    if m.backend == "podman":
        network = s.pod_network(run.a)
        assert "--map-host-loopback,169.254.1.3" in network and "--no-map-gw" not in network
    else:
        assert "--disable-host-loopback" not in run.slirp
    assert "telemetry stays off" in run.err and "metadata" in run.err
    # One note for the mode, not one per decision it sets.
    assert not re.search(r"--decide exfil=allow", run.err) and "--pentest-profile" not in run.err


def test_open_resolves_names_with_this_hosts_resolver(m):
    """The mode open asks this host's own resolver (LAN names resolve as on the host), never the public ones lax asks:
    pasta's forwarder 169.254.1.1 (given to pasta by the start, also in podman machine's VM, where it is the VM's
    resolver - gvproxy, the Mac's), slirp4netns's at .3 (10.0.2.3) - both send it to the host's /etc/resolv.conf
    nameservers, a systemd-resolved 127.0.0.53 too (open keeps the host's loopback reachable)."""
    forwarder = "169.254.1.1" if m.backend == "podman" else "10.0.2.3"
    run = m.run("--mode", "open")
    assert f"nameserver {forwarder}" in run.files["resolv.conf"] and "1.1.1.1" not in run.files["resolv.conf"]
    assert [forwarder, 53] in run.proxy["allow"]["tcp"]
    assert fm.reached(run.firewall, forwarder, 53, "udp") == "direct"
    if m.backend == "podman":
        assert f"--dns-forward,{forwarder}" in s.pod_network(run.a)
    else:
        assert "--disable-host-loopback" not in run.slirp
    plan = m.plan("--mode", "open")
    assert plan["host_resolver"] == forwarder
    # With a --subnet of its own: its .3, the forwarder of both backends there.
    run = m.run("--mode", "open", "--subnet", "10.77.0.0/24")
    assert "nameserver 10.77.0.3" in run.files["resolv.conf"]
    # A --nameserver of yours wins; lax keeps the public ones.
    assert "nameserver 9.9.9.9" in m.run("--mode", "open", "--nameserver", "9.9.9.9").files["resolv.conf"]
    lax = m.run("--mode", "lax")
    assert "nameserver 1.1.1.1" in lax.files["resolv.conf"] and forwarder not in lax.files["resolv.conf"]
    assert m.plan("--mode", "lax").get("host_resolver") is None


def test_open_on_a_mac_resolves_with_the_vms_resolver_which_is_the_macs(m, monkeypatch):
    if m.backend != "podman":
        pytest.skip("podman machine: Podman only")
    monkeypatch.setattr(s, "on_machine", lambda a: True)
    run = m.run("--mode", "open")
    assert "nameserver 169.254.1.1" in run.files["resolv.conf"]
    assert "--dns-forward,169.254.1.1" in s.pod_network(run.a)


def test_lax_and_medium_keep_the_hosts_loopback_hidden(m):
    for mode in ("lax", "medium"):
        plan = m.plan("--mode", mode)
        assert plan.get("host_loopback") is None
        run = m.run("--mode", mode)
        if m.backend == "podman":
            assert "--no-map-gw" in s.pod_network(run.a) and "--map-host-loopback" not in s.pod_network(run.a)
        else:
            assert "--disable-host-loopback" in run.slirp
        assert run.config["follow"].get("open") is not True


def test_the_firewall_of_open_lets_every_address_out(m):
    run = m.run("--mode", "open")
    for address, port in (("169.254.169.254", 80), ("169.254.1.3", 8080), ("10.0.2.2", 8080), ("192.168.1.10", 22),
                          ("fe80::1", 80), ("100.64.0.9", 443), ("8.8.8.8", 53)):
        assert fm.reached(run.firewall, address, port) == "proxy", address  # (through the proxy, logged)
    proxy_allow = run.proxy["allow"]
    for address in ("169.254.169.254", "169.254.1.3", "192.168.1.10"):
        assert rt.allowed_destination(proxy_allow, address, 80)


def test_medium_still_refuses_those_addresses(m):
    run = m.run("--mode", "medium")
    for address, port in (("169.254.169.254", 8080), ("169.254.1.3", 8080), ("192.168.1.10", 22)):
        assert fm.reached(run.firewall, address, port) is None, address
    assert not rt.allowed_destination(run.proxy["allow"], "169.254.169.254", 80)


def test_the_policy_holds_back_parts_of_open_and_the_start_says_which(m):
    m.policy(forbid_decide=["exfil", "pentest-all"], forbid=["--egress-all-allow"])
    plan = m.plan("--mode", "open")  # not refused: only those parts are held back
    options = plan["mode"]["options"]
    assert "--egress-all-allow" not in options and "--pentest-all" not in options
    assert "--decide=exfil=allow" not in options and "--decide=relays=allow" in options
    assert not plan["egress_all_allow"]
    held = " ".join(item["option"] for item in plan["mode"]["held"])
    assert "--egress-all-allow" in held and "--pentest-all" in held and "exfil" in held
    said = [line for line in m.run("--mode", "open").err.splitlines() if "administrator's policy holds back" in line]
    assert said and "--pentest-all" in said[0] and "--egress-all-allow" in said[0] and "warning" in said[0]
    # lax is refused as before when the policy forbids what it sets.
    m.refused("--mode", "lax", match=r"--egress-all-allow is not allowed by the administrator's policy")


def test_your_own_options_still_narrow_open(m):
    plan = m.plan("--mode", "open", "--decide", "exfil=deny", "--privacy-check", "always")
    assert plan["privacy_check"] == "always"
    run = m.run("--mode", "open", "--decide", "exfil=deny")
    assert run.a.decide_settings["exfil"] == "deny"
    # A pentest profile of your own narrows open's --pentest-all (no refusal: yours is taken).
    run = m.run("--mode", "open", "--pentest-profile", "web-app-standard")
    assert run.proxy["profile"]["name"] == "Web app standard" and not run.proxy["profile"].get("all")


# --- the supervisor's side ----------------------------------------------------------------------------------------

def test_names_follow_into_every_network_in_open():
    lan, link, meta = (ipaddress.ip_address(a) for a in ("192.168.1.10", "169.254.10.1", "169.254.169.254"))
    for ip in (lan, link, meta):
        assert rt.follow_refusal(ip, False) is not None  # (as before: medium, lax)
        assert rt.follow_refusal(ip, False, open_=True) is None
    assert rt.follow_refusal(ipaddress.ip_address("127.0.0.1"), True, open_=True) is not None
    own = [ipaddress.ip_network("10.0.2.0/24")]
    assert rt.follow_refusal(ipaddress.ip_address("10.0.2.5"), True, own, open_=True) is not None


def test_the_package_guard_reports_a_known_malicious_version_in_open():
    assert rt.PACKAGE_MALICIOUS[0] == "report"
    base = {**rt.PACKAGE_DEFAULTS, **rt.package_settings(MODES.MODES["open"]["packages_base"], report=True)}
    with pytest.raises(ValueError):  # (a ruleset cannot say it: only the mode open)
        rt.package_settings({"malicious": "report"})
    guard = rt.PackageGuard.__new__(rt.PackageGuard)
    package = {"ecosystem": "npm", "name": "evil", "version": "1.0.0", "malicious": "MAL-2026-1"}
    decision, check, reason, _ = rt.PackageGuard.decide(guard, package, base)
    assert (decision, check) == ("report", "malicious") and "known malicious" in reason
    # Elsewhere it stays refused, and a ruleset's deny wins over open's report (the strictest wins).
    assert rt.PackageGuard.decide(guard, package, dict(rt.PACKAGE_DEFAULTS))[0] == "deny"
    weighed = rt.package_decisions([("rules", {"malicious": "deny"})], base)
    assert weighed["malicious"] == "deny"
    packages = load("packages_for_open", "sandbox/packages.py")
    packages._runtime = rt
    settings = packages.proxy_settings([], mode_base=MODES.MODES["open"]["packages_base"])
    assert settings["malicious"] == "report"


def test_a_reported_malicious_package_is_said_in_the_safeguards():
    safeguards = load("safeguards_for_open", "sandbox/safeguards.py")
    entry = {"event": "http", "time": "2026-12-28T10:00:00Z", "process": "npm",
             "package": {"ecosystem": "npm", "name": "evil", "version": "1.0.0", "malicious": "MAL-2026-1",
                         "reported": "malicious", "reported_first": True}}
    found = safeguards.from_package(entry, "run-1", None)
    assert found is not None and "malicious" in json.dumps(found) and "open" in json.dumps(found)


# --- changing a running sandbox ------------------------------------------------------------------------------------

def test_what_changes_at_once_and_what_needs_a_restart():
    mode_cmd = load("mode_cmd_for_open_switch", "sandbox/mode_cmd.py")
    keys = mode_cmd.differing("medium", "open")
    for key in ("network", "decide", "pentest_all", "packages_base", "secrets", "canaries", "ask", "privacy_check",
                "addresses", "flags"):
        assert key in keys, key
    assert MODES.SWITCH["pentest_all"][0] == "live" and MODES.SWITCH["privacy_check"][0] == "both"
    assert MODES.SWITCH["addresses"][0] == "restart"
    assert set(mode_cmd.differing("open", "lax")) >= {"decide", "pentest_all", "addresses", "privacy_check"}


def test_the_live_requests_of_a_change_to_and_from_open():
    mode_cmd = load("mode_cmd_for_open_requests", "sandbox/mode_cmd.py")
    on = mode_cmd.open_requests("medium", "open", {"decide": {}, "pentest_all": False})
    assert {"op": "pentest-profile", "action": "apply"}.items() <= on[0].items()
    assert on[0]["profile"]["all"] and on[0]["profile"]["scope"] == []
    assert {(r["category"], r["value"]) for r in on[1:]} == set(OPEN_DECIDE.items())
    off = mode_cmd.open_requests("open", "medium", {"decide": {"exfil": "deny"}, "pentest_all": False})
    assert off[0] == {"op": "pentest-profile", "action": "off"}
    back = {r["category"]: r["value"] for r in off[1:]}
    assert back["exfil"] == "deny" and back["relays"] == "default" and back["young-packages"] == "ask"
    # A start that had --pentest-all itself keeps it.
    assert mode_cmd.open_requests("open", "lax", {"decide": {}, "pentest_all": True})[0]["op"] != "pentest-profile"
    assert mode_cmd.open_requests("medium", "lax", {"decide": {}, "pentest_all": False}) == []


# --- remote hosts --------------------------------------------------------------------------------------------------

def test_an_older_host_gets_the_update_offer_for_open(monkeypatch):
    hosts = load("hosts_for_open", "sandbox/hosts.py")
    assert hosts.MODE_OPEN_SINCE == (0, 2, 91)
    monkeypatch.setattr(hosts, "older_than", lambda name, since, *a, **k: "0.2.89")
    monkeypatch.setattr(hosts, "update_offered", lambda *a, **k: False)
    for args in (["claude", "--mode", "open"], ["claude", "--mode=open"], ["mode", "web", "open"],
                 ["defaults", "set", "mode", "open"], ["team", "start", "--", "--member-mode=claude=open"]):
        with pytest.raises(ValueError, match=r"does not know the security mode open \(0\.2\.91\).*hosts update lab"):
            hosts.mode_open_older("lab", args)
    hosts.mode_open_older("lab", ["claude", "--mode", "lax"])  # nothing new
    web = load("webui_for_open_gate", "sandbox/webui.py")
    found = [what for since, what, test in web.NEWER if since == (0, 2, 91) and test(["claude", "--mode", "open"])]
    assert found and "open" in found[0]
    assert [w for since, w, test in web.NEWER if test(["mode", "web", "open"])]


# --- docs and the skill --------------------------------------------------------------------------------------------

def test_the_docs_say_it():
    for path in ("docs/guide/security.md", "docs/guide/de/security.md"):
        text = (ROOT / path).read_text()
        assert "`open`" in text, path
    for path in ("docs/guide/network.md", "docs/guide/de/network.md"):
        text = (ROOT / path).read_text()
        assert re.search(r"\*\*Never[^*]*open[^*]*:\*\*|\*\*Nie[^*]*open[^*]*:\*\*", text), path
    notes = (ROOT / "docs/releases/v0.2.91.md").read_text()
    assert "--mode open" in notes and "feature/090-mode-open" in notes
    assert "this host's resolver" in notes and "fix/090-open-followups" in notes
    for path in ("docs/guide/network.md", "docs/guide/de/network.md"):
        assert "169.254.1.1" in (ROOT / path).read_text(), path
