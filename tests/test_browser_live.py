"""The sandbox's own browser (--browser) in real sandboxes: sandbox-ai's browser image built (sandbox-ai build browser),
a start with it beside the agent, and what each control mode gives the agent.

human (the default): the browser's container runs in the sandbox's pod (no capabilities, no new privileges, a read-only
root, no published port), its VNC server answers RFB on the Unix socket RUN.browser-vnc/vnc.sock on this host, and the
agent reaches nothing of it - no DevTools port on 127.0.0.1:9222, no abstract X socket in the shared network namespace.
agent: the agent reaches Chromium's DevTools at 127.0.0.1:9222, and a page it opens there takes the sandbox's way out:
a destination the start allows (--allow-tcp) reaches the connection proxy (it appears in the proxy's log), one outside
the allow-list never does - since 0.2.81 (the SYN gate) its connection is answered with a reset at the firewall, before
the proxy (--ask off), so that no connection log of the proxy names it; before, the proxy refused it and logged it.
It is not unseen: the firewall records the destination the page meant (the denied sets) and the supervisor writes it
to egress-denied.jsonl, as a refusal and never as a passed connection. A profile kept
in a folder of yours (--browser-profile DIR) is written there, stays yours and is used again by the next start.

Needs Podman, the claude image (sandbox-ai build claude) and the network for Debian's packages (the browser image is
built once). Run: python -m pytest -v --agent-live tests/test_browser_live.py (CI: the job "browser")."""
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import time

import pytest

from test_services_live import host_address, load_fake_internet

ROOT = Path(__file__).resolve().parents[1]
PODMAN = shutil.which("podman")
IMAGE = os.environ.get("SANDBOX_AI_LIVE_IMAGE", "localhost/claude-sandbox:latest")
BROWSER_IMAGE = "localhost/sandbox-ai-browser:latest"


def image_ready():
    return bool(PODMAN) and subprocess.run([PODMAN, "image", "exists", IMAGE], capture_output=True).returncode == 0


pytestmark = [pytest.mark.agent_live,
              pytest.mark.skipif(not image_ready(), reason=f"needs Podman and the image {IMAGE} (sandbox-ai build claude)")]


@pytest.fixture(scope="module")
def browser_image():
    if subprocess.run([PODMAN, "image", "exists", BROWSER_IMAGE], capture_output=True).returncode != 0:
        built = subprocess.run([str(ROOT / "sandbox-ai"), "build", "browser"], capture_output=True, text=True,
                               timeout=3600)
        assert built.returncode == 0, built.stdout[-4000:] + built.stderr[-4000:]
    labels = json.loads(subprocess.run([PODMAN, "image", "inspect", BROWSER_IMAGE], capture_output=True,
                                       text=True).stdout)[0]["Config"]["Labels"]
    assert labels["sandbox-ai.role"] == "browser" and "@sha256:" in labels["sandbox-ai.base"], labels
    return BROWSER_IMAGE


AGENT = r"""
python3 -I - <<'EOF'
import json, socket, time, urllib.request
time.sleep(3)
try:
    with urllib.request.urlopen("http://127.0.0.1:9222/json/version", timeout=10) as answer:
        print("RESULT cdp", json.loads(answer.read()).get("Browser", "?").replace(" ", "_"))
    # (a page of the start's allow-list, and one outside it: 198.51.100.7 is a documentation address nobody answers)
    for url in ("ALLOWED_URL", "http://198.51.100.7:8080/outside"):
        request = urllib.request.Request("http://127.0.0.1:9222/json/new?" + url, method="PUT")
        with urllib.request.urlopen(request, timeout=10) as answer:
            print("RESULT opened", answer.status)
except OSError as exc:
    print("RESULT cdp none", type(exc).__name__)
# The abstract names of the display's X socket in the pod's network namespace: the runtime holds the name (bound, never
# listening: the guard against the agent taking it), nothing LISTENS there - /proc/net/unix's Flags 00010000 is
# __SO_ACCEPTCON - and a connection is refused, so an X client goes on to the file socket in the browser's own /tmp.
rows = [line.split() for line in open("/proc/net/unix")]
abstract = [row for row in rows if len(row) > 7 and row[-1].startswith("@/tmp/.X11-unix/X42")]
print("RESULT abstract", sum(1 for row in abstract if int(row[3], 16) & 0x10000))
print("RESULT held", len(abstract))
probe = socket.socket(socket.AF_UNIX)
try:
    probe.connect("\0/tmp/.X11-unix/X42")
    print("RESULT xconnect accepted")
except OSError as exc:
    print("RESULT xconnect", type(exc).__name__)
EOF
sleep 40
"""


def results(stdout):
    found = {}
    for line in stdout.splitlines():
        if line.startswith("RESULT "):
            _, name, value = (line.split(" ", 2) + [""])[:3]
            found[name] = value
    return found


def not_up_yet(done):
    """Whether the command DONE (a finished subprocess.run of `sandbox-ai ... NAME ...` for a start begun a moment ago)
    only came too early, so the test asks again: the start is not in `sandbox-ai list` yet ("nothing named NAME runs
    or is kept": it is registered once its launcher has checked and prepared - the first seconds, which the commands
    were asked in at once), it does not run yet ("does not run") or its supervisor is not up yet ("does not answer
    yet": no control socket - CI 0.2.77 and 0.2.78) or its run is not registered within the command's own wait ("is
    still starting": sandbox-ai list has it running from its launcher's first moment, its run comes once the launcher
    has prepared - CI 2026-12-20, 2026-12-26). Any other answer, or success, ends the asking."""
    text = done.stdout + done.stderr
    return done.returncode != 0 and ("does not run" in text or "nothing named" in text or "does not answer yet" in text
                                     or "is still starting" in text)


