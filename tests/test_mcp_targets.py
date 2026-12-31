"""MCP servers reach only us and the targets the human released (the user, 2026-11-27): the network mode "targets",
the log of what every mode refuses, the release of a target while a server runs (sandbox-ai mcp allow), linked servers
(--mcp-service: targets for that start, the link alone in the mode high) and the catalog's own-target servers.
docs/design/mcp-targets.md.

Held here without Podman or a kernel: the rules judged by the oracle of test_mcp_egress.py (an interpreter of their
nft lines, not the code under test), egress-watch with a fake nft, the launcher's watch with a fake process, the guard
with a fake Podman, mcp.py's definitions, plans, notes and `mcp allow` with fake runs. What only a live run proves
(nft's dynamic sets in a rootless namespace, podman unshare nsenter running the watch, a real refused SYN): the live
check mcp-targets-live (scripts/live_check.sh)."""
import importlib.util
import io
import json
import os
from pathlib import Path
import queue
import time
import subprocess
import sys
import threading
import types

import pytest

from test_mcp_egress import FakePodman, PASTA, SERVER_ID, run_line, verdict

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("sandbox_vpn_runtime_targets_test", "vpn_runtime.py")
eg = load("sandbox_mcp_egress_targets_test", "mcp_egress.py")
m = load("sandbox_mcp_targets_test", "mcp.py")
l = m.launcher()
IMAGE = "ghcr.io/x/frida@sha256:" + "a" * 64


# --- the rules of the mode targets ----------------------------------------------------------------------------------

def targets_rules(**options):
    return rt.egress_rules("targets", own=["198.51.99.4"], resolvers=["169.254.1.1"], **options)


def test_a_targets_server_reaches_exactly_what_was_released():
    rules = targets_rules(allow_tcp=["192.168.1.33:27042"], allow_private=["10.9.0.0/24"],
                          pins=[("192.168.1.10", 3000), ("93.184.216.34", 443)])
    assert verdict(rules, "192.168.1.33", "tcp", 27042) == "accept"
    assert verdict(rules, "192.168.1.33", "tcp", 22) == "reject", "another port of the released address"
    assert verdict(rules, "10.9.0.7", "udp", 5353) == "accept", "a released network, any protocol"
    assert verdict(rules, "192.168.1.10", "tcp", 3000) == "accept", "a name you released may point into your network"
    assert verdict(rules, "93.184.216.34", "tcp", 443) == "accept"
    for address, proto, port in (("1.1.1.1", "tcp", 443), ("93.184.216.34", "tcp", 80), ("192.168.1.1", "tcp", 80),
                                 ("198.51.99.4", "tcp", 22), ("2606:4700::1111", "tcp", 443)):
        assert verdict(rules, address, proto, port) == "reject", (address, port)
    assert verdict(rules, "169.254.1.1", "udp", 53) == "reject", "no DNS of its own: names are pinned"
    assert verdict(rules, "127.0.0.1", "tcp", 5039) == "accept", "loopback: a link's port (--mcp-service)"
    assert rt.egress_problem(rules, "targets") is None


def test_nothing_released_is_nothing_reached():
    rules = targets_rules()
    for address in ("1.1.1.1", "192.168.1.1", "10.0.0.1", "2606:4700::1111", "fd00::1"):
        assert verdict(rules, address, "tcp", 443) == "reject"


@pytest.mark.parametrize("kind", rt.EGRESS_KINDS)
def test_no_kind_reaches_a_metadata_service_but_as_you_name_it(kind):
    # (0.2.89: one named exactly as ADDRESS:PORT opens that one and that port alone; 0.2.90, the user's decision
    # 2026-12-28: a network you name that holds one opens it too - tests/test_mcp_metadata_exact.py. This test
    # asserted the network's refusal before: changed by that decision.)
    rules = rt.egress_rules(kind, allow_private=["169.254.1.0/24"], allow_tcp=["169.254.169.254:81"],
                            resolvers=["169.254.1.1"])
    for address in ("169.254.169.254", "169.254.170.2", "100.100.100.200", "fd00:ec2::254"):
        assert verdict(rules, address, "tcp", 80) == "reject", (kind, address)
    assert verdict(rules, "169.254.169.254", "tcp", 81) == "accept", kind
    rules = rt.egress_rules(kind, allow_private=["169.254.0.0/16"], resolvers=["169.254.1.1"])
    assert verdict(rules, "169.254.169.254", "tcp", 80) == "accept", kind
    assert verdict(rules, "100.100.100.200", "tcp", 80) == "reject", kind
    with pytest.raises(ValueError, match="metadata"):
        rt.egress_rules("targets", pins=[("169.254.169.254", 80)])


def test_a_targets_name_keeps_answers_in_your_network_never_a_metadata_service():
    pins, names, dropped = rt.egress_pins(["gitea.lan.example:3000"],
                                          {"gitea.lan.example": ["192.168.1.10", "169.254.169.254"]}, private=True)
    assert pins == [("192.168.1.10", 3000)] and names == {"gitea.lan.example": ["192.168.1.10"]}
    assert dropped == ["gitea.lan.example -> 169.254.169.254"]
    with pytest.raises(ValueError, match="public"):
        rt.egress_pins(["api.example.com:443"], {"api.example.com": ["192.168.1.10"]})


