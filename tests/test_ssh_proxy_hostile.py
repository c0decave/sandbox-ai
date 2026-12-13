"""The SSH proxy against an agent that is hostile (review 0.2.78 B): the agent's SFTP reaches only the TARGET (never the proxy
container's own files: its recordings, the control socket's folder, the questions), no request makes the proxy hold what it cannot,
a flood of connections or sessions or questions is bounded, and the questions are asked once. Real proxy process, asyncssh as the
hostile client (what OpenSSH's own clients never send), the real OpenSSH `ssh` for the rest."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import threading
import time

import pytest

from ssh_proxy_rig import Rig, available, waits
from test_ssh_proxy_live import answerer

pytestmark = pytest.mark.skipif(not available(), reason="needs asyncssh and the OpenSSH clients (ssh, scp, sftp, ssh-keygen)")


@pytest.fixture
def rig():
    found = Rig().start()
    yield found
    found.stop()


def agent(rig, work):
    """WORK(sftp) run as the hostile agent: an SFTP session on the proxy with no login (the proxy has none)."""
    import asyncssh

    async def go():
        async with asyncssh.connect("127.0.0.1", rig.proxy_port, username="tester", known_hosts=None, client_keys=None,
                                    password=None, preferred_auth="none") as connection:
            async with connection.start_sftp_client() as sftp:
                return await work(sftp)
    return asyncio.run(go())


def rss_peak(pid):
    for line in open(f"/proc/{pid}/status"):
        if line.startswith("VmHWM"):
            return int(line.split()[1]) * 1024


# --- SFTP: what the extensions of the server reach ---------------------------------------------------------------------

def test_a_hard_link_or_an_attribute_change_never_touches_the_proxys_own_files(rig):
    """hardlink@openssh.com and lsetstat@openssh.com were served by asyncssh's base class from the proxy container's own file
    system: a link of the events file under the name of a future recording made that recording's start truncate the events file;
    an lsetstat changed the mode of the recordings. They go to the target (or are refused), like every other operation."""
    import asyncssh
    events, future = rig.dir / "rec" / "events.jsonl", rig.dir / "rec" / "s0009.cast"
    before = events.stat().st_mode

    async def work(sftp):
        results = {}
        for name, call in (("link", lambda: sftp.link(str(events), str(future))),
                           ("lsetstat", lambda: sftp.setstat(str(events), asyncssh.SFTPAttrs(permissions=0o444),
                                                             follow_symlinks=False))):
            try:
                await call()
                results[name] = "ok"
            except asyncssh.Error as exc:
                results[name] = type(exc).__name__
        return results
    done = agent(rig, work)
    assert not future.exists(), f"the agent made a name in the proxy's own recordings: {done}"
    assert events.stat().st_mode == before, f"the agent changed the mode of the events file: {done}"
    assert [e["op"] for e in rig.of("sftp-op") if e["op"] in ("link", "lsetstat")] == ["link", "lsetstat"]   # (recorded as every operation)


def test_a_link_through_the_proxy_is_made_on_the_target(rig):
    """The same two calls, inside what the target lets the agent reach: they work there (a hard link on the target)."""
    (rig.jail / "orig.txt").write_text("hello")

    async def work(sftp):
        await sftp.link("/orig.txt", "/linked.txt")
        return await sftp.stat("/linked.txt")
    assert agent(rig, work).size == 5
    assert (rig.jail / "linked.txt").read_text() == "hello"
    assert (rig.jail / "linked.txt").stat().st_ino == (rig.jail / "orig.txt").stat().st_ino


def test_a_read_request_of_four_gigabytes_is_answered_with_a_bounded_piece(rig):
    """One FXP_READ with the length 0xFFFFFFFF made the proxy read the whole file into memory (five times over: a 200 MiB file
    took a gigabyte of the proxy's 512 MiB). A server may answer with less; it never holds more than a piece."""
    with open(rig.jail / "big.bin", "wb") as stream:
        stream.truncate(200 << 20)
    before = rss_peak(rig.proxy.pid)

    async def work(sftp):
        handle = await sftp.open("/big.bin", "rb")
        data, _ = await sftp._handler.read(handle.handle, 0, 0xFFFFFFFF)
        return len(data)
    got = agent(rig, work)
    assert 0 < got <= 4 << 20
    assert rss_peak(rig.proxy.pid) - before < 100 << 20


# --- floods ---------------------------------------------------------------------------------------------------------------

def test_more_recordings_than_the_cap_are_counted_not_made():
    """Each session made a file (and its inode) of its own: an agent that opens sessions in a loop filled the disk behind the log
    directory with files of 300 bytes. The cap (max_casts of the configuration; 5000 as built) is said once; the sessions go on."""
    found = Rig()
    found.config["max_casts"] = 2
    found.start()
    try:
        for _ in range(4):
            assert "x" in found.ssh("target", "echo x").stdout
        assert len(found.casts()) == 2
        capped = [e for e in found.of("recording-capped") if e.get("what") == "casts"]
        assert len(capped) == 1 and capped[0]["cap"] == 2
        assert len(found.of("session-start")) == 4 and len(found.of("session-end")) == 4
    finally:
        found.stop()


def test_connections_over_the_cap_are_refused_and_the_others_go_on():
    found = Rig()
    found.config["max_connections"] = 2
    found.start()
    held = []
    try:
        env = {**os.environ, "SANDBOX_AI_TEST_REAL_SSH": "1"}
        for _ in range(2):
            held.append(subprocess.Popen(["ssh", *found.cfg, "target", "sleep 8"], env=env, stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE))
        waits(lambda: len(found.of("upstream-ok")) == 2, 20, "two connections")
        third = found.ssh("target", "echo three")
        assert third.returncode != 0 and "three" not in third.stdout
        assert [e for e in found.of("refused") if e.get("what") == "connection"]
        for process in held:
            process.kill()
        waits(lambda: len(found.of("connection-end")) >= 3, 20, "the connections' ends")
        assert "again" in found.ssh("target", "echo again").stdout
    finally:
        for process in held:
            process.kill()
            process.wait()
        found.stop()


# --- the questions: one at a time, and a refusal is remembered -------------------------------------------------------------

def questions(folder):
    return [json.loads(path.read_text()) for path in sorted(Path(folder).glob("*.json")) if not path.name.startswith(".")]


def test_a_burst_of_connections_to_an_unpinned_host_asks_one_question(tmp_path):
    """Every connection asked its own question about the same host key: an agent that connects a thousand times put a thousand
    questions in front of the human. One question per host at a time; the connections wait for its answer."""
    folder = tmp_path / "ap"
    folder.mkdir()
    found = Rig(pin=False, approvals=folder).start()
    env = {**os.environ, "SANDBOX_AI_TEST_REAL_SSH": "1"}
    clients = []
    try:
        for _ in range(8):
            clients.append(subprocess.Popen(["ssh", *found.cfg, "target", "true"], env=env, stdout=subprocess.PIPE,
                                            stderr=subprocess.PIPE))
        waits(lambda: len(found.of("login")) == 8, 20, "eight logins")
        time.sleep(1.5)
        assert len([q for q in questions(folder) if q["kind"] == "ssh-pin-host"]) == 1
    finally:
        for process in clients:
            process.kill()
            process.wait()
        found.stop()


def test_a_refused_host_key_is_not_asked_again_at_once(tmp_path):
    folder = tmp_path / "ap"
    folder.mkdir()
    answers = answerer(folder, "deny")
    found = Rig(pin=False, approvals=folder).start()
    try:
        for _ in range(3):
            assert found.ssh("target", "true").returncode != 0
    finally:
        answers.stop.set()
        found.stop()
    assert len([q for q in answers.seen if q["kind"] == "ssh-pin-host"]) == 1


def test_a_burst_of_connections_to_a_legacy_host_asks_one_question(tmp_path):
    folder = tmp_path / "ap"
    folder.mkdir()
    found = Rig(legacy=True, approvals=folder).start()
    env = {**os.environ, "SANDBOX_AI_TEST_REAL_SSH": "1"}
    clients = []
    try:
        for _ in range(6):
            clients.append(subprocess.Popen(["ssh", *found.cfg, "target", "true"], env=env, stdout=subprocess.PIPE,
                                            stderr=subprocess.PIPE))
        waits(lambda: len(found.of("login")) == 6, 20, "six logins")
        time.sleep(2.0)
        assert len([q for q in questions(folder) if q["kind"] == "ssh-legacy-crypto"]) == 1
    finally:
        for process in clients:
            process.kill()
            process.wait()
        found.stop()


def test_the_sessions_kept_in_memory_are_bounded():
    """Every session is a record in memory (the control socket lists them): an agent that opens a million would hold the
    proxy's 512 MiB. The oldest ended ones are let go (they stay in events.jsonl), the live ones never."""
    import importlib.util
    from pathlib import Path as P
    spec = importlib.util.spec_from_file_location("ssh_proxy_server_under_test",
                                                  P(__file__).resolve().parents[1] / "sandbox" / "ssh_proxy_server.py")
    server = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(server)
    import tempfile
    with tempfile.TemporaryDirectory() as directory:
        records = server.Records(directory, run="r", key="k")
        records.max_sessions = 5
        live = server.Session(records, "shell", "c1", "u", "t", "p")
        for _ in range(20):
            done = server.Session(records, "exec", "c1", "u", "t", "p")
            done.finish(0)
        assert len(records.sessions) <= 6 and live.id in records.sessions and live.ended is None
        records.close()


# --- what the agent (or the target) prints cannot make the human's views lose events -----------------------------------------

def test_a_line_separator_in_what_a_session_printed_does_not_cut_its_recording(rig):
    """json.dumps leaves U+2028, U+2029 and U+0085 as they are, and str.splitlines() cuts a line at each of them: the event that
    held one was dropped from the replay, the watch's backlog and the session list (a command or an output could hide itself)."""
    import importlib.util
    import socket
    spec = importlib.util.spec_from_file_location("ssh_proxy_for_separators",
                                                  Path(__file__).resolve().parents[1] / "sandbox" / "ssh_proxy.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    rig.ssh("target", "printf 'before\\342\\200\\250inside\\302\\205after\\342\\200\\251end\\n'")
    header, events = cli.cast_events(rig.casts()[0])
    shown = "".join(e[2] for e in events if e[1] == "o")
    assert "before\u2028inside\u0085after\u2029end" in shown, events
    rig.ssh("target", "echo ok  # \u2028 hidden \u0085 command")
    sessions = cli.sessions_of(rig.dir / "rec")
    assert [s["id"] for s in sessions] == ["s0001", "s0002"] and "hidden" in sessions[1]["command"] and "command" in sessions[1]["command"]
    # the live view: the proxy's own watch (its backlog is read from the recording)
    connection = socket.socket(socket.AF_UNIX)
    connection.settimeout(10)
    connection.connect(str(rig.dir / "ctl" / "ctl.sock"))
    connection.sendall(json.dumps({"op": "watch", "session": "s0001"}).encode() + b"\n")
    received = b""
    while True:
        part = connection.recv(65536)
        if not part:
            break
        received += part
    connection.close()
    texts = "".join(item["event"][2] for item in map(json.loads, received.splitlines())
                    if "event" in item and item["event"][1] == "o")
    assert "before\u2028inside\u0085after\u2029end" in texts
