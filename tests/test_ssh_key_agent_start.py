"""Variant 1, the start's side (sandbox/ssh_key_agent.py): the key container's command, its targets and the firewall, the
host end of its control socket (the connection log, --confirm's questions), and the hooks in the launcher. No Podman, no
network, no real approvals: the container is replaced by a thread that runs the same `serve`."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from ssh_key_agent_helpers import (Client, Host, RealHost, blob_of, fake_private_key, keygen, openssh_ok, public_line,
                                    sign_request, userauth_data, k, ROOT)
from docs_text import docs  # noqa: E402
from launcher_source import launcher_source  # noqa: E402

real_openssh = pytest.mark.skipif(not openssh_ok(), reason="OpenSSH 8.9 or later (ssh-agent, ssh-add, ssh-keygen) is "
                                                           "absent")
GOOD_PROBE = lambda argv: (0, "/usr/bin/ssh-agent\n/usr/bin/ssh-add\nOpenSSH_9.2p1 Debian-2, OpenSSL 3.0.22\n")  # noqa: E731

SPEC = importlib.util.spec_from_file_location("agent_sandbox_ssh_key_test", ROOT / "sandbox" / "agent_sandbox.py")
L = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(L)


def record(host, targets=("host.example.org",), confirm=False, name="deploy", mode="agent", extra=()):
    return {"name": name, "secret": "DEPLOY_KEY", "targets": list(targets), "mode": mode, "confirm": confirm,
            "known_hosts": [host.line(t.split(":")[0]) for t in targets] + list(extra)}


@pytest.fixture
def short(monkeypatch):
    """A short private folder (a Unix socket's path is at most about 108 bytes; pytest's tmp_path is long)."""
    import shutil
    import tempfile
    directory = tempfile.mkdtemp(prefix="sk-", dir="/tmp")
    monkeypatch.setenv("XDG_RUNTIME_DIR", directory)
    yield Path(directory)
    shutil.rmtree(directory, ignore_errors=True)


def run_info(tmp_path, **more):
    more.setdefault("state_dir", str(tmp_path / "state"))
    more.setdefault("probe", GOOD_PROBE)
    return k.RunInfo("run-1", image="localhost/claude-sandbox:latest", script="/SRC/ssh_key_agent.py", **more)


# -- the container's command -----------------------------------------------------------------------------------------

def test_the_podman_command_of_the_key_container(tmp_path):
    argv = k.container_argv(run_info(tmp_path), "deploy", "/RUN/agent", "/RUN/ctl")
    assert argv[:2] == ["podman", "run"]
    for flag in ("--rm", "-i", "--read-only", "--cap-drop=all", "--network=none", "--pull=never",
                 "--security-opt=no-new-privileges", "--log-driver=none"):
        assert flag in argv, flag
    # the key only in a tmpfs; nothing else of the container's file system is writable but /tmp
    key_tmpfs = [a for a in argv if a.startswith("--tmpfs=/run/sshkey:")]
    assert len(key_tmpfs) == 1 and "mode=0700" in key_tmpfs[0] and "noexec" in key_tmpfs[0] and "nosuid" in key_tmpfs[0]
    assert k.KEY_FILE_MODE == 0o400
    volumes = [a for a in argv if a.startswith("--volume=")]
    assert sorted(volumes) == sorted(["--volume=/RUN/agent:/run/ssh-agent:rw", "--volume=/RUN/ctl:/run/ssh-ctl:rw",
                                      "--volume=/SRC/ssh_key_agent.py:/sandbox/ssh_key_agent.py:ro"])
    assert not any(a.startswith(("--publish", "-p", "--device", "--privileged", "--cap-add", "--net=host"))
                   for a in argv)
    # limits of an MCP server's kind
    assert "--memory=128m" in argv and "--pids-limit=64" in argv and any(a.startswith("--cpus=") for a in argv)
    assert "--name=sandbox-ai-sshkey-deploy-run-1" in argv
    assert "--label=sandbox-ai.role=ssh-key" in argv and "--label=sandbox-ai.run=run-1" in argv
    assert "--entrypoint=/usr/bin/python3" in argv
    assert argv[argv.index("localhost/claude-sandbox:latest"):] == ["localhost/claude-sandbox:latest", "-I", "-S",
                                                                    "/sandbox/ssh_key_agent.py", "serve"]
    # the key never in the command line
    assert "BEGIN" not in " ".join(argv) and "SECRET" not in " ".join(argv)


def test_limits_this_host_cannot_enforce_are_left_out_and_others_given(tmp_path):
    argv = k.container_argv(run_info(tmp_path, skipped_limits=("memory", "cpus", "pids")), "deploy", "/a", "/c")
    assert not any(a.startswith(("--memory", "--cpus", "--pids-limit")) for a in argv)
    argv = k.container_argv(run_info(tmp_path, limits={"memory": "256m", "pids": 32}), "deploy", "/a", "/c")
    assert "--memory=256m" in argv and "--pids-limit=32" in argv


def test_the_podman_command_follows_the_starts_podman_service(tmp_path):
    run = run_info(tmp_path, podman_command=lambda *args: ["podman", "--remote", "--url", "ssh://u@h", *args])
    assert k.container_argv(run, "deploy", "/a", "/c")[:5] == ["podman", "--remote", "--url", "ssh://u@h", "run"]


def test_the_bubblewrap_command_of_the_key_container(tmp_path):
    run = run_info(tmp_path, backend="bwrap", prefix=["systemd-run", "--user", "--scope", "--"])
    argv = k.bwrap_argv(run, "deploy", "/RUN/agent", "/RUN/ctl")
    assert argv[:5] == ["systemd-run", "--user", "--scope", "--", "bwrap"]
    assert "--unshare-all" in argv and "--share-net" not in argv  # (--unshare-all is the network too)
    assert argv[argv.index("--cap-drop") + 1] == "ALL" and "--die-with-parent" in argv and "--clearenv" in argv
    assert ["--ro-bind", "/usr", "/usr"] == argv[argv.index("--ro-bind"):argv.index("--ro-bind") + 3]
    assert "--tmpfs" in argv and "/run/sshkey" in argv
    assert argv[argv.index("--bind") + 1:argv.index("--bind") + 3] == ["/RUN/agent", "/run/ssh-agent"]
    assert argv[-5:] == ["/usr/bin/python3", "-I", "-S", "/sandbox/ssh_key_agent.py", "serve"]


# -- the record, its targets, the firewall ----------------------------------------------------------------------------

def test_targets_are_parsed_and_listed_for_the_firewall():
    # (the syntax of sandbox-ai ssh-keys: [USER@]HOST[:PORT], ssh_mcp.target_parts)
    assert k.parse_target("Host.Example.org") == {"user": None, "host": "host.example.org", "port": 22, "address": False}
    assert k.parse_target("deploy@192.0.2.7:2222") == {"user": "deploy", "host": "192.0.2.7", "port": 2222, "address": True}
    assert k.parse_target("[2001:db8::1]:2200") == {"user": None, "host": "2001:db8::1", "port": 2200, "address": True}
    assert k.parse_target("2001:db8::1") == {"user": None, "host": "2001:db8::1", "port": 22, "address": True}
    host = Host()
    rec = record(host, ("192.0.2.7:2222", "host.example.org", "[2001:db8::1]:2200"))
    assert k.allowed_targets(rec) == ["192.0.2.7:2222", "host.example.org:22", "[2001:db8::1]:2200"]
    user = record(host, ("deploy@host.example.org:2222", "ops@host.example.org", "192.0.2.7"))
    assert k.destinations(user) == ["deploy@host.example.org", "ops@host.example.org", "192.0.2.7"], \
        "what ssh-add -h gets: a user a target names keeps the key to that user's login"
    for bad in ("", "a b", "host:99999", "host:x", "-bad-.example.org", "ho st", "us er@host.example.org"):
        with pytest.raises(ValueError):
            k.parse_target(bad)


def test_public_git_hosts_and_unpinned_targets_are_refused():
    host = Host()
    # (and every one variant 2 refuses: review 2026-12-11 - this mode knew four of them, a record edited by hand or made
    # before the others were listed got a key container for git.sr.ht or dev.azure.com, whose push skips the privacy check)
    for name in ("github.com", "gitlab.com", "bitbucket.org", "codeberg.org", "ssh.github.com", "git.sr.ht", "gitee.com",
                 "ssh.dev.azure.com", "git-codecommit.amazonaws.com", "salsa.debian.org", "huggingface.co"):
        with pytest.raises(ValueError, match="public Git host"):
            k.check_record(record(host, (name,)))
    with pytest.raises(ValueError, match="no pinned host key"):
        k.check_record({**record(host), "known_hosts": [host.line("other.example.org")]})
    with pytest.raises(ValueError, match="no targets"):
        k.check_record({**record(host), "targets": []})
    with pytest.raises(ValueError, match="not agent"):
        k.check_record(record(host, mode="mcp"))
    k.check_record(record(host))
    k.check_record({**record(host, ("host.example.org:2222",)), "known_hosts": ["[host.example.org]:2222 "
                                                                                 + host.line().split(" ", 1)[1]]})


def test_addresses_open_at_the_options_with_the_source_ssh_key_NAME(tmp_path):
    host = Host()
    rec = record(host, ("192.0.2.7", "host.example.org:2222"))
    a = L.parse_args(["claude", "--workspace", str(tmp_path)])
    a.ssh_key = ["deploy"]
    k.network_options(a, lookup=lambda name: rec)
    assert a.allow_tcp == ["192.0.2.7:22"]
    found = {e["what"]: e for e in L.reach(a)}
    assert found["192.0.2.7:22"]["kind"] == "tcp" and found["192.0.2.7:22"]["source"] == "ssh key deploy"
    assert L.reach_source_text(found["192.0.2.7:22"]) == "ssh key deploy"
    # names are opened once resolved: their addresses on the key's port alone, pinned for the sandbox's resolver
    pins = k.resolved_network(a, {}, lambda names: {n: ["198.51.100.9"] for n in names}, lookup=lambda name: rec)
    assert pins == {"host.example.org": ["198.51.100.9"]}
    assert "198.51.100.9:2222" in a.allow_tcp
    found = {e["what"]: e for e in L.reach(a)}
    assert found["198.51.100.9:2222"]["source"] == "ssh key deploy"
    assert "host.example.org" not in found  # (port 443 of it stays closed)


def test_a_key_of_mode_mcp_opens_nothing_here_and_offline_opens_nothing(tmp_path):
    host = Host()
    a = L.parse_args(["claude", "--workspace", str(tmp_path)])
    a.ssh_key = ["deploy"]
    k.network_options(a, lookup=lambda name: record(host, ("192.0.2.7",), mode="mcp"))
    assert a.allow_tcp == []
    off = L.parse_args(["claude", "--workspace", str(tmp_path), "--offline"])
    off.ssh_key = ["deploy"]
    k.network_options(off, lookup=lambda name: record(host, ("192.0.2.7",)))
    assert off.allow_tcp == []


def test_a_name_that_does_not_resolve_stops_the_start(tmp_path):
    host = Host()
    a = L.parse_args(["claude", "--workspace", str(tmp_path)])
    a.ssh_key = ["deploy"]
    with pytest.raises(ValueError, match="does not resolve"):
        k.resolved_network(a, {}, lambda names: {n: [] for n in names}, lookup=lambda name: record(host))


def test_one_key_of_mode_agent_per_start(tmp_path):
    host = Host()
    a = SimpleNamespace(ssh_key=["one", "two"])
    with pytest.raises(ValueError, match="one key with mode agent"):
        k.agent_records(a, lookup=lambda name: record(host, name=name))


def test_the_records_are_those_of_sandbox_ai_ssh_keys_one_store_for_both_modes(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    with pytest.raises(ValueError, match="--ssh-key deploy: no SSH key 'deploy'"):
        k.record_for("deploy")
    keys = k.sibling("ssh_keys")
    host = Host()
    keys.save([keys.checked_record({"name": "deploy", "secret": "DEPLOY_KEY", "targets": ["ops@host.example.org:2222"],
                                    "mode": "agent", "confirm": True,
                                    "known_hosts": ["[host.example.org]:2222 " + host.line().split(" ", 1)[1]]}),
               keys.checked_record({"name": "web", "secret": "WEB_KEY", "targets": ["www.example.org"]})])
    found = k.record_for("deploy")
    assert found["secret"] == "DEPLOY_KEY" and found["confirm"] is True and found["mode"] == "agent"
    k.check_record(found)  # (a pin kept as [host]:port is the target's)
    assert k.destinations(found) == ["ops@host.example.org"] and k.allowed_targets(found) == ["host.example.org:2222"]
    assert k.record_for("web")["confirm"] is False
    with pytest.raises(ValueError, match="not agent"):
        k.check_record(k.record_for("web"))


# -- the host's end of the control socket ----------------------------------------------------------------------------

class Logged:
    def __init__(self):
        self.entries = []

    def __call__(self, entry):
        self.entries.append(entry)


def questions_of(directory):
    """The questions in a run's approvals folder (what approvals.questions reads: not the dot files being written)."""
    return sorted(p for p in Path(directory).glob("*.json") if not p.name.startswith("."))