def wait_for_container(label, timeout=240):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        names = subprocess.run([PODMAN, "ps", "--filter", f"label={label}", "--format", "{{.Names}}"],
                               capture_output=True, text=True).stdout.split()
        if names:
            return names[0]
        time.sleep(1)
    return None


def run_dir_socket(name, timeout=120):
    """The browser's VNC socket of the run named NAME (sandbox-ai list --json "browser" "vnc")."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        listed = subprocess.run([str(ROOT / "sandbox-ai"), "list", "--json"], capture_output=True, text=True)
        try:
            entries = json.loads(listed.stdout or "[]")
        except ValueError:
            entries = []
        for entry in entries if isinstance(entries, list) else []:
            browser = entry.get("browser") or {}
            if entry.get("name") == name and browser.get("vnc") and Path(browser["vnc"]).exists():
                return Path(browser["vnc"])
        time.sleep(1)
    return None


@pytest.fixture
def allowed_server(tmp_path):
    """A server on this host's own address that answers whoever reaches it, for the browser's page that the start
    allows (--allow-tcp): (its "ADDRESS:PORT", the start's options that allow it, its URL for the page)."""
    address = host_address()
    assert not address.startswith("127."), "this host has no address of its own to test with"
    server = load_fake_internet().start(bind="0.0.0.0", http=0, log=str(tmp_path / "server.jsonl"))
    destination = f"{address}:{server['http']}"
    try:
        yield destination, ["--allow-tcp", destination], f"http://{destination}/allowed"
    finally:
        server["stop"]()


def egress_log(logs):
    return "\n".join(p.read_text(errors="replace") for p in logs.rglob("egress-denied.jsonl"))


def refused_by_firewall(logs, address, port):
    """Whether egress-denied.jsonl (the firewall's refusals) names ADDRESS:PORT: where a destination refused at the SYN
    gate without questions is seen (the connection proxy never saw it)."""
    for line in egress_log(logs).splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if record.get("address") == address and record.get("port") == port and record.get("protocol") == "tcp":
            return True
    return False


def start(tmp_path, name, control, profile=None, agent=AGENT, options=()):
    work, logs = tmp_path / "work", tmp_path / "logs"
    work.mkdir(exist_ok=True)
    command = [str(ROOT / "sandbox-ai"), "claude", "--image", IMAGE, "--workspace", str(work), "--no-config",
               "--no-auth", "--no-tmux", "--no-keep", "--ask", "off", "--log-dir", str(logs), "--name", name,
               "--browser", "--browser-control", control, *(["--browser-profile", str(profile)] if profile else []),
               *options, "--binary", "/bin/sh", "--", "-c", agent]
    return subprocess.Popen(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            start_new_session=True), logs


def finish(process):
    try:
        return process.communicate(timeout=600)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGTERM)
        stdout, stderr = process.communicate(timeout=60)
        pytest.fail(f"the sandbox timed out\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}")
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=60)


# The live view (--browser-control human or both) is Linux-only: on macOS its display socket is in podman machine's VM,
# and the start refuses it, saying so (browser.py). The agent's browser (--browser-control agent) runs there too.
LIVE_VIEW = pytest.mark.skipif(sys.platform == "darwin", reason="the live view is Linux-only (podman machine's VM)")


def browser_processes(container):
    """The browser's processes in its container: (pid, uid, CapEff, comm) of every chrome/chromium/firefox one."""
    script = ('for p in /proc/[0-9]*; do [ -r "$p/status" ] || continue; '
              'echo "${p#/proc/} $(awk \'/^Uid:/{print $2} /^CapEff:/{print $2}\' "$p/status" | tr \'\\n\' \' \')'
              '$(cat "$p/comm" 2>/dev/null)"; done')
    listed = subprocess.run([PODMAN, "exec", container, "sh", "-c", script], capture_output=True, text=True).stdout
    found = []
    for line in listed.splitlines():
        parts = line.split(maxsplit=3)
        if len(parts) == 4 and any(word in parts[3].lower() for word in ("chrom", "firefox")):
            found.append((int(parts[0]), int(parts[1]), parts[2], parts[3]))
    return found