@pytest.mark.parametrize("kind", rt.EGRESS_KINDS)
def test_every_kind_records_what_it_refuses_and_nothing_it_lets_pass(kind):
    rules = rt.egress_rules(kind, own=["198.51.99.4"], resolvers=["169.254.1.1"], pins=[("93.184.216.34", 443)]
                            if kind in rt.EGRESS_CLOSED_KINDS else ())
    for address, proto, port in (("169.254.169.254", "tcp", 80), ("192.168.1.5", "udp", 161)):
        recorded = []
        result = verdict(rules, address, proto, port, recorded=recorded)
        assert (result == "reject") == bool(recorded), (kind, address, result, recorded)
        if result == "reject":
            assert recorded == [(f"refused{4 if ':' not in address else 6}", address, proto, port)]
    recorded = []
    assert verdict(rules, "93.184.216.34", "tcp", 443, recorded=recorded) == "accept" and recorded == []
    assert f"set refused4 {{ type ipv4_addr . inet_proto . inet_service; flags dynamic; size " \
           f"{rt.EGRESS_REFUSED_SIZE}; }}" in rules


def test_a_release_opens_exactly_its_targets_after_the_metadata_refusal():
    rules = targets_rules()
    added = rt.egress_release_rules({"allow_tcp": ["192.168.1.33:27042"], "allow_private": ["10.1.0.0/16"],
                                     "pins": [["93.184.216.34", 443]]})
    released = [line.replace("add rule inet sandbox_ai_mcp_egress released ", "") for line in added.splitlines()]
    assert verdict(rules, "192.168.1.33", "tcp", 27042, released=released) == "accept"
    assert verdict(rules, "10.1.4.4", "tcp", 1, released=released) == "accept"
    assert verdict(rules, "93.184.216.34", "tcp", 443, released=released) == "accept"
    assert verdict(rules, "192.168.1.33", "tcp", 22, released=released) == "reject"
    # (a metadata service named exactly as ADDRESS:PORT is released since 0.2.89, the user's decision 2026-12-27; in
    # another notation or as a network you name since 0.2.90, the decision of 2026-12-28 - those two cases asserted a
    # refusal here before: tests/test_mcp_metadata_exact.py; as a pin never)
    for bad, why in (({"allow_private": ["0.0.0.0/0"]}, "every"), ({"allow_private": ["::ffff:0:0/96"]}, "every"),
                     ({"pins": [["fd00:ec2::254", 80]]}, "metadata"),
                     ({"allow_tcp": ["nonsense"]}, "ADDRESS:PORT"), (None, "names")):
        with pytest.raises(ValueError, match=why):
            rt.egress_release_rules(bad)


# --- egress-watch: in the server's namespace -----------------------------------------------------------------------

def set_listing(name, elements):
    return json.dumps({"nftables": [{"metainfo": {}}, {"set": {"family": "inet", "name": name, "elem": [
        {"concat": list(element)} for element in elements]}}]})


def test_egress_watch_says_each_refused_destination_once_and_opens_a_release():
    sets = {"refused4": [("192.168.1.5", "tcp", 22)], "refused6": []}
    loaded = []

    def run(command, data=None):
        if command[:2] == ["nft", "-j"]:
            return subprocess.CompletedProcess(command, 0, set_listing(command[-1], sets[command[-1]]), "")
        loaded.append(data)
        return subprocess.CompletedProcess(command, 0, "", "")
    inputs = [[], [json.dumps({"release": {"allow_tcp": ["192.168.1.5:22"]}})], ["{bad"], None]

    def receive(seconds):
        step = inputs.pop(0)
        sets["refused6"] = [("fd00::7", "udp", 53)]
        return step
    out = io.StringIO()
    assert rt.egress_watch_command(io.StringIO(), out, run=run, receive=receive) == 0
    said = [json.loads(line) for line in out.getvalue().splitlines()]
    assert said[0] == {"watching": True}
    assert said.count({"refused": ["192.168.1.5", "tcp", 22]}) == 1
    assert said.count({"refused": ["fd00::7", "udp", 53]}) == 1
    assert {"released": {"allow_tcp": ["192.168.1.5:22"]}} in said
    assert any("problem" in item for item in said), "a line it cannot read is answered, nothing else"
    assert loaded == ["add rule inet sandbox_ai_mcp_egress released ip daddr 192.168.1.5 tcp dport 22 accept\n"]


def test_vpn_runtime_takes_egress_watch_as_an_entry_point(monkeypatch):
    monkeypatch.setattr(rt, "egress_watch_command", lambda stdin, out, dns=False, tls=False, dns_local=False:
                        7 + dns + 10 * tls + 100 * dns_local)
    assert rt.main(["egress-watch"]) == 7
    assert rt.main(["egress-watch", "--dns-gate"]) == 8, "a session server's watch carries the DNS stub"
    assert rt.main(["egress-watch", "--dns-gate", "--tls-check"]) == 18, "and the TLS name check's relay where it is on"
    assert rt.main(["egress-watch", "--dns-gate", "--dns-local"]) == 108, "behind a VPN: the stub on 127.0.0.1 alone"


# --- the launcher's watch of a connection ----------------------------------------------------------------------------

