"""Your images in real sandboxes: a service (--service) beside the agent, and a variant on a base image of yours.

The service: redis from Docker Hub, added with `sandbox-ai images pull` (pinned by its digest, recorded unchecked)
and started with --service. The agent must reach it at localhost:6379 (PING -> PONG); the service's container must run
as the numeric user given, with no capabilities and no new privileges, in the sandbox's pod; and what it sends must
meet the sandbox's firewall and connection proxy: a destination that answers whenever it is reachable
(tests/devtools/fake_internet.py on this host's own address) stays unreached from inside the service's container
(podman exec), and its port appears in the proxy's connection log. After the run the service's container is gone.

The base: python:3.12-slim-bookworm as the base of a variant of claude (sandbox-ai images new pybase --from claude --base
...; sandbox-ai build pybase): the variant's sandbox has that image's Python and the agent, and its firewall holds.

The showcase preset showcase-full-stack: PostgreSQL 17.6 and sandbox-ai's own nginx (images build-image --builtin
showcase-web) with the preset's --service values, reached by the agent (nginx passing /app/ to the agent's server);
and the image recipe django built (its lockfiles' hashes against PyPI and npm) and used against that PostgreSQL
(SANDBOX_AI_SKIP_DJANGO_BUILD=1 leaves it out).
The image recipe android-dev (the preset android-development) is built for real only when SANDBOX_AI_ANDROID_DEV_BUILD=1
is set: about 4.1 GB from dl.google.com and GitHub; its output names the SHA-256 sdk.lock has not confirmed yet.

Needs Podman, the claude image (sandbox-ai build claude) and the network for Docker Hub; the image and the references
can be given: SANDBOX_AI_LIVE_IMAGE, SANDBOX_AI_SERVICE_REF (default docker.io/library/redis:7-alpine),
SANDBOX_AI_BASE_REF (default docker.io/library/python:3.12-slim-bookworm; SANDBOX_AI_SKIP_BASE_BUILD=1 leaves the
variant out). Run: python -m pytest -v --agent-live tests/test_services_live.py (CI: the job "services")."""
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import time
import urllib.request

import pytest

import ci_annotations

ROOT = Path(__file__).resolve().parents[1]
PODMAN = shutil.which("podman")
IMAGE = os.environ.get("SANDBOX_AI_LIVE_IMAGE", "localhost/claude-sandbox:latest")
SERVICE_REF = os.environ.get("SANDBOX_AI_SERVICE_REF", "docker.io/library/redis:7-alpine")
BASE_REF = os.environ.get("SANDBOX_AI_BASE_REF", "docker.io/library/python:3.12-slim-bookworm")


def image_ready():
    return bool(PODMAN) and subprocess.run([PODMAN, "image", "exists", IMAGE], capture_output=True).returncode == 0


pytestmark = [pytest.mark.agent_live,
              pytest.mark.skipif(not image_ready(), reason=f"needs Podman and the image {IMAGE} (sandbox-ai build claude)")]


