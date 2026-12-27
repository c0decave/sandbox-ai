"""A memory server keeps what it is told under the project of the session that uses it (the user's test run of
2026-12-21: engram saved everything under its default project "brain", whatever project the agent worked on).

Engram (mcp:engram) takes its project from ENGRAM_PROJECT; without it everything is "brain". A start names the server
with its project's name - the start's --project-name, else its first workspace's folder name, in the form Engram takes
(lower-case letters, digits, '.', '_', '-'; no doubled - or _; at most 63) - in an instance of that project's own, so that
two projects never share one. What the human gave wins: the definition's own value or secret (mcp add/set --env), the
start's --mcp-env, a value in the environment the server's definition passes on.

Held at the real entries (mcp.start_definition, mcp.instance_of, the launcher's instance of a start's server, the
bridge's command of mcp.ensure_running) with no Podman."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("agent_sandbox_session_project_test", "agent_sandbox.py")
m = load("sandbox_mcp_session_project_test", "mcp.py")
IMAGE = "ghcr.io/example/engram@sha256:" + "a" * 64
ENGRAM = {"image": IMAGE, "network": "none", "source": "mcp:engram", "env": [], "env_optional": ["ENGRAM_PROJECT"],
          "mounts": [{"target": "/data", "host": "/tmp/brain-not-used", "mode": "rw"}]}
OTHER = {"image": "ghcr.io/example/memory@sha256:" + "b" * 64, "network": "none", "source": "mcp:memory", "env": []}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for key in ("XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR"):
        monkeypatch.setenv(key, str(tmp_path / key.lower()))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.delenv("ENGRAM_PROJECT", raising=False)


def write_servers(servers):
    m.config_file().parent.mkdir(parents=True, exist_ok=True)
    m.config_file().write_text(json.dumps(servers))


def start(workspace, *options):
    workspace.mkdir(parents=True, exist_ok=True)
    a = s.parse_args(["claude", "--backend", "podman", "--workspace", str(workspace), *options])
    a.run_id = "claude-abcd1234"
    return a


def project_of(definition):
    return (definition.get("env_values") or {}).get("ENGRAM_PROJECT")


@pytest.mark.parametrize("folder, project", [("sandbox-ai", "sandbox-ai"), ("My Project_X", "my-project_x"),
                                             ("Fall__2026..Q4", "fall-2026.q4"), ("--x--", "x"),
                                             ("ä" * 3, "brain"), ("a" * 80, "a" * 63)])
def test_the_memory_server_of_a_start_is_named_with_the_start_s_project(tmp_path, folder, project):
    write_servers({"engram": ENGRAM})
    a = start(tmp_path / folder, "--mcp", "engram")
    instance, definition, _digest = m.start_definition("engram", a)
    assert project_of(definition) == project
    assert m.re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,62}", project) and "--" not in project and "__" not in project
    assert instance.startswith("engram.") and instance != "engram", "an instance of that project's own"


def test_two_projects_never_share_one_memory_server_and_one_project_keeps_its_own(tmp_path):
    write_servers({"engram": ENGRAM})
    one = m.start_definition("engram", start(tmp_path / "alpha", "--mcp", "engram"))[0]
    two = m.start_definition("engram", start(tmp_path / "beta", "--mcp", "engram"))[0]
    again = m.start_definition("engram", start(tmp_path / "other" / "alpha", "--mcp", "engram"))[0]
    assert one != two and one == again


def test_the_start_s_project_name_wins_over_its_folder(tmp_path):
    write_servers({"engram": ENGRAM})
    a = start(tmp_path / "w", "--mcp", "engram", "--project-name", "Case-17")
    assert project_of(m.start_definition("engram", a)[1]) == "case-17"


@pytest.mark.parametrize("given, environment, project", [
    ({"env_values": {"ENGRAM_PROJECT": "mine"}, "env_optional": []}, {}, "mine"),
    ({}, {"ENGRAM_PROJECT": "from-env"}, None),
])
def test_what_the_human_gave_wins(tmp_path, monkeypatch, given, environment, project):
    write_servers({"engram": {**ENGRAM, **given}})
    for key, value in environment.items():
        monkeypatch.setenv(key, value)
    definition = m.start_definition("engram", start(tmp_path / "proj", "--mcp", "engram"))[1]
    assert project_of(definition) == project


def test_the_start_s_own_variable_wins(tmp_path):
    write_servers({"engram": ENGRAM})
    a = start(tmp_path / "proj", "--mcp", "engram", "--mcp-env", "engram:ENGRAM_PROJECT=chosen")
    assert project_of(m.start_definition("engram", a)[1]) == "chosen"


def test_another_server_is_left_as_it_is(tmp_path):
    write_servers({"memory": OTHER})
    instance, definition, _digest = m.start_definition("memory", start(tmp_path / "proj", "--mcp", "memory"))
    assert instance == "memory" and "env_values" not in definition


def test_the_agent_reaches_the_instance_that_is_started(tmp_path, monkeypatch):
    """The instance the start's check names for the agent's MCP configuration (start_problems: a.mcp_instances) is the
    one the start starts: the project's own."""
    write_servers({"engram": ENGRAM})
    monkeypatch.setattr(m, "check_image_policy", lambda name, definition: None)
    a = start(tmp_path / "proj", "--mcp", "engram")
    started = m.start_definition("engram", a)[0]
    assert m.instance_of(a, "engram") == started
    _problems, instances, _notes = m.start_problems(a, ["engram"], present=lambda image: True)
    assert instances.get("engram") == started


