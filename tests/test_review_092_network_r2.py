"""Review 0.2.92, network round 2: the supervisor's live changes and the approvals' deny (RuntimeNetwork,
ApprovalBroker: the real code, a recorder in place of nft), net revoke of a host port its start forwarded, a start
named HOST:NAME after net's options, the canary search of a gzip body that breaks (the real proxy, end to end)."""
import gzip
import importlib.util
import json
from pathlib import Path
import shutil
import threading
import time

import pytest

from test_net import fake_resolver, net, no_login_runtime, rt, sandbox  # noqa: F401 - the fixtures
import test_canary as tc
from test_canary import pki  # noqa: F401 - the fixture

ROOT = Path(__file__).resolve().parents[1]


def run_net(argv):
    lines = []
    status = net.main(argv, out=lines.append, resolver=fake_resolver)
    return status, lines


# --- F1: a request refused for its host port left its --no-inspect behind ------------------------------------------

def test_an_allow_refused_for_its_host_port_passes_no_tls_unopened_later(tmp_path):
    """`net allow --no-inspect HOST --allow-host-port PORT` with PORT forwarded since the start: refused - but the TLS
    settings had changed before the relay refused, so the next change of the run (any approval) wrote HOST into the
    proxy's allow file: its TLS passed unopened, and net show listed it, after a refusal."""
    allow = tmp_path / "allow.json"
    network = rt.RuntimeNetwork({"nets": [], "https": [], "tcp": [], "loopback": [8080]}, allow_file=allow,
                                apply=lambda script: None)
    network.relay_dir = tmp_path
    with pytest.raises(ValueError, match="forwarded since the start"):
        network.change({"op": "allow", "no_inspect": ["internal.example.com"], "host_ports": [8080]})
    assert network.tls == {"no_inspect": [], "upstream_ca": {}}
    network.change({"op": "allow", "tcp": [["203.0.113.5", 5432]]})  # (a later change writes the allow file)
    assert "tls" not in json.loads(allow.read_text())
    assert "tls" not in network.shown()
    # the same --no-inspect alone still holds
    network.change({"op": "allow", "no_inspect": ["internal.example.com"]})
    assert json.loads(allow.read_text())["tls"]["no_inspect"] == ["internal.example.com"]


def test_an_allow_that_fails_keeps_the_ssh_refusal_of_an_approved_destination(tmp_path):
    """An approved destination takes no SSH (no_ssh); a net allow of it that nft refuses changes nothing - SSH stays
    refused there too."""
    calls = []

    def apply(script):
        if calls:
            raise OSError("nft refused")
        calls.append(script)
    network = rt.RuntimeNetwork({"nets": [], "https": [], "tcp": []}, allow_file=tmp_path / "allow.json", apply=apply)
    network.change({"op": "allow", "tcp": [["203.0.113.5", 443]]}, ssh=False)
    assert ("203.0.113.5", 443) in network.no_ssh
    with pytest.raises(OSError):
        network.change({"op": "allow", "tcp": [["203.0.113.5", 443]]})
    assert ("203.0.113.5", 443) in network.no_ssh


# --- F2: a deny of a scan's question allowed for the run closed its first port only ---------------------------------

def broker_with_scan_allowed(tmp_path, action="allow"):
    network = rt.RuntimeNetwork({"nets": [], "https": [], "tcp": []}, allow_file=tmp_path / "allow.json",
                                apply=lambda script: None)
    broker = rt.ApprovalBroker(tmp_path / "approvals", network, timeout=2, poll=0.02)
    details = {"destination": "203.0.113.7:22", "address": "203.0.113.7", "port": 22, "protocol": "tcp",
               "ports": [22, 80, 8080]}  # (the SYN gate's question for an address: SynWatch.look)
    results = []
    thread = threading.Thread(target=lambda: results.append(broker.ask("connect", details)))
    thread.start()
    deadline = time.monotonic() + 5
    while not list((tmp_path / "approvals").glob("*.json")) and time.monotonic() < deadline:
        time.sleep(0.02)
    ident = json.loads(sorted((tmp_path / "approvals").glob("*.json"))[0].read_text())["id"]
    (tmp_path / "approvals" / f"{ident}.answer").write_text(json.dumps({"decision": action, "scope": "run"}))
    thread.join(5)
    assert results and results[0]["decision"] == action
    return broker, network, ident


