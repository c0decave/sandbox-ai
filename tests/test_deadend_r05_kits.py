"""Dead-end round R05 of 0.2.90, kits and plugins: a change of a built-in kit offers its copy as a kit of yours
(`kits new NAME --from NAME`) and goes on; a change of a kit that is not there offers to create it; a plugin for a
Claude sandbox started without the plugin store is kept for its later starts and the restart offered."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_kitctl import isolated, kc, kits_dir, make, run, shipped  # noqa: E402,F401  (fixtures)


def bughunter(shipped):
    """A built-in kit bh whose agent folders share one skills/ folder (as the real bughunter)."""
    return make(shipped / "kits" / "bh", {
        "kit.json": "{}", "LICENSE": "MIT",
        "skills/hunt/SKILL.md": "---\nname: hunt\ndescription: hunts\n---\nHunt.\n",
        "claude/.shared-skills": "shared", "claude/commands/go.md": "go\n",
        "codex/.shared-skills": "shared"})


def answering(monkeypatch, answer):
    fixes = kc.module("fixes")
    asked = []
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: asked.append(question) or answer)
    return asked


def test_new_from_a_built_in_kit_is_a_copy_of_yours_with_its_shared_skills(shipped):
    bughunter(shipped)
    status, text = run("new", "bh", "--from", "bh")
    assert status == 0, text
    mine = kits_dir() / "bh"
    assert (mine / "claude/skills/hunt/SKILL.md").is_file() and (mine / "codex/skills/hunt/SKILL.md").is_file()
    assert (mine / "claude/commands/go.md").is_file() and (mine / "kit.json").is_file()
    assert not (mine / "claude/.shared-skills").exists() and text.count("\n") == 0, "one line on success"
    assert run("new", "bh", "--from", "bh")[0] == 1, "never over a kit of yours"
    assert run("remove-skill", "bh", "hunt", "--agent", "claude")[0] == 0, "and it can be changed"


def test_a_change_of_a_built_in_kit_offers_its_copy_and_goes_on(shipped, monkeypatch):
    bughunter(shipped)
    asked = answering(monkeypatch, "n")
    status, _ = run("remove-skill", "bh", "hunt", "--agent", "codex")
    assert status == 1 and not (kits_dir() / "bh").exists()
    assert asked and "make a kit of yours from the built-in kit bh" in asked[0] and "--from bh" in asked[0]
    answering(monkeypatch, "y")
    status, text = run("remove-skill", "bh", "hunt", "--agent", "codex")
    assert status == 0, text
    assert not (kits_dir() / "bh/codex/skills/hunt").exists() and not (kits_dir() / "bh/claude").exists(), \
        "only the agent the change is for: the built-in kit stays for the others"


def test_a_change_of_a_kit_that_is_not_there_offers_to_create_it(shipped, monkeypatch, tmp_path):
    folder = make(tmp_path / "s", {"SKILL.md": "---\nname: s\ndescription: a skill\n---\nDo it.\n"})
    asked = answering(monkeypatch, "y")
    status, text = run("add-skill", "mine", str(folder), "--agent", "claude")
    assert status == 0, text
    assert "create the kit mine" in asked[0] and (kits_dir() / "mine/claude/skills/s/SKILL.md").is_file()


def test_the_refusal_without_a_terminal_names_the_copy_not_an_empty_kit(shipped):
    bughunter(shipped)
    status, _ = run("add-plugin", "bh", "x@y")
    assert status == 1 and not (kits_dir() / "bh").exists()
    assert "kits new bh --from bh" in kc.read_only_reason("bh")
