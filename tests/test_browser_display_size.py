"""The sandbox's browser's display made larger while it runs (the user, 2026-11-28: "vergrößern oder maximieren"): not
only scaled - the display itself follows. A size is asked for through the browser's VNC folder (browser.request_size:
the app's Display size, `sandbox-ai browser size`), its runtime resizes the X screen with RandR (x11_size.py; Xvfb is
started at browser.MAX_SCREEN, the largest its RandR can take) and the browser's window to it, x11vnc -xrandr tells
the viewer (DesktopSize), and the size now is said in DISPLAY_STATE. With the real Xvfb and x11vnc of Debian bookworm
(the browser image's) where they are installed."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import tempfile
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


B = load("browser_size_test", "browser.py")
rt = load("browser_runtime_size_test", "browser_runtime.py")
X = load("x11_size_test", "x11_size.py")


def test_sizes_are_bounded_and_asked_for_through_the_folder(tmp_path):
    assert B.parse_size("1600x1000") == (1600, 1000)
    for wrong in ("1600", "1600x", "99999x100", "600x400", "2561x1600", "1600x1601", "-1x5", "1e3x800", ""):
        with pytest.raises(ValueError):
            B.parse_size(wrong)
    assert B.request_size(tmp_path, 1920, 1080) == (1920, 1080)
    request = tmp_path / B.SIZE_REQUEST
    assert request.read_text() == "1920x1080\n" and (request.stat().st_mode & 0o777) == 0o600
    with pytest.raises(ValueError):
        B.request_size(tmp_path, 4000, 3000)
    assert request.read_text() == "1920x1080\n", "a refused size leaves the request as it was"
    assert (B.SIZE_REQUEST, B.DISPLAY_STATE) == (rt.SIZE_REQUEST, rt.DISPLAY_STATE), "launcher and runtime agree"


def test_the_runtime_takes_only_sizes_within_its_display(tmp_path):
    cfg = {"screen_max": "2560x1600x24"}
    assert rt.take_size_request(tmp_path, cfg) == (None, None)
    (tmp_path / rt.SIZE_REQUEST).write_text("1600x1000\n")
    assert rt.take_size_request(tmp_path, cfg) == ((1600, 1000), None)
    assert not (tmp_path / rt.SIZE_REQUEST).exists(), "taken"
    for wrong in ("3000x2000", "100x100", "big", "1600x1000; rm -rf /"):
        (tmp_path / rt.SIZE_REQUEST).write_text(wrong)
        size, why = rt.take_size_request(tmp_path, cfg)
        assert size is None and why, wrong
    (tmp_path / "elsewhere").write_text("1600x1000")
    (tmp_path / rt.SIZE_REQUEST).symlink_to(tmp_path / "elsewhere")
    assert rt.take_size_request(tmp_path, cfg)[0] is None and not (tmp_path / rt.SIZE_REQUEST).is_symlink()
    (tmp_path / rt.SIZE_REQUEST).write_text("1600x1000")
    assert rt.take_size_request(tmp_path, {})[0] is None, "a configuration without a largest size takes none"


def test_the_config_names_the_largest_and_the_runtime_mounts_its_x11_client(tmp_path):
    from types import SimpleNamespace
    a = SimpleNamespace(browser="chromium", browser_control="human", browser_profile=None, vpn_profile=None,
                        cairn_container=None, agent="claude")
    assert B.config(a)["screen_max"] == "2560x1600x24" and B.config(a)["screen"] == "1280x800x24"
    a.control_dir, a.run_id = tmp_path / "runs" / "claude-1", "claude-1"
    assert (B.HERE / "x11_size.py", f"{B.MOUNT}/x11_size.py", "ro") in B.mounts(a, tmp_path / "session")


class Process:
    def __init__(self, name, events):
        self.name, self.events = name, events

    def poll(self):
        return None


def fake_runtime(events):
    class Runtime:
        VNC_DIR = None

        @staticmethod
        def start_gui(cfg):
            events.append(("gui", cfg["screen"], cfg["resizable"]))
            return [Process("xvfb", events), Process("x11vnc", events)]

        @staticmethod
        def prove_display(display):  # (runtime.prove_display: the display's name is the runtime's)
            return True

        @staticmethod
        def stop_process(process):
            events.append(("stop", process.name))
    return Runtime


class X11:
    def __init__(self, events, refuse=False):
        self.events, self.refuse = events, refuse

    def resize(self, display, width, height):
        self.events.append(("resize", display, width, height))
        if self.refuse:
            raise RuntimeError("no RandR")


def run_main(tmp_path, monkeypatch, steps, x11=None, events=None):
    """The runtime's main with fakes; STEPS: functions called at each turn of its loop (then the run ends)."""
    import signal
    mount = tmp_path / "mount"
    (mount / "vnc").mkdir(parents=True, exist_ok=True)
    (mount / "config.json").write_text(json.dumps({
        "kind": "chromium", "control": "human", "screen": "1280x800x24", "screen_max": "2560x1600x24",
        "display": ":42", "cdp_port": None, "profile": "fresh"}))
    events = [] if events is None else events
    handlers = {}
    monkeypatch.setattr(rt.signal, "signal", lambda number, handler: handlers.__setitem__(number, handler))
    monkeypatch.setattr(rt.os, "environ", dict(os.environ))
    steps = list(steps)

    def sleep(_):
        if steps:
            steps.pop(0)(mount)
        else:
            handlers[signal.SIGTERM]()

    def popen(argv, **kwargs):
        events.append(("browser", next(word for word in argv if word.startswith("--window-size="))))
        return Process("browser", events)
    assert rt.main(mount, tmp_path / "home", fake_runtime(events), popen, sleep,
                   x11=x11 if x11 is not None else X11(events)) == 0
    return mount, events