@LIVE_VIEW
def test_a_browser_for_the_human_only(tmp_path, browser_image):
    name = f"browser-live-human-{os.getpid()}"
    process, _ = start(tmp_path, name, "human")
    greeting, inspect, status = b"", {}, ""
    try:
        container = wait_for_container("sandbox-ai.service=browser")
        assert container, "the browser's container never ran"
        inspect = json.loads(subprocess.run([PODMAN, "inspect", container], capture_output=True, text=True).stdout)[0]
        status = subprocess.run([PODMAN, "exec", container, "cat", "/proc/1/status"], capture_output=True,
                                text=True).stdout
        # Chromium with a fresh profile runs as its own user (BROWSER_UID 953) without capabilities, and stays up
        # (2026-12-20: the user's session browser quit again and again)
        deadline, running = time.monotonic() + 60, []
        while not running and time.monotonic() < deadline:
            running = browser_processes(container)
            time.sleep(1)
        assert running, "no browser process in its container"
        assert all(uid == 953 and caps == "0000000000000000" for _, uid, caps, _ in running), running
        time.sleep(20)
        still = {pid for pid, *_ in browser_processes(container)}
        assert min(pid for pid, *_ in running) in still, ("the browser quit", running, still)
        path = run_dir_socket(name)
        assert path is not None, "no VNC socket listed for the run"
        assert oct(path.parent.stat().st_mode & 0o777) == "0o700"
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(30)
            client.connect(str(path))
            greeting = client.recv(12)
    finally:
        stdout, stderr = finish(process)
    report = f"exit {process.returncode}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}"
    found = results(stdout)
    assert greeting.startswith(b"RFB 003."), report
    assert found.get("cdp", "").startswith("none"), "the agent reached DevTools of a browser for the human\n" + report
    # (the name is held by the browser's runtime - bound, not listening - since review 2026-11-28, revtb 1: before it
    # nothing was bound there at all, so this said "no line named X42"; what must hold is that nothing LISTENS there)
    assert found.get("abstract") == "0", "an abstract X socket in the pod's network namespace listens\n" + report
    assert found.get("held") == "1" and found.get("xconnect") == "ConnectionRefusedError", \
        "the name of the display's X socket is not held by its runtime\n" + report
    assert inspect["HostConfig"]["ReadonlyRootfs"] is True and not inspect["HostConfig"].get("PortBindings"), report
    # (PID 1, pid1.py, drops what the container gives the browser's runtime - to run it as its own user - once that
    # runs: pid1.drop_capabilities, review round 2 R2 #2)
    caps = {line.split(":")[0]: line.split()[1] for line in status.splitlines() if line.startswith("Cap")}
    assert caps.get("CapEff") == "0000000000000000" and "NoNewPrivs:\t1" in status, report


def test_a_browser_the_agent_drives_goes_through_the_proxy(tmp_path, browser_image, allowed_server):
    """The page the start allows passes the connection proxy (its log names the destination); the page outside the
    allow-list does not reach the proxy at all (0.2.81, the SYN gate: no handshake with it, a reset at the firewall -
    the proxy's log, which refused and named it before, has no record of it - the firewall's refusal is in
    egress-denied.jsonl, with the address and the port the page meant)."""
    name = f"browser-live-agent-{os.getpid()}"
    destination, options, url = allowed_server
    process, logs = start(tmp_path, name, "agent", agent=AGENT.replace("ALLOWED_URL", url), options=options)
    running = []
    try:
        container = wait_for_container("sandbox-ai.service=browser")
        deadline = time.monotonic() + 60
        while container and not running and time.monotonic() < deadline and process.poll() is None:
            running = browser_processes(container)
            time.sleep(1)
    finally:
        stdout, stderr = finish(process)
    report = f"exit {process.returncode}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}"
    found = results(stdout)
    assert process.returncode == 0, report
    assert "Chrom" in found.get("cdp", ""), report
    # Chromium with a fresh profile runs as its own user (BROWSER_UID 953), without capabilities
    assert running and all(uid == 953 and caps == "0000000000000000" for _, uid, caps, _ in running), \
        (running, report)
    logged = "\n".join(p.read_text(errors="replace") for p in logs.rglob("connections-*.jsonl"))
    assert destination in logged, "the browser's page did not pass the connection proxy\n" + logged[-3000:]
    assert "198.51.100.7" not in logged, "a page outside the allow-list completed a handshake with the proxy\n" + logged
    assert refused_by_firewall(logs, "198.51.100.7", 8080), "the refused page is in no record\n" + egress_log(logs)
    assert any(p.name.startswith("service-browser-") for p in logs.iterdir()), "the browser's output was not kept"


KEPT = r"""
python3 -I - <<'EOF'
import json, time, urllib.request
for _ in range(60):
    try:
        with urllib.request.urlopen("http://127.0.0.1:9222/json/version", timeout=5) as answer:
            print("RESULT cdp", json.loads(answer.read()).get("Browser", "?").replace(" ", "_"), flush=True)
            break
    except OSError:
        time.sleep(1)
else:
    print("RESULT cdp none", flush=True)
EOF
sleep 15
"""


def test_a_profile_folder_of_yours_is_kept_between_starts(tmp_path, browser_image):
    """--browser-profile DIR (the session browser's kept profile, in a folder you name): the browser writes its profile
    there, it stays yours (0700, your files), and a second start uses the same folder - what the first start left
    there is still there."""
    profile = tmp_path / "profile"
    profile.mkdir(mode=0o700)
    for turn in (1, 2):
        process, _ = start(tmp_path, f"browser-live-kept-{turn}-{os.getpid()}", "agent", profile, KEPT)
        stdout, stderr = finish(process)
        report = f"exit {process.returncode}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}"
        assert process.returncode == 0 and "Chrom" in results(stdout).get("cdp", ""), report
        written = [path for path in profile.rglob("*") if path.is_file() and not path.is_symlink()]
        assert written, f"the browser wrote nothing into {profile}\n" + report
        assert all(path.stat().st_uid == os.getuid() for path in written), "the profile's files are not yours"
        assert oct(profile.stat().st_mode & 0o777) == "0o700", report
        if turn == 1:
            (profile / "sandbox-ai-live-marker").write_text("from the first start")
    assert (profile / "sandbox-ai-live-marker").read_text() == "from the first start"



