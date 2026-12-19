"""No deadlock between the GUI thread and the threads of background calls over Qt's signal-slot locks and Python's GIL.

App part 2 of the 0.2.84 suite hung for good (killed after 5400 s) in test_files_review_p16's
test_the_views_of_one_window_share_the_bound. The stacks (faulthandler; the worker's own through glibc's backtrace):

- the GUI thread in ThreadCall._dispose, letting go of background()'s state: PySide deletes the receiver of
  call.finished -> state.ended (a method of a plain object, held weakly) with the GIL released; its QObject destructor
  holds Qt's signal-slot lock (one of a pool of 131, by address) and calls the sender's - the ThreadCall's - Python
  disconnectNotify: it waits for the GIL;
- a worker in markdown_view.decode, in QImageReader.format() - PySide keeps the GIL there: Qt asks every image plugin,
  the SVG one reads the start through a QTextStream, which connects a signal: it waits for a signal-slot lock of the
  same pool slot, holding the GIL.

Each waits for the other for good. Any thread that holds the GIL while Qt takes a signal-slot lock (most PySide calls
keep the GIL: a connect, a signal emitted to another thread) meets any GUI-thread destruction that holds one and asks
for Python (processEvents and sendPostedEvents run Qt with the GIL released). Each test runs in a process of its own:
a deadlock ends it (faulthandler, exit 1) and the test fails with every thread's stack, instead of holding up the
suite."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

APP = Path(__file__).resolve().parent.parent


def run_alone(code, seconds):
    """CODE (Python, given SECONDS of work) in a process of its own, offscreen: 'ok' when it ended, else its stacks."""
    head = textwrap.dedent(f"""\
        import faulthandler, sys, threading, time
        faulthandler.dump_traceback_later({seconds} + 20, exit=True)
        sys.path.insert(0, {str(APP)!r})
        from PySide6.QtWidgets import QApplication
        app = QApplication([])
        SECONDS = {seconds}
        """)
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    try:
        done = subprocess.run([sys.executable, "-c", head + textwrap.dedent(code)], capture_output=True, text=True,
                              timeout=seconds + 60, env=env, cwd=str(APP))
    except subprocess.TimeoutExpired as exc:
        pytest.fail(f"no end within {seconds + 60} s: {exc.stderr}")
    lines = done.stderr.splitlines()
    stacks = "\n".join(line for line in lines if "threading.py" not in line)[-4000:]
    assert done.returncode == 0 and done.stdout.strip().startswith("ok"), f"exit {done.returncode}:\n{stacks}"
    return done.stdout


def test_a_call_let_go_of_never_waits_for_python_under_a_qt_lock():
    """A worker that holds the GIL while Qt takes signal-slot locks (it connects and disconnects signals of many objects:
    every lock of the pool) beside the GUI thread delivering and letting go of background calls: before, ThreadCall's
    _dispose let go of background()'s state first - PySide deleted its receiver with the GIL released, under a
    signal-slot lock, and asked for the GIL in the call's disconnectNotify (6 of 6 runs of 8 s hung)."""
    run_alone("""
        from PySide6.QtCore import QObject
        from sandbox_ai_app import widgets
        stop, made = threading.Event(), [0]

        def storm():
            objects = [QObject() for _ in range(300)]  # (their addresses take every lock of Qt's pool)
            while not stop.is_set():
                for one in objects:
                    one.objectNameChanged.connect(one.deleteLater)  # (the GIL held; the object's lock taken)
                    one.objectNameChanged.disconnect(one.deleteLater)
                    made[0] += 1
        thread = threading.Thread(target=storm, daemon=True)
        thread.start()
        owner, answered = QObject(), [0]
        end = time.monotonic() + SECONDS
        while time.monotonic() < end:
            for _ in range(50):
                widgets.background(lambda: None, owner=owner, done=lambda result, error: answered.__setitem__(
                    0, answered[0] + 1))
            for _ in range(10):
                app.processEvents()
        stop.set()
        thread.join(5)
        deadline = time.monotonic() + 10
        while widgets.ThreadCall.running() and time.monotonic() < deadline:
            app.processEvents()
        app.processEvents()
        assert answered[0] > 100 and made[0] > 100, (answered, made)
        print("ok", answered, made)
        """, seconds=8)


@pytest.mark.parametrize("kind", ["png", "jpeg", "gif", "svg", "svgz"])
def test_an_image_decoded_in_a_thread_never_holds_python_while_qt_takes_a_lock(kind):
    """markdown_view.decode runs in a worker (ImageSource.read). It asked Qt for the format (QImageReader.format(): Qt
    asks every image plugin, the SVG one reads the start through a QTextStream, which connects a signal) with the GIL
    held, beside a GUI thread that deletes objects other objects send to (sendPostedEvents: the GIL released, a
    signal-slot lock held, the sender's Python disconnectNotify asked): 3 of 3 runs of 8 s hung. The format is told
    from the first bytes here, and Qt is given it - no plugin is asked."""
    run_alone(f"""
        import gzip
        from PySide6.QtCore import QBuffer, QCoreApplication, QEvent, QIODevice, QObject, Qt
        from PySide6.QtGui import QImage
        from sandbox_ai_app import markdown_view
        kind = {kind!r}
        if kind == "gif":  # (1 x 1: Qt reads GIF, never writes it)
            import base64
            data = base64.b64decode("R0lGODlhAQABAIAAAP///wAAACH5BAEAAAAALAAAAAABAAEAAAICRAEAOw==")
        elif kind.startswith("svg"):
            data = b'<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"><rect width="4" height="4"/></svg>'
            data = gzip.compress(data) if kind == "svgz" else data
        else:
            image = QImage(4, 4, QImage.Format.Format_RGB32)
            image.fill(Qt.GlobalColor.red)
            buffer = QBuffer()
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            assert image.save(buffer, kind.upper())
            data = bytes(buffer.data())
        found, why = markdown_view.decode(data)
        assert found is not None and found.width() in (1, 4), why
        stop, decoded = threading.Event(), [0]

        def decoder():
            while not stop.is_set():
                assert markdown_view.decode(data)[0] is not None
                decoded[0] += 1
        threads = [threading.Thread(target=decoder, daemon=True) for _ in range(3)]
        for thread in threads:
            thread.start()
        gone, end = 0, time.monotonic() + SECONDS
        while time.monotonic() < end:
            senders = []
            for _ in range(50):
                sender, receiver = QObject(), QObject()
                sender.objectNameChanged.connect(receiver.deleteLater)
                receiver.deleteLater()
                senders.append(sender)
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)  # (the GIL released meanwhile)
            gone += 50
        stop.set()
        for thread in threads:
            thread.join(5)
        assert decoded[0] > 100 and gone > 100, (decoded, gone)
        print("ok", decoded, gone)
        """, seconds=6)
