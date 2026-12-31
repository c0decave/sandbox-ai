"""The user's all-servers test (2026-12-21): web-fetch, gowitness, osint-mcp and yt-dlp failed every lookup with
"Temporary failure in name resolution" (osint-mcp: timeouts), and nothing was asked - while the allowlist servers
(wikipedia, github, youtube-transcript) worked.

The cause: no DNS stub ran behind a VPN, so mcp_egress.egress_config made an egress-all server ("full", kind
"session") kind "hosts" with nothing pinned - its only resolver was refused by its rules and nothing was asked.
(9eb7579ae made it say so; it still could not ask.)

Now it asks behind the VPN as without one: its kind stays "session"; the VPN container's egress table lets its
lookups (IPv4, port 53, to whatever resolver its resolv.conf names) pass and redirects them to 127.0.0.1:53, where
each connection's watch (egress-watch --dns-gate --dns-local, in the VPN container) runs the stub; the stub's
questions go to the session's gate in the launcher, which looks the name up through the tunnel (vpn.resolver_for_run)
and pins what it allows - the same gate, questions and answers as without a VPN. No stub, no server: the connection
is refused (fail closed), never blind. Where your default sends egress-all to the internet (mcp_egress_default
internet), it goes out through the VPN as before."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import home_guard  # noqa: E402

home_guard.ensure()
from live_fakes import Host  # noqa: E402


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m = load("mcp_for_vpn_egress_all", "sandbox/mcp.py")
intro = load("intro_for_vpn_egress_all", "sandbox/intro.py")
rt = load("vpn_runtime_for_vpn_egress_all", "sandbox/vpn_runtime.py")
v = load("vpn_for_vpn_egress_all", "sandbox/vpn.py")
eg = m.egress_module()
DIGEST = "sha256:" + "1" * 64
WEB = {"image": f"ghcr.io/example/web-fetch@{DIGEST}", "network": "full", "source": "mcp:web-fetch"}
VPN_ID = "1" * 64
SERVER_ID = "4" * 64


@pytest.fixture
def session_default(monkeypatch):
    monkeypatch.setattr(eg, "settings", lambda *a, **kw: {"egress": "session", "tls_check": True})


# --- the plan: an egress-all server stays its session's behind a VPN ----------------------------------------------

def test_behind_a_vpn_an_egress_all_server_keeps_its_session_and_asks(session_default, tmp_path):
    config = eg.egress_config(WEB, tmp_path / "hosts", server="web-fetch", state=tmp_path,
                              session={"key": "s1", "kind": "start"}, vpn=True)
    assert config["kind"] == "session" and config["hosts"] == []
    assert config["session"] == {"key": "s1", "kind": "start"}
    assert config["log"].endswith(eg.REFUSED_LOG), "its watch runs (the stub is the watch's)"
    assert config.get("tls_check") is False, "no TLS name check behind a VPN (its relay is not there)"
    assert eg.egress_config(WEB, vpn=False)["kind"] == "session"


def test_where_your_default_says_internet_it_goes_out_through_the_vpn(monkeypatch):
    monkeypatch.setattr(eg, "settings", lambda *a, **kw: {"egress": "internet", "tls_check": False})
    assert eg.egress_config(WEB, vpn=True)["kind"] == "internet"
    assert eg.egress_config({**WEB, "scope": "session"}, vpn=True)["kind"] == "session"


def test_no_server_is_called_blind_behind_a_vpn_any_more(session_default):
    """The notes of 9eb7579ae ("cannot ask", "only the hosts you release") are gone with the cause."""
    assert not hasattr(m, "vpn_blind") and not hasattr(m, "vpn_blind_notes")
    assert "nothing is asked" not in intro.text({"mcp": [{"name": "web-fetch", "vpn_blind": True}]})


# --- the VPN container's table: its lookups to the stub -------------------------------------------------------------

def nat_chain(rules):
    found = re.search(r"chain (\w+) \{ type nat hook output priority (-?\d+); policy accept;\n(.*?)\n }", rules, re.S)
    assert found, rules
    return found[1], int(found[2]), [line.strip() for line in found[3].splitlines()]


class Runner:
    def __init__(self):
        self.tables = {}

    def run(self, command, data=None, check=True):
        out = ""
        if command[:2] == ["nft", "-f"] and data and rt.EGRESS_TABLE in data:
            self.tables[rt.EGRESS_TABLE] = data
        if command[:3] == ["nft", "list", "table"]:
            out = self.tables.get(command[-1], "")
        return types.SimpleNamespace(returncode=0 if out or command[:3] != ["nft", "list", "table"] else 1,
                                     stdout=out, stderr="")


@pytest.mark.parametrize("tor", [False, True])
def test_the_vpn_container_sends_its_lookups_to_the_stub_of_its_watch(tor):
    runner = Runner()
    said = rt.load_mcp_egress({"kind": "session"}, {}, runner, tor=tor)
    assert said["kind"] == "session"
    rules = runner.tables[rt.EGRESS_TABLE]
    name, priority, lines = nat_chain(rules)
    # Before every other redirect of the namespace (the tunnel's resolver at -90, Tor's TransPort at -100), after
    # the egress filter (-150): the filter judges the destination the server named, the stub answers it.
    assert rt.EGRESS_PRIORITY < priority < -100
    assert lines[0] == "meta mark != 0x0 return", "the runtime's own lookups (marked) keep their resolver"
    if tor:
        assert f"meta skuid {rt.TOR_UID} return" in lines
    assert "meta nfproto ipv4 udp dport 53 redirect to :53" in lines
    assert "meta nfproto ipv4 tcp dport 53 redirect to :53" in lines
    output = re.search(r"chain output \{.*?\n }", rules, re.S)[0]
    assert "meta nfproto ipv4 udp dport 53 accept" in output and "meta nfproto ipv4 tcp dport 53 accept" in output
    assert "ip6" not in " ".join(l for l in output.splitlines() if "dport 53" in l), "IPv6 lookups: refused"
    assert output.rstrip().splitlines()[-2].strip().startswith("reject"), "everything else: refused (closed kind)"
    assert rt.egress_problem(rules, "session") is None


def test_a_session_table_that_lets_lookups_pass_without_the_redirect_is_not_in_place():
    rules = rt.egress_rules("session", dns="stub")
    name = nat_chain(rules)[0]
    without = re.sub(rf"\n chain {name} \{{.*?\n }}", "", rules, flags=re.S)
    assert "redirect" not in without
    assert "stub" in (rt.egress_problem(without, "session") or "")
    # Without a VPN (no stub mode) nothing changes: lookups only to the stub on loopback.
    assert "dport 53" not in rt.egress_rules("session") and "redirect" not in rt.egress_rules("session")


def test_the_watch_behind_a_vpn_listens_on_loopback_only(monkeypatch):
    """(Tor's DNS front has 127.0.53.1:53 in the same namespace: the stub takes 127.0.0.1:53 alone.)"""
    made = []

    class Stub:
        def __init__(self, ask, port=53, bind=("0.0.0.0", "::"), forward=None):
            made.append(bind)

        def open(self):
            return 2

        def serve(self):
            pass

        def close(self):
            pass
    monkeypatch.setattr(rt, "DnsStub", Stub)
    out = types.SimpleNamespace(lines=[], write=lambda text: out.lines.append(text), flush=lambda: None)
    read, write = os.pipe()
    os.close(write)  # (the launcher's end closed at once: the watch ends after its first line)
    with os.fdopen(read) as stdin:
        assert rt.main(["egress-watch", "--dns-gate", "--dns-local"], stdin, out) == 0
    assert made == [("127.0.0.1",)] and json.loads(out.lines[0]) == {"watching": True, "dns": True}


# --- each connection: the watch with its stub and the session's gate, before the server runs -----------------------

def guard_world(monkeypatch, dns=True):
    calls, events = [], []

    def run(command, **options):
        calls.append(command[1:])
        args = command[1:]
        out = ""
        if args[:2] == ["container", "inspect"]:
            out = f"{VPN_ID}|true|t|pasta|p\n"
            if args[-1] == SERVER_ID:
                out = f"container:{VPN_ID}\n" if "NetworkMode" in args[3] else "true\n"
        elif args[:1] == ["exec"] and rt.EGRESS_TABLE in args:
            out = rt.egress_rules("session", dns="stub")
        elif args[:1] == ["exec"]:
            out = rt.killswitch_rules("wg0")
        elif args[:1] == ["create"]:
            out = SERVER_ID + "\n"
        return subprocess.CompletedProcess(command, 0 if out or args[:1] == ["rm"] else 1, out, "")
    monkeypatch.setattr(v, "podman_run", run)

    class Watch:
        @classmethod
        def started(cls, config, command, popen=None, lookup=None, gate=None, cut=None, **kw):
            events.append(("watch", command, gate, cut))
            return types.SimpleNamespace(dns=dns, close=lambda: events.append(("closed",)))
    fake = types.SimpleNamespace(Watch=Watch, session_gate=lambda config, lookup=None: ("gate", config["server"]),
                                 cut_source=lambda config: "cut")
    monkeypatch.setattr(v, "_egress_watch", fake)
    popen = lambda command: events.append(("start", command)) or types.SimpleNamespace(  # noqa: E731
        poll=lambda: 0, wait=lambda: 0, kill=lambda: None, send_signal=lambda s: None)
    return run, popen, calls, events


def test_each_connection_behind_a_vpn_runs_the_stub_and_the_sessions_gate_before_the_server(monkeypatch, tmp_path):
    run, popen, calls, events = guard_world(monkeypatch)
    egress = {"kind": "session", "server": "web-fetch", "log": str(tmp_path / eg.REFUSED_LOG),
              "released": str(tmp_path / eg.RELEASED_FILE), "session": {"key": "s1"}}
    command = ["podman", "run", "--rm", "-i", "--network=container:sandbox-ai-vpn-mcp-web", WEB["image"]]
    environ = {v.MCP_VPN_ID: VPN_ID, eg.EGRESS_ENV: json.dumps(egress)}
    assert v.mcp_guard("sandbox-ai-vpn-mcp-web", command, environ=environ, run=run, popen=popen) == 0
    kinds = [event[0] for event in events]
    assert kinds[:2] == ["watch", "start"], "its stub is up before the server looks anything up"
    _, watch_command, gate, cut = events[0]
    assert watch_command[:4] == ["podman", "exec", "-i", VPN_ID] and "egress-watch" in watch_command
    assert "--dns-gate" in watch_command and "--dns-local" in watch_command
    assert gate == ("gate", "web-fetch") and cut == "cut"


def test_without_its_stub_the_server_does_not_start(monkeypatch, tmp_path):
    run, popen, calls, events = guard_world(monkeypatch, dns=False)
    egress = {"kind": "session", "server": "web-fetch", "log": str(tmp_path / eg.REFUSED_LOG),
              "released": str(tmp_path / eg.RELEASED_FILE)}
    command = ["podman", "run", "--rm", "-i", "--network=container:sandbox-ai-vpn-mcp-web", WEB["image"]]
    environ = {v.MCP_VPN_ID: VPN_ID, eg.EGRESS_ENV: json.dumps(egress)}
    said = []
    with pytest.raises(ValueError, match="DNS stub"):
        v.mcp_guard("sandbox-ai-vpn-mcp-web", command, environ=environ, run=run, popen=popen, say=said.append)
    assert not any(event[0] == "start" for event in events) and calls[-1][0] == "rm"
    assert said and said[0].startswith("MCP server refused")


# --- the real ./sandbox-ai --------------------------------------------------------------------------------------

PRIVATE = "yAnz5TF+lXXJte14tji3zlMNq+hd2rYUIgJBgB3fBmk="
PEER = "xTIBA5rboUvnH4htodjb6e697QjLERt1NAB4mZqp8Dg="
WIREGUARD = f"""[Interface]
PrivateKey = {PRIVATE}
Address = 10.66.1.2/32
DNS = 10.66.0.1

[Peer]
PublicKey = {PEER}
AllowedIPs = 0.0.0.0/0
Endpoint = 198.51.100.7:51820
"""


@pytest.fixture
def host(tmp_path):
    found = Host(tmp_path / "host")
    found.env["SANDBOX_AI_SECRETS"] = "file"
    found.env["FAKE_VPN_DIR"] = str(found.directory / "vpn-containers")
    conf = found.directory / "wg.conf"
    conf.write_text(WIREGUARD)
    conf.chmod(0o600)
    done = found.run("vpn", "add", "wg", "--wireguard", str(conf))
    assert done.returncode == 0, done.stderr
    path = found.home / ".config/sandbox-ai/mcp.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"web-fetch": WEB, "wikipedia": {
        "image": f"ghcr.io/example/wikipedia@{DIGEST}", "network": "allowlist", "hosts": ["en.wikipedia.org:443"]}}))
    found.add_image("localhost/codex-sandbox:latest", "localhost/sandbox-ai-vpn:latest", WEB["image"],
                    f"ghcr.io/example/wikipedia@{DIGEST}")
    return found


def test_e2e_a_vpn_start_no_longer_calls_an_egress_all_server_blind(host):
    done = host.run("codex", "--no-tmux", "--no-auth", "--vpn", "wg", "--mcp", "web-fetch", "--mcp", "wikipedia",
                    "--dry-run")
    assert done.returncode == 0, done.stderr[-3000:]
    said = " ".join(done.stderr.split())
    assert "cannot ask" not in said and "runs behind the VPN wg, where" not in said, done.stderr[-3000:]
