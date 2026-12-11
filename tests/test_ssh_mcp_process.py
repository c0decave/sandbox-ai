"""The SSH MCP server with its real Runner, against fake `ssh` and `ssh-keyscan` programs (python scripts in a folder that is its
PATH): what the real process does with the argv it builds - standard input to the remote command, a bounded output, a timeout
that ends the whole group, a download cut at its limit - and the server as a process on standard input and output (the way a
container runs it): the key out of its environment into a file, the handshake, a call. No network, no Podman, no real ssh."""
import base64
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ssh_mcp_for_process_tests", ROOT / "sandbox" / "ssh_mcp.py")
ssh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ssh)

BLOB = base64.b64encode(b"\0\0\0\x0bssh-ed25519\0\0\0\x20" + bytes(range(64, 96))).decode()
FAKE_SSH = f"""#!{sys.executable}
import json, os, sys, time
argv = sys.argv[1:]
host, remote = argv[-2], argv[-1]
log = os.environ.get("FAKE_SSH_LOG") or "{{log}}"
with open(log, "a") as stream:
    stream.write(json.dumps({{"argv": argv, "env": sorted(os.environ)}}) + "\\n")
if remote.startswith("cat -- "):
    sys.stdout.write("x" * int(open("{{size}}").read() or 0))
elif remote.startswith("cat > "):
    data = sys.stdin.buffer.read()
    open("{{sink}}", "wb").write(data)
elif remote == "sleep":
    time.sleep(30)
elif remote == "flood":
    sys.stdout.write("y" * 1000000)
else:
    sys.stdout.write("ran: " + remote + "\\n")
    sys.stderr.write("warned\\n")
    sys.exit(3 if "fail" in remote else 0)
"""
FAKE_KEYSCAN = f"""#!{sys.executable}
import sys
print("www.example.org ssh-ed25519 {BLOB}")
"""


