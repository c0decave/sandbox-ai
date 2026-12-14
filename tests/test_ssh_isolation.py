"""The container of an SSH key, as sandbox-ai would run it: the exact podman run line and the egress the guard loads, and the
ssh command inside - held here without Podman, a kernel or a network (the live proof of the isolation is a real container:
not run here). The key's own isolation is the same every image server has (mcp.RUN_FLAGS), plus: nothing but the key's targets
reachable, the key only as a variable's name on the command line, the workspace the one folder."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


keys = load("ssh_keys_for_isolation_tests", "ssh_keys.py")
m = load("mcp_for_isolation_tests", "mcp.py")
ssh = keys.server_module()
IMAGE = "localhost/sandbox-ai-ssh@sha256:" + "c" * 64


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("SANDBOX_AI_MCP_NO_IMAGE_CHECK", "1")


def plan_of(tmp_path, **more):
    key = keys.checked_record({"name": "web", "secret": "WEB_KEY", "targets": ["deploy@www.example.org", "192.0.2.10:2222"],
                               "mode": "mcp", **more})
    workspace = tmp_path / "work"
    workspace.mkdir(exist_ok=True)
    definition = keys.definition(key, IMAGE)
    _, bound = m.instance_for("ssh-web", definition, {}, {"/work": {"host": str(workspace), "mode": None}})
    return m.server_network("ssh-web", bound), workspace


def test_the_podman_line_of_the_keys_container_holds_every_isolation_flag(tmp_path):
    plan, workspace = plan_of(tmp_path)
    command = m.image_command(plan)
    assert command[:2] == ["podman", "run"] and command[-1] == IMAGE
    for flag in ("--rm", "-i", "--pull=never", "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                 "--log-driver=none"):
        assert flag in command, flag
    tmpfs = [flag for flag in command if flag.startswith("--tmpfs=/tmp:")]
    assert tmpfs == ["--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=32m,notmpcopyup"]  # (the key's file lives there, in memory)
    assert "--init" not in command, "the server is PID 1 itself: no init binary of the host is needed"
    skipped = m.unenforced_limits()[0]  # (a limit this host's rootless Podman cannot set is left out of the line, said at the start)
    assert ("--pids-limit=64" in command) == ("pids" not in skipped) and ("--memory=278m" in command) == ("memory" not in skipped)
    network = [flag for flag in command if flag.startswith("--network=")]
    assert network and network != ["--network=none"] and not any(flag in command for flag in ("--privileged", "--net=host",
                                                                                              "--network=host"))
    # the workspace is the one folder, writable (a download lands there), and the pinned names of the targets (/etc/hosts,
    # read-only: no DNS of its own); nothing else of the host
    volumes = [flag for flag in command if flag.startswith("--volume=")]
    assert volumes[0] == f"--volume={workspace}:/work:rw,bind" and len(volumes) == 2 and volumes[1].endswith(":/etc/hosts:ro")
    # the key and the policy go in as variables whose NAMES are on the line (the values: the bridge's environment)
    assert "--env=SANDBOX_AI_SSH_CONFIG" not in command  # (only after run_definition: the variables it was given)
    assert not any("PRIVATE" in word or "WEB_KEY" in word for word in command)


def test_the_variables_of_the_start_carry_the_key_by_name_never_on_the_command_line(tmp_path):
    plan, _ = plan_of(tmp_path)
    definition = plan["definition"]
    variables, problems = m.run_variables("ssh-web", definition, environ={}, secret=lambda name: f"<{name}'s value>")
    assert problems == [] and variables["SANDBOX_AI_SSH_KEY"] == "<WEB_KEY's value>"
    assert json.loads(variables["SANDBOX_AI_SSH_CONFIG"])["targets"] == ["deploy@www.example.org", "192.0.2.10:2222"]
    variables.update(keys.start_variables(definition, None, None))
    run = m.run_definition(definition, variables)
    plan = {**plan, "definition": run}
    command = m.image_command(plan)
    assert [word for word in command if word.startswith("--env=")] == sorted(
        f"--env={name}" for name in variables) or set(word for word in command if word.startswith("--env=")) == {
        f"--env={name}" for name in variables}
    assert not any(value in word for word in command for value in variables.values() if len(value) > 20)


def test_the_network_reaches_only_the_keys_targets(tmp_path):
    plan, _ = plan_of(tmp_path)
    egress = plan["egress"]
    assert plan["definition"]["network"] == "targets" and plan["reaches"] and not plan["vpn"]
    assert egress["kind"] == "targets" and egress["hosts"] == ["www.example.org:22"]
    assert egress["allow_tcp"] == ["192.0.2.10:2222"] and egress["allow_private"] == []
    guard = m.connection_command(plan)  # (the guard that loads the rules into the container's namespace before it starts)
    assert guard[2].endswith("mcp_egress.py") and "--internal-egress-guard" in guard and guard[-1] == IMAGE
    config = json.loads(__import__("base64").urlsafe_b64decode(guard[guard.index("--internal-egress-guard") + 1]))
    assert config["kind"] == "targets" and config["hosts"] == ["www.example.org:22"] and config["allow_tcp"] == ["192.0.2.10:2222"]


def test_the_ssh_inside_has_no_forwarding_no_proxy_no_agent_and_the_key_is_a_file_of_mode_0400(tmp_path):
    key_file = tmp_path / "tmp" / "sandbox-ai-ssh-x" / "key"
    argv = ssh.ssh_argv("deploy@www.example.org", key_file, key_file.parent / "known", "ls")
    flat = " ".join(argv)
    assert "-A" not in argv and "-L" not in argv and "-R" not in argv and "-D" not in argv
    for option in ("ForwardAgent=no", "ClearAllForwardings=yes", "ProxyCommand=none", "IdentityAgent=none",
                   "StrictHostKeyChecking=yes", "BatchMode=yes"):
        assert option in flat
    environ = {ssh.KEY_ENV: "-----BEGIN " + "OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----"}
    path = ssh.take_key(environ, key_file.parent)
    assert oct(path.stat().st_mode & 0o777) == "0o400" and oct(path.parent.stat().st_mode & 0o777) == "0o700"
    assert ssh.KEY_ENV not in environ


def test_the_image_has_the_client_and_python_and_no_key_and_runs_the_server():
    text = (SANDBOX / "Containerfile.ssh").read_text()
    assert "openssh-client" in text and "python3" in text and "COPY ssh_mcp.py /opt/sandbox-ai/ssh_mcp.py" in text
    assert 'ENTRYPOINT ["/usr/bin/python3", "-I", "/opt/sandbox-ai/ssh_mcp.py"]' in text
    assert "ARG DEBIAN_IMAGE" in text and "PRIVATE KEY" not in text and "curl" not in text
    final = text[text.rindex("\nFROM "):]      # (the image: liboqs is built in a stage of its own with a compiler and git)
    assert "git" not in final.replace("sandbox-ai.build-hash", "") and "build-essential" not in final and "cmake" not in final


def test_the_proxys_part_of_the_image_is_pinned_locked_and_checked_at_the_build():
    text = (SANDBOX / "Containerfile.ssh").read_text()
    lock = (SANDBOX / "Containerfile.ssh.lock").read_text()
    # pinned by hash, nothing resolved or built from source
    for name in ("asyncssh==2.24.2", "cryptography==50.0.2"):
        assert name in lock
    assert "--require-hashes --no-deps --only-binary=:all:" in text and lock.count("--hash=sha256:") >= 6
    assert all(line.strip().endswith("\\") or line.strip().startswith("--hash") for line in lock.splitlines() if line.strip() and not line.startswith("#"))
    # liboqs: the release tag and its commit, only sntrup761, and the build fails without it and without ML-KEM
    assert "LIBOQS_VERSION=0.16.0" in text and "LIBOQS_COMMIT=5a1a854b0dc9f2141bdc771c555ee60c37950183" in text
    assert 'test "$(git -C /src rev-parse HEAD)" = "${LIBOQS_COMMIT}"' in text and "OQS_MINIMAL_BUILD=KEM_ntruprime_sntrup761" in text
    assert "assert sntrup_available and mlkem_available" in text
    assert "COPY ssh_proxy_server.py /opt/sandbox-ai/ssh_proxy_server.py" in text and "/opt/sshproxy" in text
    # the proxy's launcher uses the paths the image has
    proxy = importlib.util.spec_from_file_location("ssh_proxy_isolation_test", SANDBOX / "ssh_proxy.py")
    module = importlib.util.module_from_spec(proxy)
    proxy.loader.exec_module(module)
    assert f"COPY ssh_proxy_server.py {module.SERVER_PATH}" in text and f"python3 -m venv {module.PYTHON.rsplit('/bin/', 1)[0]}" in text
