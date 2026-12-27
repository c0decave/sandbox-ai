"""`sandbox-ai hosts run HOST` with what is on this machine (remote parity, P30 and P31 of 0.2.87): --send-file PATH
sends this machine's file over the connection and the command there reads it where it named PATH;
--web-tunnel forwards the host's web interface (its loopback) to this computer's 127.0.0.1 until Ctrl+C."""
import importlib.util
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("hosts_run_send_file_tests", ROOT / "sandbox" / "hosts.py")
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)

ENTRY = {"ssh": "tester@192.0.2.10", "port": 2222, "identity": "~/.ssh/lab_key"}
THERE = """#!/usr/bin/env python3
import os, stat, sys
for word in sys.argv[2:]:
    path = word.rpartition("=")[2]
    if os.path.isabs(path):
        mode = os.lstat(path)
        print("FILE", os.path.basename(path), stat.S_ISREG(mode.st_mode), oct(mode.st_mode & 0o777),
              oct(os.stat(os.path.dirname(path)).st_mode & 0o777), repr(open(path).read()))
        open(sys.argv[1], "w").write(path)
print("WORDS", sys.argv[2:], "STDIN", repr(sys.stdin.read()))
sys.exit(7 if "fail" in sys.argv else 0)
"""


@pytest.fixture
def host(monkeypatch, tmp_path):
    """The host box: its login shell is this machine's sh (ssh hands it one string), its sandbox-ai a script that
    says what it was given."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    there = tmp_path / "there" / "sandbox-ai"
    there.parent.mkdir()
    there.write_text(THERE)
    there.chmod(0o755)
    monkeypatch.setattr(h, "load", lambda *a: {"box": dict(ENTRY, command=str(there))})
    ran = []

    def ssh_base(entry, tty=False, **kwargs):
        ran.append((entry["ssh"], tty))
        return ["sh", "-c"]
    monkeypatch.setattr(h, "ssh_base", ssh_base)
    return ran


@pytest.fixture
def tunnels(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(h, "load", lambda *a: {"box": dict(ENTRY)})


def test_send_file_gives_this_machines_file_to_the_command_there(host, tmp_path, capfd):
    conf = tmp_path / "my wg's.conf"
    conf.write_text("[Interface]\nfake\n")
    kept = tmp_path / "kept"
    for words in (["run", "--send-file", str(conf), "box", "--", str(kept), "add", "--wireguard", str(conf), "w 1"],
                  ["run", "box", "--send-file", str(conf), "--", str(kept), "add", f"--wire guard={conf}", "w 1"],
                  ["run", "box", f"--send-file={conf}", str(kept), "add", "--wireguard", str(conf), "w 1"]):
        assert h.cli(words, out=print) == 0
        out = capfd.readouterr().out
        # a regular file of its name, this user's alone, in a folder of its own - what a strict reader asks for
        assert "FILE my_wg_s.conf True 0o600 0o700 '[Interface]\\nfake\\n'" in out, out
        assert "'w 1'] STDIN ''" in out and str(conf) not in out, out
        there = Path(kept.read_text())
        assert not there.exists() and not there.parent.exists(), "removed when the command ended"
        assert host[-1] == ("tester@192.0.2.10", False)
    assert h.cli(["run", "box", "--send-file", str(conf), "--", str(kept), "fail", str(conf)], out=print) == 7
    assert not Path(kept.read_text()).parent.exists(), "also after a command that failed"


def test_send_file_refuses_what_it_cannot_send(host, tmp_path):
    conf = tmp_path / "wg.conf"
    conf.write_text("x")
    with pytest.raises(ValueError, match="names it nowhere"):
        h.cli(["run", "box", "--send-file", str(conf), "--", "vpn", "list"], out=print)
    with pytest.raises(ValueError, match="no file"):
        h.cli(["run", "box", "--send-file", str(tmp_path), "--", "kits", "add-skill", str(tmp_path)], out=print)
    with pytest.raises(ValueError, match="no file"):
        h.cli(["run", "box", "--send-file", str(tmp_path / "none"), "--", "x", str(tmp_path / "none")], out=print)
    with pytest.raises(ValueError, match="this machine"):
        h.cli(["run", "local", "--send-file", str(conf), "--", "vpn", "add", "--wireguard", str(conf), "w"], out=print)
    assert host == [], "nothing ran"


def test_web_tunnel_forwards_the_hosts_web_interface_until_it_is_ended(tunnels, capsys, monkeypatch):
    opened = []

    def run(command, *args, **kwargs):
        opened.append(command)
        raise KeyboardInterrupt  # (Ctrl+C ends it)
    monkeypatch.setattr(h.subprocess, "run", run)
    assert h.cli(["run", "box", "--web-tunnel"], out=print) == 0
    assert h.cli(["run", "--web-tunnel", "box", "--", "[::1]:9443"], out=print) == 0
    first, second = opened
    forward = first[first.index("-L") + 1]
    local = int(forward.split(":")[1])
    assert forward == f"127.0.0.1:{local}:127.0.0.1:8443" and "-N" in first and "ExitOnForwardFailure=yes" in first
    assert first[-1] == "tester@192.0.2.10" and first[first.index("-p") + 1] == "2222"
    assert second[second.index("-L") + 1].endswith(":[::1]:9443")
    err = capsys.readouterr().err
    assert f"https://127.0.0.1:{local}" in err and "Ctrl+C" in err


def test_web_tunnel_is_refused_where_it_means_nothing(tunnels):
    with pytest.raises(ValueError, match="needs no tunnel"):
        h.cli(["run", "local", "--web-tunnel"], out=print)
    with pytest.raises(ValueError, match="ADDRESS:PORT"):
        h.cli(["run", "box", "--web-tunnel", "--", "web", "serve"], out=print)
    with pytest.raises(ValueError, match="ADDRESS:PORT"):
        h.cli(["run", "box", "--web-tunnel", "--", "-oProxyCommand=x:1"], out=print)
