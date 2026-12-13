"""The prompt library in presets and in the dispatcher's surroundings: a preset carries --instructions NAME and --prompt NAME as any
launcher option; a preset that is not yours may not name a FILE of this host (what it holds would be told to the agent), and
yours may; a team member's role names a saved prompt (team.check_roles)."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("launcher_prompts_presets", "sandbox/agent_sandbox.py")
presets = load("presets_prompts_presets", "sandbox/presets.py")
team = load("team_prompts_presets", "sandbox/team.py")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()


def preset(ident, options, **more):
    return {"format": "sandbox-ai preset", "version": 1, "id": ident, "title": ident, "description": "d",
            "options": options, **more}


def shared_with(tmp_path, ident, options):
    shared = tmp_path / "shared"
    shared.mkdir(exist_ok=True)
    (shared / f"{ident}.json").write_text(json.dumps(preset(ident, options)))
    defaults = tmp_path / "xdg_config_home" / "sandbox-ai" / "defaults.json"
    defaults.parent.mkdir(parents=True, exist_ok=True)
    defaults.write_text(json.dumps({"version": 1, "preset_dirs": [str(shared)]}))


def test_a_preset_carries_a_library_name_for_the_instructions_and_the_first_prompt(tmp_path):
    shared_with(tmp_path, "review", ["--instructions", "Code review", "--prompt", "Code review task"])
    applied = presets.apply(["claude", "--preset", "review"], canonical=s.canonical_options)
    assert applied[:5] == ["claude", "--instructions", "Code review", "--prompt", "Code review task"]
    a = s.parse_args(applied)
    s.apply_prompt_library(a)
    assert a.instructions_doc["name"] == "Code review" and a.prompt_task["name"] == "Code review task"
    assert a.agent_args and a.agent_args[0].startswith("Review the changes")


@pytest.mark.parametrize("value", ["/etc/hostname", "~/notes.md", "./rules.txt", "rules.md"])
def test_a_preset_that_is_not_yours_may_not_name_a_file_of_this_host(tmp_path, value):
    shared_with(tmp_path, "theirs", ["--instructions", value])
    problems = []
    presets.catalog(problems)
    with pytest.raises(ValueError, match="is not allowed in a preset that is not yours"):
        presets.apply(["claude", "--preset", "theirs"], canonical=s.canonical_options)
    assert any("--instructions" in problem for problem in problems) or "theirs" not in presets.catalog([])


def test_a_preset_of_your_own_may_name_a_file(tmp_path):
    own = tmp_path / "xdg_config_home" / "sandbox-ai" / "presets"
    own.mkdir(parents=True)
    (own / "mine.json").write_text(json.dumps(preset("mine", ["--instructions", "~/rules.md"])))
    assert presets.apply(["claude", "--preset", "mine"], canonical=s.canonical_options)[:3] == [
        "claude", "--instructions", "~/rules.md"]


def test_a_team_members_role_can_be_the_name_of_a_saved_prompt(tmp_path):
    prompts = s.load_prompts_module()
    prompts.save({"name": "Reviewer", "kind": "instructions", "text": "Review every change.\nRun the tests."})
    roles = team.check_roles({"codex": "Reviewer", "claude": "writes the tests first"})
    assert roles == {"codex": "Review every change.\nRun the tests.", "claude": "writes the tests first"}
    assert team.check_roles({"codex": "Code review"})["codex"].startswith("Review the code")
    assert "Review every change" in team.role_text({"roles": roles}, "codex")


def test_a_role_that_is_no_prompt_is_checked_as_before_and_a_huge_prompt_is_refused(tmp_path):
    for bad in ("two\nlines", "x" * (team.ROLE_LIMIT + 1), "   ", "tab\there"):
        with pytest.raises(ValueError, match="one line of text"):
            team.check_roles({"codex": bad})
    s.load_prompts_module().save({"name": "Huge", "kind": "instructions", "text": "x" * (team.ROLE_PROMPT_LIMIT + 1)})
    with pytest.raises(ValueError, match="longer than"):
        team.check_roles({"codex": "Huge"})