LATER = r"""
python3 -I - <<'EOF'
import json, time, urllib.request
for _ in range(240):  # (the human adds the browser while this runs: sandbox-ai browser start NAME --control both)
    try:
        with urllib.request.urlopen("http://127.0.0.1:9222/json/version", timeout=5) as answer:
            print("RESULT cdp", json.loads(answer.read()).get("Browser", "?").replace(" ", "_"), flush=True)
            break
    except OSError:
        time.sleep(1)
else:
    print("RESULT cdp none", flush=True)
for url in ("ALLOWED_URL", "http://198.51.100.7:8080/later"):  # (one the start allows, one outside its allow-list)
    request = urllib.request.Request("http://127.0.0.1:9222/json/new?" + url, method="PUT")
    try:
        with urllib.request.urlopen(request, timeout=10) as answer:
            print("RESULT opened", answer.status, flush=True)
    except OSError as exc:
        print("RESULT opened none", type(exc).__name__, flush=True)
EOF
sleep 30
"""


@LIVE_VIEW
def test_live_a_browser_added_to_a_running_start(tmp_path, browser_image, allowed_server):
    """browser-runtime-live: a kept start begun WITHOUT --browser gets it while it runs (sandbox-ai browser start NAME
    --control both): the container joins the run's pod (its label, a read-only root), its VNC socket answers RFB where
    `sandbox-ai list` names it, the agent - started without knowing - reaches its DevTools, a page of the start's
    allow-list passes the connection proxy (the run's CA trusted, its log) and one outside it never reaches the proxy
    (0.2.81: a reset at the firewall), and `browser stop` ends it. At the
    run's end its output is kept and its display folder is gone."""
    name = f"browser-live-later-{os.getpid()}"
    work, logs = tmp_path / "work", tmp_path / "logs"
    work.mkdir()
    added, greeting, inspect, stopped, path = None, b"", {}, None, None
    destination, options, url = allowed_server
    command = [str(ROOT / "sandbox-ai"), "claude", "--image", IMAGE, "--workspace", str(work), "--no-config",
               "--no-auth", "--no-tmux", "--keep", "--ask", "off", "--log-dir", str(logs), "--name", name, *options,
               "--binary", "/bin/sh", "--", "-c", LATER.replace("ALLOWED_URL", url)]
    process = subprocess.Popen(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               start_new_session=True)
    try:
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            added = subprocess.run([str(ROOT / "sandbox-ai"), "browser", "start", name, "--control", "both",
                                    "--json"], capture_output=True, text=True, timeout=600)
            if not not_up_yet(added):
                break
            time.sleep(2)
        assert added is not None and added.returncode == 0, (added.stdout + added.stderr) if added else "not tried"
        container = json.loads(added.stdout)["container"]
        inspect = json.loads(subprocess.run([PODMAN, "inspect", container], capture_output=True, text=True).stdout)[0]
        path = run_dir_socket(name)
        assert path is not None, "no VNC socket listed for the run"
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(30)
            client.connect(str(path))
            greeting = client.recv(12)
        time.sleep(20)  # (the agent finds the DevTools and opens its page)
        stopped = subprocess.run([str(ROOT / "sandbox-ai"), "browser", "stop", name], capture_output=True,
                                 text=True, timeout=300)
    finally:
        stdout, stderr = finish(process)
        subprocess.run([str(ROOT / "sandbox-ai"), "delete", name, "--yes"], capture_output=True, timeout=300)
    report = f"exit {process.returncode}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}"
    found = results(stdout)
    assert greeting.startswith(b"RFB 003."), report
    assert inspect["HostConfig"]["ReadonlyRootfs"] is True and inspect["Config"]["Labels"].get(
        "sandbox-ai.service") == "browser", report
    assert "Chrom" in found.get("cdp", ""), "the agent did not reach the browser added later\n" + report
    assert stopped is not None and stopped.returncode == 0, (stopped.stdout + stopped.stderr) if stopped else report
    logged = "\n".join(p.read_text(errors="replace") for p in logs.rglob("connections-*.jsonl"))
    assert destination in logged, "the browser's page did not pass the connection proxy\n" + logged[-3000:]
    assert "198.51.100.7" not in logged, "a page outside the allow-list completed a handshake with the proxy\n" + logged
    assert refused_by_firewall(logs, "198.51.100.7", 8080), "the refused page is in no record\n" + egress_log(logs)
    assert any(p.name.startswith("service-browser-") for p in logs.iterdir()), "the browser's output was not kept"
    assert path is not None and not path.parent.exists(), "its display folder outlived the run"


SERVICE_LATER = r"""
python3 -I - <<'EOF'
import time, urllib.request
for _ in range(240):  # (the human adds the service while this runs: sandbox-ai service add NAME web)
    try:
        with urllib.request.urlopen("http://web:8080/", timeout=5) as answer:
            print("RESULT web", answer.status, flush=True)
            break
    except OSError:
        time.sleep(1)
else:
    print("RESULT web none", flush=True)
print("RESULT hosts", " ".join(line.split()[-1] for line in open("/etc/hosts") if line.startswith("127.0.0.1")),
      flush=True)
EOF
sleep 5
"""