def talk(side, **record_):
    import socket
    connection = socket.socket(socket.AF_UNIX)
    connection.connect(side.path)
    stream = connection.makefile("rwb")

    def call(**fields):
        stream.write(json.dumps({"id": 1, **fields}).encode() + b"\n")
        stream.flush()
        return json.loads(stream.readline())
    return call, connection


def test_every_signature_and_refusal_is_logged_with_the_host_key_and_the_verdict(tmp_path):
    log = Logged()
    side = k.HostSide(str(tmp_path), "deploy", log, now=lambda: 0)
    call, connection = talk(side)
    details = dict(key="deploy", request="sign", hostkey="SHA256:abc", hosts=["host.example.org"], user="USER")
    answer = call(op="sign", **details)  # (asked before ssh-agent is: without --confirm the answer is yes, no record)
    assert answer["allow"] is True and log.entries == []
    assert call(op="result", ok=True, reason="signed by ssh-agent", **details)["ok"] is True
    assert call(op="result", ok=False, reason="ssh-agent refused (destination)", **details)["ok"] is True
    refused = call(op="event", category="ssh-refused", reason="no session-bind", request="sign",
                   hostkey="SHA256:def")
    assert refused["ok"] is True
    signed, agent_no, no = log.entries
    assert signed["event"] == "ssh-sign" and signed["verdict"] == "allowed" and signed["host"] == "host.example.org"
    assert signed["hostkey"] == "SHA256:abc" and signed["ssh_key"] == "deploy" and signed["time"] == "1970-01-01T00:00:00Z"
    assert signed["reason"] == "signed by ssh-agent"
    assert agent_no["event"] == "ssh-refused" and agent_no["verdict"] == "refused" and "destination" in agent_no["reason"]
    assert no["event"] == "ssh-refused" and no["category"] == "ssh-refused" and no["verdict"] == "refused"
    assert no["reason"] == "no session-bind" and no["hostkey"] == "SHA256:def"
    connection.close()
    side.close()