class FakeWatcher:
    """egress-watch as a process: says watching, answers each release line, says what REFUSED holds."""

    def __init__(self, refused=(), answer=None):
        self.lines, self.written, self.answer = queue.Queue(), [], answer
        self.lines.put(json.dumps({"watching": True}) + "\n")
        for element in refused:
            self.lines.put(json.dumps({"refused": list(element)}) + "\n")
        self.stdout = iter(self.lines.get, None)
        self.stdin = self
        self.returncode = None

    def write(self, text):
        message = json.loads(text)
        ident = {"id": message.pop("id")} if "id" in message else {}  # (its answer repeats the request's number)
        self.written.append(message)
        self.lines.put(json.dumps({**(self.answer or {"released": message["release"]}), **ident}) + "\n")

    def flush(self):
        pass

    def close(self):
        self.lines.put(None)

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


def config_in(tmp_path, kind="targets", **extra):
    return {"kind": kind, "hosts": [], "allow_private": [], "allow_tcp": [], "server": "frida.1234abcd",
            "log": str(tmp_path / "egress-refused.jsonl"), "released": str(tmp_path / "egress-released.json"),
            **extra}


def test_the_watch_logs_each_refusal_with_why_and_the_command_that_releases_it(tmp_path, capsys):
    fake = FakeWatcher(refused=[("192.168.1.33", "tcp", 27042), ("169.254.169.254", "tcp", 80),
                                ("169.254.1.1", "udp", 53), ("1.1.1.1", "udp", 443)])
    watch = eg.Watch.started(config_in(tmp_path), ["egress-watch"], popen=lambda command, **o: fake, own=[])
    watch.close()
    records = [json.loads(line) for line in (tmp_path / "egress-refused.jsonl").read_text().splitlines()]
    assert [record["address"] for record in records] == ["192.168.1.33", "169.254.169.254", "169.254.1.1", "1.1.1.1"]
    first, metadata, dns, udp = records
    assert first["server"] == "frida.1234abcd" and first["kind"] == "targets" and "local network" in first["why"]
    assert first["release"] == "sandbox-ai mcp allow frida --allow-tcp 192.168.1.33:27042"
    assert "metadata" in metadata["why"] and metadata["release"] is None, "never released"
    assert "DNS" in dns["why"] and "--allow-host NAME:PORT" in dns["release"]
    assert "not released" in udp["why"] and udp["release"] == "sandbox-ai mcp allow frida --allow-private 1.1.1.1/32"
    assert oct((tmp_path / "egress-refused.jsonl").stat().st_mode & 0o777) == "0o600"
    err = capsys.readouterr().err
    assert "frida.1234abcd: refused 192.168.1.33:27042/tcp - your local network" in err
    assert "release it: sandbox-ai mcp allow frida --allow-tcp 192.168.1.33:27042" in err


@pytest.mark.parametrize("kind, address, why", [
    ("internet", "10.0.0.5", "local network"), ("internet", "198.51.99.4", "this host"),
    ("hosts", "1.1.1.1", "catalog entry's hosts"), ("lan", "169.254.170.2", "metadata")])
def test_each_kind_says_why_it_refused(kind, address, why):
    record = eg.refusal({"kind": kind, "server": "web"}, address, "tcp", 443, own=["198.51.99.4"])
    assert why in record["why"]


def test_what_you_release_while_it_runs_is_opened_and_its_names_pinned(tmp_path):
    hosts = tmp_path / "egress-hosts"
    hosts.write_text("127.0.0.1\tlocalhost\n")
    (tmp_path / "egress-released.json").write_text(json.dumps({"allow_tcp": ["192.168.1.33:27042"]}))
    fake = FakeWatcher()
    config = config_in(tmp_path, hosts_file=str(hosts))
    lookup = lambda name, port: {"gitea.lan.example": ["192.168.1.10", "169.254.169.254"]}.get(name, [])  # noqa: E731
    watch = eg.Watch.started(config, ["egress-watch"], popen=lambda command, **o: fake, lookup=lookup, own=[],
                             every=3600)
    assert fake.written == [{"release": {"allow_tcp": ["192.168.1.33:27042"], "allow_private": [], "pins": []}}], \
        "what was released before the connection is open before the server runs"
    (tmp_path / "egress-released.json").write_text(json.dumps({"allow_tcp": ["192.168.1.33:27042"],
                                                               "allow_hosts": ["gitea.lan.example:3000"]}))
    assert watch.release() is True
    assert fake.written[-1] == {"release": {"allow_tcp": [], "allow_private": [], "pins": [["192.168.1.10", 3000]]}}
    assert hosts.read_text().endswith("192.168.1.10\tgitea.lan.example\n"), "appended in place, no metadata"
    assert watch.release() is False, "nothing new: nothing sent"
    watch.close()


def test_a_release_the_watch_refuses_is_said_and_tried_again(tmp_path, capsys):
    (tmp_path / "egress-released.json").write_text(json.dumps({"allow_tcp": ["192.168.1.33:27042"]}))
    fake = FakeWatcher(answer={"problem": "nft refused the release"})
    watch = eg.Watch.started(config_in(tmp_path), ["egress-watch"], popen=lambda command, **o: fake, own=[],
                             every=3600)
    assert "was not opened: nft refused the release" in capsys.readouterr().err
    assert watch.release() is False and len(fake.written) == 2, "not marked as opened: asked again"
    watch.close()


def test_a_watch_that_does_not_start_leaves_the_rules_and_says_so(tmp_path, capsys):
    def broken(command, **options):
        raise OSError("no python3")
    assert eg.Watch.started(config_in(tmp_path), ["egress-watch"], popen=broken) is None
    assert "not logged for this connection" in capsys.readouterr().err


