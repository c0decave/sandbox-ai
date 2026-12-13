"""The SSH proxy's host side (sandbox/ssh_proxy.py): the per-run host key, the agent's two read-only files, the targets and their
ports, the proxy container's podman command, the dry run's account, the checks of a start. No Podman and no network."""
import base64
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("ssh_proxy_host_under_test", ROOT / "sandbox" / "ssh_proxy.py")
P = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(P)
REAL = {**os.environ, "SANDBOX_AI_TEST_REAL_SSH": "1"}
KNOWN = "host.example.org ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGmJbVW6EIDXL4Rm5vYhOgaLtYrAcZtBBQiXrbUu5WxK"


def record(name="deploy", targets=("host.example.org",), known=(KNOWN,), mode="proxy"):
    return {"name": name, "secret": "DEPLOY_KEY", "targets": list(targets), "mode": mode, "confirm": False,
            "known_hosts": list(known), "commands": "read-free", "allowlist": [], "transfers": "no-secrets",
            "max_transfer": 1 << 20}


def start(tmp_path, records=(), **more):
    found = {r["name"]: r for r in records}
    fields = dict(backend="podman", podman_url=None, mcp_socket_dir=None, helper_of=None, offline=False,
                  ssh_key=[r["name"] for r in records], services=[], allow_tcp=[], implied_allows={}, run_id="run-1",
                  log_dir=tmp_path / "logs", control_dir=tmp_path / "control", vpn_profile=None, allow_host_port=[],
                  ask_timeout=30)
    a = SimpleNamespace(**{**fields, **more})
    (tmp_path / "control").mkdir(exist_ok=True)
    return a, (lambda name: found[name])


# -- the host key ----------------------------------------------------------------------------------------------------------

def test_the_host_key_is_a_valid_openssh_ed25519_key_and_its_public_half_matches(tmp_path):
    private, public = P.host_key()
    path = tmp_path / "k"
    path.write_text(private)
    path.chmod(0o600)
    shown = subprocess.run(["ssh-keygen", "-y", "-f", str(path)], capture_output=True, text=True, env=REAL)
    assert shown.returncode == 0, shown.stderr
    assert shown.stdout.split()[:2] == public.split()[:2]
    assert private.startswith("-----BEGIN " + "OPENSSH PRIVATE KEY") and "ssh-ed25519" in public


def test_the_ed25519_public_key_of_a_seed_is_the_rfc_8032_one():
    # RFC 8032 section 7.1, test 1
    seed = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
    assert P.ed25519_public(seed).hex() == "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"


def test_two_host_keys_differ():
    assert P.host_key()[1] != P.host_key()[1]


# -- the agent's files -----------------------------------------------------------------------------------------------------

def test_the_agents_ssh_config_points_each_target_at_its_port_and_trusts_the_proxys_key_only():
    text = P.agent_config([{"host": "db1.example.com", "listen": 22101, "user": None},
                           {"host": "10.0.0.5", "listen": 22102, "user": "deploy"}])
    assert "Host db1.example.com\n    HostName 127.0.0.1\n    Port 22101\n    HostKeyAlias db1.example.com" in text
    assert "StrictHostKeyChecking yes" in text and "UserKnownHostsFile /dev/null" in text
    assert "GlobalKnownHostsFile /etc/ssh/ssh_known_hosts" in text
    assert "IdentityFile none" in text and "ForwardAgent no" in text and "PreferredAuthentications none" in text
    assert "Host 10.0.0.5" in text and "    User deploy" in text


def test_the_known_hosts_file_names_the_proxys_host_key_for_every_target():
    text = P.agent_known_hosts([{"host": "a.example.org"}, {"host": "b.example.org"}, {"host": "a.example.org"}], "ssh-ed25519 AAAA")
    assert text == "a.example.org ssh-ed25519 AAAA\nb.example.org ssh-ed25519 AAAA\n"


def test_the_real_ssh_reads_the_agents_files_as_the_design_says(tmp_path):
    private, public = P.host_key()
    entries = [{"host": "db1.example.com", "listen": 22101, "user": "deploy"}]
    (tmp_path / "ssh_config").write_text(P.agent_config(entries).replace("/etc/ssh/ssh_known_hosts", str(tmp_path / "known")))
    (tmp_path / "known").write_text(P.agent_known_hosts(entries, public))
    shown = subprocess.run(["ssh", "-F", str(tmp_path / "ssh_config"), "-G", "db1.example.com"], capture_output=True, text=True,
                           env=REAL).stdout
    words = {line.split(" ", 1)[0]: line.split(" ", 1)[1] for line in shown.splitlines() if " " in line}
    assert words["hostname"] == "127.0.0.1" and words["port"] == "22101" and words["user"] == "deploy"
    assert words["hostkeyalias"] == "db1.example.com" and words["stricthostkeychecking"] == "true"
    assert words["identityfile"].strip() == "none" or "none" in shown