# --- end to end: ./sandbox-ai, a start with Engram, a connection through the real bridge ---------------------------

E2E_DIGEST = "sha256:" + "e" * 64
E2E_IMAGE = f"ghcr.io/c0decave/sandbox-ai-mcp-engram@{E2E_DIGEST}"
E2E_ENTRY = {"id": "mcp:engram", "name": "engram", "title": "engram", "kind": "oci",
             "image": "ghcr.io/c0decave/sandbox-ai-mcp-engram", "digest": E2E_DIGEST, "network": "none",
             "env": [{"name": "ENGRAM_PROJECT", "description": "the project", "secret": False, "required": False}],
             "mounts": [{"target": "/data", "required": True, "description": "the memory's folder"}]}
# Podman: the server's container answers the handshake and says the project it was given (mem_current_project, as
# Engram's does); everything else goes to tests/live_fakes.py's Podman.
STAND_IN = r'''#!PYTHON
import json, os, sys
args = sys.argv[1:]
with open(os.environ["STAND_IN_LOG"], "a") as log:
    log.write(json.dumps({"args": args, "project": os.environ.get("ENGRAM_PROJECT")}) + "\n")
if args[:1] == ["run"] and "IMAGE" in args and "--pod" not in args:
    project = os.environ.get("ENGRAM_PROJECT") if "--env=ENGRAM_PROJECT" in args else None
    for line in sys.stdin:
        message = json.loads(line)
        if message.get("method") == "initialize":
            result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "engram"}}
        elif "id" in message:
            result = {"content": [{"type": "text", "text": json.dumps({"project": project or "brain"})}]}
        else:
            continue
        print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}), flush=True)
    sys.exit(0)
os.execv(os.environ["STAND_IN_REAL"], [os.environ["STAND_IN_REAL"], *args])
'''


def test_e2e_engram_of_a_start_keeps_its_memories_under_the_start_s_project(tmp_path):
    import subprocess
    import sys
    import time
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from live_fakes import Host
    host = Host(tmp_path / "h")
    real = host.bin / "podman-real"
    (host.bin / "podman").rename(real)
    (host.bin / "podman").write_text(STAND_IN.replace("PYTHON", sys.executable, 1).replace("IMAGE", E2E_IMAGE))
    (host.bin / "podman").chmod(0o755)
    host.env.update(STAND_IN_LOG=str(host.directory / "stand-in.log"), STAND_IN_REAL=str(real), FAKE_PODMAN_RUN="0:1")
    host.add_image(E2E_IMAGE)
    host.add_image("localhost/codex-sandbox:latest", labels={"sandbox-ai.role": "agent"})
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": [E2E_ENTRY]}))
    brain = tmp_path / "brain"
    brain.mkdir()
    added = host.run("mcp", "add", "engram", "--catalog", str(catalog), "--no-pull", "--unsigned",
                     "--mount", f"/data={brain}:rw", timeout=120)
    assert added.returncode == 0, added.stderr
    project = host.workspace.parent / "Shop Backend"
    project.mkdir()
    root = host.home / ".local/state/sandbox-ai/mcp"
    process = host.popen("codex", "--backend", "podman", "--workspace", str(project), "--mcp", "engram", "--no-auth",
                         "--", "true", env={"FAKE_PODMAN_RUN": "0:40"})
    try:
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline and process.poll() is None and not any(root.glob("engram*/sock/server.sock")):
            time.sleep(0.2)
        instances = [p.name for p in root.iterdir() if p.name.startswith("engram")] if root.is_dir() else []
        assert len(instances) == 1 and process.poll() is None, (instances, process.poll())
        sock = root / instances[0] / "sock" / "server.sock"
        done = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox/runtime.py"), "--internal-mcp-bridge",
                               str(sock)], input="".join(json.dumps(r) + "\n" for r in [
                                   {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                    "params": {"protocolVersion": "2025-06-18"}},
                                   {"jsonrpc": "2.0", "method": "notifications/initialized"},
                                   {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                    "params": {"name": "mem_current_project", "arguments": {}}}]),
                              capture_output=True, text=True, timeout=60, env=host.env)
    finally:
        process.terminate()
        process.communicate(timeout=300)
        for directory in root.iterdir() if root.is_dir() else ():
            host.run("mcp", "stop", directory.name, timeout=60)
    answers = {a.get("id"): a for a in map(json.loads, filter(str.strip, done.stdout.splitlines()))}
    assert json.loads(answers[2]["result"]["content"][0]["text"]) == {"project": "shop-backend"}, done.stdout[-2000:]
    assert instances[0].startswith("engram."), "an instance of the project's own"
    runs = [json.loads(line) for line in (host.directory / "stand-in.log").read_text().splitlines()]
    server = [run for run in runs if run["args"][:1] == ["run"] and E2E_IMAGE in run["args"]]
    assert server and all(run["project"] == "shop-backend" and "--env=ENGRAM_PROJECT" in run["args"] for run in server)
    assert not any("shop-backend" in word for run in server for word in run["args"]), "the value never on a command line"
