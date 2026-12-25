"""Feature matrix: every option family of the launcher, for each agent and backend, checked against what a start
would really do, without a container: the dry-run plan, or a whole start through main() with the backend replaced
by a recorder that keeps the session's config.json, firewall, resolver files, proxy.json and the backend's own
command line.

Each scenario is a small function registered for one feature; the fixture `m` runs it for claude, codex and
opencode on podman and bwrap. Scenarios that only make sense for one agent or backend assert the refusal (and its
message) on the others, so every cell of the matrix checks something concrete. Combinations that interact
(--offline with --allow-*, --no-proxy with --token-proxy, a policy against a project file, --llm with the policy
...) have scenarios of their own.
"""
import importlib.util
import inspect
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import threading
import types

import pytest
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402
import toolchain_fakes as TF  # noqa: E402
import nft_sim  # noqa: E402

home_guard.ensure()  # tests write logins: never into the real HOME, also when conftest.py was not run


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_feature_matrix", ROOT / "sandbox/agent_sandbox.py")
s = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s)
AGENTS = ("claude", "codex", "opencode")
BACKENDS = ("podman", "bwrap")
COMBOS = [(agent, backend) for agent in AGENTS for backend in BACKENDS]
# Hermes: its own scenarios on both backends (HERMES below).
HERMES_COMBOS = [("hermes", backend) for backend in BACKENDS]
# DeepSeek Harness and Qwen Code: their own scenarios (DSH, QWEN).
DSH_COMBOS = [("dsh", backend) for backend in BACKENDS]
QWEN_COMBOS = [("qwen", backend) for backend in BACKENDS]
# Goose: its own scenarios (GOOSE).
GOOSE_COMBOS = [("goose", backend) for backend in BACKENDS]
# OpenHands: its own scenarios (OPENHANDS).
OPENHANDS_COMBOS = [("openhands", backend) for backend in BACKENDS]
# nanobot: its own scenarios (NANOBOT).
NANOBOT_COMBOS = [("nanobot", backend) for backend in BACKENDS]
# Letta Code: its own scenarios (LETTA).
LETTA_COMBOS = [("letta", backend) for backend in BACKENDS]
# OpenCode 2: its own scenarios (OPENCODE2).
OPENCODE2_COMBOS = [("opencode2", backend) for backend in BACKENDS]
# Pi: its own scenarios (PI).
PI_COMBOS = [("pi", backend) for backend in BACKENDS]
# oh-my-pi: its own scenarios (OMP).
OMP_COMBOS = [("omp", backend) for backend in BACKENDS]
# Mistral Vibe: its own scenarios (VIBE).
VIBE_COMBOS = [("vibe", backend) for backend in BACKENDS]
# The launcher loads its helper modules afresh for every call; once is enough here (they read the environment
# when called, not when loaded), and keeps the matrix fast. (Not the parser: parse_args extends its list defaults.)
def thread_name(target):
    """The name a recorded thread is known by: its function's; the safeguard watch's (Watch.watch) is "safeguards",
    not "watch", which is the approvals' watcher; the usage limits' (limits.py, 0.2.77: a watcher of the LLM answers'
    limit records, asks nothing) is "limits", not "serve"."""
    if getattr(target, "__qualname__", "") == "Watch.watch":
        return "safeguards"
    if getattr(target, "__module__", "") == "sandbox_limits":
        return "limits"
    if getattr(target, "__module__", "").endswith("mcp_pins"):
        return "watch_pins"  # the live pin watch of the MCP servers' first tool lists (mcp_pins.watch): asks nothing
    return getattr(target, "__name__", str(target))


CACHED = {name: getattr(s, f"load_{name}_module")() for name in ("privacy", "kits", "approvals", "login", "sessions")}
GITHUB = s.PRESETS["github"]
VPN_PEER = "xTIBA5rboUvnH4htodjb6e697QjLERt1NAB4mZqp8Dg="
VPN_CONFIG = """[Interface]
PrivateKey = {key}
Address = 10.66.1.2/32, fd00:66::2/128
DNS = 10.66.0.1, fd00:66::1
[Peer]
PublicKey = {peer}
AllowedIPs = 0.0.0.0/0, ::/0
Endpoint = vpn.example.org:51820
"""
TOKEN = "matrix-fixture-token-0123456789"  # shaped like no real provider's token
HOST_ROUTES = ("192.168.1.0/24", "fd17:625c:f037:2::/64")


