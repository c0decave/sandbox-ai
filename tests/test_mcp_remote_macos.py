"""macOS: a remote MCP server (hosted on the internet, an OAuth login) works on a Mac as on Linux.

Its relay (`mcp_http.py --remote URL`) runs in podman machine's VM - the bridge's Linux host there, where the agents'
sandboxes reach its socket - and its login stays on the Mac: the Keychain, the refreshes under the Mac's lock. The
tether (the Mac's supervisor) answers the VM's token requests over the ssh pipe it holds; in the VM a private Unix
socket is all the relay sees. Tested with the repo's Mac fakes (sys.platform darwin, podman machine as a recorder) and
with the real tether, the real VM side and the real relay as processes against the fake provider over TLS."""
import json
import os
from pathlib import Path
import queue
import shlex
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time

import pytest

import fake_oauth_mcp as F
from test_mcp_macos_images import Started, m, mac, mm, s, write_config  # noqa: F401  (fixtures)
from test_mcp_remote_oauth import INIT, O, ROOT, call, logged_in  # noqa: F401
import test_mcp_remote_oauth as tro

ELEVENLABS = "https://api.elevenlabs.io/v1/mcp"


@pytest.fixture
def secrets_here(tmp_path, monkeypatch):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_SECRETS_PLAIN", "1")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir(exist_ok=True)


# --- the Mac's start: the relay in the VM, the login on the Mac ------------------------------------------------------

def test_a_remote_server_is_added_and_started_on_a_mac(mac, monkeypatch, secrets_here):
    """Before: "not supported on macOS yet". Now `mcp add elevenlabs` takes it, and its start runs the tether whose ssh
    runs the relay in the VM (its python3), told the server's name and URL for the broker - never a token."""
    definition = m.add_remote("elevenlabs", out=[].append)
    assert mm.unsupported("elevenlabs", definition) is None
    started = Started()
    monkeypatch.setattr(m.subprocess, "Popen", started)
    monkeypatch.setattr(m, "wait_for_socket", lambda *a, **kw: None)
    monkeypatch.setattr(m.remote_module(), "start_problem", lambda name, definition: None)  # (logged in)
    a = s.parse_args(["codex"])
    assert s.on_machine(a)
    assert m.ensure_running("elevenlabs", a) == "started"
    cmd, kwargs = [c for c in started.calls if "--internal-log" not in c[0]][-1]
    assert cmd[3] == "--internal-machine-tether"
    inner = shlex.split(cmd[10])
    bridge = inner[8:]
    assert bridge[-5:] == ["python3", "-I", str(ROOT / "sandbox/mcp_http.py"), "--remote", ELEVENLABS], bridge
    assert sys.executable not in bridge, "the VM's python3"
    environment = kwargs["env"]
    assert environment[mm.OAUTH_ENV] == "elevenlabs" and environment[mm.OAUTH_URL_ENV] == ELEVENLABS
    assert mm.BROKER_ENV not in environment, "the VM's side makes its own socket"
    given = mm.forwarded(json.loads(environment[mm.FORWARD_ENV]), environment)
    assert mm.OAUTH_ENV not in given and mm.OAUTH_URL_ENV not in given, "the login stays on the Mac"
    assert given["SANDBOX_AI_MCP_NAME"] == "elevenlabs" and given["SANDBOX_AI_MCP_INSTANCE"]


def test_mcp_list_on_a_mac_shows_the_login_state(mac, secrets_here):
    m.add_remote("elevenlabs", out=[].append)
    (entry,) = [e for e in m.server_list() if e["name"] == "elevenlabs"]
    assert entry["kind"] == "remote" and entry["login"] == {"logged_in": False, "needed": True}


def test_over_ssh_a_mac_opens_no_browser_and_the_address_is_shown(monkeypatch):
    """A login over SSH (a host that is a Mac): its screen is not where you are - the catcher waits for the browser
    where you are, or the pasted address."""
    opened = []
    monkeypatch.setattr(O.sys, "platform", "darwin")
    monkeypatch.setattr(__import__("shutil"), "which", lambda name: name)
    monkeypatch.setenv("SSH_CONNECTION", "192.0.2.1 50000 192.0.2.2 22")
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: opened.append(a))
    assert O.open_browser("https://example.org/authorize") is False and not opened
    monkeypatch.delenv("SSH_CONNECTION")
    monkeypatch.delenv("SSH_TTY", raising=False)
    assert O.open_browser("https://example.org/authorize") is True and opened[0][0][0] == "/usr/bin/open"


