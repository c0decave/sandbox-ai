"""sandbox-ai mode: the security mode of a running sandbox changed while it runs - what the supervisor takes (its
network narrowed in the firewall's mode chain and the proxy's allow-list, the mode's ruleset, the guards' settings,
the scope of answers, what `net allow` may open), what it refuses (below a floor, more than the start had), what the
proxy does with it (settings read anew, open connections ended), the launcher's side (the firewall's chain, the plan,
the canary decisions) and the table of what is live and what needs a restart. The command line against a real
control socket: tests/test_mode_cmd.py."""
import importlib.util
import json
import os
import sys
from pathlib import Path
import shutil
import socket
import tempfile
import threading
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nft_sim import elements  # noqa: E402
from runtime_source import runtime_source  # noqa: E402
from launcher_source import launcher_source  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_net_mode_live", ROOT / "sandbox/net.py")
net = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(net)
L = net.launcher()
rt, modes = L.RUNTIME, L.MODES

# A start of Claude in medium with --allow-host example.org, --allow 203.0.113.0/24 and --allow-tcp 10.0.0.5:5432.
START = {"all": False, "nets": ["203.0.113.0/24"], "https": ["192.0.2.10/32", "198.51.100.7/32"],
         "tcp": [["10.0.0.5", 5432]], "dns": [], "loopback": [8080],
         "passes": ["ct status dnat ip daddr 127.0.0.1 tcp dport 3128"], "log": True}
PROVIDER = {"all": False, "nets": [], "https": ["192.0.2.10/32"], "tcp": [], "dns": [], "loopback": []}
HIGH = {"name": "high", "origin": "sandbox-ai mode", "refuses": ["--allow", "--allow-host", "--allow-tcp", "--dns"],
        "approval_scope": "run"}
MEDIUM = {"name": "medium", "origin": "default", "refuses": [], "approval_scope": "always"}


def proxy_allow(base):
    return {"all": base["all"], "nets": base["nets"], "https": base["https"], "tcp": base["tcp"],
            "loopback": base["loopback"]}


@pytest.fixture
def network(tmp_path):
    applied = []
    found = rt.RuntimeNetwork(proxy_allow(START), tmp_path / "allow.json", applied.append)
    found.start_base = rt.mode_base(START)
    found.applied = applied
    return found


def allow_now(tmp_path):
    return json.loads((tmp_path / "allow.json").read_text())


# --- the table --------------------------------------------------------------------------------------------------------

def test_the_supervisor_knows_the_modes_by_the_launchers_names():
    assert rt.MODE_NAMES == modes.NAMES


def test_every_part_of_a_mode_says_how_it_changes_for_a_running_sandbox():
    keys = {key for mode in modes.MODES.values() for key in mode}
    assert keys <= set(modes.SWITCH), sorted(keys - set(modes.SWITCH))
    assert {how for how, _ in modes.SWITCH.values()} == {"live", "restart", "both", None}
    # what the brief names as live, and as a restart
    for key in ("network", "rules", "approval_scope", "packages", "secrets", "refuses"):
        assert modes.SWITCH[key][0] == "live", key
    for key in ("ask", "limits", "other_workspaces_ro", "flags", "telemetry"):
        assert modes.SWITCH[key][0] == "restart", key
    assert modes.SWITCH["taint"][0] == modes.SWITCH["canaries"][0] == modes.SWITCH["privacy_check"][0] == "both"
    doc = modes.__doc__
    for word in ("live", "restart", "firewall", "approval scope", "package guard", "secret guard", "limits"):
        assert word in doc, word


# --- the base: never more than the start had --------------------------------------------------------------------------

def test_a_base_inside_the_starts_is_taken_in_one_form():
    start = rt.mode_base(START)
    assert rt.mode_base_within(PROVIDER, start)["https"] == ["192.0.2.10/32"]
    inside = rt.mode_base_within({"nets": ["203.0.113.128/25"], "https": ["203.0.113.9/32"], "tcp": [["10.0.0.5", 5432]],
                                  "loopback": [8080]}, start)
    assert inside["nets"] == ["203.0.113.128/25"] and inside["https"] == ["203.0.113.9/32"]
    assert inside["passes"] == start["passes"] and inside["log"] is True  # the start's, never the request's


@pytest.mark.parametrize("more", [
    {"all": True}, {"nets": ["0.0.0.0/0"]}, {"nets": ["203.0.112.0/23"]}, {"https": ["198.51.100.8/32"]},
    {"tcp": [["10.0.0.5", 22]]}, {"dns": ["1.1.1.1"]}, {"loopback": [9090]}])
def test_a_base_with_more_than_the_start_is_refused(more):
    with pytest.raises(ValueError, match="did not"):
        rt.mode_base_within({**PROVIDER, **more}, rt.mode_base(START))