def address(host):
    """A stable documentation address per host name (TEST-NET-3)."""
    return f"203.0.113.{sum(host.encode()) % 250 + 1}"


def vpn_address(host):
    """The address of a host name as the VPN's resolver answers (another range than the host's own answer)."""
    return f"198.18.7.{sum(host.encode()) % 250 + 1}"


class Started(Exception):
    """Raised by the recorder when a start that should have been refused reached the backend."""


class Matrix:
    """One agent on one backend, with a private host: HOME, XDG directories, tools, /dev and CDI are fakes."""

    def __init__(self, agent, backend, tmp_path, monkeypatch, capsys):
        self.agent, self.backend, self.tmp = agent, backend, tmp_path
        self.monkeypatch, self.capsys = monkeypatch, capsys
        self.work = tmp_path / "work"
        self.work.mkdir()
        self.threads, self.mcp_started = [], []

    # --- starting --------------------------------------------------------------------------------------

    def argv(self, *options, agent_args=()):
        return [self.agent, "--backend", self.backend, "--workspace", str(self.work), "--no-tmux", *options,
                *(["--", *agent_args] if agent_args else [])]

    def plan(self, *options, agent_args=()):
        """The dry-run plan (JSON) of a start with OPTIONS (and the agent's AGENT_ARGS)."""
        self.capsys.readouterr()
        assert s.launch(self.argv(*options, "--dry-run", agent_args=agent_args)) == 0
        return json.loads(self.capsys.readouterr().out)

    def refused(self, *options, match, agent_args=()):
        """A start with OPTIONS (and the agent's AGENT_ARGS) stops with a ValueError matching MATCH before the
        backend runs."""
        with pytest.raises(ValueError, match=match):
            self.run(*options, agent_args=agent_args)

    def warned(self, *options, match):
        """A dry run of a start with OPTIONS is given (you decide what a sandbox gets) and warns with a text matching
        MATCH (the launcher's warner: standard error and launcher.log). The warnings."""
        said, real = [], s.warner
        s.warner = lambda warn=None: warn or said.append
        try:
            self.plan(*options)
        finally:
            s.warner = real
        assert any(re.search(match, text) for text in said), (options, said)
        return said

    def run(self, *options, agent_args=()):
        """A whole start through main(); the backend is a recorder. Returns what the sandbox would get."""
        seen = types.SimpleNamespace()

        def backend(a, session, home):
            seen.a, seen.home = a, home
            seen.config = json.loads((session / "config.json").read_text())
            seen.run_record = json.loads((a.control_dir / "run.json").read_text())  # what `sandbox-ai net` reads
            # What `sandbox-ai devices` and the device watcher read.
            seen.device_grants = json.loads((a.control_dir / "devices.json").read_text())["grants"] \
                if (a.control_dir / "devices.json").exists() else []
            seen.device_rules = json.loads((a.control_dir / "device-rules.json").read_text())
            seen.env = seen.config["env"]
            seen.files = {p.name: p.read_text() for p in session.iterdir() if p.is_file()}
            # The session's bin/ (first on the agent's PATH): the privacy pre-check, the browser shims.
            seen.bin = sorted(p.name for p in (session / "bin").glob("*"))
            # Hermes' managed configuration (session/hermes, mounted read-only at /etc/hermes).
            seen.hermes = {str(p.relative_to(session / "hermes")): p.read_text()
                           for p in (session / "hermes").rglob("*") if p.is_file()}
            # DSH's patch (session/dsh, at /etc/dsh), Qwen Code's system settings (session/qwen, at /etc/qwen-code),
            # Goose's system configuration (session/goose, at /etc/goose), the settings OpenHands' start applies
            # (session/openhands, at /etc/openhands), sandbox-ai's settings for nanobot
            # (session/nanobot, at /etc/nanobot), Letta Code's start (session/letta, at
            # /etc/letta), sandbox-ai's extension for Pi (session/pi, at /etc/pi), sandbox-ai's settings layer, extension
            # and plugin for oh-my-pi (session/omp, at /etc/omp).
            seen.managed = {agent: {str(p.relative_to(session / agent)): p.read_text()
                                    for p in (session / agent).rglob("*") if p.is_file()}
                            for agent in ("dsh", "qwen", "goose", "openhands", "nanobot", "letta", "opencode2", "pi", "omp", "vibe", "zcode")}
            # --nested-containers: the engines' configuration inside (session/containers).
            seen.containers = {p.name: p.read_text() for p in (session / "containers").glob("*")}
            seen.firewall = seen.files["firewall.nft"]
            proxy_dir = getattr(a, "proxy_dir", None)
            seen.proxy = json.loads((proxy_dir / "proxy.json").read_text()) if proxy_dir else None
            seen.proxy_files = sorted(p.name for p in proxy_dir.iterdir()) if proxy_dir else []
            seen.push = json.loads((proxy_dir / "push.json").read_text()) if "push.json" in seen.proxy_files else None
            seen.home_files = sorted(str(p.relative_to(home)) for p in home.rglob("*") if p.is_file())
            seen.home_text = {str(p.relative_to(home)): p.read_text(errors="replace") for p in home.rglob("*")
                              if p.is_file() and p.stat().st_size < 1 << 20}
            seen.kit_mounts = [(str(src), dest, mode) for src, dest, mode in getattr(a, "kit_mounts", [])]
            # What the read-only kit mounts hold (the staging directory goes with the run).
            seen.kit_entries = {dest: sorted(p.name for p in Path(src).iterdir())
                                for src, dest, _ in getattr(a, "kit_mounts", []) if Path(src).is_dir()}
            auth = home / s.AUTH_TARGETS[self.agent]
            seen.auth = (auth.read_text(), stat.S_IMODE(auth.stat().st_mode)) if auth.exists() else None
            if self.backend == "podman":
                seen.create, seen.command = s.pod_commands(a, "agent-matrix", session, home)
            else:
                a.runtime = []  # the fake agent lies outside the directories --runtime accepts
                seen.command = s.bwrap_command(a, session, home)
                seen.slirp = None if a.offline else s.slirp_command(a, 4242, 9)
            seen.joined = " ".join(map(str, seen.command))
            return 0

        self.monkeypatch.setattr(s, "run_pod" if self.backend == "podman" else "run_bwrap", backend)
        self.monkeypatch.setattr(s, "run_bwrap" if self.backend == "podman" else "run_pod",
                                 lambda *a: (_ for _ in ()).throw(Started("wrong backend")))
        self.capsys.readouterr()
        assert s.main(self.argv(*options, agent_args=agent_args)) == 0
        seen.err = self.capsys.readouterr().err
        return seen

    # --- host fixtures -----------------------------------------------------------------------------------

    def private_file(self, name, text, mode=0o600):
        path = self.tmp / name
        path.write_text(text)
        path.chmod(mode)
        return path

    def project_file(self, document, trust=True):
        document = {"version": 1, "agent": self.agent, **document}
        path = self.work / s.CONFIG_NAME
        path.write_text(json.dumps(document))
        if trust:
            s.trust_config(path)
        return path

    def policy(self, **policy):
        self.monkeypatch.setattr(s, "load_policy", lambda path=None: {"version": 1, **policy})

    def mount(self, src, dest):
        """Bind arguments of the backend's command line for SRC at DEST (podman --mount or bwrap --bind)."""
        return f"src={src},dst={dest}" if self.backend == "podman" else f"{src} {dest}"

    def vpn_profile(self, name="corp", text=None, *tailscale):
        """A VPN profile as `sandbox-ai vpn add` makes it (its keys in the secret files); returns the private key."""
        self.monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
        key = self.vpn.generate_private_key()
        if text is None and tailscale:
            assert self.vpn.main(["add", name, "--tailscale", *tailscale], out=lambda line: None) == 0
            return None
        source = self.private_file(f"{name}.conf", (text or VPN_CONFIG).format(key=key, peer=VPN_PEER))
        assert self.vpn.main(["add", name, "--wireguard", str(source)], out=lambda line: None) == 0
        return key

    def fake_vpn(self, inside=None, tunnel=None, host=None):
        """The VPN container replaced by a recorder: its podman calls, its command line and standard input, and the
        events it answers with (the tunnel's facts, the checks from inside, the names resolved through it)."""
        record = types.SimpleNamespace(podman=[], containers=[], closed=False)
        vpn = self.vpn
        self.monkeypatch.setattr(vpn, "podman_run", lambda command, **kw: record.podman.append(command)
                                 or types.SimpleNamespace(returncode=0, stdout="", stderr=""))
        facts = {"interface": "wg0", "implementation": "kernel", "ipv4": True, "ipv6": True, "full4": True,
                 "full6": True, "endpoints": ["198.51.100.7:51820"], "dns": ["10.66.0.1", "fd00:66::1"], **(tunnel or {})}
        seen = {"ipv4": {"ip": "185.65.134.10", "vpn": None, "url": "https://api64.ipify.org/?format=json"},
                "ipv6": {"ip": "2a03:1b20::10", "vpn": None, "url": "https://api64.ipify.org/?format=json"},
                "dns": {"servers": facts["dns"], "configured": True, "routes": {d: facts["interface"] for d in facts["dns"]},
                        "answers": {d: True for d in facts["dns"]}, "egress": ["185.65.134.200"]}, **(inside or {})}

        class Tunnel:
            def __init__(self, command, data, say):
                record.containers.append((command, data))
                self.data = data

            def wait_ready(self, timeout=0):
                return {"event": "ready", "tunnel": facts, "checks": seen,
                        "hosts": {name: [vpn_address(name)] for name in self.data["resolve"]}}

            def follow(self, on_event, on_end=None):
                record.follow = on_event

            def close(self):
                record.closed = True
        self.monkeypatch.setattr(vpn, "Tunnel", Tunnel)
        self.monkeypatch.setattr(vpn, "host_baseline", lambda settings: host or {
            "ipv4": "198.18.200.1", "ipv6": "2001:db8:ff::1", "dns_egress": ["198.18.53.53"]})
        return record


