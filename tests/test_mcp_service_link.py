"""An MCP server of a start reaches exactly one port of one service of that start (--mcp-service, 0.2.21;
docs/design/mcp-service-link.md). Held here without Podman, a kernel namespace or KVM:

  - the option: its form, one link per server, the variable it sets (never a code variable, a secret's name or one
    sandbox-ai sets), the human's own value of that variable winning;
  - the start's checks: the server is one of the start's image servers, the service and its port are the start's,
    the mode paranoid refuses it (high allows it: the link alone), a server behind a VPN is refused, a probe or an MCP server's sandbox too;
  - the instance: one of the run's own (never shared with another start), stopped when the run ends;
  - each connection: through mcp_egress.py's guard (a server without network too), the service's container found by
    its labels and checked, the forwarder ready before the server starts, removed afterwards;
  - the forwarder: what listens on the port must be the service's own, the service must still run, at most
    MAX_CONNECTIONS at once, bytes copied both ways (real sockets on this host's loopback, namespaces faked);
  - the presets: android-debugging links frida to the emulator's adb server when the emulator is given, and a link
    whose service a preset left out goes with it.
What only a live run proves (pasta, podman unshare entering both namespaces, the pidfd under rootless Podman, frida
reading ANDROID_ADB_SERVER_ADDRESS): scripts/live_check.sh frida-emulator-live."""
import importlib.util
import json
import os
from pathlib import Path
import re
import select
import socket
import subprocess
import sys
import threading
import types

import pytest
from docs_text import docs  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("agent_sandbox_service_link_test", "agent_sandbox.py")
m = load("sandbox_mcp_service_link_test", "mcp.py")
link = load("sandbox_mcp_link_test", "mcp_link.py")
eg = load("sandbox_mcp_egress_link_test", "mcp_egress.py")
DIGEST = "sha256:" + "a" * 64
IMAGE = f"ghcr.io/c0decave/sandbox-ai-mcp-frida@{DIGEST}"
FRIDA = {"image": IMAGE, "network": "full", "source": "mcp:frida"}
SERVICE_ID = "5" * 64
SERVER_ID = "4" * 64
LINK = "frida:FRIDA_ADB_SERVER=android-emulator:5039"


