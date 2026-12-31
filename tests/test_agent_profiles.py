"""Agent image selection and network separation, without host credentials."""
import importlib.util
import ipaddress
import json
import re
import os
import shutil
import stat
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nft_sim  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def build_hash_label(agent):
    """--label sandbox-ai.build-hash=HASH as `sandbox-ai build` adds it (0.2.3: an image built from an older
    Containerfile is named by `sandbox-ai outdated`): the hash images.py gives for this agent's Containerfile and files."""
    spec = importlib.util.spec_from_file_location("images_for_profiles_tests", ROOT / "sandbox" / "images.py")
    images = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(images)
    return ["--label", f"{images.BUILD_HASH_LABEL}={images.build_hash(agent)}"]
SPEC = importlib.util.spec_from_file_location("agent_profiles", ROOT / "sandbox/agent_sandbox.py")
s = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s)
HOSTS = {
    "codex": ["api.openai.com", "chatgpt.com", "auth.openai.com"],
    "claude": ["api.anthropic.com", "console.anthropic.com", "claude.ai", "claude.com", "platform.claude.com"],
    "opencode": ["opencode.ai"],
}
PACKAGES = {"codex": "@openai/codex", "claude": "@anthropic-ai/claude-code", "opencode": "opencode-ai"}


@pytest.mark.parametrize("agent", HOSTS)
def test_launcher_selects_agent_image_and_preserves_explicit_override(agent):
    args = s.parse_args([agent])
    assert args.image == f"localhost/{agent}-sandbox:latest"
    create, run = s.pod_commands(args, "owned", Path("/tmp/session"), Path("/tmp/home"))
    assert create[create.index("--infra-image") + 1] == args.image
    assert run[run.index("--entrypoint=/usr/bin/python3") + 1] == args.image
    assert s.parse_args([agent, "--image", "localhost/custom:reviewed"]).image == "localhost/custom:reviewed"


@pytest.mark.parametrize("agent", HOSTS)
def test_generated_firewall_and_hosts_only_include_selected_agent(agent, tmp_path, monkeypatch):
    # Distinct fixture addresses make accidental cross-provider permissions visible.
    addresses = {host: str(ipaddress.ip_address("203.0.113.1") + i)
                 for i, host in enumerate(host for hosts in HOSTS.values() for host in hosts)}
    monkeypatch.setattr(s.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(s.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(s, "prepare_home", lambda *args: [])
    def resolve(args, hosts):
        assert hosts == HOSTS[agent]
        assert args.image == f"localhost/{agent}-sandbox:latest"
        return {host: [addresses[host]] for host in hosts}
    monkeypatch.setattr(s, "resolve_pod_hosts", resolve)
    def run(args, session, home):
        rules = (session / "firewall.nft").read_text()
        pinned = (session / "hosts").read_text()
        for host, address in addresses.items():
            assert (f" {host}\n" in pinned) == (host in HOSTS[agent])
            # (the allow-list is in a set since 0.2.83: the packet's verdict says what is let through) - what the start
            # allows, without the chain "peek": an HTTPS connection to any address reaches the proxy, which reads its name
            # before anything is decided (tests/test_peek_before_asking.py), never the address itself
            allowed = rules.replace("\n  jump peek\n", "\n")
            assert (nft_sim.Ruleset(allowed).verdict(nft_sim.Packet(address, "tcp", 443)) == "accept") == (host in HOSTS[agent])
            packet = nft_sim.Packet(address, "tcp", 443)
            assert nft_sim.Ruleset(rules).verdict(packet) == "accept" and packet.dst == "127.0.0.1"
        assert rules.count("policy drop") == 3
        return 0
    monkeypatch.setattr(s, "run_pod", run)
    assert s.main([agent, "--workspace", str(tmp_path / "work"), "--no-auth"]) == 0


@pytest.mark.parametrize("agent", HOSTS)
def test_explicit_host_extension_is_local_to_invocation(agent):
    args = s.parse_args([agent, "--allow-host", "extra.example.org", "--allow-host", HOSTS[agent][0]])
    assert s.allowed_hosts(args) == [*HOSTS[agent], "extra.example.org"]
    for other in HOSTS:
        assert s.allowed_hosts(s.parse_args([other])) == HOSTS[other]
    assert s.allowed_hosts(s.parse_args([agent, "--no-provider-defaults", "--allow-host", "extra.example.org"])) == ["extra.example.org"]


def user_bus():
    try:
        return stat.S_ISSOCK(os.stat(f"/run/user/{os.getuid()}/bus").st_mode)
    except OSError:
        return False


# Without a systemd user session every local build runs with cgroupfs (sandbox-ai build): its global option
# comes first. On a desktop login there is none.
CGROUPS = [] if user_bus() else ["--cgroup-manager=cgroupfs"]


@pytest.fixture
def fake_podman(tmp_path, monkeypatch):
    executable = tmp_path / "podman"
    log = tmp_path / "build.json"
    # (its builds only: a build also asks for the images there - the version it replaces, a team image - and this
    #  Podman has none: it answers nothing)
    executable.write_text("#!/usr/bin/python3\nimport json,os,sys\nfrom pathlib import Path\n"
                          "if 'build' in sys.argv[1:5]: Path(os.environ['BUILD_LOG']).write_text(json.dumps(sys.argv[1:]))\n")
    executable.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path) + ":/usr/bin:/bin")
    monkeypatch.setenv("BUILD_LOG", str(log))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))  # no image extensions of whoever runs this
    return log