def test_a_start_with_every_destination_can_be_narrowed_to_anything_but_host_ports():
    start = rt.mode_base({"all": True, "loopback": [8080], "passes": []})
    assert rt.mode_base_within(PROVIDER, start)["https"] == ["192.0.2.10/32"]
    assert rt.mode_base_within({"all": True}, start)["all"] is True
    with pytest.raises(ValueError, match="host port"):
        rt.mode_base_within({"loopback": [9090]}, start)


@pytest.mark.parametrize("bad", [
    None, {"nets": "x"}, {"tcp": [["10.0.0.5", 0]]}, {"tcp": [["nope", 5]]}, {"loopback": ["80"]},
    {"passes": ["accept; flush ruleset"]}, {"https": ["not-an-address"]}])
def test_what_is_no_base_is_refused(bad):
    with pytest.raises(ValueError):
        rt.mode_base(bad)


# --- the firewall's mode chain ----------------------------------------------------------------------------------------

def test_no_change_is_an_empty_chain():
    start = rt.mode_base(START)
    script = rt.mode_rules(None, {"nets": set(), "https": set(), "tcp": set(), "dns": set()}, start)
    # the chain flushed and its sets emptied (0.2.83: the lists are in sets), nothing added
    assert script == "flush chain inet agent_sandbox mode\n" + "".join(
        f"flush set inet agent_sandbox {name}\n" for name in rt.allow_elements("mode"))


def test_a_narrowed_base_is_an_allow_list_that_drops_the_rest():
    start = rt.mode_base(START)
    state = {"nets": set(), "https": {"203.0.113.77/32"}, "tcp": {("192.0.2.99", 22)}, "dns": {"9.9.9.9"}}
    script = rt.mode_rules(rt.mode_base_within(PROVIDER, start), state, start)
    lines = script.splitlines()
    chain = "add rule inet agent_sandbox mode "
    assert lines[0] == "flush chain inet agent_sandbox mode"
    # the redirect to the proxy passes only for what the new mode leaves reachable, by the destination the agent meant
    # (the SYN gate: a connection to anything else never completes its handshake with the proxy), not for every one
    redirect = chain + "ct status dnat ip daddr 127.0.0.1 tcp dport 3128 "
    assert redirect + "return" not in lines
    assert [line for line in lines if line.startswith(redirect)] == \
        [redirect + match + " return" for match in rt.gate_matches([("mode", True)], False, [], 4)]
    # ... and what those sets hold: what the new mode leaves of the start and what was allowed during the run
    assert elements(script, "mode_https4") == ["192.0.2.10", "203.0.113.77"]
    assert elements(script, "mode_tcp4") == ["192.0.2.99 . 6 . 22"]
    assert elements(script, "mode_stub4") == ["9.9.9.9"]
    assert not elements(script, "mode_nets4") and not elements(script, "mode_dns4")
    assert chain + "ip daddr @mode_https4 tcp dport 443 return" in lines
    assert chain + "meta nfproto ipv4 ip daddr . meta l4proto . th dport @mode_tcp4 return" in lines
    assert chain + f"meta mark {rt.DNS_STUB_MARK:#x} ip daddr @mode_stub4 udp dport 53 return" in lines
    assert lines[lines.index(chain + "drop") - 1].endswith("@denied6 { ip6 daddr . meta l4proto . th dport }")
    assert "@denied4" in lines[lines.index(chain + "drop") - 2]
    text = "\n".join(lines)
    assert "198.51.100.7" not in text and "203.0.113.0/24" not in text and "10.0.0.5" not in text  # taken away
    assert " accept" not in text  # it only passes on to the output chain, or drops


def test_the_launchers_firewall_has_the_mode_chain_before_established_flows():
    text = L.firewall_rules(["203.0.113.0/24"], ["192.0.2.10"], proxy={"port": 3128, "loopback": []},
                            vpn_mark="meta mark 0x77")
    lines = [line.strip() for line in text.splitlines()]
    assert "chain mode {" in lines
    output = lines[lines.index("chain output { type filter hook output priority 0; policy drop;"):]
    assert output.index("jump cut") < output.index('oifname "lo" accept') < output.index("jump mode") < \
        output.index("ct state established meta l4proto tcp accept") < output.index("jump runtime")
    passes = L.firewall_passes({"port": 3128}, "meta mark 0x77", None)
    # (neighbour discovery, the proxy's port and the UDP relay's ports - 0.2.84 - on both loopbacks, the VPN's mark)
    assert len(passes) == 6 and all(f"{rule} accept" in output for rule in passes)
    assert "ct status dnat ip daddr 127.0.0.1 udp dport 15100-15227" in passes
    assert all(rt.MODE_PASS.fullmatch(rule) for rule in passes)
    # everything the output chain accepts before the run's own allowances is a pass (or comes before the mode chain)
    between = output[output.index("ct state related meta l4proto { 1, 58 } accept") + 1:output.index("jump runtime")]
    assert between == [f"{rule} accept" for rule in passes]


