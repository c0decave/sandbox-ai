"""ARTEX's console of a start on another host (review round 1 of 0.2.84, finding 6): the start there says "the console
is at http://127.0.0.1:8787" - that host's loopback, not this computer's. `sandbox-ai hosts run HOST -- ... --artex`
and `hosts run HOST -- artex console` say how to reach it from here (an SSH tunnel with the real port, as the app
does); `hosts run HOST --artex-tunnel -- artex console RUN` opens that tunnel itself, until Ctrl+C."""
import importlib.util
import json
from pathlib import Path
import socket
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("hosts_artex_tunnel_tests", ROOT / "sandbox" / "hosts.py")
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)

ENTRY = {"ssh": "tester@192.0.2.10", "port": 2222, "identity": "~/.ssh/lab_key"}
CONSOLE = {"run": "codex-1", "name": "lab", "url": "http://127.0.0.1:8790", "user": "ARTEX", "password": "pw-1",
           "container": "c"}


@pytest.fixture
def host(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(h, "load", lambda *a, **k: {"box": dict(ENTRY)})
    ran = []

    def argv(name, args, tty=False, **kwargs):  # the remote sandbox-ai: prints what it would
        ran.append((name, list(args)))
        if list(args[:2]) == ["artex", "console"]:
            text = json.dumps(CONSOLE) if "--json" in args else f"lab: {CONSOLE['url']}\n  password: pw-1"
            return [sys.executable, "-c", f"print({text!r})"]
        return [sys.executable, "-c", "print('agent output')"]
    monkeypatch.setattr(h, "argv", argv)
    return ran


def test_the_console_command_on_a_host_names_the_tunnel_with_the_real_port(host, capsys):
    shown = []
    assert h.cli(["run", "box", "--", "artex", "console", "lab", "--json"], out=shown.append) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["password"] == "pw-1", "its output as it was"
    err = " ".join(captured.err.split())
    assert "ssh -N -L 8790:127.0.0.1:8790 -p 2222 -i" in err and "tester@192.0.2.10" in err, err
    assert "box's 127.0.0.1:8790" in err and "--artex-tunnel" in err and "pw-1" not in err
    assert h.cli(["run", "box", "artex", "console"], out=shown.append) == 0
    assert "ssh -N -L 8790:127.0.0.1:8790" in capsys.readouterr().err


def test_a_start_with_artex_on_a_host_says_where_its_console_is(host, capsys):
    assert h.cli(["run", "box", "--", "codex", "--artex", "--artex-port", "9100"], out=print) == 0
    err = " ".join(capsys.readouterr().err.split())
    assert "ssh -N -L 9100:127.0.0.1:9100 -p 2222" in err and "artex console" in err, err
    assert h.cli(["run", "box", "--", "codex", "--artex"], out=print) == 0
    err = " ".join(capsys.readouterr().err.split())
    assert "ssh -N -L 8787:127.0.0.1:8787" in err and "next free" in err, err
    for start in (["codex", "-ax", "-xp", "9200"], ["codex", "--preset", "artex-pentest", "--artex-port=9200"]):
        assert h.cli(["run", "box", "--", *start], out=print) == 0
        assert "ssh -N -L 9200:127.0.0.1:9200" in capsys.readouterr().err, start
    assert h.cli(["run", "box", "--", "codex", "--", "--artex"], out=print) == 0
    assert "ssh -N" not in capsys.readouterr().err, "--artex of the agent's own words: not ARTEX's"
    assert h.cli(["run", "local", "--", "codex", "--artex"], out=print) == 0
    assert "ssh -N" not in capsys.readouterr().err, "this machine: its own loopback"


def test_artex_tunnel_opens_the_tunnel_to_the_console_until_it_is_ended(host, capsys, monkeypatch):
    opened = []
    real = subprocess.run

    def run(command, *args, **kwargs):
        if command[:1] == ["ssh"]:
            opened.append(command)
            raise KeyboardInterrupt  # (Ctrl+C ends it)
        return real(command, *args, **kwargs)
    monkeypatch.setattr(h.subprocess, "run", run)
    assert h.cli(["run", "box", "--artex-tunnel", "--", "artex", "console", "lab"], out=print) == 0
    [command] = opened
    forward = command[command.index("-L") + 1]
    local = int(forward.split(":")[1])
    assert forward == f"127.0.0.1:{local}:127.0.0.1:8790" and "-N" in command and "ExitOnForwardFailure=yes" in command
    assert command[-1] == "tester@192.0.2.10" and command[command.index("-p") + 1] == "2222"
    err = capsys.readouterr().err
    assert f"http://127.0.0.1:{local}" in err and "Ctrl+C" in err


def test_artex_tunnel_is_refused_where_it_means_nothing(host, capsys):
    with pytest.raises(ValueError, match="--artex-tunnel"):
        h.cli(["run", "box", "--artex-tunnel", "--", "codex", "--artex"], out=print)
    with pytest.raises(ValueError, match="needs no tunnel"):
        h.cli(["run", "local", "--artex-tunnel", "--", "artex", "console"], out=print)


def test_the_tunnel_takes_another_local_port_when_the_console_s_is_taken_here(host):
    taken = socket.socket()
    taken.bind(("127.0.0.1", 0))
    taken.listen(1)
    port = taken.getsockname()[1]
    try:
        assert h.local_port_for(port) != port
    finally:
        taken.close()
    assert h.local_port_for(port) == port


def test_r4_11_the_tunnel_s_command_checks_the_host_key_as_sandbox_ai_does(host):
    """Review round 4 of 0.2.84, finding 11b: sandbox-ai's own ssh to a host checks its key against sandbox-ai's own
    known_hosts too (ssh_base); the tunnel's command said without it asked about a key sandbox-ai already knows."""
    hint = h.artex_ssh_hint("box", 8790)
    known = str(h.known_hosts_file())
    assert f'UserKnownHostsFile="{known}" "~/.ssh/known_hosts"' in hint, hint
    assert hint.startswith("ssh -N -L 8790:127.0.0.1:8790 -p 2222 -i") and hint.endswith("tester@192.0.2.10"), hint


def test_r4_11_the_preset_s_short_option_says_where_the_console_is_too(host, capsys):
    """Finding 11: `-ps artex-pentest` (the short --preset) started ARTEX there without the hint."""
    for start in (["codex", "-ps", "artex-pentest"], ["codex", "-ps=artex-pentest"]):
        assert h.cli(["run", "box", "--", *start], out=print) == 0
        assert "ssh -N -L 8787:127.0.0.1:8787" in capsys.readouterr().err, start
