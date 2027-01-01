"""The browser's display while it runs (browser_runtime.main): its viewer's server (x11vnc) or its X server (Xvfb)
ending. Check 5 of the browser's stability (2027-01-01, live on the Mac, the app on Linux, the session on a host): an
x11vnc killed by its PID took Xvfb and Chromium down with it - the runtime started all three again, the browser's
pages and the agent's DevTools connections were gone - and nothing said the browser had ended (the view reconnected
and said "Connected"). x11vnc alone is started again now, the browser keeps running; when the X server ended, the
browser's end with it is said (DISPLAY_STATE "ended": the app's view says it)."""
import importlib.util
import json
import os
from pathlib import Path
import signal

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("browser_runtime_for_display_restart", "sandbox/browser_runtime.py")


class Process:
    def __init__(self, name, ends_after=None, clock=None):
        self.name, self.ends_after, self.clock, self.returncode = name, ends_after, clock, None

    def poll(self):
        if self.ends_after is not None and self.clock[0] >= self.ends_after:
            self.returncode = -9
        return self.returncode


def run_main(tmp_path, monkeypatch, gone, ticks=6):
    """The runtime with a display whose GONE ("Xvfb" or "x11vnc") ends on the second look; TICKS looks, then SIGTERM.
    What it did (events) and the display's state at the end."""
    mount = tmp_path / "mount"
    (mount / "vnc").mkdir(parents=True)
    (mount / "config.json").write_text(json.dumps({"kind": "chromium", "control": "both", "screen": "800x600x24",
                                                   "display": ":42", "cdp_port": 9222, "profile": "fresh"}))
    clock, events = [0], []

    class Runtime:
        VNC_DIR = None

        @staticmethod
        def start_gui(cfg):
            events.append("gui")
            first = not any(e == "gui" for e in events[:-1])
            return [Process("Xvfb", 1 if first and gone == "Xvfb" else None, clock),
                    Process("x11vnc", 1 if first and gone == "x11vnc" else None, clock)]

        @staticmethod
        def start_vnc(cfg):
            events.append("vnc")
            return Process("x11vnc")

        @staticmethod
        def prove_display(display):
            return True

        @staticmethod
        def x_socket(display):
            return tmp_path / "X42"

        @staticmethod
        def stop_process(process):
            events.append(("stop", process.name))
    handlers = {}
    monkeypatch.setattr(rt.signal, "signal", lambda number, handler: handlers.__setitem__(number, handler))
    monkeypatch.setattr(rt.os, "environ", dict(os.environ))

    def popen(argv, **kwargs):
        events.append("browser")
        return Process("browser")

    def sleep(_):
        clock[0] += 1
        if clock[0] >= ticks:
            handlers[signal.SIGTERM]()
    assert rt.main(mount, tmp_path / "home", Runtime, popen, sleep, x11=False) == 0
    return events, json.loads((mount / "vnc" / rt.DISPLAY_STATE).read_text())


def test_an_x11vnc_that_ended_is_started_again_alone_and_the_browser_keeps_running(tmp_path, monkeypatch):
    events, state = run_main(tmp_path, monkeypatch, "x11vnc")
    during = events[:events.index(("stop", "browser"))] if ("stop", "browser") in events else events
    assert during.count("browser") == 1, f"the browser was started again: {events}"
    assert "vnc" in during and during.count("gui") == 1, events
    assert ("stop", "Xvfb") not in during, events
    assert not state.get("ended"), "the browser did not end: nothing to say of it"


def test_a_browser_ended_with_its_x_server_is_said(tmp_path, monkeypatch):
    events, state = run_main(tmp_path, monkeypatch, "Xvfb")
    assert events.count("gui") == 2 and events.count("browser") == 2, events
    assert state.get("ended") and state["ended"]["count"] == 1, state
    assert "Xvfb" in state["ended"]["why"], state