def test_confirm_asks_the_human_through_a_question_of_the_run(tmp_path):
    log = Logged()
    approvals = tmp_path / "approvals"
    asker = k.Asker(str(approvals), 20, notify=lambda title, text: notes.append((title, text)))
    notes = []
    side = k.HostSide(str(tmp_path), "deploy", log, asker, confirm=True)
    call, connection = talk(side)
    result = {}

    def ask():
        result["answer"] = call(op="sign", key="deploy", request="sign", hostkey="SHA256:abc",
                                hosts=["host.example.org"], user="USER")
    thread = threading.Thread(target=ask)
    thread.start()
    deadline = time.time() + 10
    while not questions_of(approvals) and time.time() < deadline:
        time.sleep(0.05)
    (question_path,) = questions_of(approvals)
    question = json.loads(question_path.read_text())
    assert question["kind"] == "ssh-sign" and question["key"] == "deploy" and question["hosts"] == ["host.example.org"]
    assert Path(question_path).name.split(".")[0] == question["id"] and notes
    ident = question["id"]
    (approvals / f"{ident}.answer").write_text(json.dumps({"decision": "allow", "scope": "always"}))
    thread.join(10)
    assert result["answer"]["allow"] is True
    assert json.loads((approvals / f"{ident}.done").read_text())["scope"] == "once"  # (every signature asked)
    assert log.entries == []  # (the signature's record is the result's: ssh-agent has not signed yet)
    call(op="result", ok=True, reason="signed by ssh-agent", key="deploy", hostkey="SHA256:abc",
         hosts=["host.example.org"])
    assert log.entries[-1]["verdict"] == "allowed" and "the human said yes" in log.entries[-1]["reason"]
    connection.close()
    side.close()