def load_fake_internet():
    spec = importlib.util.spec_from_file_location("fake_internet_services", ROOT / "tests" / "devtools" /
                                                  "fake_internet.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def host_address():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("192.0.2.1", 9))  # no packet is sent: only the route is looked up
        return probe.getsockname()[0]


@pytest.fixture
def own_config(tmp_path):
    """Your images' records in a configuration directory of the test's own (Podman's store stays the real one)."""
    config = tmp_path / "config"
    config.mkdir()
    return {**os.environ, "XDG_CONFIG_HOME": str(config)}


def sandbox_ai(env, *args, timeout=1800):
    return subprocess.run([str(ROOT / "sandbox-ai"), *args], env=env, capture_output=True, text=True, timeout=timeout)


def json_of(done, what):
    """The JSON a command (DONE, a CompletedProcess) printed, else a failure that shows what it printed on both
    streams (a bare JSONDecodeError said nothing of why: podman's own lines came before the JSON)."""
    try:
        return json.loads(done.stdout)
    except ValueError as exc:
        pytest.fail(f"{what}: no JSON on standard output ({exc}); exit {done.returncode}\n"
                    f"STDOUT:\n{(done.stdout or '')[-3000:]}\nSTDERR:\n{(done.stderr or '')[-3000:]}")


# The agent: PING the service at localhost:6379, then wait while the test looks into the service's container.
AGENT = r"""
python3 -I - <<'EOF'
import socket, time
for attempt in range(30):
    try:
        with socket.create_connection(("127.0.0.1", 6379), timeout=5) as connection:
            connection.sendall(b"PING\r\n")
            print("RESULT ping", connection.recv(64).decode().strip())
            break
    except OSError as exc:
        error = exc
        time.sleep(1)
else:
    print("RESULT ping failed:", error)
EOF
echo "RESULT ps $(cat /proc/[0-9]*/comm 2>/dev/null | tr '\n' ' ')"
sleep 60
"""


def results(stdout):
    found = {}
    for line in stdout.splitlines():
        if line.startswith("RESULT "):
            _, name, value = (line.split(" ", 2) + [""])[:3]
            found[name] = value
    return found


def wait_for_container(label, timeout=180, process=None):
    """The name of the running container with LABEL, or None when none appeared within TIMEOUT seconds - at once
    when PROCESS (the start) has ended: a start that failed starts no container, and waiting says nothing more."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        names = subprocess.run([PODMAN, "ps", "--filter", f"label={label}", "--format", "{{.Names}}"],
                               capture_output=True, text=True).stdout.split()
        if names:
            return names[0]
        if process is not None and process.poll() is not None:
            return None
        time.sleep(1)
    return None


def podman_output(arguments):
    try:
        done = subprocess.run([PODMAN, *arguments], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return f"podman did not answer: {exc}"
    return done.stdout + done.stderr


def never_ran(process, label, wait=60, podman=podman_output):
    """What to say when no container with LABEL appeared: whether the start (PROCESS) had ended, what it printed -
    the reason is there, and CI's job said "the service's container never ran" without it for three releases - and
    the containers Podman has. The start is ended for it (its process group, as the test ends it anyway)."""
    state = f"had ended with status {process.returncode}" if process.poll() is not None else \
        "was still running (ended now)"
    listing = podman(["ps", "--all", "--format", "{{.ID}}  {{.Image}}  {{.Status}}  {{.Names}}  {{.Labels}}"])
    stdout = stderr = ""
    for stop in (signal.SIGTERM, signal.SIGKILL):
        if process.poll() is None:
            with contextlib.suppress(OSError):
                os.killpg(process.pid, stop)
        try:
            stdout, stderr = process.communicate(timeout=wait)
            break
        except subprocess.TimeoutExpired:
            continue
    said = (f"no container with the label {label} appeared; the start {state}\nSTDERR:\n{(stderr or '')[-6000:]}\n"
            f"STDOUT:\n{(stdout or '')[-2000:]}\nPODMAN PS --ALL:\n{listing}")
    ci_annotations.report(f"services-{label.rpartition('=')[2]}-never-ran", said)
    return said


def test_a_service_is_reached_by_the_agent_and_stays_behind_the_firewall(tmp_path, own_config):
    pulled = sandbox_ai(own_config, "images", "pull", SERVICE_REF, "--as", "redis", "--json")
    assert pulled.returncode == 0, pulled.stderr
    entry = json_of(pulled, "images pull --json")
    assert "@sha256:" in entry["image"] and entry["reviewed"] is False and "UNCHECKED" in pulled.stderr
    fi = load_fake_internet()
    address = host_address()
    assert not address.startswith("127."), "this host has no address of its own to test with"
    server_log = tmp_path / "server.jsonl"
    server = fi.start(bind="0.0.0.0", http=0, log=str(server_log))
    try:
        with urllib.request.urlopen(f"http://{address}:{server['http']}/control", timeout=10) as answer:
            assert answer.status == 200  # it answers whoever reaches it: this test does
        server_log.unlink()
        work, logs = tmp_path / "work", tmp_path / "logs"
        work.mkdir()
        run_label = f"services-live-{os.getpid()}"
        command = [str(ROOT / "sandbox-ai"), "claude", "--image", IMAGE, "--workspace", str(work), "--no-config",
                   "--no-auth", "--no-tmux", "--no-keep", "--ask", "off", "--log-dir", str(logs), "--name", run_label,
                   "--service", "cache:image=redis,port=6379,user=999:1000,data=/data",
                   "--binary", "/bin/sh", "--", "-c", AGENT]
        process = subprocess.Popen(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   start_new_session=True, env=own_config)
        try:
            container = wait_for_container("sandbox-ai.service=cache", process=process)
            if not container:
                pytest.fail("the service's container never ran: " + never_ran(process, "sandbox-ai.service=cache"))
            inspect = json_of(subprocess.run([PODMAN, "inspect", container], capture_output=True, text=True),
                              f"podman inspect {container}")[0]
            looks = {}
            for name, argv in (
                    ("status", ["cat", "/proc/self/status"]),
                    ("outside", ["wget", "-q", "-T", "10", "-O", "-", f"http://{address}:{server['http']}/service"]),
                    ("write_root", ["sh", "-c", "touch /probe && echo written || echo refused"]),
                    ("write_data", ["sh", "-c", "touch /data/probe && echo written || echo refused"])):
                done = subprocess.run([PODMAN, "exec", container, *argv], capture_output=True, text=True, timeout=60)
                looks[name] = (done.returncode, done.stdout, done.stderr)
            stdout, stderr = process.communicate(timeout=600)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGTERM)
            stdout, stderr = process.communicate(timeout=60)
            pytest.fail(f"the sandbox timed out\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}")
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=60)
    finally:
        server["stop"]()
    report = f"exit {process.returncode}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}\nLOOKS:\n{json.dumps(looks, indent=1)}"
    ci_annotations.report("services-cache", report)
    found = results(stdout)
    assert process.returncode == 0, report
    assert found.get("ping") == "+PONG", report
    assert "redis-server" not in found.get("ps", ""), "the agent sees the service's processes\n" + report
    status = looks["status"][1]
    caps = {line.split(":")[0]: line.split()[1] for line in status.splitlines() if line.startswith("Cap")}
    assert caps.get("CapEff") == "0000000000000000" and caps.get("CapPrm") == "0000000000000000", report
    assert "NoNewPrivs:\t1" in status, report
    uid_line = next(line for line in status.splitlines() if line.startswith("Uid:"))
    assert uid_line.split()[1:3] == ["999", "999"], report
    assert inspect["HostConfig"]["ReadonlyRootfs"] is True, report
    assert looks["write_root"][1].strip() == "refused" and looks["write_data"][1].strip() == "written", report
    assert looks["outside"][0] != 0, "the service reached a destination outside the allow-list\n" + report
    assert not (server_log.exists() and server_log.read_text().strip()), "a request reached the server"
    logged = "\n".join(p.read_text(errors="replace") for p in logs.rglob("connections-*.jsonl"))
    assert f"{address}:{server['http']}" in logged, "the service's connection is not in the proxy's log\n" + logged[-3000:]
    assert any(p.name.startswith("service-cache-") for p in logs.iterdir()), "the service's output was not kept"
    left = subprocess.run([PODMAN, "ps", "--all", "--filter", "label=sandbox-ai.service=cache", "--format",
                           "{{.Names}}"], capture_output=True, text=True).stdout.split()
    assert container not in left, "the service's container outlived the run"


@pytest.mark.skipif(bool(os.environ.get("SANDBOX_AI_SKIP_BASE_BUILD")), reason="SANDBOX_AI_SKIP_BASE_BUILD")
def test_a_variant_on_a_base_image_of_yours(tmp_path, own_config):
    pulled = sandbox_ai(own_config, "images", "pull", BASE_REF, "--as", "pybase-image")
    assert pulled.returncode == 0, pulled.stderr
    made = sandbox_ai(own_config, "images", "new", "pybase", "--from", "claude", "--base", "pybase-image")
    assert made.returncode == 0 and "UNCHECKED" in made.stdout, made.stdout + made.stderr
    built = sandbox_ai(own_config, "build", "pybase", timeout=3600)
    assert built.returncode == 0, built.stdout[-4000:] + built.stderr[-4000:]
    work = tmp_path / "work"
    work.mkdir()
    script = ("echo RESULT python $(python3.12 --version 2>&1); echo RESULT claude $(claude --version 2>&1 | head -1); "
              "if curl -s -m 10 -o /dev/null https://example.org; then echo RESULT outside reached; "
              "else echo RESULT outside refused; fi")
    done = subprocess.run([str(ROOT / "sandbox-ai"), "claude", "--image-variant", "pybase", "--workspace", str(work),
                           "--no-config", "--no-auth", "--no-tmux", "--no-keep", "--ask", "off", "--binary", "/bin/sh",
                           "--", "-c",
                           script], capture_output=True, text=True, timeout=600, env=own_config)
    found = results(done.stdout)
    report = f"exit {done.returncode}\nSTDOUT:\n{done.stdout}\nSTDERR:\n{done.stderr}"
    assert done.returncode == 0, report
    assert found.get("python", "").startswith("Python 3.12"), report
    assert found.get("claude") and "not found" not in found["claude"], report
    assert found.get("outside") == "refused", report
    assert "UNCHECKED" in done.stderr, report
    removed = sandbox_ai(own_config, "images", "remove", "pybase")
    assert removed.returncode == 0, removed.stderr


# --- the showcase preset showcase-full-stack: its two services, and its development image --------------------------

POSTGRES_REF = os.environ.get("SANDBOX_AI_POSTGRES_REF", "docker.io/library/postgres:17.6-bookworm")


def showcase_services(images):
    """The --service values of the preset showcase-full-stack, with IMAGES ({value: image name}) filled in."""
    preset = json.loads((ROOT / "sandbox/presets/showcase-full-stack.json").read_text())
    options = preset["options"]
    found = []
    for index, option in enumerate(options):
        if option == "--service":
            value = options[index + 1]
            for key, name in images.items():
                value = value.replace("{" + key + "}", name)
            found += ["--service", value]
    assert len(found) == 4 and "{" not in "".join(found)
    return found


# The agent beside the two services: PostgreSQL answers its protocol at localhost:5432 (an SSLRequest gets "N" or
# "S"); nginx serves its own page at localhost:8080 and passes /app/ to a server of the agent's at 127.0.0.1:8000.
SHOWCASE_AGENT = r"""
mkdir -p /tmp/site && echo showcase-backend-answers > /tmp/site/hello.txt
cd /tmp/site && python3 -m http.server 8000 --bind 127.0.0.1 >/dev/null 2>&1 &
python3 -I - <<'EOF'
import socket, struct, time, urllib.request
with socket.create_connection(("127.0.0.1", 5432), timeout=10) as connection:
    connection.sendall(struct.pack("!ii", 8, 80877103))
    print("RESULT postgres", connection.recv(1).decode())
time.sleep(2)
direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # localhost: never through a proxy variable
for name, url in (("page", "http://localhost:8080/"), ("app", "http://localhost:8080/app/hello.txt")):
    try:
        with direct.open(url, timeout=10) as answer:
            print("RESULT", name, answer.status, answer.read().decode().replace("\n", " ")[:300])
    except Exception as exc:
        print("RESULT", name, "failed", exc)
EOF
sleep 20
"""


def test_the_full_stack_showcases_services(tmp_path, own_config):
    """showcase-full-stack's services for real: PostgreSQL 17.6 pulled and pinned, sandbox-ai's own nginx Containerfile
    built with images build-image --builtin showcase-web (its FROM pinned by digest, no network for its RUN steps), both
    started with the preset's own --service values beside the agent: the agent reaches both, nginx runs as 101 with no
    capabilities, and passes /app/ to the agent's server."""
    pulled = sandbox_ai(own_config, "images", "pull", POSTGRES_REF, "--as", "postgres")
    assert pulled.returncode == 0, pulled.stderr
    built = sandbox_ai(own_config, "images", "build-image", "web", "--builtin", "showcase-web", "--json")
    assert built.returncode == 0, built.stdout[-3000:] + built.stderr[-3000:]
    entry = json_of(built, "images build-image --json")
    assert entry["builtin"] == "showcase-web" and "@sha256:" in entry["from"][0]["pinned"]
    assert entry["build_network"] is False and entry["reviewed"] is False
    work = tmp_path / "work"
    work.mkdir()
    command = [str(ROOT / "sandbox-ai"), "claude", "--image", IMAGE, "--workspace", str(work), "--no-config",
               "--no-auth", "--no-tmux", "--no-keep", "--ask", "off",
               *showcase_services({"postgres": "postgres", "web": "web"}),
               "--binary", "/bin/sh", "--", "-c", SHOWCASE_AGENT]
    process = subprocess.Popen(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               start_new_session=True, env=own_config)
    status = ""
    try:
        container = wait_for_container("sandbox-ai.service=web", process=process)
        if container:
            status = subprocess.run([PODMAN, "exec", container, "cat", "/proc/1/status"], capture_output=True,
                                    text=True, timeout=60).stdout
        stdout, stderr = process.communicate(timeout=900)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGTERM)
        stdout, stderr = process.communicate(timeout=60)
        pytest.fail(f"the sandbox timed out\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}")
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=60)
    report = f"exit {process.returncode}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}\nSTATUS:\n{status}"
    ci_annotations.report("services-showcase", report)
    found = results(stdout)
    assert process.returncode == 0, report
    assert found.get("postgres") in ("N", "S"), report
    assert found.get("page", "").startswith("200 ") and "sandbox-ai showcase" in found["page"], report
    assert found.get("app", "").strip() == "200 showcase-backend-answers", report
    assert container, "the web server's container never ran\n" + report
    caps = {line.split(":")[0]: line.split()[1] for line in status.splitlines() if line.startswith("Cap")}
    assert caps.get("CapEff") == "0000000000000000", report
    uid_line = next(line for line in status.splitlines() if line.startswith("Uid:"))
    assert uid_line.split()[1:3] == ["101", "101"], report