@pytest.fixture(params=["happy", "sad", "edge"])
def scenario(request):
    return request.param


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for key in ("XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
        monkeypatch.setenv(key, str(tmp_path / key.lower()))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.delenv("FRIDA_ADB_SERVER", raising=False)
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()
    monkeypatch.setattr(m, "image_present", lambda image, run=None: True)
    monkeypatch.setattr(s, "load_mcp_module", lambda: m)


def write_servers(servers):
    m.config_file().parent.mkdir(parents=True, exist_ok=True)
    m.config_file().write_text(json.dumps(servers))


def start(tmp_path, *options, run="claude-abcd1234"):
    a = s.parse_args(["claude", "--workspace", str(tmp_path), *options])
    a.run_id = run
    return a


# --- the option ------------------------------------------------------------------------------------------------------

def test_parse_start_service(scenario):
    if scenario == "happy":
        assert m.parse_start_service(LINK) == ("frida", "FRIDA_ADB_SERVER", "android-emulator", 5039)
        assert m.parse_start_service("db-ui:DATABASE_ADDR=db:5432") == ("db-ui", "DATABASE_ADDR", "db", 5432)
    elif scenario == "sad":
        for value in ("frida", "frida:FRIDA_ADB_SERVER", "frida:FRIDA_ADB_SERVER=adb", "frida:=adb:5038",
                      "frida:FRIDA_ADB_SERVER=adb:0", "frida:FRIDA_ADB_SERVER=adb:70000", "fr ida:X=adb:5038",
                      "frida:X=Adb:5038", "frida:X=adb:50a"):
            with pytest.raises(ValueError, match="--mcp-service"):
                m.parse_start_service(value)
    else:  # what the variable may not be: a code variable, a secret's name, one sandbox-ai sets
        for variable, why in (("LD_PRELOAD", "changes what code runs"), ("PATH", "changes what code runs"),
                              ("ADB_TOKEN", "name of a secret"), ("SANDBOX_AI_MCP_NAME", "sets this variable")):
            with pytest.raises(ValueError, match=why):
                m.parse_start_service(f"frida:{variable}=adb:5038")


def test_start_links(scenario, tmp_path):
    if scenario == "happy":
        a = start(tmp_path, "--mcp", "frida", "--mcp-service", LINK)
        assert m.start_links(a) == {"frida": {"variable": "FRIDA_ADB_SERVER", "service": "android-emulator",
                                              "port": 5039}}
        assert m.link_address(5039) == "127.0.0.1:5039"
    elif scenario == "sad":  # one link per server: exactly one port of one service
        a = start(tmp_path, "--mcp", "frida", "--mcp-service", LINK, "--mcp-service", "frida:OTHER=adb:5038")
        with pytest.raises(ValueError, match="one link per server"):
            m.start_links(a)
    else:  # none: nothing; the same link twice is one
        assert m.start_links(start(tmp_path)) == {}
        a = start(tmp_path, "--mcp", "frida", "--mcp-service", LINK, "--mcp-service", LINK)
        assert list(m.start_links(a)) == ["frida"]


# --- the definition and the instance ---------------------------------------------------------------------------------

def test_linked_definition_and_instance(scenario, tmp_path):
    write_servers({"frida": FRIDA})
    if scenario == "happy":
        a = start(tmp_path, "--mcp", "frida", "--mcp-service", LINK)
        instance, definition, digest = m.start_definition("frida", a)
        assert definition["env_values"]["FRIDA_ADB_SERVER"] == "127.0.0.1:5039"
        assert definition["service_link"] == {"service": "android-emulator", "port": 5039,
                                              "variable": "FRIDA_ADB_SERVER", "run": "claude-abcd1234"}
        # The run's own instance: another run (the same options) never gets the same one.
        assert re.fullmatch(r"frida\.[0-9a-f]{8}", instance)
        other = m.start_definition("frida", start(tmp_path, "--mcp", "frida", "--mcp-service", LINK,
                                                  run="claude-ffff0000"))[0]
        assert other != instance and m.start_definition("frida", start(tmp_path, "--mcp", "frida"))[0] == "frida"
        assert m.start_instance("frida", a)[0] == instance
    elif scenario == "sad":  # the human's own value of the variable wins: no link then (said)
        a = start(tmp_path, "--mcp", "frida", "--mcp-service", LINK, "--mcp-env",
                  "frida:FRIDA_ADB_SERVER=192.168.1.10:5037")
        definition, found, note = m.linked("frida", a, m.start_definition("frida", a)[1])
        assert found is None and "service_link" not in definition
        assert "FRIDA_ADB_SERVER" in note and "not made" in note
        write_servers({"frida": {**FRIDA, "env_values": {"FRIDA_ADB_SERVER": "192.168.1.10:5037"}}})
        a = start(tmp_path, "--mcp", "frida", "--mcp-service", LINK)
        assert "service_link" not in m.start_definition("frida", a)[1]
    else:  # a definition that is not checked for a link: refused when it is not well formed
        bad = {**FRIDA, "service_link": {"service": "Adb", "port": 5038, "variable": "X", "run": "r"}}
        with pytest.raises(ValueError, match="service_link"):
            m.validated_image(bad, "MCP server frida")
        good = {**FRIDA, "service_link": {"service": "adb", "port": 5038, "variable": "X", "run": "claude-1"}}
        assert m.validated_image(good, "MCP server frida")["service_link"]["port"] == 5038


def test_link_problems(scenario, tmp_path):
    write_servers({"frida": FRIDA, "demo2": {"command": ["true"]}, "offline": {"image": IMAGE, "network": "none"},
                   "bwrap-only": {"rootfs": {"path": str(m.rootfs_module().rootfs_dir("b" * 64)), "sha256": "b" * 64,
                                                 "entrypoint": ["/bin/true"]}, "network": "none"},
                   "tunneled": {**FRIDA, "vpn": "wg-home"},
                   # endpoint servers (x64dbg's plugin in your VM, Burp's host mode): no container to link
                   "x64dbg": {"image": f"ghcr.io/c0decave/sandbox-ai-mcp-x64dbg@{DIGEST}", "network": "none",
                              "endpoint": "http://192.168.56.101:9094/", "endpoint_token": "X64DBG_TOKEN",
                              "endpoint_entry": {"where": "lan", "files": [], "checked": None, "server": None,
                                                 "tools": None}},
                   "burp": {"image": f"ghcr.io/c0decave/sandbox-ai-mcp-burp@{DIGEST}", "network": "none",
                            "endpoint": "http://127.0.0.1:9876/"}})
    if scenario == "happy":
        a = start(tmp_path, "--mcp", "frida", "--mcp-service", LINK)
        assert m.link_problems(a, ["frida"], m.start_servers(a)) == []
        a = start(tmp_path, "--mcp", "offline", "--mcp-service", "offline:ADB=adb:5038")
        assert m.link_problems(a, ["offline"], m.start_servers(a)) == []
    elif scenario == "sad":
        for name, why in (("demo2", "defined with a command"), ("bwrap-only", "Bubblewrap"),
                          ("tunneled", "behind a VPN"), ("x64dbg", "reached at its endpoint"),
                          ("burp", "reached at its endpoint")):
            a = start(tmp_path, "--mcp", name, "--mcp-service", f"{name}:ADB=adb:5038")
            problems = m.link_problems(a, [name], m.start_servers(a))
            assert len(problems) == 1 and why in problems[0], (name, problems)
            if why == "reached at its endpoint":  # and never linked, whichever way it comes up: the same words
                with pytest.raises(ValueError) as refused:
                    m.linked(name, a, m.start_servers(a)[name])
                assert str(refused.value) == problems[0] and "exactly that address and port" in problems[0]
        a = start(tmp_path, "--mcp-service", LINK)
        assert "does not use the MCP server frida" in m.link_problems(a, [], m.start_servers(a))[0]
    else:  # the start's VPN: a server with network goes behind it - refused; one without network is linked
        a = start(tmp_path, "--mcp", "frida", "--mcp-service", LINK)
        a.vpn = "wg-home"
        assert "behind a VPN" in m.link_problems(a, ["frida"], m.start_servers(a))[0]
        a = start(tmp_path, "--mcp", "offline", "--mcp-service", "offline:ADB=adb:5038")
        a.vpn = "wg-home"
        assert m.link_problems(a, ["offline"], m.start_servers(a)) == []


def test_the_network_plan_of_a_linked_server(scenario, tmp_path):
    link_ = {"service": "adb", "port": 5038, "variable": "ADB", "run": "claude-1"}
    if scenario == "happy":  # with network: the egress guard, which also opens the link
        plan = m.server_network("frida.1234abcd", {**FRIDA, "service_link": link_})
        command = m.connection_command(plan)
        assert command[2].endswith("mcp_egress.py") and command[3] == "--internal-egress-guard"
        config = eg.decoded(command[4])
        assert config["kind"] == "session" and config["link"] == {"service": "adb", "port": 5038, "run": "claude-1"}
    elif scenario == "sad":  # behind a VPN: refused in the one place that gives a server its network
        with pytest.raises(ValueError, match="behind a VPN"):
            m.server_network("frida.1234abcd", {**FRIDA, "service_link": link_, "vpn": "wg-home"},
                             vpn_module=types.SimpleNamespace(check_name=lambda n: None,
                                                              mcp_container=lambda n: "c",
                                                              load_profile=lambda n: {"type": "wireguard"},
                                                              egress_problem=lambda p, n: None,
                                                              lends=lambda p: False))
    else:  # without network: through the guard too (it opens the link), its network stays none
        plan = m.server_network("offline.1234abcd", {"image": IMAGE, "network": "none", "service_link": link_})
        command = m.connection_command(plan)
        config = eg.decoded(command[4])
        assert config["kind"] == "none" and config["network"] == "none" and "--network=none" in command


def test_stop_linked(scenario, tmp_path, monkeypatch):
    stopped = []
    monkeypatch.setattr(m, "stop_locked", lambda name, timeout=30, quiet=False: stopped.append(name))
    monkeypatch.setattr(m, "status", lambda name: "running")
    for name, state in (("frida.11111111", {"linked_run": "claude-1"}), ("frida.22222222", {"linked_run": "codex-2"}),
                        ("frida", {})):
        m.save_state(name, {"pid": 1, **state})
    if scenario == "happy":
        assert m.stop_linked("claude-1") == ["frida.11111111"] and stopped == ["frida.11111111"]
    elif scenario == "sad":  # another run's: kept
        assert m.stop_linked("claude-9") == [] and stopped == []
    else:  # one that cannot be stopped is said; the others are stopped all the same
        monkeypatch.setattr(m, "stop_locked", lambda *a, **k: (_ for _ in ()).throw(OSError("busy")))
        assert m.stop_linked("claude-1") == []


# --- the launcher's check -------------------------------------------------------------------------------------------

def emulator(ports=(5555, 5554, 5550, 5039)):
    return {"name": "android-emulator", "ports": list(ports), "image": "android-emulator"}


def test_check_mcp_services_of_the_launcher(scenario, tmp_path, capsys):
    if scenario == "happy":
        a = start(tmp_path, "--mcp", "frida", "--mcp-service", LINK)
        a.services = [emulator()]
        assert s.check_mcp_services(a) == {"frida": {"variable": "FRIDA_ADB_SERVER", "service": "android-emulator",
                                                     "port": 5039}}
        assert "frida reaches android-emulator:5039 of this start" in capsys.readouterr().err
    elif scenario == "sad":
        a = start(tmp_path, "--mcp", "frida", "--mcp-service", LINK)
        a.services = []
        with pytest.raises(ValueError, match="android-emulator is not a service of this start"):
            s.check_mcp_services(a)
        a.services = [emulator(ports=(5555,))]
        with pytest.raises(ValueError, match="5039 is none of its ports"):
            s.check_mcp_services(a)
    else:  # none given: nothing; a probe or an MCP server's own sandbox has none
        assert s.check_mcp_services(start(tmp_path)) == {}
        a = start(tmp_path, "--mcp", "frida", "--mcp-service", LINK)
        a.services, a.probe = [emulator()], True
        with pytest.raises(ValueError, match="for an agent's start"):
            s.check_mcp_services(a)


def test_paranoid_refuses_a_link_and_high_allows_it(tmp_path):
    # The user, 2026-11-27: the link is allowed in high (the linked server reaches the link alone there); paranoid
    # has no services at all and refuses it.
    modes = load("sandbox_modes_link_test", "modes.py")
    a = start(tmp_path, "--mcp", "frida", "--mcp-service", LINK)
    for mode, refused in (("paranoid", True), ("high", False)):
        found = [why for kinds, given, why in modes.RULES if mode in kinds and given(a, s)]
        assert any("service of the start" in why for why in found) == refused, (mode, found)
    assert "--mcp-service" in modes.WEAKENING_OPTIONS


def test_the_option_is_documented_and_completed():
    for name in ("README.md", "README_DE.md"):
        assert "--mcp-service" in docs(name), name
    assert "--mcp-service" in s.build_parser().format_help()
    assert s.SHORT_OPTIONS["--mcp-service"] == "-ms"


# --- each connection: the guard ----------------------------------------------------------------------------------

class FakePodman:
    """podman create|init|inspect|ps|unshare|start|rm, recorded; the forwarder a fake process that says READY."""

    def __init__(self, mode="pasta", ps=SERVICE_ID, service="true|4242|claude-1|adb", ready="ready\n", fail=None):
        self.calls, self.mode, self.ps, self.service, self.ready = [], mode, ps, service, ready
        self.fail, self.forwarders, self.loaded = fail or {}, [], None

    def run(self, command, input=None, **options):
        args = command[1:]
        self.calls.append(args)
        out, code = "", 0
        if args[:1] == ["create"]:
            out = SERVER_ID + "\n"
        elif args[:2] == ["container", "inspect"] and args[-1] == SERVER_ID:
            out = f"{self.mode}|/run/user/1000/netns/netns-1|/r/resolv.conf|false\n"
        elif args[:2] == ["container", "inspect"]:
            out = self.service + "\n"
        elif args[:1] == ["ps"]:
            out = self.ps + ("\n" if self.ps else "")
        elif args[:1] == ["unshare"] and args[-2:] == ["-f", "-"]:
            self.loaded = input
        elif args[:1] == ["unshare"] and "list" in args:
            out = self.loaded or ""
        for word, status in self.fail.items():
            if word in args[:3]:
                code = status
        return subprocess.CompletedProcess(command, code, out, "failed" if code else "")

    def popen(self, command, **options):
        if "--internal-forward" in command:
            read, write = os.pipe()
            os.write(write, self.ready.encode())
            os.close(write)
            process = types.SimpleNamespace(command=command, stdout=os.fdopen(read), stdin=None, killed=False,
                                            returncode=None)
            process.poll = lambda: process.returncode
            process.kill = lambda: setattr(process, "killed", True)
            process.wait = lambda timeout=None: 0
            self.forwarders.append(process)
            self.calls.append(["forwarder"])
            return process
        self.calls.append(command[1:])
        return types.SimpleNamespace(wait=lambda: 0, poll=lambda: 0, send_signal=lambda signum: None)

    def words(self):
        return [call[0] if call[0] != "container" else "inspect" for call in self.calls]


PASTA = "pasta:--no-map-gw,-t,none,-u,none,-T,none,-U,none"
LINKED = {"service": "adb", "port": 5038, "run": "claude-1"}


def run_line(network=PASTA):
    return ["podman", "run", "--rm", "-i", f"--network={network}", "--env=ADB", "ghcr.io/x/frida@sha256:" + "a" * 64]


def guarded(fake, config, command):
    return eg.guard(config, command, run=fake.run, popen=fake.popen, own=["198.51.99.4"],
                    lookup=lambda name, port: ["93.184.216.34"], read=lambda path: "nameserver 169.254.1.1\n")


def test_each_linked_connection_opens_its_link_before_the_server_runs(scenario):
    if scenario == "happy":
        fake = FakePodman()
        assert guarded(fake, {"kind": "internet", "network": PASTA, "link": LINKED}, run_line()) == 0
        words = fake.words()
        assert words.index("forwarder") < words.index("start") and words[-1] == "rm"
        ps = next(call for call in fake.calls if call[0] == "ps")
        assert "label=sandbox-ai.run=claude-1" in ps and "label=sandbox-ai.service=adb" in ps
        forward = fake.forwarders[0].command
        assert forward[1] == "unshare" and forward[-2] == "--internal-forward"
        config = link.decoded(forward[-1])
        assert config == {"listen": "/run/user/1000/netns/netns-1", "pid": 4242, "id": SERVICE_ID, "port": 5038}
    elif scenario == "sad":  # the service is not there, not running, another run's, two of it, the forwarder fails
        for fake, why in ((FakePodman(ps=""), "no running container of the service adb"),
                          (FakePodman(ps=f"{SERVICE_ID}\n{'6' * 64}"), "more than one"),
                          (FakePodman(service="false|0|claude-1|adb"), "does not run"),
                          (FakePodman(service="true|4242|claude-2|adb"), "not this run's"),
                          (FakePodman(ready="the port 5038 is taken\n"), "the port 5038 is taken")):
            with pytest.raises(ValueError, match=why):
                guarded(fake, {"kind": "internet", "network": PASTA, "link": LINKED}, run_line())
            assert "start" not in fake.words() and fake.words()[-1] == "rm", why
    else:  # a server without network: no rules, its namespace must be none, the link all the same
        fake = FakePodman(mode="none")
        assert guarded(fake, {"kind": "none", "network": "none", "link": LINKED}, run_line("none")) == 0
        assert not any(call[:2] == ["unshare", "nsenter"] for call in fake.calls), "no rules for no network"
        with pytest.raises(ValueError, match="not as created"):
            guarded(FakePodman(mode="pasta"), {"kind": "none", "network": "none", "link": LINKED}, run_line("none"))
        with pytest.raises(ValueError):  # kind none only with a link
            eg.decoded(eg.encoded({"kind": "none", "network": "none"}))


# --- the forwarder --------------------------------------------------------------------------------------------------

TCP = """  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 0100007F:13BE 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 9101 1 0 100 0 0 10 0
   1: 0100007F:13BF 0100007F:9C40 01 00000000:00000000 00:00000000 00000000     0        0 9102 1 0 100 0 0 10 0
   2: 00000000:15B3 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 9103 1 0 100 0 0 10 0
   3: 0101A8C0:13BE 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 9104 1 0 100 0 0 10 0
"""
TCP6 = """  sl  local_address                         remote_address                        st tx_queue rx_queue
   0: 00000000000000000000000000000000:13BE 00000000000000000000000000000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 9201 1 0 100 0 0 10 0
"""


def test_listening_inodes(scenario):
    if scenario == "happy":  # 5054 (0x13BE): 127.0.0.1 and [::] listen; a connected socket and another address not
        assert link.listening_inodes(5054, [TCP, TCP6]) == {"9101", "9201"}
    elif scenario == "sad":
        assert link.listening_inodes(5056, [TCP, TCP6]) == set()
    else:  # 0.0.0.0 counts (it takes 127.0.0.1's connections); damaged lines are skipped
        assert link.listening_inodes(5555, [TCP + "garbage\n", ""]) == {"9103"}


def proc_tree(tmp_path, processes):
    """A fake /proc: {pid: (ppid, [socket inodes], cgroup)}."""
    root = tmp_path / "fakeproc"
    for pid, (ppid, inodes, cgroup) in processes.items():
        entry = root / str(pid)
        (entry / "fd").mkdir(parents=True)
        (entry / "stat").write_text(f"{pid} (a (b) c) S {ppid} 1 1 0 -1\n")
        (entry / "cgroup").write_text(cgroup)
        for index, inode in enumerate(inodes):
            os.symlink(f"socket:[{inode}]", entry / "fd" / str(index + 3))
        os.symlink("/dev/null", entry / "fd" / "0")
    return root


def test_the_listener_must_be_the_services(scenario, tmp_path):
    scope = f"0::/user.slice/libpod-{SERVICE_ID}.scope/container\n"
    root = proc_tree(tmp_path, {4242: (1, [], scope), 4243: (4242, ["9101"], scope), 777: (1, ["9201"], "0::/agent\n"),
                                778: (4243, ["9301"], scope)})
    if scenario == "happy":
        assert link.process_tree(4242, root) == {4242, 4243, 778}
        assert link.held_sockets({4242, 4243}, root) == {"9101"}
        assert link.listener_problem(5054, 4242, [TCP.replace("9101", "9101")], root) is None
    elif scenario == "sad":  # the agent (not of the service's tree) holds one of the listeners: refused
        why = link.listener_problem(5054, 4242, [TCP, TCP6], root)
        assert why and "not the service's" in why
        assert "nothing listens" in link.listener_problem(5056, 4242, [TCP], root)
    else:  # the service's identity: its cgroup names its container where Podman gives it one
        assert link.service_identity_problem(4242, SERVICE_ID, root) is None
        assert "not the container" in link.service_identity_problem(777, SERVICE_ID, root.parent / "x")
        (root / "777" / "cgroup").write_text("0::/user.slice/libpod-" + "9" * 64 + ".scope\n")
        assert "not the container" in link.service_identity_problem(777, SERVICE_ID, root)


def test_forwarder_config(scenario):
    good = {"listen": "/run/user/1000/netns/netns-1", "pid": 4242, "id": SERVICE_ID, "port": 5038}
    if scenario == "happy":
        assert link.decoded(link.encoded(good)) == good
    elif scenario == "sad":
        for bad in ({**good, "listen": "relative"}, {**good, "pid": 1}, {**good, "id": "x"}, {**good, "port": 0},
                    {**good, "listen": "/a/../b"}):
            with pytest.raises(ValueError):
                link.decoded(link.encoded(bad))
    else:
        with pytest.raises(ValueError):
            link.decoded("not base64 !")


class EchoService:
    """The service: a TCP server on this host's loopback that answers each line with it in capitals."""

    def __init__(self):
        self.server = socket.socket()
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(8)
        self.port = self.server.getsockname()[1]
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            threading.Thread(target=self.echo, args=(conn,), daemon=True).start()

    @staticmethod
    def echo(conn):
        with conn:
            while True:
                data = conn.recv(65536)
                if not data:
                    return
                conn.sendall(data.upper())


def test_the_forwarder_copies_both_ways_and_only_to_the_services_listener(scenario, tmp_path):
    service = EchoService()
    checks = {"problem": None}
    lifeline_read, lifeline_write = os.pipe()
    gone_read, gone_write = os.pipe()  # (the service's pidfd: readable once it ended)
    out = []
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(8)
    port = listener.getsockname()[1]
    forwarder = threading.Thread(target=link.serve, daemon=True, kwargs=dict(
        listener=listener, port=service.port, service_gone=gone_read, lifeline=lifeline_read,
        check=lambda: checks["problem"], log=out.append, limit=2))
    forwarder.start()
    try:
        if scenario == "happy":
            with socket.create_connection(("127.0.0.1", port), timeout=5) as client:
                client.sendall(b"devices\n" + b"x" * 200000)
                got = b""
                while len(got) < 200008:
                    got += client.recv(65536)
                assert got == b"DEVICES\n" + b"X" * 200000
        elif scenario == "sad":  # the listener is not the service's: the connection is closed unanswered
            checks["problem"] = "the socket listening on 5038 is not the service's"
            with socket.create_connection(("127.0.0.1", port), timeout=5) as client:
                client.settimeout(5)
                assert client.recv(10) == b""
            assert any("not the service's" in line for line in out)
        else:  # at most LIMIT at once; the service gone: the forwarder ends
            clients = [socket.create_connection(("127.0.0.1", port), timeout=5) for _ in range(3)]
            clients[2].settimeout(5)
            assert clients[2].recv(10) == b"", "the third is closed: at most 2"
            for client in clients:
                client.close()
            os.write(gone_write, b"x")
            forwarder.join(timeout=10)
            assert not forwarder.is_alive() and any("ended" in line for line in out)
    finally:
        os.close(lifeline_write)
        forwarder.join(timeout=10)
        assert not forwarder.is_alive(), "its lifeline closed: the forwarder ends"
        service.server.close()


# --- the presets ------------------------------------------------------------------------------------------------------

presets = load("sandbox_presets_link_test", "presets.py")


def test_presets_link_frida_to_the_emulator(scenario, tmp_path):
    debugging = presets.load("android-debugging")
    apks, out = tmp_path / "apks", tmp_path / "out"
    if scenario == "happy":  # the emulator given: frida linked to its adb server, no address typed
        options = presets.expand(debugging, {"apks": str(apks), "out": str(out), "kvm": "/dev/null"}, extras=False)
        assert "android-emulator:device=/dev/null" in options
        assert options[options.index("--mcp-service") + 1] == LINK
    elif scenario == "sad":  # no emulator: its link goes with it, never refused
        options = presets.expand(debugging, {"apks": str(apks), "out": str(out), "kvm": ""}, extras=False)
        assert "--mcp-service" not in options and not any("android-emulator" in o for o in options)
    else:  # android-development: frida optional - linked only when given, and only with the emulator
        development = presets.load("android-development")
        options = presets.expand(development, {"frida": "frida", "kvm": "/dev/null"}, extras=False)
        assert options[options.index("--mcp-service") + 1] == LINK
        # (no /dev/kvm on a host: the emulator is left out, and its link with it)
        assert "--mcp-service" not in presets.expand(development, {}, extras=False)
        assert "--mcp-service" not in presets.expand(development, {"frida": "frida", "kvm": ""}, extras=False)


def test_the_emulator_service_keeps_its_adb_server_for_the_link():
    spec = json.loads((ROOT / "sandbox/service-images/android-emulator/service.json").read_text())["spec"]
    assert "port=5039" in spec.split(",")
    script = (ROOT / "sandbox/service-images/android-emulator/android-emulator-service").read_text()
    assert 'kill-server' not in script, "its adb server (emulator-5554 on it) stays for --mcp-service"


def test_doctor_says_whether_a_link_can_be_made(scenario):
    doctor = load("sandbox_doctor_link_test", "doctor.py")
    if scenario == "happy":
        state, title, detail, _ = doctor.check_mcp_service_link("6.12.1-arch1", True)
        assert (state, title) == ("ok", "MCP service link") and "Linux 6.12" in detail
        assert doctor.group_of("MCP service link") == "Engine"
    elif scenario == "sad":  # an old kernel, or a Python without pidfd_open: said before a start finds it out
        assert doctor.check_mcp_service_link("5.2.0", True)[0] == "warn"
        assert "pidfd_open" in doctor.check_mcp_service_link("6.1.0", False)[2]
    else:
        assert doctor.check_mcp_service_link("weird", True)[0] == "skip"


def test_mcp_list_names_the_link_of_an_instance(tmp_path, monkeypatch, capsys):
    write_servers({"frida": FRIDA})
    monkeypatch.setattr(m, "status", lambda name: "running")
    m.save_state("frida.11111111", {"pid": 1, "linked_run": "claude-1", "limits": {"memory": "2g"},
                                    "service_link": {"service": "android-emulator", "port": 5039,
                                                     "variable": "FRIDA_ADB_SERVER", "run": "claude-1"}})
    entry = next(e for e in m.server_list() if e["name"] == "frida")
    linked = [i["linked"] for i in entry["instances"] if i.get("linked")]
    assert linked == [{"service": "android-emulator", "port": 5039, "run": "claude-1"}]
    assert m.cli(["list"]) == 0
    assert "linked to android-emulator:5039 of the run claude-1" in " ".join(capsys.readouterr().out.split())
