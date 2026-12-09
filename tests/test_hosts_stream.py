"""hosts.run_with_stream: a command on a host whose standard input is written by a function (the state of a session,
packed as it is sent: nothing is kept on this machine), bounded - an overall time and a time without a byte moving
or a word said - and ended with everything it started when the writer is ended (the app's Cancel)."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("hosts_stream_for_tests", ROOT / "sandbox" / "hosts.py")
hosts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hosts)

READER = """
import json, sys
data = sys.stdin.buffer.read()
sys.stderr.write(json.dumps({"event": "phase", "phase": "importing", "text": "kept"}) + "\\n")
sys.stderr.write("a note of the host\\n")
print(json.dumps({"bytes": len(data)}))
sys.exit(3 if data.endswith(b"!") else 0)
"""


def popen_of(script, **fixed):
    """The Popen of the host's command, replaced by a python script that reads standard input."""
    def popen(command, **kwargs):
        return subprocess.Popen([sys.executable, "-c", script], **kwargs)
    return popen


@pytest.fixture(autouse=True)
def an_ssh_command(monkeypatch):
    monkeypatch.setattr(hosts, "argv", lambda name, args, **kw: ["ssh", name, *args])


def test_the_writer_fills_the_standard_input_and_the_answer_comes_back_with_the_hosts_events():
    heard = []

    def writer(stream):
        for _ in range(100):
            stream.write(b"x" * 1000)
    status, out, err = hosts.run_with_stream("ct1", ["session", "import", "-"], writer, timeout=30, idle=30,
                                             on_event=heard.append, popen=popen_of(READER))
    assert status == 0 and json.loads(out) == {"bytes": 100_000}
    assert heard == [{"event": "phase", "phase": "importing", "text": "kept"}]
    assert err == "a note of the host\n", "the progress lines are for on_event, the rest is the error output"


def test_a_host_that_ends_before_the_writer_is_done_is_reported_with_what_it_said():
    script = "import sys; sys.stderr.write('sandbox-ai session: not here\\n'); sys.exit(1)"

    def writer(stream):
        for _ in range(10_000):
            stream.write(b"x" * 100_000)
    status, out, err = hosts.run_with_stream("ct1", ["x"], writer, timeout=30, idle=30, popen=popen_of(script))
    assert status == 1 and "not here" in err


def test_a_writer_that_is_ended_ends_the_connection_and_all_it_started():
    started = []

    def popen(command, **kwargs):
        process = subprocess.Popen([sys.executable, "-c", "import sys, time; sys.stdin.buffer.read(); time.sleep(60)"],
                                   **kwargs)
        started.append(process)
        return process

    class Cancelled(KeyboardInterrupt):
        pass

    def writer(stream):
        stream.write(b"x")
        raise Cancelled("ended by SIGTERM")
    with pytest.raises(Cancelled):
        hosts.run_with_stream("ct1", ["x"], writer, timeout=30, idle=30, popen=popen)
    assert started[0].wait(10) is not None, "the connection is gone"


def test_a_host_that_takes_nothing_for_the_idle_time_is_ended_and_said(monkeypatch):
    script = "import time; time.sleep(60)"  # (never reads: the pipe fills)

    def writer(stream):
        for _ in range(10_000):
            stream.write(b"x" * 100_000)
    begun = time.monotonic()
    status, out, err = hosts.run_with_stream("ct1", ["x"], writer, timeout=60, idle=1, popen=popen_of(script))
    assert status == 124 and time.monotonic() - begun < 20
    assert "took no byte and said nothing for 1 s" in err and "ct1" in err


def test_the_overall_time_ends_it_too():
    script = "import sys, time\nwhile True:\n    sys.stderr.write('.\\n'); sys.stderr.flush(); time.sleep(0.1)"
    begun = time.monotonic()
    status, out, err = hosts.run_with_stream("ct1", ["x"], lambda stream: stream.write(b"x"), timeout=1, idle=30,
                                             popen=popen_of(script))
    assert status == 124 and time.monotonic() - begun < 20 and "no answer within 1 s" in err


def test_ssh_that_is_not_there_is_127():
    def popen(command, **kwargs):
        raise FileNotFoundError(2, "No such file or directory")
    status, out, err = hosts.run_with_stream("ct1", ["x"], lambda stream: None, popen=popen)
    assert status == 127 and "No such file or directory" in err