DJANGO_AGENT = r"""
echo "RESULT psql $(psql postgresql://dev:dev@localhost:5432/shop -tAc 'select 6*7' 2>&1 | tail -1)"
/opt/django/venv/bin/python -I - <<'EOF'
import django, psycopg
with psycopg.connect("postgresql://dev:dev@localhost:5432/shop") as connection:
    print("RESULT django", django.get_version(), psycopg.__version__, connection.execute("select 1").fetchone()[0])
EOF
echo "RESULT admin $(django-admin --version 2>&1)"
echo "RESULT tsc $(tsc --version 2>&1)"
"""


@pytest.mark.skipif(bool(os.environ.get("SANDBOX_AI_SKIP_DJANGO_BUILD")), reason="SANDBOX_AI_SKIP_DJANGO_BUILD")
def test_the_django_recipe_builds_and_reaches_the_showcases_database(tmp_path, own_config):
    """The image recipe django built for real (sandbox-ai images recipe django --from claude; sandbox-ai build django):
    the hashes of requirements.txt and package-lock.json hold against PyPI and npm, and the variant's Django, psycopg
    (on Debian's libpq), psql and tsc work, against the showcase's PostgreSQL service."""
    made = sandbox_ai(own_config, "images", "recipe", "django", "--from", "claude")
    assert made.returncode == 0, made.stdout + made.stderr
    built = sandbox_ai(own_config, "build", "django", timeout=3600)
    assert built.returncode == 0, built.stdout[-4000:] + built.stderr[-4000:]
    pulled = sandbox_ai(own_config, "images", "pull", POSTGRES_REF, "--as", "postgres")
    assert pulled.returncode == 0, pulled.stderr
    work = tmp_path / "work"
    work.mkdir()
    done = subprocess.run([str(ROOT / "sandbox-ai"), "claude", "--image-variant", "django", "--workspace", str(work),
                           "--no-config", "--no-auth", "--no-tmux", "--no-keep", "--ask", "off",
                           *showcase_services({"postgres": "postgres", "web": "web"})[:2],
                           "--binary", "/bin/sh", "--", "-c", DJANGO_AGENT],
                          capture_output=True, text=True, timeout=900, env=own_config)
    found = results(done.stdout)
    report = f"exit {done.returncode}\nSTDOUT:\n{done.stdout}\nSTDERR:\n{done.stderr}"
    assert done.returncode == 0, report
    assert found.get("psql") == "42", report
    assert found.get("django", "").startswith("5.2.18 3.3.6 1"), report
    assert found.get("admin") == "5.2.18" and found.get("tsc") == "Version 6.0.3", report
    removed = sandbox_ai(own_config, "images", "remove", "django")
    assert removed.returncode == 0, removed.stderr