# --- the supervisor's network -----------------------------------------------------------------------------------------

def test_a_stricter_base_narrows_the_proxys_list_and_fills_the_chain(network, tmp_path):
    network.change({"op": "allow", "https": ["203.0.113.77/32"]})
    shown = network.set_base(PROVIDER)
    allow = allow_now(tmp_path)
    assert allow["https"] == ["192.0.2.10/32", "203.0.113.77/32"] and allow["nets"] == [] and allow["tcp"] == []
    assert allow["loopback"] == [] and allow["mode_serial"] == 1
    assert shown["https"] == ["203.0.113.77/32"]  # what was allowed during the run stays (not reset)
    assert not rt.allowed_destination(allow, "198.51.100.7", 443) and rt.allowed_destination(allow, "192.0.2.10", 443)
    assert "add rule inet agent_sandbox mode drop" in network.applied[-1]
    # a later change keeps the chain: what it allows passes there too
    network.change({"op": "allow", "tcp": [["192.0.2.99", 22]]})
    assert "add rule inet agent_sandbox mode meta nfproto ipv4 ip daddr . meta l4proto . th dport @mode_tcp4 return" in network.applied[-1]
    assert "add element inet agent_sandbox mode_tcp4 { 192.0.2.99 . 6 . 22 }" in network.applied[-1]


def test_reset_takes_back_what_was_allowed_during_the_run(network, tmp_path):
    network.change({"op": "allow", "https": ["203.0.113.77/32"], "tcp": [["192.0.2.99", 22]], "dns": ["9.9.9.9"]})
    shown = network.set_base(PROVIDER, reset=True)
    assert shown["https"] == shown["tcp"] == shown["dns"] == []
    assert allow_now(tmp_path)["https"] == ["192.0.2.10/32"]


def test_back_to_the_start_gives_back_exactly_what_the_run_had(network, tmp_path):
    network.change({"op": "allow", "nets": []})
    before = dict(allow_now(tmp_path))
    network.set_base(PROVIDER)
    network.set_base(START)  # the start's own base: not narrowed any more
    after = allow_now(tmp_path)
    assert after.pop("mode_serial") == 2 and after == before
    assert network.mode_base is None
    # the chain empty again (its rules flushed, none added), its sets emptied after it
    last = network.applied[-1]
    assert "flush chain inet agent_sandbox mode\n" in last and "add rule inet agent_sandbox mode " not in last
    assert "delete element inet agent_sandbox mode_https4 { 192.0.2.10 }" in last
    assert not any(network.loaded.get(name) for name in rt.allow_elements("mode"))
    network.set_base(PROVIDER)
    network.set_base(None)
    assert network.mode_base is None and allow_now(tmp_path)["https"] == START["https"]


def test_a_base_the_firewall_refuses_changes_nothing(network, tmp_path):
    network.change({"op": "allow", "https": ["203.0.113.77/32"]})
    before = allow_now(tmp_path)

    def refused(script):
        raise OSError("nft said no")
    network.apply_rules = refused
    with pytest.raises(OSError):
        network.set_base(PROVIDER, reset=True)
    assert allow_now(tmp_path) == before and network.mode_base is None and network.mode_serial == 0
    assert network.state["https"] == {"203.0.113.77/32"}


def test_a_run_without_the_mode_chain_says_restart(tmp_path):
    old = rt.RuntimeNetwork({}, None, lambda script: None)
    with pytest.raises(ValueError, match="restart it with --mode"):
        old.set_base(PROVIDER)


# --- the rules and the guards' settings -------------------------------------------------------------------------------

def run_rules(tmp_path, rules=(), no_inspect=()):
    return rt.RunRules({"rules": list(rules), "pinned": {"api.anthropic.com": ["192.0.2.10"]},
                        "providers": ["api.anthropic.com"], "no_inspect": list(no_inspect)}, tmp_path / "rules.json")


def high_ruleset():
    a = L.parse_args(["claude"])
    return modes.ruleset(L, a, "high"), modes.ruleset(L, a, "paranoid")


