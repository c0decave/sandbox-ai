"""Does a sandbox on a host go on when the app - or the SSH connection it started from - is gone? (user question
2026-12-09.) A session's supervisor is started in a session of its own, with no terminal and no pipe of the connection
(sessions.launch), so closing the terminal, the app or the connection does not reach it; what can still end it is the
host's own user session when linger is off (systemd stops it at the last logout, and rootless Podman with it): said
once, at the start, when it was made over SSH."""
import importlib.util
import os
from pathlib import Path
import signal
import subprocess
import sys
import textwrap
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_sessions_survive_test", ROOT / "sandbox/sessions.py")
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)
ENDCAUSE = importlib.util.spec_from_file_location("sandbox_endcause_survive_test", ROOT / "sandbox/endcause.py")
endcause = importlib.util.module_from_spec(ENDCAUSE)
ENDCAUSE.loader.exec_module(endcause)

SCRIPT = textwrap.dedent("""
    import importlib.util, os, subprocess, sys, time
    spec = importlib.util.spec_from_file_location("s", {sessions!r})
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    real = subprocess.Popen
    m.subprocess.Popen = lambda cmd, **kwargs: real(["sleep", "120"], **kwargs)  # (the supervisor: a process that stays)
    m.wait_ready = lambda *a, **k: None
    m.clear_stale_pod = lambda *a, **k: None
    m.watch_supervisor = lambda *a, **k: None
    directory = m.session_dir("s")
    for path in (directory, directory / "home", directory / "tmux"):
        path.mkdir(parents=True, exist_ok=True)
    data = {{"agent": "codex", "options": ["--workspace", "/srv/w"], "agent_args": [], "backend": "podman",
             "workspace": "/srv/w", "cwd": "/", "created": "2026-10-31T00:00:00Z", "pod": "agent-session-s"}}
    m.save("s", data)
    m.launch("s", data, [])
    print(m.load("s")["pid"], flush=True)
    time.sleep(120)
""")


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_a_supervisor_survives_the_end_of_the_connection_that_started_it(tmp_path):
    """The start's terminal (the app's tab: ssh -tt HOST sandbox-ai ...) is a login session of the host: when the
    connection ends, its processes are hung up and killed. The supervisor is not among them."""
    env = {**os.environ, "XDG_STATE_HOME": str(tmp_path / "state"), "XDG_CONFIG_HOME": str(tmp_path / "config")}
    login = subprocess.Popen([sys.executable, "-c", SCRIPT.format(sessions=str(ROOT / "sandbox/sessions.py"))],
                             stdout=subprocess.PIPE, text=True, env=env, start_new_session=True,  # (sshd's login)
                             stderr=subprocess.DEVNULL)
    supervisor = None
    try:
        supervisor = int(login.stdout.readline())
        assert alive(supervisor) and os.getsid(supervisor) != os.getsid(login.pid), "a session of its own"
        os.killpg(login.pid, signal.SIGHUP)  # (the connection is gone: sshd hangs up the login's group, then ends it)
        time.sleep(0.3)
        os.killpg(login.pid, signal.SIGKILL)
        login.wait(10)
        assert alive(supervisor), "the sandbox goes on"
    finally:
        if supervisor:
            try:
                os.kill(supervisor, signal.SIGKILL)
            except ProcessLookupError:
                pass
        login.kill()


def test_the_supervisor_has_no_pipe_of_the_connection_and_no_terminal(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))

    def popen(cmd, **kwargs):
        seen.update(kwargs)
        (m.session_dir("s") / "tmux" / "relay").mkdir(exist_ok=True)
        (m.session_dir("s") / "tmux" / "relay" / "attach.sock").touch()
        return type("P", (), {"pid": 4242, "poll": lambda self: None})()
    monkeypatch.setattr(m.subprocess, "Popen", popen)
    monkeypatch.setattr(m, "clear_stale_pod", lambda *a: None)
    monkeypatch.setattr(m, "watch_supervisor", lambda *a: None)
    directory = m.session_dir("s")
    for path in (directory, directory / "home", directory / "tmux"):
        path.mkdir(parents=True, exist_ok=True)
    data = {"agent": "codex", "options": ["--workspace", "/srv/w"], "agent_args": [], "backend": "podman",
            "workspace": "/srv/w", "cwd": "/", "created": "2026-10-31T00:00:00Z", "pod": "agent-session-s"}
    m.save("s", data)
    m.launch("s", data, [])
    assert seen["start_new_session"] is True and seen["stdin"] == subprocess.DEVNULL
    for stream in ("stdout", "stderr"):
        assert seen[stream].name == str(directory / "supervisor.log"), "its output goes to its own log, not a pipe"
    assert "close_fds" not in seen or seen["close_fds"], "no inherited descriptor"


def test_logout_ends_a_sandbox_only_without_linger_and_only_for_a_start_over_ssh(tmp_path):
    linger = tmp_path / "linger"
    linger.mkdir()
    ssh = {"SSH_CONNECTION": "192.0.2.1 5000 192.0.2.9 22", "USER": "dev"}
    said = endcause.logout_ends_sandboxes(ssh, linger, uid=1000)
    assert said and "loginctl enable-linger dev" in said and "SSH" in said and "its sandboxes end" in said
    (linger / "dev").write_text("")
    assert endcause.logout_ends_sandboxes(ssh, linger, uid=1000) is None, "linger keeps the user session"
    (linger / "dev").unlink()
    assert endcause.logout_ends_sandboxes({"USER": "dev"}, linger, uid=1000) is None, "a start on this machine's own session"
    assert endcause.logout_ends_sandboxes(ssh, tmp_path / "none", uid=1000) is None, "no systemd: nothing to say"


def test_a_start_over_ssh_says_once_that_logout_would_end_it(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(m, "logout_note", lambda *a: "its sandboxes end when your last login there ends")
    monkeypatch.setattr(m.subprocess, "Popen", lambda cmd, **kw: (
        (m.session_dir("s") / "tmux" / "relay").mkdir(exist_ok=True),
        (m.session_dir("s") / "tmux" / "relay" / "attach.sock").touch(),
        type("P", (), {"pid": 4242, "poll": lambda self: None})())[2])
    monkeypatch.setattr(m, "clear_stale_pod", lambda *a: None)
    monkeypatch.setattr(m, "watch_supervisor", lambda *a: None)
    directory = m.session_dir("s")
    for path in (directory, directory / "home", directory / "tmux"):
        path.mkdir(parents=True, exist_ok=True)
    data = {"agent": "codex", "options": ["--workspace", "/srv/w"], "agent_args": [], "backend": "podman",
            "workspace": "/srv/w", "cwd": "/", "created": "2026-10-31T00:00:00Z", "pod": "agent-session-s"}
    m.save("s", data)
    m.launch("s", data, [])
    assert "agent-sandbox: warning: its sandboxes end when your last login there ends" in capsys.readouterr().err
