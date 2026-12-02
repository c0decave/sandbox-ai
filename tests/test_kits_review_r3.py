"""Findings of the kits and logs review r3 (0.2.54): each test failed before its fix and stays as the regression."""
import os
from pathlib import Path

import pytest

import test_kits_live as T
from test_kits_live import live, skill  # noqa: F401 - the fixture

L = T.L


def test_an_attach_that_fails_midway_leaves_nothing_that_cannot_be_detached(live, monkeypatch):
    """attach moves each staged entry into the read-only folder with os.rename, and the state file is written only
    after the loop: a failure at the second entry (disk full, a folder gone) left the first in the sandbox with no
    state entry, so `kits detach` said it "comes from the kits of its start" and it could never be taken out again."""
    made = live.make()
    kit = Path(os.environ["XDG_DATA_HOME"]) / "sandbox-ai/kits/two/claude/skills"
    skill(kit, "one")
    skill(kit, "two")
    real = os.rename
    calls = []

    def flaky(src, dst, **kw):
        calls.append(dst)
        if len(calls) == 2:
            raise OSError(28, "No space left on device")
        return real(src, dst, **kw)
    monkeypatch.setattr(L.os, "rename", flaky)
    with pytest.raises(ValueError, match="nothing of kit two was attached"):
        L.attach("web", kit="two", out=live.out)
    monkeypatch.setattr(L.os, "rename", real)
    assert not (made.staging / "skills/one").exists() and not (made.staging / "skills/two").exists()
    assert not [p for p in made.staging.iterdir() if p.name.startswith(L.INCOMING)]
    # and a second try works
    result = L.attach("web", kit="two", out=live.out)
    assert {item["name"] for item in result["attached"]} == {"one", "two"}


# --- kits add-hook is all or nothing -----------------------------------------------------------------------------

import test_kit_hooks as H  # noqa: E402
from test_kit_hooks import host, script  # noqa: E402,F401 - the fixture


def tree(kit):
    return {str(p.relative_to(kit)): p.read_bytes() for p in sorted(kit.rglob("*")) if p.is_file()}


def test_an_add_hook_that_fails_for_its_hooks_file_leaves_no_script_behind(host, tmp_path):
    """The script was written first and hooks.json changed after: a hooks.json the kit cannot read (here invalid JSON)
    left check.sh in the kit without a definition, and the next try said "already has check.sh; remove it first"."""
    assert H.ctl("new", "mine", "--agent", "claude")[0] == 0
    folder = H.k.kits_dir() / "mine/claude/hooks"
    folder.mkdir()
    (folder / "hooks.json").write_text("{not json")
    before = tree(H.k.kits_dir() / "mine")
    assert H.ctl("add-hook", "mine", str(script(tmp_path)), "--agent", "claude")[0] == 1
    assert tree(H.k.kits_dir() / "mine") == before


def test_an_add_hook_that_fails_for_the_second_agent_takes_back_the_first(host, tmp_path):
    """`kits add-hook mine check.sh` for claude and codex: codex's hooks folder had a check.sh already, the command
    failed after claude's had been written, so a command that said "nothing added" had changed the kit."""
    assert H.ctl("new", "mine", "--agent", "claude", "--agent", "codex")[0] == 0
    kit = H.k.kits_dir() / "mine"
    for agent in ("claude", "codex"):
        (kit / agent / "hooks").mkdir()
    # the later of the two agents is the one that already has the name
    last = sorted(("claude", "codex"))[-1]
    (kit / last / "hooks" / "check.sh").write_text("#!/bin/sh\n")
    before = tree(kit)
    assert H.ctl("add-hook", "mine", str(script(tmp_path)))[0] == 1
    assert tree(kit) == before