ANDROID_DEV_AGENT = r"""
echo "RESULT java $(java -version 2>&1 | head -n 1)"
echo "RESULT sdk $(sdkmanager --list_installed 2>/dev/null | awk -F'|' 'NR > 2 && NF > 2 {gsub(/ /, "", $1); print $1}' | sort | tr '\n' ' ')"
echo "RESULT gradle $(gradle --version 2>/dev/null | awk '/^Gradle /{print $2}')"
echo "RESULT kotlinc $(kotlinc -version 2>&1 | grep -o 'kotlinc-jvm [0-9.]*')"
echo "RESULT cmake $(cmake --version | head -n 1)"
echo "RESULT emulator $(emulator -version 2>/dev/null | head -n 1)"
echo "RESULT apktool $(apktool --version 2>&1)"
echo "RESULT tools $(command -v adb avdmanager ndk-build android-emulator jadx | tr '\n' ' ')"
"""


@pytest.mark.skipif(not os.environ.get("SANDBOX_AI_ANDROID_DEV_BUILD"),
                    reason="the android-dev build fetches about 4.1 GB: SANDBOX_AI_ANDROID_DEV_BUILD=1")
def test_the_android_dev_recipe_builds_and_has_its_tools(tmp_path, own_config):
    """The image recipe android-dev built for real (opt in: SANDBOX_AI_ANDROID_DEV_BUILD=1, about 4.1 GB): every pin
    of sandbox/recipes/android-dev/sdk.lock holds against Google's and GitHub's files (sizes, Google's SHA-1, the
    SHA-256 the lock has), sdkmanager sees every SDK package, and the variant's JDK, Gradle, Kotlin, CMake, the
    emulator and android's tools run. The SHA-256 the lock has not confirmed yet are printed for it."""
    made = sandbox_ai(own_config, "images", "recipe", "android-dev", "--from", "claude")
    assert made.returncode == 0, made.stdout + made.stderr
    built = sandbox_ai(own_config, "build", "android-dev", timeout=7200)
    output = built.stdout + built.stderr
    assert built.returncode == 0, output[-6000:]
    assert "you accepted the Android Software Development Kit License Agreement" in output
    unconfirmed = [line for line in output.splitlines() if "unconfirmed SHA-256" in line]
    print("\n".join(unconfirmed))  # (for sdk.lock: the first build confirms Google's archives)
    work = tmp_path / "work"
    work.mkdir()
    done = subprocess.run([str(ROOT / "sandbox-ai"), "claude", "--image-variant", "android-dev", "--workspace",
                           str(work), "--no-config", "--no-auth", "--no-tmux", "--no-keep", "--ask", "off",
                           "--binary", "/bin/sh", "--", "-c", ANDROID_DEV_AGENT],
                          capture_output=True, text=True, timeout=900, env=own_config)
    found = results(done.stdout)
    report = f"exit {done.returncode}\nSTDOUT:\n{done.stdout}\nSTDERR:\n{done.stderr}"
    assert done.returncode == 0, report
    assert 'version "17.' in found.get("java", ""), report
    for package in ("platforms;android-37.0", "platforms;android-36", "platforms;android-35", "build-tools;37.0.0",
                    "ndk;30.0.16248370", "cmake;4.1.2", "emulator", "system-images;android-37.0;google_apis;x86_64"):
        assert package in found.get("sdk", "").split(), (package, report)
    assert found.get("gradle") == "9.8.2" and found.get("kotlinc") == "kotlinc-jvm 2.4.21", report
    assert "4.1.2" in found.get("cmake", "") and "37.2.13" in found.get("emulator", ""), report
    assert found.get("apktool") == "3.0.3", report
    assert len(found.get("tools", "").split()) == 5, report
    removed = sandbox_ai(own_config, "images", "remove", "android-dev")
    assert removed.returncode == 0, removed.stderr