@pytest.fixture
def world(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log, sink, size = tmp_path / "ssh.log", tmp_path / "sink", tmp_path / "size"
    size.write_text("0")
    for name, text in (("ssh", FAKE_SSH.replace("{log}", str(log)).replace("{sink}", str(sink)).replace("{size}", str(size))),
                       ("ssh-keyscan", FAKE_KEYSCAN)):
        (bin_dir / name).write_text(text)
        (bin_dir / name).chmod(0o755)
    monkeypatch.setattr(ssh, "SEARCH_PATH", str(bin_dir))
    work = tmp_path / "work"
    work.mkdir()
    server = ssh.Server({"targets": ["deploy@www.example.org"], "known_hosts": [f"www.example.org ssh-ed25519 {BLOB}"]},
                        tmp_path / "key", tmp_path / "state", work=str(work))
    return server, work, log, sink, size


def calls(log):
    return [json.loads(line) for line in log.read_text().splitlines()]


def test_the_real_runner_runs_the_program_and_answers_status_and_both_streams(world):
    server, _work, log, *_ = world
    result = server.call("ssh_exec", {"target": "deploy@www.example.org", "command": "uname fail"})
    assert result["isError"] and result["structuredContent"]["exit_status"] == 3
    assert result["structuredContent"]["stdout"] == "ran: uname fail\n" and result["structuredContent"]["stderr"] == "warned\n"
    (call,) = calls(log)
    assert call["argv"][-2:] == ["www.example.org", "uname fail"] and "-A" not in call["argv"]
    assert call["env"] and set(call["env"]) <= {"PATH", "LANG", "HOME", "LC_CTYPE", "LC_ALL"}, "no key, no agent, no variable of ours"


def test_an_output_beyond_its_limit_is_cut_and_the_command_that_never_ends_is_ended(world, monkeypatch):
    server, *_ = world
    flood = server.call("ssh_exec", {"target": "deploy@www.example.org", "command": "flood"})
    assert len(flood["structuredContent"]["stdout"]) == ssh.OUTPUT_LIMIT and flood["structuredContent"]["truncated"]
    assert "[output cut" in flood["content"][0]["text"]
    begun = time.monotonic()
    slow = server.call("ssh_exec", {"target": "deploy@www.example.org", "command": "sleep", "timeout": 1})
    assert slow["structuredContent"]["timed_out"] and time.monotonic() - begun < 20, "ended, not waited for"


def test_an_upload_reaches_the_remote_command_as_standard_input_and_a_download_is_cut_at_its_limit(world):
    server, work, log, sink, size = world
    (work / "app.bin").write_bytes(b"\x00payload\xff")
    assert not server.call("ssh_upload", {"target": "deploy@www.example.org", "local_path": "app.bin",
                                          "remote_path": "/srv/app.bin"})["isError"]
    assert sink.read_bytes() == b"\x00payload\xff"
    size.write_text("100")
    done = server.call("ssh_download", {"target": "deploy@www.example.org", "remote_path": "/srv/big", "local_path": "got.txt"})
    assert not done["isError"] and (work / "got.txt").read_bytes() == b"x" * 100
    server.max_transfer = 50
    cut = server.call("ssh_download", {"target": "deploy@www.example.org", "remote_path": "/srv/big", "local_path": "cut.txt"})
    assert "ssh-size-limit" in cut["content"][0]["text"] and not (work / "cut.txt").exists()
    assert not list(work.glob("*.sandbox-ai-part"))


def test_targets_scan_with_the_real_runner_and_pin_what_the_target_offers(tmp_path, monkeypatch, world):
    _, work, *_ = world
    server = ssh.Server({"targets": ["www.example.org"]}, tmp_path / "key2", tmp_path / "state2", work=str(work))
    listed = server.call("ssh_targets", {})
    fingerprint = listed["structuredContent"]["targets"][0]["offered"][0]["fingerprint"]
    assert fingerprint == ssh.fingerprint(BLOB) and not listed["structuredContent"]["targets"][0]["pinned"]
    assert not server.call("ssh_pin_host", {"target": "www.example.org", "fingerprint": fingerprint})["isError"]
    assert server.call("ssh_exec", {"target": "www.example.org", "command": "id"})["structuredContent"]["exit_status"] == 0


PRIVATE = "-----BEGIN " + "OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXk=\n-----END OPENSSH PRIVATE KEY-----"


def test_the_server_as_a_process_takes_the_key_into_a_file_and_answers_on_standard_output(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "ssh.log"
    (bin_dir / "ssh").write_text(FAKE_SSH.replace("{log}", str(log)).replace("{sink}", str(tmp_path / "s")).replace(
        "{size}", str(tmp_path / "z")))
    (bin_dir / "ssh").chmod(0o755)
    runner = tmp_path / "run.py"  # (the container's own python path is the fake bin: the module's constant, set before main)
    runner.write_text(f"import importlib.util, sys\nspec = importlib.util.spec_from_file_location('m', {str(ROOT / 'sandbox' / 'ssh_mcp.py')!r})\n"
                      f"m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\nm.SEARCH_PATH = {str(bin_dir)!r}\n"
                      "sys.exit(m.main())\n")
    environment = {**os.environ, ssh.KEY_ENV: base64.b64encode(PRIVATE.encode()).decode(), ssh.GUARD_ENV: "{}",
                   ssh.CONFIG_ENV: json.dumps({"targets": ["deploy@www.example.org"],
                                               "known_hosts": [f"www.example.org ssh-ed25519 {BLOB}"]})}
    messages = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "ssh_exec", "arguments": {
                    "target": "deploy@www.example.org", "command": "ls /srv"}}},
                {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "ssh_exec", "arguments": {
                    "target": "deploy@www.example.org", "command": "cat ~/.ssh/id_rsa"}}}]
    done = subprocess.run([sys.executable, "-I", str(runner)], input="".join(json.dumps(m) + "\n" for m in messages),
                          capture_output=True, text=True, env=environment, timeout=60)
    assert done.returncode == 0, done.stderr
    answers = {answer["id"]: answer["result"] for answer in map(json.loads, done.stdout.splitlines())}
    assert answers[1]["serverInfo"]["name"] == "sandbox-ai-ssh" and len(answers[2]["tools"]) == 6
    assert "ran: ls /srv" in answers[3]["content"][0]["text"]
    assert answers[4]["isError"] and answers[4]["content"][0]["text"].startswith(ssh.REFUSED + " ssh-key-like-command")
    (call,) = calls(log)
    key_file = Path(call["argv"][call["argv"].index("-i") + 1])
    assert key_file.name == "key" and not key_file.exists(), "the file of the key (tmpfs) is gone with the process"
    assert "PRIVATE KEY" not in done.stdout + done.stderr and "b3BlbnNzaC1rZXk" not in done.stdout + done.stderr
    assert "sandbox-ai-ssh-" in str(key_file.parent) and ssh.KEY_ENV not in call["env"]


def test_the_key_file_of_a_running_server_is_0400_in_a_folder_of_its_own(tmp_path):
    base = tmp_path / "ssh"
    path = ssh.take_key({ssh.KEY_ENV: base64.b64encode(PRIVATE.encode()).decode()}, base)
    assert stat.S_IMODE(path.stat().st_mode) == 0o400 and stat.S_IMODE(base.stat().st_mode) == 0o700
