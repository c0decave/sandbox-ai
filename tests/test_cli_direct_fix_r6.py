"""Dead ends the live audit round 6 found against a real host (class-review/r6-live.md): G4, G9, G10 and the low
ones of the command line."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path=None):
    spec = importlib.util.spec_from_file_location(f"{name}_for_r6_cli", ROOT / "sandbox" / (path or f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- G4: net show / net allow on a paused session of a Mac ---------------------------------------------------------

@pytest.fixture
def paused_on_a_mac(tmp_path, monkeypatch):
    """A session whose run's sockets are in podman machine's VM (a Mac), paused by `sandbox-ai pause`: the marker
    is in the session's folder, not in the run's - `podman exec` into its frozen container can only fail."""
    net = load("net")
    control, session = tmp_path / "run", tmp_path / "sessions" / "web"
    control.mkdir()
    session.mkdir(parents=True)
    (control / "run.json").write_text(json.dumps({"run": "claude-1", "name": "web", "start": "web",
                                                  "backend": "podman"}))
    (session / "paused").write_text("")
    real = net.launcher()
    monkeypatch.setattr(net, "launcher", lambda: SimpleNamespace(
        printable=real.printable, machine_record=lambda record: record.get("backend") == "podman"))
    monkeypatch.setattr(net.sys, "platform", "darwin")
    monkeypatch.setattr(net, "sessions_module", lambda: SimpleNamespace(session_dir=lambda key: session))
    execs, offers = [], []
    monkeypatch.setattr(net, "ask_machine", lambda directory, record, request, timeout, fds=(): execs.append(
        request) or {"ok": True})
    return net, control, session, execs, offers


def test_net_on_a_paused_session_of_a_mac_refuses_with_the_resume_not_podmans_words(paused_on_a_mac, monkeypatch):
    net, control, session, execs, offers = paused_on_a_mac
    fixes = net.fixes_module()
    monkeypatch.setattr(fixes, "resume_offered", lambda *args, **more: offers.append((args, more)) or False)
    with pytest.raises(ValueError, match=r"the sandbox is paused: resume it first \(sandbox-ai resume web\)"):
        net.ask(control, {"command": "show"})
    assert execs == [], "nothing is asked of a frozen container"
    assert offers and offers[0][0][:2] == ("web", "paused") and offers[0][1]["directory"] == session


def test_net_on_a_paused_session_of_a_mac_goes_on_after_the_resume(paused_on_a_mac, monkeypatch):
    net, control, session, execs, offers = paused_on_a_mac
    fixes = net.fixes_module()
    monkeypatch.setattr(fixes, "resume_offered", lambda *args, **more: (session / "paused").unlink() or True)
    assert net.ask(control, {"command": "show"}) == {"ok": True} and execs == [{"command": "show"}]


def test_the_webs_code_for_that_refusal_is_start_paused():
    web = load("webui")
    code, params = web.failure_code(["net", "show", "web", "--json"], 1,
                                    "sandbox-ai net: the sandbox is paused: resume it first (sandbox-ai resume web), "
                                    "then change it")
    assert code == "start-paused" and params["name"] == "web", (code, params)


# --- G9: a command right after a resume, before the run is registered ----------------------------------------------

@pytest.fixture
def just_resumed(monkeypatch):
    """`sandbox-ai list` says web runs (its session is up), and its run is not among the running ones yet: what a
    command sent right after `resume` meets (the app's "Resume and go on": net show failed with "does not run now
    (running; see sandbox-ai list)", and worked seconds later)."""
    net = load("net")
    entry = {"name": "web", "id": "s1", "state": "running", "kind": "session"}
    monkeypatch.setattr(net, "starts_module", lambda: SimpleNamespace(
        entries=lambda *a, **k: [entry], valid_name=lambda name: True, history=lambda name: []))
    return net, {"claude-1": {"run": "claude-1", "name": "web", "start": "web"}}


def test_a_command_right_after_a_resume_waits_for_the_run(just_resumed):
    net, runs = just_resumed
    looks, slept = [], []
    def again():
        looks.append(1)
        return runs if len(looks) >= 3 else {}
    record = net.choose({}, "web", command="net show", again=again, sleep=slept.append)
    assert record["run"] == "claude-1" and len(looks) == 3 and len(slept) == 2


def test_a_run_that_never_appears_is_said_so_after_a_bounded_wait(just_resumed, monkeypatch):
    net, runs = just_resumed
    now = [0.0]
    monkeypatch.setattr(net.time, "monotonic", lambda: now[0])
    def sleep(seconds):
        now[0] += seconds
    with pytest.raises(net.NotRunning) as refused:
        net.choose({}, "web", command="net show", again=lambda: {}, sleep=sleep)
    assert now[0] <= net.STARTING_SECONDS + 1, "bounded"
    said = str(refused.value)
    assert "web was started" in said and f"waited {net.STARTING_SECONDS} s" in said, said
    assert "does not run now (running" not in said, "never the line that contradicts itself"


def test_a_stopped_start_is_never_waited_for(just_resumed, monkeypatch):
    net, runs = just_resumed
    monkeypatch.setattr(net, "starts_module", lambda: SimpleNamespace(
        entries=lambda *a, **k: [{"name": "web", "id": "s1", "state": "stopped", "kind": "session", "keep": True}],
        valid_name=lambda name: True, history=lambda name: []))
    monkeypatch.setattr(net, "resumed", lambda error, command: None)
    with pytest.raises(net.NotRunning, match="web is stopped"):
        net.choose({}, "web", command="net show", again=lambda: pytest.fail("no wait"), sleep=lambda s: pytest.fail("no wait"))
