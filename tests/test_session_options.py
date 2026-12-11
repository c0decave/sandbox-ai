"""sandbox-ai session options NAME [--json] [--drop-option OPTION[=VALUE]]... [--dry-run]: a session's saved options
read, and taken out of without starting it (resume --drop-option starts it; the desktop app's Network allowances window
asks for this to remove an allowance "at the next start", user 2026-12-10)."""
import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_sessions_options_test", ROOT / "sandbox/sessions.py")
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)

SAVED = ["--workspace", "/srv/w", "--cpus", "2", "--allow-host=a.example", "--allow-pypi", "-A", "b.example",
         "--allow-tcp", "192.0.2.4:22"]


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()
    monkeypatch.chdir(tmp_path)


def make(name="s", options=None):
    directory = m.session_dir(name)
    for path in (directory, directory / "home", directory / "tmux"):
        path.mkdir(parents=True, exist_ok=True)
    data = {"agent": "codex", "options": list(SAVED if options is None else options), "agent_args": [],
            "backend": "podman", "workspace": "/srv/w", "cwd": "/", "created": "2026-10-31T00:00:00Z",
            "pod": f"agent-session-{name}"}
    m.save(name, data)
    return data


def run(capsys, *argv):
    status = m.cli(["options", *argv])
    return status, capsys.readouterr().out


def saved(name="s"):
    return json.loads((m.session_dir(name) / "session.json").read_text())["options"]


def test_it_lists_the_saved_options_in_their_long_forms(capsys):
    make()
    status, out = run(capsys, "s", "--json")
    found = json.loads(out)
    assert status == 0
    assert found["session"] == "s" and found["state"] == "stopped" and found["saved"] is False
    assert found["options"] == ["--workspace", "/srv/w", "--cpus", "2", "--allow-host=a.example", "--allow-pypi",
                                "--allow-host", "b.example", "--allow-tcp", "192.0.2.4:22"]  # (-A: --allow-host)
    assert saved() == SAVED  # (reading changes nothing)
    status, text = run(capsys, "s")
    assert status == 0 and "--allow-host b.example" in text and "--allow-pypi" in text


def test_drop_option_takes_one_value_out_and_starts_nothing(capsys, monkeypatch):
    make()
    monkeypatch.setattr(m, "launch", lambda *a, **k: pytest.fail("a session was started"))
    status, out = run(capsys, "s", "--drop-option", "allow-host=b.example", "--json")
    found = json.loads(out)
    assert status == 0 and found["saved"] is True
    assert found["changes"] == ["dropped: --allow-host b.example"]
    assert "b.example" not in " ".join(saved()) and "--allow-host=a.example" in saved()
    assert found["options"] == saved()
    assert "--allow-tcp" in saved() and "192.0.2.4:22" in saved()


def test_drop_option_of_a_flag_a_preset_and_a_target(capsys):
    make()
    status, text = run(capsys, "s", "--drop-option", "allow-pypi", "--drop-option", "allow-tcp=192.0.2.4:22")
    assert status == 0
    assert "dropped: --allow-pypi" in text and "dropped: --allow-tcp 192.0.2.4:22" in text
    assert "kept for its later starts" in text
    assert "--allow-pypi" not in saved() and "--allow-tcp" not in saved()


def test_dry_run_says_what_would_change_and_writes_nothing(capsys):
    make()
    status, text = run(capsys, "s", "--drop-option", "allow-host=b.example", "--dry-run")
    assert status == 0 and "dropped: --allow-host b.example" in text and "nothing was saved" in text
    assert saved() == SAVED


def test_an_option_that_is_not_saved_is_refused_and_nothing_changes():
    make()
    for spec, why in (("allow-host=zzz.example", "not among the saved options"), ("--gui", "not among the saved options"),
                      ("--workspace", "not changed by a rebirth"), ("--frobnicate", "no such option"),
                      ("--gui=1", "takes no value")):
        with pytest.raises(ValueError, match=re.escape(why)):
            m.cli(["options", "s", f"--drop-option={spec}"])
        assert saved() == SAVED


def test_a_session_that_does_not_exist_is_refused():
    with pytest.raises(ValueError, match="No session named nope"):
        m.cli(["options", "nope"])


def test_a_session_another_command_holds_is_refused_and_unchanged():
    make()
    with m.session_lock("s"):
        with pytest.raises(m.Locked):
            m.cli(["options", "s", "--drop-option", "allow-host=b.example"])
    assert saved() == SAVED


def test_a_running_session_keeps_its_run_as_it_is_and_says_so(capsys, monkeypatch):
    make()
    monkeypatch.setattr(m, "status", lambda name, data: "running")
    status, out = run(capsys, "s", "--drop-option", "allow-host=b.example")
    assert status == 0
    assert "it runs on with what it has; its next start has the changed options" in out
    assert "b.example" not in " ".join(saved())


def test_it_needs_no_option_to_just_list_and_takes_no_value_less_drop():
    make()
    with pytest.raises(SystemExit):
        m.cli(["options", "s", "--drop-option"])