def test_read_released_keeps_only_valid_values(tmp_path):
    path = tmp_path / "released.json"
    path.write_text(json.dumps({"allow_tcp": ["10.0.0.1:22", "bad"], "allow_private": ["10.0.0.0/8", 7],
                                "allow_hosts": ["a.example.org:443", "nohost"], "other": ["x"]}))
    assert eg.read_released(path) == {"allow_tcp": ["10.0.0.1:22"], "allow_private": ["10.0.0.0/8"],
                                      "allow_hosts": ["a.example.org:443"]}
    path.write_text("[")
    assert eg.read_released(path) == {}


# --- the guard: a targets connection ----------------------------------------------------------------------------------

class GuardPodman(FakePodman):
    def __init__(self, **options):
        super().__init__(**options)
        self.watcher = FakeWatcher()
        self.popened = []

    def popen(self, command, **options):
        self.popened.append(command)
        if command[-1] == "egress-watch":
            self.calls.append(["watch"])
            return self.watcher
        return super().popen(command)


def test_a_targets_connection_is_watched_before_the_server_starts(tmp_path):
    fake = GuardPodman()
    hosts = tmp_path / "egress-hosts"
    config = {**config_in(tmp_path, hosts=["gitea.lan.example:3000"], allow_tcp=["192.168.1.33:27042"],
                          hosts_file=str(hosts)), "network": PASTA}
    with pytest.raises(ValueError, match="targets server's run line must mount its /etc/hosts"):
        eg.guard(config, run_line(), run=fake.run, popen=fake.popen, own=[], read=lambda path: "")
    fake = GuardPodman()
    command = run_line(f"--volume={hosts}:/etc/hosts:ro")
    assert eg.guard(config, command, run=fake.run, popen=fake.popen, own=[], read=lambda path: "",
                    lookup=lambda name, port: ["192.168.1.10"]) == 0
    assert fake.words() == ["create", "init", "inspect", "unshare", "unshare", "watch", "start", "rm"]
    watched = fake.popened[0]
    assert watched[:2] == ["podman", "unshare"] and os.path.basename(watched[2]) == "nsenter" and watched[3] == "--net=/run/user/1000/netns/netns-1"
    assert watched[-2:] == [str(SANDBOX / "vpn_runtime.py"), "egress-watch"]
    assert verdict(fake.loaded, "192.168.1.10", "tcp", 3000) == "accept"
    assert verdict(fake.loaded, "192.168.1.33", "tcp", 27042) == "accept"
    assert verdict(fake.loaded, "192.168.1.1", "tcp", 80) == "reject"
    assert "192.168.1.10\tgitea.lan.example" in hosts.read_text()


# --- mcp.py: the mode in definitions, plans, notes ---------------------------------------------------------------------

@pytest.fixture()
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "rt"))
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()
    return tmp_path


def test_a_definition_takes_targets_and_names_only_for_targets(home):
    definition = {"image": IMAGE, "network": "targets", "allow_hosts": ["gitea.example.org:443"],
                  "allow_tcp": ["192.168.1.33:27042"]}
    assert m.validated_image(definition, "t") == definition
    assert m.validated_image({"image": IMAGE, "network": "targets"}, "t")["network"] == "targets"
    for bad, why in (({"network": "full", "allow_hosts": ["a.example.org:443"]}, "only a targets server"),
                     ({"network": "targets", "allow_hosts": ["nohost"]}, "NAME:PORT"),
                     ({"network": "targets", "allow_hosts": "a.example.org:443"}, "list")):
        with pytest.raises(ValueError, match=why):
            m.validated_image({"image": IMAGE, **bad}, "t")
    assert "targets" in m.NETWORKS and m.network_word("targets") == "targets"
    assert "targets" in m.NetworkChoices(m.NETWORK_WORDS.values())
    assert m.network_label(definition) == "targets (gitea.example.org:443, 192.168.1.33:27042)"
    assert m.network_label({"network": "targets"}) == "targets (nothing released yet)"


def test_a_targets_server_with_nothing_released_is_told_how(home):
    note = m.egress_note("frida", {"image": IMAGE, "network": "targets"})
    assert "reaches nothing yet" in note and "sandbox-ai mcp set frida --allow-tcp IP:PORT" in note
    assert "sandbox-ai mcp allow frida" in note
    assert m.egress_note("frida", {"image": IMAGE, "network": "targets", "allow_tcp": ["10.0.0.1:1"]}) is None
    full = m.egress_note("frida", {"image": IMAGE, "network": "full", "source": "mcp:frida"})
    assert "sandbox-ai mcp set frida --network targets" in full, "an older definition of an own-target server"
    assert m.egress_note("web", {"image": IMAGE, "network": "full", "source": "mcp:web-fetch"}) is None


def test_the_plan_of_a_targets_server_pins_its_names_and_mounts_its_hosts_file(home):
    plan = m.server_network("gitea", {"image": IMAGE, "network": "targets", "allow_hosts": ["gitea.example.org:443"],
                                      "allow_tcp": ["10.0.0.7:3000"]})
    assert plan["reaches"] and plan["egress"]["kind"] == "targets"
    assert plan["egress"]["hosts"] == ["gitea.example.org:443"] and plan["egress"]["allow_tcp"] == ["10.0.0.7:3000"]
    command = m.connection_command(plan)
    assert eg.decoded(command[4]) == plan["egress"]
    assert f"--volume={m.state_dir('gitea') / 'egress-hosts'}:/etc/hosts:ro" in command
    assert f"--network={l.POD_NETWORK}" in command


