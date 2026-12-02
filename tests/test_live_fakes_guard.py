"""No process of a test's fake host outlives the test (tests/live_fakes.py, the guard in conftest.py).

Found 2026-11-20: test_mcp_tool_budget.py's real start with --mcp memory --mcp tasks left both servers' relays (and
their loggers) running for hours, four processes a run. That is the product's design - an MCP server outlives the
start it was started for and serves the next ones (README "Local MCP servers"; the failed start is kept, a resume uses
them) - but a test's host has a HOME of its own: nothing ever uses or stops them again. A test stops what it started
(`sandbox-ai mcp stop NAME`); the guard ends what is left by exact PID and fails that test.
"""
from pathlib import Path
import subprocess
import sys
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_fakes  # noqa: E402


def detached(*words):
    """A process of its own session (as the launcher's background servers are: ppid 1 once it is gone) whose command
    line names WORDS."""
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)", *map(str, words)],
                               start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
    # Its command line once it runs: until its exec it is this pytest's (CI 3.9 2026-12-02: the guard looked before
    # and found nothing to end - which is what it should find then).
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        try:
            if str(words[-1]).encode() in Path(f"/proc/{process.pid}/cmdline").read_bytes():
                break
        except OSError:
            break
        time.sleep(0.02)
    return process


def test_the_processes_naming_a_folder_are_found_and_ended_by_their_pid(tmp_path):
    folder = tmp_path / "host"
    other = tmp_path / "hostess"  # a name that starts with the folder's is another folder
    mine, theirs = detached(folder / "user/.local/state/x.sock"), detached(other)
    try:
        found = live_fakes.naming(folder)
        assert mine.pid in found and str(folder) in found[mine.pid]
        assert theirs.pid not in found
        assert live_fakes.end_processes(found, grace=5) == sorted(found)
        assert mine.wait(10) is not None
        assert theirs.poll() is None, "a process that does not name the folder was ended"
        assert live_fakes.naming(folder) == {}
    finally:
        for process in (mine, theirs):
            if process.poll() is None:
                process.kill()
            process.wait(10)


def test_a_process_that_ends_meanwhile_is_no_leftover(tmp_path):
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.5)", str(tmp_path)])
    try:
        assert live_fakes.outliving(tmp_path, wait=5) == {}
    finally:
        process.wait(10)


def test_the_guard_ends_what_a_host_left_and_says_it(tmp_path):
    host = live_fakes.Host(tmp_path / "host")
    assert host in live_fakes.HOSTS
    left = detached("--internal-mcp-serve", host.home / "server.sock")
    try:
        problems = live_fakes.guard([host], wait=0.2)
        assert len(problems) == 1 and f"PID {left.pid}" in problems[0] and "--internal-mcp-serve" in problems[0]
        assert left.wait(10) is not None
        assert live_fakes.guard([host], wait=0.2) == []
    finally:
        if left.poll() is None:
            left.kill()
        left.wait(10)
        live_fakes.HOSTS.remove(host)


def test_a_host_that_left_nothing_passes_at_once(tmp_path):
    host = live_fakes.Host(tmp_path / "host")
    live_fakes.HOSTS.remove(host)
    begun = time.monotonic()
    assert live_fakes.guard([host]) == [] and time.monotonic() - begun < 2


@pytest.mark.parametrize("text", ["", "x"])
def test_naming_needs_a_folder(text):
    with pytest.raises(ValueError):
        live_fakes.naming(text)


def test_end_everything_ends_what_the_ending_starts_again(tmp_path):
    """A server that starts a new one when it is ended (a supervisor) is gone after the rounds, not only its first
    PID: test_presets_out_of_the_box.py ends each journey's servers with it."""
    folder = tmp_path / "journey"
    code = ("import subprocess, sys, signal, time\n"
            "signal.signal(signal.SIGTERM, lambda *_: subprocess.Popen([sys.executable, '-c', 'import time; "
            "time.sleep(120)', sys.argv[1]], start_new_session=True))\n"
            "time.sleep(120)\n")
    parent = subprocess.Popen([sys.executable, "-c", code, str(folder / "x")], start_new_session=True,
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(0.5)
        assert live_fakes.naming(folder)
        assert live_fakes.end_everything(folder, grace=1.0)
        assert live_fakes.naming(folder) == {}
    finally:
        parent.kill()
        parent.wait(10)
        live_fakes.end_everything(folder, grace=1.0)


@pytest.mark.parametrize("how", ["exit", "exception", "sigterm"])
def test_a_run_that_ends_or_is_terminated_ends_the_servers_of_its_hosts(tmp_path, how):
    """The leak of 2026-11-29: the run was ended (SIGTERM, out of memory) with the servers its hosts started still
    running. A process that made a Host and started a detached server naming its folder leaves none behind - when it
    ends normally, by an exception and when it is terminated."""
    folder = tmp_path / "host"
    script = tmp_path / "run.py"
    script.write_text(
        "import os, signal, subprocess, sys, time\n"
        f"sys.path.insert(0, {str(Path(live_fakes.__file__).parent)!r})\n"
        "import live_fakes\n"
        f"host = live_fakes.Host({str(folder)!r})\n"
        "server = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)', str(host.home / 'x.sock')],"
        " start_new_session=True)\n"
        "print(server.pid, flush=True)\n"
        f"how = {how!r}\n"
        "if how == 'exception':\n    raise RuntimeError('a test died')\n"
        "if how == 'sigterm':\n    time.sleep(120)\n")
    runner = subprocess.Popen([sys.executable, str(script)], stdout=subprocess.PIPE, text=True)
    server = int(runner.stdout.readline())
    try:
        if how == "sigterm":
            time.sleep(0.3)
            runner.terminate()
        runner.wait(30)
        deadline = time.monotonic() + 10
        while Path(f"/proc/{server}").exists() and not live_fakes._zombie(server) and time.monotonic() < deadline:
            time.sleep(0.1)
        assert not Path(f"/proc/{server}").exists() or live_fakes._zombie(server), "the server outlived its run"
    finally:
        live_fakes.end_everything(folder, grace=1.0)
        runner.kill()
        runner.wait(10)