def test_live_a_service_added_to_a_running_start(tmp_path):
    """service-runtime-live: a kept start begun WITHOUT --service gets one while it runs (sandbox-ai service add NAME
    web:image=web,port=8080 - sandbox-ai's own showcase-web, built once): its container joins the run's pod, and the
    agent - under Firejail, started without knowing - reaches it by its NAME at web:8080 (the hosts file changed in
    place reaches its /etc/hosts); service remove ends it."""
    built = subprocess.run([str(ROOT / "sandbox-ai"), "images", "build-image", "web", "--builtin", "showcase-web"],
                           capture_output=True, text=True, timeout=3600)
    assert built.returncode == 0 or "already" in built.stdout + built.stderr, \
        built.stdout[-3000:] + built.stderr[-3000:]
    name = f"service-live-later-{os.getpid()}"
    work, logs = tmp_path / "work", tmp_path / "logs"
    work.mkdir()
    command = [str(ROOT / "sandbox-ai"), "claude", "--image", IMAGE, "--workspace", str(work), "--no-config",
               "--no-auth", "--no-tmux", "--keep", "--ask", "off", "--log-dir", str(logs), "--name", name,
               "--binary", "/bin/sh", "--", "-c", SERVICE_LATER]
    process = subprocess.Popen(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               start_new_session=True)
    added, removed = None, None
    try:
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            added = subprocess.run([str(ROOT / "sandbox-ai"), "service", "add", name, "web:image=web,port=8080",
                                    "--json"], capture_output=True, text=True, timeout=900)
            if not not_up_yet(added):
                break
            time.sleep(2)
        assert added is not None and added.returncode == 0, (added.stdout + added.stderr) if added else "not tried"
        time.sleep(10)
    finally:
        stdout, stderr = finish(process)
        removed = subprocess.run([str(ROOT / "sandbox-ai"), "service", "remove", name, "web"], capture_output=True,
                                 text=True, timeout=300)
        subprocess.run([str(ROOT / "sandbox-ai"), "delete", name, "--yes"], capture_output=True, timeout=300)
    report = f"exit {process.returncode}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}"
    found = results(stdout)
    assert found.get("web", "").startswith("200"), "the agent did not reach the service by its name\n" + report
    assert "web" in found.get("hosts", "").split(), report
    assert any(p.name.startswith("service-web-") for p in logs.iterdir()), "the service's output was not kept"


MCP_CHANGED_LATER = r"""
python3 -I - <<'EOF'
import json, os, socket, time
def call():
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(60)
        client.connect("/run/sandbox-mcp/demo/server.sock")
        stream = client.makefile("rwb")
        for message in ({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "live", "version": "1"}}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "version", "arguments": {}}}):
            stream.write((json.dumps(message) + "\n").encode())
            stream.flush()
            if message.get("id") == 1:
                stream.readline()
        return json.loads(stream.readline() or b"{}")
# (the human changes the server's limits while this runs: sandbox-ai mcp change demo NAME; the test writes
# /work/changed once it has - or has given up - and the loop makes two calls more; without it, it ends after BOUND s)
began, index, after, BOUND = time.monotonic(), 0, None, 720
while after is not None or time.monotonic() - began < BOUND:
    if after is None and os.path.exists("/work/changed"):
        after = index + 2
        print("RESULT seen %03d %.0fs" % (index, time.monotonic() - began), flush=True)
    if after is not None and index >= after:
        break
    try:
        answer = call()
        print("RESULT call%03d" % index, "ok" if "result" in answer else "error", flush=True)
    except (OSError, ValueError) as exc:
        print("RESULT call%03d" % index, "failed", type(exc).__name__, flush=True)
    index += 1
    time.sleep(2)
if after is None:
    print("RESULT gave-up %.0fs without /work/changed" % (time.monotonic() - began), flush=True)
EOF
"""


def ended(process, timeout):
    """(stdout, stderr, note) of PROCESS once it has ended - its process group ended after TIMEOUT seconds (NOTE says
    so then) - without failing the test itself: the caller's report says what happened before."""
    note = ""
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        note = f"the start did not end within {timeout} s of /work/changed: its process group ended (SIGTERM)"
        os.killpg(process.pid, signal.SIGTERM)
        try:
            stdout, stderr = process.communicate(timeout=60)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            stdout, stderr = process.communicate(timeout=30)
            note += "; it did not end on SIGTERM either (SIGKILL)"
    return stdout or "", stderr or "", note


def listed_state(name):
    """The start NAME as `sandbox-ai list --json` has it now (state, run, pid, run_dir), for a report."""
    try:
        listed = subprocess.run([str(ROOT / "sandbox-ai"), "list", "--json"], capture_output=True, text=True,
                                timeout=60)
        return [{key: entry.get(key) for key in ("state", "run", "pid", "run_dir")}
                for entry in json.loads(listed.stdout or "[]") if entry.get("name") == name]
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return f"not listed: {type(exc).__name__}: {exc}"