@pytest.mark.parametrize("agent", HOSTS)
@pytest.mark.parametrize("remote", [False, True])
def test_builder_selects_one_recipe_and_image(agent, remote, fake_podman):
    options = ["--podman-url", "unix:///tmp/test-engine.sock"] if remote else []
    version = f"{agent.upper()}_VERSION=1.2.3"
    result = subprocess.run([str(ROOT / "sandbox-ai"), "build", *options, agent, "--build-arg", version], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(fake_podman.read_text()) == [
        *(["--remote", "--url", "unix:///tmp/test-engine.sock"] if remote else CGROUPS),
        "build", "--tag", f"localhost/{agent}-sandbox:latest", "--tag", f"localhost/{agent}-sandbox:base", "--file",
        str(ROOT / "sandbox" / f"Containerfile.{agent}"), "--pull=newer", "--label", "sandbox-ai.agent-version=1.2.3",
        *build_hash_label(agent), "--build-arg", version, str(ROOT / "sandbox")]
    recipe = (ROOT / "sandbox" / f"Containerfile.{agent}").read_text()
    assert f'"{PACKAGES[agent]}@${{{agent.upper()}_VERSION}}"' in recipe
    assert f"RUN {agent} --version" in recipe
    for other, package in PACKAGES.items():
        if other != agent:
            assert package not in recipe
            assert f"{other.upper()}_VERSION" not in recipe
    assert "build-essential" not in recipe
    # (pinned by digest, a release at least 14 days old: review 0.2.87 R3-3)
    assert re.search(r"ARG NODE_IMAGE=docker\.io/library/node:\d+\.\d+\.\d+-bookworm-slim@sha256:[0-9a-f]{64}\n", recipe)
    assert "FROM ${NODE_IMAGE}" in recipe and "node:22" not in recipe
    assert "python3-pip python3-venv" in recipe
    for package in ("xvfb", "x11vnc", "x11-utils", "fonts-liberation", "libnss3", "libgbm1", "libgtk-3-0", "libasound2"):
        assert f" {package} " in recipe, package
    for package in ("git", "vim", "netcat-traditional", "bind9-dnsutils", "iputils-ping", "iproute2", "traceroute",
                    "python3", "curl", "wget", "openssh-client", "jq", "openssl"):
        assert f" {package} " in recipe, package
    # gh from GitHub's signed apt repository, checked at build time.
    assert "signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages" in recipe
    assert "apt-get install -y --no-install-recommends gh " in recipe and "RUN gh --version" in recipe
    assert "FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv" in recipe
    assert "COPY --from=uv /uv /uvx /usr/local/bin/" in recipe
    assert "RUN python3 -m pip --version && uv --version" in recipe
    assert not (ROOT / "sandbox/Containerfile").exists()


@pytest.mark.parametrize("options", [[], ["unknown"], ["--build-arg", "CODEX_VERSION=latest"], ["--podman-url"],
                                     ["--podman-url", "unix:///tmp/engine"], ["--pin"], ["--pin", "1.2.3", "all"],
                                     ["--pin", "1.2; rm -rf /", "codex"], ["--uv", "x y", "codex"],
                                     ["codex", "--build-arg", "CODEX_VERSION=latest"],
                                     ["codex", "--build-arg=CODEX_VERSION="],
                                     ["--pin", "1.0.0", "codex", "--build-arg", "CODEX_VERSION=2.0.0"]])
def test_builder_rejects_missing_or_unknown_agent_before_podman(options, fake_podman):
    result = subprocess.run([str(ROOT / "sandbox-ai"), "build", *options], capture_output=True, text=True)
    assert result.returncode == 2
    assert "Usage:" in result.stderr or "sandbox-ai build:" in result.stderr
    # review 6 L6: the errors name the command the user is told to type
    assert not [line for line in result.stderr.splitlines()
                if line.startswith("sandbox-build-image:")]
    assert not fake_podman.exists()


@pytest.fixture
def fake_npm(tmp_path):
    executable = tmp_path / "npm"
    executable.write_text("#!/usr/bin/python3\nimport sys\nprint({'@openai/codex': '9.1.0', '@anthropic-ai/claude-code': '9.2.0', 'opencode-ai': '9.3.0'}[sys.argv[2]])\n")
    executable.chmod(0o700)


def reviewed(agent):
    """The release sandbox-ai reviewed for AGENT: its Containerfile's ARG."""
    text = (ROOT / "sandbox" / f"Containerfile.{agent}").read_text()
    return re.search(rf"^ARG {agent.upper()}_VERSION=(\S+)$", text, re.M).group(1)


@pytest.mark.parametrize("newest", [False, True])
@pytest.mark.parametrize("agent", HOSTS)
def test_builder_pins_latest_release_and_refreshes_base(agent, newest, fake_podman, fake_npm):
    """The reviewed release by default (no lookup); --newest: the newest npm release."""
    result = subprocess.run([str(ROOT / "sandbox-ai"), "build", *(["--newest"] if newest else []), agent],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    version = {"codex": "9.1.0", "claude": "9.2.0", "opencode": "9.3.0"}[agent] if newest else reviewed(agent)
    assert json.loads(fake_podman.read_text()) == [
        *CGROUPS, "build", "--tag", f"localhost/{agent}-sandbox:latest", "--tag", f"localhost/{agent}-sandbox:base",
        "--file", str(ROOT / "sandbox" / f"Containerfile.{agent}"), "--pull=newer",
        "--build-arg", f"{agent.upper()}_VERSION={version}", "--label", f"sandbox-ai.agent-version={version}",
        *build_hash_label(agent), str(ROOT / "sandbox")]


def test_builder_all_builds_every_image(tmp_path, fake_npm, monkeypatch):
    """build all: every agent's image first (in this order), then team, Cairn, browser, VPN and Tor, one build each:
    one that fails (here the browser's, whose base digest the fake Podman cannot name) stops none of the others."""
    log = tmp_path / "builds.log"
    (tmp_path / "podman").write_text(f"#!/bin/sh\necho \"$*\" >> {log}\n")
    (tmp_path / "podman").chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path) + ":/usr/bin:/bin")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    result = subprocess.run([str(ROOT / "sandbox-ai"), "build", "all"], capture_output=True, text=True)
    lines = [line for line in log.read_text().splitlines() if line.split()[len(CGROUPS):len(CGROUPS) + 1] == ["build"]]
    agents = ("codex", "claude", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot",
              "letta", "pi", "omp", "vibe", "zcode")
    assert [line.split()[2 + len(CGROUPS)] for line in lines][:len(agents)] == [
        f"localhost/{a}-sandbox:latest" for a in agents]
    assert all(line.split()[:len(CGROUPS)] == CGROUPS for line in lines[:len(agents)])
    assert f"CLAUDE_VERSION={reviewed('claude')}" in lines[1]
    for label in ("team", "cairn", "browser", "vpn", "tor"):
        assert f": {label}\n" in result.stderr + "\n", result.stderr
    assert "built" in result.stderr.splitlines()[-1]


