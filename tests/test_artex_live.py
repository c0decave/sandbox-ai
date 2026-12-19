"""ARTEX's own image, really built (`sandbox-ai build artex`): the build runs every check of Containerfile.artex - the
reviewed source, REMOVE and the patches with the source stage's own checks, the console's and the server's builds,
sandbox-ai's Go tests of its patches, the built binary's checks - and these look at what came out. Live 2026-12-17:
the source stage failed on a check that no test ran (the other ARTEX tests fake Podman or need ARTEX_SOURCE), so the
image is built in CI (the job "agents-live", artex) and checked here.

Needs Podman and the image localhost/sandbox-ai-artex (sandbox-ai build artex). Run: python -m pytest -v --agent-live
tests/test_artex_live.py.

What a user does first is checked too (the check of ARTEX out of the box, 2026-12-17): a start with --artex beside an
agent (the codex image, its agent a shell that waits), the console forwarded to this computer's 127.0.0.1 and named,
with its password, by `sandbox-ai artex console`; that password logs in, the console is English, the first-caller setup
and the self-update are gone, another origin is refused; the agent reaches ARTEX's API at $SANDBOX_AI_ARTEX; ARTEX
reaches no host by name; the run's end takes the console along. Needs localhost/codex-sandbox too (sandbox-ai build
codex)."""
import http.server
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request

import pytest

import live_agents as L

IMAGE = "localhost/sandbox-ai-artex:latest"
AGENT_IMAGE = "localhost/codex-sandbox:latest"
SKIP = L.skip_reason([IMAGE], mcp=False)
START_SKIP = SKIP or L.skip_reason([IMAGE, AGENT_IMAGE], mcp=False)
COMMIT = "253a8eeac3b278cd4ff383674a31a0edcc34e143"
LOOPBACK_V4 = "0100007F"  # 127.0.0.1 as /proc/net/tcp writes it

pytestmark = [pytest.mark.agent_live]
image_built = pytest.mark.skipif(SKIP is not None, reason=SKIP or "")


def inside(*command):
    """COMMAND in a throwaway container of the image, without its entry point and without a network."""
    return subprocess.run(["podman", "run", "--rm", "--network=none", "--entrypoint", command[0], IMAGE, *command[1:]],
                          capture_output=True, text=True, timeout=300)


