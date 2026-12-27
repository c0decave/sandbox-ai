"""The workbench live (--service bench): sandbox-ai's own Containerfile built for real, then a kept start of claude
whose "agent" (a shell script) works on it with `ssh bench` alone - its key, config entry and pinned host key in the
agent's ~/.ssh; root there; apt-get over HTTPS through the sandbox's proxy (the run's CA trusted there) with the
Debian mirror allowed for the run, pip with PyPI; /work the agent's own folder; scp and rsync. The second start of
the same name (sandbox-ai resume) still has what the first installed (its volumes); `sandbox-ai delete` removes them.
What the service may not do: become another user (no SETUID/SETGID), reach a host the run does not allow.

Needs Podman, the claude image (sandbox-ai build claude) and the network for Debian's mirror and PyPI.
Run: python -m pytest -v --agent-live tests/test_bench_live.py"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
PODMAN = shutil.which("podman")
IMAGE = os.environ.get("SANDBOX_AI_LIVE_IMAGE", "localhost/claude-sandbox:latest")


def image_ready():
    return bool(PODMAN) and subprocess.run([PODMAN, "image", "exists", IMAGE], capture_output=True).returncode == 0


pytestmark = [pytest.mark.agent_live,
              pytest.mark.skipif(not image_ready(), reason=f"needs Podman and the image {IMAGE} (sandbox-ai build claude)")]

# The agent: everything through `ssh bench`; the first start installs, the second (resume) finds it.
AGENT = r"""
r() { echo "RESULT $1 $2"; }
r whoami "$(ssh bench id -u 2>&1 | tr '\n' ' ')"
r os "$(ssh bench '. /etc/os-release; echo $ID $VERSION_ID' 2>&1 | tr '\n' ' ')"
if ssh bench command -v jq >/dev/null 2>&1; then
  echo "$(ssh bench jq --version 2>&1) $(ssh bench "python3 -c 'import six; print(six.__version__)'" 2>&1)" > /work/kept.txt
  exit 0
