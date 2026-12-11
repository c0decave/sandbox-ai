"""Variant 1: the real script as a process (what the container runs, with host paths instead of the container's), the real
ssh-agent and ssh-add under it, and the folder the sockets live in. No Podman, no network; the tests that need OpenSSH
8.9 or later skip where it is absent."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import pytest

from ssh_key_agent_helpers import Host, RealHost, blob_of, fake_private_key, k, keygen, openssh_ok, ROOT

real_openssh = pytest.mark.skipif(not openssh_ok(), reason="OpenSSH 8.9 or later (ssh-agent, ssh-add, ssh-keygen) is "
                                                           "absent")
SCRIPT = str(ROOT / "sandbox" / "ssh_key_agent.py")


@pytest.fixture
def short(monkeypatch):
    """A short private folder (a Unix socket's path is at most about 108 bytes; pytest's tmp_path is long)."""
    directory = tempfile.mkdtemp(prefix="sk-", dir="/tmp")
    monkeypatch.setenv("XDG_RUNTIME_DIR", directory)
    yield Path(directory)
    shutil.rmtree(directory, ignore_errors=True)


def test_a_long_state_folder_falls_back_to_a_short_one(tmp_path, short):
    from test_ssh_key_agent_start import record, run_info
    host = Host()
    text, _ = fake_private_key()
    long_state = short / ("x" * 90)

    def stop(argv, payload, mounts):
        raise RuntimeError("stop here: the folder is what is looked at")
    seen = []
    run = run_info(tmp_path, state_dir=str(long_state))
    original = k.HostSide

    class Looking(original):
        def __init__(self, ctl_dir, *args, **kw):
            seen.append(ctl_dir)
            super().__init__(ctl_dir, *args, **kw)
    k.HostSide = Looking
    try:
        with pytest.raises(RuntimeError, match="stop here"):
            k.prepare_agent_key(run, record(host), text.encode(), spawn=stop)
    finally:
        k.HostSide = original
    assert seen and not seen[0].startswith(str(long_state)) and len(os.path.join(seen[0], "ctl.sock")) <= 107


def process_for(short, host, text, extra=None):
    agent_dir, ctl_dir, key_dir = short / "agent", short / "ctl", short / "keys"
    for folder in (agent_dir, ctl_dir, key_dir):
        folder.mkdir()
    entries = []
    side = k.HostSide(str(ctl_dir), "deploy", entries.append)
    config = {"name": "deploy", "socket": str(agent_dir / "agent.sock"), "ctl": str(ctl_dir / "ctl.sock"),
              "key_dir": str(key_dir), "known_hosts": [host.line()], "destinations": ["host.example.org"],
              "ask_timeout": 5, **(extra or {})}
    process = subprocess.Popen([sys.executable, "-I", "-S", SCRIPT, "serve"], stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    process.stdin.write(json.dumps({"config": config, "key": text}).encode() + b"\n")
    process.stdin.flush()
    return process, side, config, key_dir, entries


@real_openssh
def test_the_real_script_serves_from_its_standard_input_and_ends_when_that_closes(short):
    """`python3 -I -S ssh_key_agent.py serve`: the key and config on stdin, ssh-agent holds the key, the filter's socket
    answers, the end of stdin ends it all (the container ends with the launcher that holds its stdin)."""
    host = RealHost()
    text, line = keygen("ed25519")
    process, side, config, key_dir, entries = process_for(short, host, text)
    try:
        deadline = time.time() + 30
        while k.identities_answer(config["socket"]) != blob_of(line) and time.time() < deadline:
            time.sleep(0.1)
        assert k.identities_answer(config["socket"]) == blob_of(line)
        assert not (key_dir / "id").exists() and not (key_dir / "known_hosts").exists()  # (read once and removed)
        assert (key_dir / "agent.sock").exists()  # (ssh-agent's own socket, in the container's private folder)
        agent_pid = subprocess.run(["pgrep", "-f", str(key_dir / "agent.sock")], capture_output=True, text=True).stdout
        assert agent_pid.split()
        process.stdin.close()
        assert process.wait(timeout=15) == 0
        time.sleep(0.5)
        assert not subprocess.run(["pgrep", "-f", str(key_dir / "agent.sock")], capture_output=True,
                                  text=True).stdout.split()  # (and ssh-agent with it)
    finally:
        if process.poll() is None:
            process.kill()
        side.close()
        host.close()


@real_openssh
def test_the_real_script_refuses_a_key_ssh_add_refuses_and_says_so_without_the_key(short):
    host = RealHost()
    text, _ = fake_private_key()  # (the framing of a key: ssh-add finds no key in it)
    process, side, config, key_dir, entries = process_for(short, host, text)
    try:
        assert process.wait(timeout=30) == 2
        output = process.stdout.read() + process.stderr.read()
        assert b"ssh-add refused the key" in output and text.encode()[40:80] not in output
        assert not (key_dir / "id").exists() and not (key_dir / "known_hosts").exists()
    finally:
        if process.poll() is None:
            process.kill()
        side.close()
        host.close()


def test_the_real_script_refuses_a_broken_key_before_anything_starts(short):
    host = Host()
    process, side, config, key_dir, entries = process_for(short, host, "SECRET-NOT-A-KEY")
    try:
        assert process.wait(timeout=30) == 2  # (stdin stays open, as the launcher holds it)
        output = process.stdout.read() + process.stderr.read()
        assert b"SECRET-NOT-A-KEY" not in output and b"not an OpenSSH private key" in output
        assert not (key_dir / "id").exists()
    finally:
        side.close()
