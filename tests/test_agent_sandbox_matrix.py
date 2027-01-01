"""Cross-product tests of public launcher behavior, with no real credentials."""
import importlib.util
import json
import re
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nft_sim  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_matrix", ROOT / "sandbox/agent_sandbox.py")
s = importlib.util.module_from_spec(SPEC)


class Both:
    """Patch target for names the launcher re-exports from runtime.py: sets them in both modules.

    __dict__ is the launcher's, so pytest's monkeypatch records and restores the real old value."""
    __slots__ = ("module",)

    def __init__(self, module):
        object.__setattr__(self, "module", module)

    @property
    def __dict__(self):
        return vars(self.module)

    def modules(self):
        return (self.module, self.module.RUNTIME)

    def __getattr__(self, name):
        return getattr(self.module, name)

    def __setattr__(self, name, value):
        for module in self.modules():
            setattr(module, name, value)

    def __delattr__(self, name):
        for module in self.modules():
            if name in vars(module):
                delattr(module, name)


sr = Both(s)
SPEC.loader.exec_module(s)
AGENTS = ("codex", "claude", "opencode")
CLAUDE_LOGIN = {"accessToken": "sk-ant-oat-fixture", "refreshToken": "sk-ant-ort-fixture",
                "expiresAt": 4102444800000, "scopes": ["user:inference"], "subscriptionType": "max"}
BACKENDS = ("podman", "bwrap")