def test_builder_without_npm_queries_registry_with_python(tmp_path, monkeypatch):
    log = tmp_path / "build.json"
    (tmp_path / "podman").write_text("#!/usr/bin/python3\nimport json,os,sys\n"
                                     "if 'build' in sys.argv[1:5]: open(os.environ['BUILD_LOG'],'w').write(json.dumps(sys.argv[1:]))\n")
    # Stand-in python3: answers only for the exact unencoded registry URL.
    (tmp_path / "python3").write_text("#!/bin/sh\n[ \"$4\" = https://registry.npmjs.org/@anthropic-ai/claude-code/latest ] && echo 7.7.7\n")
    for name in ("podman", "python3"):
        (tmp_path / name).chmod(0o700)
    # Only the tools the script needs: on usr-merged hosts /bin is /usr/bin and
    # would expose a real npm, bypassing the registry fallback under test.
    for tool in ("readlink", "dirname"):
        found = shutil.which(tool)
        assert found, f"test needs {tool} on PATH"
        (tmp_path / tool).symlink_to(found)
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("BUILD_LOG", str(log))
    monkeypatch.setenv("SANDBOX_AI_PYTHON", sys.executable)  # images.py checks the extensions, not the stand-in
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    # build_image.sh itself (what sandbox-ai build runs): python3 on PATH is the stand-in, it could not run main.py
    result = subprocess.run(["/bin/bash", str(ROOT / "sandbox/build_image.sh"), "--newest", "claude"], capture_output=True,
                            text=True)
    assert result.returncode == 0, result.stderr
    assert "CLAUDE_VERSION=7.7.7" in json.loads(log.read_text())


