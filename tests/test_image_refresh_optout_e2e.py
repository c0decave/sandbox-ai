"""The opt-outs of the images' background rebuild, through the real ./sandbox-ai with only Podman faked (live_fakes.py).

User report 2026-12-28 (five times on the Mac): a test copy of sandbox-ai (another version, its own XDG folders)
started a session with SANDBOX_AI_NO_AUTO_BUILD=1, or with --image, or --offline - and a background rebuild retagged
localhost/codex-sandbox:latest and removed the image the user's own sessions ran on. The day's run a command starts
without a timer (`update --scheduled`, updates.cli_hint) read nothing of SANDBOX_AI_NO_AUTO_BUILD, and a start with
--image or --offline began the background build of its image all the same.

- SANDBOX_AI_NO_AUTO_BUILD=1: neither a start nor the timer's run builds or refreshes an image.
- a start with an explicit --image, or --offline, begins no background build (the image is said outdated by
  `sandbox-ai outdated`, as before).
"""
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from live_fakes import Host  # noqa: E402

OLD = {"sandbox-ai.build-hash": "0" * 64, "sandbox-ai.agent-version": "1.0.0"}
QUIET = {"update_mode": "off", "mcp_update_mode": "off", "toolchain_update_mode": "off", "packages_sync": "off"}
IMAGE = "localhost/codex-sandbox:latest"


def quiet(host):
    path = host.home / ".config/sandbox-ai/defaults.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, **QUIET}))


def built(host):
    return [call for call in host.builds() if IMAGE in " ".join(call)]


def no_build_within(host, seconds=8.0):
    """No build of the image within SECONDS (a background build would begin at once)."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        if built(host):
            return False
        time.sleep(0.5)
    return not built(host)


def test_e2e_no_auto_build_keeps_the_timers_run_from_rebuilding_an_image(tmp_path):
    host = Host(tmp_path / "h")
    quiet(host)
    made = host.run("codex", "--name", "kept1", env={"FAKE_PODMAN_RUN": "0:0"}, timeout=300)
    assert "kept1 keeps its HOME" in made.stderr, made.stderr[-2000:]
    host.add_image(IMAGE, labels=OLD)
    before = len(built(host))  # (the kept start built its missing image itself)
    ran = host.run("update", "--scheduled", env={"SANDBOX_AI_NO_AUTO_BUILD": "1"}, timeout=600)
    assert ran.returncode == 0, ran.stdout + ran.stderr
    assert len(built(host)) == before, "SANDBOX_AI_NO_AUTO_BUILD=1: the run (begun by a command of such a copy) " \
                                       "builds nothing"
    assert not (host.home / ".local/state/sandbox-ai/image-refresh.json").exists() or \
        "images" not in json.loads((host.home / ".local/state/sandbox-ai/image-refresh.json").read_text())
    ran = host.run("update", "--scheduled", timeout=600)
    assert len(built(host)) == before + 1, "without it the run rebuilds the stale image the kept start names (the feature stays)"


def test_e2e_a_start_with_no_auto_build_begins_no_background_build(tmp_path):
    host = Host(tmp_path / "h")
    quiet(host)
    host.add_image(IMAGE, labels=OLD)
    started = host.run("codex", env={"FAKE_PODMAN_RUN": "0:0", "SANDBOX_AI_NO_AUTO_BUILD": "1"}, timeout=300)
    assert "a newer image" not in started.stderr, started.stderr[-2000:]
    assert no_build_within(host)
    assert host.leftovers(wait=10) == {}


def test_e2e_a_start_with_an_explicit_image_begins_no_background_build(tmp_path):
    host = Host(tmp_path / "h")
    quiet(host)
    host.add_image(IMAGE, labels=OLD)
    started = host.run("codex", "--image", IMAGE, env={"FAKE_PODMAN_RUN": "0:0"}, timeout=300)
    runs = [call for call in host.calls() if call[:2] == ["run", "--rm"] and "--pod" in call]
    assert runs, "the start went on with the image named: " + started.stderr[-1500:]
    assert "a newer image" not in started.stderr, started.stderr[-2000:]
    assert no_build_within(host), "--image names the image to run: it is never rebuilt in the background"
    assert host.leftovers(wait=10) == {}


def test_e2e_an_offline_start_begins_no_background_build(tmp_path):
    host = Host(tmp_path / "h")
    quiet(host)
    host.add_image(IMAGE, labels=OLD)
    started = host.run("codex", "--offline", env={"FAKE_PODMAN_RUN": "0:0"}, timeout=300)
    runs = [call for call in host.calls() if call[:2] == ["run", "--rm"] and "--pod" in call]
    assert runs, "the start went on: " + started.stderr[-1500:]
    assert "a newer image" not in started.stderr, started.stderr[-2000:]
    assert no_build_within(host), "--offline: no background build (it needs the network)"
    assert host.leftovers(wait=10) == {}