@pytest.fixture(params=COMBOS, ids=[f"{agent}-{backend}" for agent, backend in COMBOS])
def m(request, tmp_path, monkeypatch, capsys):
    return make_matrix(*request.param, tmp_path, monkeypatch, capsys)


@pytest.fixture(params=HERMES_COMBOS, ids=[f"{agent}-{backend}" for agent, backend in HERMES_COMBOS])
def hm(request, tmp_path, monkeypatch, capsys):
    return make_matrix(*request.param, tmp_path, monkeypatch, capsys)


@pytest.fixture(params=DSH_COMBOS, ids=[f"{agent}-{backend}" for agent, backend in DSH_COMBOS])
def dm(request, tmp_path, monkeypatch, capsys):
    return make_matrix(*request.param, tmp_path, monkeypatch, capsys)


@pytest.fixture(params=QWEN_COMBOS, ids=[f"{agent}-{backend}" for agent, backend in QWEN_COMBOS])
def qm(request, tmp_path, monkeypatch, capsys):
    return make_matrix(*request.param, tmp_path, monkeypatch, capsys)


@pytest.fixture(params=GOOSE_COMBOS, ids=[f"{agent}-{backend}" for agent, backend in GOOSE_COMBOS])
def gm(request, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")  # the gateway's bot token and API keys, kept as files
    monkeypatch.setenv("GOOSE_FAKE_BOT", "123456:not-a-bot-token")
    return make_matrix(*request.param, tmp_path, monkeypatch, capsys)


@pytest.fixture(params=OPENHANDS_COMBOS, ids=[f"{agent}-{backend}" for agent, backend in OPENHANDS_COMBOS])
def om(request, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")  # API keys, kept as files
    monkeypatch.setenv("GOOSE_FAKE_BOT", "sk-ant-not-a-key")
    return make_matrix(*request.param, tmp_path, monkeypatch, capsys)


@pytest.fixture(params=NANOBOT_COMBOS, ids=[f"{agent}-{backend}" for agent, backend in NANOBOT_COMBOS])
def nm(request, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")  # the Telegram channel's bot token and API keys, kept as files
    monkeypatch.setenv("NANOBOT_FAKE_BOT", "123456:not-a-bot-token")
    return make_matrix(*request.param, tmp_path, monkeypatch, capsys)


@pytest.fixture(params=LETTA_COMBOS, ids=[f"{agent}-{backend}" for agent, backend in LETTA_COMBOS])
def lm(request, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")  # API keys, kept as files
    monkeypatch.setenv("GOOSE_FAKE_BOT", "123456:not-a-bot-token")
    return make_matrix(*request.param, tmp_path, monkeypatch, capsys)


@pytest.fixture(params=OPENCODE2_COMBOS, ids=[f"{agent}-{backend}" for agent, backend in OPENCODE2_COMBOS])
def om2(request, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")  # API keys, kept as files
    monkeypatch.setenv("GOOSE_FAKE_BOT", "sk-ant-not-a-key")
    return make_matrix(*request.param, tmp_path, monkeypatch, capsys)


@pytest.fixture(params=PI_COMBOS, ids=[f"{agent}-{backend}" for agent, backend in PI_COMBOS])
def pm(request, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")  # API keys, kept as files
    monkeypatch.setenv("GOOSE_FAKE_BOT", "123456:not-a-bot-token")
    return make_matrix(*request.param, tmp_path, monkeypatch, capsys)


@pytest.fixture(params=OMP_COMBOS, ids=[f"{agent}-{backend}" for agent, backend in OMP_COMBOS])
def omm(request, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")  # API keys, kept as files
    monkeypatch.setenv("GOOSE_FAKE_BOT", "123456:not-a-bot-token")
    return make_matrix(*request.param, tmp_path, monkeypatch, capsys)


@pytest.fixture(params=VIBE_COMBOS, ids=[f"{agent}-{backend}" for agent, backend in VIBE_COMBOS])
def vbm(request, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")  # API keys, kept as files
    monkeypatch.setenv("GOOSE_FAKE_BOT", "123456:not-a-bot-token")
    return make_matrix(*request.param, tmp_path, monkeypatch, capsys)


def make_matrix(agent, backend, tmp_path, monkeypatch, capsys):
    host = tmp_path / "host"
    host.mkdir()
    runtime = tmp_path / "run"
    runtime.mkdir(mode=0o700)
    monkeypatch.setenv("HOME", str(host))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    for name in ("XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "CODEX_HOME",
                 "CLAUDE_CONFIG_DIR", "WAYLAND_DISPLAY", "GIT_CONFIG_GLOBAL"):
        monkeypatch.delenv(name, raising=False)
    tools = tmp_path / "bin"
    tools.mkdir()
    for name in s.AUTH_TARGETS:
        (tools / name).write_text("#!/bin/sh\nexit 0\n")
        (tools / name).chmod(0o700)
    monkeypatch.setattr(s.shutil, "which", lambda name: str(tools / name) if name in s.AUTH_TARGETS
                        else "/usr/bin/" + name)
    monkeypatch.setattr(s.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(s, "has_controlling_terminal", lambda: False)
    monkeypatch.setattr(s, "check_tiocsti", lambda: None)
    # Neither the host's policy nor its logins, DNS or systemd take part.
    monkeypatch.setattr(s, "load_policy", lambda path=None: {})
    monkeypatch.setattr(s, "auth_sources", lambda name: [(host / "no-login.json", s.AUTH_TARGETS[name])])
    monkeypatch.setattr(s, "resolve_hosts", lambda hosts: {h: [address(h)] for h in hosts})
    monkeypatch.setattr(s, "resolve_pod_hosts", lambda a, hosts: {h: [address(h)] for h in hosts})
    monkeypatch.setattr(s, "user_manager_running", lambda: True)
    # The host's routes, for --subnet (the test machine's own stay out).
    monkeypatch.setattr(s, "host_routes", lambda files=None: [s.ipaddress.ip_network(n) for n in HOST_ROUTES])
    # This computer's own addresses (an allowed one gets the sandbox a network of its own): none of the test machine's.
    monkeypatch.setattr(s, "host_addresses", lambda *args, **kwargs: [])
    monkeypatch.setattr(s, "delegated_controllers", lambda path=None: {"memory", "cpu", "pids"})
    monkeypatch.setattr(s.os, "cpu_count", lambda: 8)
    for name, module in CACHED.items():
        monkeypatch.setattr(s, f"load_{name}_module", lambda module=module: module)
    matrix = Matrix(agent, backend, tmp_path, monkeypatch, capsys)
    # Approval watchers and MCP servers are recorded, not started.
    real_thread = threading.Thread

    def thread(*args, target=None, **kwargs):
        matrix.threads.append(thread_name(target))
        return real_thread(target=lambda *a: None, daemon=True)
    monkeypatch.setattr(s.threading, "Thread", thread)
    mcp = s.load_mcp_module()
    monkeypatch.setattr(mcp, "begin_running", lambda name, a, vpn=None: matrix.mcp_started.append(name) or str)
    monkeypatch.setattr(s, "load_mcp_module", lambda: mcp)
    matrix.vpn = s.load_vpn_module()  # it sees this launcher (with the fakes above) as its own
    monkeypatch.setattr(s, "load_vpn_module", lambda: matrix.vpn)
    return matrix


def scenarios():
    """A registry of scenario functions; `register` is the decorator, the dict maps id -> function."""
    table = {}

    def register(function):
        table[function.__name__.replace("_", "-")] = function
        return function
    return table, register


def provider(m):
    return s.PROVIDERS[m.agent]


def accepts(firewall, address, port=None, proto="tcp"):
    """Whether the start's firewall (its output chain, by nft_sim) lets a packet to ADDRESS (at PORT over PROTO) through:
    the allow-lists are in sets since 0.2.83, so what is let through is asked of the rules, not read off their text.
    A TCP destination dial first holds (the chain "probe": an address range, an address and port) is let through once
    the proxy's dial found it open - asked so here (an answer opens nothing the run does not allow: test_dial_first*)."""
    port = port if port is not None else 40000
    if proto == "tcp" and " chain probe {" in firewall:
        firewall += s.RUNTIME.probe_script([(address, port, "open")])
    ruleset = nft_sim.Ruleset(firewall)
    packet = nft_sim.Packet(address, proto, port)
    return ruleset.verdict(packet) == "accept"


def reached(firewall, address, port, proto="tcp"):
    """Where the start's firewall sends a packet to ADDRESS:PORT: "proxy" (redirected to the connection proxy and let
    through to it), "direct" (let through to ADDRESS itself), None (held or refused)."""
    if proto == "tcp" and " chain probe {" in firewall:
        firewall += s.RUNTIME.probe_script([(address, port, "open")])
    packet = nft_sim.Packet(address, proto, port)
    if nft_sim.Ruleset(firewall).verdict(packet) != "accept":
        return None
    return "proxy" if packet.dnat and packet.dst in ("127.0.0.1", "::1") else "direct"


def without_peek(firewall):
    """FIREWALL without the chain "peek" (the name before the question): what its own allowances let through."""
    assert "\n  jump peek\n" in firewall
    return firewall.replace("\n  jump peek\n", "\n")


@pytest.fixture
def fake_dev(m):
    """/dev of regular files presented as devices: sda* as block devices, the rest as character devices."""
    dev = m.tmp / "dev"
    for name in ("ttyACM0", "kvm", "kfd", "console", "sda", "nvidia0", "nvidiactl", "nvidia-uvm",
                 "dri/renderD128", "video0"):
        (dev / name).parent.mkdir(parents=True, exist_ok=True)
        (dev / name).write_text("")
        (dev / name).chmod(0o666)
    real_mode = s.device_mode

    def mode(path):
        path = Path(path)
        if path.is_dir():
            return stat.S_IFDIR | 0o755
        if path.name.startswith("sda"):
            return stat.S_IFBLK | 0o660
        return stat.S_IFCHR | 0o666 if dev in path.parents else real_mode(path)
    m.monkeypatch.setattr(s, "DEV", dev)
    m.monkeypatch.setattr(s, "device_mode", mode)
    m.monkeypatch.setattr(s, "CDI_DIRS", (m.tmp / "cdi",))
    return dev
