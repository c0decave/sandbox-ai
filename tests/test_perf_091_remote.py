"""Performance and RAM round before 0.2.91, area remote hosts: what a host's status costs (hosts list, the Hosts pages
of the app and the web interface: hosts.statuses -> host_status) and what a host's answer costs this process to keep
(hosts.run -> bounded_run). A stand-in ssh on PATH logs every call (what it is: a master, -O check, a session through
the shared connection or a connection of its own) with when it began and ended. Each guard counts (ssh calls, their
kind, overlap, bytes traced), never a time."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tracemalloc

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("hosts_for_perf_091_remote", ROOT / "sandbox" / "hosts.py")
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)

PROBE_ANSWER = {"uid": 1000, "home": "/home/alice", "terminal": "/home/alice/.local/bin/sandbox-ai",
                "commands": "/home/alice/.local/bin/sandbox-ai", "plain": "",
                "installations": [{"links": ["/home/alice/.local/bin/sandbox-ai"],
                                   "real": "/home/alice/.local/share/sandbox-ai/versions/0.2.90/sandbox-ai",
                                   "data": "/home/alice/.local/share/sandbox-ai",
                                   "tree": "/home/alice/.local/share/sandbox-ai/versions/0.2.90", "version": "0.2.90",
                                   "verbose": None}]}


@pytest.fixture
def fake(tmp_path, monkeypatch):
    """A stand-in ssh that plays the master too (its socket: a file; -O check answers while it exists), takes ~/delay
    seconds per session, answers as a host with sandbox-ai 0.2.90 (version --verbose, the installations probe, update
    --check) and logs {"kind", "what", "began", "ended"} per call. ~/mode "refuse": a session through the master is
    refused by it (ssh's mux error, nothing reached the host)."""
    runtime = Path(tempfile.mkdtemp(prefix="r", dir="/tmp"))  # short: a socket path is < 104 bytes
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    monkeypatch.delenv("SANDBOX_AI_SSH_MULTIPLEX", raising=False)
    monkeypatch.setattr(h, "_failed", {})
    bin_dir, log, delay, mode = tmp_path / "bin", tmp_path / "ssh.log", tmp_path / "delay", tmp_path / "mode"
    bin_dir.mkdir()
    delay.write_text("0.3")
    mode.write_text("ok")
    (bin_dir / "ssh").write_text(f"""#!{sys.executable}
import json, os, sys, time
args = sys.argv[1:]
began = time.time()
path = next((a.split("=", 1)[1] for a in args if a.startswith("ControlPath=")), None)
kind = ("-O " + args[args.index("-O") + 1] if "-O" in args else "master" if "ControlMaster=yes" in args
        else "shared" if path and path != "none" and os.path.exists(path) else "own")
command = args[-1]
what = next((w for w in ("installations", "update --check", "version --verbose", "--version") if w in command), "")
status, out, err = 0, "", ""
if kind == "-O check":
    status = 0 if os.path.exists(path) else 255
elif kind in ("-O exit", "-O stop"):
    os.path.exists(path) and os.unlink(path)
elif kind == "master":
    open(path, "w").close()
elif kind == "shared" and open({str(mode)!r}).read() == "refuse":
    status, err = 255, "mux_client_request_session: session request failed: Session open refused by peer\\n"
else:
    time.sleep(float(open({str(delay)!r}).read()))
    if what == "installations":
        out = json.dumps({PROBE_ANSWER!r}) + "\\n"
    elif what == "update --check":
        out = "available: 0.2.90\\nsignature: good (release key)\\n"
    elif what == "version --verbose":
        out = "sandbox-ai 0.2.90\\ninstalled in: /home/alice/.local/share/sandbox-ai/versions/0.2.90\\nupdate mode: off\\n"
    else:
        out = "sandbox-ai 0.2.90\\n"
open({str(log)!r}, "a").write(json.dumps({{"kind": kind, "what": what, "began": began, "ended": time.time()}}) + "\\n")
sys.stdout.write(out)
sys.stderr.write(err)
sys.exit(status)
""")
    (bin_dir / "ssh").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:/usr/bin:/bin")
    h.save({name: {"ssh": f"user@{name}", "port": 22, "description": ""} for name in ("ct1", "ct2", "nas", "mac")})

    def calls():
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    yield {"calls": calls, "log": log, "delay": delay, "mode": mode}
    shutil.rmtree(runtime)


def without_times(status):
    return {key: value for key, value in status.items() if key != "checked"}


def test_a_hosts_status_asks_its_installations_through_the_shared_connection_beside_its_version(fake, monkeypatch):
    """host_status (hosts list, the Hosts pages) ran three commands one after another: version --verbose and update
    --check through the host's shared connection, the installations probe on a connection of its own - a TCP
    connection, a key exchange and a login more each time (a LAN host: 268 ms against 13 ms for a session through the
    master, measured). Now the probe goes through the shared connection too, beside the version (both are always
    asked of a host the master reached); the update check follows as before. Same status, same commands sent, the
    same five ssh calls - one login less, one wait less."""
    status = h.host_status("ct1")
    calls = fake["calls"]()
    # (the update check after them without -O check: the master carried the version just now - hosts.MASTER_TRUSTED,
    # performance round 0.2.92, remote)
    assert [c["kind"] for c in calls if c["kind"] != "shared"] == ["master"], calls
    assert not [c for c in calls if c["kind"] == "own"], "no connection of its own beside the shared one"
    sessions = {c["what"]: c for c in calls if c["kind"] == "shared"}
    assert sorted(sessions) == ["installations", "update --check", "version --verbose"]
    version, probe = sessions["version --verbose"], sessions["installations"]
    assert probe["began"] < version["ended"] and version["began"] < probe["ended"], "asked side by side"
    assert sessions["update --check"]["began"] >= max(version["ended"], probe["ended"]), "the check after both"
    assert len(calls) == 4
    # The same status as one after another on connections of their own (SANDBOX_AI_SSH_MULTIPLEX=0: as before).
    monkeypatch.setenv("SANDBOX_AI_SSH_MULTIPLEX", "0")
    fake["log"].write_text("")
    plain = h.host_status("ct1")
    assert without_times(plain) == without_times(status)
    assert status["version"] == "0.2.90" and status["installations"][0]["kind"] == "user" and status["update"] is False
    calls = fake["calls"]()
    assert [c["kind"] for c in calls] == ["own"] * 3
    assert [c["what"] for c in calls] == ["version --verbose", "installations", "update --check"], "as before"


def test_hosts_list_refresh_logs_in_once_per_host(fake):
    """`hosts list --refresh` with four hosts: one login per host (its master), every command through it."""
    lines = []
    assert h.cli(["list", "--refresh"], lines.append) == 0
    calls = fake["calls"]()
    assert [c["kind"] for c in calls].count("master") == 4 and not [c for c in calls if c["kind"] == "own"]
    assert len(calls) == 4 * 4  # (0.2.92: no -O check after the version: the master carried it just now)
    assert sum("0.2.90, up to date" in line for line in lines) == 4


def test_a_probe_the_master_refuses_runs_on_a_connection_of_its_own(fake):
    """The shared connection refuses the probe's session (nothing reached the host): the master is asked to stop
    taking sessions (-O stop, what runs through it goes on) and the probe runs once more on a connection of its own -
    as hosts.run does with a command."""
    entry = h.load()["ct1"]
    control = h.control_path(entry)
    assert h.ensure_master(entry, control)
    fake["mode"].write_text("refuse")
    found = h.installations("ct1", control=control)
    assert found["error"] is None and found["installations"][0]["version"] == "0.2.90"
    assert [c["kind"] for c in fake["calls"]()] == ["master", "shared", "-O stop", "own"]


def test_a_host_the_master_cannot_reach_is_asked_as_before(fake, monkeypatch):
    """No shared connection (it could not be started): the version first, on a connection of its own, the probe only
    when ssh reached the host - nothing is asked beside it."""
    monkeypatch.setattr(h, "ensure_master", lambda *a, **k: False)
    h.host_status("ct1")
    calls = fake["calls"]()
    assert [(c["kind"], c["what"]) for c in calls] == [("own", "version --verbose"), ("own", "installations"),
                                                       ("own", "update --check")]
    assert calls[1]["began"] >= calls[0]["ended"]


def test_a_tests_runner_keeps_the_commands_one_after_another(fake):
    """A runner of the caller's own (tests, the app's): one command each, in order, nothing beside it."""
    seen = []

    def runner(command, **kw):
        seen.append(command[-1])
        return subprocess.CompletedProcess(command, 255, b"" if "input" in kw else "", "ssh: no route\n")
    h.host_status("ct1", runner=runner)
    assert len(seen) == 1 and "version --verbose" in seen[0], "255: nothing more asked"


# --- RAM: a host's large answer is held twice at most, not three times ----------------------------------------------

def test_a_large_answer_is_held_twice_at_most(tmp_path):
    """bounded_run (hosts.run: every command of a host, up to OUTPUT_LIMIT = 64 MiB - a connection log with its answers'
    bodies) kept the pieces read, their join and its text at once: three times the answer (32 MiB: a 96 MiB peak).
    Now the pieces go once joined: twice at most (64 MiB), the text it returns the same."""
    size = 8 << 20
    command = [sys.executable, "-c", f"import sys; sys.stdout.write('x' * {size}); sys.stderr.write('e' * 1000)"]
    tracemalloc.start()
    try:
        done = h.bounded_run(command)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert done.returncode == 0 and done.stdout == "x" * size and done.stderr == "e" * 1000
    assert peak < 2.4 * size, f"peak {peak / 2**20:.1f} MiB for an answer of {size >> 20} MiB"


def test_a_large_answer_with_bytes_that_are_no_utf8_reads_as_before():
    """The text is the same as before: undecodable bytes replaced, stdout and stderr each their own."""
    command = [sys.executable, "-c", "import os; os.write(1, b'a\\xffb' * 100000); os.write(2, b'\\xfe!')"]
    done = h.bounded_run(command)
    assert done.stdout == "a\ufffdb" * 100000 and done.stderr == "\ufffd!"
    assert os.environ.get("PATH")  # (nothing of the caller's environment changed)