def test_confirm_denied_timed_out_or_without_a_folder_means_refused_and_logged(tmp_path):
    log = Logged()
    approvals = tmp_path / "approvals"
    asker = k.Asker(str(approvals), 0.3)
    side = k.HostSide(str(tmp_path), "deploy", log, asker, confirm=True)
    call, connection = talk(side)
    answer = call(op="sign", key="deploy", request="sign", hostkey="SHA256:abc", hosts=["host.example.org"])
    assert answer["allow"] is False and "no answer within" in answer["reason"]
    assert log.entries[-1]["event"] == "ssh-refused" and "no answer" in log.entries[-1]["reason"]
    connection.close()
    side.close()

    side = k.HostSide(str(tmp_path / "other") if (tmp_path / "other").mkdir() is None else "", "deploy", log,
                      k.Asker(None, 5), confirm=True)
    call, connection = talk(side)
    answer = call(op="sign", key="deploy", request="sign", hostkey="x", hosts=[])
    assert answer["allow"] is False and "cannot be asked" in answer["reason"]
    connection.close()
    side.close()


def test_a_no_from_the_human_is_a_refusal(tmp_path):
    approvals = tmp_path / "approvals"
    asker = k.Asker(str(approvals), 20)
    log = Logged()
    side = k.HostSide(str(tmp_path), "deploy", log, asker, confirm=True)
    call, connection = talk(side)
    result = {}
    thread = threading.Thread(target=lambda: result.update(call(op="sign", key="deploy", hostkey="h", hosts=["a"])))
    thread.start()
    deadline = time.time() + 10
    while not questions_of(approvals) and time.time() < deadline:
        time.sleep(0.05)
    ident = questions_of(approvals)[0].stem
    (approvals / f"{ident}.answer").write_text(json.dumps({"decision": "deny", "scope": "run"}))
    thread.join(10)
    assert result["allow"] is False and log.entries[-1]["verdict"] == "refused"
    connection.close()
    side.close()