# --- the real processes: tether (the Mac) -> machine-run (the VM) -> relay -------------------------------------------

BRIDGE = r"""
import os, socket, subprocess, sys
server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
server.bind(sys.argv[1])
server.listen(4)
open(sys.argv[2], "w").write(os.environ.get("SANDBOX_AI_MCP_HTTP_BROKER", ""))
while True:
    conn, _ = server.accept()
    subprocess.Popen(sys.argv[3:], stdin=conn.fileno(), stdout=conn.fileno())
    conn.close()
"""


class MacAndVm:
    """The tether as the Mac runs it, its "ssh" the VM's side (mcp_machine.py --internal-machine-run) directly, whose
    bridge (BRIDGE: a socket, each connection the relay) runs mcp_http.py --remote URL."""

    def __init__(self, tmp_path, fake, url=F.MCP_URL, server="fake"):
        self.state = tmp_path / "vmstate"
        self.state.mkdir()
        self.sock = tmp_path / "server.sock"
        self.seen = tmp_path / "broker-path"
        bridge = tmp_path / "bridge.py"
        bridge.write_text(BRIDGE)
        # (the VM's XDG_RUNTIME_DIR is /run/user/UID there: a short folder - one below a long pytest folder put the
        # broker's socket past the 107 bytes of a Unix socket's path: CI #256, /tmp/pytest-of-runner/...)
        self.vmrun = vmrun = tempfile.mkdtemp(prefix="vmrun-", dir="/tmp")
        token = "0123456789abcdef"
        vm = [sys.executable, "-I", str(ROOT / "sandbox/mcp_machine.py"), "--internal-machine-run", str(self.state),
              token, str(self.sock), "--", sys.executable, "-I", str(bridge), str(self.sock), str(self.seen),
              sys.executable, "-I", str(ROOT / "sandbox/mcp_http.py"), "--remote", url]
        environment = fake.env()
        environment.update({mm.FORWARD_ENV: json.dumps(["SANDBOX_AI_MCP_NAME"]), "SANDBOX_AI_MCP_NAME": server,
                            mm.OAUTH_ENV: server, mm.OAUTH_URL_ENV: url, "XDG_RUNTIME_DIR": str(vmrun)})
        self.log = open(tmp_path / "supervisor.log", "wb")
        self.tether = subprocess.Popen([sys.executable, "-I", str(ROOT / "sandbox/mcp_machine.py"),
                                        "--internal-machine-tether", str(tmp_path), "--", *vm], env=environment,
                                       stdout=self.log, stderr=subprocess.STDOUT)
        ready = mm.ready_file(self.state, token)
        deadline = time.monotonic() + 30
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert ready.exists(), (tmp_path / "supervisor.log").read_text()

    def connection(self):
        conn = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        conn.connect(str(self.sock))
        answers = queue.Queue()

        def read():
            with conn.makefile("rb") as reading:
                for line in reading:
                    answers.put(json.loads(line))
        threading.Thread(target=read, daemon=True).start()

        def send(message):
            conn.sendall((json.dumps(message) + "\n").encode())
            return answers.get(timeout=30)
        return conn, send

    def close(self):
        self.tether.terminate()
        self.tether.wait(40)
        self.log.close()
        shutil.rmtree(self.vmrun, ignore_errors=True)


