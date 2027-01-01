"""Review 0.2.92, area cli, round 3: the findings fixed (docs/reviews/092/cli-r3.md)."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from test_kits_host import SSH, machine

ROOT = Path(__file__).resolve().parents[1]
QUIET = {"SANDBOX_AI_NO_AUTO_BUILD": "1", "SANDBOX_AI_MCP_NO_IMAGE_CHECK": "1", "SANDBOX_AI_NO_UPDATE_CHECK": "1"}


@pytest.fixture
def laptop(tmp_path):
    """./sandbox-ai on a laptop with the host nas (its sandbox-ai this one, over a stand-in ssh), the host old (its
    sandbox-ai says a failure on standard error only, as one before 0.2.92 did) and gone (no answer over SSH)."""
    home, binary, env = machine(tmp_path / "laptop")
    _, _, nas = machine(tmp_path / "nas")
    _, old_binary, old = machine(tmp_path / "old")
    (old_binary / "sandbox-ai").write_text("#!/bin/sh\necho 'sandbox-ai why: nothing named x runs' >&2\nexit 1\n")
    registry = tmp_path / "registry"
    registry.mkdir()
    for name, there in (("nas", nas), ("old", old)):
        (registry / f"{name}.json").write_text(json.dumps({**there, **QUIET}))
    (binary / "ssh").write_text(SSH.replace("PYTHON", sys.executable, 1))
    (binary / "ssh").chmod(0o755)
    env.update(QUIET, FAKE_HOSTS=str(registry))
    (home / ".config/sandbox-ai").mkdir(parents=True)
    (home / ".config/sandbox-ai/hosts.json").write_text(json.dumps({"version": 1, "hosts": {
        name: {"ssh": f"me@{name}.example", "port": 22} for name in ("nas", "old", "gone")}}))

    def run(*argv):
        return subprocess.run([str(ROOT / "sandbox-ai"), *argv], env=env, cwd=home, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=120)
    return run


def documents(text):
    """The JSON documents on standard output TEXT, one per line (each must be one)."""
    return [json.loads(line) for line in text.splitlines() if line.strip()]


# F1 (hand-over from web r2): a --json command run on a host that failed there printed TWO documents - the host's own
# answer, then this side's {"ok": false, "error": "", "status": N}: the host's output reached the terminal past the
# dispatcher's view of standard output, which took it for empty. hosts run and every HOST:NAME routing (stop, net,
# mcp ...) now answer with exactly one.

@pytest.mark.parametrize("argv, error", [
    (["hosts", "run", "nas", "--", "stop", "alpha", "--json"], "unrecognized arguments: --json"),
    (["stop", "nas:alpha", "--json"], "unrecognized arguments: --json"),
    (["why", "nas:alpha", "--json"], "nothing named alpha"),
    (["net", "show", "nas:alpha", "--json"], "alpha"),
    (["mcp", "exchange", "nas:alpha", "--json"], "alpha"),
])
def test_a_json_command_that_fails_on_a_host_answers_once(laptop, argv, error):
    done = laptop(*argv)
    assert done.returncode != 0, done
    found = documents(done.stdout)
    assert len(found) == 1, done.stdout
    assert found[0]["ok"] is False and error in found[0]["error"], found


def test_a_json_command_that_works_on_a_host_answers_once(laptop):
    done = laptop("hosts", "run", "nas", "--", "secrets", "list", "--json")
    assert done.returncode == 0 and documents(done.stdout) == [[]], done


def test_a_json_command_that_never_reached_its_host_answers_once_from_here(laptop):
    done = laptop("hosts", "run", "gone", "--", "list", "--json")
    assert done.returncode == 255
    found = documents(done.stdout)
    assert len(found) == 1 and found[0]["ok"] is False and "gone" in found[0]["error"], done


def test_a_host_that_answered_nothing_gets_the_answer_from_here_with_what_failed(laptop):
    done = laptop("why", "old:x", "--json")
    assert done.returncode == 1
    found = documents(done.stdout)
    assert len(found) == 1 and found[0]["ok"] is False and found[0]["error"], done  # (never an empty error)
    # (the host's own words when it said any - review 0.2.92 hosts r3 -, else what failed there, naming the host)
    assert "nothing named x runs" in found[0]["error"] or "old" in found[0]["error"], found[0]


# F2: Python's input(PROMPT) writes PROMPT to standard output: a command asked on a terminal whose standard output is
# a pipe or a file (`checkpoint restore NAME --json | jq`) put its question into its answer - the human saw none, the
# reader got "Put these back ...? [y/N] Nothing changed." for JSON. A prompt now goes where the human sees it
# (standard error when that is a terminal), and a --json command's standard output holds its answer alone.

def asked_on_a_terminal(command, env, cwd, answer):
    """COMMAND run with standard input and standard error a terminal and standard output a pipe, ANSWER typed once
    the question came: (exit status, standard output, what the terminal showed)."""
    import pty
    import select
    import time
    leader, follower = pty.openpty()
    process = subprocess.Popen(command, cwd=cwd, env=env, stdin=follower, stderr=follower, stdout=subprocess.PIPE)
    os.close(follower)
    shown, deadline = b"", time.monotonic() + 60
    while b"[y/N]" not in shown and time.monotonic() < deadline and process.poll() is None:
        if select.select([leader], [], [], 0.2)[0]:
            try:
                shown += os.read(leader, 65536)
            except OSError:
                break
    os.write(leader, answer)
    out, _ = process.communicate(timeout=60)
    while select.select([leader], [], [], 0.2)[0]:
        try:
            chunk = os.read(leader, 65536)
        except OSError:
            break
        if not chunk:
            break
        shown += chunk
    os.close(leader)
    return process.returncode, out.decode(), shown.decode(errors="replace")


def test_a_question_on_a_terminal_never_goes_into_a_json_answer(tmp_path):
    from live_fakes import Host
    host = Host(tmp_path / "host")
    host.add_image("localhost/claude-sandbox:latest")
    (host.workspace / "a.txt").write_text("one\n")
    started = host.run("claude", "--no-tmux", "--name", "wiper", "--no-canaries",
                       env={"FAKE_PODMAN_RUN": "0:0", "FAKE_PODMAN_WIPE_WORK": "1"})
    assert started.returncode == 0, started.stderr
    status, out, shown = asked_on_a_terminal(host.command("checkpoint", "restore", "wiper", "--json"), host.env,
                                             host.workspace, b"n\n")
    assert status == 1
    assert "Put these back" in shown and "Put these back" not in out, (out, shown)  # (asked where it is seen)
    [answer] = documents(out)
    assert answer["ok"] is False and "nothing changed" in answer["error"], answer
    assert not (host.workspace / "a.txt").exists(), "declined: nothing restored"


# F3: `hosts run` asks ssh for a terminal there (-tt) whenever standard input is one; a terminal has one stream, so
# a --json command typed on a terminal with its answer to a pipe or a file (`why nas:x --json > out.json`) got the
# host's messages and questions in its answer (and \r\n line ends), unseen by the human. Such a command now runs
# there without a terminal (-T); one whose answer goes to the terminal, and every other command, keep it.

def test_a_json_command_whose_answer_is_piped_gets_no_terminal_on_the_host(tmp_path):
    home, binary, env = machine(tmp_path / "laptop")
    _, _, nas = machine(tmp_path / "nas")
    registry = tmp_path / "registry"
    registry.mkdir()
    (registry / "nas.json").write_text(json.dumps({**nas, **QUIET}))
    (binary / "ssh.py").write_text(SSH.replace("PYTHON", sys.executable, 1))
    (binary / "ssh.py").chmod(0o755)
    log = tmp_path / "ssh.log"
    (binary / "ssh").write_text(f'#!/bin/sh\necho "$1" >> "{log}"\nexec "{binary / "ssh.py"}" "$@"\n')
    (binary / "ssh").chmod(0o755)
    env.update(QUIET, FAKE_HOSTS=str(registry))
    (home / ".config/sandbox-ai").mkdir(parents=True)
    (home / ".config/sandbox-ai/hosts.json").write_text(json.dumps(
        {"version": 1, "hosts": {"nas": {"ssh": "me@nas.example", "port": 22}}}))
    for argv, flag in ((["why", "nas:x", "--json"], "-T"), (["hosts", "run", "nas", "--", "version"], "-tt")):
        log.write_text("")
        import pty
        leader, follower = pty.openpty()
        done = subprocess.run([str(ROOT / "sandbox-ai"), *argv], env=env, cwd=home, stdin=follower,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
        os.close(follower)
        os.close(leader)
        assert log.read_text().split() and set(log.read_text().split()) == {flag}, (argv, log.read_text(), done)


# F4 (low): `sandbox-ai version --json` (an argument version does not take) said so on standard error only.

def test_version_refusing_an_argument_answers_json_too(tmp_path):
    from cli_render_helpers import cli, fake_env
    (tmp_path / "home").mkdir()
    done = cli(fake_env(tmp_path / "home"), "version", "--json")
    assert done.returncode == 2 and "unknown argument" in done.stderr
    [answer] = documents(done.stdout)
    assert answer["ok"] is False and answer["status"] == 2 and "unknown argument '--json'" in answer["error"]
