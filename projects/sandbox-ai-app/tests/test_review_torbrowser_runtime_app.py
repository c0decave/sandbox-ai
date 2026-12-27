"""Review 2026-11-28 (revtb 5): what the app writes into and reads from the browser's VNC folder never waits on a FIFO.
The folder is the browser container's to write too (a hostile page that took the browser over): a FIFO at the
temporary name of a request, or swapped in for display.json between its check and its read, held this window."""
import json
import os
from pathlib import Path
import stat
import threading

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import vnc_view as V  # noqa: E402


def finishes(call, seconds=5):
    done = []

    def run():
        try:
            call()
        except Exception as exc:  # noqa: BLE001 (any refusal is fine: only a wait is not)
            done.append(exc)
        else:
            done.append(None)
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(seconds)
    return bool(done)


def unblock(path):
    for flags in (os.O_RDONLY | os.O_NONBLOCK, os.O_WRONLY | os.O_NONBLOCK):
        try:
            os.close(os.open(path, flags))
        except OSError:
            pass


def test_a_size_request_never_waits_on_a_fifo_at_its_temporary_name(tmp_path):
    fifo = tmp_path / f".{V.SIZE_REQUEST}.{os.getpid()}"
    os.mkfifo(fifo)
    try:
        assert finishes(lambda: V.request_size(tmp_path, 1600, 1000)), "it waited on the FIFO"
    finally:
        unblock(fifo)
    assert (tmp_path / V.SIZE_REQUEST).read_text() == "1600x1000\n"
    assert stat.S_IMODE(os.lstat(tmp_path / V.SIZE_REQUEST).st_mode) == 0o600


def test_a_new_identity_never_waits_on_a_fifo_at_its_temporary_name(qapp, tmp_path):
    fifo = tmp_path / f".{V.NEW_IDENTITY}.{os.getpid()}"
    os.mkfifo(fifo)
    panel = V.BrowserPanel("Browser", tmp_path / "vnc.sock", tor="torbrowser")
    try:
        assert finishes(panel.new_identity), "it waited on the FIFO"
    finally:
        unblock(fifo)
        panel.close()
    assert (tmp_path / V.NEW_IDENTITY).read_text() == "1\n"


def test_the_display_state_is_never_read_from_a_fifo_swapped_in_after_its_check(tmp_path, monkeypatch):
    os.mkfifo(tmp_path / V.DISPLAY_STATE)
    regular = os.lstat(tmp_path)
    real = os.lstat
    # (what the check saw an instant before the container swapped the FIFO in)
    fake = os.stat_result((stat.S_IFREG | 0o644, 0, 0, 1, regular.st_uid, regular.st_gid, 10, 0, 0, 0))
    monkeypatch.setattr(os, "lstat", lambda path, *args, **kwargs: fake if Path(path).name == V.DISPLAY_STATE
                        else real(path, *args, **kwargs))
    try:
        assert finishes(lambda: V.display_state(tmp_path)), "it waited on the FIFO"
    finally:
        unblock(tmp_path / V.DISPLAY_STATE)
    monkeypatch.undo()
    (tmp_path / V.DISPLAY_STATE).unlink()
    (tmp_path / V.DISPLAY_STATE).write_text('{"size": [1600, 1000], "resizable": true}')
    assert V.display_state(tmp_path)["size"] == (1600, 1000)


def test_the_viewer_refuses_a_display_larger_than_the_browsers_can_be(qapp):
    """revtb 8: x11vnc of the browser's container names its display's size (ServerInit, DesktopSize). Its Xvfb is
    started at MAX_DISPLAY (2560x1600) and never grows past it; a server that names 8192x8192 - a container taken over
    by a page - made the app hold an image of 256 MiB for each such message, as often as it sent one."""
    import struct
    from test_browser_view import Sent, handshake
    client = Sent()
    handshake(client, *V.MAX_DISPLAY)
    assert not client.failures and (client.image.width(), client.image.height()) == V.MAX_DISPLAY
    client.feed(b"\x00\x00" + struct.pack(">H", 1) + struct.pack(">HHHHi", 0, 0, 8192, 8192, -223))
    assert client.failures and "8192x8192" in client.failures[0]
    assert (client.image.width(), client.image.height()) == V.MAX_DISPLAY


def test_a_display_its_runtime_refused_is_said_and_not_waited_for(qapp, tmp_path):
    """revtb 1: the browser's runtime did not start its display - the name of its X socket was another process's of
    the pod (the agent's can be) - and says so in display.json: the view says why at once instead of waiting for a
    VNC socket that never comes, and connects nowhere."""
    why = ("a process of the sandbox's pod holds the name of this display's X socket (@/tmp/.X11-unix/X42) - the agent "
           "can, through the network namespace it shares with the browser")
    (tmp_path / V.DISPLAY_STATE).write_text(json.dumps({"size": [1280, 800], "resizable": False, "why": why,
                                                        "refused": True}))
    assert V.display_state(tmp_path)["refused"] is True
    panel = V.BrowserPanel("Browser", tmp_path / "vnc.sock", tor=None)
    opened = []
    panel.client.open = opened.append
    try:
        panel.connect_now()
        assert panel.status.text().startswith("Its display was not started: a process of the sandbox's pod holds")
        assert opened == [] and not panel.timer.isActive()
    finally:
        panel.close()


