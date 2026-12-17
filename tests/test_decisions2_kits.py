"""Decisions of 2026-12-01 about kits: a built-in kit is never put through the hidden-text check at `kits attach`
(decision 1); detaching one entry of a kit that is kept for later starts asks (decision 3, tests below)."""
import json
import os
from pathlib import Path

import pytest

import test_kits_live as T
from test_kits_live import live, skill  # noqa: F401 - the fixture

L = T.L


def user_kit(name, entry="notes"):
    root = Path(os.environ["XDG_DATA_HOME"]) / "sandbox-ai/kits" / name / "claude/skills"
    root.mkdir(parents=True)
    skill(root, entry, f"---\nname: {entry}\ndescription: Notes{T.HIDDEN}\n---\nok\n")


# --- decision 1: built-in kits are pinned and reviewed, not linted at attach ---------------------------------------------

def test_a_built_in_kit_with_findings_is_attached_without_the_hidden_text_check(live):
    """bughunter has 166 findings (docs/skills-review.md reviews them, kit.json pins them): attach refused it unless
    --allow-findings, the app offered "Give it anyway". A `--kit bughunter` at a start never linted it."""
    made = live.make()
    result = L.attach("web", kit="bughunter", out=live.out)
    assert result["attached"] and (made.staging / "skills").is_dir()
    text = "\n".join(result["notes"]) + result["message"] + "\n".join(live.said)
    assert "pinned and reviewed" in text and "--allow-findings" not in text


def test_a_built_in_kit_with_hidden_text_by_its_files_origin_not_its_name(live, monkeypatch):
    """The decision is where the files come from: a built-in folder with a hidden character is given as it is."""
    built_in = live.tmp / "builtin-kits"
    skill(built_in / "shiny/claude/skills", "notes", f"---\nname: notes\ndescription: N{T.HIDDEN}\n---\nok\n")
    monkeypatch.setattr(L.kits(), "BUILTIN_KITS", built_in)
    made = live.make()
    result = L.attach("web", kit="shiny", out=live.out)
    assert [item["name"] for item in result["attached"]] == ["notes"]
    assert (made.staging / "skills/notes/SKILL.md").is_file()
    assert any("pinned and reviewed" in note for note in result["notes"])


def test_a_user_kit_that_shadows_a_built_in_kits_name_is_still_checked(live, monkeypatch):
    built_in = live.tmp / "builtin-kits"
    skill(built_in / "shiny/claude/skills", "notes", "---\nname: notes\ndescription: N\n---\nok\n")
    monkeypatch.setattr(L.kits(), "BUILTIN_KITS", built_in)
    user_kit("shiny")
    made = live.make()
    with pytest.raises(ValueError, match="--allow-findings"):
        L.attach("web", kit="shiny", out=live.out)
    assert not (made.staging / "skills/notes").exists()
    result = L.attach("web", kit="shiny", out=live.out, allow_findings=True)
    assert not any("pinned and reviewed" in note for note in result["notes"])


def test_a_users_own_kit_and_a_single_skill_are_still_checked(live):
    user_kit("mine")
    live.make()
    with pytest.raises(ValueError, match="--allow-findings"):
        L.attach("web", kit="mine", out=live.out)
    source = skill(live.tmp / "skills", "single", f"---\nname: single\ndescription: S{T.HIDDEN}\n---\nok\n")
    with pytest.raises(ValueError, match="--allow-findings"):
        L.attach("web", skill=str(source), out=live.out)


def test_what_is_built_in_is_decided_by_the_place_of_the_entry_not_by_a_link(live):
    """A kit entry of the user's that is a symlink into the built-in kits is the user's entry (it sits in the user's
    kit: the user's kit may point anywhere); a built-in kit's own entries are built in."""
    folder = L.kits().BUILTIN_KITS / "bughunter/claude/commands"
    entry = next(folder.iterdir())
    assert L.is_builtin_entry(entry)
    link = live.tmp / "link"
    link.symlink_to(entry)
    assert not L.is_builtin_entry(link) and not L.is_builtin_entry(live.tmp / "somewhere")


# --- decision 3: one part of a kept kit asks: only this run, or the whole kit out of the later starts ---------------------

def kept_kit(live, name="review", parts=("one", "two"), keep=True):
    """The kit NAME of yours with PARTS (skills) attached to the made start (--keep: kept for its later starts)."""
    root = Path(os.environ["XDG_DATA_HOME"]) / "sandbox-ai/kits" / name / "claude/skills"
    for part in parts:
        skill(root, part)
    return L.attach("web", kit=name, keep=keep, out=live.out)


def options(live):
    return live.sessions.load("web")["options"]


def test_one_part_of_a_kept_kit_is_refused_naming_both_ways(live):
    """It was gone only until the next start (the kit stayed in the options and gave it again), without a word."""
    made = live.make()
    kept_kit(live)
    with pytest.raises(ValueError) as refused:
        L.detach("web", "one", out=live.out)
    text = str(refused.value)
    assert "--this-run" in text and "--whole-kit" in text and "kit review" in text and "next start" in text
    assert (made.staging / "skills/one").exists(), "nothing was taken out"
    assert options(live)[-2:] == ["--kit", "review"]


