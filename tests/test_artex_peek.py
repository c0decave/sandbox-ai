"""ARTEX is not peeked (the user's decision of 2026-12-24, "Off for ARTEX"): the name before the question
(tests/test_peek_before_asking.py) lets HTTPS and HTTP to any address reach the connection proxy, so a port scan from
inside the sandbox saw 443 and 80 open everywhere. ARTEX scans: its connections (its own user, artex.USER - the
proxy's artex_found) get the real answer again - the SYN held and asked "address only", or passed where an allowance
covers it. The agent keeps the name before the question. Each part's setting changes while the run runs:
`sandbox-ai net peek [RUN] --part agent|artex on|off` (the supervisor's op "peek", the firewall's chain "peek")."""
import importlib.util
import json
from pathlib import Path
import shutil
import socket
import sys
import tempfile
import threading
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nft_sim  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("net_artex_peek", ROOT / "sandbox/net.py")
net = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(net)
s = net.launcher()
rt = s.RUNTIME
PROXY = {"port": 3128, "loopback": []}
NOWHERE = "203.0.113.7"   # nobody allowed it
ALLOWED = "192.0.2.10"    # the start allows it (HTTPS)
ARTEX_UID, AGENT_UID = 1000, 0


def artex_start():
    a = s.parse_args(["claude"])
    a.artex_container = "sandbox-ai-artex-test"
    return a


def syn(table, address, port, uid):
    loopback = "127.0.0.1" if ":" not in address else "::1"
    return table.verdict(nft_sim.Packet(loopback, "tcp", 3128, dnat=True, original=(address, port), uid=uid),
                         detail=True)


def table_of(gate, *more):
    return nft_sim.Ruleset("\n".join([s.firewall_rules([], [], proxy=PROXY, gate=gate), *more]))


def test_the_start_peeks_for_the_agent_and_not_for_artex():
    gate = s.syn_gate(artex_start(), "connections.jsonl")
    assert gate["peek"] == {"agent": True, "artex": False} and gate["artex_uid"] == ARTEX_UID
    table = table_of(gate)
    for port in (443, 80):
        assert syn(table, NOWHERE, port, AGENT_UID) == "accept"   # (the proxy reads its name, then asks)
        assert syn(table, NOWHERE, port, ARTEX_UID) == "drop"     # held: asked "address only", as before peek
        assert syn(table, "2001:db8::7", port, ARTEX_UID) == "drop"
    # What an allowance covers passes for ARTEX too; what the human denied is reset for both.
    allowed = table_of(gate, rt.gate_rules({"https": [f"{ALLOWED}/32"], "nets": [], "tcp": []}, [], []))
    assert syn(allowed, ALLOWED, 443, ARTEX_UID) == "accept"
    denied = table_of(gate, rt.gate_rules({"https": [], "nets": [], "tcp": []}, [], [(NOWHERE, 443)]))
    assert syn(denied, NOWHERE, 443, ARTEX_UID) == "reject" and syn(denied, NOWHERE, 443, AGENT_UID) == "reject"


def test_without_artex_the_agent_alone_is_peeked():
    gate = s.syn_gate(s.parse_args(["claude"]), "connections.jsonl")
    assert gate["peek"] == {"agent": True} and "artex_uid" not in gate
    assert syn(table_of(gate), NOWHERE, 443, ARTEX_UID) == "accept"  # (no ARTEX: uid 1000 is nobody's own)


@pytest.mark.parametrize("parts, agent, artex", [
    ({"agent": True, "artex": False}, "accept", "drop"),
    ({"agent": True, "artex": True}, "accept", "accept"),
    ({"agent": False, "artex": True}, "drop", "accept"),
    ({"agent": False, "artex": False}, "drop", "drop"),
])
def test_each_part_is_switched_while_the_run_runs(tmp_path, parts, agent, artex):
    gate = s.syn_gate(artex_start(), "connections.jsonl")
    applied = []
    network = rt.RuntimeNetwork({"https": [], "nets": [], "tcp": [], "loopback": []}, tmp_path / "allow.json",
                                applied.append)
    network.gated, network.peek, network.artex_uid = True, dict(gate["peek"]), ARTEX_UID
    for part in ("agent", "artex"):
        network.set_peek(part, parts[part])
    assert network.peek == parts
    table = table_of(gate, *applied)
    assert syn(table, NOWHERE, 443, AGENT_UID) == agent and syn(table, NOWHERE, 443, ARTEX_UID) == artex
    assert syn(table, NOWHERE, 8443, ARTEX_UID) == "drop"
    assert network.shown()["peek"] == parts


def test_a_part_the_run_does_not_have_is_refused(tmp_path):
    network = rt.RuntimeNetwork({"https": [], "nets": [], "tcp": [], "loopback": []}, None, lambda rules: None)
    network.gated = True
    with pytest.raises(ValueError, match="peeks at nothing"):  # (--address-by-name ask, or no SYN gate)
        network.set_peek("agent", False)
    network.peek = {"agent": True}
    with pytest.raises(ValueError, match="without ARTEX"):
        network.set_peek("artex", True)
    with pytest.raises(ValueError, match="MCP"):  # (their own egress gate reads the name: not this chain)
        network.set_peek("mcp", False)
    assert network.set_peek("agent", True) is False and network.set_peek("agent", False) is True