def test_the_why_of_the_display_is_plain_text_never_rich_text_review_2026_12_02_r4_6(qapp, tmp_path):
    """review 2026-12-02 r4-6: display.json's `why` comes from the browser's container (the agent can influence it): the
    status label showed it as rich text (<a href>, <img>, <b>), and escape characters unescaped."""
    from PySide6.QtCore import Qt
    why = "<a href='https://evil.test/'>click</a><img src='file:///etc/passwd'>\x1b[31m\u202e"
    (tmp_path / V.DISPLAY_STATE).write_text(json.dumps({"size": [1280, 800], "resizable": False, "why": why,
                                                        "refused": True}))
    shown = V.display_state(tmp_path)["why"]
    assert "\x1b" not in shown and "\u202e" not in shown
    panel = V.BrowserPanel("Browser", tmp_path / "vnc.sock", tor=None)
    panel.client.open = lambda *args: None
    try:
        panel.connect_now()
        assert panel.status.textFormat() == Qt.TextFormat.PlainText
        assert "<a href" in panel.status.text()  # (shown as the text it is)
    finally:
        panel.close()


def test_a_browser_that_runs_as_the_pods_root_is_said_when_its_display_connects(qapp, tmp_path):
    """Review round 2 (R2 #2): the browser's runtime could not run it as its own user and runs it as the pod's root
    (without capabilities) - said in display.json ("root"); the view says it when it connects and logs it, instead of
    the container's log alone. Plain text, escaped: the container writes it."""
    (tmp_path / V.DISPLAY_STATE).write_text(json.dumps({"size": [1280, 800], "resizable": True, "why": None,
                                                        "root": "it could not run as its own user (refused)\x1b"}))
    assert V.display_state(tmp_path)["root"] == "it could not run as its own user (refused)\\x1b"
    panel = V.BrowserPanel("Browser", tmp_path / "vnc.sock", tor=None)
    try:
        panel.on_connected(1280, 800, "x")
        assert panel.status.text() == ("Its browser runs as the pod's root (without capabilities), not as its own "
                                       "user: it could not run as its own user (refused)\\x1b")
        assert panel.link_state == V.LINK_INFO
    finally:
        panel.close()
    (tmp_path / V.DISPLAY_STATE).write_text(json.dumps({"size": [1280, 800], "resizable": True, "why": None}))
    assert V.display_state(tmp_path)["root"] is None
    panel = V.BrowserPanel("Browser", tmp_path / "vnc.sock", tor=None)
    try:
        panel.on_connected(1280, 800, "x")
        assert panel.status.text() == "Connected: 1280×800" and panel.link_state == V.LINK_OK
    finally:
        panel.close()


def test_a_browser_that_ended_is_said_and_one_not_started_again_is_said_instead_of_reconnecting(qapp, tmp_path):
    """The user's report (2026-12-21): the browser's window was there briefly and closed, no error anywhere. Its runtime
    says each end of the browser ("ended": how, how often - it starts it again) and why it does not start it again
    ("gone"): the view says the first while it shows the display, the second instead of "the run ended?" and
    reconnecting. Plain text, escaped: the container writes it."""
    state = {"size": [1280, 800], "resizable": True, "why": None}
    (tmp_path / V.DISPLAY_STATE).write_text(json.dumps(state))
    panel = V.BrowserPanel("Browser", tmp_path / "vnc.sock", tor=None)
    opened = []
    panel.client.open = opened.append
    try:
        panel.check_ended()  # (the first look: nothing ended)
        (tmp_path / V.DISPLAY_STATE).write_text(json.dumps({**state, "ended": {"why": "signal SIGSEGV", "count": 1}}))
        panel.check_ended()
        assert panel.status.text() == "Its browser ended (signal SIGSEGV); it starts again."
        assert panel.link_state == V.LINK_INFO
        gone = "it ended (signal SIGSEGV) 21 times within 10 minutes; not started again\x1b"
        (tmp_path / V.DISPLAY_STATE).write_text(json.dumps({**state, "ended": {"why": "signal SIGSEGV", "count": 21},
                                                            "gone": gone}))
        assert V.display_state(tmp_path)["gone"] == gone.replace("\x1b", "\\x1b")
        panel.retries = 0
        panel.lost("The browser's display was closed (the run ended?)")
        assert panel.status.text() == ("Its browser does not run: it ended (signal SIGSEGV) 21 times within 10 minutes;"
                                       " not started again\\x1b.")
        # (round 3, A5: "Start it again" beside the line does it - before: "… Stop it and start it again (right
        # click).")
        assert panel.gone
        assert panel.link_state == V.LINK_LOST and not panel.timer.isActive()
        panel.connect_now()  # (Reconnect: said again, nothing opened)
        assert opened == [] and panel.status.text().startswith("Its browser does not run:")
    finally:
        panel.close()
