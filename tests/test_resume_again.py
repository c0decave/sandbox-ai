"""User 2026-11-27 (docs/reviews/released-holds-2026-11-27.md, proposal 3): a resumed or restarted session is offered what
its last run released for the run - through the real entry points: `sandbox-ai keep NAME --last-run`, `sandbox-ai resume
NAME --again | --again-only ID | --no-again`, the session's resume handing them to its new run alone, its history.
The released items themselves (what is kept at the stop, the question's yes/choose/no/no terminal, the modes and the
policy) are proved against the real supervisor in tests/test_released_holds.py."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(f"sandbox_{name}_again_test", ROOT / f"sandbox/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HOST = {"kind": "host", "value": "cdn.example.net", "option": ["--allow-host", "cdn.example.net"],
        "source": "approval", "scope": "run"}
ADDRESS = {"kind": "address", "value": "93.184.216.99:8443", "option": ["--allow-tcp", "93.184.216.99:8443"],
           "source": "net allow", "scope": None}


def session(tmp_path, items):
    env = {**os.environ, "XDG_STATE_HOME": str(tmp_path / "state"), "XDG_CONFIG_HOME": str(tmp_path / "config"),
           "XDG_RUNTIME_DIR": str(tmp_path / "run"), "HOME": str(tmp_path / "home")}
    for name in ("run", "home", "project"):
        (tmp_path / name).mkdir(exist_ok=True)
    directory = tmp_path / "state" / "sandbox-ai" / "sessions" / "web"
    directory.mkdir(parents=True)
    (directory / "session.json").write_text(json.dumps({"agent": "codex", "options": [], "name": "web",
                                                        "workspace": str(tmp_path / "project"),
                                                        "cwd": str(tmp_path / "project")}))
    (directory / "released-for-run.json").write_text(json.dumps({"run": "codex-1", "items": items}))
    return env, directory


def sandbox_ai(env, *argv):
    return subprocess.run([str(ROOT / "sandbox-ai"), *argv], env=env, capture_output=True,
                          text=True, timeout=120, stdin=subprocess.DEVNULL)


def test_keep_last_run_lists_what_a_resume_offers_again(tmp_path):
    device = {"kind": "device", "value": "usb", "option": ["--device", "usb"], "source": "devices add"}
    env, _ = session(tmp_path, [HOST, ADDRESS, device])
    done = sandbox_ai(env, "keep", "web", "--last-run", "--json")
    assert done.returncode == 0, done.stderr
    found = json.loads(done.stdout)
    assert [(i["id"], i["offered"]) for i in found["items"]] == [("host:cdn.example.net", True),
                                                                 ("address:93.184.216.99:8443", True)]
    assert found["setting"] == "ask", "never a device, a login or a secret: only the network's items"
    text = sandbox_ai(env, "keep", "web", "--last-run").stdout
    assert "host cdn.example.net (approved for the run)  id host:cdn.example.net" in text
    assert "address 93.184.216.99:8443 (net allow)" in text


def test_resume_takes_one_answer_and_names_it_in_its_help(tmp_path):
    env, _ = session(tmp_path, [HOST])
    done = sandbox_ai(env, "resume", "web", "--again", "--no-again")
    assert done.returncode != 0 and "--again and --no-again: one of them" in done.stderr
    helped = " ".join(sandbox_ai(env, "resume", "--help").stdout.split())
    assert "--again" in helped and "--again-only ID" in helped and "--no-again" in helped
    helped = " ".join(sandbox_ai(env, "session", "resume", "--help").stdout.split())
    assert "--again" in helped and "--no-again" in helped


def test_a_resume_hands_them_to_its_new_run_alone(tmp_path, monkeypatch):
    env, directory = session(tmp_path, [HOST, ADDRESS])
    for key in ("XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR"):
        monkeypatch.setenv(key, env[key])
    sessions = load("sessions")
    started = []
    for name, value in (("status", lambda *a: "stopped"), ("keeps_home", lambda data: True),
                        ("check_keep_policy", lambda shown: None), ("check_start_folder", lambda *a: None),
                        ("check_servers", lambda *a: None), ("review_home", lambda *a: None),
                        ("fix_first", lambda *a: None), ("effective", lambda data: (None, {})),
                        ("restart_args", lambda *a: [])):
        monkeypatch.setattr(sessions, name, value)
    monkeypatch.setattr(sessions, "launch", lambda name, data, args, a, extra=(): started.append(
        (list(extra), list(data["options"]))) or 0)
    assert sessions.resume_locked("web", again=True) == (0, True)
    assert started == [(["--allow-host", "cdn.example.net", "--allow-tcp", "93.184.216.99:8443"], [])], \
        "options of the new run alone: never saved into the session's options"
    assert json.loads((directory / "session.json").read_text())["options"] == []
    started.clear()
    assert sessions.resume_locked("web", again=["address:93.184.216.99:8443"]) == (0, True)
    assert started[0][0] == ["--allow-tcp", "93.184.216.99:8443"]
    started.clear()
    assert sessions.resume_locked("web", again=False) == (0, True)
    assert started[0][0] == [] and not (directory / "released-for-run.json").exists(), "no: forgotten"
    started.clear()
    assert sessions.resume_locked("web") == (0, True) and started[0][0] == [], "nothing kept: nothing asked"


def test_the_history_says_what_was_released_again():
    starts = load("starts")
    line = starts.event_details({"event": "rebirth", "agent": "codex", "workspace": "/p",
                                 "released_again": ["--allow-host", "cdn.example.net"]})
    assert line == "codex /p; released again for this run: --allow-host cdn.example.net"
    assert starts.event_details({"event": "rebirth", "agent": "codex"}) == "codex"


def test_the_setting_has_the_values_of_its_neighbour():
    keep, launcher = load("keep"), load("agent_sandbox")
    assert keep.AGAIN_SETTINGS == launcher.AGAIN_AT_RESUME == ("ask", "yes", "off")
    assert "again_at_resume" in (ROOT / "sandbox/defaults_cmd.py").read_text()