def test_the_modes_ruleset_and_settings_reach_the_proxys_file(tmp_path):
    rules = run_rules(tmp_path)
    high, paranoid = high_ruleset()
    source, settings = rules.mode_checked("high", high, {
        "packages": {"malicious": "deny", "min_age": "ask", "new_names": "ask", "min_age_days": 14,
                     "by": {"new_names": "mode high"}, "allow": ["left-pad"]},
        "secrets": {"on_send": "block", "on_shape": "ask", "values": ["never"]}, "canary_block": True})
    assert source["name"] == "mode high" and [rule["id"] for rule in source["http"]] == ["mode-provider", "mode-writes"]
    assert settings == {"packages": {"malicious": "deny", "min_age": "ask", "new_names": "ask", "min_age_days": 14,
                                     "by": {"new_names": "mode high"}},
                        "secrets": {"on_send": "block", "on_shape": "ask"}, "canary_block": True}
    rules.set_mode(source, settings)
    written = json.loads((tmp_path / "rules.json").read_text())
    assert [s["name"] for s in written["rulesets"]] == ["mode high"] and written["settings"] == settings
    assert rules.shown()["rules"][0]["kept"] is True
    # paranoid in its place, then no ruleset at all (medium)
    rules.set_mode(*rules.mode_checked("paranoid", paranoid, {}))
    written = json.loads((tmp_path / "rules.json").read_text())
    assert [s["name"] for s in written["rulesets"]] == ["mode paranoid"]
    assert written["rulesets"][0]["defaults"] == {"http": "deny"} and written["settings"] == {}
    rules.set_mode(*rules.mode_checked("medium", None, {}))
    assert json.loads((tmp_path / "rules.json").read_text())["rulesets"] == []


def test_a_reload_keeps_the_mode_that_holds_now(tmp_path):
    started = {"name": "mode high", "version": 1, "defaults": {"http": "allow"}, "http": [], "untrusted": []}
    rules = run_rules(tmp_path, [started])
    _, paranoid = high_ruleset()
    rules.set_mode(*rules.mode_checked("paranoid", paranoid, {"canary_block": True}))
    rules.reload([{"name": "rules.json", "version": 1, "http": [
        {"id": "no-example", "host": "example.org", "decision": "deny"}]}])
    written = json.loads((tmp_path / "rules.json").read_text())
    assert [s["name"] for s in written["rulesets"]] == ["mode paranoid", "rules.json"]
    assert written["settings"] == {"canary_block": True}
    # and a later change of the mode keeps the human's reloaded rules
    rules.set_mode(*rules.mode_checked("medium", None, {}))
    assert [s["name"] for s in json.loads((tmp_path / "rules.json").read_text())["rulesets"]] == ["rules.json"]


def test_a_ruleset_that_is_none_or_cannot_hold_is_refused_before_anything_changes(tmp_path):
    rules = run_rules(tmp_path, no_inspect=["internal.example"])
    high, paranoid = high_ruleset()
    with pytest.raises(ValueError, match="--no-inspect internal.example"):
        rules.mode_checked("paranoid", paranoid, {})
    with pytest.raises(ValueError):
        rules.mode_checked("high", {"version": 1, "http": [{"id": "x", "host": "*", "decision": "perhaps"}]}, {})
    with pytest.raises(ValueError):
        rules.mode_checked("high", high, {"packages": {"new_names": "perhaps"}})
    with pytest.raises(ValueError):
        rules.mode_checked("high", high, {"secrets": {"on_send": "perhaps"}})
    assert not (tmp_path / "rules.json").exists()