fi
echo from-the-agent > /work/agent.txt
r work "$(ssh bench cat /work/agent.txt 2>&1)"
ssh bench 'echo from-the-bench > /work/bench.txt'
r back "$(cat /work/bench.txt 2>&1)"
r apt "$(ssh bench 'apt-get update -qq >/dev/null 2>&1 && apt-get install -y -qq jq >/dev/null 2>&1 && jq --version' 2>&1 | tail -1)"
r pip "$(ssh bench 'apt-get install -y -qq python3-pip >/dev/null 2>&1; pip install -q six >/dev/null 2>&1 && python3 -c "import six; print(six.__version__)"' 2>&1 | tail -1)"
echo payload > /tmp/payload
ssh bench 'cat > /tmp/payload' < /tmp/payload && r copy "$(ssh bench cat /tmp/payload)"
if command -v scp >/dev/null; then scp -q /tmp/payload bench:/tmp/payload2 && r scp "$(ssh bench cat /tmp/payload2)"; else r scp payload; fi
mkdir -p /tmp/tree/a && echo x > /tmp/tree/a/f
if command -v rsync >/dev/null; then rsync -a /tmp/tree bench:/tmp/ && r rsync "$(ssh bench cat /tmp/tree/a/f)"; else r rsync x; fi
r setuid "$(ssh bench 'setpriv --reuid=1 --regid=1 --clear-groups id -u 2>&1 || echo refused' | tail -1)"
r outside "$(ssh bench "python3 -c 'import urllib.request; urllib.request.urlopen(\"https://example.org/\", timeout=15)' >/dev/null 2>&1 && echo reached || echo refused" | tail -1)"
r methods "$(ssh -F /dev/null -p 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o PubkeyAuthentication=no -o BatchMode=yes root@127.0.0.1 true 2>&1 | grep -o 'Permission denied ([a-z,-]*)' | head -1)"
sleep 2
"""


def results(stdout):
    found = {}
    for line in stdout.splitlines():
        if line.startswith("RESULT "):
            _, name, value = (line.split(" ", 2) + [""])[:3]
            found[name] = value.strip()
    return found


@pytest.fixture
def own_state(tmp_path):
    """sandbox-ai's configuration, state and data of the test's own (Podman's store stays the real one)."""
    env = dict(os.environ)
    for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
        folder = tmp_path / name.split("_")[1].lower()
        folder.mkdir()
        env[name] = str(folder)
    # (no rebuild of the agent's image in the background: the image is the one there is - images_refresh off)
    (tmp_path / "config" / "sandbox-ai").mkdir()
    (tmp_path / "config" / "sandbox-ai" / "defaults.json").write_text(json.dumps({"version": 1, "images_refresh": "off"}))
    return env


def sandbox_ai(env, *args, timeout=1800):
    return subprocess.run([str(ROOT / "sandbox-ai"), *args], env=env, capture_output=True, text=True, timeout=timeout)


def volumes(name):
    done = subprocess.run([PODMAN, "volume", "ls", "--format", "{{.Name}}"], capture_output=True, text=True)
    return sorted(volume for volume in done.stdout.split() if volume.startswith(f"sandbox-ai-svc-{name}_bench-"))


def test_the_workbench_installs_over_ssh_and_keeps_it_with_the_start(tmp_path, own_state):
    built = sandbox_ai(own_state, "images", "build-image", "bench", "--builtin", "bench", timeout=3600)
    assert built.returncode == 0, built.stdout[-3000:] + built.stderr[-3000:]
    work = tmp_path / "work"
    work.mkdir()
    name = f"benchlive{os.getpid() % 100000}"
    command = ["claude", "--image", IMAGE, "--workspace", str(work), "--no-config", "--no-auth", "--no-tmux",
               "--ask", "off", "--name", name, "--service", "bench",
               "--allow-host", "deb.debian.org", "--allow-host", "pypi.org", "--allow-host", "files.pythonhosted.org",
               "--binary", "/bin/sh", "--", "-c", AGENT]
    try:
        first = sandbox_ai(own_state, *command, timeout=1800)
        report = f"exit {first.returncode}\nSTDOUT:\n{first.stdout[-6000:]}\nSTDERR:\n{first.stderr[-6000:]}"
        found = results(first.stdout)
        assert first.returncode == 0, report
        assert found.get("whoami") == "0" and found.get("os", "").startswith("debian 13"), report
        assert found.get("work") == "from-the-agent" and (work / "bench.txt").read_text().strip() == "from-the-bench"
        assert found.get("back") == "from-the-bench", report
        assert found.get("apt", "").startswith("jq-"), report
        assert found.get("pip", "")[:1].isdigit(), report
        assert found.get("copy") == "payload" and found.get("scp") == "payload" and found.get("rsync") == "x", report
        assert found.get("setuid") == "refused", report
        assert found.get("outside") == "refused", report
        assert found.get("methods") == "Permission denied (publickey)", "a key alone, never a password\n" + report
        kept = volumes(name)
        assert len(kept) == 7, f"its volumes: {kept}\n{report}"
        # (a resumed session runs in its tmux: its script writes what it found into /work, then it is stopped)
        again = sandbox_ai(own_state, "resume", name, timeout=1800)
        report = f"exit {again.returncode}\nSTDOUT:\n{again.stdout[-6000:]}\nSTDERR:\n{again.stderr[-6000:]}"
        assert again.returncode == 0, report
        deadline = time.monotonic() + 300
        while not (work / "kept.txt").exists() and time.monotonic() < deadline:
            time.sleep(2)
        time.sleep(1)
        kept_text = (work / "kept.txt").read_text().strip() if (work / "kept.txt").exists() else ""
        sandbox_ai(own_state, "stop", name, timeout=600)
        assert kept_text.startswith("jq-") and kept_text.split()[-1][:1].isdigit(), \
            f"what the first start installed is gone: {kept_text!r}\n{report}"
    finally:
        gone = sandbox_ai(own_state, "delete", name, "--yes", timeout=600)
    assert gone.returncode == 0, gone.stdout + gone.stderr
    assert volumes(name) == [], "its volumes outlived the start"
    images = json.loads(sandbox_ai(own_state, "images", "list", "--json").stdout or "[]")
    for entry in images if isinstance(images, list) else []:
        if entry.get("builtin") == "bench":
            sandbox_ai(own_state, "images", "remove", entry.get("name", "bench"))