@pytest.mark.parametrize("action", ["deny", "forget"])
def test_a_deny_of_a_scan_question_allowed_for_the_run_closes_every_port_it_opened(tmp_path, action):
    """"Allow for the run" of a SYN gate question for an address opens every port it showed (_apply: group_ports);
    `approvals deny ID` (and ask-again) took back the first one only - 80 and 8080 stayed open in the firewall and the
    proxy's allow-list while the answer said "its connections are refused again"."""
    broker, network, ident = broker_with_scan_allowed(tmp_path)
    assert {("203.0.113.7", p) for p in (22, 80, 8080)} <= network.state["tcp"]
    answer = broker.control({"action": action, "question": ident})
    assert (answer.get("was") or {}).get("decision") == "allow"
    for port in (22, 80, 8080):
        assert not network.allows("203.0.113.7", port), port
    assert json.loads((tmp_path / "allow.json").read_text())["tcp"] == []


# --- F3: net revoke of a host port its start forwarded said nothing and changed nothing ------------------------------

def started_with(sandbox, **more):
    record = json.loads((sandbox["run"] / "run.json").read_text())
    (sandbox["run"] / "run.json").write_text(json.dumps({**record, "host_relay": True, **more}))


def test_revoke_of_a_host_port_its_start_forwarded_is_refused_with_the_restart(sandbox, capsys):
    """Was: exit 0 and the table of what the run got - the port forwarded by the start (pasta's -T) stayed reachable,
    nothing said. Now refused as a TCP target of the start is, with the restart without it (code "restart")."""
    started_with(sandbox, reach=[{"kind": "host-port", "what": "8080", "source": "option"}], start="web",
                 start_options=["--allow-host-port", "8080"])
    sandbox["network"].base["loopback"] = [8080]
    lines = []
    assert net.main(["revoke", "--allow-host-port", "8080", "--json"], out=lines.append,
                    resolver=fake_resolver) == 1
    refusal = json.loads(lines[-1])
    assert "host port 8080 was forwarded by its start" in refusal["error"], refusal
    assert refusal["code"] == "restart"
    assert refusal["restart"] == ["resume", "web", "--restart", "--drop-option", "--allow-host-port=8080"]


def test_revoke_of_a_host_port_nothing_relayed_is_refused(sandbox, capsys):
    started_with(sandbox)
    status, _ = run_net(["revoke", "--allow-host-port", "9123"])
    assert status == 1
    assert "host port 9123 was not relayed during this run" in capsys.readouterr().err


def test_revoke_of_a_host_port_relayed_during_the_run_still_works(sandbox, monkeypatch, tmp_path):
    started_with(sandbox)
    monkeypatch.setattr(net, "start_relay", lambda record, port: None)
    stopped = []
    monkeypatch.setattr(net, "stop_relay", lambda record, port: stopped.append(port))

    class Relay:
        def __init__(self, port, directory, upstream=None):
            self.port = port

        def close(self):
            pass
    sandbox["network"].relay_factory, sandbox["network"].relay_dir = Relay, tmp_path
    assert run_net(["allow", "--allow-host-port", "9124"])[0] == 0
    assert 9124 in sandbox["network"].relays
    assert run_net(["revoke", "--allow-host-port", "9124"])[0] == 0
    assert 9124 not in sandbox["network"].relays and stopped == [9124]


# --- F5: HOST:NAME after net's options ran here ----------------------------------------------------------------------

