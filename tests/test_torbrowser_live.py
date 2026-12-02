"""Tor Browser (--browser torbrowser) in a real sandbox behind a real Tor: the live check's entry torbrowser-live
(scripts/live_check.py --agents torbrowser [--build]).

A start with a Tor profile of its own (made here, in a configuration of this test's own) and Tor Browser beside the
agent; the check opens https://check.torproject.org in it (the launcher's way: the VNC folder's open.url) and reads
Tor Browser's window title over its X display (in its container: the X socket is in its /tmp alone) until the page
has loaded: "Congratulations. This browser is configured to use Tor." is the Tor Project's own verdict that the page
came through Tor - through the Tor container's SocksPort, the only way out its container has. Besides: the agent
cannot reach that SocksPort (127.0.0.1:9150 refused in the agent's sandbox), the container runs without capabilities
with Tor Browser's group, its image holds no tor of its own, and the connection log says once that it is not
inspected.

What only this proves (the unit and end-to-end tests check the configuration): that the pinned Tor Browser starts in
its image with TOR_PROVIDER=none and no tor of its own, that it honours the SocksPort it is given, that tor accepts the
SocksPort line, and that the kernel's nft rules let exactly its group through.

Needs Podman, the claude, tor and torbrowser images (sandbox-ai build claude tor torbrowser; the live check's --build
builds them), and the Tor network. Run: python -m pytest -v --agent-live tests/test_torbrowser_live.py"""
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
NEEDED = (IMAGE, "localhost/sandbox-ai-tor:latest", "localhost/sandbox-ai-torbrowser:latest")
CHECK = "https://check.torproject.org/"


def missing():
    if not PODMAN:
        return "needs Podman"
    absent = [image for image in NEEDED
              if subprocess.run([PODMAN, "image", "exists", image], capture_output=True).returncode != 0]
    return f"needs the images {', '.join(absent)} (sandbox-ai build claude tor torbrowser)" if absent else None


pytestmark = [pytest.mark.agent_live, pytest.mark.skipif(missing() is not None, reason=missing() or "")]

# The agent: whether it reaches Tor Browser's SocksPort (it must not), then it waits while the check looks.
AGENT = r"""
python3 -I - <<'EOF'
import socket
try:
    socket.create_connection(("127.0.0.1", 9150), timeout=10).close()
    print("RESULT socks reached", flush=True)
except OSError as exc:
    print("RESULT socks refused", type(exc).__name__, flush=True)
EOF
sleep 420
"""

# Run in Tor Browser's container (python3 there): the titles of the top-level windows of display :42, read with the
# X11 protocol itself (Xvfb has no access control on its Unix socket, which only that container's /tmp holds).
TITLES = r"""
import socket, struct, sys
sock = socket.socket(socket.AF_UNIX)
sock.connect("/tmp/.X11-unix/X42")
sock.sendall(struct.pack("<BxHHHHxx", 0x6C, 11, 0, 0, 0))

def read(n):
    data = b""
    while len(data) < n:
        part = sock.recv(n - len(data))
        if not part:
            raise SystemExit("display closed")
        data += part
    return data

head = read(8)
if head[0] != 1:
    raise SystemExit("display refused")
body = read(struct.unpack("<H", head[6:8])[0] * 4)
vendor = struct.unpack("<H", body[16:18])[0]
formats = body[21]
offset = 32 + ((vendor + 3) & ~3) + 8 * formats
root = struct.unpack("<I", body[offset:offset + 4])[0]

def request(data):
    sock.sendall(data)
    while True:
        reply = read(32)
        if reply[0] == 1:
            extra = struct.unpack("<I", reply[4:8])[0] * 4
            return reply + read(extra)
        if reply[0] == 0:
            return None

def atom(name):
    data = name.encode()
    padded = data + b"\0" * (-len(data) % 4)
    reply = request(struct.pack("<BBHHxx", 16, 0, 2 + len(padded) // 4, len(data)) + padded)
    return struct.unpack("<I", reply[8:12])[0]

def children(window):
    reply = request(struct.pack("<BxHI", 15, 2, window))
    count = struct.unpack("<H", reply[16:18])[0]
    return list(struct.unpack(f"<{count}I", reply[32:32 + 4 * count]))

def title(window, prop):
    reply = request(struct.pack("<BBHIIIII", 20, 0, 6, window, prop, 0, 0, 4096))
    if reply is None:
        return ""
    length = struct.unpack("<I", reply[16:20])[0]
    return reply[32:32 + length].decode("utf-8", "replace")

name = atom("_NET_WM_NAME")
seen = []
for window in children(root):
    for each in [window] + children(window):
        for prop in (name, 39):  # _NET_WM_NAME, WM_NAME
            text = title(each, prop)
            if text and text not in seen:
                seen.append(text)
print("\n".join(seen))
"""