def entry(ident="mcp:frida", **extra):
    return {"id": ident, "name": ident.rpartition(":")[2], "kind": "oci", "image": "ghcr.io/x/frida",
            "digest": "sha256:" + "a" * 64, "network": "full", "env": [], "mounts": [], **extra}


def test_an_own_target_entry_is_added_with_the_network_targets(home):
    for found in (entry(), entry("hub:mine", targets={"note": "Open it: --allow-tcp IP:PORT"})):
        definition = m.definition_from_entry(found)
        assert definition["network"] == "targets", found["id"]
    assert m.definition_from_entry(entry("mcp:web-fetch"))["network"] == "full"
    assert m.definition_from_entry(entry(), network="egress-all")["network"] == "full", "what you give wins"
    named = m.definition_from_entry(entry("mcp:gitea"), allow_hosts=["gitea.example.org:443"])
    assert named["allow_hosts"] == ["gitea.example.org:443"]
    with pytest.raises(ValueError, match="--allow-host names a target of a server with --network targets"):
        m.definition_from_entry(entry("mcp:web-fetch"), allow_hosts=["a.example.org:443"])
    assert {"mcp:frida", "mcp:burp", "mcp:gitea", "mcp:grafana", "mcp:kubernetes", "mcp:imap"} == \
        set(m.OWN_TARGET_SERVERS)
    lines = m.network_said("x", m.definition_from_entry(entry("hub:mine", targets={"note": "Open it: --allow-tcp"})),
                           entry("hub:mine", targets={"note": "Open it: --allow-tcp"}))
    assert any("reaches only the targets you release for it (its target is your own): none yet" in line
               for line in lines)
    assert any("Open it: --allow-tcp" in line for line in lines), "the entry's note says how"


def test_mcp_set_takes_targets_and_names(home):
    m.write_definition("gitea", {"image": IMAGE, "network": "full", "source": "mcp:gitea"})
    old, new = m.set_definition("gitea", {"network": "targets", "allow_hosts": ["gitea.example.org:443"]})
    assert new["network"] == "targets" and new["allow_hosts"] == ["gitea.example.org:443"]
    m.write_definition("gitea", new)
    _, back = m.set_definition("gitea", {"network": "full"})
    assert "allow_hosts" not in back, "names you released are a targets server's alone"


# --- linked servers (--mcp-service) ------------------------------------------------------------------------------------

def test_a_linked_server_reaches_the_link_and_its_released_targets_only():
    own = {"image": IMAGE, "network": "full", "allow_tcp": ["192.168.1.33:27042"]}
    linked = m.linked_network(own)
    assert linked["network"] == "targets" and linked["allow_tcp"] == ["192.168.1.33:27042"]
    assert m.linked_network({"image": IMAGE, "network": "allowlist", "hosts": ["a.example.org:443"]}) == \
        {"image": IMAGE, "network": "targets"}, "an allowlist's hosts are no target you released"
    assert m.linked_network({"image": IMAGE, "network": "lan"})["network"] == "targets"
    assert m.linked_network({"image": IMAGE, "network": "none"}) == {"image": IMAGE, "network": "none"}
    high = m.linked_network({**own, "allow_private": ["10.0.0.0/8"]}, "high")
    assert high == {"image": IMAGE, "network": "none"}, "the mode high: the link alone"
    text = m.link_network_text("frida", own)
    assert "targets (192.168.1.33:27042)" in text and "its own egress-all stays for its other starts" in text
    assert "the security mode high: the link alone" in m.link_network_text("frida", own, "high")


# --- sandbox-ai mcp allow: a target released while the server runs -----------------------------------------------------

@pytest.fixture()
def running(home, monkeypatch):
    m.write_definition("frida", {"image": IMAGE, "network": "targets", "source": "mcp:frida"})
    monkeypatch.setattr(m, "instances", lambda name, include_stopped=False: ["frida", "frida.1234abcd"])
    for instance in ("frida", "frida.1234abcd"):
        m.state_dir(instance).mkdir(parents=True, exist_ok=True)
    return home


def run_record(mode, servers=("frida",)):
    return {"run": "claude-1", "mcp_servers": list(servers), "mode": {"name": mode, "refuses": [
        "--allow-tcp", "--allow-net", "--allow-host"] if mode in ("high", "paranoid") else []}}


def test_mcp_allow_releases_for_every_running_instance(running):
    said = []
    result = m.allow_running("frida", {"allow_tcp": ["192.168.1.33:27042"]}, out=said.append,
                             runs={"claude-1": run_record("medium")})
    assert result["instances"] == ["frida", "frida.1234abcd"] and not result["kept"]
    for instance in ("frida", "frida.1234abcd"):
        path = m.state_dir(instance) / "egress-released.json"
        assert json.loads(path.read_text()) == {"allow_tcp": ["192.168.1.33:27042"]}
        assert oct(path.stat().st_mode & 0o777) == "0o600"
    m.allow_running("frida", {"allow_hosts": ["dev.example.org:443"]}, out=said.append, runs={})
    assert m.released_of("frida") == {"allow_tcp": ["192.168.1.33:27042"], "allow_hosts": ["dev.example.org:443"]}
    assert "reaches 192.168.1.33:27042 now" in said[0] and "until it stops" in said[0]
    assert "allow_tcp" not in m.read_config()[1]["frida"], "not kept without --keep"