# -- the whole of it, the container replaced by a thread -------------------------------------------------------------

class InProcess:
    """A spawner that runs `serve` in a thread (what the container does), its paths those of the host."""

    def __init__(self):
        self.argv, self.payload, self.mounts, self.stop = None, None, None, threading.Event()
        self.exit = None

    def __call__(self, argv, payload, mounts):
        self.argv, self.payload, self.mounts = argv, payload, mounts
        document = json.loads(payload)
        config = dict(document["config"])
        for key in ("socket", "ctl"):
            for inside, outside in mounts.items():
                if config[key].startswith(inside + "/"):
                    config[key] = outside + config[key][len(inside):]
        config["key_dir"] = os.path.join(os.path.dirname(mounts["/run/ssh-agent"]), "keys")
        os.makedirs(config["key_dir"], exist_ok=True)
        self.thread = threading.Thread(target=k.serve, args=(config, document["key"]), kwargs={"stop": self.stop},
                                       daemon=True)
        self.thread.start()
        outer = self

        class Process:
            stdin = SimpleNamespace(close=lambda: outer.stop.set())
            stderr = None

            def poll(self):
                return None if outer.thread.is_alive() else 1

            def wait(self, timeout=None):
                outer.thread.join(timeout)

            def kill(self):
                outer.stop.set()
        return Process()