def test_the_display_starts_at_the_largest_set_to_its_size_and_follows_a_request(tmp_path, monkeypatch):
    events = []
    asked = [lambda mount: (mount / "vnc" / rt.SIZE_REQUEST).write_text("1920x1080\n"), lambda mount: None]
    mount, events = run_main(tmp_path, monkeypatch, asked, events=events)
    assert events[:2] == [("gui", "2560x1600x24", True), ("resize", ":42", 1280, 800)], events
    assert ("resize", ":42", 1920, 1080) in events
    state = json.loads((mount / "vnc" / rt.DISPLAY_STATE).read_text())
    assert state == {"size": [1920, 1080], "max": [2560, 1600], "min": [640, 480], "resizable": True, "why": None}
    assert B.display_state(mount / "vnc")["size"] == [1920, 1080]


def test_the_browser_started_again_takes_the_size_asked_for(tmp_path, monkeypatch):
    """Its window was resized with the screen; a browser started again (closed, a crash) opens at that size too."""
    events = []

    class Ending(Process):
        def __init__(self, *a):
            super().__init__(*a)
            self.ended = False

        def poll(self):
            return 0 if self.ended else None
    browsers = []
    import signal

    mount = tmp_path / "mount"
    (mount / "vnc").mkdir(parents=True)
    (mount / "config.json").write_text(json.dumps({
        "kind": "chromium", "control": "human", "screen": "1280x800x24", "screen_max": "2560x1600x24",
        "display": ":42", "cdp_port": None, "profile": "fresh"}))
    handlers = {}
    monkeypatch.setattr(rt.signal, "signal", lambda number, handler: handlers.__setitem__(number, handler))
    monkeypatch.setattr(rt.os, "environ", dict(os.environ))
    turns = iter([lambda: (mount / "vnc" / rt.SIZE_REQUEST).write_text("1600x1000"),
                  lambda: setattr(browsers[0], "ended", True), lambda: None, lambda: handlers[signal.SIGTERM]()])

    def popen(argv, **kwargs):
        browsers.append(Ending("browser", events))
        events.append(next(word for word in argv if word.startswith("--window-size=")))
        return browsers[-1]
    assert rt.main(mount, tmp_path / "home", fake_runtime(events), popen, lambda _: next(turns)(), x11=X11(events)) == 0
    assert [e for e in events if isinstance(e, str)] == ["--window-size=1280,800", "--window-size=1600,1000"]


def test_a_refused_size_and_an_x_server_without_randr_are_said(tmp_path, monkeypatch):
    mount, _ = run_main(tmp_path, monkeypatch, [lambda m: (m / "vnc" / rt.SIZE_REQUEST).write_text("9000x9000")])
    state = json.loads((mount / "vnc" / rt.DISPLAY_STATE).read_text())
    assert state["size"] == [1280, 800] and state["resizable"] and "outside" in state["why"]
    events = []
    mount, events = run_main(tmp_path, monkeypatch, [], x11=X11(events, refuse=True), events=events)
    state = json.loads((mount / "vnc" / rt.DISPLAY_STATE).read_text())
    assert state["resizable"] is False and state["size"] == [2560, 1600] and "no RandR" in state["why"]


# --- the real Xvfb and x11vnc (Debian bookworm's: xorg-server 21.1.7, x11vnc 0.9.16, the browser image's) ------------

REAL = shutil.which("Xvfb") and shutil.which("x11vnc")


