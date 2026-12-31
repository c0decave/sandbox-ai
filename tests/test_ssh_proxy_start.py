"""The SSH proxy and the launcher (agent_sandbox.py, services.py, approvals.py): a key of mode proxy is no MCP server and no key
container but a member of the pod's containers; its questions are worded; the dry run says what it does."""
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
SPEC = importlib.util.spec_from_file_location("agent_sandbox_ssh_proxy_start_test", ROOT / "sandbox" / "agent_sandbox.py")
S = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(S)
KNOWN = "host.example.org ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGmJbVW6EIDXL4Rm5vYhOgaLtYrAcZtBBQiXrbUu5WxK"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("SANDBOX_AI_MCP_NO_IMAGE_CHECK", "1")
    keys = S.load_ssh_keys_module()
    keys.save([keys.checked_record({"name": "web", "secret": "WEB_KEY", "targets": ["host.example.org"],
                                    "known_hosts": [KNOWN]}),
               keys.checked_record({"name": "old", "secret": "OLD_KEY", "targets": ["192.0.2.9"], "mode": "mcp"})])


def start(tmp_path, *options):
    a = S.parse_args(["claude", *options])
    a.workspaces, a.project_document = [str(tmp_path)], None
    return a


def test_a_key_of_mode_proxy_is_no_mcp_server_and_a_member_of_the_pod(tmp_path):
    a = start(tmp_path, "--ssh-key", "web")
    S.add_helpers(a)
    assert a.mcp == [] and a.ssh_key_servers == {} and a.ssh_proxy_key_names == ["web"] and a.ssh_agent_names == []
    members = S.check_ssh_proxy(a)
    assert [m["name"] for m in members] == ["sp-web"] and a.ssh_proxy_members == members
    assert S.load_services_module().members(a) == members
    config = S.load_services_module().supervisor_config(a)
    assert config == [{"name": "sp-web", "ready": 22101, "timeout": 60}]


def test_the_mcp_key_still_is_an_mcp_server_beside_a_proxy_key(tmp_path):
    a = start(tmp_path, "--ssh-key", "web", "--ssh-key", "old")
    a.ssh_image = ("localhost/sandbox-ai-ssh@sha256:" + "d" * 64, True, False)
    S.add_helpers(a)
    assert a.mcp == ["ssh-old"] and a.ssh_proxy_key_names == ["web"]
    assert [m["key"] for m in S.check_ssh_proxy(a)] == ["web"]


def test_without_a_key_of_mode_proxy_nothing_changes(tmp_path):
    a = start(tmp_path)
    assert S.check_ssh_proxy(a) == [] and a.ssh_proxy_members == []
    a = start(tmp_path, "--ssh-key", "old")
    assert S.check_ssh_proxy(a) == []


def test_the_targets_of_a_proxy_key_open_on_their_ports_with_the_keys_name_as_the_source(tmp_path):
    keys = S.load_ssh_keys_module()
    keys.save([keys.checked_record({"name": "ip", "secret": "IP_KEY", "targets": ["192.0.2.9:2200"]})])
    a = start(tmp_path, "--ssh-key", "ip")
    assert "192.0.2.9:2200" in a.allow_tcp and a.implied_allows["tcp:192.0.2.9:2200"] == "ssh key ip"


def test_bubblewrap_cannot_run_a_proxy_and_the_start_says_so(tmp_path):
    a = start(tmp_path, "--ssh-key", "web", "--backend", "bwrap")
    # (refused where the keys are read, with the ways on - Podman, or the start without the key: dead-end R13)
    with pytest.raises(ValueError, match="Bubblewrap has no pod") as refused:
        S.add_helpers(a)
    assert {item["id"] for item in refused.value.fixes} == {"option:backend-podman", "option:without---ssh-key"}


def test_services_dispatch_the_proxys_create_line_to_the_proxy_module(tmp_path):
    a = start(tmp_path, "--ssh-key", "web")
    S.add_helpers(a)
    S.check_ssh_proxy(a)
    services = S.load_services_module()
    assert services.ssh_proxy_module().__name__ == "ssh_proxy_for_services"
    assert services.ssh_proxy_module() is services.ssh_proxy_module()


def test_the_run_record_has_the_proxy_only_when_there_is_one(tmp_path):
    a = start(tmp_path, "--ssh-key", "web")
    assert S.load_ssh_proxy_module().record(a, "agent-x") is None   # (no folders made: nothing to record)


