"""A fake tor's control socket for the tests of the Tor status: a small Unix-socket server that speaks tor's control
protocol (AUTHENTICATE, GETINFO with the keys the status reads, SIGNAL NEWNYM, QUIT) with replies shaped as tor's own
(control-spec: "250-key=value", "250+key=" data blocks ended by a line with one dot, "552 Unrecognized key").
What it answers is its STATE; every command it got is in .commands. No tor, no network: nothing leaves this machine."""
import os
from pathlib import Path
import socket
import threading

FP_GUARD = "A" * 40
FP_MIDDLE = "B" * 40
FP_EXIT = "C" * 40


def default_state():
    return {
        "version": "0.4.8.12 (git-0123456789ab)",
        "bootstrap": 'NOTICE BOOTSTRAP PROGRESS=100 TAG=done SUMMARY="Done"',
        "established": "1",
        "circuits": [
            f"11 BUILT ${FP_GUARD}~Guardian,${FP_MIDDLE}=Middleman,${FP_EXIT}~Exiter BUILD_FLAGS=NEED_CAPACITY "
            "PURPOSE=GENERAL TIME_CREATED=2026-11-29T10:00:00.000000",
            f"12 BUILT ${FP_GUARD}~Guardian,${FP_MIDDLE}=Middleman,${FP_EXIT}~Exiter BUILD_FLAGS=IS_INTERNAL,NEED_CAPACITY "
            "PURPOSE=HS_CLIENT_INTRO TIME_CREATED=2026-11-29T10:01:00.000000",
            "13 LAUNCHED BUILD_FLAGS=NEED_CAPACITY PURPOSE=GENERAL TIME_CREATED=2026-11-29T10:02:00.000000",
        ],
        "streams": ["21 SUCCEEDED 11 198.51.100.9:443", "22 SUCCEEDED 11 example.org:443", "23 NEW 0 192.0.2.4:80"],
        "relays": {FP_GUARD: ("Guardian", "203.0.113.10", "Fast Guard Running Stable V2Dir Valid"),
                   FP_MIDDLE: ("Middleman", "203.0.113.20", "Fast Running Stable Valid"),
                   FP_EXIT: ("Exiter", "203.0.113.30", "Exit Fast Running Valid")},
        "countries": {"203.0.113.10": "de", "203.0.113.20": "nl", "203.0.113.30": "??"},
        "traffic": {"read": 123456, "written": 7890},
        "newnym_wait": 0,
        "authenticate": True,   # False: tor wants a password (515)
    }


class FakeTorControl:
    """Serves tor's control protocol on the Unix socket PATH in a thread. STATE: see default_state."""

    def __init__(self, path, state=None):
        self.path, self.state = str(path), {**default_state(), **(state or {})}
        self.commands, self.stop = [], threading.Event()
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(self.path)
        os.chmod(self.path, 0o600)
        self.server.listen(8)
        self.server.settimeout(0.2)
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def close(self):
        self.stop.set()
        self.thread.join(timeout=3)
        self.server.close()
        try:
            os.unlink(self.path)
        except OSError:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def serve(self):
        while not self.stop.is_set():
            try:
                conn, _ = self.server.accept()
            except (TimeoutError, OSError):
                continue
            threading.Thread(target=self.talk, args=(conn,), daemon=True).start()

    def talk(self, conn):
        reader = conn.makefile("rb")
        with conn, reader:
            while True:
                raw = reader.readline()
                if not raw:
                    return
                line = raw.decode().rstrip("\r\n")
                self.commands.append(line)
                reply, done = self.answer(line)
                conn.sendall(reply.encode())
                if done:
                    return

    def block(self, key, lines):
        if not lines:
            return f"250-{key}=\r\n250 OK\r\n"
        return f"250+{key}=\r\n" + "".join(f"{line}\r\n" for line in lines) + ".\r\n250 OK\r\n"

    def answer(self, line):
        state = self.state
        if line == "AUTHENTICATE":
            return ("250 OK\r\n" if state["authenticate"] else "515 Authentication failed: Password did not match\r\n"), \
                not state["authenticate"]
        if line == "QUIT":
            return "250 closing connection\r\n", True
        if line == "SIGNAL NEWNYM":
            state["newnyms"] = state.get("newnyms", 0) + 1
            return "250 OK\r\n", False
        if not line.startswith("GETINFO "):
            return f"510 Unrecognized command \"{line.split()[0]}\"\r\n", False
        key = line[len("GETINFO "):]
        if key == "version":
            return f"250-version={state['version']}\r\n250 OK\r\n", False
        if key == "status/bootstrap-phase":
            return f"250-{key}={state['bootstrap']}\r\n250 OK\r\n", False
        if key == "status/circuit-established":
            return f"250-{key}={state['established']}\r\n250 OK\r\n", False
        if key == "circuit-status":
            return self.block(key, state["circuits"]), False
        if key == "stream-status":
            return self.block(key, state["streams"]), False
        if key in ("traffic/read", "traffic/written"):
            return f"250-{key}={state['traffic'][key.split('/')[1]]}\r\n250 OK\r\n", False
        if key == "newnym-wait":
            if state["newnym_wait"] is None:
                return f'552 Unrecognized key "{key}"\r\n', False
            return f"250-{key}={state['newnym_wait']}\r\n250 OK\r\n", False
        if key.startswith("ns/id/"):
            found = state["relays"].get(key[len("ns/id/"):])
            if found is None:
                return f'552 Unrecognized key "{key}"\r\n', False
            nick, address, flags = found
            return self.block(key, [f"r {nick} AAAAAAAAAAAAAAAAAAAAAAAAAAA BBBBBBBBBBBBBBBBBBBBBBBBBBB 2026-11-29 "
                                    f"09:00:00 {address} 9001 0", f"s {flags}", "w Bandwidth=1000"]), False
        if key.startswith("ip-to-country/"):
            return f"250-{key}={state['countries'].get(key[len('ip-to-country/'):], '??')}\r\n250 OK\r\n", False
        return f'552 Unrecognized key "{key}"\r\n', False


