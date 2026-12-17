"""ARTEX's own image, really built (`sandbox-ai build artex`): the build runs every check of Containerfile.artex - the
reviewed source, REMOVE and the patches with the source stage's own checks, the console's and the server's builds,
sandbox-ai's Go tests of its patches, the built binary's checks - and these look at what came out. Live 2026-12-17:
the source stage failed on a check that no test ran (the other ARTEX tests fake Podman or need ARTEX_SOURCE), so the
image is built in CI (the job "agents-live", artex) and checked here.

Needs Podman and the image localhost/sandbox-ai-artex (sandbox-ai build artex). Run: python -m pytest -v --agent-live
tests/test_artex_live.py."""
import subprocess

import pytest

import live_agents as L

IMAGE = "localhost/sandbox-ai-artex:latest"
SKIP = L.skip_reason([IMAGE], mcp=False)
COMMIT = "253a8eeac3b278cd4ff383674a31a0edcc34e143"

pytestmark = [pytest.mark.agent_live, pytest.mark.skipif(SKIP is not None, reason=SKIP or "")]


def inside(*command):
    """COMMAND in a throwaway container of the image, without its entry point and without a network."""
    return subprocess.run(["podman", "run", "--rm", "--network=none", "--entrypoint", command[0], IMAGE, *command[1:]],
                          capture_output=True, text=True, timeout=300)


def test_the_image_is_artex_s_of_the_reviewed_commit():
    done = subprocess.run(["podman", "image", "inspect", "--format",
                           '{{index .Labels "sandbox-ai.role"}} {{index .Labels "sandbox-ai.artex-commit"}}', IMAGE],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == ["artex", COMMIT]
    source = inside("cat", "/opt/artex/SOURCE")
    assert source.returncode == 0 and f"commit {COMMIT}" in source.stdout, source.stderr


def test_the_binary_has_sandbox_ai_s_changes_and_no_self_update_or_exit_ip_service():
    flags = inside("/opt/artex/bin/artex", "-h")
    assert "-admin-password-file" in flags.stdout + flags.stderr
    for absent in ("api.ipify.org", "ifconfig.me", "artex/selfupdate"):
        found = inside("grep", "-aqF", "--", absent, "/opt/artex/bin/artex")
        assert found.returncode == 1, (absent, found.returncode, found.stderr)


def test_no_package_manager_is_left_to_install_at_run_time():
    for tool in ("npm", "npx"):
        assert inside("sh", "-c", f"command -v {tool}").returncode != 0, tool
    assert inside("playwright-mcp", "--version").returncode == 0  # (the pinned browser MCP, not npx)