# -- targets and ports -----------------------------------------------------------------------------------------------------

def test_a_pinned_host_key_goes_to_the_target_it_names():
    other = "other.example.org ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGmJbVW6EIDXL4Rm5vYhOgaLtYrAcZtBBQiXrbUu5WxK"
    bracket = "[host.example.org]:2222 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGmJbVW6EIDXL4Rm5vYhOgaLtYrAcZtBBQiXrbUu5WxK"
    rec = record(targets=("host.example.org", "host.example.org:2222"), known=(KNOWN, other, bracket))
    first, second = P.targets_of(rec)
    assert P.pinned_lines(rec, first) == [KNOWN]
    assert P.pinned_lines(rec, second) == [KNOWN, bracket]   # (a plain host names it on any port)


def test_ports_start_at_22101_one_per_target_and_skip_what_is_taken(tmp_path):
    rec = record(targets=("a.example.org", "b.example.org:2200", "10.0.0.5"), known=())
    a, lookup = start(tmp_path, [rec], services=[{"name": "x", "ports": [22101]}])
    ports = P.allocate(a, [rec])
    assert sorted(ports.values()) == [22102, 22103, 22104]
    assert list(ports) == [("deploy", "a.example.org:22"), ("deploy", "b.example.org:2200"), ("deploy", "10.0.0.5:22")]


def test_check_makes_one_member_per_key_with_its_ports_and_a_ready_port(tmp_path):
    first, second = record("deploy", ("a.example.org",), known=()), record("web", ("b.example.org",), known=())
    a, lookup = start(tmp_path, [first, second])
    members = P.check(a, lookup=lookup)
    assert [m["name"] for m in members] == ["sp-deploy", "sp-web"]
    assert members[0]["ports"] == [22101] and members[1]["ports"] == [22102] and members[0]["ready"] == 22101
    assert members[0]["user"] == "0:0" and members[0]["ssh_proxy"] is True
    assert a.ssh_proxy_names == ["deploy", "web"]


def test_check_ignores_keys_of_other_modes(tmp_path):
    a, lookup = start(tmp_path, [record(mode="mcp")])
    assert P.check(a, lookup=lookup) == [] and a.ssh_proxy_members == []


@pytest.mark.parametrize("change, words", [
    ({"backend": "bwrap"}, "Bubblewrap has no pod"), ({"podman_url": "unix:///x"}, "--podman-url"),
    ({"offline": True}, "--offline"), ({"mcp_socket_dir": "/x"}, "an agent's start")])
def test_check_refuses_what_cannot_run_a_proxy_and_says_the_way_out(tmp_path, change, words):
    a, lookup = start(tmp_path, [record()])
    for key, value in change.items():
        setattr(a, key, value)
    with pytest.raises(ValueError, match=words):
        P.check(a, lookup=lookup)


def test_a_public_git_host_is_never_a_proxy_target(tmp_path):
    a, lookup = start(tmp_path, [record(targets=("github.com",), known=())])
    with pytest.raises(ValueError, match="public Git host"):
        P.check(a, lookup=lookup)


def test_network_options_open_addresses_on_their_ports_and_say_whose_they_are(tmp_path):
    rec = record(targets=("10.0.0.5:2200", "host.example.org"), known=())
    a, lookup = start(tmp_path, [rec])
    P.network_options(a, lookup)
    assert a.allow_tcp == ["10.0.0.5:2200"] and a.implied_allows == {"tcp:10.0.0.5:2200": "ssh key deploy"}


def test_resolved_names_are_pinned_and_opened_on_their_port_alone(tmp_path):
    rec = record(targets=("host.example.org:2200",), known=())
    a, lookup = start(tmp_path, [rec])
    pins = P.resolved_network(a, {}, lambda names: {"host.example.org": ["192.0.2.7"]}, lookup)
    assert pins == {"host.example.org": ["192.0.2.7"]} and a.allow_tcp == ["192.0.2.7:2200"]
    with pytest.raises(ValueError, match="does not resolve"):
        P.resolved_network(a, {}, lambda names: {"host.example.org": []}, lookup)


# -- the run's folders and files -------------------------------------------------------------------------------------------