def test_this_run_takes_the_part_out_of_this_run_only_the_kit_stays_in_the_later_starts(live):
    made = live.make()
    kept_kit(live)
    result = L.detach("web", "one", out=live.out, this_run=True)
    assert not (made.staging / "skills/one").exists() and (made.staging / "skills/two").exists()
    assert options(live)[-2:] == ["--kit", "review"] and result["kept_removed"] is False
    assert result["kept_kits_left"] == ["review"] and "only for this run" in result["message"].lower()
    # even the last part: the kit stays (the human said this run only)
    result = L.detach("web", "two", out=live.out, this_run=True)
    assert options(live)[-2:] == ["--kit", "review"] and result["kept_removed"] is False


def test_whole_kit_takes_the_kit_out_of_the_later_starts_too(live):
    made = live.make()
    kept_kit(live)
    result = L.detach("web", "one", out=live.out, whole_kit=True)
    assert not (made.staging / "skills/one").exists() and (made.staging / "skills/two").exists()
    assert "review" not in options(live) and result["kept_removed"] is True and result["kept_kits_left"] == []
    # what of the kit this run still has is no longer kept: taking it out is plain now
    result = L.detach("web", "two", out=live.out)
    assert not (made.staging / "skills/two").exists()
    assert [e["kept"] for e in L.listing("web")["entries"]] == []


def test_the_two_answers_exclude_each_other(live):
    live.make()
    kept_kit(live)
    with pytest.raises(ValueError, match="choose one"):
        L.detach("web", "one", out=live.out, this_run=True, whole_kit=True)


def test_nothing_is_asked_where_nothing_is_kept_or_the_whole_kit_or_a_single_part_is_named(live):
    made = live.make()
    kept_kit(live, "plain", ("solo",), keep=False)  # not kept: gone with the run
    L.detach("web", "solo", out=live.out)
    assert not (made.staging / "skills/solo").exists()
    kept_kit(live, "review", ("one",))  # a kept kit named as a whole
    result = L.detach("web", "review", out=live.out)
    assert result["kept_removed"] is True and "review" not in options(live)
    # a single skill kept for the later starts goes from its own kit start-NAME: that is the point of --keep
    L.attach("web", skill=str(skill(live.tmp / "s", "fresh")), keep=True, out=live.out)
    result = L.detach("web", "fresh", out=live.out)
    assert result["kept_removed"] is True and "start-web" not in options(live)


def test_a_part_of_the_default_kit_is_not_asked_about(live):
    """The default kit is every start's: there is no option to take out, and no choice to ask."""
    live.make()
    root = Path(os.environ["XDG_DATA_HOME"]) / "sandbox-ai/home/claude/skills"
    skill(root, "mine")
    L.attach("web", kit="default", keep=True, out=live.out)
    result = L.detach("web", "mine", out=live.out)
    assert result["detached"] == [{"kind": "skills", "name": "mine"}]


def test_e2e_kits_detach_one_part_of_a_kept_kit_through_sandbox_ai(live):
    from test_kits_live import run_cli
    made = live.make("e2e-kept", real_process=True)
    root = Path(os.environ["XDG_DATA_HOME"]) / "sandbox-ai/kits/review/claude/skills"
    skill(root, "one")
    skill(root, "two")
    assert run_cli("kits", "attach", "e2e-kept", "review", "--keep", "--json").returncode == 0
    refused = run_cli("kits", "detach", "e2e-kept", "one", "--json")
    assert refused.returncode == 1 and "--this-run" in refused.stderr and "--whole-kit" in refused.stderr
    assert (made.staging / "skills/one").exists()
    done = run_cli("kits", "detach", "e2e-kept", "one", "--this-run", "--json")
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["kept_kits_left"] == ["review"]
    done = run_cli("kits", "detach", "e2e-kept", "two", "--whole-kit", "--json")
    assert done.returncode == 0 and json.loads(done.stdout)["kept_removed"] is True
    assert "review" not in live.sessions.load("e2e-kept")["options"]


# --- skill descriptions over 1024 characters are shortened in what an attach copies, for the agents with the limit ----

@pytest.mark.parametrize("agent, shortened", [("codex", True), ("claude", False)])
def test_an_attach_shortens_a_long_description_for_the_agents_that_have_the_limit(live, agent, shortened):
    root = Path(os.environ["XDG_DATA_HOME"]) / "sandbox-ai/kits/longs" / agent / "skills"
    root.mkdir(parents=True)
    long_text = " ".join(f"Sentence {i} is here." for i in range(200))
    skill(root, "longone", f'---\nname: longone\ndescription: "{long_text}"\n---\nbody\n')
    made = live.make(agent=agent)
    result = L.attach("web", kit="longs", out=live.out, allow_findings=True)
    text = (made.staging / "skills/longone/SKILL.md").read_text()
    description = json.loads(text.split("description: ", 1)[1].split("\n", 1)[0])
    assert (len(description) <= 1024 and description.endswith("…")) if shortened else description == long_text
    assert any("shortened" in note for note in result["notes"]) == shortened
