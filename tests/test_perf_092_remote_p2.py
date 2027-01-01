"""Performance round 0.2.92, area remote, round p2 (docs/reviews/092/perf-remote-p2.md): `hosts run` and every
HOST:NAME command (main routes them through it).

- `hosts run NAME -- ...` without a terminal (a script, a pipe, --json into a program, the app's streams) opened a
  connection of its own every time, also while the host's shared connection (the app's, the web's, hosts list's)
  answered: now it goes through that one when `ssh -O check` says it is there (the master answers it on this machine,
  no round trip) - on a LAN 0.29 s of handshake -> 0.02 s. None is ever started for it, a terminal never uses it, and
  without a live one the command line is the same as before.
- ssh's own lines that the master took no session are held back: nothing reached the host -> the command runs once
  more on a connection of its own (as hosts.run); ssh connected on its own after them -> they are left out; a command
  that may have run (it answered) is never run twice. Its output passes on byte for byte.

Each guard counts (ssh calls and their kind, the bytes passed on), never a time."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


h = load("hosts_for_perf_092_remote_p2", "hosts.py")


@pytest.fixture
def mux(tmp_path, monkeypatch):
    """A stand-in ssh that plays the master too (its socket: a file; -O check answers while it exists). A session
    through it does what ~/mode says: ok (prints "shared"), refused (the master takes no session: ssh's line, 255),
    fallback (ssh's line, then it connects on its own: "own", 0), late (the command answered, then 255 with a mux
    line: it may have run), bytes (every byte value on standard output). A connection of its own prints "own"."""
    runtime = Path(tempfile.mkdtemp(prefix="r", dir="/tmp"))  # short: a socket path is < 104 bytes
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    monkeypatch.delenv("SANDBOX_AI_SSH_MULTIPLEX", raising=False)
    monkeypatch.delenv("SANDBOX_AI_VIA_HOST", raising=False)
    monkeypatch.setattr(h, "_failed", {})
    monkeypatch.setattr(h, "_carried", {})
    bin_dir, log, mode = tmp_path / "bin", tmp_path / "ssh.log", tmp_path / "mode"
    bin_dir.mkdir()
    mode.write_text("ok")
    (bin_dir / "ssh").write_text(f"""#!{sys.executable}
import os, sys
args = sys.argv[1:]
path = next((a.split("=", 1)[1] for a in args if a.startswith("ControlPath=")), None)
kind = ("-O " + args[args.index("-O") + 1] if "-O" in args else "master" if "ControlMaster=yes" in args
        else "shared" if path and path != "none" and os.path.exists(path) else "own")
open({str(log)!r}, "a").write(kind + (" tty" if "-tt" in args else "") + "\\n")
if kind == "-O check":
    sys.exit(0 if os.path.exists(path) else 255)
if kind in ("-O exit", "-O stop"):
    os.path.exists(path) and os.unlink(path)
    sys.exit(0)
if kind == "master":
    open(path, "w").close()
    sys.exit(0)
mode = open({str(mode)!r}).read() if kind == "shared" else "own"
if mode == "refused":
    sys.stderr.write("mux_client_request_session: session request failed: Session open refused by peer\\n")
    sys.exit(255)
if mode == "fallback":
    sys.stderr.write("mux_client_request_session: session request failed: Session open refused by peer\\n")
    sys.stderr.flush()
    print("own")
    print("its own words", file=sys.stderr)
    sys.exit(0)
if mode == "late":
    print("half", flush=True)
    sys.stderr.write("mux_client_request_session: read from master failed: Broken pipe\\n")
    sys.exit(255)
if mode == "bytes":
    sys.stdout.buffer.write(bytes(range(256)) * 3)
    sys.exit(0)
print("shared" if mode == "ok" else mode)
""")
    (bin_dir / "ssh").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:/usr/bin:/bin")
    h.save({name: {"ssh": f"user@{name}", "port": 22, "description": ""} for name in ("ct1", "nas")})
    monkeypatch.setattr(h.sys.stdin, "isatty", lambda: False, raising=False)

    def calls():
        return log.read_text().splitlines() if log.exists() else []

    def master():  # a live shared connection to nas (the app's, the web's ...)
        open(h.control_path(h.load()["nas"]), "w").close()
    yield {"calls": calls, "log": log, "mode": mode, "master": master}
    shutil.rmtree(runtime)


def hosts_run(capfd, *words):
    status = h.cli(["run", "nas", "--", *words])
    out, err = capfd.readouterr()
    return status, out, err


def test_without_a_live_master_hosts_run_is_one_connection_of_its_own_as_before(mux, capfd):
    assert hosts_run(capfd, "version") == (0, "own\n", "")
    assert mux["calls"]() == ["own"]  # (no socket: not even asked; nothing started for it)


def test_a_live_master_carries_hosts_run_one_local_check_and_one_session(mux, capfd):
    mux["master"]()
    assert hosts_run(capfd, "version") == (0, "shared\n", "")
    assert mux["calls"]() == ["-O check", "shared"]  # (before: "own" - the whole handshake)


def test_a_json_command_into_a_program_goes_through_it_too_and_is_the_answer(mux, capfd):
    mux["master"]()
    assert hosts_run(capfd, "list", "--json")[:2] == (0, "shared\n")
    assert mux["calls"]() == ["-O check", "shared"]


def test_a_terminal_never_uses_the_shared_connection(mux, capfd, monkeypatch):
    mux["master"]()
    monkeypatch.setattr(h.sys.stdin, "isatty", lambda: True, raising=False)
    h.cli(["run", "nas", "--", "version"])
    assert mux["calls"]() == ["own tty"]  # (not even asked)


def test_multiplexing_off_is_never_asked(mux, capfd, monkeypatch):
    mux["master"]()
    monkeypatch.setenv("SANDBOX_AI_SSH_MULTIPLEX", "0")
    assert hosts_run(capfd, "version") == (0, "own\n", "")
    assert mux["calls"]() == ["own"]


def test_a_master_that_does_not_answer_is_left_alone(mux, capfd):
    path = h.control_path(h.load()["nas"])
    mux["master"]()
    mux["log"].write_text("")
    os.unlink(path)  # (gone between: -O check fails)
    assert h.live_master("nas") is None
    assert mux["calls"]() == []
    mux["master"]()
    (mux["log"]).write_text("")
    real = h.subprocess.run
    assert h.live_master("nas", runner=lambda *a, **k: subprocess.CompletedProcess(a, 255)) is None
    assert h.live_master("nas", runner=real)[1] == path
    assert mux["calls"]() == ["-O check"]


def test_a_refused_session_runs_once_more_on_its_own_connection_without_ssh_s_line(mux, capfd):
    mux["master"]()
    mux["mode"].write_text("refused")
    assert hosts_run(capfd, "version") == (0, "own\n", "")
    assert mux["calls"]() == ["-O check", "shared", "-O stop", "own"]


def test_ssh_connecting_on_its_own_after_its_line_says_only_the_command_s_words(mux, capfd):
    mux["master"]()
    mux["mode"].write_text("fallback")
    assert hosts_run(capfd, "version") == (0, "own\n", "its own words\n")
    assert mux["calls"]() == ["-O check", "shared"]


def test_a_command_that_may_have_run_is_never_run_twice(mux, capfd, monkeypatch):
    monkeypatch.setattr(h, "reached_again", lambda *a, **k: False)  # (its look at the host: hosts_run's own test)
    mux["master"]()
    mux["mode"].write_text("late")
    status, out, err = hosts_run(capfd, "version")
    assert (status, out) == (255, "half\n")
    assert "read from master failed" in err  # (ssh's words of why: said)
    assert mux["calls"]() == ["-O check", "shared", "-O stop"]  # (stopped: the next command makes a new one)


def test_output_passes_on_byte_for_byte(mux, capfdbinary):
    mux["master"]()
    mux["mode"].write_text("bytes")
    assert h.cli(["run", "nas", "--", "session", "export", "web", "-"]) == 0
    assert capfdbinary.readouterr().out == bytes(range(256)) * 3
    assert mux["calls"]() == ["-O check", "shared"]


def test_a_partial_first_line_is_held_only_while_it_may_be_ssh_s_own(monkeypatch):
    monkeypatch.setattr(h.passed_on, "refused", [], raising=False)
    monkeypatch.setattr(h.passed_on, "other", False, raising=False)
    assert h.held_back(b"mux_cl", False) == (b"", b"mux_cl")  # (may be ssh's: held)
    assert h.held_back(b"Starting web", False) == (b"Starting web", None)  # (the command's own: at once)
    assert h.held_back(b"Warning: Permanently added 'nas' (ED25519) to the list of known hosts.\nmux", False) == \
        (b"Warning: Permanently added 'nas' (ED25519) to the list of known hosts.\n", b"mux")
    assert h.held_back(b"mux_cl", True) == (b"mux_cl", None)  # (no more comes: written)
    assert h.passed_on.refused == []
    assert h.held_back(b"Control socket connect(/r/x): Connection refused\nerr\n", False) == (b"err\n", None)
    assert h.passed_on.refused == ["Control socket connect(/r/x): Connection refused"] and h.passed_on.other


def test_e2e_hosts_run_through_the_entry_point_takes_the_live_master(mux, tmp_path):
    mux["master"]()
    env = {**os.environ, "PATH": os.environ["PATH"]}
    for key in ("CODEX_HOME", "CLAUDE_CONFIG_DIR", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "OPENAI_API_KEY"):
        env.pop(key, None)
    done = subprocess.run([str(ROOT / "sandbox-ai"), "hosts", "run", "nas", "--", "version"], env=env,
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    assert (done.returncode, done.stdout) == (0, "shared\n"), done.stderr
    assert mux["calls"]() == ["-O check", "shared"]
    done = subprocess.run([str(ROOT / "sandbox-ai"), "stop", "nas:web"], env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=60)  # (HOST:NAME: main routes it to hosts run)
    assert done.stdout == "shared\n", done.stderr
    assert mux["calls"]()[2:] == ["-O check", "shared"]