# --- a ready service: --service postgres with one word (service_ready.py) -----------------------------------------

READY_AGENT = r"""
echo "RESULT url $DATABASE_URL"
echo "RESULT pgport $PGPORT"
echo "RESULT envfile $(grep -c '^DATABASE_URL=' /sandbox/session/services.env)"
(exec 3<>/dev/tcp/127.0.0.1/5432 && echo "RESULT tcp open") 2>/dev/null || echo "RESULT tcp closed"
printf '%s' "$DATABASE_URL" > /work/url.txt
sleep 30
"""


def test_a_ready_postgres_with_one_word(tmp_path, own_config):
    """--service postgres: sandbox-ai's own Containerfile built (its FROM pinned by digest), the service started with its
    defaults (user 999, read-only root, no capabilities), the agent given DATABASE_URL, PG* and services.env; the
    password made for the run is accepted by the server, a wrong one refused."""
    built = sandbox_ai(own_config, "images", "build-image", "postgres", "--builtin", "postgres", "--json")
    assert built.returncode == 0, built.stdout[-3000:] + built.stderr[-3000:]
    assert "@sha256:" in json_of(built, "images build-image --json")["from"][0]["pinned"]
    work = tmp_path / "work"
    work.mkdir()
    command = [str(ROOT / "sandbox-ai"), "claude", "--image", IMAGE, "--workspace", str(work), "--no-config",
               "--no-auth", "--no-tmux", "--no-keep", "--ask", "off", "--service", "postgres",
               "--binary", "/bin/bash", "--", "-c", READY_AGENT]
    process = subprocess.Popen(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               start_new_session=True, env=own_config)
    answers, status = {}, ""
    try:
        container = wait_for_container("sandbox-ai.service=postgres", process=process)
        deadline = time.monotonic() + 120
        while container and time.monotonic() < deadline and not (work / "url.txt").is_file():
            time.sleep(1)
        if container and (work / "url.txt").is_file():
            url = (work / "url.txt").read_text()
            for name, target in (("right", url), ("wrong", url.replace(url.split(":")[2].split("@")[0], "wrong"))):
                done = subprocess.run([PODMAN, "exec", container, "psql", target, "-tAc", "select 6*7"],
                                      capture_output=True, text=True, timeout=60)
                answers[name] = (done.returncode, done.stdout.strip(), done.stderr.strip()[-300:])
            status = subprocess.run([PODMAN, "exec", container, "cat", "/proc/1/status"], capture_output=True,
                                    text=True, timeout=60).stdout
        stdout, stderr = process.communicate(timeout=900)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGTERM)
        stdout, stderr = process.communicate(timeout=60)
        pytest.fail(f"the sandbox timed out\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}")
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=60)
        sandbox_ai(own_config, "images", "remove", "postgres", timeout=300)
    report = f"exit {process.returncode}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}\nPSQL: {answers}\nSTATUS:\n{status}"
    ci_annotations.report("services-ready-postgres", report)
    found = results(stdout)
    assert process.returncode == 0, report
    assert found.get("url", "").startswith("postgresql://dev:") and found["url"].endswith("@localhost:5432/dev"), report
    assert found.get("pgport") == "5432" and found.get("envfile") == "1" and found.get("tcp") == "open", report
    assert "service postgres (postgres): for the agent DATABASE_URL" in stderr, report
    assert answers.get("right", (1,))[:2] == (0, "42"), report
    assert answers.get("wrong", (0,))[0] != 0 and "password authentication failed" in answers["wrong"][2], report
    caps = {line.split(":")[0]: line.split()[1] for line in status.splitlines() if line.startswith("Cap")}
    assert caps.get("CapEff") == "0000000000000000", report
    assert next(line for line in status.splitlines() if line.startswith("Uid:")).split()[1] == "999", report