def test_mcp_allow_keep_writes_the_definition_too(running):
    m.allow_running("frida", {"allow_tcp": ["192.168.1.33:27042"]}, keep=True, out=lambda text: None, runs={})
    assert m.read_config()[1]["frida"]["allow_tcp"] == ["192.168.1.33:27042"]
    m.allow_running("frida", {"allow_tcp": ["10.0.0.2:22"]}, keep=True, out=lambda text: None, runs={})
    assert m.read_config()[1]["frida"]["allow_tcp"] == ["192.168.1.33:27042", "10.0.0.2:22"], "added, never replaced"


@pytest.mark.parametrize("mode", ["high", "paranoid"])
def test_mcp_allow_is_refused_while_a_start_it_serves_runs_in_a_strict_mode(running, mode):
    with pytest.raises(ValueError, match=f"security mode {mode}: nothing is opened there while it runs"):
        m.allow_running("frida", {"allow_tcp": ["192.168.1.33:27042"]}, out=lambda text: None,
                        runs={"claude-1": run_record(mode)})
    assert not (m.state_dir("frida") / "egress-released.json").exists()
    m.allow_running("frida", {"allow_tcp": ["192.168.1.33:27042"]}, out=lambda text: None,
                    runs={"claude-1": run_record(mode, servers=("other",))})  # (a start it does not serve)


@pytest.mark.parametrize("wanted, why", [
    ({}, "give what to release"),
    # (a metadata service in another notation or as a network: released since 0.2.90, the user's decision 2026-12-28 -
    # three refusals here before; test_mcp_metadata_exact.py)
    ({"allow_private": ["0.0.0.0/0"]}, "every address"),
    ({"allow_private": ["::ffff:0:0/96"]}, "every address"),
    ({"allow_hosts": ["nohost"]}, "NAME:PORT"),
])
def test_mcp_allow_refuses_what_is_never_released(running, wanted, why):
    with pytest.raises(ValueError, match=why):
        m.allow_running("frida", wanted, out=lambda text: None, runs={})


def test_mcp_allow_says_where_another_server_is_opened(home, monkeypatch):
    # (a command server's own sandbox opens it itself - its net allow run, not named to type: dead-end r9 s5a)
    ran = []
    monkeypatch.setattr(l.FIXES, "run_one", lambda command, terminal=False: ran.append(command) or
                        (1, ["sandbox-ai net: no start named mcp-demo"]))
    with pytest.raises(ValueError, match="its sandbox mcp-demo did not open it: .*no start named mcp-demo"):
        m.allow_running("demo", {"allow_tcp": ["10.0.0.1:1"]}, runs={})
    assert ran == [["sandbox-ai", "net", "allow", "mcp-demo", "--allow-tcp", "10.0.0.1:1"]]
    with pytest.raises(ValueError, match="only a server of yours keeps what you release"):  # (built in: R30)
        m.allow_running("demo", {"allow_tcp": ["10.0.0.1:1"]}, keep=True, runs={})
    m.write_definition("calc", {"image": IMAGE, "network": "none"})
    with pytest.raises(ValueError, match="offline"):
        m.allow_running("calc", {"allow_tcp": ["10.0.0.1:1"]}, runs={})
    m.write_definition("frida", {"image": IMAGE, "network": "targets"})
    monkeypatch.setattr(m, "instances", lambda name, include_stopped=False: [])
    with pytest.raises(ValueError, match="does not run"):
        m.allow_running("frida", {"allow_tcp": ["10.0.0.1:1"]}, runs={})


def test_mcp_show_lists_what_was_released_and_refused(running, capsys):
    m.allow_running("frida", {"allow_tcp": ["192.168.1.33:27042"]}, out=lambda text: None, runs={})
    eg.write_refusal(m.state_dir("frida.1234abcd") / "egress-refused.jsonl",
                     eg.refusal({"kind": "targets", "server": "frida.1234abcd"}, "192.168.1.40", "tcp", 5037))
    records = m.refused_records("frida")
    assert [record["address"] for record in records] == ["192.168.1.40"]
    m.show("frida")
    out = capsys.readouterr().out
    assert "released while frida runs: 192.168.1.33:27042" in " ".join(out.split())  # (its fields aligned)
    assert "192.168.1.40:5037/tcp" in out and "sandbox-ai mcp allow frida --allow-tcp 192.168.1.40:5037" in out
    assert m.cli(["list"]) == 0
    listed = " ".join(capsys.readouterr().out.split())  # (its notes wrapped at the terminal's width)
    assert "frida: its network rules refused 192.168.1.40:5037/tcp" in listed
    assert "release it: sandbox-ai mcp allow frida --allow-tcp 192.168.1.40:5037" in listed


def test_the_cli_parses_mcp_allow():
    a = m.parser().parse_args(["allow", "frida", "--allow-tcp", "192.168.1.33:27042,10.0.0.2:22", "-ah",
                               "gitea.example.org:443", "--keep"])
    assert a.allow_tcp == ["192.168.1.33:27042", "10.0.0.2:22"] and a.allow_host == ["gitea.example.org:443"]
    assert a.keep and a.allow_private == []
    for command in ("add", "set"):
        assert m.parser().parse_args([command, "x", "--allow-host", "a.example.org:443"]).allow_host == \
            ["a.example.org:443"]