def test_builder_rejects_unexpected_version_before_building(tmp_path, monkeypatch, fake_podman):
    (tmp_path / "npm").write_text("#!/bin/sh\necho '1.0.0; rm -rf /'\n")
    (tmp_path / "npm").chmod(0o700)
    result = subprocess.run([str(ROOT / "sandbox-ai"), "build", "--newest", "codex"], capture_output=True, text=True)
    assert result.returncode != 0
    assert "unexpected version" in result.stderr
    assert not fake_podman.exists()


def test_builder_all_goes_on_when_one_version_lookup_fails(tmp_path, fake_podman):
    """build all builds each image on its own: Claude Code's version lookup failing stops its build only (no image
    of it is made), the others are built, and the end says which failed."""
    (tmp_path / "npm").write_text("#!/bin/sh\n[ \"$2\" = @anthropic-ai/claude-code ] && exit 1\necho 1.2.3\n")
    (tmp_path / "npm").chmod(0o700)
    result = subprocess.run([str(ROOT / "sandbox-ai"), "build", "--newest", "all"], capture_output=True, text=True)
    assert result.returncode != 0
    assert "failed: " in result.stderr and "claude" in result.stderr.splitlines()[-1]


def test_builder_refuses_removed_update_option(fake_podman):
    """--update was a no-op kept for compatibility; it is gone like any unknown option."""
    result = subprocess.run([str(ROOT / "sandbox-ai"), "build", "--update", "claude"], capture_output=True, text=True)
    assert result.returncode == 2 and "codex|claude|opencode" in result.stderr
    assert "--update" not in subprocess.run([str(ROOT / "sandbox-ai"), "build", "--help"],
                                            capture_output=True, text=True).stdout
    assert not fake_podman.exists()