@pytest.fixture(autouse=True)
def isolated_host(tmp_path, monkeypatch):
    host = tmp_path / "host"
    host.mkdir()
    monkeypatch.setenv("HOME", str(host))
    for key in ("CODEX_HOME", "CLAUDE_CONFIG_DIR", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
        monkeypatch.delenv(key, raising=False)
    tools = tmp_path / "bin"
    tools.mkdir()
    for agent in AGENTS:
        executable = tools / agent
        executable.write_text("#!/bin/sh\nexit 0\n")
        executable.chmod(0o700)


def fake_tool(tmp_path, name):
    return str(tmp_path / "bin" / name) if name in AGENTS else "/usr/bin/" + name


@pytest.mark.parametrize("agent", AGENTS)
@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("auth", ("auto-present", "auto-missing", "none", "explicit", "copy-required"))
@pytest.mark.parametrize("workspace_exists", (False, True), ids=("new-workspace", "existing-workspace"))
def test_startup_matrix(agent, backend, auth, workspace_exists, tmp_path, monkeypatch, capsys):
    """60 combinations preserve workspace, auth source and external isolation."""
    workspace = tmp_path / "project with spaces"
    if workspace_exists:
        workspace.mkdir()
        (workspace / "existing.txt").write_text("operator data")
    source = tmp_path / "fixture-auth.json"
    if auth != "auto-missing":
        # Claude's discovered file must hold a login: only that block is copied.
        source.write_text(json.dumps({"claudeAiOauth": CLAUDE_LOGIN, "mcpOAuth": {"x": {"accessToken": "mcp"}}})
                          if agent == "claude" else '{"fixture":"host credentials"}')
    original = source.read_text() if source.exists() else None
    monkeypatch.setattr(s, "auth_sources", lambda name: [(source, s.AUTH_TARGETS[name])])
    monkeypatch.setattr(s.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(s.shutil, "which", lambda name: fake_tool(tmp_path, name))
    # A host as CI's runners are (CI #259): a systemd user session with the cpu controller and 4 CPUs, so the
    # default --cpus (half of them: 2) is enforced and told to the agent's tools as a count (cpu_count.py) - never
    # the test machine's own session or CPUs.
    monkeypatch.setattr(s, "user_manager_running", lambda: True)
    monkeypatch.setattr(s, "delegated_controllers", lambda path=None: {"memory", "cpu", "pids"})
    monkeypatch.setattr(s.os, "cpu_count", lambda: 4)
    # --no-keep: the HOME goes with the run (kept by default since 0.1.30: see the feature matrix).
    options = [agent, "--backend", backend, "--workspace", str(workspace), "--offline", "--no-keep"]
    if auth == "none":
        options += ["--no-auth"]
    elif auth == "explicit":
        options += ["--auth-file", str(source)]
    elif auth == "copy-required":
        options += ["--copy-auth"]
    recorded = {}
    def run(args, session, home):
        recorded.update(home=home, session=session)
        config = json.loads((session / "config.json").read_text())
        target = home / s.AUTH_TARGETS[agent]
        assert target.exists() == (auth in ("auto-present", "explicit", "copy-required"))
        if target.exists() and agent == "claude" and auth != "explicit":
            # The login crosses; tokens of the host's MCP servers do not.
            assert json.loads(target.read_text()) == {"claudeAiOauth": CLAUDE_LOGIN}
        elif target.exists():
            assert target.read_text() == source.read_text()
        if target.exists():
            assert target.stat().st_mode & 0o777 == 0o600
            target.write_text('{"fixture":"sandbox refreshed copy"}')
        assert config["command"][0] == (agent if backend == "podman" else fake_tool(tmp_path, agent))
        assert (config["command"][1:3] == ["--sandbox", "danger-full-access"]) == (agent == "codex")
        # Only the Git helper for logins added during the run, the privacy hooks, the run's name and the session's
        # bin/ on PATH (sandbox-ai-privacy-check): no variable of the host crosses by default.
        assert re.fullmatch(rf"{agent}-[0-9a-f]{{8}}", config["env"]["SANDBOX_AI_RUN"])
        # (and the agent's switches against its telemetry, --telemetry off: test_telemetry.py).
        telemetry = s.TELEMETRY_ENV[agent]["off"]
        assert {k: v for k, v in config["env"].items() if k not in telemetry and k != "OPENCODE_CONFIG_CONTENT"} == {
            "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "credential.helper", "GIT_CONFIG_VALUE_0": s.RUNTIME_GIT_HELPER,
            "GIT_CONFIG_KEY_1": "core.hooksPath", "GIT_CONFIG_VALUE_1": s.PRIVACY_HOOKS,
            "SANDBOX_AI_RUN": config["env"]["SANDBOX_AI_RUN"],
            "PATH": "/sandbox/session/bin:" + s.RUNTIME.base_env()["PATH"],
            # Claude as root may skip its permission prompts (0.2.63, claude_root_bypass): not in paranoid mode
            **({"IS_SANDBOX": "1"} if agent == "claude" else {}),
            # The default --cpus 2 as a count for the agent's tools, the only other variables.
            **s.load_cpu_count_module().environment("2")} and not config["probe"]
        assert config["env"]["CARGO_BUILD_JOBS"] == "2" and config["env"]["MAKEFLAGS"] == "-j2"
        assert all(config["env"][k] == v for k, v in telemetry.items())
        assert json.loads(config["env"].get("OPENCODE_CONFIG_CONTENT", "{}")) == (
            s.OPENCODE_TELEMETRY_CONFIG if agent == "opencode" else {})
        # Registered for `sandbox-ai net` while it runs.
        assert json.loads((s.runs_dir() / config["env"]["SANDBOX_AI_RUN"] / "run.json").read_text())["agent"] == agent
        hooks = session / "privacy" / "hooks"
        assert all(os.access(hooks / name, os.X_OK) for name in ("pre-commit", "pre-push"))
        # The workspace persists while the sandbox's private home does not.
        (workspace / "result.txt").write_text("persisted")
        return 0
    runner = Mock(side_effect=run)
    monkeypatch.setattr(s, "run_pod" if backend == "podman" else "run_bwrap", runner)
    assert s.main(options) == 0
    runner.assert_called_once()
    assert (workspace / "result.txt").read_text() == "persisted"
    assert ("workspace exists already" in capsys.readouterr().err) == workspace_exists
    if workspace_exists:
        assert (workspace / "existing.txt").read_text() == "operator data"
    if source.exists():
        assert source.read_text() == original
    assert not recorded["home"].exists() and not recorded["session"].exists()


@pytest.mark.parametrize("agent", AGENTS)
@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("mode", ("defaults", "offline", "explicit-only"))
def test_network_policy_matrix(agent, backend, mode, tmp_path):
    """18 combinations cover agent-specific defaults and both deny modes."""
    options = {"defaults": [], "offline": ["--offline"],
               "explicit-only": ["--no-provider-defaults", "--allow-host", "example.org"]}[mode]
    args = s.parse_args([agent, "--backend", backend, *options])
    s.validate(args)
    hosts = s.allowed_hosts(args)
    if mode == "defaults":
        assert hosts == {
            "codex": ["api.openai.com", "chatgpt.com", "auth.openai.com"],
            "claude": ["api.anthropic.com", "console.anthropic.com", "claude.ai", "claude.com", "platform.claude.com"],
            "opencode": ["opencode.ai"],
        }[agent]
    else:
        assert hosts == ([] if mode == "offline" else ["example.org"])
    rules = s.firewall_rules([], ["203.0.113.1"] if hosts else [])
    assert rules.count("policy drop") == 3
    table = nft_sim.Ruleset(rules)
    assert (table.verdict(nft_sim.Packet("203.0.113.1", "tcp", 443)) == "accept") == bool(hosts)
    assert table.verdict(nft_sim.Packet("203.0.113.1", "tcp", 80)) == "drop"
    for proto in ("udp", "tcp"):  # (no nameserver: not a lookup out of the sandbox)
        assert table.verdict(nft_sim.Packet("1.1.1.1", proto, 53)) == "drop"
    assert "add element inet agent_sandbox start_dns" not in rules


@pytest.mark.parametrize("agent", AGENTS)
@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("failure", ("missing-tool", "bad-state-mode", "state-symlink", "foreign-state-owner"))
def test_startup_failure_matrix(agent, backend, failure, tmp_path, monkeypatch):
    """24 failures never launch an agent or copy host credentials."""
    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    monkeypatch.setattr(s.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(s.shutil, "which", lambda name: fake_tool(tmp_path, name))
    runner = Mock(side_effect=AssertionError("agent must not start"))
    prepare = Mock(side_effect=AssertionError("auth must not be read"))
    monkeypatch.setattr(s, "run_pod", runner)
    monkeypatch.setattr(s, "run_bwrap", runner)
    monkeypatch.setattr(s, "prepare_home", prepare)
    if failure == "missing-tool":
        monkeypatch.setattr(s.shutil, "which", lambda name: None)
        message = "Required tool missing"
    elif failure == "bad-state-mode":
        state.chmod(0o755)
        message = "mode 0700"
    elif failure == "state-symlink":
        link = tmp_path / "state-link"
        link.symlink_to(state, target_is_directory=True)
        state = link
        message = "symlink"
    else:
        # Exercise ownership rejection without chown or an elevated process.
        monkeypatch.setattr(s.os, "getuid", lambda: state.stat().st_uid + 1)
        message = "owned by you"
    with pytest.raises(ValueError, match=message):
        s.main([agent, "--backend", backend, "--workspace", str(tmp_path / "work"),
                "--state-dir", str(state), "--offline", "--no-auth"])
    runner.assert_not_called()
    prepare.assert_not_called()


# Claude's own newest-wins sync and write-back have dedicated contracts.
@pytest.mark.parametrize("agent", ("codex", "opencode"))
@pytest.mark.parametrize("backend", BACKENDS)
def test_persistent_auth_refresh_reuse_matrix(agent, backend, tmp_path, monkeypatch):
    """Refreshed private tokens survive restarts; host originals stay unchanged."""
    source = tmp_path / "source.json"
    source.write_text('{"fixture":"old host credentials"}')
    monkeypatch.setattr(s, "auth_sources", lambda name: [(source, s.AUTH_TARGETS[name])])
    monkeypatch.setattr(s.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(s.shutil, "which", lambda name: fake_tool(tmp_path, name))
    calls = []
    def run(args, session, home):
        target = home / s.AUTH_TARGETS[agent]
        calls.append(json.loads(target.read_text())["fixture"])
        target.write_text('{"fixture":"refreshed sandbox credentials"}')
        return 0
    monkeypatch.setattr(s, "run_pod" if backend == "podman" else "run_bwrap", run)
    args = [agent, "--backend", backend, "--workspace", str(tmp_path / "work"),
            "--state-dir", str(tmp_path / "state"), "--offline"]
    assert s.main(args) == s.main(args) == 0
    assert calls == ["old host credentials", "refreshed sandbox credentials"]
    assert json.loads(source.read_text())["fixture"] == "old host credentials"


@pytest.mark.parametrize("allocation_failure", (0, 1, 2, 3))
def test_pipe_allocation_failure_matrix(allocation_failure, tmp_path, monkeypatch):
    real_pipe = os.pipe
    allocated = []
    calls = 0
    def pipe():
        nonlocal calls
        if calls == allocation_failure:
            raise OSError("pipe allocation failed")
        calls += 1
        pair = real_pipe()
        allocated.extend(pair)
        return pair
    monkeypatch.setattr(s.os, "pipe", pipe)
    with pytest.raises(OSError, match="allocation failed"):
        s.run_bwrap(s.parse_args(["codex", "--backend", "bwrap"]), tmp_path, tmp_path)
    for fd in allocated:
        with pytest.raises(OSError):
            os.fstat(fd)


@pytest.mark.parametrize("stage", ("image", "create", "spawn", "wait"))
def test_pod_failure_ownership_matrix(stage, tmp_path, monkeypatch):
    run = Mock()
    if stage in ("image", "create"):
        run.side_effect = ([subprocess.CalledProcessError(1, stage)] if stage == "image"
                           else [Mock(), subprocess.CalledProcessError(1, stage)])
    monkeypatch.setattr(s.subprocess, "run", run)
    popen = Mock(side_effect=OSError("spawn") if stage == "spawn" else None)
    monkeypatch.setattr(s.subprocess, "Popen", popen)
    monkeypatch.setattr(sr, "wait_child", Mock(side_effect=OSError("wait")))
    # (an image that is not there and a pod Podman did not create are said in words: ValueError)
    with pytest.raises((OSError, subprocess.CalledProcessError, ValueError)):
        s.run_pod(s.parse_args(["codex", "--offline"]), tmp_path, tmp_path)
    cleaned = [c for c in run.call_args_list if c.args[0][1:4] == ["pod", "rm", "--force"]]
    assert len(cleaned) == (1 if stage in ("spawn", "wait") else 0)


@pytest.mark.parametrize("parts", ([b'{"child-', b'pid":12345}'], [b'{"child-pid":', b'12345}']))
def test_read_ready_fragmented_json(parts, monkeypatch):
    monkeypatch.setattr(s.select, "select", lambda *a: ([9], [], []))
    monkeypatch.setattr(s.os, "read", Mock(side_effect=parts))
    child = Mock()
    child.poll.return_value = None
    assert s.read_ready(9, child, timeout=1) == {"child-pid": 12345}


@pytest.mark.parametrize("failure", ("timeout", "process-exit", "malformed"))
def test_read_ready_failure_matrix(failure, monkeypatch):
    monkeypatch.setattr(s.select, "select", lambda *a: ([9], [], []) if failure == "malformed" else ([], [], []))
    monkeypatch.setattr(s.os, "read", lambda *a: b'invalid-json')
    child = Mock(returncode=17)
    child.poll.return_value = 17 if failure == "process-exit" else None
    monkeypatch.setattr(s.time, "monotonic", Mock(side_effect=[0, 0.1, 0.2, 2]))
    with pytest.raises(RuntimeError, match="status 17" if failure == "process-exit" else "Timed out"):
        s.read_ready(9, child, timeout=1)


@pytest.mark.parametrize("failure", ("prctl", "nft-install", "nft-list", "guard-command", "spawn"))
def test_bootstrap_failure_matrix(failure, monkeypatch, tmp_path):
    # Inside a sandbox-ai sandbox these paths exist (e.g. gui.json starts Xvfb through Popen).
    for name in ("SESSION_CONFIG", "GUI_CONFIG", "LOG_DIR", "CONTROL_DIR"):
        monkeypatch.setattr(s.RUNTIME, name, tmp_path / "missing" / name)
    # (its own firewall file: the sandbox's real /sandbox/session/firewall.nft may hold the SYN gate's record rules,
    # and a refused load is then tried once more without them - one more nft call than this table has)
    firewall = tmp_path / "firewall.nft"
    firewall.write_text("table inet agent_sandbox {\n chain output { type filter hook output priority 0; }\n}\n")
    monkeypatch.setattr(s.RUNTIME, "FIREWALL_FILE", firewall)
    monkeypatch.setattr(s.os, "getpid", lambda: 1)
    libc = Mock()
    libc.prctl.return_value = -1 if failure == "prctl" else 0
    monkeypatch.setattr(s.RUNTIME.ctypes, "CDLL", lambda *a, **kw: libc)
    run = Mock()
    if failure in ("nft-install", "nft-list"):
        run.side_effect = ([subprocess.CalledProcessError(1, "nft")] if failure == "nft-install"
                           else [Mock(), subprocess.CalledProcessError(1, "nft")])
    monkeypatch.setattr(s.subprocess, "run", run)
    monkeypatch.setattr(sr, "namespace_state", lambda: {})
    monkeypatch.setattr(sr, "firejail_command", Mock(side_effect=OSError("guard") if failure == "guard-command" else None))
    popen = Mock(side_effect=OSError("spawn"))
    monkeypatch.setattr(s.subprocess, "Popen", popen)
    with pytest.raises((OSError, RuntimeError, subprocess.CalledProcessError)):
        s.inner_bootstrap()
    assert popen.call_count == (1 if failure == "spawn" else 0)