def test_mcp_allow_end_to_end_names_what_it_needs(home):
    env = {**os.environ, "XDG_STATE_HOME": str(home / "state"), "XDG_CONFIG_HOME": str(home / "cfg"),
           "XDG_RUNTIME_DIR": str(home / "rt")}
    done = subprocess.run([str(ROOT / "sandbox-ai"), "mcp", "allow", "nosuch", "--allow-tcp", "10.0.0.1:1"],
                          capture_output=True, text=True, env=env, timeout=120)
    assert done.returncode != 0 and "no MCP server nosuch" in done.stderr


# --- sandbox-ai logs: the refusals of the servers ------------------------------------------------------------------------

def test_sandbox_ai_logs_shows_the_servers_refusals(home):
    logs = load("sandbox_logs_targets_test", "logs.py")
    folder = home / "state" / "sandbox-ai" / "mcp" / "frida.1234abcd"
    folder.mkdir(parents=True)
    eg.write_refusal(folder / "egress-refused.jsonl",
                     eg.refusal({"kind": "targets", "server": "frida.1234abcd"}, "192.168.1.40", "tcp", 5037))
    found = logs.mcp_refused()
    assert found["frida"]["count"] == 1 and found["frida"]["newest"][0]["address"] == "192.168.1.40"
    out = []
    logs.report({"directory": "/d", "older_lines_skipped": 0, "denied": 0, "file_events": 0, "file_errors": [],
                 "mcp_refused": found}, out=out.append)
    assert any("MCP frida: 1 connection(s) refused by its network rules" in line for line in out)
    assert any("release it: sandbox-ai mcp allow frida --allow-tcp 192.168.1.40:5037" in line for line in out)


# --- the preset android-debugging: kvm is /dev/kvm by default ------------------------------------------------------------

presets = load("sandbox_presets_targets_test", "presets.py")
LINK = "frida:FRIDA_ADB_SERVER=android-emulator:5039"


def test_android_debugging_takes_dev_kvm_by_default_and_warns_when_it_is_empty(tmp_path, monkeypatch):
    debugging = presets.load("android-debugging")
    spec = debugging["values"]["kvm"]
    assert spec["default"] == "/dev/kvm" and spec["optional"] and "no emulator can start" in spec["empty"]
    assert "Empty: no emulator can start" in spec["hint"], "the app's and the web's forms show the hint"
    folders = {"apks": str(tmp_path / "apks"), "out": str(tmp_path / "out")}
    real = os.path.lexists
    monkeypatch.setattr(presets.os.path, "lexists", lambda path: True if path == "/dev/kvm" else real(path))
    options = presets.expand(debugging, folders, extras=False)
    assert "android-emulator:device=/dev/kvm" in options, "the default: the emulator with /dev/kvm"
    assert options[options.index("--mcp-service") + 1] == LINK
    notes = []
    values = presets.resolved_values(debugging, {**folders, "kvm": ""}, notes)
    assert "kvm" not in values
    assert notes == ["preset android-debugging: kvm is empty: " + spec["empty"]]
    options = presets.expand(debugging, {**folders, "kvm": ""}, extras=False)
    assert "--mcp-service" not in options and not any("android-emulator" in str(o) for o in options)


def test_a_host_without_dev_kvm_starts_without_the_emulator_and_says_how(tmp_path, monkeypatch):
    debugging = presets.load("android-debugging")
    real = os.path.lexists
    monkeypatch.setattr(presets.os.path, "lexists", lambda path: False if path == "/dev/kvm" else real(path))
    notes = []
    folders = {"apks": str(tmp_path / "apks"), "out": str(tmp_path / "out")}
    values = presets.resolved_values(debugging, folders, notes)
    assert "kvm" not in values, "never a failure: left out"
    assert len(notes) == 1 and "/dev/kvm does not exist here, left out: no emulator can start then" in notes[0]
    assert "--preset-value kvm=" in notes[0], "the value that starts it without the emulator"
    assert "--mcp-service" not in presets.expand(debugging, folders, extras=False)


def test_a_preset_value_may_say_what_is_lost_without_it():
    base = {"format": "sandbox-ai preset", "version": 1, "id": "x", "title": "X", "description": "x",
            "options": ["--service", "a:device={d}"]}
    good = {**base, "values": {"d": {"label": "d", "kind": "device", "optional": True, "empty": "no a"}}}
    assert not [p for p in presets.problems(good, "x") if "value 'd'" in p]
    bad = {**base, "values": {"d": {"label": "d", "kind": "device", "empty": "no a"}}}
    assert any("value 'd'" in p for p in presets.problems(bad, "x")), "only an optional value can be empty"


def test_mcp_list_tells_an_older_egress_all_own_target_server_to_switch(home):
    """A definition added before 0.2.25 keeps egress-all (it may reach a public target the human did not release by
    name); mcp list and doctor say how to switch - from the catalog as it was last read here (cached_entry), whatever
    the server's own name."""
    signed = {"_catalog": "https://example.org/catalog.json", "_signature": {"state": "good"}}
    m.remember_catalog_env([("c0", {**entry("hub:mine", targets={"note": "Open it: --allow-tcp"}), **signed})])
    definition = {"image": IMAGE, "network": "full", "source": "hub:mine", "catalog": signed["_catalog"]}
    assert m.cached_entry(definition)["targets"] == {"note": "Open it: --allow-tcp"}
    note = m.egress_note("mine", definition, m.cached_entry(definition))
    assert "sandbox-ai mcp set mine --network targets" in note