@image_built
def test_the_image_is_artex_s_of_the_reviewed_commit():
    done = subprocess.run(["podman", "image", "inspect", "--format",
                           '{{index .Labels "sandbox-ai.role"}} {{index .Labels "sandbox-ai.artex-commit"}}', IMAGE],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == ["artex", COMMIT]
    source = inside("cat", "/opt/artex/SOURCE")
    assert source.returncode == 0 and f"commit {COMMIT}" in source.stdout, source.stderr


@image_built
def test_the_binary_has_sandbox_ai_s_changes_and_no_self_update_or_exit_ip_service():
    flags = inside("/opt/artex/bin/artex", "-h")
    assert "-admin-password-file" in flags.stdout + flags.stderr
    for absent in ("api.ipify.org", "ifconfig.me", "artex/selfupdate"):
        found = inside("grep", "-aqF", "--", absent, "/opt/artex/bin/artex")
        assert found.returncode == 1, (absent, found.returncode, found.stderr)


@image_built
def test_no_package_manager_is_left_to_install_at_run_time():
    for tool in ("npm", "npx"):
        assert inside("sh", "-c", f"command -v {tool}").returncode != 0, tool
    assert inside("playwright-mcp", "--version").returncode == 0  # (the pinned browser MCP, not npx)


# -- what a user does first: a start with --artex, its console on this computer, its password --

DONE = ".artex-live-done"  # in the workspace: the host's sign to the agent's shell that the checks are over
SCRIPT = r"""
set -u
python3 -I - <<'PROBE'
import os, time, urllib.request
base = os.environ.get("SANDBOX_AI_ARTEX", "")
print("RESULT env", base or "none", flush=True)
status = "none"
for _ in range(600):
    try:
        with urllib.request.urlopen(base + "/api/health", timeout=5) as answer:
            status = str(answer.status)
            break
    except Exception:
        time.sleep(1)
print("RESULT health", status, flush=True)
for _ in range(1200):
    if os.path.exists("/work/__DONE__"):
        break
    time.sleep(1)
print("RESULT done", flush=True)
PROBE
exit 0
""".replace("__DONE__", DONE)


def results(stdout):
    found = {}
    for line in stdout.splitlines():
        if line.startswith("RESULT "):
            _, name, value = (line.split(" ", 2) + [""])[:3]
            found[name] = value
    return found


def ask(url, path, method="GET", body=None, headers=None):
    """(status, body) of one request to the forwarded console."""
    request = urllib.request.Request(url + path, method=method, data=json.dumps(body).encode() if body else None,
                                     headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            return answer.status, answer.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")


def listening_on(port):
    """The local addresses (as /proc/net/tcp writes them) this computer listens on PORT at."""
    return [line.split()[1].rsplit(":", 1)[0] for name in ("/proc/net/tcp", "/proc/net/tcp6") if Path(name).exists()
            for line in Path(name).read_text().splitlines()[1:]
            if line.split()[3] == "0A" and int(line.split()[1].rsplit(":", 1)[1], 16) == port]


@pytest.mark.skipif(START_SKIP is not None, reason=START_SKIP or "")
def test_a_start_with_artex_forwards_its_console_and_its_password_logs_in(tmp_path):
    live = L.Live(tmp_path)
    name = "live-artex"
    process, logs = live.spawn("codex", ["--artex", "--llm", L.LLM, "--no-provider-defaults", "--binary", "/bin/bash"],
                               ["-c", SCRIPT], name)
    ended = {}
    reader = threading.Thread(target=lambda: ended.update(zip(("stdout", "stderr"), process.communicate())),
                              daemon=True)
    reader.start()
    run, url = L.start_name(name), None
    try:
        said = None
        for _ in range(450):  # the pod, PostgreSQL's first cluster, ARTEX's start (its own wait: 240 s)
            said = live.sandbox_ai("artex", "console", run, "--json", timeout=60)
            if said.returncode == 0 or process.poll() is not None:
                break
            time.sleep(2)
        assert said.returncode == 0, f"sandbox-ai artex console: {said.stderr}\n{ended.get('stderr', '')[-4000:]}"
        console = json.loads(said.stdout)
        url, password = console["url"], console["password"]
        assert re.fullmatch(r"http://127\.0\.0\.1:\d+", url) and console["user"] == "ARTEX", console
        plain = live.sandbox_ai("artex", "console", run, timeout=60)
        assert plain.returncode == 0 and url in plain.stdout and password in plain.stdout, plain.stderr
        status, body = ask(url, "/api/health")
        assert status == 200, body
        # The start page is ARTEX's redirect (app/(external)/page.tsx: redirect("/function/tasks")). Next 16.2.9's
        # static export writes it as its error shell - <html id="__next_error__">, the console's title, no lang, and
        # (build-time prerender: serverCapturedErrors [], app-render.js) no refresh meta - with the redirect only in
        # the page's inlined RSC payload, as the error's digest "NEXT_REDIRECT;replace;/function/tasks;307;": the
        # browser's router follows it. 0.2.84's CI took the shell for the page, then looked for a meta it lacks.
        pages = {path: ask(url, path) for path in ("/", "/function/tasks/", "/login/")}
        # (0.2.84's CI: the digest is in the payload as escaped JSON split over its script chunks - "NEXT_REDIRECT;"
        # is there, its target not in one piece: the redirect is held by its marker, the pages it leads to below.)
        shown = "\n".join(f"{path}: {status} {page[:2048]!r} around the redirect: "
                          f"{[page[max(0, m.start() - 60):m.end() + 200] for m in re.finditer('NEXT_REDIRECT', page)][:2]}"
                          for path, (status, page) in pages.items())
        status, start = pages["/"]
        assert status == 200 and "NEXT_REDIRECT" in start and "__next_error__" in start, shown
        for path in ("/function/tasks/", "/login/"):  # what a user sees next: the console in English (patch 6)
            status, page = pages[path]
            assert status == 200 and re.search(r'<html lang="en"', page) and "__next_error__" not in page, \
                (path, shown)
        assert ask(url, "/api/auth/init", "POST", {"password": "someone-else-1"})[0] in (403, 404, 405), \
            "the first caller never becomes the admin"
        assert ask(url, "/api/auth/login", "POST", {"username": "ARTEX", "password": "wrong-password-1"})[0] == 401
        status, body = ask(url, "/api/auth/login", "POST", {"username": "ARTEX", "password": password})
        assert status == 200 and json.loads(body).get("token"), body
        bearer = {"Authorization": "Bearer " + json.loads(body)["token"]}
        assert ask(url, "/api/update/check", headers=bearer)[0] == 404, "no self-update"
        assert ask(url, "/api/stats", headers=bearer)[0] == 200
        assert ask(url, "/api/stats", headers={**bearer, "Origin": "http://evil.example"})[0] == 403, \
            "another origin is refused"
        port = int(url.rsplit(":", 1)[1])
        addresses = listening_on(port)
        assert addresses and all(address == LOOPBACK_V4 for address in addresses), addresses
    finally:
        (tmp_path / f"work-{name}" / DONE).write_text("")
        for _ in range(300):
            if process.poll() is not None:
                break
            time.sleep(1)
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=120)
        reader.join(timeout=60)
        live.close()
    stdout, stderr = ended.get("stdout", ""), ended.get("stderr", "")
    text = L.run_report(process.returncode, stdout, stderr)
    found = results(stdout)
    reached, refused = L.reached_and_refused(logs)
    L.report("artex", {"exit": process.returncode, "env": found.get("env"), "health": found.get("health"),
                       "console": url, "reached": sorted(reached), "refused": sorted(refused)})
    assert process.returncode == 0, text
    assert re.search(r"artex: the console is at http://127\.0\.0\.1:\d+ \(user ARTEX; the password: sandbox-ai "
                     r"artex console\)", stderr), f"the start says where its console is\n{text}"
    assert found.get("env") == "http://127.0.0.1:8787" and found.get("health") == "200", \
        f"the agent did not reach ARTEX's API at $SANDBOX_AI_ARTEX\n{text}"
    outside = sorted(host for host in reached if host not in L.LOOPBACK and any(c.isalpha() for c in host)
                     and ":" not in host)
    assert not outside, f"the run reached hosts by name: {outside}\n{text}"
    gone = live.sandbox_ai("artex", "console", run, timeout=60)
    assert gone.returncode == 1, "the console is gone with the run"


def console_of(live, name, other_than=None, tries=450):
    """`sandbox-ai artex console NAME --json` once it answers (and, with OTHER_THAN, names another password: the next
    run's console)."""
    said = None
    for _ in range(tries):
        said = live.sandbox_ai("artex", "console", name, "--json", timeout=60)
        if said.returncode == 0 and json.loads(said.stdout).get("password") != other_than:
            return json.loads(said.stdout)
        time.sleep(2)
    raise AssertionError(f"sandbox-ai artex console {name}: {said.stderr if said else ''}")


def psql(live, container, sql):
    """SQL in ARTEX's database, as ARTEX's user over PostgreSQL's socket in its container (artex_runtime.py's)."""
    return subprocess.run(["podman", "exec", container, "/usr/lib/postgresql/15/bin/psql", "-h", "/tmp/artex-pg",
                           "-U", "artex", "-d", "artex", "-Atqc", sql], env=live.env, capture_output=True, text=True,
                          timeout=120)


@pytest.mark.skipif(START_SKIP is not None, reason=START_SKIP or "")
def test_its_data_survives_a_restart_of_the_session_and_goes_with_it(tmp_path):
    """The human (0.2.84): "wir brauchen artex mit persistenten sessions". A session with --artex (no --artex-data:
    kept with the session is the default) keeps ARTEX's database in its volume: a row written in the first run is
    there after a stop and a resume; the new run's admin password replaces the kept one (the old one is refused, the
    new one logs in); its delete without an answer keeps the volume (the human's choice, 0.2.84), with
    --artex-data delete it goes."""
    live = L.Live(tmp_path)
    name = L.start_name("live-artex-kept")
    work = tmp_path / "work-kept"
    work.mkdir()
    volume = f"sandbox-ai-svc-{name}_artex-0"
    try:
        started = live.sandbox_ai("codex", "--workspace", str(work), "--no-config", "--no-auth", "--ask", "off",
                                  "--session", name, "--artex", "--llm", L.LLM, "--no-provider-defaults",
                                  "--binary", "/usr/bin/python3", "--", "-I", "-c", "import time; time.sleep(3600)",
                                  timeout=900)
        assert started.returncode == 0, started.stderr[-4000:]
        first = console_of(live, name)
        assert first["data"] == "session" and first["volume"] == volume, first
        login = {"username": "ARTEX"}
        status, body = ask(first["url"], "/api/auth/login", "POST", {**login, "password": first["password"]})
        assert status == 200, body
        old_token = json.loads(body)["token"]
        made = psql(live, first["container"], "CREATE TABLE sandbox_ai_live_kept (v text); "
                                              "INSERT INTO sandbox_ai_live_kept VALUES ('kept')")
        assert made.returncode == 0, made.stderr
        stopped = live.sandbox_ai("session", "stop", name, timeout=300)
        assert stopped.returncode == 0, stopped.stderr[-4000:]
        resumed = live.sandbox_ai("resume", name, timeout=900)
        assert resumed.returncode == 0, resumed.stderr[-4000:]
        second = console_of(live, name, other_than=first["password"])
        assert second["volume"] == volume, second
        found = psql(live, second["container"], "SELECT v FROM sandbox_ai_live_kept")
        assert found.returncode == 0 and found.stdout.strip() == "kept", (found.stdout, found.stderr)
        assert ask(second["url"], "/api/auth/login", "POST", {**login, "password": first["password"]})[0] == 401
        # review round 1 (finding 18): the token signing key is new at every start - the last run's login is refused
        assert ask(second["url"], "/api/stats", headers={"Authorization": f"Bearer {old_token}"})[0] == 401
        # (finding 11): the stop ended PostgreSQL cleanly - no crash recovery at this start
        logs = subprocess.run(["podman", "logs", second["container"]], env=live.env, capture_output=True, text=True,
                              timeout=120)
        assert "not properly shut down" not in logs.stdout + logs.stderr, (logs.stdout + logs.stderr)[-3000:]
        # (finding 5): ARTEX killed in the middle of the run is started again by its runtime, its data still there
        killed = subprocess.run(["podman", "exec", second["container"], "/usr/bin/python3", "-I", "-c",
                                 "import os, signal\nfor p in os.listdir('/proc'):\n    if p.isdigit():\n        try:\n"
                                 "            comm = open(f'/proc/{p}/comm').read().strip()\n        except OSError:\n"
                                 "            continue\n        if comm == 'artex':\n            os.kill(int(p), signal.SIGKILL)"],
                                env=live.env, capture_output=True, text=True, timeout=120)
        assert killed.returncode == 0, killed.stderr
        for _ in range(60):
            try:
                if ask(second["url"], "/api/health")[0] == 200:
                    break
            except OSError:
                pass
            time.sleep(2)
        assert ask(second["url"], "/api/health")[0] == 200, "ARTEX was not started again after its crash"
        assert psql(live, second["container"], "SELECT v FROM sandbox_ai_live_kept").stdout.strip() == "kept"
        status, body = ask(second["url"], "/api/auth/login", "POST", {**login, "password": second["password"]})
        assert status == 200 and json.loads(body).get("token"), body
        stopped = live.sandbox_ai("session", "stop", name, timeout=300)
        assert stopped.returncode == 0, stopped.stderr[-4000:]
        kept = live.sandbox_ai("artex", "data", "list", "--json", timeout=120)
        assert any(entry["volume"] == volume and entry["state"] == "in use" for entry in json.loads(kept.stdout)), \
            kept.stdout
    finally:
        live.sandbox_ai("session", "stop", name, timeout=300)
        live.sandbox_ai("session", "delete", name, "--yes", "--artex-data", "delete", timeout=300)
        live.close()
    assert subprocess.run(["podman", "volume", "exists", volume], env=live.env).returncode == 1, \
        "--artex-data delete: the volume goes with the session"


# -- review round 2 of 0.2.84: ARTEX's tools trust the run's session CA (artex.trust_files, artex_runtime.trust_store) --

TLS_PROBE = r"""
import json, os, subprocess, sys
url = sys.argv[1]
env = None
for pid in os.listdir("/proc"):  # ARTEX's own environment (artex_runtime.environment): what its agents' shell gets
    if pid.isdigit():
        try:
            if os.readlink(f"/proc/{pid}/exe") == "/opt/artex/bin/artex":
                raw = open(f"/proc/{pid}/environ", "rb").read().decode()
                env = dict(item.split("=", 1) for item in raw.split("\0") if "=" in item)
                break
        except OSError:
            continue
if env is None:
    print(json.dumps({"error": "no ARTEX process"}))
    sys.exit(0)
# ARTEX's traffic capture on (agent/worker.go proxyEnv): its own CA in these; here the image's bundle stands in for it.
capture = {**env, **{name: "/etc/ssl/certs/ca-certificates.crt" for name in
                     ("SSL_CERT_FILE", "CURL_CA_BUNDLE", "REQUESTS_CA_BUNDLE", "GIT_SSL_CAINFO")}}
python = "import sys, urllib.request; print(urllib.request.urlopen(sys.argv[1], timeout=30).read().decode())"
checks = {
    "curl": (["curl", "-sS", "--max-time", "30", url], env),
    "python": (["python3", "-I", "-c", python, url], env),
    "python_capture": (["python3", "-I", "-c", python, url], capture),
    "chromium": (["timeout", "90", "/usr/lib/chromium/chromium", "--headless=new", "--no-sandbox", "--disable-gpu",
                  "--user-data-dir=/tmp/sandbox-ai-live-chromium", "--dump-dom", url], env),
}
found = {"env": {k: env.get(k) for k in ("SSL_CERT_FILE", "SSL_CERT_DIR", "CURL_CA_BUNDLE", "NODE_EXTRA_CA_CERTS")},
         "ca": sorted(os.listdir("/sandbox-artex/ca")) if os.path.isdir("/sandbox-artex/ca") else None}
for name, (argv, environment) in checks.items():
    done = subprocess.run(argv, env=environment, capture_output=True, text=True, timeout=120)
    found[name] = {"exit": done.returncode, "out": done.stdout[-600:], "err": done.stderr[-600:]}
print(json.dumps(found))
"""


def proxy_records(state, destination, keep=12):
    """The connection proxy's records (connections-*.jsonl below STATE) of DESTINATION, the last KEEP, each whole but
    for its request's and answer's wire and bodies: what tells a reset apart (event, stage, error, failure, reason)."""
    found = []
    for path in sorted(Path(state).rglob("connections-*.jsonl")):
        for line in path.read_text(errors="replace").splitlines():
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if isinstance(record, dict) and record.get("destination") == destination:
                found.append({key: value for key, value in record.items() if key not in ("request", "response")})
    return found[-keep:]


@pytest.mark.skipif(START_SKIP is not None, reason=START_SKIP or "")
def test_artex_s_tools_trust_the_session_ca_through_the_proxy(tmp_path):
    """A TLS target on this host's address (its certificate of a CA of the test's, given with --upstream-ca, so that
    the proxy verifies it and opens it): from ARTEX's container, with ARTEX's own environment, curl and Python's
    urllib fetch it without -k (the proxy's certificate, of the run's CA), Python also with the environment ARTEX's
    traffic capture gives its worker (only SSL_CERT_DIR names the run's CA then), and Chromium (its managed policy)."""
    openssl = shutil.which("openssl")
    if not openssl:
        pytest.skip("no openssl to make the target's certificate")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("192.0.2.1", 9))
        address = probe.getsockname()[0]
    assert not address.startswith("127."), "this host has no address of its own to test with"
    certs = tmp_path / "certs"
    certs.mkdir()

    def run(*argv):
        subprocess.run([openssl, *argv], check=True, capture_output=True)
    run("req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-subj",
        "/CN=artex live target CA", "-days", "2", "-keyout", str(certs / "ca.key"), "-out", str(certs / "ca.pem"),
        "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign")
    run("req", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-subj", f"/CN={address}",
        "-keyout", str(certs / "leaf.key"), "-out", str(certs / "leaf.csr"))
    (certs / "ext").write_text(f"subjectAltName=IP:{address}\n")
    run("x509", "-req", "-in", str(certs / "leaf.csr"), "-CA", str(certs / "ca.pem"), "-CAkey", str(certs / "ca.key"),
        "-CAcreateserial", "-days", "2", "-extfile", str(certs / "ext"), "-out", str(certs / "leaf.pem"))

    class Answer(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            body = b"artex-trusts-the-session-ca"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(("0.0.0.0", 0), Answer)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certs / "leaf.pem", certs / "leaf.key")
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    target = f"{address}:{server.server_address[1]}"
    live = L.Live(tmp_path)
    name = L.start_name("live-artex-ca")
    work = Path(tempfile.mkdtemp(prefix="artex-ca-", dir=tmp_path))
    try:
        started = live.sandbox_ai("codex", "--workspace", str(work), "--no-config", "--no-auth", "--ask", "off",
                                  "--session", name, "--artex", "--artex-data", "fresh", "--llm", L.LLM,
                                  "--no-provider-defaults", "--allow-tcp", target,
                                  "--upstream-ca", f"{address}={certs / 'ca.pem'}",
                                  "--binary", "/usr/bin/python3", "--", "-I", "-c", "import time; time.sleep(3600)",
                                  timeout=900)
        assert started.returncode == 0, started.stderr[-4000:]
        console = console_of(live, name)
        probed = subprocess.run(["podman", "exec", console["container"], "/usr/bin/python3", "-I", "-c", TLS_PROBE,
                                 f"https://{target}/"], env=live.env, capture_output=True, text=True, timeout=600)
        assert probed.returncode == 0, probed.stderr[-3000:]
        found = json.loads(probed.stdout.strip().splitlines()[-1])
        # Why a check failed, beside it (CI 13 had only "reset by peer"): the proxy's records of the target whole, and
        # the sandbox's network the start named (this host's address allowed: a network of the sandbox's own).
        found["proxy"] = proxy_records(live.state, target)
        found["start"] = [line[-400:] for line in started.stderr.splitlines() if "sandbox network" in line]
        L.report("artex-ca", found)
        assert found.get("ca") and any(entry.endswith(".0") for entry in found["ca"]), found
        for check in ("curl", "python", "python_capture", "chromium"):
            assert found[check]["exit"] == 0 and "artex-trusts-the-session-ca" in found[check]["out"], \
                (check, found[check], found["proxy"], found["start"], found)
    finally:
        live.sandbox_ai("session", "stop", name, timeout=300)
        live.sandbox_ai("session", "delete", name, "--yes", "--artex-data", "delete", timeout=300)
        live.close()
        server.shutdown()