def rfb_size_changes(path, act, wait=10):
    """Connect to the VNC server at PATH (RFB 3.8, no password), ask for DesktopSize, call ACT(), then return the sizes
    its DesktopSize rectangles named within WAIT seconds, with the size at the handshake first."""
    sock = socket.socket(socket.AF_UNIX)
    sock.settimeout(1)
    sock.connect(str(path))

    def read(n):
        data = b""
        deadline = time.monotonic() + wait
        while len(data) < n:
            try:
                chunk = sock.recv(n - len(data))
            except socket.timeout:
                if time.monotonic() > deadline:
                    raise
                continue
            if not chunk:
                raise ConnectionError("closed")
            data += chunk
        return data
    read(12)
    sock.sendall(b"RFB 003.008\n")
    read(read(1)[0])
    sock.sendall(b"\x01")
    assert struct.unpack(">I", read(4))[0] == 0
    sock.sendall(b"\x01")
    width, height = struct.unpack(">HH", read(4))
    read(16)
    read(struct.unpack(">I", read(4))[0])
    sock.sendall(b"\x00\x00\x00\x00" + struct.pack(">BBBBHHHBBB3x", 32, 24, 0, 1, 255, 255, 255, 16, 8, 0))
    sock.sendall(struct.pack(">BxH", 2, 2) + struct.pack(">ii", 0, -223))
    sizes, acted = [(width, height)], False
    sock.sendall(struct.pack(">BBHHHH", 3, 0, 0, 0, width, height))
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        try:
            kind = read(1)[0]
        except (socket.timeout, ConnectionError):
            break
        if kind == 0:
            _, count = struct.unpack(">BH", read(3))
            for _ in range(count):
                _x, _y, w, h, encoding = struct.unpack(">HHHHi", read(12))
                if encoding == -223:
                    sizes.append((w, h))
                    width, height = w, h
                elif encoding == 0:
                    read(w * h * 4)
            if not acted:
                act()
                acted = True
            elif len(sizes) > 1:
                break
            sock.sendall(struct.pack(">BBHHHH", 3, 1, 0, 0, width, height))
        elif kind == 3:
            read(3)
            read(struct.unpack(">I", read(4))[0])
    sock.close()
    return sizes


@pytest.mark.skipif(not REAL, reason="needs Xvfb and x11vnc (Debian: xvfb, x11vnc)")
def test_the_real_xvfb_and_x11vnc_follow_a_resize_and_the_window_fills_the_screen():
    folder = Path(tempfile.mkdtemp(prefix="bds-", dir="/tmp"))  # (short: the Unix sockets)
    display = f":{(os.getpid() % 400) + 300}"
    xsock = Path("/tmp/.X11-unix") / f"X{display[1:]}"
    processes = []
    try:
        # as runtime.start_gui starts them for the browser ("private", "resizable"), at the largest size
        processes.append(subprocess.Popen(["Xvfb", display, "-screen", "0", "2560x1600x24", "-nolisten", "tcp",
                                           "-nolisten", "local", "-extension", "MIT-SHM", "-noreset"],
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        deadline = time.monotonic() + 15
        while not xsock.exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        assert xsock.exists(), "Xvfb did not start"
        X.resize(display, 1280, 800)
        assert X.size_of(display) == (1280, 800)
        processes.append(subprocess.Popen(["x11vnc", "-display", display, "-unixsock", str(folder / "vnc.sock"),
                                           "-rfbport", "0", "-rfbportv6", "-1", "-noipv6", "-forever", "-shared",
                                           "-nopw", "-quiet", "-noshm", "-xrandr"],
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        deadline = time.monotonic() + 20
        while not (folder / "vnc.sock").exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        # a top-level window, as the browser's (no window manager): CreateWindow, MapWindow
        holder = X.Display(display)
        window = holder.id_base | 1
        holder.request(1, 0, struct.pack("<IIhhHHHHII", window, holder.root, 5, 5, 400, 300, 0, 1, 0, 0),
                       reply=False)
        holder.request(8, 0, struct.pack("<I", window), reply=False)
        holder.sync()
        sizes = rfb_size_changes(folder / "vnc.sock", lambda: X.resize(display, 1920, 1080))
        assert sizes[0] == (1280, 800) and sizes[-1] == (1920, 1080), "x11vnc -xrandr told the viewer: " + repr(sizes)
        assert X.size_of(display) == (1920, 1080)
        geometry = holder.request(14, 0, struct.pack("<I", window))  # GetGeometry
        assert struct.unpack_from("<hhHH", geometry, 12) == (0, 0, 1920, 1080), "the window fills the screen"
        assert window in X.resize(display, 1600, 1000)  # (shrinking: the CRTC first, then the screen)
        assert X.size_of(display) == (1600, 1000)
        with pytest.raises(X.X11Error):
            X.resize(display, 3000, 2000)  # beyond what Xvfb was started with: refused by the X server itself
        assert X.size_of(display) == (1600, 1000)
        holder.close()
    finally:
        for process in reversed(processes):
            process.terminate()
            try:
                process.wait(5)
            except subprocess.TimeoutExpired:  # (x11vnc may sit in its poll loop: ended for sure)
                process.kill()
                process.wait(10)
        shutil.rmtree(folder, ignore_errors=True)

