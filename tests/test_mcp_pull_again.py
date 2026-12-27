"""`sandbox-ai mcp pull NAME [--image REF@sha256:DIGEST]` (direct-fix round 0.2.87, audit 3 G5): an MCP server's image
Podman lost, pulled again by its digest - the fix a start's plan offers for it is this command of sandbox-ai's own
now, which the app and the web interface run on the host as a button (`podman pull` was shown to copy there). End to
end through ./sandbox-ai with the fake Podman (tests/live_fakes.py)."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402

IMAGE = "ghcr.io/x/jadx@sha256:" + "d" * 64


@pytest.fixture
def host(tmp_path):
    found = F.Host(tmp_path / "h")
    path = found.home / ".config/sandbox-ai/mcp.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"jadx": {"image": IMAGE, "network": "none"}}))
    return found


def registry(host, *images):
    """The fake registry finds IMAGES (FAKE_PODMAN_REGISTRY: a file with their JSON list)."""
    path = host.directory / "registry.json"
    path.write_text(json.dumps(list(images)))
    host.env["FAKE_PODMAN_REGISTRY"] = str(path)


def pulls(host):
    return [call for call in host.calls() if call[:1] == ["pull"]]


def test_the_image_is_pulled_again_by_its_digest(host):
    registry(host, IMAGE)
    done = host.run("mcp", "pull", "jadx")
    assert done.returncode == 0, done.stderr
    assert pulls(host) and pulls(host)[-1][-1] == IMAGE
    again = host.run("mcp", "pull", "jadx")
    assert again.returncode == 0 and "there already" in again.stdout and len(pulls(host)) == 1


def test_the_image_the_start_names_is_pulled(host):
    other = "ghcr.io/y/jadx@sha256:" + "e" * 64
    registry(host, other)
    done = host.run("mcp", "pull", "jadx", "--image", other)
    assert done.returncode == 0, done.stderr
    assert pulls(host)[-1][-1] == other


@pytest.mark.parametrize("args, said", [(("nosuch",), "Unknown MCP server"),
                                        (("jadx", "--image", "ghcr.io/x/jadx:1"), "not pinned by its digest")])
def test_nothing_unpinned_or_unknown_is_pulled(host, args, said):
    done = host.run("mcp", "pull", *args)
    assert done.returncode != 0 and said in done.stderr and not pulls(host)
