"""Review 5 of 0.2.73, journey 4: a session copy that runs in a minimized window (a real command, as the app runs it)
while the Sessions page reads again; the window is restored from the indicator and cancelled there: what the command
started is ended, it cleaned up, the indicator and the page stay as they were. The parts (the copy dialog, the minimize
mark, the page's refresh) are tested one by one in test_session_transfer.py and test_minimize_windows.py."""
import os
import sys
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QEvent, QTimer  # noqa: E402

from sandbox_ai_app import backend, minimized, session_transfer, widgets  # noqa: E402
from test_session_transfer import dialog_of, make_session, page_on, session, sai, ui  # noqa: E402,F401
from test_minimize_windows import clean, close_controls_installed, mini  # noqa: E402,F401

SCRIPT = """
import json, os, signal, subprocess, sys, time
helper = subprocess.Popen(["sleep", "120"])
open({helper!r}, "w").write(str(helper.pid))
def ended(number, frame):
    open({marker!r}, "w").write("cleaned")
    sys.exit(143)
signal.signal(signal.SIGTERM, ended)
print(json.dumps({{"event": "phase", "phase": "transferring", "bytes_total": 100}}), file=sys.stderr, flush=True)
print(json.dumps({{"event": "progress", "phase": "transferring", "bytes_done": 40, "bytes_total": 100}}),
      file=sys.stderr, flush=True)
time.sleep(120)
"""


def wait(qapp, condition, seconds=20):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and not condition():
        qapp.processEvents()
        time.sleep(0.02)
    return condition()


def test_a_copy_in_a_minimized_window_is_cancelled_from_the_restored_window(ui, sai, monkeypatch, tmp_path, qapp):
    marker, helper = tmp_path / "cleaned", tmp_path / "helper.pid"
    make_session(tmp_path)
    monkeypatch.setattr(sai, "call", backend.SandboxAI.call.__get__(sai))  # (the real call: a real process)
    script = SCRIPT.format(helper=str(helper), marker=str(marker))
    # (a copy is the long command; whatever else the page asks - the lists of the hosts - answers at once)
    monkeypatch.setattr(sai, "command", lambda *args: [sys.executable, "-c", script if args[:2] == ("session", "copy")
                                                       else "print('[]')"])
    monkeypatch.setattr(sai, "session_progress_supported", lambda: True)
    monkeypatch.setattr(sai, "session_transfer_supported", lambda: True)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(session_transfer, "background", widgets.background)
    page = page_on(ui, sai, monkeypatch, session())
    refreshes = []
    monkeypatch.setattr(page, "refresh_remote", lambda hosts=None, polled=False: refreshes.append(hosts))
    monkeypatch.setattr(sai, "session_transfer_plan", lambda name: (["/srv/w"], []))
    seen = []

    class Opener(session_transfer.SessionTransferDialog):
        def exec(self):  # (the page's call: it waits here until the window is hidden or closed)
            seen.append(self)
            self.show()
            self.go_button.click()
            QTimer.singleShot(0, self.minimize_when_moving)
            return super().exec()

        def minimize_when_moving(self):
            if self.bar.value() == 400 and mini(self) is not None and mini(self).isVisible():
                mini(self).click()
            else:
                QTimer.singleShot(20, self.minimize_when_moving)
    monkeypatch.setattr(session_transfer, "SessionTransferDialog", Opener)
    QTimer.singleShot(30000, lambda: seen and seen[0].reject())  # (a failure ends the test instead of hanging)
    page.transfer(move=False)  # returns when the window was minimized
    dialog = seen[0]
    assert not dialog.isVisible() and dialog.running and dialog.bar.value() == 400
    assert [state for _d, _t, state in minimized.windows().rows()] == ["running"]
    # The Sessions page reads again meanwhile: nothing of the copy is lost or ended by it
    for _ in range(5):
        page.refresh_soon(again=True)
        qapp.processEvents()
        time.sleep(0.05)
    assert dialog.running and not dialog.cancel_event.is_set() and not marker.exists()
    # Restored from the indicator, cancelled there (asked: AUTO_ANSWER yes), the window closes when it ended
    minimized.windows().restore(dialog)
    assert dialog.isVisible() and not dialog.isModal() and minimized.windows().rows() == []
    dialog.close_button.click()
    assert dialog.cancel_event.is_set() and dialog.cancelling
    assert wait(qapp, lambda: not dialog.isVisible()), dialog.status.text()
    assert marker.read_text() == "cleaned", "the command cleaned up at SIGTERM"
    pid = int(helper.read_text())
    for _ in range(100):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.1)
    else:
        raise AssertionError("what the command started is still running")
    assert minimized.windows().rows() == [] and refreshes == [], "a cancelled copy refreshes nothing on the host"
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    page.close()
