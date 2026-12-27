"""The browser you can see, for a sandbox on a macOS host (live audit r3, R2: the default "you drive it" was refused
there with no alternative). Its VNC socket is in podman machine's VM - a Unix socket does not cross the machine's
share (the file shows on the Mac, a connect is refused) -, so the host serves a socket of its own beside the run's
directory (RUN.browser-view/vnc.sock) and carries each connection to the browser's container through `podman exec`:
what the app (directly, or over its `ssh -N -L` to that socket) connects to as on Linux."""
import importlib.util
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()
from launcher_source import launcher_source  # noqa: E402,F401


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


b = load("browser_for_view_tests", "sandbox/browser.py")


def echo_server(path):
    """A Unix socket at PATH that sends back what it gets (the browser's x11vnc, for the bytes' sake)."""
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(str(path))
    listener.listen(4)

    def serve():
        while True:
            try:
                connection, _ = listener.accept()
            except OSError:
                return

            def one(connection=connection):
                with connection:
                    while True:
                        data = connection.recv(65536)
                        if not data:
                            return
                        connection.sendall(data)
            threading.Thread(target=one, daemon=True).start()
    threading.Thread(target=serve, daemon=True).start()
    return listener


def wait_for(condition, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return False


def test_the_view_relay_carries_a_connection_both_ways_and_ends_with_the_run(tmp_path):
    """The real relay process and the real script of the container's side (run here without `podman exec` in front):
    bytes both ways, binary, more than a pipe holds; a second viewer; gone with the display's folder."""
    vnc, run, view = tmp_path / "r.browser-vnc", tmp_path / "r", tmp_path / "r.browser-view"
    vnc.mkdir()
    run.mkdir()
    listener = echo_server(vnc / "vnc.sock")
    command = [sys.executable, "-I", "-S", "-c", b.VIEW_CLIENT, str(vnc / "vnc.sock")]
    process = b.start_view_relay(view, [vnc, run], command)
    try:
        assert wait_for(lambda: (view / "vnc.sock").exists())
        assert (view.stat().st_mode & 0o777) == 0o700
        payload = os.urandom(300_000)
        for _ in range(2):
            with socket.socket(socket.AF_UNIX) as client:
                client.settimeout(20)
                client.connect(str(view / "vnc.sock"))
                threading.Thread(target=client.sendall, args=(payload,), daemon=True).start()
                got = b""
                while len(got) < len(payload):
                    data = client.recv(65536)
                    assert data
                    got += data
                assert got == payload
        assert b.start_view_relay(view, [vnc, run], command) is None  # (one per run: the one that serves stays)
        listener.close()
        (vnc / "vnc.sock").unlink()
        vnc.rmdir()  # `browser stop`, the end of the run: the display's folder goes
        assert process.wait(15) == 0
        assert not view.exists()
    finally:
        listener.close()
        if process.poll() is None:
            process.kill()


def test_a_viewer_that_finds_no_display_is_let_go(tmp_path):
    vnc, view = tmp_path / "r.browser-vnc", tmp_path / "r.browser-view"
    vnc.mkdir()
    process = b.start_view_relay(view, [vnc], [sys.executable, "-I", "-S", "-c", b.VIEW_CLIENT, str(vnc / "none.sock")])
    try:
        assert wait_for(lambda: (view / "vnc.sock").exists())
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(20)
            client.connect(str(view / "vnc.sock"))
            assert client.recv(10) == b""
    finally:
        process.kill()
        process.wait(5)


class Launcher:
    def __init__(self, machine, runs):
        self.machine, self.runs = machine, runs

    def on_machine(self, a):
        return self.machine

    def runs_dir(self):
        return self.runs

    def pod_name(self, a, run):
        return f"sandbox-ai-{run}"

    def podman_command(self, a, *words):
        return ["podman", *words]


def start(tmp_path, control="human"):
    from types import SimpleNamespace
    return SimpleNamespace(browser="chromium", browser_control=control, browser_profile=None, backend="podman",
                           podman_url=None, run_id="r1", control_dir=tmp_path / "runs" / "r1", browser_container=True)


def test_on_a_mac_the_record_names_the_hosts_socket_and_the_start_makes_its_relay(tmp_path, monkeypatch):
    a = start(tmp_path)
    (tmp_path / "runs").mkdir()
    mac, linux = Launcher(True, tmp_path / "runs"), Launcher(False, tmp_path / "runs")
    assert b.view_socket(a, linux) == tmp_path / "runs" / "r1.browser-vnc" / "vnc.sock"
    assert b.view_socket(a, mac) == tmp_path / "runs" / "r1.browser-view" / "vnc.sock"
    made = []
    monkeypatch.setattr(b, "start_view_relay", lambda folder, watched, command, **k: made.append((folder, watched, command)))
    monkeypatch.setattr(b, "profile_dir", lambda a, l=None: None)
    b.prepare_folders(a, linux)
    assert made == []
    b.prepare_folders(a, mac)
    folder, watched, command = made[0]
    assert folder == tmp_path / "runs" / "r1.browser-view"
    assert watched == [tmp_path / "runs" / "r1.browser-vnc", tmp_path / "runs" / "r1"]
    assert command[:5] == ["podman", "exec", "--interactive", "--user=0:0", "sandbox-ai-r1-service-browser"]
    assert command[5:9] == ["python3", "-I", "-S", "-c"] and command[9] == b.VIEW_CLIENT
    assert command[10] == "/sandbox-browser/vnc/vnc.sock"
    made.clear()
    b.prepare_folders(start(tmp_path, "agent"), mac)  # (nothing to see: no relay)
    assert made == []