@pytest.fixture
def world(tmp_path):
    """This check's own configuration and state (Podman's own configuration stays the real one) with a Tor profile."""
    config, state = tmp_path / "config", tmp_path / "state"
    config.mkdir()
    state.mkdir()
    real = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "containers"
    if real.is_dir():
        (config / "containers").symlink_to(real)
    env = {**os.environ, "XDG_CONFIG_HOME": str(config), "XDG_STATE_HOME": str(state)}
    added = subprocess.run([str(SAI), "vpn", "add", "tbtest", "--tor"], env=env, capture_output=True, text=True,
                           timeout=120)
    assert added.returncode == 0, added.stdout + added.stderr
    return env


def listed_vnc(env, name, timeout=300):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        listed = subprocess.run([str(SAI), "list", "--json"], env=env, capture_output=True, text=True)
        try:
            entries = json.loads(listed.stdout or "[]")
        except ValueError:
            entries = []
        for entry in entries if isinstance(entries, list) else []:
            browser = entry.get("browser") or {}
            if entry.get("name") == name and browser.get("vnc") and Path(browser["vnc"]).exists():
                return Path(browser["vnc"]), browser.get("container")
        time.sleep(2)
    return None, None


def titles(container):
    done = subprocess.run([PODMAN, "exec", "-i", container, "python3", "-I", "-"], input=TITLES, capture_output=True,
                          text=True, timeout=60)
    return done.stdout.splitlines() if done.returncode == 0 else []


def test_torbrowser_live_loads_check_torproject_org_through_the_tor_container(tmp_path, world):
    name = f"torbrowser-live-{os.getpid()}"
    work, logs = tmp_path / "work", tmp_path / "logs"
    work.mkdir()
    command = [str(SAI), "claude", "--image", IMAGE, "--workspace", str(work), "--no-config", "--no-auth", "--no-tmux",
               "--no-keep", "--ask", "off", "--log-dir", str(logs), "--name", name, "--vpn", "tbtest",
               "--browser", "torbrowser", "--binary", "/bin/sh", "--", "-c", AGENT]
    process = subprocess.Popen(command, env=world, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               start_new_session=True)
    seen, status, inspect, tor_there = [], "", {}, None
    try:
        vnc, container = listed_vnc(world, name)
        assert vnc is not None and container, "Tor Browser's display was never listed for the run"
        inspect = json.loads(subprocess.run([PODMAN, "inspect", container], capture_output=True, text=True).stdout)[0]
        status = subprocess.run([PODMAN, "exec", container, "cat", "/proc/1/status"], capture_output=True,
                                text=True).stdout
        tor_there = subprocess.run([PODMAN, "exec", container, "test", "-e",
                                    "/opt/tor-browser/Browser/TorBrowser/Tor/tor"]).returncode == 0
        request = vnc.parent / "open.url"  # (browser.request_open's way, as the launcher hands a URL over)
        temporary = vnc.parent / ".open.url.live"
        temporary.write_text(CHECK + "\n")
        temporary.chmod(0o600)
        temporary.replace(request)
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline:
            seen = titles(container)
            if any("Congratulations" in line or "Sorry" in line for line in seen):
                break
            time.sleep(5)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
        stdout, stderr = process.communicate(timeout=120)
    report = f"titles: {seen}\nexit {process.returncode}\nSTDOUT:\n{stdout[-3000:]}\nSTDERR:\n{stderr[-6000:]}"
    assert any("Congratulations" in line for line in seen), \
        "check.torproject.org did not say that Tor Browser uses Tor\n" + report
    assert "RESULT socks refused" in stdout, "the agent reached Tor Browser's SocksPort\n" + report
    assert tor_there is False, "Tor Browser's image holds a tor of its own\n" + report
    caps = {line.split(":")[0]: line.split()[1] for line in status.splitlines() if line.startswith("Cap")}
    assert caps.get("CapEff") == "0000000000000000" and "NoNewPrivs:\t1" in status, report
    assert inspect["Config"]["User"] == "0:951" and inspect["HostConfig"]["ReadonlyRootfs"] is True, report
    assert "not inspected" in stderr, "the start did not say that Tor Browser is not inspected\n" + report
    logged = "\n".join(p.read_text(errors="replace") for p in logs.rglob("connections-*.jsonl"))
    assert '"event": "tor-browser"' in logged, "the connection log does not say it once\n" + logged[-2000:]
    assert "check.torproject.org" not in logged, "Tor Browser's page passed the connection proxy\n" + logged[-2000:]


