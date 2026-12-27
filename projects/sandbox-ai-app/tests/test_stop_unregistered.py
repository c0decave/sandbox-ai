"""A start the app could not stop gets a working Stop (dead-end audit r2 S4): a launcher that has not registered with
sandbox-ai (still starting, or started by an older one) has no name `sandbox-ai net stop` could take - Stop was greyed
with "End it in its terminal." Now Stop ends its launcher process as its terminal would (SIGTERM: the launcher stops
its sandbox and cleans up), asked first, and only a process that is such a launcher of this user now."""
import os
import signal
import subprocess
import sys

import pytest

from sandbox_ai_app import backend


def launcher(tmp_path, *options):
    """A process whose command line is a sandbox-ai launcher's (python .../agent_sandbox.py claude ...); it writes
    "ended" when it gets SIGTERM."""
    script = tmp_path / "agent_sandbox.py"
    script.write_text("import signal, sys, time, pathlib\n"
                      "def end(*_):\n"
                      "    pathlib.Path(sys.argv[0]).with_name('ended').write_text('term')\n"
                      "    sys.exit(0)\n"
                      "signal.signal(signal.SIGTERM, end)\n"
                      "print('up', flush=True)\n"
                      "time.sleep(60)\n")
    process = subprocess.Popen([sys.executable, str(script), "claude", *options], stdout=subprocess.PIPE, text=True)
    assert process.stdout.readline().strip() == "up"
    return process


@pytest.mark.skipif(not os.path.isdir("/proc/self"), reason="needs /proc")
def test_the_launcher_gets_its_own_stop_and_ends(tmp_path):
    process = launcher(tmp_path)
    try:
        assert any(pid == process.pid for pid, *_ in backend.launcher_processes())
        assert backend.end_launcher(process.pid) == process.pid
        assert process.wait(10) == 0 and (tmp_path / "ended").read_text() == "term"
    finally:
        process.kill()
        process.wait()
    with pytest.raises(ValueError, match="ended|no sandbox-ai launcher"):
        backend.end_launcher(process.pid)


@pytest.mark.skipif(not os.path.isdir("/proc/self"), reason="needs /proc")
def test_a_process_that_is_no_launcher_is_never_signalled(tmp_path):
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    sent = []

    class Signals:
        SIGTERM = signal.SIGTERM

        @staticmethod
        def pidfd_send_signal(handle, number):
            sent.append(number)
    try:
        with pytest.raises(ValueError, match="no sandbox-ai launcher"):
            backend.end_launcher(other.pid, signals=Signals)
        assert not sent and other.poll() is None
        for bad in (0, 1, -5, "x", None):
            with pytest.raises(ValueError):
                backend.end_launcher(bad, signals=Signals)
    finally:
        other.kill()
        other.wait()


def test_stop_of_a_start_that_has_not_registered_asks_and_ends_its_launcher(monkeypatch, wait, request):
    pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
    if not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"):
        pytest.skip("set SANDBOX_AI_HOME to a sandbox-ai checkout")
    from conftest import read_now
    from sandbox_ai_app import widgets
    window = request.getfixturevalue("window")
    page = window.sandboxes
    starting = backend.Instance("unregistered", "pid:4242", "pid 4242", project="/w", agent="claude",
                                state="starting", pid=4242)
    monkeypatch.setattr(window.sai, "instances", lambda: ([starting], []))
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: [])
    ended = []
    monkeypatch.setattr(window.sai, "end_launcher", lambda pid: ended.append(pid) or pid, raising=False)
    read_now(page)
    assert wait(lambda: page.table.rowCount() == 1, 15)
    page.table.selectRow(0)
    page.update_buttons()
    assert page.stop_button.isEnabled(), page.stop_button.toolTip()
    assert "End it in its terminal" not in page.stop_button.toolTip()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    widgets.SHOWN.clear()
    page.stop()
    assert widgets.SHOWN and "process 4242" in widgets.SHOWN[-1][1] and not ended, "asked first; No: nothing ends"
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    page.stop()
    assert wait(lambda: ended == [4242], 10)


from test_ui import env, fake_run, window  # noqa: E402,F401
