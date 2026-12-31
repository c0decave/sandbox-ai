"""Dead-end round R12 of the 0.2.90 gate (sessions, second pass): `sandbox-ai shell NAME` whose shell relay refused it
- its sandbox ended or hangs while its supervisor still cleans up - said "Start it again: sandbox-ai resume NAME" /
"End it: sandbox-ai stop NAME; then: sandbox-ai resume NAME" to copy, where attach asks once and goes on. Now asked
once on a terminal as attach is: started again (not attached: a shell was asked for), then the shell opens."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

from test_starts import isolated, make_start, sessions  # noqa: E402,F401  (isolated: autouse)

FIXES = sessions.launcher().FIXES


def terminal(monkeypatch, answers):
    asked, queue = [], list(answers)
    monkeypatch.setattr(FIXES, "on_terminal", lambda: True)
    monkeypatch.setattr(FIXES, "answer", lambda question, read=None: asked.append(question) or queue.pop(0))
    monkeypatch.setattr(FIXES, "say", lambda text: asked.append(text))
    return asked


@pytest.fixture
def rig(monkeypatch, tmp_path):
    make_start("s12", tmp_path, pid=4242, ready=True, keep=True, mode="tmux")
    did = {"stopped": [], "resumed": [], "attached": []}
    monkeypatch.setattr(sessions, "stop", lambda name, timeout=30, by=None, canary=False:
                        did["stopped"].append(name) or 0)
    monkeypatch.setattr(sessions, "resume_locked", lambda name, *rest, **more: did["resumed"].append(name) or (0, True))
    monkeypatch.setattr(sessions, "resume", lambda name, *rest, **more: did["attached"].append(name) or 0)
    monkeypatch.setattr(sessions, "status", lambda name, data=None: "stopped" if did["stopped"] else "running")
    return did


def test_a_shell_whose_sandbox_ended_starts_it_again_after_one_question(monkeypatch, rig):
    data = sessions.load("s12")
    monkeypatch.setattr(sessions, "alive", lambda name, data=None: False)
    with pytest.raises(ValueError, match="Start it again"):
        sessions.relay_gone("s12", data, "s12", wait=0, kind="shell")
    asked = terminal(monkeypatch, [""])
    assert sessions.relay_gone("s12", data, "s12", wait=0, kind="shell") is sessions.SHELL_AGAIN
    assert "resume it now and open the shell? [Y/n]" in asked[0]
    assert rig["resumed"] == ["s12"] and rig["attached"] == [], "started again, not attached"


def test_a_shell_whose_sandbox_hangs_stops_and_starts_it_again_after_one_question(monkeypatch, rig):
    data = sessions.load("s12")
    monkeypatch.setattr(sessions, "alive", lambda name, data=None: not rig["stopped"])
    monkeypatch.setattr(sessions, "tmux_ended", lambda name: None)
    with pytest.raises(ValueError, match="End it"):
        sessions.relay_gone("s12", data, "s12", wait=0, kind="shell")
    asked = terminal(monkeypatch, [""])
    assert sessions.relay_gone("s12", data, "s12", wait=0, kind="shell") is sessions.SHELL_AGAIN
    assert "stop it and start it again now and open the shell? [Y/n]" in asked[0]
    assert rig["stopped"] == ["s12"] and rig["resumed"] == ["s12"] and rig["attached"] == []


def test_the_shell_opens_once_it_runs_again(monkeypatch, rig):
    """shell(): the relay refused, relay_gone started it again - the shell is opened anew (the new run's relay)."""
    calls, gone, opened = [], [], []
    monkeypatch.setattr(sessions, "relay_gone", lambda *a, **k: gone.append(k.get("kind")) or sessions.SHELL_AGAIN)
    original = sessions.shell
    monkeypatch.setattr(sessions, "shell", lambda *a, **k: opened.append(a[0]) or original(*a, **k))

    def shell_client(*args, **kwargs):
        calls.append(args)
        if len(calls) == 1:
            raise sessions.launcher().RUNTIME.RelayUnreachable("gone", __import__("errno").ECONNREFUSED)
        return 7
    monkeypatch.setattr(sessions.launcher(), "shell_client", shell_client)
    monkeypatch.setattr(sessions, "wait_for_terminal", lambda *a, **k: None)
    monkeypatch.setattr(sessions, "status", lambda name, data=None: "running")
    monkeypatch.setattr(sessions, "foreground", lambda data: False)
    data = sessions.load("s12")
    data["shell_relay"] = True
    monkeypatch.setattr(sessions, "load", lambda name: data)
    monkeypatch.setattr(sessions, "sealed_relays", lambda data: True)
    monkeypatch.setattr(sessions.launcher(), "machine_record", lambda data: None)
    assert sessions.shell("s12", tty=False) == 7 and len(calls) == 2
    assert gone == ["shell"] and opened == ["s12", "s12"], "opened anew (the new run's relay), not retried blindly"


# --- a restart that would not find room: gc --check offered, then the restart goes on ---------------------------------

def test_a_restart_without_room_offers_the_clean_up_and_goes_on(monkeypatch, tmp_path):
    """resume --restart said "a new start would not find room: ... Free space - sandbox-ai gc --check shows what can go
    - then restart it"; on a terminal `sandbox-ai gc --check` (which asks what to free) is offered and run, the room
    looked at again, and the restart goes on."""
    make_start("s12r", tmp_path, pid=4242, ready=True, keep=True, mode="tmux")
    rooms = [sessions.NoRoom("a new start would not find room: /var 10 MiB free"), None]

    def room(name, data):
        found = rooms.pop(0)
        if found is not None:
            raise found
    monkeypatch.setattr(sessions, "space_problem_for_restart", room)
    monkeypatch.setattr(sessions, "check_servers", lambda *a, **k: None)
    monkeypatch.setattr(sessions, "check_start", lambda *a, **k: {})
    monkeypatch.setattr(sessions, "build_before_restart", lambda *a, **k: None)
    ran = []
    monkeypatch.setattr(FIXES, "run_one", lambda command, terminal=False, **kw: ran.append(command) or (0, []))
    asked = terminal(monkeypatch, [""])
    sessions.check_restart("s12r")
    assert ran == [["sandbox-ai", "gc", "--check"]] and "free space now" in asked[0] and rooms == []
    rooms[:] = [sessions.NoRoom("a new start would not find room: /var"), sessions.NoRoom("still none")]
    terminal(monkeypatch, [""])
    with pytest.raises(ValueError, match="would not find room"):
        sessions.check_restart("s12r")
    monkeypatch.setattr(FIXES, "on_terminal", lambda: False)
    rooms[:] = [sessions.NoRoom("a new start would not find room: /var")]
    with pytest.raises(ValueError, match="would not find room"):
        sessions.check_restart("s12r")
