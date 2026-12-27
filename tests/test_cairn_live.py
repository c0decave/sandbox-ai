"""Cairn as a part of its own (--cairn: sandbox/cairn.py, docs/CAIRN_REVIEW.md) in a real pod: its container's
server answers on the pod's loopback only (127.0.0.1:8000), the start's project is on its board, the relay's socket
is in the agent's container, and its dispatcher runs a task through the relay - the session's own claude CLI as its
worker, which asks the scripted model on this host (--llm with its Anthropic Messages API: no provider, no key).
Cairn itself reaches nothing: the run's logs show no host but the model's, and no telemetry host. What a user sees
first is checked too (check of Cairn out of the box, 2026-12-17): `sandbox-ai session parts` (the app's Sessions
rows) names Cairn and the browser running, and the sandbox's browser runs with Cairn's board as its page.

Needs Podman and the images localhost/sandbox-ai-cairn and localhost/sandbox-ai-browser (sandbox-ai build claude,
sandbox-ai build cairn, sandbox-ai build browser). Run: python -m pytest -v --agent-live tests/test_cairn_live.py (CI:
the job "agents-live", cairn; on your machine: scripts/live_check_agents.sh cairn). tests/live_agents.py has what the
checks share."""
import json
import os
import signal
import subprocess
import sys
import threading
import time

import pytest

import live_agents as L

IMAGES = ["localhost/claude-sandbox:latest", "localhost/sandbox-ai-cairn:latest", "localhost/sandbox-ai-browser:latest"]
SKIP = L.skip_reason(IMAGES, mcp=False)
TOKEN = "LIVEORIGIN7731"

pytestmark = [pytest.mark.agent_live, pytest.mark.skipif(SKIP is not None, reason=SKIP or "")]

SCRIPT = r"""
set -u
python3 -I - <<'EOF'
import json, os, time, urllib.request
base = "http://127.0.0.1:8000"
for _ in range(120):
    try:
        with urllib.request.urlopen(base + "/", timeout=5) as answer:
            print("RESULT serve", answer.status, flush=True)
            break
    except OSError:
        time.sleep(1)
else:
    print("RESULT serve none", flush=True)
listening = set()
for table in ("/proc/net/tcp", "/proc/net/tcp6"):
    try:
        lines = open(table).read().splitlines()[1:]
    except OSError:
        continue
    for line in lines:
        fields = line.split()
        if fields[3] == "0A" and int(fields[1].split(":")[1], 16) == 8000:
            listening.add(fields[1].split(":")[0])
print("RESULT listen", ",".join(sorted(listening)) or "none", flush=True)
# The relay comes up beside the board, not before it: wait for its socket (a moment after the board answers).
for _ in range(60):
    if os.path.exists("/sandbox/cairn/relay.sock"):
        break
    time.sleep(1)
print("RESULT relay", "socket" if os.path.exists("/sandbox/cairn/relay.sock") else "none", flush=True)
try:
    with urllib.request.urlopen(base + "/projects", timeout=30) as answer:
        print("RESULT projects", json.dumps([p.get("title") for p in json.loads(answer.read())]), flush=True)
except OSError as exc:
    print("RESULT projects failed", exc, flush=True)
seen = {}
for _ in range(240):
    try:
        with urllib.request.urlopen("http://127.0.0.1:__PORT__/live/seen", timeout=5) as answer:
            seen = json.loads(answer.read())
    except OSError as exc:
        seen = {"error": str(exc)}
    if seen.get("messages"):
        break
    time.sleep(1)
time.sleep(5)
print("RESULT seen", json.dumps(seen), flush=True)
print("RESULT runs", ",".join(sorted(os.listdir("/work/cairn/runs"))) if os.path.isdir("/work/cairn/runs") else "none",
      flush=True)
EOF
exit 0
"""


def results(stdout):
    found = {}
    for line in stdout.splitlines():
        if line.startswith("RESULT "):
            _, name, value = (line.split(" ", 2) + [""])[:3]
            found[name] = value
    return found


# Run in the browser's container: whether Chromium runs with Cairn's board as its page.
BROWSER_PROBE = r"""
import os
found = False
for pid in os.listdir("/proc"):
    try:
        words = open(f"/proc/{pid}/cmdline", "rb").read().split(b"\0")
    except OSError:
        continue
    if words and b"chromium" in words[0] and b"http://127.0.0.1:8000/" in words:
        found = True
print("BOARD" if found else "NONE")
"""


# macOS: --cairn brings no browser (the live view of the sandbox's browser is Linux-only for now; cairn.py's notes say
# so and the agent reaches the board at 127.0.0.1:8000), so the start's parts are Cairn alone (0.2.89's live check on
# the Mac: "Cairn and its browser not running: {'cairn': 'running'}").
BROWSER_PART = sys.platform != "darwin"