TOR_LOG = ("Nov 29 10:00:00.000 [notice] Tor 0.4.8.12 running on Linux.\n"
           "Nov 29 10:00:03.000 [notice] Bootstrapped 100% (done): Done\n"
           "Nov 29 10:00:05.000 [warn] Your guard Guardian is failing a very large amount of the circuits.\n")


def start_session_behind_tor(host, tmp_dir):
    """A running session "web" of the fake HOST behind the Tor profile "anon" (live_fakes.Host): its supervisor is a
    sleeping process, its run.json names its Tor container, `podman exec` in that container (the fake podman) runs the
    real vpn_runtime.py against a FakeTorControl on a socket in TMP_DIR with tor's log below the host's tor-container
    folder. Returns (fake control, run.json path, record, supervisor process); the caller ends the fake and the
    supervisor."""
    import json
    import subprocess
    import sys
    state = host.home / ".local/state/sandbox-ai/sessions/web"
    for folder in (state / "home", state / "tmux", state / "session"):
        folder.mkdir(parents=True)
    supervisor = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)", "agent_sandbox.py",
                                   "--tmux-socket-dir", str(state / "tmux")])
    (state / "session.json").write_text(json.dumps({
        "agent": "claude", "options": ["--backend", "podman", "--vpn", "anon"], "agent_args": [], "backend": "podman",
        "workspace": str(host.workspace), "cwd": str(host.workspace), "created": "2026-11-29T01:00:00Z",
        "pod": "agent-session-web", "name": "web", "pid": supervisor.pid, "started": "2026-11-29T01:00:01Z"}))
    run = host.runtime / "sandbox-ai/runs/session-web"
    run.mkdir(parents=True)
    record = {"run": "session-web", "agent": "claude", "kind": "agent", "backend": "podman", "name": "web",
              "pid": supervisor.pid, "start": "web", "workspace": str(host.workspace), "session": "agent-session-web",
              "session_dir": str(state / "session"), "agent_home": str(state / "home"), "mcp_servers": [],
              "mode": {"name": "medium", "refuses": []}, "companions": [], "vpn_profile": "anon", "vpn_type": "tor",
              "vpn_container": "agent-session-web-vpn"}
    (run / "run.json").write_text(json.dumps(record))
    (host.directory / "tor-container" / "run").mkdir(parents=True)
    (host.directory / "tor-container" / "run" / "tor.log").write_text(TOR_LOG)
    fake = FakeTorControl(Path(tmp_dir) / "c.sock")
    host.env.update(FAKE_TOR_CONTROL=fake.path)
    return fake, run / "run.json", record, supervisor
