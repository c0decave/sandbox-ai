"""Weekly bug-class review 2026-12-27, R1-A (class B22, unhandled target states, x launcher/CLI): live commands
for a start that is still starting, through ./sandbox-ai on the fake host (tests/live_fakes.py). The start's run is
registered (launcher.register_run) before its pod and its supervisor are up: in that window every command that asks
the supervisor said "the sandbox does not answer yet ... try again once it is up" - a dead end for a start that is
seconds away from answering."""
import contextlib
import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import time

import pytest

from live_fakes import Host

ROOT = Path(__file__).resolve().parents[1]


class Supervisor:
    """A run's supervisor on its control socket (RUN_DIR/control.sock): every request is answered with ANSWER (a dict,
    "ok": True added); the requests are kept in .seen."""

    def __init__(self, run_dir, answer=None):
        self.seen, self.answer = [], {"ok": True, **(answer or {})}
        self.short = Path(tempfile.mkdtemp(prefix="sup-"))
        (self.short / "d").symlink_to(run_dir)  # (a test's path is longer than a socket's name may be)
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(str(self.short / "d" / "control.sock"))
        self.server.listen(8)
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                client, _ = self.server.accept()
            except OSError:
                return
            with client, contextlib.suppress(OSError, ValueError):
                line = client.makefile("rb").readline()
                self.seen.append(json.loads(line))
                client.sendall(json.dumps(self.answer).encode() + b"\n")

    def close(self):
        self.server.close()


@pytest.fixture
def starting(tmp_path):
    """The session q1 of qwen, still starting: its run is registered, its pod not made yet (pod create waits for the
    file HOLD). (host, env, the run's directory)."""
    from test_live_regressions import Relay, wait_for
    host = Host(tmp_path)
    host.add_image("localhost/qwen-sandbox:latest")
    hold = tmp_path / "hold"
    env = {"FAKE_PODMAN_RUN": "0:120", "FAKE_PODMAN_POD_HOLD": str(hold)}
    start = host.popen("qwen", "--session", "q1", env=env)
    wait_for(lambda: any(call[:2] == ["pod", "create"] for call in host.calls()))
    runs = list((host.runtime / "sandbox-ai/runs").glob("*/run.json"))
    assert len(runs) == 1, runs
    yield host, env, runs[0].parent
    relay = Relay(host.home / ".local/state/sandbox-ai/sessions/q1/tmux/relay/attach.sock")
    hold.write_text("")
    start.communicate(timeout=120)
    host.run("stop", "q1", "--no-keep", env=env)
    relay.close()


def later(seconds, action):
    timer = threading.Timer(seconds, action)
    timer.daemon = True
    timer.start()
    return timer


def test_a_command_for_a_start_whose_supervisor_is_not_up_yet_waits_for_it_and_goes_on(starting):
    """`net show q1` while q1 starts: its supervisor's socket comes 2 s later - the command waits and shows it,
    instead of "does not answer yet ... try again once it is up"."""
    host, env, run_dir = starting
    made = []
    later(2.0, lambda: made.append(Supervisor(run_dir, {"nets": [], "https": [], "tcp": [], "dns": []})))
    began = time.monotonic()
    done = host.run("net", "show", "q1", "--json", env=env, timeout=120)
    try:
        assert done.returncode == 0, done.stderr
        assert "try again once it is up" not in done.stderr
        assert "still starting" in done.stderr, done.stderr  # (said once that it waits)
        assert made and made[0].seen == [{"op": "show"}], made and made[0].seen
        assert time.monotonic() - began < 60
    finally:
        for one in made:
            one.close()


def test_a_supervisor_that_never_comes_up_is_refused_after_a_bounded_wait_with_why(starting):
    host, env, run_dir = starting
    began = time.monotonic()
    done = host.run("mode", "q1", "high", "--json", env=env, timeout=120)
    assert done.returncode == 1
    found = json.loads(done.stdout)
    assert found["code"] == "starting", found
    assert "q1 is still starting" in found["error"] and "try again once it is up" not in found["error"], found
    assert 15 < time.monotonic() - began < 60  # (STARTING_SECONDS: 20)