def test_live_an_mcp_servers_limits_changed_while_its_start_runs(tmp_path):
    """mcp-change-live: a kept start with --mcp demo (the built-in server, in a sandbox of its own) gets other limits
    for it while it runs (sandbox-ai mcp change demo NAME --limits memory=1g): its own instance demo.HASH is started,
    the run's relay is switched to it (run.json mcp_instances), the agent - under Firejail, never restarted - keeps
    calling through the same socket and its calls after the change are answered by the new instance.

    A failure says what happened: every try of `mcp change` (when, how long, its status and output), the start's state
    in `sandbox-ai list` then, whether the agent saw /work/changed. /work/changed is written before the test waits for
    the start in every case, so the agent ends within two calls (CI 2026-12-26: written only after a wait of 600 s for
    an agent that looped on, which hid the refusal of the change behind "the sandbox timed out")."""
    name = f"live-mcp-change-{os.getpid()}"  # (never mcp-...: those names are the MCP servers' own sandboxes)
    work, logs = tmp_path / "work", tmp_path / "logs"
    work.mkdir()
    command = [str(ROOT / "sandbox-ai"), "claude", "--image", IMAGE, "--workspace", str(work), "--no-config",
               "--no-auth", "--no-tmux", "--keep", "--ask", "off", "--log-dir", str(logs), "--name", name,
               "--mcp", "demo", "--binary", "/bin/sh", "--", "-c", MCP_CHANGED_LATER]
    began_all = time.monotonic()
    process = subprocess.Popen(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               start_new_session=True)
    changed, tries, state = None, [], None
    try:
        # (until the start is registered - its MCP server's image may be built first, minutes on a CI runner: 240 s
        # were not enough there, CI 2026-12-02 - or until the start has ended without that; one try never takes longer
        # than the time left, at most 300 s)
        deadline = began_all + 600
        while time.monotonic() < deadline:
            began = time.monotonic()
            try:
                changed = subprocess.run([str(ROOT / "sandbox-ai"), "mcp", "change", "demo", name, "--limits",
                                          "memory=1g", "--json"], capture_output=True, text=True,
                                         timeout=max(30, min(300, deadline - began)))
            except subprocess.TimeoutExpired as exc:
                changed = None
                output = "".join(part.decode(errors="replace") if isinstance(part, bytes) else part or ""
                                 for part in (exc.stdout, exc.stderr))
                tries.append(f"at {began - began_all:.0f} s: timed out after {time.monotonic() - began:.0f} s; "
                             f"output: {output.strip()[-1500:]}")
                break
            tries.append(f"at {began - began_all:.0f} s: {time.monotonic() - began:.1f} s, exit {changed.returncode}: "
                         + (changed.stdout + changed.stderr).strip()[-1500:])
            if not not_up_yet(changed) or process.poll() is not None:
                break
            time.sleep(2)
        if changed is None or changed.returncode != 0:
            state = listed_state(name)
        else:  # (listed while the start runs: once it ends, its own instance is stopped with it - CI 2026-12-26)
            listed = subprocess.run([str(ROOT / "sandbox-ai"), "mcp", "list", "--json"], capture_output=True,
                                    text=True, timeout=120)
    finally:
        (work / "changed").write_text("")  # (the agent's loop: two calls more - through the new instance - and it ends)
        stdout, stderr, note = ended(process, 120)
    try:
        report = (f"mcp change, {len(tries)} tries:\n  " + "\n  ".join(tries or ["not tried"])
                  + f"\nthe start in sandbox-ai list then: {state}\nthe start: exit {process.returncode} after "
                  f"{time.monotonic() - began_all:.0f} s{'; ' + note if note else ''}\nSTDOUT:\n{stdout[-4000:]}\n"
                  f"STDERR:\n{stderr[-4000:]}")
        if sys.platform == "darwin":  # (podman machine's VM takes no socket handed over: the exact restart instead)
            assert changed is not None, report
            refused = json.loads(changed.stdout)
            assert refused["code"] == "restart" and "macOS" in refused["error"] and refused["restart"], report
            return
        assert changed is not None and changed.returncode == 0, report
        result = json.loads(changed.stdout)
        assert result["changed"] and result["instance"].startswith("demo."), report
        assert listed is not None, report
        assert result["instance"] in listed.stdout, listed.stdout[-3000:] + "\n" + report
        found = results(stdout)
        assert "seen" in found, "the agent never saw /work/changed\n" + report
        calls = [value for key, value in sorted(found.items()) if key.startswith("call")]
        assert calls and calls[-1] == "ok" and calls[-2] == "ok", "the agent's calls after the change\n" + report
        assert not note, report
    finally:
        subprocess.run([str(ROOT / "sandbox-ai"), "mcp", "stop", "demo"], capture_output=True, timeout=300)
        subprocess.run([str(ROOT / "sandbox-ai"), "delete", name, "--yes"], capture_output=True, timeout=300)


SECRET_LATER = r"""
for i in $(seq 1 120); do  # (the human gives a secret as a variable while this runs: secrets give NAME --env)
  got=$(bash -c 'printf %s "${LIVE_SECRET_CHECK:-}"')
  if [ -n "$got" ]; then
    echo "RESULT shell $(printf %s "$got" | sha256sum | cut -c1-16)"
    echo "RESULT own ${LIVE_SECRET_CHECK:-unset}"
    break
  fi
  sleep 1
done
sleep 3
"""