def prepared(tmp_path, records=None):
    from contextlib import ExitStack
    records = records or [record()]
    a, lookup = start(tmp_path, records)
    P.check(a, lookup=lookup)
    session = tmp_path / "session"
    session.mkdir()
    cleanup = ExitStack()
    a.log_dir = tmp_path / "logs"
    a.log_dir.mkdir()
    original = P.proxy_records
    P.proxy_records = lambda a_, lookup_=None: original(a_, lookup)
    try:
        state = P.prepare_run(a, session, cleanup, "connections-20261212-101010-run-1.jsonl",
                              secret=lambda name: base64.b64encode(b"-----BEGIN " + b"OPENSSH PRIVATE KEY-----\nxx\n-----END " +
                                                                    b"OPENSSH PRIVATE KEY-----\n").decode())
    finally:
        P.proxy_records = original
    return a, state, session, cleanup


def test_prepare_run_makes_the_folders_the_config_and_the_agents_files(tmp_path):
    a, state, session, cleanup = prepared(tmp_path)
    assert state["recordings"].name == "ssh-20261212-101010-run-1" and state["recordings"].parent == a.log_dir
    assert oct(state["recordings"].stat().st_mode & 0o777) == "0o700" and oct(state["ctl"].stat().st_mode & 0o777) == "0o700"
    config = json.loads((session / "ssh-proxy-deploy.json").read_text())
    assert config["targets"] == [{"listen": 22101, "host": "host.example.org", "port": 22, "user": None, "known_hosts": [KNOWN]}]
    assert config["rec_dir"] == "/rec" and config["ctl_dir"] == "/run/ssh-ctl" and config["approvals_dir"] == "/run/ssh-approvals"
    assert "ssh-proxy-ssh_config.conf" in {p.name for p in session.iterdir()}
    mounts = {target: (source.name, mode) for source, target, mode in a.kit_mounts}
    assert mounts["/etc/ssh/ssh_config.d/sandbox-ai.conf"] == ("ssh-proxy-ssh_config.conf", "ro")
    assert mounts["/etc/ssh/ssh_known_hosts"] == ("ssh-proxy-known_hosts", "ro")
    assert (session / "ssh-proxy-known_hosts").read_text() == f"host.example.org {state['public']}\n"
    cleanup.close()
    assert not state["folder"].exists()


def test_no_private_key_is_in_any_file_the_agents_sandbox_can_read(tmp_path):
    a, state, session, cleanup = prepared(tmp_path)
    for path in session.iterdir():
        text = path.read_text()
        assert "PRIVATE KEY" not in text
    cleanup.close()


def test_a_run_without_a_log_directory_says_the_proxy_needs_one(tmp_path):
    from contextlib import ExitStack
    a, lookup = start(tmp_path, [record()])
    P.check(a, lookup=lookup)
    a.log_dir = None
    with pytest.raises(ValueError, match="log directory"):
        P.prepare_run(a, tmp_path, ExitStack())


def test_a_missing_secret_stops_the_start_and_names_the_fix(tmp_path):
    from contextlib import ExitStack
    a, lookup = start(tmp_path, [record()])
    P.check(a, lookup=lookup)
    (tmp_path / "s").mkdir()
    original = P.proxy_records
    P.proxy_records = lambda a_, lookup_=None: original(a_, lookup)
    try:
        with pytest.raises(ValueError, match="sandbox-ai secrets set DEPLOY_KEY"):
            P.prepare_run(a, tmp_path / "s", ExitStack(), secret=lambda name: None)
    finally:
        P.proxy_records = original


# -- the container -----------------------------------------------------------------------------------------------------------

def test_the_podman_create_line_of_the_proxy(tmp_path):
    a, state, session, cleanup = prepared(tmp_path)
    member = a.ssh_proxy_members[0]
    member["record"]["id"] = "a" * 64
    l = P.launcher()
    argv, env = P.create_command(a, "agent-run-1", member, session, l, limits={"memory", "cpus", "pids"})
    text = " ".join(argv)
    assert argv[0] == "podman" and "create" in argv and "--pod" in argv and "agent-run-1" in argv
    for flag in ("--cap-drop=ALL", "--security-opt=no-new-privileges", "--read-only", "--pull=never"):
        assert flag in argv
    assert argv[argv.index("--user") + 1] == "0:0"
    assert "--network" not in text and "--publish" not in text and "--privileged" not in text and "--cap-add" not in text
    assert "--name agent-run-1-service-sp-deploy" in text
    assert argv[argv.index("--memory") + 1] == "512m" and argv[argv.index("--pids-limit") + 1] == "256"
    assert argv[-8:] == ["--entrypoint", "/opt/sshproxy/bin/python", "a" * 64, "-I", "/opt/sandbox-ai/ssh_proxy_server.py", "serve",
                         "--config", "/sandbox-ssh/config.json"]
    mounted = [value for value in argv if value.startswith("type=bind")]
    targets = {value.split("dst=")[1].split(",")[0]: ("ro" in value.split(",")) for value in mounted}
    assert targets["/sandbox-ssh/config.json"] is True and targets["/etc/resolv.conf"] is True
    assert targets["/rec"] is False and targets["/run/ssh-ctl"] is False and targets["/run/ssh-approvals"] is False
    # the key and the host key only in the environment of podman, never on the command line
    assert argv.count("--env") == 2 and "BEGIN" not in text
    assert set(env) == {"SANDBOX_AI_SSH_KEY", "SANDBOX_AI_SSH_HOSTKEY"} and "OPENSSH" in env["SANDBOX_AI_SSH_HOSTKEY"]
    cleanup.close()