@real_openssh
def test_prepare_agent_key_starts_the_container_and_gives_only_the_socket(tmp_path, short):
    host = RealHost()
    text, line = keygen("ed25519")
    blob = blob_of(line)
    run = run_info(tmp_path, log_path=str(tmp_path / "connections.jsonl"), state_dir=str(short / "state"))
    spawner = InProcess()
    started = k.prepare_agent_key(run, record(host), text.encode(), spawn=spawner)
    try:
        assert started["extra_allow_tcp"] == ["host.example.org:22"]
        assert started["agent_socket"] == "/run/sandbox-ssh-agent/agent.sock"
        assert started["env"] == {"SSH_AUTH_SOCK": "/run/sandbox-ssh-agent/agent.sock"}
        assert started["mounts"] == [(started["agent_dir"], "/run/sandbox-ssh-agent", "ro")]
        assert os.listdir(started["agent_dir"]) == ["agent.sock"]  # nothing else of the container is in that folder
        keys = os.path.join(os.path.dirname(started["agent_dir"]), "keys")
        assert not os.path.exists(os.path.join(keys, "id"))  # (loaded into ssh-agent and removed)
        # the key came on the standard input, never on the command line
        assert text.encode()[:30] not in " ".join(spawner.argv).encode()
        assert json.loads(spawner.payload)["key"] == text
        assert os.stat(started["agent_dir"]).st_mode & 0o777 == 0o700
        # a client of the socket: identities, a refused sign, a signed one - both in the log
        import socket
        connection = socket.socket(socket.AF_UNIX)
        connection.connect(started["socket_path"])
        client = Client.__new__(Client)
        client.client = connection
        assert k.Reader(client.call(bytes([k.REQUEST_IDENTITIES]))[1:]).u32() == 1
        assert client.call(sign_request(blob, userauth_data(os.urandom(32), blob))) == bytes([k.FAILURE])
        session, bind = host.bind()
        assert client.call(bind) == bytes([k.SUCCESS])
        reply = client.call(sign_request(blob, userauth_data(session, blob, host.blob)))
        assert reply[0] == k.SIGN_RESPONSE
        deadline = time.time() + 10
        while len((tmp_path / "connections.jsonl").read_text().splitlines()) < 2 and time.time() < deadline:
            time.sleep(0.05)
        entries = [json.loads(line) for line in (tmp_path / "connections.jsonl").read_text().splitlines()]
        assert [(e["event"], e["verdict"]) for e in entries] == [("ssh-refused", "refused"), ("ssh-sign", "allowed")]
        assert entries[1]["host"] == "host.example.org" and entries[1]["hostkey"] == k.fingerprint(host.blob)
        assert all(e["run"] == "run-1" and e["ssh_key"] == "deploy" for e in entries)
        connection.close()
    finally:
        started["cleanup"]()
        host.close()
    assert not os.path.exists(started["agent_dir"])  # the folders went with the run
    started["cleanup"]()  # (idempotent)
    assert spawner.stop.is_set()


def test_a_container_that_does_not_come_up_fails_the_start_and_leaves_nothing(tmp_path, short):
    host = Host()
    text, _ = fake_private_key()

    def dies(argv, payload, mounts):
        return SimpleNamespace(poll=lambda: 125, stderr=None, stdin=SimpleNamespace(close=lambda: None),
                               wait=lambda timeout=None: 125, kill=lambda: None)
    run = run_info(tmp_path, state_dir=str(short / "state"))
    with pytest.raises(RuntimeError, match="ended before it was ready"):
        k.prepare_agent_key(run, record(host), text.encode(), spawn=dies)
    assert os.listdir(short / "state") == []


def test_a_key_that_cannot_be_used_or_a_machine_without_sockets_stops_before_any_container(tmp_path):
    host = Host()
    started = []
    with pytest.raises(ValueError, match="not an OpenSSH private key"):
        k.prepare_agent_key(run_info(tmp_path), record(host), b"hello", spawn=lambda *a: started.append(a))
    with pytest.raises(ValueError, match="Linux host"):
        k.prepare_agent_key(run_info(tmp_path, on_machine=True), record(host), b"x", spawn=lambda *a: started.append(a))
    with pytest.raises(ValueError, match="no image"):
        k.prepare_agent_key(k.RunInfo("r", image=None, state_dir=str(tmp_path / "s")), record(host), b"x")
    assert started == []


