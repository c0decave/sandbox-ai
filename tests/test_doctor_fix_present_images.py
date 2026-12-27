"""`sandbox-ai doctor --fix` builds what is missing - never an image that is there and works (live round 7, incident
1: run without a terminal on a host whose images were built by another version, it rebuilt three of them unasked;
the check's "built from another Containerfile" carried the build as a needed fix). A rebuild of a present image is
`sandbox-ai update`'s and `sandbox-ai build`'s; the doctor still names it, and asks on a terminal, No first."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_ai_doctor_present", ROOT / "sandbox/doctor.py")
d = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(d)

OLDER = ("warn", "Image codex", "localhost/codex-sandbox:latest, codex 0.9.1: built from another Containerfile of "
         "sandbox-ai than this version's (its base, pinned tools or guards changed)", "sandbox-ai build codex")
MISSING = ("warn", "Image qwen", "localhost/qwen-sandbox:latest missing", "sandbox-ai build qwen")
FINE = ("ok", "Python", "3.12", "")


@pytest.fixture
def ran(monkeypatch):
    """The doctor's real cli with the host's checks stood in for; every command a fix would run is recorded."""
    commands = []
    f = d.fixes()
    real = f.run
    # (fixes.run's runner is bound at its definition: the doctor's own call, with the recorder as its runner)
    monkeypatch.setattr(f, "run", lambda fixes, **more: real(fixes, **{
        **more, "run_command": lambda command, terminal=False: commands.append(list(command)) or (0, "")}))
    monkeypatch.setattr(d.launcher().load_quic_module(), "fetch_for_command", lambda say: None)
    monkeypatch.setattr(f, "on_terminal", lambda: False)
    return commands


def test_the_check_itself_says_an_older_image_is_there(monkeypatch):
    """(what the real check says of an image from another Containerfile: a warning with the build as its hint)"""
    monkeypatch.setattr(d.shutil, "which", lambda name: "/usr/bin/podman")
    monkeypatch.setattr(d, "podman_answers", lambda url=None: True)
    monkeypatch.setattr(d, "run", lambda command, **k: (0, "0.9.1|" + "0" * 16))
    monkeypatch.setattr(d.images_module(), "build_hash", lambda agent: "f" * 16)
    found = d.check_image("codex")
    assert found[0] == "warn" and "another Containerfile" in found[2] and found[3] == "sandbox-ai build codex", found
    assert found[2] == OLDER[2]


def test_fix_without_a_terminal_builds_what_is_missing_and_never_what_is_there(monkeypatch, ran, capsys):
    monkeypatch.setattr(d, "checks", lambda backend, podman_url=None: [FINE, OLDER, MISSING])
    d.cli(["--fix", "--no-color"])
    assert ran == [["sandbox-ai", "build", "qwen"]], ran
    said = capsys.readouterr()
    assert "sandbox-ai build codex" in said.out, "still named, for you to run"


def test_fix_with_only_older_images_builds_nothing(monkeypatch, ran, capsys):
    monkeypatch.setattr(d, "checks", lambda backend, podman_url=None: [FINE, OLDER])
    d.cli(["--fix", "--no-color"])
    assert ran == [], ran
    assert "nothing here is sandbox-ai's own to fix" in capsys.readouterr().out


def test_on_a_terminal_a_rebuild_of_a_present_image_is_asked_no_first(monkeypatch, ran):
    f = d.fixes()
    plan = d.fix_plan([OLDER, MISSING])
    older = next(item for item in plan if item["commands"] == [["sandbox-ai", "build", "codex"]])
    missing = next(item for item in plan if item["commands"] == [["sandbox-ai", "build", "qwen"]])
    assert older["needed"] is False and missing["needed"] is True, plan
    asked = []
    for typed, built in (("", []), ("n", []), ("y", [["sandbox-ai", "build", "codex"]])):
        del ran[:]
        d.fixed(d.fix_plan([OLDER]), False, True, read=lambda prompt: asked.append(prompt) or typed,
                run_command=lambda command, terminal=False: ran.append(list(command)) or (0, ""))
        assert ran == built, (typed, ran)
    assert asked and all("[y/N]" in prompt for prompt in asked), asked
    assert f  # (the same fixes module the doctor asks with)


def test_json_carries_the_rebuild_as_a_fix_that_is_not_needed(monkeypatch, capsys):
    """(the app's and the web's Fix button stays: your choice there)"""
    monkeypatch.setattr(d, "checks", lambda backend, podman_url=None: [OLDER, MISSING])
    d.cli(["--json"])
    out = json.loads(capsys.readouterr().out)
    assert out[0]["fix"]["commands"] == [["sandbox-ai", "build", "codex"]] and out[0]["fix"]["needed"] is False
    assert out[1]["fix"]["needed"] is True