def test_the_dry_run_and_the_notes_tell_what_is_recorded_and_what_is_possible(tmp_path):
    a, state, session, cleanup = prepared(tmp_path)
    shown = P.plan(a)
    assert shown["containers"][0]["listens"] == ["127.0.0.1:22101 -> host.example.org:22"]
    assert "NOT redacted" in shown["recorded"] and "watch a session live" in shown["live"]
    assert "TARGET's side" in shown["forwards"]
    text = " ".join(P.notes(a))
    assert "NOT redacted" in text and "redact_activity" in text and "sandbox-ai ssh-keys sessions" in text
    assert P.plan(SimpleNamespace(ssh_proxy_members=[])) is None and P.notes(SimpleNamespace(ssh_proxy_members=[])) == []
    cleanup.close()


def test_the_run_record_names_the_control_socket_the_recordings_and_the_containers(tmp_path):
    a, state, session, cleanup = prepared(tmp_path)
    found = P.record(a, "agent-run-1")
    assert found["keys"] == [{"key": "deploy", "container": "agent-run-1-service-sp-deploy"}]
    assert found["ctl"] == str(state["ctl"]) and found["recordings"] == str(state["recordings"])
    cleanup.close()


# -- the image --

def fake_inspect(out, code=0):
    def run(argv, **kwargs):
        run.calls.append(argv)
        return subprocess.CompletedProcess(argv, code, out, "")
    run.calls = []
    return run


def test_the_image_must_be_built_from_this_sandbox_ais_files(tmp_path):
    a, state, session, cleanup = prepared(tmp_path)
    keys = P.sibling("ssh_keys")
    ident = "b" * 64
    good = fake_inspect(f"sha256:{ident} ssh {keys.build_hash()}\n")
    assert P.prepare(a, run=good) == ident and a.ssh_proxy_members[0]["record"]["id"] == ident
    assert "sandbox-ai.build-hash" in " ".join(good.calls[0])
    with pytest.raises(ValueError, match="built from other files than this sandbox-ai's"):
        P.prepare(a, run=fake_inspect(f"sha256:{ident} ssh {'0' * 64}\n"))
    with pytest.raises(ValueError, match="built from other files"):
        P.prepare(a, run=fake_inspect(f"sha256:{ident} ssh\n"))       # (an image of before the label)
    with pytest.raises(ValueError, match="is not there"):
        P.prepare(a, run=fake_inspect("", 125))
    with pytest.raises(ValueError, match="is not there"):
        P.prepare(a, run=fake_inspect(f"sha256:{ident} claude {keys.build_hash()}\n"))     # not sandbox-ai's SSH image
    assert P.prepare(SimpleNamespace(ssh_proxy_members=[])) is None
    cleanup.close()


# -- the control link --

def test_a_socket_file_nobody_listens_behind_falls_back_to_podman_exec(tmp_path):
    folder = tmp_path / "ctl"
    folder.mkdir()
    import socket
    dead = socket.socket(socket.AF_UNIX)
    dead.bind(str(folder / "ctl.sock"))
    dead.close()                       # (the file stays, nothing listens: what a VM's socket looks like in a shared folder)
    link = P.Link(str(folder / "ctl.sock"), [sys.executable, "-c", "import sys; sys.stdout.write(sys.stdin.readline())"])
    with link:
        assert link.process is not None
        assert link.request({"op": "hello"}) == {"op": "hello"}
    with pytest.raises(OSError):
        P.Link(str(folder / "ctl.sock")).open()
    with pytest.raises(OSError, match="not there"):
        P.Link(str(folder / "absent.sock")).open()