def test_a_start_that_failed_does_not_wait_for_its_own_supervisor(tmp_path):
    """A start whose pod Podman did not create ends at once: its launcher keeps what the run allowed (keep.py:
    remember_at_end, net show of its own run) - its start is over though START_DONE never came, and nobody's
    supervisor is coming up. It waited the whole STARTING_SECONDS for itself (20 s each failed start; CI #249: the
    presets' journeys ran past the part's hour)."""
    host = Host(tmp_path)
    host.add_image("localhost/claude-sandbox:latest")
    began = time.monotonic()
    done = host.run("claude", "--name", "s1", "--keep", timeout=120)
    assert done.returncode != 0 and "the start stops here: pod create" in done.stderr, done.stderr
    assert "still starting" not in done.stderr, done.stderr
    assert time.monotonic() - began < 15, done.stderr


# --- paused: by the human (sandbox-ai pause), by a canary ----------------------------------------------------------

WHAT = "the canary aws-key was read by cat (pid 41)"


@pytest.fixture(params=["human", "canary"])
def paused(request, tmp_path):
    """The session q1 of qwen, running with a supervisor that answers, then paused - by the human (`sandbox-ai pause
    q1`) or by a canary (its marker as canary.py writes it). (host, env, run dir, supervisor, who)."""
    from test_live_regressions import Relay, wait_for
    host = Host(tmp_path)
    host.add_image("localhost/qwen-sandbox:latest")
    env = {"FAKE_PODMAN_RUN": "0:120"}
    directory = host.home / ".local/state/sandbox-ai/sessions/q1"
    start = host.popen("qwen", "--session", "q1", env=env)
    wait_for(lambda: any(call[:2] == ["pod", "create"] for call in host.calls()))
    relay = Relay(directory / "tmux/relay/attach.sock")
    _, err = start.communicate(timeout=120)
    assert start.returncode == 0, err
    run_dir = next((host.runtime / "sandbox-ai/runs").glob("*/run.json")).parent
    supervisor = Supervisor(run_dir, {"nets": [], "https": [], "tcp": [], "dns": []})
    done = host.run("pause", "q1", env=env)
    assert done.returncode == 0, done.stderr
    if request.param == "canary":
        (directory / "paused").write_text(f"canary\n{WHAT}\n")  # (canary.py: Canaries.pause)
    yield host, env, run_dir, supervisor, request.param
    supervisor.close()
    host.run("stop", "q1", "--no-keep", env=env)
    relay.close()


def test_a_paused_sessions_supervisor_is_never_asked_and_the_refusal_says_whose_pause(paused):
    """`net show` of a session the human paused went to its frozen supervisor on Linux (only a Mac looked at the
    session's paused file): 45 s, then "the sandbox did not answer". A canary's pause is said as the canary's."""
    host, env, run_dir, supervisor, who = paused
    done = host.run("net", "show", "q1", "--json", env=env, timeout=120)
    assert done.returncode == 1 and supervisor.seen == [], (done.stderr, supervisor.seen)
    if who == "human":
        assert "is paused: resume it first (sandbox-ai resume q1)" in done.stderr, done.stderr
    else:
        assert "by a canary" in done.stderr and "sandbox-ai canaries resume q1" in done.stderr, done.stderr


LIVE = {
    "mode": ["mode", "q1", "high", "--json"],
    "mcp attach": ["mcp", "attach", "fetch", "q1", "--live", "--json"],
    "kits attach": ["kits", "attach", "q1", "nokit", "--json"],
    "browser start": ["browser", "start", "q1", "--json"],
    "tor status": ["tor", "status", "q1", "--json"],
    "agents add": ["agents", "add", "q1", "claude", "--json"],
}


@pytest.mark.parametrize("command", sorted(LIVE))
def test_every_live_command_names_a_canarys_pause_with_its_code(paused, command):
    """Each said "q1 is paused: resume it first (sandbox-ai resume q1)" with code paused for a canary's pause too: a
    program then offers the plain resume, which the canary's gate refuses - the canary was never named."""
    host, env, run_dir, supervisor, who = paused
    done = host.run(*LIVE[command], env=env, timeout=120)
    assert done.returncode != 0
    text = done.stdout.strip()
    try:
        found = json.loads(text)
    except ValueError:  # (one JSON line after others)
        found = json.loads(text.splitlines()[-1])
    if who == "canary":
        assert found["code"] == "canary-paused", found
        assert "by a canary" in found["error"] and "canaries resume q1" in found["error"], found
    else:
        assert found["code"] == "paused" and "resume it" in found["error"], found
        assert "(sandbox-ai resume q1)" in found["error"], found