def test_builder_help_does_not_build(fake_podman):
    result = subprocess.run([str(ROOT / "sandbox-ai"), "build", "--help"], capture_output=True, text=True)
    assert result.returncode == 0
    assert "codex, claude, opencode" in result.stdout
    assert not fake_podman.exists()


@pytest.mark.parametrize("args", [["claude", "--help"], ["claude", "-h"], ["--pin", "1.0.42", "claude", "--help"],
                                  ["claude", "codex", "--help"], ["all", "--help"], ["team", "--help"],
                                  ["myvariant", "--help"]])
def test_builder_help_after_a_target_is_builds_own_help(args, fake_podman):
    """`sandbox-ai build NAME --help` showed Podman's `build --help` (everything after the target goes to
    `podman build`): it is build's own help now, as `build --help` is, and nothing is built."""
    result = subprocess.run([str(ROOT / "sandbox-ai"), "build", *args], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("Usage:  sandbox-ai build [OPTIONS] TARGET...") and "codex, claude, opencode" in result.stdout
    assert not fake_podman.exists()


@pytest.mark.parametrize("scenario", ["reviewed", "newest", "pinned", "bases"])
def test_builder_defaults_to_the_reviewed_release_and_pins_on_request(scenario, fake_podman, fake_npm):
    """Without flags every build takes the release sandbox-ai reviewed (review 0.2.87 R3-3: "latest" was whatever npm
    had that morning); --newest the newest, --pin/--uv/--node fix versions."""
    options = {"reviewed": ["claude"], "newest": ["--newest", "claude"], "pinned": ["--pin", "1.0.42", "claude"],
               "bases": ["--uv", "0.5.11", "--node", "docker.io/library/node@sha256:abc", "claude"]}[scenario]
    result = subprocess.run([str(ROOT / "sandbox-ai"), "build", *options], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    args = json.loads(fake_podman.read_text())
    version = {"pinned": "1.0.42", "newest": "9.2.0"}.get(scenario, reviewed("claude"))
    assert f"CLAUDE_VERSION={version}" in args and f"sandbox-ai.agent-version={version}" in args
    assert ("(pinned)" in result.stderr) == (scenario == "pinned")
    assert ("(reviewed)" in result.stderr) == (scenario in ("reviewed", "bases"))
    if scenario == "bases":
        assert "UV_VERSION=0.5.11" in args and "NODE_IMAGE=docker.io/library/node@sha256:abc" in args


AGENT_IMAGES = ("claude", "codex", "dsh", "goose", "hermes", "letta", "nanobot", "opencode", "opencode2", "openhands",
                "omp", "pi", "qwen", "team", "vibe", "zcode")


@pytest.mark.parametrize("agent", AGENT_IMAGES)
def test_every_agent_image_has_rsync(agent):
    """rsync in every agent's image (user 2026-12-10: "alle unsere agents sollen in ihrem images rsync haben"), installed
    with the image's other tools from its distribution's packages."""
    recipe = (ROOT / "sandbox" / f"Containerfile.{agent}").read_text()
    assert re.search(r"apt-get install -y --no-install-recommends \\\n(?:.*\\\n)*?.* rsync[ \\]", recipe), agent


def test_the_agent_image_list_is_complete():
    """Every agent's recipe is in AGENT_IMAGES (a new agent gets rsync too): the Containerfiles of the agents, not of
    the services beside them."""
    services = {"artex", "browser", "cairn", "ssh", "tor", "torbrowser", "vpn"}
    found = {path.name.split(".", 1)[1] for path in (ROOT / "sandbox").glob("Containerfile.*")
             if not path.name.endswith(".lock")} - services
    assert found == set(AGENT_IMAGES)
