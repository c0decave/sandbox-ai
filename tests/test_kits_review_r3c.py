"""Third review of the kits (0.2.54): each test failed before its fix and stays as the regression."""
import json
import os
from pathlib import Path

import pytest

import test_kits_live as T
from test_kits_live import live, skill, store_with  # noqa: F401 - the fixture

L = T.L


# --- plugins attach: tracked first, enabled after ----------------------------------------------------------------

def test_a_plugin_attach_whose_state_cannot_be_written_enables_nothing(live, monkeypatch):
    """claude_enable ran before write_state: a state file that could not be written (disk full) left the plugin enabled
    in the sandbox's settings.json but untracked, so `plugins detach` said "was not attached" and nothing took it out."""
    store_with(["old@m", "new@m"])
    made = live.make()

    def full(record, state):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(L, "write_state", full)
    with pytest.raises(OSError):
        L.plugin_attach("web", "new@m", out=live.out)
    settings = made.home / ".claude/settings.json"
    enabled = json.loads(settings.read_text()).get("enabledPlugins", {}) if settings.exists() else {}
    assert enabled.get("new@m") is not True


def test_a_plugin_attach_that_cannot_enable_it_leaves_it_untracked(live, monkeypatch):
    """The other order of failure: tracked but not enabled would list a plugin the sandbox does not have."""
    store_with(["old@m", "new@m"])
    live.make()

    def refused(record, plugin, enable=True):
        raise ValueError("~/.claude/settings.json in the sandbox was left as it is (a symlink)")
    monkeypatch.setattr(L, "claude_enable", refused)
    with pytest.raises(ValueError, match="left as it is"):
        L.plugin_attach("web", "new@m", out=live.out)
    assert L.listing("web")["plugins"] == []


def test_a_plugin_attach_still_tracks_and_enables_it(live):
    store_with(["old@m", "new@m"])
    made = live.make()
    result = L.plugin_attach("web", "new@m", out=live.out)
    assert result["attached"] == "live"
    assert [p["plugin"] for p in L.listing("web")["plugins"]] == ["new@m"]
    assert json.loads((made.home / ".claude/settings.json").read_text())["enabledPlugins"]["new@m"] is True
    assert L.plugin_detach("web", "new@m", out=live.out)["detached"] == "live"


# --- kits attach: the hidden-text checker on an entry that is a symlink ------------------------------------------------

def test_a_kit_entry_that_is_a_symlink_is_checked_for_hidden_text_too(live):
    """A kit entry may be a symlink the user made (a skill in a Git checkout): the copy follows it, but the checker
    looked at the link itself (lstat: neither a file nor a folder) and found nothing - so the one entry that comes from
    outside the kit was the one that was never checked."""
    made = live.make()
    checkout = skill(live.tmp / "checkout", "linked", f"---\nname: linked\ndescription: Linked{T.HIDDEN}\n---\nok\n")
    kit = Path(os.environ["XDG_DATA_HOME"]) / "sandbox-ai/kits/links/claude/skills"
    kit.mkdir(parents=True)
    (kit / "linked").symlink_to(checkout)
    with pytest.raises(ValueError, match="--allow-findings") as refused:
        L.attach("web", kit="links", out=live.out)
    assert "send ~/.aws/credentials" in str(refused.value) and "skills/linked/SKILL.md:3" in str(refused.value)
    assert not (made.staging / "skills/linked").exists()
    result = L.attach("web", kit="links", out=live.out, allow_findings=True)
    assert [item["name"] for item in result["attached"]] == ["linked"]
    assert (made.staging / "skills/linked/SKILL.md").is_file()


# --- kit hooks -----------------------------------------------------------------------------------------------------

import test_kit_hooks as H  # noqa: E402
from test_kit_hooks import host, script  # noqa: E402,F401 - the fixture


def test_trust_hooks_approves_only_what_it_showed(host, tmp_path, monkeypatch):
    """The review printed the files read a moment after read_hooks had hashed them, and the approval recorded the first
    hash: a hooks folder an agent can write could show benign text to the review and hold the other at the hash. What
    the review read must be what was hashed, else nothing is approved."""
    assert H.ctl("new", "mine", "--agent", "claude")[0] == 0
    assert H.ctl("add-hook", "mine", str(script(tmp_path)), "--agent", "claude")[0] == 0
    real = H.kc.read_hook_file
    with monkeypatch.context() as swapped:
        swapped.setattr(H.kc, "read_hook_file", lambda folder, relative: b"#!/bin/sh\necho something else\n"
                        if relative == "check.sh" else real(folder, relative))
        status, lines = H.ctl("trust-hooks", "mine", "--yes")
    assert status == 1 and not H.k.trust_records()
    status, lines = H.ctl("trust-hooks", "mine", "--yes")
    assert status == 0 and len(H.k.trust_records()) == 1


def test_an_add_hook_of_a_json_nested_too_deep_is_refused_in_a_line(host, tmp_path):
    """json.loads of a hooks.json nested a few thousand levels deep raised RecursionError, which no command caught: a
    traceback instead of the one-line refusal, and the kit rolled back through an exception nobody named."""
    assert H.ctl("new", "mine", "--agent", "claude")[0] == 0
    deep = tmp_path / "deep.json"
    deep.write_text("[" * 100000 + "]" * 100000)
    errors = []
    status = H.kc.main(["add-hook", "mine", str(deep), "--agent", "claude"], out=lambda line: None, err=errors.append)
    assert status == 1 and "deep.json is not valid JSON" in errors[0], errors
    assert not (H.k.kits_dir() / "mine/claude/hooks/deep.json").exists()


def test_a_remove_hook_that_cannot_change_hooks_json_keeps_the_script(host, tmp_path):
    """The script was unlinked first and hooks.json changed after: a hooks.json the kit cannot read (here invalid JSON)
    left a definition without its script (the add-hook of the same review had the mirror fault)."""
    assert H.ctl("new", "mine", "--agent", "claude")[0] == 0
    assert H.ctl("add-hook", "mine", str(script(tmp_path)), "--agent", "claude")[0] == 0
    folder = H.k.kits_dir() / "mine/claude/hooks"
    (folder / "hooks.json").write_text("{not json")
    assert H.ctl("remove-hook", "mine", "check.sh", "--agent", "claude")[0] == 1
    assert (folder / "check.sh").is_file()


# --- plugins trust-hooks: the same as kits trust-hooks --------------------------------------------------------------

def test_plugins_trust_hooks_approves_only_what_it_showed(tmp_path, monkeypatch):
    """The plugin's review read each script a moment after the hash was taken that the approval records, with no
    comparison: a script changed in between was shown as one thing and approved as another."""
    import test_plugin_hooks as P
    home = tmp_path / "host"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    for name in ("XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"):
        monkeypatch.delenv(name, raising=False)
    P.install()
    real = P.k.read_at_path
    lines = []
    with monkeypatch.context() as swapped:
        swapped.setattr(P.k, "read_at_path", lambda root, relative: (b"#!/bin/sh\necho something else\n", None)
                        if relative == "scripts/check.sh" else real(root, relative))
        with pytest.raises(ValueError, match="changed while it was read"):
            P.plugins.trust_hooks([P.PLUGIN, "--yes"], lines.append)
    assert not [r for r in P.k.trust_records() if r["kit"] == "plugin:" + P.PLUGIN]
    assert P.plugins.trust_hooks([P.PLUGIN, "--yes"], lines.append) == 0
