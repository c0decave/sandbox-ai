"""The app's log: each entry says when, where (component, file and line) and in which versions."""
import os
import re
import sys
import threading

import pytest

from sandbox_ai_app import applog


class ImagesPage:
    def edited(self):
        self.check_timer.start()


def raised():
    try:
        ImagesPage().edited()
    except AttributeError:
        return sys.exc_info()
    raise AssertionError("no exception")


def test_an_entry_names_time_component_place_and_versions(monkeypatch):
    applog.set_sandbox_ai("0.1.50", "/opt/sandbox-ai")
    text = applog.entry(*raised(), delivered="MainWindow / ImagesPage / CodeEditor")
    first = text.splitlines()[0]
    assert re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}[+-]\d\d:\d\d ERROR \[test_applog\.ImagesPage\.edited\]", first)
    assert "at test_applog.py:" in first and "delivered by MainWindow / ImagesPage / CodeEditor" in first
    assert f"pid {__import__('os').getpid()}" in first and "thread MainThread" in first
    assert "app " in first and "sandbox-ai 0.1.50" in first and "python " in first
    assert "  AttributeError: 'ImagesPage' object has no attribute 'check_timer'" in text
    assert "  | Traceback (most recent call last):" in text  # the whole traceback, marked as part of this entry


def test_the_component_is_the_apps_innermost_frame_not_a_librarys(monkeypatch):
    monkeypatch.setattr(applog, "APP_PACKAGE", "tests")  # this file stands for the app's code
    def library_call(callback):
        callback()
    try:
        library_call(lambda: ImagesPage().edited())
    except AttributeError:
        name, place = applog.component(sys.exc_info()[2])
    assert name == "test_applog.ImagesPage.edited" and place.startswith("test_applog.py:")


def test_hooks_write_entries_and_the_app_goes_on(capsys):
    applog.excepthook(*raised())
    error = capsys.readouterr().err
    assert " ERROR [test_applog.ImagesPage.edited]" in error

    def fails():
        raise ValueError("in a worker")
    worker = threading.Thread(target=fails, name="images-worker")
    previous, threading.excepthook = threading.excepthook, applog.thread_excepthook
    try:
        worker.start()
        worker.join()
    finally:
        threading.excepthook = previous
    error = capsys.readouterr().err
    assert "thread images-worker" in error and "delivered by a thread" in error and "ValueError: in a worker" in error


def test_qt_messages_get_the_same_header(capsys):
    QtCore = pytest.importorskip("PySide6.QtCore")

    class Context:
        category, file, line = "qt.qpa.xcb", "qxcbwindow.cpp", 42
    applog.qt_message(QtCore.QtMsgType.QtWarningMsg, Context(), "could not set geometry")
    error = capsys.readouterr().err
    assert re.search(r"\d\d:\d\d\.\d{3}[+-]\d\d:\d\d WARNING \[qt\.qpa\.xcb qxcbwindow\.cpp:42\]", error)
    assert "  could not set geometry" in error
    applog.qt_message(QtCore.QtMsgType.QtDebugMsg, Context(), "noise")
    assert capsys.readouterr().err == ""  # debug only with --debug


def test_a_crash_of_the_process_leaves_the_python_stack_in_the_log(tmp_path):
    """A segfault (as on a theme change in 0.1.46) used to leave nothing: faulthandler writes every thread's
    Python stack into app.log."""
    import os
    import subprocess
    script = ("import sys; sys.path.insert(0, %r)\n"
              "from sandbox_ai_app import applog\n"
              "applog.install()\n"
              "import ctypes; ctypes.string_at(0)\n") % str(__import__("pathlib").Path(applog.__file__).parents[1])
    done = subprocess.run([sys.executable, "-c", script], env={**os.environ, "XDG_STATE_HOME": str(tmp_path)},
                          capture_output=True, text=True, timeout=60)
    assert done.returncode != 0
    log = (tmp_path / "sandbox-ai" / "app.log").read_text()
    assert " INFO [start]" in log and "Fatal Python error: Segmentation fault" in log and "Current thread" in log