def proxy_server(tmp_path, config, **more):
    fd = os.open(tmp_path / "connections.jsonl", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    return rt.ProxyServer(config, fd, run_dir=tmp_path, **more)


def test_the_proxy_takes_the_guards_settings_from_the_rules_file(tmp_path):
    server = proxy_server(tmp_path, {"allow": {}, "rules": [], "rules_file": str(tmp_path / "rules.json"),
                                     "packages": {"new_names": "report", "min_age_days": 0},
                                     "secrets": {"on_send": "report", "on_shape": "report", "values": [], "forms": []},
                                     "canary": {"forms": [], "names": [], "block": False, "model_hosts": []}})
    assert server.packages.settings["new_names"] == "report" and rt.canary_matchers(server)[2] is False
    rules = run_rules(tmp_path)
    high, _ = high_ruleset()
    rules.set_mode(*rules.mode_checked("high", high, {
        "packages": {"new_names": "ask", "min_age_days": 14, "by": {"new_names": "mode high"}},
        "secrets": {"on_send": "block", "on_shape": "ask"}, "canary_block": True}))
    server.rules_checked = 0.0
    server.rules  # noqa: B018 - read anew
    assert server.packages.settings["new_names"] == "ask" and server.packages.settings["min_age_days"] == 14
    assert server.packages.by == {"new_names": "mode high"}
    assert server.secret_guard.settings["on_send"] == "block" and server.secret_guard.settings["on_shape"] == "ask"
    assert rt.canary_matchers(server)[2] is True
    # back: a laxer mode's settings are taken as well
    rules.set_mode(*rules.mode_checked("medium", None, {
        "packages": {"new_names": "report", "min_age_days": 14}, "secrets": {"on_send": "report", "on_shape": "report"},
        "canary_block": False}))
    server.rules_checked = 0.0
    time.sleep(0.01)
    server.rules  # noqa: B018
    assert server.packages.settings["new_names"] == "report" and server.secret_guard.settings["on_send"] == "report"
    assert rt.canary_matchers(server)[2] is False


def test_settings_that_are_none_leave_the_guards_as_they_were(tmp_path):
    server = proxy_server(tmp_path, {"allow": {}, "packages": {"new_names": "ask"}})
    server.mode_settings({"packages": {"new_names": "perhaps"}, "secrets": {"on_send": "block"}, "canary_block": True})
    assert server.packages.settings["new_names"] == "ask" and server.secret_guard is None
    assert "canary" not in server.config  # a guard the run started without stays off
    server.mode_settings("nonsense")


# --- open connections end ---------------------------------------------------------------------------------------------

def tcp_echo():
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()

    def serve(connection):
        with connection:
            while True:
                data = connection.recv(4096)
                if not data:
                    return
                connection.sendall(b"echo:" + data)

    def accept():
        while True:
            try:
                connection, _ = server.accept()
            except OSError:
                return
            threading.Thread(target=serve, args=(connection,), daemon=True).start()
    threading.Thread(target=accept, daemon=True).start()
    return server


def talk(sock, line):
    sock.sendall(line)
    sock.settimeout(5)
    return sock.recv(4096)


def ended(sock, wait=5.0):
    sock.settimeout(wait)
    try:
        return sock.recv(4096) == b""
    except (ConnectionResetError, BrokenPipeError):
        return True
    except socket.timeout:
        return False


def test_the_proxy_ends_open_connections_the_new_mode_does_not_allow(tmp_path, network):
    """A connection into the network the start opened (--allow), open under medium: the change to high ends it
    within a look or two and a new one is refused; back in medium a new one passes again."""
    echo = tcp_echo()
    target = echo.getsockname()
    server = proxy_server(tmp_path, {"allow": proxy_allow(START), "allow_file": str(tmp_path / "allow.json")},
                          destination=lambda sock: ("203.0.113.9", 5000),
                          connect=lambda address, timeout=None: socket.create_connection(target, timeout))
    network.change({"op": "allow", "nets": []})  # the supervisor writes the allow-list
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    server.serve([listener])
    port = listener.getsockname()[1]
    try:
        gone = socket.create_connection(("127.0.0.1", port), timeout=5)
        assert talk(gone, b"one\n") == b"echo:one\n"
        network.set_base(PROVIDER)
        assert ended(gone, wait=max(10.0, rt.CUT_POLL * 20))
        deadline, record = time.monotonic() + 10, None
        while record is None and time.monotonic() < deadline:  # (logged once the proxy let go of it)
            log = [json.loads(line) for line in (tmp_path / "connections.jsonl").read_text().splitlines()]
            record = next((r for r in log if r.get("event") == "mode"), None)
            time.sleep(0.05)
        assert record["destination"] == "203.0.113.9:5000" and "security mode was changed" in record["reason"]
        try:
            late = socket.create_connection(("127.0.0.1", port), timeout=5)
        except ConnectionResetError:
            late = socket.socket()
        else:
            assert ended(late)
        network.set_base(START)  # back: the start's own again
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            again = socket.create_connection(("127.0.0.1", port), timeout=5)
            try:
                if talk(again, b"two\n") == b"echo:two\n":
                    break
            except (OSError, socket.timeout):
                pass
            time.sleep(0.1)
        else:
            raise AssertionError("the destination did not come back")
        for sock in (gone, late, again):
            sock.close()
    finally:
        server.close([listener])  # (its accept loops end before the listener is closed)
        listener.close()
        echo.close()


# --- the control op ---------------------------------------------------------------------------------------------------

class Broker:
    """What RunMode needs of the ApprovalBroker."""
    max_scope, capped_by, forgotten = "always", ("policy", None), 0

    def forget_allowed(self):
        self.forgotten += 1
        return 0


def run_mode(tmp_path, network, record=None, policy=None, broker=None):
    rules = run_rules(tmp_path)
    control = tmp_path / "control"
    control.mkdir(exist_ok=True)
    return rt.RunMode(dict(record or MEDIUM), network, broker, rules, policy or {}, "always", control)


def request(mode=HIGH, **more):
    high, _ = high_ruleset()
    return {"op": "mode", "mode": mode, "ruleset": high if mode["name"] == "high" else None, "base": PROVIDER,
            "reset": True, "settings": {"canary_block": True}, **more}


def test_a_stricter_mode_is_taken_whole(tmp_path, network):
    broker = Broker()
    mode = run_mode(tmp_path, network, broker=broker)
    network.change({"op": "allow", "https": ["203.0.113.77/32"]})
    answer = mode.switch(request())
    assert answer["was"] == "medium" and answer["mode"]["name"] == "high" and answer["started"] == "medium"
    assert answer["reset"] is True and answer["network"]["https"] == [] and answer["narrowed"] is True
    assert mode.record["refuses"] == HIGH["refuses"]  # the dict the control server holds every request to
    assert broker.max_scope == "run" and broker.capped_by == ("mode", "high") and broker.forgotten == 1
    assert allow_now(tmp_path)["https"] == ["192.0.2.10/32"]
    assert json.loads((tmp_path / "rules.json").read_text())["rulesets"][0]["name"] == "mode high"
    # the approvals history has it, answered already
    files = sorted((tmp_path / "control" / "approvals").iterdir())
    assert [path.suffix for path in files] == [".done", ".json"]
    question = json.loads(files[1].read_text())
    assert net.APPROVAL_ID.fullmatch(question["id"]) and question["kind"] == "mode"
    assert (question["was"], question["mode"]) == ("medium", "high")
    # without "mode": what holds now
    assert mode.switch({"op": "mode"})["mode"]["name"] == "high"


def test_a_reset_to_a_stricter_mode_takes_back_the_runs_own_allows_of_a_kind(tmp_path, network):
    """Review 2026-12-02 r1-3: --decide pushes=allow (or set so during the run) survived a switch that took back every
    other allow of the run - every push with warnings still passed without a question. A switch with reset, or to a
    mode that approves at most once, makes those kinds ask again (a deny stays)."""
    proxy_run = tmp_path / "proxy-run"
    proxy_run.mkdir()
    mode = run_mode(tmp_path, network, broker=Broker())
    mode.decisions = rt.RunDecisions({"pushes": "allow", "young-packages": "deny"}, proxy_run, None)
    mode.switch(request(reset=False))  # (high without reset: approves for the run, the allows stay)
    assert mode.decisions.decide["pushes"] == "allow"
    mode.switch(request())
    assert mode.decisions.decide["pushes"] == "ask" and mode.decisions.decide["young-packages"] == "deny"
    assert rt.read_decisions(proxy_run)["pushes"] == "ask"  # (where the proxy reads it: its next push asks)
    assert mode.decisions.forget_allows() == []


def test_a_switch_whose_decisions_cannot_be_written_changes_nothing(tmp_path, network, monkeypatch):
    """Review round 2: the allows were forgotten after the network, the rules and the scope had switched; a write
    that failed (disk full) left a half-switched run - the mode record the old one, the rules the new one, the run's
    --decide allows still allowing. It is taken back first now: a failure changes nothing."""
    proxy_run = tmp_path / "proxy-run"
    proxy_run.mkdir()
    mode = run_mode(tmp_path, network, broker=Broker())
    mode.decisions = rt.RunDecisions({"pushes": "allow"}, proxy_run, None)
    before = (tmp_path / "rules.json").exists()

    def full(*args, **kwargs):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(rt, "write_decisions", full)
    with pytest.raises(OSError):
        mode.switch(request())
    assert mode.record["name"] == "medium" and mode.network.mode_base is None
    assert (tmp_path / "rules.json").exists() == before


def test_the_administrators_minimum_and_the_starts_floor_hold_here_too(tmp_path, network, monkeypatch):
    events = []
    monkeypatch.setattr(rt, "safeguard_event", lambda kind, what, why, **fields: events.append((kind, what, why)))
    mode = run_mode(tmp_path, network, record=HIGH, policy={"min_mode": "high"})
    with pytest.raises(ValueError, match="requires at least the security mode high"):
        mode.switch(request(MEDIUM))
    assert events[0][0] == "policy" and mode.record["name"] == "high" and network.mode_serial == 0
    floored = run_mode(tmp_path, network, record={**HIGH, "floor": {"mode": "high", "by": "the preset's mode high"}})
    with pytest.raises(ValueError, match="the preset's mode high"):
        floored.switch(request(MEDIUM))
    assert events[1][0] == "mode"
    paranoid = {**HIGH, "name": "paranoid", "approval_scope": "once"}
    assert floored.switch(request(paranoid, ruleset=high_ruleset()[1]))["mode"]["name"] == "paranoid"  # stricter
    assert floored.record["floor"]["mode"] == "high"
    assert floored.switch(request(HIGH))["mode"]["name"] == "high"  # back down to the floor, not below it


@pytest.mark.parametrize("bad", [
    {"mode": "high"}, {"mode": {"name": "strict"}}, {"mode": {**HIGH, "refuses": ["rm -rf"]}},
    {"mode": {**HIGH, "approval_scope": "forever"}}, {"base": {"all": True}}, {"base": {"https": ["198.51.100.8/32"]}},
    {"ruleset": "none"}])
def test_a_request_that_is_wrong_changes_nothing(tmp_path, network, bad):
    mode = run_mode(tmp_path, network)
    with pytest.raises(ValueError):
        mode.switch({**request(), **bad})
    assert mode.record["name"] == "medium" and network.mode_serial == 0 and not (tmp_path / "rules.json").exists()


@pytest.mark.parametrize("hollow", [
    {"mode": {"name": "high"}}, {"mode": {**HIGH, "approval_scope": "always"}}, {"ruleset": None}, {"base": None},
    {"mode": {**HIGH, "name": "paranoid", "refuses": []}}])
def test_a_strict_mode_in_name_only_is_refused(tmp_path, network, hollow):
    """A request written by hand: high or paranoid without what it refuses, its scope, its ruleset or its base."""
    mode = run_mode(tmp_path, network)
    with pytest.raises(ValueError, match="comes with what it refuses"):
        mode.switch({**request(), **hollow})
    assert mode.record["name"] == "medium" and network.mode_serial == 0
    assert rt.MODE_STRICT == modes.STRICT


def test_a_run_without_the_proxy_changes_with_a_restart_only(tmp_path):
    network = rt.RuntimeNetwork({}, None, lambda script: None)
    mode = rt.RunMode(dict(MEDIUM), network, None, rt.RunRules({}, None), {}, "always", tmp_path)
    assert mode.shown()["live"] is False
    with pytest.raises(ValueError, match="restart it with --mode"):
        mode.switch(request())


def test_paranoid_forgets_what_was_allowed_for_the_run(tmp_path):
    broker = rt.ApprovalBroker(tmp_path / "approvals", rt.RuntimeNetwork({}, None, lambda script: None))
    broker.decided = {("connect", "a"): {"decision": "allow", "scope": "run"},
                      ("connect", "b"): {"decision": "deny", "scope": "run"}}
    broker.granted = {("connect", "c", 1): {"decision": "allow", "scope": "once"}}
    assert broker.forget_allowed() == 2
    assert list(broker.decided) == [("connect", "b")] and broker.granted == {}


def test_the_control_socket_takes_the_mode_and_holds_later_requests_to_it(tmp_path, network):
    directory = Path(tempfile.mkdtemp(prefix="mode-", dir="/tmp"))
    try:
        record = dict(MEDIUM)
        mode = rt.RunMode(record, network, None, run_rules(tmp_path), {}, "always", directory)
        stop = threading.Event()
        thread = threading.Thread(target=rt.control_server, args=(directory / "control.sock", network, stop),
                                  kwargs={"mode": record, "run_mode": mode}, daemon=True)
        thread.start()
        deadline = time.monotonic() + 5
        while not (directory / "control.sock").exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert net.ask(directory, {"op": "allow", "https": ["203.0.113.77/32"]})["https"] == ["203.0.113.77/32"]
        answer = net.ask(directory, request())
        assert answer["mode"]["name"] == "high" and answer["was"] == "medium"
        with pytest.raises(ValueError, match="widens the security mode high"):
            net.ask(directory, {"op": "allow", "https": ["203.0.113.78/32"]})
        assert net.ask(directory, {"op": "mode"})["mode"]["name"] == "high"
        back = net.ask(directory, {"op": "mode", "mode": MEDIUM, "ruleset": None, "base": START, "settings": {}})
        assert back["narrowed"] is False and back["was"] == "high"
        assert net.ask(directory, {"op": "allow", "https": ["203.0.113.78/32"]})["https"] == ["203.0.113.78/32"]
        stop.set()
        thread.join(5)
    finally:
        shutil.rmtree(directory, ignore_errors=True)


def test_a_supervisor_without_a_mode_to_change_says_restart(tmp_path, network):
    directory = Path(tempfile.mkdtemp(prefix="mode-", dir="/tmp"))
    try:
        stop = threading.Event()
        thread = threading.Thread(target=rt.control_server, args=(directory / "control.sock", network, stop),
                                  daemon=True)
        thread.start()
        deadline = time.monotonic() + 5
        while not (directory / "control.sock").exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        with pytest.raises(ValueError, match="restart it with --mode"):
            net.ask(directory, request())
        stop.set()
        thread.join(5)
    finally:
        shutil.rmtree(directory, ignore_errors=True)


# --- the launcher's side ----------------------------------------------------------------------------------------------

def test_the_start_gives_its_supervisor_the_base_and_always_the_mode():
    a = L.parse_args(["claude", "--allow", "203.0.113.0/24", "--allow-tcp", "10.0.0.5:5432", "--allow-host-port",
                      "8080"])
    a.log_dir = None
    base = L.start_mode_base(a, {"api.anthropic.com": ["192.0.2.10"], "example.org": ["198.51.100.7"]}, True)
    assert base["nets"] == ["203.0.113.0/24"] and "192.0.2.10/32" in base["https"] and "198.51.100.7/32" in base["https"]
    assert base["tcp"] == [["10.0.0.5", 5432]] and base["loopback"] == [8080] and base["all"] is False
    assert rt.mode_base(base)["passes"] == base["passes"]  # the supervisor takes it as it is
    assert L.start_mode_base(a, {}, False) is None  # without the connection proxy: a restart only
    source = launcher_source()
    assert '"mode": mode["name"],' in source and '"mode_live": 1' in source


def test_a_start_in_medium_tells_its_supervisor_the_mode_with_the_base(tmp_path, network):
    """config.json has no "mode" for a mode that refuses nothing at run time (a start in medium is as it was before
    modes existed): the supervisor's record is empty, the name comes with the base."""
    mode = rt.RunMode({}, network, None, run_rules(tmp_path), {}, "always", tmp_path, started="medium")
    assert mode.shown()["mode"] == {"name": "medium"} and mode.shown()["started"] == "medium"
    answer = mode.switch(request())
    assert (answer["was"], answer["mode"]["name"], answer["started"]) == ("medium", "high", "medium")


def test_a_start_in_medium_gives_its_supervisor_the_floor_with_the_base(tmp_path, network):
    floor = {"mode": "medium", "by": "--mode-at-least medium"}
    mode = rt.RunMode({}, network, None, run_rules(tmp_path), {}, "always", tmp_path, started="medium", floor=floor)
    assert mode.switch(request())["mode"]["floor"] == floor
    with pytest.raises(ValueError, match="this start has a floor"):
        mode.switch(request({**MEDIUM, "name": "low"}))
    assert mode.record["name"] == "high"
    assert rt.RunMode({}, network, started="medium", floor={"mode": "strict"}).floor is None  # none: none
    source = launcher_source()
    assert '"floor": a.mode_floor_record' in source and 'floor=(cfg.get("mode_base") or {}).get("floor")' in \
        runtime_source()


def test_the_record_keeps_the_floor_of_the_start():
    a = L.parse_args(["claude", "--backend", "podman"])
    a.mode, a.mode_origin = "high", "--mode"
    assert "floor" not in modes.runtime_record(L, a)
    a.mode_floor_record = {"mode": "high", "by": "--mode-at-least high"}
    assert modes.runtime_record(L, a)["floor"] == {"mode": "high", "by": "--mode-at-least high"}


def test_what_refuses_a_change():
    policy = {"min_mode": "medium"}
    assert "below the administrator's minimum, medium" in modes.switch_refusal("low", "high", policy, "/etc/p.json")
    assert modes.switch_refusal("medium", "high", policy, "/etc/p.json") is None
    floor = {"mode": "high", "by": "the preset's mode high"}
    assert "the preset's mode high" in modes.switch_refusal("medium", "high", {}, "/etc/p.json", floor)
    assert modes.switch_refusal("paranoid", "high", {}, "/etc/p.json", floor) is None
    assert modes.switch_refusal("high", "paranoid", {}, "/etc/p.json", floor) is None  # down to the floor
    assert modes.switch_refusal("high", "medium", {}, "/etc/p.json", floor) is None  # stricter, below no floor


def test_the_options_a_stricter_mode_refuses_are_left_out_of_its_plan():
    options = ["--allow-host", "example.org", "--mode", "medium", "--cpus", "2", "--allow-host=other.example",
               "--gui", "--mount", "/tmp/x:/x:rw"]
    kept, dropped = modes.switch_argv(L, "claude", options, "high")
    assert kept == ["--cpus", "2", "--gui"] and {given.split()[0] for given, _ in dropped} == {"--allow-host", "--mount"}
    kept, dropped = modes.switch_argv(L, "claude", options, "paranoid")
    assert kept == ["--cpus", "2"] and "--gui" in {given.split()[0] for given, _ in dropped}
    kept, dropped = modes.switch_argv(L, "claude", options, "low")
    assert dropped == [] and "--mode" not in kept and "--allow-host" in kept


def test_the_canary_watch_takes_the_decisions_a_change_set(tmp_path):
    canary = L.load_canary_module()
    plan = canary.Plan(L.parse_args(["claude"]), tmp_path / "home")
    plan.control_dir = tmp_path
    assert plan.classify({"event": "read"}, {"reads": "alert"}) == "report"
    (tmp_path / canary.MODE_LIVE_FILE).write_text(json.dumps({"canary": {"on_read": "ask", "on_send": "stop"}}))
    assert plan.classify({"event": "read"}, {"reads": "alert"}) == "ask"
    assert plan.classify({"event": "send"}, {}) == "stop" and plan.decisions["by"]["on_read"] == "sandbox-ai mode"
    time.sleep(0.01)
    (tmp_path / canary.MODE_LIVE_FILE).write_text(json.dumps({"canary": {"on_read": "perhaps", "on_send": "stop"}}))
    assert plan.classify({"event": "read"}, {"reads": "alert"}) == "ask"  # what is none leaves them as they were
    assert canary.MODE_LIVE_FILE == "mode-live.json"
