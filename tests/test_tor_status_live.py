"""The Tor status against a real tor (`sandbox-ai tor status`): a start behind a Tor profile, its real tor in the real Tor
container, and what only that proves - that tor accepts the ControlSocket the runtime writes into its torrc, that the
exec of the launcher (as tor's own user) reaches it, that the status says "ready" with real circuits of real relays once tor
has bootstrapped, and that the agent reaches no control port (tor's ControlPort stays closed: the agent shares the pod's
loopback). Everything else of it runs against a fake control port: tests/test_tor_status.py, test_tor_status_e2e.py.

Needs Podman, the images claude and tor (sandbox-ai build claude tor) and the Tor network. Run:
python -m pytest -v --agent-live tests/test_tor_status_live.py"""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
SAI = ROOT / "sandbox-ai"
PODMAN = shutil.which("podman")
IMAGE = os.environ.get("SANDBOX_AI_LIVE_IMAGE", "localhost/claude-sandbox:latest")
NEEDED = (IMAGE, "localhost/sandbox-ai-tor:latest")


def missing():
    if not PODMAN:
        return "needs Podman"
    absent = [image for image in NEEDED
              if subprocess.run([PODMAN, "image", "exists", image], capture_output=True).returncode != 0]
    return f"needs the images {', '.join(absent)} (sandbox-ai build claude tor)" if absent else None


pytestmark = [pytest.mark.agent_live, pytest.mark.skipif(missing() is not None, reason=missing() or "")]

# The agent: whether it reaches a control port of tor (it must not: ControlPort is 0, the socket is in another container),
# then it waits while the status is read.
AGENT = r"""
python3 -I - <<'EOF'
import socket
for port in (9051, 9151):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=10).close()
        print("RESULT control reached", port, flush=True)
    except OSError as exc:
        print("RESULT control refused", port, type(exc).__name__, flush=True)
EOF
sleep 360
"""


@pytest.fixture
def world(tmp_path):
    config, state = tmp_path / "config", tmp_path / "state"
    config.mkdir()
    state.mkdir()
    real = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "containers"
    if real.is_dir():
        (config / "containers").symlink_to(real)
    env = {**os.environ, "XDG_CONFIG_HOME": str(config), "XDG_STATE_HOME": str(state)}
    added = subprocess.run([str(SAI), "vpn", "add", "tstest", "--tor"], env=env, capture_output=True, text=True,
                           timeout=120)
    assert added.returncode == 0, added.stdout + added.stderr
    return env


def status(env, name, *options):
    done = subprocess.run([str(SAI), "tor", "status", name, "--json", *options], env=env, capture_output=True,
                          text=True, timeout=120)
    try:
        return json.loads(done.stdout)
    except ValueError:
        return {"ok": False, "error": done.stdout + done.stderr}


def test_live_tor_says_it_is_ready_with_its_real_circuits_and_the_agent_reaches_no_control_port(tmp_path, world):
    name = f"tor-status-live-{os.getpid()}"
    work, logs = tmp_path / "work", tmp_path / "logs"
    work.mkdir()
    command = [str(SAI), "claude", "--image", IMAGE, "--workspace", str(work), "--no-config", "--no-auth", "--no-tmux",
               "--no-keep", "--ask", "off", "--log-dir", str(logs), "--name", name, "--vpn", "tstest", "--binary",
               "/bin/sh", "--", "-c", AGENT]
    process = subprocess.Popen(command, env=world, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               start_new_session=True)
    found, deadline = {}, time.monotonic() + 420
    try:
        while time.monotonic() < deadline:
            found = status(world, name, "--circuits")
            if found.get("state") == "ready":
                break
            time.sleep(5)
        renewed = subprocess.run([str(SAI), "tor", "new-identity", name], env=world, capture_output=True, text=True,
                                 timeout=60)
        log = subprocess.run([str(SAI), "tor", "log", name, "--lines", "50"], env=world, capture_output=True,
                             text=True, timeout=60)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
        stdout, stderr = process.communicate(timeout=120)
    report = f"status: {found}\nSTDOUT:\n{stdout[-3000:]}\nSTDERR:\n{stderr[-6000:]}"
    assert found.get("state") == "ready", "tor never said ready\n" + report
    assert found["bootstrap"]["percent"] == 100 and found["circuits_built"] >= 1, report
    built = [c for c in found["circuits"] if c["status"] == "BUILT" and len(c["hops"]) >= 2]
    assert built and all(hop["fingerprint"] for hop in built[0]["hops"]), "a built circuit with its relays\n" + report
    assert renewed.returncode == 0 and "new identity" in renewed.stdout, renewed.stdout + renewed.stderr
    assert log.returncode == 0 and "Bootstrapped 100%" in log.stdout, log.stdout + log.stderr
    assert "RESULT control refused 9051" in stdout and "RESULT control reached" not in stdout, \
        "the agent reached a control port of tor\n" + report