def test_an_add_hook_that_fails_puts_hooks_json_back_as_it_was(host, tmp_path):
    """claude takes the script, then codex (which has the name already) fails: claude's hooks.json is its earlier one."""
    assert H.ctl("new", "mine", "--agent", "claude", "--agent", "codex")[0] == 0
    kit = H.k.kits_dir() / "mine"
    for agent in ("claude", "codex"):
        (kit / agent / "hooks").mkdir()
    assert H.ctl("add-hook", "mine", str(script(tmp_path, "first.sh")), "--matcher", "Bash")[0] == 0
    (kit / "codex/hooks/second.sh").write_text("#!/bin/sh\n")
    before = tree(kit)
    assert H.ctl("add-hook", "mine", str(script(tmp_path, "second.sh")))[0] == 1
    assert tree(kit) == before
    # a hooks.json that is a symlink is never unlinked by the take-back
    elsewhere = tmp_path / "elsewhere.json"
    (kit / "claude/hooks/hooks.json").rename(elsewhere)
    (kit / "claude/hooks/hooks.json").symlink_to(elsewhere)
    assert H.ctl("add-hook", "mine", str(script(tmp_path, "third.sh")), "--agent", "claude")[0] == 1
    assert (kit / "claude/hooks/hooks.json").is_symlink() and not (kit / "claude/hooks/third.sh").exists()


# --- host-import of a skill that has a hooks.disabled.yaml of its own ------------------------------------------------

def test_a_host_skill_with_a_hooks_disabled_file_of_its_own_still_imports(tmp_path, monkeypatch):
    """skill_files adds hooks.disabled.yaml for the hooks it takes out of SKILL.md; a skill that already has a file of
    that name (its own, or an earlier import's) made write_skill create it twice: the import failed (EEXIST) with
    nothing imported. Both are kept, the added one under another name."""
    import test_kits_host as KH
    home = tmp_path / "host"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    for name in ("XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(KH.kc.module("net"), "USER_RUNTIME", tmp_path / "run-user", raising=False)
    KH.make(home, {
        ".claude/skills/hooked/SKILL.md": ("---\nname: hooked\ndescription: A skill with hooks\nhooks:\n  PreToolUse:\n"
                                           "    - matcher: Bash\n      hooks:\n        - type: command\n"
                                           "          command: ./check.sh\n---\nBody\n"),
        ".claude/skills/hooked/hooks.disabled.yaml": "# the skill's own notes\n",
    })
    assert KH.run("new", "mine", "--agent", "claude")[0] == 0
    status, out = KH.run("host-import", "--kit", "mine", "claude:skill:hooked")
    assert status == 0, out
    folder = KH.kit_root() / "mine/claude/skills/hooked"
    assert (folder / "hooks.disabled.yaml").read_text() == "# the skill's own notes\n"
    assert "./check.sh" in "".join(p.read_text() for p in folder.glob("hooks.disabled*.yaml") if p.name != "hooks.disabled.yaml")
    assert "hooks:" not in (folder / "SKILL.md").read_text()


# --- the kit that keeps what one start was given survives the start's rename ---------------------------------------

def test_detach_after_a_rename_takes_the_skill_out_of_the_kit_the_start_kept_it_in(live):
    """The kit that --keep makes is start-NAME of the start's name then; a start renamed afterwards (allowed while it
    runs) looked for start-NEWNAME, found no folder, and detach said the skill was out of its later starts (kept_removed)
    while kit start-OLDNAME still had it and the start's options still named it."""
    live.make()
    L.attach("web", skill=str(skill(live.tmp / "loose", "mine")), keep=True, out=live.out)
    kit = Path(os.environ["XDG_DATA_HOME"]) / "sandbox-ai/kits/start-web"
    assert (kit / "claude/skills/mine/SKILL.md").is_file()
    starts = L.mcp().starts_module()
    assert starts.rename("web", "other", out=live.out) == 0
    result = L.detach("other", "mine", out=live.out)
    assert result["kept_removed"] is True
    assert not (kit / "claude/skills/mine").exists()
    assert "start-web" not in live.sessions.load("web")["options"]


def test_detach_of_a_name_that_was_not_attached_lists_what_was(live):
    """The Sessions page's "Remove skills/plugins…" asks for the name as free text: a wrong one now says what there is."""
    live.make()
    with pytest.raises(ValueError, match=r"nothing is attached to it"):
        L.detach("web", "nope", out=live.out)
    kit = Path(os.environ["XDG_DATA_HOME"]) / "sandbox-ai/kits/two/claude/skills"
    skill(kit, "one")
    skill(kit, "two")
    L.attach("web", kit="two", out=live.out)
    with pytest.raises(ValueError, match=r"nothing named nope was attached to it \(attached: one, two\)"):
        L.detach("web", "nope", out=live.out)
