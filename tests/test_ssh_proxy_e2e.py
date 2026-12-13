"""The SSH proxy end to end: the real OpenSSH clients of this machine (ssh, scp, sftp) through the real proxy program to a test
upstream. They skip where asyncssh (the proxy image's library, sandbox/Containerfile.ssh) or the OpenSSH clients are absent."""
import json
import os
import pty
import select
import signal
import subprocess
import time

import pytest

from ssh_proxy_rig import Rig, available, b64, waits

pytestmark = pytest.mark.skipif(not available(), reason="needs asyncssh and the OpenSSH clients (ssh, scp, sftp, ssh-keygen)")


@pytest.fixture
def rig():
    found = Rig().start()
    yield found
    found.stop()


def test_exec_output_status_and_the_login_user(rig):
    done = rig.ssh("target", "echo hello-from-upstream; id -un | cat; exit 7")
    assert done.returncode == 7
    assert "hello-from-upstream" in done.stdout
    login = rig.of("login")[0]
    assert login["user"] == "tester" and login["target"] == f"127.0.0.1:{rig.up_port}"
    ok = rig.of("upstream-ok")[0]
    assert ok["legacy"] is False and ok["cipher"] == "chacha20-poly1305@openssh.com"


def test_the_agents_side_never_holds_the_key(rig):
    rig.ssh("target", "true")
    names = {path.name for path in (rig.dir / "client").iterdir()}
    assert names == {"config", "known_hosts"}


def test_a_stdin_stream_through_an_exec_is_git_over_ssh_shaped(rig):
    done = rig.run("ssh", "target", "cat > from-stdin.txt; wc -c < from-stdin.txt", input="abc" * 1000)
    assert done.stdout.strip() == "3000"
    assert (rig.jail / "from-stdin.txt").read_text() == "abc" * 1000


def test_an_exec_is_recorded_with_its_output_and_input(rig):
    rig.run("ssh", "target", "cat; echo done-out", input="typed-in\n")
    cast = rig.casts()[0]
    header, events = rig.cast_events(cast)
    assert header["version"] == 2 and header["command"] == "cat; echo done-out"
    assert header["sandbox_ai"]["kind"] == "exec" and header["sandbox_ai"]["user"] == "tester"
    assert [e for e in events if e[1] == "i"][0][2] == "typed-in\n"
    assert "done-out" in "".join(e[2] for e in events if e[1] == "o")
    start = rig.of("session-start")[0]
    assert start["kind"] == "exec" and start["command"] == "cat; echo done-out"
    end = rig.of("session-end")[0]
    assert end["status"] == 0 and end["bytes_in"] == 9


def test_secrets_in_what_is_typed_and_printed_are_not_redacted(rig):
    rig.run("ssh", "target", "cat; echo token=sk-ABCDEF0123456789abcdef", input="password=hunter2\n")
    text = rig.casts()[0].read_text()
    assert "hunter2" in text and "sk-ABCDEF0123456789abcdef" in text


def test_scp_in_sftp_mode_and_legacy_mode_both_directions(rig):
    source = rig.dir / "payload.bin"
    source.write_bytes(os.urandom(300_000))
    assert rig.run("scp", str(source), "target:up1.bin").returncode == 0
    assert rig.run("scp", "-O", str(source), "target:up2.bin").returncode == 0
    assert (rig.jail / "up1.bin").read_bytes() == source.read_bytes() == (rig.jail / "up2.bin").read_bytes()
    for flag in ([], ["-O"]):
        out = rig.dir / f"down{len(flag)}.bin"
        assert rig.run("scp", *flag, "target:up1.bin", str(out)).returncode == 0
        assert out.read_bytes() == source.read_bytes()
    files = rig.of("sftp-file")
    assert {(f["path"].split("/")[-1], f["direction"]) for f in files} >= {("up1.bin", "upload"), ("up2.bin", "upload"),
                                                                             ("up1.bin", "download")}
    # aggregated per file: one event per file, never one per chunk
    assert len([f for f in files if f["path"].endswith("up1.bin") and f["direction"] == "upload"]) == 1
    assert [f["bytes"] for f in files if f["path"].endswith("up2.bin")] == [300_000]
    assert not rig.of("sftp-chunk")


def test_scp_recursive_and_sftp_batch(rig):
    folder = rig.dir / "tree"
    (folder / "sub").mkdir(parents=True)
    (folder / "a.txt").write_text("a")
    (folder / "sub" / "b.txt").write_text("b")
    assert rig.run("scp", "-r", str(folder), "target:tree").returncode == 0
    assert (rig.jail / "tree" / "sub" / "b.txt").read_text() == "b"
    batch = rig.dir / "batch"
    batch.write_text("mkdir d1\nput %s d1/x\nls d1\nrename d1/x d1/y\nrm d1/y\nrmdir d1\nget tree/a.txt %s\n"
                     % (folder / "a.txt", rig.dir / "got.txt"))
    done = rig.run("sftp", "-b", str(batch), "target")
    assert done.returncode == 0, done.stderr
    assert (rig.dir / "got.txt").read_text() == "a"
    ops = {e["op"] for e in rig.of("sftp-op")}
    assert {"mkdir", "listdir", "rename", "remove", "rmdir"} <= ops
    assert "sftp" in {e["kind"] for e in rig.of("session-start")}