def test_torbrowser_runtime_live_starts_in_a_running_tor_session_without_a_restart(tmp_path, world):
    """torbrowser-runtime-live (the user, 2026-11-27/28: everything that is not security-critical at run time; the
    classic Tor Browser among the browsers): a Tor start begun without a browser gets Tor Browser while it runs
    (sandbox-ai browser start NAME torbrowser) - its Tor had the SocksPort ready from the start - and it loads
    check.torproject.org through the Tor container; the agent never reaches the port."""
    name = f"torbrowser-runtime-{os.getpid()}"
    work, logs = tmp_path / "work", tmp_path / "logs"
    work.mkdir()
    command = [str(SAI), "claude", "--image", IMAGE, "--workspace", str(work), "--no-config", "--no-auth", "--no-tmux",
               "--keep", "--ask", "off", "--log-dir", str(logs), "--name", name, "--vpn", "tbtest",
               "--binary", "/bin/sh", "--", "-c", AGENT]
    process = subprocess.Popen(command, env=world, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               start_new_session=True)
    added, seen = None, []
    try:
        deadline = time.monotonic() + 600
        while time.monotonic() < deadline:
            added = subprocess.run([str(SAI), "browser", "start", name, "torbrowser", "--json"], env=world,
                                   capture_output=True, text=True, timeout=600)
            if added.returncode == 0 or "does not run" not in added.stdout + added.stderr:
                break
            time.sleep(3)
        assert added is not None and added.returncode == 0, (added.stdout + added.stderr) if added else "not tried"
        vnc, container = listed_vnc(world, name)
        assert vnc is not None and container
        temporary = vnc.parent / ".open.url.live"
        temporary.write_text(CHECK + "\n")
        temporary.chmod(0o600)
        temporary.replace(vnc.parent / "open.url")
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline:
            seen = titles(container)
            if any("Congratulations" in line or "Sorry" in line for line in seen):
                break
            time.sleep(5)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
        stdout, stderr = process.communicate(timeout=120)
        subprocess.run([str(SAI), "delete", name, "--yes"], env=world, capture_output=True, timeout=300)
    report = f"titles: {seen}\nexit {process.returncode}\nSTDOUT:\n{stdout[-3000:]}\nSTDERR:\n{stderr[-6000:]}"
    assert any("Congratulations" in line for line in seen), "Tor Browser added while it runs did not use Tor\n" + report
    assert "RESULT socks refused" in stdout, "the agent reached Tor Browser's SocksPort\n" + report