@real_openssh
def test_the_launcher_hook_mounts_the_folder_read_only_sets_the_socket_and_ends_with_the_run(tmp_path, monkeypatch, short):
    import contextlib
    host = RealHost()
    text, line = keygen("ed25519")
    rec = record(host)
    monkeypatch.setattr(k, "_limit_facts", lambda a: {})
    control = tmp_path / "run"
    control.mkdir()
    a = SimpleNamespace(ssh_key=["deploy"], offline=False, run_id="run-2", backend="podman", image="localhost/x:latest",
                        podman_url=None, log_dir=str(tmp_path / "logs"), control_dir=control, kit_mounts=[],
                        ask_timeout=30)
    (tmp_path / "logs").mkdir()
    spawner = InProcess()
    with contextlib.ExitStack() as cleanup:
        k.start_agent_keys(a, cleanup, "connections-X-run-2.jsonl", lookup=lambda name: rec,
                           secret=lambda name: text, spawn=spawner, probe=GOOD_PROBE)
        assert a.kit_mounts[0][1:] == ("/run/sandbox-ssh-agent", "ro")
        assert k.environment(a) == {"SSH_AUTH_SOCK": "/run/sandbox-ssh-agent/agent.sock"}
        folder = a.kit_mounts[0][0]
        assert os.path.exists(folder)
    assert not os.path.exists(folder)  # the run ended: the container and its folders went
    host.close()


def test_the_hook_refuses_with_the_way_out(tmp_path):
    import contextlib
    host = Host()
    rec = record(host)
    base = dict(ssh_key=["deploy"], offline=False, run_id="r", backend="podman", image="i", podman_url=None,
                log_dir=None, control_dir=None, kit_mounts=[])
    with contextlib.ExitStack() as cleanup:
        with pytest.raises(ValueError, match="no secret DEPLOY_KEY; keep one with: sandbox-ai secrets set DEPLOY_KEY"):
            k.start_agent_keys(SimpleNamespace(**base), cleanup, None, lookup=lambda n: rec, secret=lambda n: None,
                               probe=GOOD_PROBE)
        with pytest.raises(ValueError, match="drop --offline"):
            k.start_agent_keys(SimpleNamespace(**{**base, "offline": True}), cleanup, None, lookup=lambda n: rec,
                               secret=lambda n: "x")
        # a key of mode mcp is variant 2's: nothing here
        a = SimpleNamespace(**base)
        k.start_agent_keys(a, cleanup, None, lookup=lambda n: {**rec, "mode": "mcp"}, secret=lambda n: "x")
        assert a.ssh_agent_env == {} and a.kit_mounts == []


@real_openssh
def test_the_limit_is_said_at_the_start_and_in_the_docs(capsys, tmp_path, short, monkeypatch):
    import contextlib
    host = RealHost()
    text, _ = keygen("ed25519")
    control = tmp_path / "run"
    control.mkdir()
    a = SimpleNamespace(ssh_key=["deploy"], offline=False, run_id="run-3", backend="podman", image="localhost/x:latest",
                        podman_url=None, log_dir=None, control_dir=control, kit_mounts=[], ask_timeout=30)
    monkeypatch.setattr(k, "_limit_facts", lambda a: {})
    with contextlib.ExitStack() as cleanup:
        k.start_agent_keys(a, cleanup, None, lookup=lambda name: record(host), secret=lambda name: text,
                           spawn=InProcess(), probe=GOOD_PROBE)
    host.close()
    said = capsys.readouterr().err
    assert k.LIMIT_NOTICE in said and "sandbox-ai cannot see or limit" in said
    for readme in ("README.md", "README_DE.md"):
        assert "ssh-keygen -Y sign" in docs(readme)
    assert "sandbox-ai cannot see or limit what the agent does or" in docs("README.md").replace("\n  ", " ")


