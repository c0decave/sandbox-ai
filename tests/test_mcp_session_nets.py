"""A session MCP server reaches the networks its session allows from its first try (live 2026-12-24: an nmap server of
a start with --allow-net 10.x.y.0/24 found every port closed - the table refused each port's one probe, the gate pinned
that ADDRESS:PORT after it, and the scan was over; the next tool call is a new server with a new table). The session's
networks (--allow-net at the start or since) are opened in the server's table before it runs, a network added while it
runs at the next look, one taken back closes as a revoke does. Never a network with this host's own address or a
metadata service in it, never every address: those stay asked and pinned one ADDRESS:PORT at a time, as before."""
import importlib.util
import ipaddress
import json
from pathlib import Path
import queue
import time

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
NET = "198.51.100.0/24"
ADDRESS = "198.51.100.7"
OWN = "198.51.99.4"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


eg = load("sandbox_mcp_egress_nets_test", "mcp_egress.py")
sm = eg.session_module()


class FakeWatcher:
    """egress-watch as a process: says watching, answers each line it is written."""

    def __init__(self):
        self.lines, self.written = queue.Queue(), []
        self.lines.put(json.dumps({"watching": True}) + "\n")
        self.stdout = iter(self.lines.get, None)
        self.stdin = self

    def write(self, text):
        message = json.loads(text)
        ident = {"id": message.pop("id")} if "id" in message else {}
        self.written.append(message)
        if "flush" in message:
            self.lines.put(json.dumps({"flushed": message["flush"], **ident}) + "\n")
        elif "release" in message:
            self.lines.put(json.dumps({"released": message["release"], **ident}) + "\n")

    def flush(self):
        pass

    def close(self):
        self.lines.put(None)

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


def rig(tmp_path, cut=None, **state):
    found = {"names": [], "wildcards": [], "nets": [], "https": [], "tcp": [], **state}
    (tmp_path / "approvals").mkdir(exist_ok=True)
    holder = {}
    policy = sm.Policy(lambda: found, kept=lambda: holder["gate"].decisions["allow"])
    questions = sm.Questions(tmp_path, {"server": "nmap", "instance": "nmap", "session": "demo", "run": "run-1"})
    gate = holder["gate"] = sm.Gate(policy, questions, lambda addresses, port: True, lambda name: [], None, None,
                                    lambda text: None, time.monotonic, "nmap")
    fake = FakeWatcher()
    config = {"kind": "session", "hosts": [], "allow_private": [], "allow_tcp": [], "server": "nmap",
              "log": str(tmp_path / "egress-refused.jsonl"), "released": str(tmp_path / "egress-released.json")}
    watch = eg.Watch.started(config, ["egress-watch"], popen=lambda command, **o: fake, own=[OWN], every=3600,
                             gate=gate, cut=cut)
    return watch, fake, gate, found


def opened_nets(fake):
    return [net for m in fake.written if "release" in m for net in m["release"]["allow_private"]]


def questions(tmp_path):
    return sorted((tmp_path / "approvals").glob("*.json"))


def test_the_sessions_networks_are_open_before_the_server_runs(tmp_path):
    watch, fake, gate, _ = rig(tmp_path, nets=[NET])
    try:
        assert opened_nets(fake) == [NET], "a scan's one probe of each port goes through"
        assert gate.refused(ADDRESS, "tcp", 18000) is None and questions(tmp_path) == []
    finally:
        watch.close()


def test_a_network_allowed_while_the_server_runs_is_opened_at_the_next_look(tmp_path):
    watch, fake, gate, found = rig(tmp_path)
    try:
        assert opened_nets(fake) == []
        found["nets"] = [NET]  # (sandbox-ai net allow RUN --allow-net)
        watch.look_at_revoked(now=1e9)
        assert opened_nets(fake) == [NET] and questions(tmp_path) == []
        watch.look_at_revoked(now=2e9)
        assert opened_nets(fake) == [NET], "once"
    finally:
        watch.close()


def test_a_network_taken_back_is_closed(tmp_path, capsys):
    watch, fake, gate, found = rig(tmp_path, nets=[NET])
    try:
        found["nets"] = []  # (sandbox-ai net revoke RUN --allow-net)
        assert watch.look_at_revoked(now=1e9) is True
        assert [m for m in fake.written if "flush" in m] and opened_nets(fake) == [NET], "not opened again"
        assert NET in capsys.readouterr().err
    finally:
        watch.close()


def test_never_every_address_and_never_this_hosts_own_address_or_a_metadata_service_in_a_network(tmp_path):
    watch, fake, gate, _ = rig(tmp_path, nets=["0.0.0.0/0", "198.51.99.0/29", "169.254.0.0/16", NET])
    try:
        opened = [ipaddress.ip_network(net) for net in opened_nets(fake)]
        assert ipaddress.ip_network(NET) in opened, "a network of yours that holds no such address: whole"
        assert not any(ipaddress.ip_address(OWN) in net for net in opened), "this host stays this host's"
        assert any(ipaddress.ip_address("198.51.99.5") in net for net in opened), "the rest of its network is open"
        assert not any(ipaddress.ip_address("169.254.169.254") in net for net in opened)
        assert any(ipaddress.ip_address("169.254.1.1") in net for net in opened)
        assert not any(net.prefixlen == 0 for net in opened)
        assert gate.refused(ADDRESS, "tcp", 18000) is None and questions(tmp_path) == []
    finally:
        watch.close()


def test_nothing_is_opened_while_the_kill_switch_cuts(tmp_path):
    watch, fake, gate, _ = rig(tmp_path, cut=lambda: "all", nets=[NET])
    try:
        assert opened_nets(fake) == []
    finally:
        watch.close()
