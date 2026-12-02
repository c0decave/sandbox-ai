"""Findings of the kits review r1 (0.2.54): each test failed before its fix and stays as the regression."""
import os
from pathlib import Path

import pytest

import test_kits_live as T
from test_kits_live import live, skill  # noqa: F401 - the fixture

L = T.L


def test_keep_of_the_default_kit_does_not_put_kit_default_into_the_options(live):
    """`kits attach START default --keep`: the default kit is part of every start already, there is no kit NAMEd
    `default` for --kit: writing `--kit default` into the start's options made every later start of it fail with
    "--kit default: ... does not exist"."""
    live.make()
    skill(Path(os.environ["XDG_DATA_HOME"]) / "sandbox-ai/home/claude/skills", "late")
    result = L.attach("web", kit="default", keep=True, out=live.out)
    assert "default" not in live.sessions.load("web")["options"]
    assert result["attached"]
    # (a later start with these options still works)
    again = live.make("web2", options=tuple(live.sessions.load("web")["options"][2:]))
    assert again.a is not None


def test_a_built_in_kits_shared_skills_are_listed_with_their_real_folder(tmp_path, monkeypatch):
    """The Kits page gives a skill chosen in "What it brings" to a running sandbox by the folder it builds from the
    agent's path (AGENT/skills/NAME); a built-in kit's skills are one folder beside its agent folders
    (kits.shared_skills), so that folder did not exist and the give was refused ("not a folder")."""
    import test_kitctl as kc_tests
    kc = kc_tests.kc
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    kit = next(kit for kit in kc.inventory()["kits"] if kit["name"] == "tdd")
    info = kit["agents"]["claude"]
    folder = Path(info["shared_skills"]["tdd"])
    assert (folder / "SKILL.md").is_file() and folder.name == "tdd"
    assert not (Path(info["path"]) / "skills" / "tdd").exists(), "the page's own guess would be wrong"


def test_taking_one_skill_out_of_a_kept_kit_keeps_the_kit_for_the_later_starts_while_the_rest_is_given(live):
    """`kits detach START NAME` of one skill of a kit attached with --keep took the whole kit out of the start's options
    (its later starts lost every other skill of it) while the running sandbox still had them, and the others' state
    still said "kept". The kit leaves the options only when nothing of it is given any more; what stays is said."""
    live.make()
    kit = Path(os.environ["XDG_DATA_HOME"]) / "sandbox-ai/kits/review/claude/skills"
    skill(kit, "one")
    skill(kit, "two")
    L.attach("web", kit="review", keep=True, out=live.out)
    result = L.detach("web", "one", out=live.out, whole_kit=False, this_run=True)  # (one part of a kept kit asks: 2026-12-01)
    assert result["kept_removed"] is False
    assert live.sessions.load("web")["options"][-2:] == ["--kit", "review"], "the rest of the kit is still given"
    assert result["kept_kits_left"] == ["review"]
    assert "review" in result["message"] and "later starts" in result["message"]
    # the last of it: now the kit leaves the later starts too
    result = L.detach("web", "two", out=live.out, whole_kit=True)
    assert result["kept_removed"] is True
    assert "review" not in live.sessions.load("web")["options"]
    assert "kept_kits_left" in result and result["kept_kits_left"] == []


def test_a_plugin_that_cannot_be_taken_out_of_the_kept_kit_is_not_said_to_be_off_from_the_next_start(live):
    """plugins detach ignored the exit status of the `kits remove-plugin` that takes the plugin out of the kit start-NAME:
    the kit's file could not be changed (here: a symlink, which kits change nothing through), and it still said the
    plugin was off from the next start."""
    T.store_with(["new@m"])
    live.make("cx", "codex")
    L.plugin_attach("cx", "new@m", keep=True, out=live.out)
    kit = Path(os.environ["XDG_DATA_HOME"]) / "sandbox-ai/kits/start-cx/codex"
    real = kit / "marketplaces.json"
    elsewhere = live.tmp / "elsewhere.json"
    real.rename(elsewhere)
    real.symlink_to(elsewhere)
    with pytest.raises(ValueError, match="could not be taken out of kit start-cx"):
        L.plugin_detach("cx", "new@m", out=live.out)