def test_a_failed_change_keeps_the_setting(tmp_path):
    def refuse(rules):
        if "peek" in rules:
            raise RuntimeError("nft refused")
    network = rt.RuntimeNetwork({"https": [], "nets": [], "tcp": [], "loopback": []}, None, refuse)
    network.gated, network.peek, network.artex_uid = True, {"agent": True, "artex": False}, ARTEX_UID
    with pytest.raises(RuntimeError):
        network.set_peek("artex", True)
    assert network.peek == {"agent": True, "artex": False}


def test_the_command_switches_it_through_the_supervisor(tmp_path, monkeypatch):
    directory = Path(tempfile.mkdtemp(prefix="ctl-", dir="/tmp"))
    stop = threading.Event()
    network = rt.RuntimeNetwork({"https": [], "nets": [], "tcp": [], "loopback": []}, None, lambda rules: None)
    network.gated, network.peek, network.artex_uid = True, {"agent": True, "artex": False}, ARTEX_UID
    threading.Thread(target=rt.control_server, args=(str(directory / "control.sock"), network, stop, ()),
                     daemon=True).start()
    record = {"run": "claude-1a2b3c4d", "name": "box", "directory": str(directory)}
    monkeypatch.setattr(net, "running", lambda *_, **__: {"claude-1a2b3c4d": record})
    try:
        for _ in range(200):
            if (directory / "control.sock").exists():
                break
            time.sleep(0.02)
        said = []
        assert net.main(["peek", "box"], out=said.append) == 0
        assert said == ["claude-1a2b3c4d: the name before the question: agent on, ARTEX off"]
        shown = net.ask(str(directory), {"op": "show"})
        lines = []
        net.show(shown, lines.append, run="claude-1a2b3c4d")
        assert any("the name before the question: agent on, ARTEX off" in line for line in lines), lines
        said.clear()
        net.show(shown, said.append, run="claude-1a2b3c4d", as_json=True)
        assert json.loads(said[0])["peek"] == {"agent": True, "artex": False}  # (the web's and the app's)
        said.clear()
        assert net.main(["peek", "box", "--part", "artex", "on"], out=said.append) == 0
        assert network.peek == {"agent": True, "artex": True}
        assert said == ["claude-1a2b3c4d: the name before the question: agent on, ARTEX on"]
        said.clear()
        assert net.main(["peek", "box", "--part", "artex", "off", "--json"], out=said.append) == 0
        assert json.loads(said[0])["peek"] == {"agent": True, "artex": False}
        errors = []
        assert net.main(["peek", "box", "on"], out=said.append, err=errors.append) == 1  # (a setting needs its part)
        assert errors == ["sandbox-ai net: give the part: --part agent or --part artex"]
    finally:
        stop.set()
        shutil.rmtree(directory, ignore_errors=True)
    assert "net peek" in net.STOPPED_HINTS and "peek" in net.__doc__


def test_the_supervisor_reads_the_setting_from_the_start(tmp_path):
    network = rt.RuntimeNetwork({"https": [], "nets": [], "tcp": [], "loopback": []}, None, lambda rules: None)
    rt.peek_setup(network, {"gate": True, "proxy": True, "peek": {"agent": True, "artex": False}},
                  {"artex": {"uid": ARTEX_UID}})
    assert network.peek == {"agent": True, "artex": False} and network.artex_uid == ARTEX_UID
    rt.peek_setup(network, {"gate": True, "proxy": True}, {})
    assert network.peek is None and network.artex_uid is None



@pytest.fixture
def web(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("test_web_for_artex_peek", ROOT / "tests" / "test_web.py")
    T = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(T)
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.setattr(T.w, "SCRYPT", T.FAST)
    secret = T.add_user()
    runner = T.FakeRunner({("net", "peek"): (0, "web: the name before the question: agent on, ARTEX on\n", "")})
    svc = T.service(runner)
    _, headers, body = T.login(svc, secret)
    ok = {**T.HEADERS, "Cookie": T.cookie_of(headers), "X-CSRF-Token": body["csrf"]}

    def call(method, path, data=None):
        status, _, out = svc.handle(method, path, ok, json.dumps(data).encode() if data is not None else b"",
                                    "192.0.2.1")
        return status, json.loads(out)
    call.runner = runner
    return call


def test_the_web_switches_a_part_and_refuses_what_is_not_one(web):
    """POST /net/NAME/peek {part, on}: net peek NAME --part PART on|off (each host: tests/test_web_matrix.py); the
    page shows each part's setting from net show's "peek" with a button that switches it."""
    for body in ({"part": "mcp", "on": True}, {"part": "--all", "on": True}, {"on": True}, {"part": "artex", "on": 1}):
        assert web("POST", "/api/hosts/local/net/web/peek", body)[0] == 400, body
    assert web.runner.calls == [], "nothing ran"
    status, out = web("POST", "/api/hosts/local/net/web/peek", {"part": "artex", "on": True})
    assert status == 200, out
    assert web.runner.calls[-1][1] == ["net", "peek", "web", "--part", "artex", "on"]
    page = (ROOT / "sandbox/web/app.js").read_text()
    assert "/net/${encodeURIComponent(name)}/peek" in page and "d.peek" in page
