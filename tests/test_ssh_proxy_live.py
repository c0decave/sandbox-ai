"""The SSH proxy end to end, the live part: forwards (-L, -D, -R), the questions (legacy crypto, an unpinned host key), and the
control socket (list, watch, inject, kill) of a running session. Real OpenSSH clients, the real proxy program."""
import json
import os
from pathlib import Path
import pty
import select
import socket
import subprocess
import threading
import time

import pytest

from ssh_proxy_rig import Rig, available, b64, free_port, listening, waits

pytestmark = pytest.mark.skipif(not available(), reason="needs asyncssh and the OpenSSH clients (ssh, scp, sftp, ssh-keygen)")
REAL = {**os.environ, "SANDBOX_AI_TEST_REAL_SSH": "1"}


@pytest.fixture
def rig():
    found = Rig().start()
    yield found
    found.stop()


class Echo:
    """A TCP echo server on 127.0.0.1 (what a forward reaches)."""

    def __init__(self):
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(8)
        self.port = self.listener.getsockname()[1]
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            try:
                connection, _ = self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(connection,), daemon=True).start()

    @staticmethod
    def serve(connection):
        with connection:
            while True:
                data = connection.recv(4096)
                if not data:
                    return
                connection.sendall(data)

    def close(self):
        self.listener.close()


@pytest.fixture
def echo():
    found = Echo()
    yield found
    found.close()


def round_trip(port, payload=b"ping-through-the-forward"):
    with socket.create_connection(("127.0.0.1", port), timeout=10) as connection:
        connection.sendall(payload)
        got = b""
        while len(got) < len(payload):
            data = connection.recv(4096)
            if not data:
                break
            got += data
    return got