def board_in_the_browser(live, run, process, wait=600):
    """({kind: state} of the start's Cairn and browser parts (sandbox-ai session parts RUN --json), whether Chromium in
    the browser's container runs with Cairn's board as its page), once both run (Cairn alone without BROWSER_PART) or
    WAIT seconds passed."""
    parts, page = {}, False
    for _ in range(wait // 2):
        if process.poll() is not None:
            break
        done = live.sandbox_ai("session", "parts", run, "--json", timeout=60)
        if done.returncode == 0:
            components = json.loads(done.stdout).get("components") or []
            parts = {item["kind"]: item.get("state") for item in components if item.get("kind") in ("cairn", "browser")}
            browser = [item.get("container") for item in components if item.get("kind") == "browser"]
            if not BROWSER_PART and parts.get("cairn") == "running":
                break
            if parts.get("browser") == "running" and browser and browser[0]:
                probe = subprocess.run(["podman", "exec", browser[0], "/usr/bin/python3", "-I", "-c", BROWSER_PROBE],
                                       env=live.env, capture_output=True, text=True, timeout=60)
                page = probe.stdout.strip() == "BOARD"
                if page and parts.get("cairn") == "running":
                    break
        time.sleep(2)
    return parts, page


def test_cairns_part_serves_on_loopback_and_runs_one_task_through_the_relay(tmp_path):
    live = L.Live(tmp_path, anthropic=True, token=TOKEN)
    try:
        script = SCRIPT.replace("__PORT__", str(live.port))
        process, logs = live.spawn(
            "claude", ["--cairn", "--cairn-origin", f"The machine {TOKEN}", "--cairn-goal", f"Describe {TOKEN}",
                       "--cairn-hint", f"Look at {TOKEN}", "--llm", L.LLM, "--no-provider-defaults",
                       "--binary", "/bin/bash"],
            ["-c", script], "live-cairn")
        ended = {}
        reader = threading.Thread(target=lambda: ended.update(zip(("stdout", "stderr"), process.communicate())),
                                  daemon=True)
        reader.start()
        # While it runs, what a user sees first: the start's parts (the app's Sessions rows) name Cairn and the
        # browser running, and the browser started on Cairn's board (--cairn brings it; the app's Browser window).
        parts, page = board_in_the_browser(live, L.start_name("live-cairn"), process)
        reader.join(timeout=900)
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=120)
            reader.join(timeout=120)
        status, stdout = process.returncode, ended.get("stdout", "")
        stderr = ended.get("stderr", "") + ("" if "stderr" in ended else "\n(the check stopped the sandbox after 900 s)")
        text = L.run_report(status, stdout, stderr)
        found = results(stdout)
        requests = live.model_requests()
        reached, refused = L.reached_and_refused(logs)
        seen = json.loads(found.get("seen") or "{}") if found.get("seen", "").startswith("{") else {}
        L.report("cairn", {"exit": status, "serve": found.get("serve"), "listen": found.get("listen"),
                           "relay": found.get("relay"), "projects": found.get("projects"), "seen": seen,
                           "runs": found.get("runs"), "model_requests": len(requests),
                           "token_in_a_prompt": any(r.get("token") for r in requests), "reached": sorted(reached),
                           "refused": sorted(refused), "parts": parts, "browser_page": page})
        assert status == 0, text
        if BROWSER_PART:
            assert parts.get("cairn") == "running" and parts.get("browser") == "running", \
                f"sandbox-ai session parts: Cairn and its browser not running: {parts}\n{text}"
        else:
            assert parts == {"cairn": "running"}, \
                f"sandbox-ai session parts on macOS: Cairn alone, no browser: {parts}\n{text}"
        assert page or not BROWSER_PART, \
            f"the sandbox's browser did not start on Cairn's board (http://127.0.0.1:8000/)\n{text}"
        assert found.get("serve") == "200", f"Cairn's server did not answer on 127.0.0.1:8000\n{text}"
        # 0100007F: 127.0.0.1 in /proc/net/tcp (and its IPv6 forms): never 0.0.0.0 (00000000) or ::.
        addresses = [a for a in found.get("listen", "").split(",") if a]
        assert addresses and all(a in ("0100007F", "00000000000000000000000001000000") for a in addresses), \
            f"Cairn's server listens beyond the loopback: {addresses}\n{text}"
        assert found.get("relay") == "socket", f"no relay in the agent's container\n{text}"
        assert f"sandbox-ai: The machine {TOKEN}" in found.get("projects", ""), f"the start's project\n{text}"
        assert seen.get("messages"), f"the dispatcher's worker never asked the model: no task ran\n{text}"
        assert any(r.get("path", "").split("?")[0].endswith("/messages") for r in requests), text
        assert found.get("runs", "none") != "none", f"the worker ran in no project folder of /work\n{text}"
        # (a name, not the address the model's relay is logged with)
        outside = sorted(host for host in reached if host not in L.LOOPBACK and any(c.isalpha() for c in host)
                         and ":" not in host)
        assert not outside, f"the run reached hosts besides the model: {outside}\n{text}"
    finally:
        live.close()
