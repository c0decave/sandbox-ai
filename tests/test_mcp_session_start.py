"""The server a start starts is the one its check named (review 0.2.81 e).

A start names each of its MCP servers twice: start_definition (what its checks, its notes, its instance and the digest
of "the same server" are made of) and ensure_running_locked (what is started). The second left out two things the
first has:

  - the session of an egress-all server (with_start_session): the server ran with no session - nothing of what its
    session's agent may reach was open to it, every connection was a question in a queue of its own, and what it ran
    as (its state's digest) was never what the next start's check named, so that every start took the running one
    for another definition and got an instance of its own;
  - the tools its catalog entry asks first, in the name of a linked server's instance (--mcp-service): the start
    reached NAME.X and started NAME.Y.

Held here at the real entry (mcp.ensure_running), with no Podman: the bridge's command is what is looked at."""
import importlib.util
import json
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("agent_sandbox_session_start_test", "agent_sandbox.py")
m = load("sandbox_mcp_session_start_test", "mcp.py")
IMAGE = "ghcr.io/example/server@sha256:" + "a" * 64
WEB = {"image": IMAGE, "network": "full", "pid1": "server"}
LINK = "web:WEB_ADB_SERVER=android-emulator:5039"


class Started(Exception):
    pass


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for key in ("XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR"):
        monkeypatch.setenv(key, str(tmp_path / key.lower()))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()
    monkeypatch.setattr(m, "image_present", lambda image, run=None: True)
    monkeypatch.setattr(m, "runnable_problems", lambda *a, **k: ([], []))
    monkeypatch.setattr(m, "check_image_policy", lambda name, definition: None)
    monkeypatch.setattr(m.egress_module(), "prerequisite_problem", lambda engine: None)


def write_servers(servers):
    m.config_file().parent.mkdir(parents=True, exist_ok=True)
    m.config_file().write_text(json.dumps(servers))


def start(tmp_path, *options, run="claude-abcd1234", key=None):
    a = s.parse_args(["claude", "--backend", "podman", "--workspace", str(tmp_path), *options])
    a.run_id = run
    if key:
        a.start_key = key
    return a


def guard_config(monkeypatch, name, a):
    """The egress configuration the guard of each connection of NAME gets, as mcp.ensure_running starts it for A."""
    commands = []

    def start_logged(cmd, directory, **options):
        commands.append(cmd)
        raise Started
    monkeypatch.setattr(m, "start_logged", start_logged)
    with pytest.raises(Started):
        m.ensure_running(name, a)
    command = commands[-1]
    return m.egress_module().decoded(command[command.index("--internal-egress-guard") + 1])


@pytest.mark.parametrize("key, session", [(None, {"key": "claude-abcd1234", "kind": "run"}),
                                          ("session-one", {"key": "session-one", "kind": "start"})])
def test_the_egress_all_server_a_start_starts_is_its_sessions(tmp_path, monkeypatch, key, session):
    write_servers({"web": WEB})
    a = start(tmp_path, "--mcp", "web", key=key)
    assert m.start_definition("web", a)[1]["session"] == session, "what its check names"
    config = guard_config(monkeypatch, "web", a)
    assert config["kind"] == "session" and config["session"] == session, \
        "what is started: without its session the server reaches nothing of what its session's agent may reach"


def test_a_server_started_on_its_own_has_no_session(tmp_path, monkeypatch):
    write_servers({"web": WEB})
    a = s.parse_args(["claude", "--backend", "podman", "--workspace", str(tmp_path)])  # (sandbox-ai mcp start web)
    config = guard_config(monkeypatch, "web", a)
    assert config["kind"] == "session" and config["session"] == {}, "it asks into its own queue"


def test_another_network_is_no_sessions(tmp_path, monkeypatch):
    write_servers({"web": {**WEB, "network": "internet"}})
    config = guard_config(monkeypatch, "web", start(tmp_path, "--mcp", "web"))
    assert config["kind"] == "internet" and "session" not in config


def test_what_a_start_runs_is_what_its_next_check_takes_for_the_same_server(tmp_path, monkeypatch):
    """The digest kept with the running server is that of what the start's check names: the same start (a restart of
    the launcher, a second start of the session) uses it again - no "runs with another definition", no instance of its
    own beside it."""
    write_servers({"web": WEB})
    a = start(tmp_path, "--mcp", "web", key="session-one")

    class Process:
        pid = os.getpid()

        def poll(self):
            return None
    monkeypatch.setattr(m.subprocess, "Popen", lambda cmd, **kw: Process())
    monkeypatch.setattr(m, "wait_for_socket", lambda *a, **kw: None)
    monkeypatch.setattr(m, "verify_network", lambda *a, **kw: None)
    entry = tmp_path / "proc" / str(os.getpid())
    entry.mkdir()
    (entry / "cmdline").write_bytes(b"python3\0--internal-mcp-serve\0" + os.fsencode(
        str(s.mcp_socket_dir("web") / "server.sock")) + b"\0")
    (entry / "stat").write_text(f"{os.getpid()} (python3) S 1" + " 0" * 17 + " 4242 4096\n")
    assert m.ensure_running("web", a) == "started"
    assert m.status("web") == "running"
    instance, _definition, digest, note = m.start_instance("web", a)
    assert (instance, note) == ("web", None) and m.load_state("web")["definition"] == digest
    other = start(tmp_path, "--mcp", "web", key="session-two")
    assert m.start_instance("web", other)[0] != "web", "another session: another server (its decisions are its own)"


def test_a_linked_server_whose_catalog_entry_asks_first_is_started_under_the_name_the_start_reaches(tmp_path,
                                                                                                     monkeypatch):
    """--mcp-service: the run's own instance, named by the digest of what it runs - with the tools its catalog entry
    asks first (mcp_catalog_tools.json "asks") in the start's reckoning and not in the starter's, the start mounted
    the socket folder of NAME.X while NAME.Y was started."""
    write_servers({"web": {**WEB, "source": "mcp:example"}})
    monkeypatch.setattr(m.launcher().load_mcp_budget_module(), "catalog_asks",
                        lambda: {"mcp:example": {"install_app": "installs an app on the device"}})
    a = start(tmp_path, "--mcp", "web", "--mcp-service", LINK)
    instance = m.start_definition("web", a)[0]
    assert instance != "web" and m.launcher().mcp_gateway(a, "web", None, definition=m.start_definition("web", a)[1])
    started = []

    def start_logged(cmd, directory, **options):
        started.append(Path(directory).name)
        raise Started
    monkeypatch.setattr(m, "start_logged", start_logged)
    monkeypatch.setattr(m, "link_problems", lambda *a, **k: [])
    with pytest.raises(Started):
        m.ensure_running("web", a)
    assert started == [instance]