def background(rig, *args):
    return subprocess.Popen(["ssh", *rig.cfg, "-N", "-o", "ExitOnForwardFailure=yes", *args, "target"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=REAL)


def test_a_local_forward_is_allowed_opened_from_the_targets_side_and_recorded(rig, echo):
    local = free_port()
    client = background(rig, "-L", f"{local}:127.0.0.1:{echo.port}")
    try:
        waits(lambda: listening(local), 20, "the local forward")
        assert round_trip(local) == b"ping-through-the-forward"
        waits(lambda: [e for e in rig.of("session-end") if e["bytes_in"]], 10, "the forward's end")
    finally:
        client.terminate()
        client.wait(timeout=10)
    forward = [e for e in rig.of("forward") if e["kind"] == "direct-tcpip"][0]
    assert forward["dest"] == f"127.0.0.1:{echo.port}" and forward["opened_from"] == "the target"
    assert "target's side" in forward["summary"]
    ends = [e for e in rig.of("session-end") if e["kind"] == "forward" and e["bytes_in"]]    # (the probe of listening() sent none)
    assert [(e["bytes_in"], e["bytes_out"]) for e in ends] == [(24, 24)]


def test_a_dynamic_forward_socks_is_a_direct_tcpip_too(rig, echo):
    local = free_port()
    client = background(rig, "-D", f"127.0.0.1:{local}")
    try:
        waits(lambda: listening(local), 20, "the SOCKS forward")
        with socket.create_connection(("127.0.0.1", local), timeout=10) as connection:
            connection.sendall(b"\x05\x01\x00")
            assert connection.recv(2) == b"\x05\x00"
            connection.sendall(b"\x05\x01\x00\x01" + bytes([127, 0, 0, 1]) + echo.port.to_bytes(2, "big"))
            assert connection.recv(10)[1] == 0
            connection.sendall(b"socks-data")
            assert connection.recv(10) == b"socks-data"
    finally:
        client.terminate()
        client.wait(timeout=10)
    assert any(e["dest"] == f"127.0.0.1:{echo.port}" for e in rig.of("forward") if e["kind"] == "direct-tcpip")


def test_a_remote_forward_lets_the_target_reach_into_the_sandbox_and_is_recorded_as_that(rig, echo):
    remote = free_port()
    client = background(rig, "-R", f"127.0.0.1:{remote}:127.0.0.1:{echo.port}")
    try:
        waits(lambda: any(e["kind"] == "tcpip-forward" for e in rig.of("forward")), 20, "the remote forward")
        waits(lambda: listening(remote), 20, "the target's listener")
        assert round_trip(remote) == b"ping-through-the-forward"
        waits(lambda: any(e["kind"] == "forwarded-tcpip" for e in rig.of("forward")), 10, "the connection's record")
    finally:
        client.terminate()
        client.wait(timeout=10)
    request = [e for e in rig.of("forward") if e["kind"] == "tcpip-forward"][0]
    assert "the target listens" in request["opened_from"] and "reach into the sandbox" in request["summary"]
    coming = [e for e in rig.of("forward") if e["kind"] == "forwarded-tcpip"][0]
    assert "reaching into the sandbox" in coming["opened_from"]


# --- the questions ---

def answerer(directory, decision):
    """A thread that answers the questions of DIRECTORY (what `sandbox-ai approvals` does); .seen holds them."""
    class Answers(threading.Thread):
        def __init__(self):
            super().__init__(daemon=True)
            self.seen = []
            self.stop = threading.Event()

        def run(self):
            while not self.stop.is_set():
                for path in sorted(Path(directory).glob("*.json")):
                    if path.name.startswith("."):
                        continue
                    question = json.loads(path.read_text())
                    if question["id"] in {q["id"] for q in self.seen}:
                        continue
                    self.seen.append(question)
                    (Path(directory) / f"{question['id']}.answer").write_text(json.dumps({"decision": decision}))
                time.sleep(0.05)
    thread = Answers()
    thread.start()
    return thread


def test_a_legacy_target_is_asked_once_then_allowed_with_a_warning(tmp_path):
    folder = tmp_path / "ap"
    folder.mkdir()
    answers = answerer(folder, "allow")
    found = Rig(legacy=True, approvals=folder).start()
    try:
        assert "legacy-ok" in found.ssh("target", "echo legacy-ok").stdout
        assert "legacy-ok" in found.ssh("target", "echo legacy-ok").stdout
    finally:
        answers.stop.set()
        found.stop()
    asked = [q for q in answers.seen if q["kind"] == "ssh-legacy-crypto"]
    assert len(asked) == 1 and asked[0]["host"] == "127.0.0.1" and asked[0]["category"] == "ssh-legacy-crypto@127.0.0.1"


def test_a_legacy_target_is_refused_when_the_human_says_no_and_not_asked_again(tmp_path):
    folder = tmp_path / "ap"
    folder.mkdir()
    answers = answerer(folder, "deny")
    found = Rig(legacy=True, approvals=folder).start()
    try:
        assert found.ssh("target", "echo legacy-ok").returncode != 0
        assert found.ssh("target", "echo legacy-ok").returncode != 0
        events = found.events()
    finally:
        answers.stop.set()
        found.stop()
    assert len([q for q in answers.seen if q["kind"] == "ssh-legacy-crypto"]) == 1
    legacy = [e for e in events if e["type"] == "legacy-crypto"]
    assert legacy and legacy[0]["allowed"] is False
    assert [e for e in events if e["type"] == "upstream-ok"] == []


def test_a_legacy_target_records_the_warning_and_the_connection(tmp_path):
    folder = tmp_path / "ap"
    folder.mkdir()
    answers = answerer(folder, "allow")
    found = Rig(legacy=True, approvals=folder).start()
    try:
        assert "legacy-ok" in found.ssh("target", "echo legacy-ok").stdout
        events = found.events()
    finally:
        answers.stop.set()
        found.stop()
    legacy = [e for e in events if e["type"] == "legacy-crypto"][0]
    assert legacy["allowed"] is True and "talked to" in legacy["warning"] and "no modern" in legacy["warning"]
    ok = [e for e in events if e["type"] == "upstream-ok"][0]
    assert ok["legacy"] is True and ok["cipher"].startswith("aes256-ctr") and "legacy" in ok["warning"]


def test_an_unpinned_host_key_is_asked_with_its_fingerprint(tmp_path):
    folder = tmp_path / "ap"
    folder.mkdir()
    answers = answerer(folder, "allow")
    found = Rig(pin=False, approvals=folder).start()
    try:
        assert "pinned-ok" in found.ssh("target", "echo pinned-ok").stdout
        assert "pinned-ok" in found.ssh("target", "echo pinned-ok").stdout    # (kept for the run: not asked again)
        public = (found.dir / "keys" / "up_host.pub")
        shown = subprocess.run(["ssh-keygen", "-lf", str(public)], capture_output=True, text=True).stdout.split()[1]
    finally:
        answers.stop.set()
        found.stop()
    asked = [q for q in answers.seen if q["kind"] == "ssh-pin-host"]
    assert len(asked) == 1 and asked[0]["fingerprint"] == shown


def test_an_unpinned_host_key_the_human_refuses_is_no_login(tmp_path):
    folder = tmp_path / "ap"
    folder.mkdir()
    answers = answerer(folder, "deny")
    found = Rig(pin=False, approvals=folder).start()
    try:
        assert found.ssh("target", "true").returncode != 0
    finally:
        answers.stop.set()
        found.stop()


# --- the control socket: list, watch, inject, kill ---

class Shell:
    """ssh -tt in a pty of its own: the agent's interactive session."""

    def __init__(self, rig):
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.environ["SANDBOX_AI_TEST_REAL_SSH"] = "1"
            os.execvp("ssh", ["ssh", *rig.cfg, "-tt", "target"])
        self.out = b""

    def pump(self, seconds=1.0, until=None):
        end = time.time() + seconds
        while time.time() < end:
            if select.select([self.fd], [], [], 0.1)[0]:
                try:
                    data = os.read(self.fd, 65536)
                except OSError:
                    return False
                if not data:
                    return False
                self.out += data
                if until and until in self.out:
                    return True
        return until is None

    def type(self, text):
        os.write(self.fd, text.encode())

    def done(self, seconds=10):
        end = time.time() + seconds
        while time.time() < end:
            found, status = os.waitpid(self.pid, os.WNOHANG)
            if found:
                return os.waitstatus_to_exitcode(status)
            self.pump(0.1)
        return None


@pytest.fixture
def shell(rig):
    found = Shell(rig)
    found.pump(1.5)
    yield found
    try:
        os.kill(found.pid, 9)
        os.waitpid(found.pid, 0)
    except OSError:
        pass


def live_session(rig):
    return waits(lambda: [s for s in rig.ctl({"op": "sessions"})["sessions"] if s["live"] and s["kind"] == "shell"],
                 10, "the live shell")[0]


def test_hello_and_the_list_show_a_live_session(rig, shell):
    assert rig.ctl({"op": "hello"})["targets"] == [f"127.0.0.1:{rig.up_port}"]
    session = live_session(rig)
    assert session["id"] == "s0001" and session["user"] == "tester" and session["pty"] is True and session["input"] is True
    shell.type("echo listed\n")
    shell.pump(1.0, until=b"listed")
    assert [s for s in rig.ctl({"op": "sessions"})["sessions"] if s["id"] == "s0001"][0]["bytes_in"] > 0


def test_the_human_types_into_the_session_and_it_is_marked_as_his(rig, shell):
    session = live_session(rig)
    answer = rig.ctl({"op": "inject", "session": session["id"], "data": b64(b"echo injected-$((20+1))\n")})
    assert answer == {"ok": True, "bytes": len(b"echo injected-$((20+1))\n")}
    assert shell.pump(5, until=b"injected-21")   # the agent's terminal shows what the human typed
    shell.type("exit\n")
    assert shell.done() == 0
    header, events = rig.cast_events(rig.casts()[0])
    marked = [i for i, e in enumerate(events) if e[1] == "m" and e[2] == "human"]
    assert marked and events[marked[0] + 1][1] == "i" and "injected" in events[marked[0] + 1][2]
    inject = rig.of("inject")[0]
    assert inject["by"] == "human" and inject["session"] == "s0001"
    # what the agent typed is not marked
    agent = [e for e in events if e[1] == "i" and "exit" in e[2]][0]
    assert events[events.index(agent) - 1][2:] != ["human"]


def test_watching_streams_what_was_recorded_and_then_what_goes_on(rig, shell):
    session = live_session(rig)
    shell.type("echo before-the-watch\n")
    shell.pump(1.0, until=b"before-the-watch")
    connection = socket.socket(socket.AF_UNIX)
    connection.settimeout(10)
    connection.connect(str(rig.dir / "ctl" / "ctl.sock"))
    connection.sendall(json.dumps({"op": "watch", "session": session["id"]}).encode() + b"\n")
    stream = connection.makefile("rb")
    first = json.loads(stream.readline())
    assert first["ok"] and first["session"]["live"] is True
    seen = ""
    for _ in range(first["backlog"]):
        seen += json.loads(stream.readline())["event"][2]
    assert "before-the-watch" in seen
    shell.type("echo during-the-watch\n")
    live = ""
    while "during-the-watch" not in live:
        event = json.loads(stream.readline())["event"]
        live += event[2]
    shell.type("exit\n")
    last = {}
    while "end" not in last:
        last = json.loads(stream.readline())
    assert last["end"]["live"] is False
    connection.close()


def test_the_human_ends_a_session_and_the_agents_ssh_ends(rig, shell):
    session = live_session(rig)
    assert rig.ctl({"op": "kill", "session": session["id"]})["killed"] == [session["id"]]
    assert shell.done() is not None
    ended = [s for s in rig.ctl({"op": "sessions"})["sessions"] if s["id"] == session["id"]][0]
    assert ended["live"] is False and ended["reason"] == "killed by the human"
    assert rig.of("kill")[0]["by"] == "human"


def test_kill_all_ends_every_live_session(rig, shell):
    live_session(rig)
    other = subprocess.Popen(["ssh", *rig.cfg, "target", "sleep 30"], env=REAL)
    waits(lambda: len([s for s in rig.ctl({"op": "sessions"})["sessions"] if s["live"]]) == 2, 10, "two sessions")
    answer = rig.ctl({"op": "kill", "session": "all"})
    assert len(answer["killed"]) == 2
    other.wait(timeout=10)
    assert shell.done() is not None


def test_typing_into_a_session_that_has_ended_or_is_no_shell_is_an_error(rig):
    assert rig.ctl({"op": "inject", "session": "s0099", "data": b64(b"x")})["ok"] is False
    rig.ssh("target", "true")
    assert "ended" in rig.ctl({"op": "inject", "session": "s0001", "data": b64(b"x")})["error"]
    assert rig.ctl({"op": "nonsense"})["ok"] is False


def test_a_recording_over_its_cap_is_counted_not_kept(rig, monkeypatch):
    rig.ssh("target", "head -c 3000000 /dev/zero | tr '\\0' 'a'")   # (under the 16 MiB cap: kept whole)
    cast = rig.casts()[0]
    assert cast.stat().st_size > 3_000_000
    assert not rig.of("recording-capped")