def test_the_mode_high_names_the_value_that_starts_android_debugging_without_its_emulator():
    """kvm is /dev/kvm by default now, and the mode high takes no device of a service: the refusal says how to start
    without the emulator."""
    services = load("sandbox_services_targets_test", "services.py")
    a = types.SimpleNamespace(mode="high")
    with pytest.raises(ValueError, match="--preset-value kvm= leaves the emulator out"):
        services.service_devices(a, None, {"name": "android-emulator", "devices": ["/dev/kvm"]})


# --- a CDN's moving addresses: a refused address its name has now is re-pinned (address-by-name.md) -----------------

def logged(path):
    return path.read_text().splitlines() if path.exists() else []


def wait_for(condition, seconds=5.0):
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.02)
    return condition()


@pytest.mark.parametrize("kind, address, opened", [
    ("hosts", "151.101.1.7", True),  # an address of its name now: re-pinned
    ("hosts", "10.0.0.7", False),  # a "hosts" server never gets a private answer, whatever the resolver says
    ("targets", "192.168.1.40", True),  # a name you released for it: answers in your network too
    ("targets", "169.254.169.254", False),  # never a metadata service
])
def test_a_refused_address_its_name_has_now_is_repinned(tmp_path, capsys, kind, address, opened):
    fake = FakeWatcher(refused=[(address, "tcp", 443)])
    looked = []

    def lookup(name, port):
        looked.append((name, port))
        return [address] if name == "api.cdn.example" else []
    config = config_in(tmp_path, kind=kind, hosts=["api.cdn.example:443", "other.example:8443"])
    watch = eg.Watch.started(config, ["egress-watch"], popen=lambda command, **o: fake, lookup=lookup, own=[],
                             every=3600)
    try:
        if opened:
            assert wait_for(lambda: any(w["release"]["pins"] for w in fake.written))
            assert fake.written[-1] == {"release": {"allow_tcp": [], "allow_private": [], "pins": [[address, 443]]}}
            records = [json.loads(line) for line in (tmp_path / "egress-refused.jsonl").read_text().splitlines()]
            assert records[0]["address"] == address and "repinned" not in records[0]  # refused first, logged
            assert wait_for(lambda: len(logged(tmp_path / "egress-refused.jsonl")) == 2)
            records = [json.loads(line) for line in (tmp_path / "egress-refused.jsonl").read_text().splitlines()]
            assert records[1]["repinned"] == "api.cdn.example" and "re-pinned" in records[1]["why"]
            assert "is an address of api.cdn.example now" in capsys.readouterr().err
        else:
            time.sleep(0.3)
            assert not any(w["release"]["pins"] for w in fake.written)
        assert ("other.example", 8443) not in looked, "only the names for the refused port are looked up"
    finally:
        watch.close()


def test_a_refusal_no_thread_is_to_be_had_for_does_not_end_the_watchs_reader(tmp_path, monkeypatch):
    """A server connects to as many addresses as it likes, and each refusal's re-pin is a thread of the launcher: where
    none could be started the reader ended with the RuntimeError - no later refusal was logged, no lookup or TLS check
    of the server answered any more (review 0.2.81 b)."""
    fake = FakeWatcher(refused=[("151.101.1.7", "tcp", 443), ("151.101.1.8", "tcp", 443)])
    real = threading.Thread

    def thread(*args, **kwargs):
        if kwargs.get("name") == "egress-ask":  # (the one thread that judges refusals: re-pins too)
            raise RuntimeError("can't start new thread")
        return real(*args, **kwargs)
    monkeypatch.setattr(eg.threading, "Thread", thread)
    watch = eg.Watch.started(config_in(tmp_path, kind="hosts", hosts=["api.cdn.example:443"]), ["egress-watch"],
                             popen=lambda command, **o: fake, lookup=lambda name, port: [], own=[], every=3600)
    try:
        assert wait_for(lambda: len(logged(tmp_path / "egress-refused.jsonl")) == 2), "the reader went on"
    finally:
        watch.close()


def test_an_address_no_name_has_stays_refused_and_lookups_are_kept(tmp_path):
    fake = FakeWatcher(refused=[("151.101.1.7", "tcp", 443), ("151.101.1.8", "tcp", 443), ("151.101.1.9", "udp", 443)])
    looked = []
    config = config_in(tmp_path, kind="hosts", hosts=["api.cdn.example:443"])
    watch = eg.Watch.started(config, ["egress-watch"], popen=lambda command, **o: fake,
                             lookup=lambda name, port: looked.append(name) or ["151.101.9.9"], own=[], every=3600)
    try:
        assert wait_for(lambda: len(logged(tmp_path / "egress-refused.jsonl")) == 3)
        time.sleep(0.3)
        assert not any(w["release"]["pins"] for w in fake.written)
        assert len(looked) == 1, "looked up once for both (kept a few seconds); never for UDP"
    finally:
        watch.close()
    assert eg.Watch(config_in(tmp_path, kind="internet"), fake).repin("151.101.1.7", 443) is None