def test_live_a_secret_given_as_a_variable_while_it_runs(tmp_path):
    """secret-env-runtime-live: a kept start begun WITHOUT --secret-env gets a secret as a variable while it runs
    (sandbox-ai secrets give NAME SECRET --env --as LIVE_SECRET_CHECK): a new `bash -c` of the agent - under
    Firejail, the image's bash, BASH_ENV - has the real value, the agent's own environment does not; nothing the run
    wrote holds the value (its logs, activity, report, history) - only the files meant for it."""
    import hashlib
    import secrets as random
    value = "live-" + random.token_hex(16)
    env = {**os.environ, "SANDBOX_AI_SECRETS": "file", "SANDBOX_AI_SECRETS_PLAIN": "1"}
    secret = f"LIVE_CHECK_{os.getpid()}"
    kept = subprocess.run([str(ROOT / "sandbox-ai"), "secrets", "set", secret], input=value + "\n",
                          capture_output=True, text=True, timeout=60, env=env)
    assert kept.returncode == 0, kept.stdout + kept.stderr
    name = f"secret-live-later-{os.getpid()}"
    work, logs = tmp_path / "work", tmp_path / "logs"
    work.mkdir()
    command = [str(ROOT / "sandbox-ai"), "claude", "--image", IMAGE, "--workspace", str(work), "--no-config",
               "--no-auth", "--no-tmux", "--keep", "--ask", "off", "--log-dir", str(logs), "--name", name,
               "--binary", "/bin/sh", "--", "-c", SECRET_LATER]
    process = subprocess.Popen(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               start_new_session=True, env=env)
    given = None
    try:
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            given = subprocess.run([str(ROOT / "sandbox-ai"), "secrets", "give", name, secret, "--env", "--as",
                                    "LIVE_SECRET_CHECK"], capture_output=True, text=True, timeout=300, env=env)
            if not not_up_yet(given):
                break
            time.sleep(2)
        assert given is not None and given.returncode == 0, (given.stdout + given.stderr) if given else "not tried"
        assert value not in given.stdout + given.stderr
        time.sleep(8)
    finally:
        stdout, stderr = finish(process)
        subprocess.run([str(ROOT / "sandbox-ai"), "delete", name, "--yes"], capture_output=True, timeout=300)
        subprocess.run([str(ROOT / "sandbox-ai"), "secrets", "delete", secret], capture_output=True,
                       timeout=60, env=env)
    report = f"exit {process.returncode}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}"
    found = results(stdout)
    assert found.get("shell") == hashlib.sha256(value.encode()).hexdigest()[:16], "a new shell lacks it\n" + report
    assert found.get("own") == "unset", "the agent's own environment changed?\n" + report
    leaked = [str(path) for path in logs.rglob("*") if path.is_file() and value.encode() in path.read_bytes()]
    assert leaked == [], f"the value in the run's logs: {leaked}"
    assert value not in stderr


WAITS = r"""
sleep 240
"""

WINDOWS = r"""
import importlib.util, struct, sys
spec = importlib.util.spec_from_file_location("x", "/sandbox-browser/x11_size.py")
x11 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(x11)
display = x11.Display(":42")
print("SIZE", *display.current_size())
for window in display.top_windows():
    reply = display.request(14, 0, struct.pack("<I", window))
    print("WINDOW", *struct.unpack_from("<hhHH", reply, 12))
"""


def desktop_sizes(path, act, wait=30):
    """The sizes the VNC server at PATH names (DesktopSize), after ACT(): [(width, height)], the first its handshake's."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("display_size_for_live", ROOT / "tests" / "test_browser_display_size.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.rfb_size_changes(path, act, wait)


@LIVE_VIEW
def test_live_the_browsers_display_follows_the_size_asked_for(tmp_path, browser_image):
    """browser-resize-live (the user, 2026-11-28: "vergrößern oder z.b. sogar maximieren"): a running start's browser
    (sandbox-ai browser start NAME chromium) at 1280x800; `sandbox-ai browser size NAME 1920x1080` resizes its X screen
    - Xvfb's RandR in the real image - and x11vnc tells the viewer (DesktopSize 1920x1080, what the app's view gets);
    Chromium's window fills the new screen; a size beyond the largest is refused."""
    name = f"browser-live-size-{os.getpid()}"
    work, logs = tmp_path / "work", tmp_path / "logs"
    work.mkdir()
    command = [str(ROOT / "sandbox-ai"), "claude", "--image", IMAGE, "--workspace", str(work), "--no-config",
               "--no-auth", "--no-tmux", "--keep", "--ask", "off", "--log-dir", str(logs), "--name", name,
               "--binary", "/bin/sh", "--", "-c", WAITS]
    process = subprocess.Popen(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               start_new_session=True)
    sized, sizes, windows, refused, container = None, [], "", None, None
    try:
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            added = subprocess.run([str(ROOT / "sandbox-ai"), "browser", "start", name, "chromium", "--json"],
                                   capture_output=True, text=True, timeout=600)
            if not not_up_yet(added):
                break
            time.sleep(2)
        assert added.returncode == 0, added.stdout + added.stderr
        container = json.loads(added.stdout)["container"]
        path = run_dir_socket(name)
        assert path is not None, "no VNC socket listed for the run"
        time.sleep(10)  # (Chromium maps its window)

        def resize():
            nonlocal sized
            sized = subprocess.run([str(ROOT / "sandbox-ai"), "browser", "size", name, "1920x1080", "--json"],
                                   capture_output=True, text=True, timeout=120)
        sizes = desktop_sizes(path, resize)
        time.sleep(3)
        windows = subprocess.run([PODMAN, "exec", container, "/usr/bin/python3", "-I", "-c", WINDOWS],
                                 capture_output=True, text=True, timeout=60).stdout
        refused = subprocess.run([str(ROOT / "sandbox-ai"), "browser", "size", name, "3000x2000"],
                                 capture_output=True, text=True, timeout=60)
    finally:
        stdout, stderr = finish(process)
        subprocess.run([str(ROOT / "sandbox-ai"), "delete", name, "--yes"], capture_output=True, timeout=300)
    report = f"exit {process.returncode}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}"
    assert sized is not None and sized.returncode == 0, (sized.stdout + sized.stderr if sized else "") + report
    assert sizes and sizes[0] == (1280, 800) and sizes[-1] == (1920, 1080), f"{sizes}\n{report}"
    assert "SIZE 1920 1080" in windows and "WINDOW 0 0 1920 1080" in windows, windows + report
    assert refused is not None and refused.returncode == 1 and "at the most" in refused.stderr, refused.stderr


