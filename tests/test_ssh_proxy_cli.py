"""`sandbox-ai ssh-keys sessions | watch | inject | kill | replay` against a real proxy process and the real OpenSSH clients
(runs = the run records the CLI finds a running sandbox by, made up here from the rig's folders)."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

import pytest

from ssh_proxy_rig import Rig, available, waits
from test_ssh_proxy_live import Shell, REAL

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("ssh_proxy_cli_under_test", ROOT / "sandbox" / "ssh_proxy.py")
P = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(P)
KEYS_SPEC = importlib.util.spec_from_file_location("ssh_keys_cli_under_test", ROOT / "sandbox" / "ssh_keys.py")
K = importlib.util.module_from_spec(KEYS_SPEC)
KEYS_SPEC.loader.exec_module(K)

pytestmark = pytest.mark.skipif(not available(), reason="needs asyncssh and the OpenSSH clients (ssh, scp, sftp, ssh-keygen)")


@pytest.fixture
def rig():
    found = Rig().start()
    yield found
    found.stop()


def runs_of(rig):
    return {"run-1": {"name": "web-run", "pod": "agent-run-1", "podman_url": None,
                      "ssh_proxy": {"keys": [{"key": "k1", "container": "agent-run-1-service-sp-k1"}], "ctl": str(rig.dir / "ctl"),
                                    "recordings": str(rig.dir / "rec"), "python": "/opt/sshproxy/bin/python",
                                    "server": "/opt/sandbox-ai/ssh_proxy_server.py"}}}


def parse(*words):
    return K.parser().parse_args(list(words))


class Said(list):
    def __call__(self, text=""):
        self.append(text)


def test_the_commands_are_subcommands_of_ssh_keys():
    for words in (["sessions"], ["watch", "r", "s0001"], ["inject", "r", "s0001", "ls"], ["kill", "r", "--all"],
                  ["replay", "r", "s0001", "--text"]):
        assert parse(*words).command == words[0]


def test_sessions_lists_live_and_ended_ones_of_a_running_sandbox(rig):
    rig.ssh("target", "echo done-session")
    shell = Shell(rig)
    shell.pump(1.5)
    out = Said()
    assert P.sessions_command(parse("sessions", "web-run"), out, runs=runs_of(rig)) == 0
    text = "\n".join(out)
    assert "s0001" in text and "exec" in text and "echo done-session" in text and "ended" in text
    assert "s0002" in text and "shell" in text and "live" in text
    as_json = Said()
    P.sessions_command(parse("sessions", "web-run", "--json", "--live-only"), as_json, runs=runs_of(rig))
    assert [s["id"] for s in json.loads(as_json[0])] == ["s0002"]
    os.kill(shell.pid, 9)
    os.waitpid(shell.pid, 0)


def test_sessions_of_an_ended_run_come_from_its_recordings(rig):
    rig.ssh("target", "echo gone-by")
    out = Said()
    P.sessions_command(parse("sessions", str(rig.dir / "rec")), out, runs={})
    assert "echo gone-by" in "\n".join(out) and "ended closed" in "\n".join(out)


def test_inject_types_into_the_session_and_kill_ends_it(rig):
    shell = Shell(rig)
    shell.pump(1.5)
    out = Said()
    assert P.inject_command(parse("inject", "web-run", "s0001", "echo by-the-human\\n"), out, runs=runs_of(rig)) == 0
    assert "typed" in out[0] and "recorded as yours" in out[0]
    assert shell.pump(5, until=b"by-the-human")
    assert P.kill_command(parse("kill", "web-run", "s0001"), out, runs=runs_of(rig)) == 0
    assert "s0001" in out[-1]
    assert shell.done() is not None
    typed = [e for e in rig.of("inject")]
    assert typed and typed[0]["by"] == "human"


def test_inject_needs_a_text_and_a_known_session(rig):
    with pytest.raises(ValueError, match="what to type"):
        P.inject_command(parse("inject", "web-run", "s0001"), Said(), runs=runs_of(rig))
    with pytest.raises(ValueError, match="no session"):
        P.inject_command(parse("inject", "web-run", "s0042", "x"), Said(), runs=runs_of(rig))
    with pytest.raises(ValueError, match="which session"):
        P.kill_command(parse("kill", "web-run"), Said(), runs=runs_of(rig))


def test_a_wrong_run_name_says_which_runs_have_a_proxy(rig):
    with pytest.raises(ValueError, match="web-run"):
        P.choose_run(P.running_runs(runs_of(rig)), "nope")
    with pytest.raises(ValueError, match="no running sandbox has an SSH proxy"):
        P.choose_run([], None)


def test_watch_shows_the_session_from_its_start_to_its_end(rig):
    shell = Shell(rig)
    shell.pump(1.5)
    shell.type("echo seen-in-the-watch\n")
    shell.pump(1.0, until=b"seen-in-the-watch")
    seen = []
    done = threading.Thread(target=lambda: P.watch_command(parse("watch", "web-run", "s0001"), Said(), runs=runs_of(rig),
                                                           write=seen.append))
    done.start()
    time.sleep(1.0)
    shell.type("echo and-later\n")
    waits(lambda: "and-later" in "".join(seen), 10, "the live part")
    shell.type("exit\n")
    done.join(15)
    assert not done.is_alive()
    text = "".join(seen)
    assert "seen-in-the-watch" in text and "[session s0001 ended" in text


def test_replay_plays_and_prints_a_transcript_with_the_humans_typing_marked(rig):
    shell = Shell(rig)
    shell.pump(1.5)
    shell.type("echo agent-said\n")
    shell.pump(1.0, until=b"agent-said")
    P.inject_command(parse("inject", "web-run", "s0001", "echo human-said", "--enter"), Said(), runs=runs_of(rig))
    shell.pump(1.5, until=b"human-said")
    shell.type("exit\n")
    assert shell.done() == 0
    text = Said()
    assert P.replay_command(parse("replay", "web-run", "s0001", "--text"), text, runs=runs_of(rig)) == 0
    joined = "\n".join(text)
    assert "agent typed: 'echo agent-said" in joined and "human typed: 'echo human-said" in joined
    played = []
    slept = []
    assert P.replay_command(parse("replay", str(rig.dir / "rec"), "s0001", "--speed", "4"), Said(), runs={},
                            write=played.append, sleep=slept.append) == 0
    assert "agent-said" in "".join(played) and "human-said" in "".join(played)
    assert all(delay <= 2.0 / 4 + 1e-9 for delay in slept)      # (--max-idle 2 s, at speed 4)


def test_replay_json_is_the_recording_for_programs(rig):
    rig.ssh("target", "echo for-the-web-player")
    out = Said()
    assert P.replay_command(parse("replay", str(rig.dir / "rec"), "s0001", "--json"), out, runs={}) == 0
    document = json.loads(out[0])
    assert document["session"] == "s0001" and document["header"]["version"] == 2 and document["header"]["command"].startswith("echo")
    assert "for-the-web-player" in "".join(e[2] for e in document["events"] if e[1] == "o")


def test_replay_of_something_that_has_no_recording_says_so(rig):
    rig.ssh("target", "true")
    with pytest.raises(ValueError, match="no recording s0099.cast"):
        P.replay_command(parse("replay", str(rig.dir / "rec"), "s0099"), Said(), runs={})
    with pytest.raises(ValueError, match="no recordings for"):
        P.replay_command(parse("replay", "nothing-like-it", "s0001"), Said(), runs={}, directories=[])


def test_what_the_target_prints_cannot_set_a_title_or_the_clipboard_of_your_terminal(rig):
    rig.ssh("target", "printf '\\033]0;owned\\007\\033]52;c;ZXZpbA==\\007plain\\033[31mred'")
    played = []
    P.replay_command(parse("replay", str(rig.dir / "rec"), "s0001"), Said(), runs={}, write=played.append, sleep=lambda s: None)
    text = "".join(played)
    assert "plain" in text and "\x1b[31m" in text and "\x1b]" not in text and "owned" not in text
    raw = []
    P.replay_command(parse("replay", str(rig.dir / "rec"), "s0001", "--raw"), Said(), runs={}, write=raw.append, sleep=lambda s: None)
    assert "\x1b]0;owned" in "".join(raw)


def test_ssh_keys_log_lists_what_a_proxy_recorded(rig, tmp_path, monkeypatch):
    rig.ssh("target", "echo logged-command")
    source = rig.dir / "rec"
    folder = tmp_path / "logs" / "ssh-20261212-101010-run-1"
    folder.parent.mkdir()
    folder.symlink_to(source)
    records = [e for e in (P.log_entry(event, "2026-12-12T10:10:10Z") for event in P.read_events(source)) if e]
    tools = [(e["tool"], e["what"]) for e in records]
    assert ("login", "as tester") in tools and ("exec", "echo logged-command") in tools
    assert all(e["key"] == "k1" for e in records)
    assert P.log_entry({"type": "pty-resize", "key": "k1"}, "t") is None


def test_the_ctl_bridge_of_the_exec_transport_speaks_the_same_protocol(rig):
    """What podman exec runs where a socket does not cross (macOS): `ctl` pipes standard input to the socket."""
    process = subprocess.Popen([sys.executable, str(ROOT / "sandbox" / "ssh_proxy_server.py"), "ctl", "--ctl-dir",
                                str(rig.dir / "ctl")], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    link = P.Link(exec_argv=None)
    link.process, link.stream = process, P._Pair(process.stdout, process.stdin)
    answer = link.request({"op": "hello"})
    link.close()
    assert answer["ok"] and answer["run"] == "test-run"