# --- approvals: the two questions of the proxy ---

def approvals():
    spec = importlib.util.spec_from_file_location("approvals_ssh_proxy_test", ROOT / "sandbox" / "approvals.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_legacy_crypto_question_is_worded_with_the_host_and_what_is_allowed():
    question = {"id": "1-2-3", "kind": "ssh-legacy-crypto", "key": "web", "host": "old.example.org", "port": 22,
                "problem": "No matching key exchange algorithm found"}
    module = approvals()
    text = module.what(question)
    assert "old.example.org:22" in text and "legacy cryptography" in text and "never SHA-1 or CBC" in text
    assert "warning" in text and "rest of the run" in text
    words, detail = module.phone_words(question)
    assert "legacy cryptography" in words and "web to old.example.org" == detail


def test_the_pin_question_shows_the_fingerprint():
    question = {"id": "1-2-4", "kind": "ssh-pin-host", "key": "web", "host": "h.example.org", "port": 2222,
                "keytype": "ssh-ed25519", "fingerprint": "SHA256:abcdef"}
    module = approvals()
    text = module.what(question)
    assert "h.example.org:2222" in text and "SHA256:abcdef" in text and "--known-host" in text
    assert "host key" in module.phone_words(question)[0]


# --- the dry run ---

def test_the_dry_run_names_the_proxy_its_files_and_what_is_recorded(tmp_path):
    a = start(tmp_path, "--ssh-key", "web")
    S.add_helpers(a)
    S.check_ssh_proxy(a)
    plan = S.load_ssh_proxy_module().plan(a, S.launcher_namespace())
    assert plan["containers"][0]["listens"] == ["127.0.0.1:22101 -> host.example.org:22"]
    assert "/etc/ssh/ssh_config.d/sandbox-ai.conf" in plan["agent_files"] and "NOT redacted" in plan["recorded"]


# --- the recordings are as unreachable for the agent as the connection log ---

def test_the_recordings_lie_in_the_log_directory_which_the_agents_firejail_hides(tmp_path, monkeypatch):
    """The recordings' folder is a part of the run's log directory (beside connections-*.jsonl): the agent's container has that
    directory at LOG_DIR (a mount of the pod's agent container, as every run has) and Firejail blacklists LOG_DIR for the agent's
    processes - the connection log and the recordings are as hidden as each other."""
    from contextlib import ExitStack
    proxy = S.load_ssh_proxy_module()
    a = start(tmp_path, "--ssh-key", "web")
    S.add_helpers(a)
    S.check_ssh_proxy(a)
    (tmp_path / "control").mkdir()
    a.control_dir, a.run_id, a.log_dir = tmp_path / "control", "run-1", tmp_path / "logs"
    a.log_dir.mkdir()
    (tmp_path / "session").mkdir()
    cleanup = ExitStack()
    state = proxy.prepare_run(a, tmp_path / "session", cleanup, "connections-20261212-101010-run-1.jsonl",
                              secret=lambda name: "-----BEGIN " + "OPENSSH PRIVATE KEY-----\nx\n-----END " + "OPENSSH PRIVATE KEY-----")
    assert state["recordings"].parent == a.log_dir
    monkeypatch.setattr(S.RUNTIME, "LOG_DIR", a.log_dir)
    monkeypatch.setattr(S.subprocess, "run", lambda *args, **kw: SimpleNamespace(stdout="", returncode=0, stderr=""))
    assert f"--blacklist={a.log_dir}" in S.firejail_command({})
    # what the agent can read - the session folder (/sandbox/session, read-only) and the two files - holds no recording and no key
    readable = list((tmp_path / "session").iterdir())
    assert readable and all(state["recordings"] not in p.parents and p != state["recordings"] for p in readable)
    assert all("PRIVATE KEY" not in p.read_text() for p in readable if p.is_file())
    # the control socket's folder is the run's, beside its directory - no mount of the agent's container
    assert state["ctl"].parent == state["folder"] and state["folder"].name.endswith(".ssh")
    assert [target for source, target, mode in a.kit_mounts] == ["/etc/ssh/ssh_config.d/sandbox-ai.conf", "/etc/ssh/ssh_known_hosts"]
    assert all(mode == "ro" for source, target, mode in a.kit_mounts)
    cleanup.close()


def test_nothing_in_the_proxy_redacts_what_it_records():
    """The human's decision (2026-12-12): everything, and no redaction - the recordings have no redaction code of their own and read
    nothing of the setting redact_activity."""
    text = (ROOT / "sandbox" / "ssh_proxy_server.py").read_text()
    assert "redact_activity" not in text and "secret_guard" not in text and "[redacted]" not in text
    assert "mask" not in text.lower().replace("umask", "")
    members = [{"key": "k"}]
    notes = " ".join(S.load_ssh_proxy_module().notes(SimpleNamespace(ssh_proxy_members=members, ssh_proxy_ports={("k", "h:22"): 22101})))
    assert "NOT redacted" in notes and "redact_activity" in notes


# --- the proxy as a member of the pod, started by services.launch ---

def test_launch_starts_the_proxy_like_a_service_with_the_key_in_the_environment_only(tmp_path, monkeypatch):
    """services.launch makes the proxy's container (the create line of ssh_proxy.create_command, the key and the host key in
    the environment of podman create alone), initialises it, proves its user namespace and starts it - and answers the
    supervisor with its name; the supervisor waits for its first port."""
    import subprocess
    from contextlib import ExitStack
    proxy = S.load_ssh_proxy_module()
    services = S.load_services_module()
    a = start(tmp_path, "--ssh-key", "web")
    S.add_helpers(a)
    S.check_ssh_proxy(a)
    (tmp_path / "control").mkdir()
    a.control_dir, a.run_id, a.log_dir = tmp_path / "control", "run-1", tmp_path / "logs"
    a.log_dir.mkdir()
    session = tmp_path / "session"
    session.mkdir()
    cleanup = ExitStack()
    key = "-----BEGIN " + "OPENSSH PRIVATE KEY-----\nTHE-REAL-KEY\n-----END " + "OPENSSH PRIVATE KEY-----"
    (a.control_dir / "run.json").write_text(json.dumps({"run": "run-1", "agent": "claude"}))     # (register_run's, before the folders)
    state = proxy.prepare_run(a, session, cleanup, "connections-20261212-101010-run-1.jsonl", secret=lambda name: key)
    document = json.loads((a.control_dir / "run.json").read_text())      # amended: where `ssh-keys sessions`, the app and the web look
    assert document["agent"] == "claude" and document["ssh_proxy"]["keys"] == [
        {"key": "web", "container": "agent-run-1-service-sp-web"}]
    assert document["ssh_proxy"]["ctl"] == str(state["ctl"]) and document["ssh_proxy"]["recordings"] == str(state["recordings"])
    assert oct((a.control_dir / "run.json").stat().st_mode & 0o777) == "0o600"
    assert [found["run"] for found in proxy.running_runs({"run-1": document})] == ["run-1"]
    a.ssh_proxy_members[0]["record"]["id"] = "a" * 64
    (a.control_dir / S.RUNTIME.SERVICES_GO).touch()
    monkeypatch.setattr(S, "local_engine", lambda _a: True)
    calls = []

    def fake(argv, **kwargs):
        calls.append((argv, kwargs.get("env")))
        args = argv[1:]
        if args[:2] == ["pod", "inspect"]:
            return subprocess.CompletedProcess(argv, 0, "9" * 64 + "\n", "")
        if args[:3] == ["inspect", "--type", "container"]:
            return subprocess.CompletedProcess(argv, 0, "100\n200\n", "")
        return subprocess.CompletedProcess(argv, 0, "id\n", "")
    said = []
    answer = services.launch(a, "agent-run-1", session, lambda: True, S.launcher_namespace(), fake, out=said.append,
                             readlink=lambda path: "user:[1]")
    assert answer == {"ok": True, "services": ["sp-web"]}, answer
    verbs = [argv[1] for argv, _ in calls if argv[1] in ("create", "init", "start")]
    assert verbs == ["create", "init", "start"]
    create, env = next((argv, env) for argv, env in calls if argv[1] == "create")
    assert "--pod" in create and "agent-run-1" in create and "agent-run-1-service-sp-web" in create
    assert ("a" * 64) in create and "/opt/sandbox-ai/ssh_proxy_server.py" in create
    assert env["SANDBOX_AI_SSH_KEY"].strip() == key and "OPENSSH PRIVATE KEY" in env["SANDBOX_AI_SSH_HOSTKEY"]
    assert not any("THE-REAL-KEY" in part for argv, _ in calls for part in argv), "never on a command line"
    assert services.supervisor_config(a) == [{"name": "sp-web", "ready": 22101, "timeout": 60}]
    assert "service sp-web started" in said[0]
    cleanup.close()