def test_an_interactive_shell_is_recorded_typed_input_and_output(rig):
    pid, fd = pty.fork()
    if pid == 0:
        os.environ["SANDBOX_AI_TEST_REAL_SSH"] = "1"; os.execvp("ssh", ["ssh", *rig.cfg, "-tt", "target"])
    out = b""

    def pump(seconds):
        nonlocal out
        end = time.time() + seconds
        while time.time() < end:
            if select.select([fd], [], [], 0.1)[0]:
                try:
                    out += os.read(fd, 65536)
                except OSError:
                    return
    pump(1.5)
    for line in ("echo typed-in-session $((6*7))\n", "exit\n"):
        os.write(fd, line.encode())
        pump(1.0)
    os.waitpid(pid, 0)
    assert b"typed-in-session 42" in out
    header, events = rig.cast_events(rig.casts()[0])
    assert header["sandbox_ai"]["kind"] == "shell" and header["sandbox_ai"]["pty"] is True
    typed = "".join(e[2] for e in events if e[1] == "i")
    shown = "".join(e[2] for e in events if e[1] == "o")
    assert "echo typed-in-session $((6*7))" in typed and "typed-in-session 42" in shown
    assert rig.of("session-start")[0]["kind"] == "shell"


def test_the_negotiation_is_modern(rig):
    done = rig.ssh("-vv", "target", "true")
    text = done.stderr
    assert "kex: algorithm: curve25519-sha256" in text or "mlkem768x25519-sha256" in text
    assert "chacha20-poly1305@openssh.com" in text
    # a client that knows only legacy crypto cannot connect
    for option in ("-oKexAlgorithms=diffie-hellman-group14-sha1", "-oCiphers=aes128-cbc", "-oHostKeyAlgorithms=ssh-rsa"):
        assert rig.ssh(option, "target", "true").returncode != 0


def test_an_unknown_subsystem_is_refused(rig):
    done = rig.ssh("-s", "target", "netconf")
    assert done.returncode != 0
    assert rig.of("refused")[0]["subsystem"] == "netconf"


def test_a_failing_upstream_is_a_failing_login(tmp_path):
    found = Rig(pin=False).start()    # no pinned host key and no way to ask: not trusted
    try:
        done = found.ssh("target", "true")
        assert done.returncode != 0
        failed = found.of("upstream-failed")
        assert failed and "not pinned" in failed[0]["error"]
    finally:
        found.stop()


def test_the_files_sandbox_ai_writes_for_the_agent_and_its_host_key_work_with_the_real_ssh_and_scp(tmp_path):
    """What the launcher puts into the agent's sandbox (ssh_proxy.agent_config, agent_known_hosts) and the per-run host key it makes
    in pure Python (ssh_proxy.host_key, the proxy's own key here): plain `ssh HOST` and `scp` by the target's own name, nothing else."""
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("ssh_proxy_for_e2e", Path(__file__).resolve().parents[1] / "sandbox" / "ssh_proxy.py")
    proxy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(proxy)
    rig = Rig()
    try:
        private, public = proxy.host_key()
        (rig.dir / "keys" / "proxy_host").write_text(private)
        entries = [{"host": "127.0.0.1", "listen": rig.proxy_port, "user": "tester"}]
        known = rig.dir / "client" / "ssh_known_hosts"
        (rig.dir / "client" / "config").write_text(proxy.agent_config(entries).replace("/etc/ssh/ssh_known_hosts", str(known)))
        known.write_text(proxy.agent_known_hosts(entries, public))
        rig.start()
        done = rig.ssh("127.0.0.1", "echo by-its-own-name; id -un")
        assert done.returncode == 0 and "by-its-own-name" in done.stdout, done.stderr
        source = rig.dir / "f.txt"
        source.write_text("scp-by-name")
        assert rig.run("scp", str(source), "127.0.0.1:g.txt").returncode == 0
        assert (rig.jail / "g.txt").read_text() == "scp-by-name"
        # a host key that is not the one of this run is refused by the agent's ssh (strict checking)
        known.write_text(proxy.agent_known_hosts(entries, proxy.host_key()[1]))
        assert rig.ssh("127.0.0.1", "true").returncode != 0
    finally:
        rig.stop()


def test_several_sessions_at_once_each_its_own_recording_and_one_connection_can_carry_several(rig):
    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        results = list(pool.map(lambda n: rig.ssh("target", f"sleep 0.3; echo number-{n}"), range(5)))
    assert all(done.returncode == 0 for done in results) and {f"number-{n}" for n in range(5)} == {
        done.stdout.strip() for done in results}
    assert len(rig.casts()) == 5 and len({e["session"] for e in rig.of("session-start")}) == 5
    # ControlMaster: one connection, two sessions
    control = rig.dir / "cm.sock"
    options = ["-o", "ControlMaster=auto", "-o", f"ControlPath={control}", "-o", "ControlPersist=5"]
    assert rig.ssh(*options, "target", "echo first").stdout.strip() == "first"
    assert rig.ssh(*options, "target", "echo second").stdout.strip() == "second"
    rig.ssh(*options, "-O", "exit", "target")
    by_connection = {}
    for event in rig.of("session-start"):
        by_connection.setdefault(event["conn"], []).append(event.get("command"))
    assert any(commands == ["echo first", "echo second"] for commands in by_connection.values())


def test_the_proxy_ending_ends_the_agents_sessions_and_the_recordings_say_so(rig):
    import signal
    process = subprocess.Popen(["ssh", *rig.cfg, "target", "sleep 30"], env={**os.environ, "SANDBOX_AI_TEST_REAL_SSH": "1"})
    waits(lambda: rig.of("session-start"), 10, "the session")
    rig.proxy.send_signal(signal.SIGTERM)
    assert process.wait(timeout=15) != 0
    waits(lambda: rig.of("proxy-end"), 10, "the proxy's end")
    assert rig.of("session-end")[-1]["reason"] in ("the proxy ended", "the connection ended")