def test_the_image_must_have_ssh_agent_and_ssh_add_of_openssh_8_9_or_later(tmp_path):
    asked = []

    def probe(output, status=0):
        return lambda argv: (asked.append(argv), (status, output))[1]
    # ok: the probe runs in the image, offline, read-only, through the start's podman
    run = run_info(tmp_path, probe=probe("/usr/bin/ssh-agent\n/usr/bin/ssh-add\nOpenSSH_8.9p1 Ubuntu-3, OpenSSL 3.0\n"),
                   podman_command=lambda *args: ["podman", "--remote", "--url", "ssh://u@h", *args])
    assert k.check_openssh(run, "deploy") == (8, 9)
    argv = asked[0]
    assert argv[:5] == ["podman", "--remote", "--url", "ssh://u@h", "run"] and "--network=none" in argv
    assert "--entrypoint=/bin/sh" in argv and "localhost/claude-sandbox:latest" in argv
    assert k.check_openssh(run_info(tmp_path, probe=probe("OpenSSH_10.0p2, OpenSSL 3.5\n")), "deploy") == (10, 0)
    # too old: refused, with what is needed and the way out - never another agent instead
    with pytest.raises(ValueError, match=r"has OpenSSH 8\.4; the key container needs 8\.9 or later"):
        k.check_openssh(run_info(tmp_path, probe=probe("OpenSSH_8.4p1 Debian-5\n")), "deploy")
    # missing: the shell says so (command -v fails), or nothing prints a version
    with pytest.raises(ValueError, match="has no ssh-agent and ssh-add .OpenSSH 8.9 or later.*mode mcp"):
        k.check_openssh(run_info(tmp_path, probe=probe("", 1)), "deploy")
    with pytest.raises(ValueError, match="has no ssh-agent and ssh-add"):
        k.check_openssh(run_info(tmp_path, probe=probe("/usr/bin/ssh-agent\n")), "deploy")
    # Bubblewrap looks at this host
    bwrap = k.RunInfo("r", backend="bwrap", probe=probe("OpenSSH_9.2p1\n"))
    k.check_openssh(bwrap, "deploy")
    assert asked[-1][:2] == ["/bin/sh", "-c"]
    with pytest.raises(ValueError, match="this host has no ssh-agent"):
        k.check_openssh(k.RunInfo("r", backend="bwrap", probe=probe("", 127)), "deploy")


def test_an_image_without_a_recent_openssh_stops_the_start_before_a_container_or_the_key_goes_anywhere(tmp_path, short):
    host = Host()
    text, _ = fake_private_key()
    started = []
    run = run_info(tmp_path, state_dir=str(short / "state"), probe=lambda argv: (0, "OpenSSH_7.9p1\n"))
    with pytest.raises(ValueError, match="needs 8.9 or later"):
        k.prepare_agent_key(run, record(host), text.encode(), spawn=lambda *a: started.append(a))
    assert started == [] and not (short / "state").exists()


def test_the_launcher_has_the_hooks_and_the_environment_line():
    source = launcher_source()
    assert source.count("load_ssh_key_agent_module()") == 4
    assert 'env.update(getattr(a, "ssh_agent_env", None) or {})' in source


def test_the_refused_event_counts_as_denied_in_the_activity():
    spec = importlib.util.spec_from_file_location("activity_ssh_test", ROOT / "sandbox" / "activity.py")
    activity = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(activity)
    assert "ssh-refused" in activity.REFUSED_EVENTS


def test_approvals_words_the_question_and_keeps_its_answer_to_once():
    spec = importlib.util.spec_from_file_location("approvals_ssh_test", ROOT / "sandbox" / "approvals.py")
    approvals = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(approvals)
    question = {"id": "1-2-3", "kind": "ssh-sign", "key": "deploy", "hosts": ["host.example.org"],
                "hostkey": "SHA256:abc", "user": "USER"}
    text = approvals.what(question)
    assert "deploy" in text and "host.example.org" in text and "one signature" in text
    assert "ssh-sign" in approvals.PHONE_WORDS
    words, detail = approvals.phone_words(question)
    assert "SSH key" in words and "deploy" in detail and "host.example.org" in detail