@pytest.mark.skipif(not hasattr(__import__("signal"), "SIGTRAP"), reason="no SIGTRAP here")
def test_a_trap_of_chromium_leaves_the_python_stack_in_the_log_too(tmp_path):
    """Chromium (QtWebEngine runs inside the app's process) ends the process on a failed check with a trap
    instruction: SIGTRAP, which faulthandler.enable() does not watch - the app was gone without a line in app.log.
    It is watched as well; the process still ends by the trap."""
    import os
    import signal
    import subprocess
    script = ("import sys; sys.path.insert(0, %r)\n"
              "from sandbox_ai_app import applog\n"
              "applog.install()\n"
              "import os, signal; os.kill(os.getpid(), signal.SIGTRAP)\n"
              "print('went on')\n") % str(__import__("pathlib").Path(applog.__file__).parents[1])
    done = subprocess.run([sys.executable, "-c", script], env={**os.environ, "XDG_STATE_HOME": str(tmp_path)},
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == -signal.SIGTRAP and "went on" not in done.stdout
    log = (tmp_path / "sandbox-ai" / "app.log").read_text()
    assert "Current thread" in log and "<module>" in log, log


@pytest.mark.skipif(not hasattr(__import__("signal"), "SIGUSR1"), reason="no SIGUSR1 here")
def test_kill_usr1_writes_every_threads_stack_into_the_log_and_the_app_goes_on(tmp_path):
    """User 2026-12-13: "kann kill -USR1 crashlogs schreiben?" - `kill -USR1 PID` writes the Python stack of every
    thread into app.log (also while the main thread hangs: faulthandler writes from the signal itself) and the app
    runs on; without it SIGUSR1's default ended the app. Twice works too."""
    import os
    import signal
    import subprocess
    script = ("import sys, threading, time; sys.path.insert(0, %r)\n"
              "from sandbox_ai_app import applog\n"
              "applog.install()\n"
              "def worker_waits():\n"
              "    time.sleep(30)\n"
              "threading.Thread(target=worker_waits, daemon=True).start()\n"
              "import os, signal\n"
              "time.sleep(0.2)\n"
              "os.kill(os.getpid(), signal.SIGUSR1)\n"
              "os.kill(os.getpid(), signal.SIGUSR1)\n"
              "print('went on')\n") % str(__import__("pathlib").Path(applog.__file__).parents[1])
    done = subprocess.run([sys.executable, "-c", script], env={**os.environ, "XDG_STATE_HOME": str(tmp_path)},
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and "went on" in done.stdout, (done.returncode, done.stderr[-2000:])
    log = (tmp_path / "sandbox-ai" / "app.log").read_text()
    assert log.count("Current thread") == 2 and "worker_waits" in log, log
    assert "kill -USR1" in log  # (the start's line says how to get the stacks of a hanging app)


def test_the_app_keeps_its_own_log_rotated(tmp_path, monkeypatch):
    path = tmp_path / "app.log"
    path.write_text("x" * 100)
    applog.rotate(path, limit=50, keep=2)
    assert not path.exists() and (tmp_path / "app.log.1").read_text() == "x" * 100
    stream = applog.open_log(path)
    stream.write("line\n")
    stream.close()
    assert path.read_text() == "line\n" and oct(path.stat().st_mode & 0o777) == "0o600"
    link = tmp_path / "linked.log"
    link.symlink_to(tmp_path / "elsewhere")
    assert applog.open_log(link) is None  # never through a link


def test_the_log_is_rotated_while_the_app_runs(tmp_path, monkeypatch):
    """Stability review 2: app.log was rotated only at a start. An app that runs for weeks in the tray - with debug
    lines twice a second, or an error repeated every second - filled the disk with it. Now it is rotated again once
    it is larger than LOG_LIMIT; a second app writing the same log never makes it grow without bound either."""
    path = tmp_path / "app.log"
    monkeypatch.setattr(applog, "LOG_LIMIT", 1000)
    monkeypatch.setattr(applog, "_path", path)
    monkeypatch.setattr(applog, "_file", applog.open_log(path))
    other = applog.open_log(path)  # a second app's
    monkeypatch.setattr(sys, "stderr", open(tmp_path / "stderr", "w"))  # (not the test's output)
    line = "x" * 99 + "\n"
    for _ in range(100):
        applog.write(line)
        other.write(line)
        other.flush()
        if os.fstat(other.fileno()).st_size > applog.LOG_LIMIT:  # what keep_rotated does in the other app
            other.close()
            applog.rotate(path, applog.LOG_LIMIT, applog.LOG_KEEP)
            other = applog.open_log(path)
    sizes = [p.stat().st_size for p in tmp_path.glob("app.log*")]
    assert len(sizes) <= applog.LOG_KEEP + 1 and max(sizes) <= 2 * applog.LOG_LIMIT + 2 * len(line), sizes
    assert path.stat().st_size <= 2 * applog.LOG_LIMIT
    other.close()
    applog._file.close()


def test_debug_mode_logs_each_step_with_its_component(capsys, monkeypatch):
    monkeypatch.delenv("SANDBOX_AI_APP_DEBUG", raising=False)
    applog.set_debug(False)
    monkeypatch.setattr(applog, "_debug", False)
    applog.debug("page", key="images")
    assert capsys.readouterr().err == ""  # off: nothing
    applog.set_debug(True)
    try:
        applog.debug("page", key="images")
        err = capsys.readouterr().err
        assert " DEBUG [test_applog.test_debug_mode_logs_each_step_with_its_component]" in err
        assert "  page key='images'" in err
    finally:
        applog.set_debug(False)
        monkeypatch.delenv("SANDBOX_AI_APP_DEBUG", raising=False)


PLAIN = "plain-" + "but-secret"
SECRET = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"


def test_an_unhandled_error_never_writes_a_secret_into_the_log(capsys, monkeypatch):
    """A slot or thread that dies with a failed command (CalledProcessError: its text is the whole command as a Python
    list, the value of --token in it) or with a message that quotes a credential: the entry is written masked."""
    import subprocess
    monkeypatch.setattr(applog, "_listeners", [])

    def fails():
        raise subprocess.CalledProcessError(1, ["sandbox-ai", "secrets", "add", "--token", PLAIN],
                                            stderr=f"denied for {SECRET}")
    try:
        fails()
    except subprocess.CalledProcessError:
        text = applog.entry(*sys.exc_info())
    assert PLAIN not in text and SECRET not in text
    assert "CalledProcessError" in text and "secrets add" in text and "exit status 1" in text

    try:
        try:
            raise ValueError(f"login failed with Authorization: Bearer {SECRET}")
        except ValueError as exc:
            raise RuntimeError("could not sign in") from exc
    except RuntimeError:
        text = applog.entry(*sys.exc_info())
    assert SECRET not in text and "could not sign in" in text and "login failed" in text


def test_a_message_that_quotes_a_credential_is_masked_by_the_writer(capsys, monkeypatch):
    """The callers mask what they log (argv_text, tail, error_text): the writer is the second wall - a token's shape,
    a URL's password and a bearer header never pass it - and an ordinary message is written as it is."""
    seen = []
    monkeypatch.setattr(applog, "_listeners", [])
    monkeypatch.setattr(applog, "_repeat", {"key": None, "count": 0, "since": 0.0})
    applog.add_listener(lambda found: seen.append(found["message"]))
    applog.log("INFO", "test", f"cloning https://me:{'hunter' + '2pass'}@example.org/r.git with {SECRET}")
    applog.log("INFO", "test", "tokens: 5 used of 100")
    error = capsys.readouterr().err
    assert SECRET not in error and "hunter2pass" not in error and not any(SECRET in item for item in seen)
    assert "tokens: 5 used of 100" in error
