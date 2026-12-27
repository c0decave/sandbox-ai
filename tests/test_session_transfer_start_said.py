"""While a copied or moved session starts on the host, what the host says is passed on as it comes (review 2 of the
session copy/move, 2026-12-25: a resume that built a missing image there was minutes of silence - the app showed
"Checking and starting…", a terminal nothing)."""
import io
import sys
import time

import pytest

from test_session_state import isolated, m, make_session, put, st  # noqa: F401
from test_session_state_transfer import StreamHost


def test_run_lines_passes_on_what_a_command_says_while_it_runs(monkeypatch):
    hosts = m.hosts()
    code = ("import sys, time\n"
            "print('STEP 1/3: FROM debian', file=sys.stderr, flush=True)\ntime.sleep(0.6)\n"
            "print('STEP 2/3: RUN apt-get', file=sys.stderr, flush=True)\ntime.sleep(0.6)\n"
            "print('started')\nsys.exit(0)\n")
    monkeypatch.setattr(hosts, "argv", lambda name, args, **kw: [sys.executable, "-c", code])
    heard, begun = [], time.monotonic()
    status, out, err = hosts.run_lines("ct1", ["session", "resume", "work"],
                                       lambda line: heard.append((time.monotonic() - begun, line)), timeout=30)
    assert (status, out.strip()) == (0, "started") and "STEP 2/3" in err
    assert [line for _, line in heard] == ["STEP 1/3: FROM debian", "STEP 2/3: RUN apt-get"]
    assert heard[0][0] < 0.5 < heard[1][0], "each line when it was said, not at the end"


def test_run_lines_is_bounded_and_says_a_host_that_was_not_reached(monkeypatch):
    hosts = m.hosts()
    monkeypatch.setattr(hosts, "argv", lambda name, args, **kw: [sys.executable, "-c", "import time; time.sleep(30)"])
    begun = time.monotonic()
    status, _, err = hosts.run_lines("ct1", ["x"], lambda line: None, timeout=1)
    assert status == 124 and "no answer within 1 s" in err and time.monotonic() - begun < 15
    monkeypatch.setattr(hosts, "argv", lambda name, args, **kw: ["/nonexistent/ssh-for-test"])
    assert hosts.run_lines("ct1", ["x"], lambda line: None, timeout=5)[0] == 127


def test_a_copy_passes_on_what_the_host_says_while_it_starts_there(tmp_path, st, monkeypatch, capsys):
    make_session(tmp_path)
    hosts, host = m.hosts(), StreamHost()
    monkeypatch.setattr(hosts, "load", lambda path=None: {"ct1": {}})
    monkeypatch.setattr(hosts, "run", lambda name, args, **kw: host.run(name, args))
    monkeypatch.setattr(hosts, "run_with_stream", host.run_stream)
    asked = []

    def run_lines(name, args, on_line, timeout=900):
        asked.append((name, list(args)))
        for line in ("sandbox-ai: the image claude-sandbox is not built on this host: building it",
                     "STEP 4/19: RUN apt-get install", "\x1b[31mSTEP 5/19\x1b[0m", ""):
            on_line(line)
        return 0, "", ""
    monkeypatch.setattr(hosts, "run_lines", run_lines)
    lines = []
    assert st.transfer(m, "work", "ct1", out=lines.append) == 0
    assert asked == [("ct1", ["session", "resume", "work"])]
    said = capsys.readouterr().err
    assert "ct1: sandbox-ai: the image claude-sandbox is not built on this host: building it" in said
    assert "\x1b" not in said, "what a host says is data: printable only"
    assert any("its conversation continued" in line for line in lines)