def test_attach_and_shell_name_a_canarys_pause(paused):
    host, env, run_dir, supervisor, who = paused
    for words in (["attach", "q1"], ["shell", "q1", "--", "true"]):
        done = host.run(*words, env=env, timeout=120)
        assert done.returncode != 0
        if who == "canary":
            assert "by a canary" in done.stderr and "canaries resume q1" in done.stderr, done.stderr
        else:
            assert "is paused" in done.stderr and "sandbox-ai resume q1" in done.stderr, done.stderr


def test_no_command_words_a_pause_of_its_own():
    """The one refusal of a paused start is fixes.paused_refusal (the human's pause or a canary's): no site writes
    "is paused: resume it first" itself (a new one would say a canary's pause as the human's) - unless it asks
    fixes.paused_by_canary first (its own words for the human's pause: agents, team)."""
    import re
    found = []
    for path in sorted((ROOT / "sandbox").glob("*.py")):
        if path.name == "fixes.py" or "paused_by_canary(" in path.read_text():
            continue
        for number, line in enumerate(path.read_text().splitlines(), 1):
            if re.search(r"is paused: (resume it first|.*resume it \(sandbox-ai resume)|is paused; run: sandbox-ai "
                         r"resume", line):
                found.append(f"{path.name}:{number}: {line.strip()}")
    assert not found, "\n".join(found)


# --- a running session whose start is over and whose terminal relay is gone -----------------------------------------

@pytest.fixture
def relay_gone(tmp_path):
    """The session q1 of qwen, its start over (start-done), then its terminal relay gone: its sockets removed (its
    sandbox ending, its supervisor still cleaning up). (host, env)."""
    from test_live_regressions import Relay, wait_for
    host = Host(tmp_path)
    host.add_image("localhost/qwen-sandbox:latest")
    env = {"FAKE_PODMAN_RUN": "0:120"}
    directory = host.home / ".local/state/sandbox-ai/sessions/q1"
    start = host.popen("qwen", "--session", "q1", env=env)
    wait_for(lambda: any(call[:2] == ["pod", "create"] for call in host.calls()))
    relay = Relay(directory / "tmux/relay/attach.sock")
    _, err = start.communicate(timeout=120)
    assert start.returncode == 0, err
    assert (directory / "start-done").exists()
    relay.close()
    (directory / "tmux/relay/attach.sock").unlink()
    yield host, env
    host.run("stop", "q1", "--no-keep", env=env)


@pytest.mark.parametrize("words", [["attach", "q1"], ["shell", "q1", "--", "true"]])
def test_a_relay_gone_after_the_start_is_never_waited_for_as_a_start(relay_gone, words):
    """attach and shell waited READY_TIMEOUT (120 s) saying "q1 is still starting; waiting for its terminal" for a
    session whose start was long over (a Mac's path knew START_DONE; this machine's did not): its terminal is gone -
    said as that, at once."""
    host, env = relay_gone
    began = time.monotonic()
    done = host.run(*words, env=env, timeout=200)
    assert done.returncode != 0
    assert "still starting" not in done.stderr, done.stderr
    assert "terminal is gone" in done.stderr or "has no terminal" in done.stderr, done.stderr
    assert time.monotonic() - began < 90, time.monotonic() - began


def test_a_start_whose_agent_ends_at_once_does_not_wait_for_its_own_supervisor(tmp_path):
    """CI #249: the launcher's own end (keep.remember_at_end asks its supervisor what the run released) waited 20 s
    "for its supervisor" when the agent had ended before its terminal was ready: its own start is over, not going on."""
    host = Host(tmp_path)
    host.add_image("localhost/claude-sandbox:latest")
    begun = time.monotonic()
    done = host.run("claude", env={"FAKE_PODMAN_RUN": "143:0"})
    assert "is still starting" not in done.stderr, done.stderr[-2000:]
    assert time.monotonic() - begun < 15, "no wait for a start that is over"