@pytest.fixture
def provider(tmp_path_factory, tmp_path, monkeypatch):
    for key, value in {"HOME": tmp_path / "home", "XDG_DATA_HOME": tmp_path / "data",
                       "XDG_STATE_HOME": tmp_path / "state", "XDG_CONFIG_HOME": tmp_path / "config"}.items():
        value.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(key, str(value))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_SECRETS_PLAIN", "1")
    fake = F.FakeProvider(tmp_path_factory.mktemp("cert"), mode="dcr")
    for key, value in fake.env({}).items():
        monkeypatch.setenv(key, value)
    for key in ("no_proxy", "NO_PROXY", "all_proxy", "ALL_PROXY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(O, "CALLBACK_PORT", tro.free_port())
    yield fake
    fake.close()


def test_the_vm_relay_takes_the_macs_login_through_the_tether(tmp_path, provider):
    record = logged_in(provider)
    machine = MacAndVm(tmp_path, provider)
    try:
        conn, send = machine.connection()
        assert send(INIT)["result"]["serverInfo"]["name"] == "fake-provider"
        assert send(call(2, "from the vm"))["result"]["content"][0]["text"] == "from the vm"
        assert all(auth == f"Bearer {record['access_token']}" for _, auth in provider.calls)
        # The VM's socket: in its private folder, the owner's alone; the relay was given its path, nothing else.
        path = Path(machine.seen.read_text())
        assert path.name == "tokens.sock" and stat.S_IMODE(path.stat().st_mode) == 0o600
        assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
        # A token the server refuses: refreshed on the Mac (rotated there), the call goes through.
        provider.expire_all()
        assert send(call(3, "after a refresh"))["result"]["content"][0]["text"] == "after a refresh"
        assert O.load("fake", F.MCP_URL)["access_token"] != record["access_token"], "kept on the Mac"
        conn.close()
    finally:
        machine.close()
    log = (tmp_path / "supervisor.log").read_text(errors="replace")
    kept = O.load("fake", F.MCP_URL)
    for token in (record["access_token"], record["refresh_token"], kept["access_token"], kept["refresh_token"]):
        assert token not in log
    assert not Path(machine.seen.read_text()).exists(), "its socket goes with it"


def test_without_a_login_on_the_mac_the_vm_relay_says_to_log_in(tmp_path, provider):
    machine = MacAndVm(tmp_path, provider)
    try:
        _conn, send = machine.connection()
        answer = send(INIT)
        assert "needs your login" in answer["error"]["message"] and "sandbox-ai mcp login fake" in \
            answer["error"]["message"], answer
    finally:
        machine.close()


def test_the_vms_broker_answers_only_what_the_mac_said(tmp_path):
    """The VM's side alone: a request goes out as one line, the Mac's answer (and nothing else of it) comes back."""
    out = tmp_path / "out"
    with open(out, "wb") as writing:
        broker = mm.Broker(tmp_path / "t.sock", writing, wait=5)
        source = O.BrokerSource(tmp_path / "t.sock", timeout=10)
        got = []
        thread = threading.Thread(target=lambda: got.append(source(force=True)))
        thread.start()
        deadline = time.monotonic() + 5
        while not out.read_bytes() and time.monotonic() < deadline:
            time.sleep(0.02)
        request = json.loads(out.read_bytes().splitlines()[0])
        assert request == {mm.TOKEN_REQUEST: 1, "force": True}
        broker.deliver(json.dumps({"id": 1, "access_token": "at-x", "expires_at": int(time.time()) + 3600,
                                   "refresh_token": "never-sent"}).encode())
        thread.join(10)
        assert got == ["at-x"]
        assert source() == "at-x" and len(out.read_bytes().splitlines()) == 1, "kept until it is due"
        def refused():
            try:
                source(True)
            except O.LoginNeeded as exc:
                got.append(str(exc))
        thread = threading.Thread(target=refused)
        thread.start()
        while len(out.read_bytes().splitlines()) < 2:
            time.sleep(0.02)
        broker.deliver(json.dumps({"id": 2, "error": "log in: sandbox-ai mcp login x", "login": True}).encode())
        thread.join(10)
        assert got[-1] == "log in: sandbox-ai mcp login x"
        broker.close()


def test_on_a_mac_an_api_key_goes_to_the_vms_relay_on_the_tethers_input(mac, monkeypatch, secrets_here):
    """A remote server with an API key (dead-end round R30) on a Mac: the relay runs in the VM, which has none of the
    Mac's secrets - the key goes there as an endpoint's token does, among the variables the tether sends on the VM's
    standard input; never an argument, no OAuth broker."""
    R = m.remote_module()
    m.add_remote("hosted", "https://mcp.example.org/mcp", key=True, header="X-API-Key", out=[].append)
    R.save_key("hosted", "key-0123456789-secretkey")
    started = Started()
    monkeypatch.setattr(m.subprocess, "Popen", started)
    monkeypatch.setattr(m, "wait_for_socket", lambda *a, **kw: None)
    a = s.parse_args(["codex"])
    assert m.ensure_running("hosted", a) == "started"
    cmd, kwargs = [c for c in started.calls if "--internal-log" not in c[0]][-1]
    assert cmd[3] == "--internal-machine-tether" and "key-0123456789-secretkey" not in json.dumps(cmd)
    environment = kwargs["env"]
    given = mm.forwarded(json.loads(environment[mm.FORWARD_ENV]), environment)
    assert given["SANDBOX_AI_MCP_HTTP_TOKEN"] == "key-0123456789-secretkey"
    assert given["SANDBOX_AI_MCP_HTTP_HEADER"] == "X-API-Key"
    assert mm.OAUTH_ENV not in environment and "SANDBOX_AI_MCP_HTTP_KEY" not in environment