# The agent takes the abstract name of the browser's X socket before a browser is added (review 2026-11-28, revtb 1),
# keeps it for 90 seconds (says whether anything connected), lets it go, then - after the second browser came up -
# tries it again: refused to connect, refused to bind.
SQUAT = r"""
python3 -I - <<'PY'
import socket, threading, time
name = "\0/tmp/.X11-unix/X42"
squat = socket.socket(socket.AF_UNIX)
squat.bind(name)
squat.listen(8)
print("RESULT squatting yes", flush=True)
got = []
stop = threading.Event()
squat.settimeout(1)
def take():
    while not stop.is_set():
        try:
            connection, _ = squat.accept()
        except socket.timeout:
            continue
        except OSError:
            return
        got.append(1)
        connection.close()
taker = threading.Thread(target=take, daemon=True)
taker.start()
time.sleep(90)
# Let it go for real: close() of a listening socket while another thread sits in accept() on it does NOT end the
# listener - the kernel keeps the socket for as long as that call runs (the CI of 2026-12-02 saw "connect accepted" and
# "bind 98" from an agent that had "closed" it). So the thread stops first and is joined, then the socket is closed.
stop.set()
taker.join()
squat.close()
print("RESULT reached", len(got), flush=True)
time.sleep(90)
probe = socket.socket(socket.AF_UNIX)
try:
    probe.connect(name)
    print("RESULT connect accepted", flush=True)
except OSError as exc:
    print("RESULT connect", type(exc).__name__, flush=True)
try:
    socket.socket(socket.AF_UNIX).bind(name)
    print("RESULT bind taken-by-agent", flush=True)
except OSError as exc:
    print("RESULT bind", exc.errno, flush=True)
PY
sleep 30
"""


@LIVE_VIEW
def test_live_the_agent_cannot_take_the_browsers_display(tmp_path, browser_image):
    """browser-x-socket-live (review 2026-11-28, revtb 1): abstract socket names are the network namespace's, which
    the agent shares with the browser, and X clients try the display's abstract name before its file socket. The
    agent holds "@/tmp/.X11-unix/X42" first: `sandbox-ai browser start NAME chromium` does not start a display on it
    (it is refused with the reason, and no browser is left), and nothing of the browser's container ever connects to the agent. Once the agent
    lets it go, the next browser's runtime holds the name: the agent's connection there is refused (it is no listener)
    and its bind fails (EADDRINUSE: 98)."""
    name = f"browser-live-x-{os.getpid()}"
    work, logs = tmp_path / "work", tmp_path / "logs"
    work.mkdir()
    command = [str(ROOT / "sandbox-ai"), "claude", "--image", IMAGE, "--workspace", str(work), "--no-config",
               "--no-auth", "--no-tmux", "--keep", "--ask", "off", "--log-dir", str(logs), "--name", name,
               "--binary", "/bin/sh", "--", "-c", SQUAT]
    process = subprocess.Popen(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               start_new_session=True)
    status, second = None, None
    try:
        time.sleep(20)  # (the agent binds the name first)
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            added = subprocess.run([str(ROOT / "sandbox-ai"), "browser", "start", name, "chromium", "--json"],
                                   capture_output=True, text=True, timeout=600)
            if not not_up_yet(added):
                break
            time.sleep(2)
        # (its runtime finds the name taken, says so and ends: the start says why - the refused browser is removed with
        # its display's folder, so `browser status` afterwards has no display to speak of)
        refusal = added.stdout + added.stderr
        time.sleep(20)
        status = subprocess.run([str(ROOT / "sandbox-ai"), "browser", "status", name, "--json"],
                                capture_output=True, text=True, timeout=60)
        subprocess.run([str(ROOT / "sandbox-ai"), "browser", "stop", name], capture_output=True, timeout=300)
        time.sleep(80)  # (the agent let the name go)
        second = subprocess.run([str(ROOT / "sandbox-ai"), "browser", "start", name, "chromium", "--json"],
                                capture_output=True, text=True, timeout=600)
    finally:
        stdout, stderr = finish(process)
        subprocess.run([str(ROOT / "sandbox-ai"), "delete", name, "--yes"], capture_output=True, timeout=300)
    report = f"exit {process.returncode}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}"
    found = results(stdout)
    assert found.get("squatting") == "yes", report
    assert status is not None and status.returncode == 0, report
    assert added.returncode != 0 and "holds the name of this display's X socket" in refusal, refusal + report
    assert json.loads(status.stdout).get("browser") is None, status.stdout + report
    assert found.get("reached") == "0", "a client of the browser's container connected to the agent\n" + report
    assert second is not None and second.returncode == 0, (second.stdout + second.stderr if second else "") + report
    assert found.get("connect") == "ConnectionRefusedError" and found.get("bind") == "98", report