def load_main():
    spec = importlib.util.spec_from_file_location("sandbox_ai_main_review_092_network_r2", ROOT / "sandbox/main.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


@pytest.mark.parametrize("argv, there", [
    (["allow", "--allow-host", "example.org", "nas:web"], ["allow", "--allow-host", "example.org", "web"]),
    (["revoke", "-A", "example.org", "nas:web"], ["revoke", "-A", "example.org", "web"]),
    (["cut", "--only", "nas:web", "all"], ["cut", "--only", "web", "all"]),
    (["peek", "--part", "agent", "nas:web", "on"], ["peek", "--part", "agent", "web", "on"]),
    (["show", "--json", "nas:web"], ["show", "--json", "web"]),
    (["stop", "--wait", "3", "nas:web"], ["stop", "--wait", "3", "web"]),
    (["allow", "nas:web", "--allow-host", "example.org"], ["allow", "web", "--allow-host", "example.org"]),
])
def test_a_start_of_a_host_after_net_options_runs_on_that_host(argv, there):
    """Was: `sandbox-ai net allow --allow-host example.org nas:web` ran here - "no start named nas:web" - while the
    same words with the start first ran on nas (only the word right after the subcommand was looked at)."""
    assert load_main().on_host("net", argv, lambda: {"nas": {}}) == ("nas", there)


@pytest.mark.parametrize("argv", [
    ["allow", "web", "--allow-tcp", "nas:22"],      # an option's value, never the start
    ["allow", "--allow-tcp", "nas:22"],
    ["cut", "--all-runs", "nas:web"],               # (the mode alone: no start)
    ["allow", "--allow-host", "example.org", "ct1:web"],  # not a host of `sandbox-ai hosts`
])
def test_an_option_value_or_an_unknown_host_is_no_start_of_a_host(argv):
    assert load_main().on_host("net", argv, lambda: {"nas": {}}) is None


# --- F4: a gzip body that breaks went out unsearched while br is refused --------------------------------------------

@pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")
def test_a_canary_token_behind_a_broken_gzip_stream_does_not_pass_the_block(tmp_path, pki):  # noqa: F811
    """A token in a gzip body is refused; one in a body whose stream breaks before it (two bytes of junk, then the
    gzip with the token) was passed unsearched - a server that skips the junk unpacks the token. While the run
    blocks it is refused as a body in br is; with --canary-block off it passes, recorded as unsearched."""
    token = tc.c.aws_secret()
    body = b"\x00\x01" + gzip.compress(token.encode())
    assert gzip.decompress(body[2:]) == token.encode()  # (what such a server reads)
    request = tc.body_request(body, "Content-Encoding: gzip\r\n")
    for number, (block, status) in enumerate(((True, b"403"), (False, b"201"))):
        (tmp_path / str(number)).mkdir()
        proxy, upstream = tc.canary_proxy(tmp_path / str(number), pki, [("aws", token)], block=block)
        proxy.server.decide_start = {"embedded-urls": "allow"}
        try:
            answer = tc.send(proxy, pki, request)
            assert answer.startswith(b"HTTP/1.1 " + status), (block, answer[:300])
            record = [r for r in proxy.records(until=lambda r: r.get("event") in ("http", "denied"))
                      if r.get("event") in ("http", "denied")][-1]
            if block:
                assert b"stream breaks part of the way" in answer and record["event"] == "denied"
            else:
                assert record["event"] == "http" and record["canary_unread"] == "gzip (broken)"
            # a whole gzip body without a token passes as before
            assert tc.send(proxy, pki, tc.body_request(gzip.compress(b"nothing here"), "Content-Encoding: gzip\r\n")
                           ).startswith(b"HTTP/1.1 201")
        finally:
            proxy.close()
            upstream.shutdown()


FAKE_KEY = "AKIA" + "CANARYTOKEN12345"  # (split: no key shape in the source)


def test_the_scan_calls_unread_where_the_stream_breaks():
    matcher = rt.CanaryMatcher([[FAKE_KEY, "c1", "plain"]])
    said = []
    body = b"\x00\x01" + gzip.compress(FAKE_KEY.encode())
    assert list(matcher.scan([(body, body)], [("Content-Encoding", "gzip")], said.append,
                             unread=lambda: said.append("unread"))) == [(body, body)]
    assert said == ["unread"]
    said.clear()
    whole = gzip.compress(FAKE_KEY.encode())
    list(matcher.scan([(whole, whole)], [("Content-Encoding", "gzip")], said.append, unread=lambda: said.append("x")))
    assert said == [{"canary": "c1", "encoding": "plain+gzip"}]
