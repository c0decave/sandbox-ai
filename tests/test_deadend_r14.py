"""Dead-end round R14 (0.2.90 gate, second pass over toolchains, kits, plugins, skills, prompts, presets and the
project wizard): each place that refused and left the human with a line to type now offers the way on in place."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


p = load("sandbox_ai_presets_r14", "presets.py")

import test_deadend_r05 as r05  # noqa: E402
from test_deadend_r05 import needing  # noqa: E402,F401  (fixture)
from test_toolchains import data_home, signing_key  # noqa: E402,F401  (fixtures)


@pytest.fixture(autouse=True)
def own_config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    return tmp_path / "config" / "sandbox-ai"


@pytest.fixture
def trees(monkeypatch):
    found = []
    monkeypatch.setattr(p, "EXPOSED_BEFORE", lambda: list(found))
    return found


def minimal(**fields):
    return {"format": "sandbox-ai preset", "version": 1, "id": "mine", "title": "Mine", "description": "d", **fields}


def team_dir(tmp_path):
    workspace = tmp_path / "project"
    team = workspace / "team-presets"
    team.mkdir(parents=True)
    (team / "team-tool.json").write_text(json.dumps(minimal(id="team-tool")))
    return workspace, team


# --- F1: a preset folder in a folder sandboxes can write: the human's choice, never only refused -----------------------

def test_presets_dirs_add_of_a_writable_folder_is_asked_and_used_after_the_yes(tmp_path, trees, monkeypatch, capsys):
    workspace, team = team_dir(tmp_path)
    trees.append(workspace)
    fixes = p._module("fixes")
    monkeypatch.setattr(p, "_module", lambda name: fixes if name == "fixes" else load(f"r14_{name}", f"{name}.py"))
    asked = []
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: asked.append(question) or "y")
    assert p.main(["dirs", "add", str(team)]) == 0, capsys.readouterr().err
    assert asked and "sandboxes could write" in asked[0] and str(team) in asked[0]
    assert "team-tool" in p.catalog(), "used after the yes, at every later start too"
    listed = p.dirs_report()
    assert listed[0]["state"] == "used" and listed[0]["writable"] is True


def test_presets_dirs_add_of_a_writable_folder_without_a_terminal_names_the_way(tmp_path, trees, capsys):
    workspace, team = team_dir(tmp_path)
    trees.append(workspace)
    assert p.main(["dirs", "add", str(team)]) == 1
    err = capsys.readouterr().err
    assert "cannot hold presets: it lies in" in err and "--writable" in err
    assert "team-tool" not in p.catalog()
    assert p.main(["dirs", "add", "--writable", str(team)]) == 0
    assert "team-tool" in p.catalog()
    # Taken out again: neither listed nor taken any more.
    assert p.main(["dirs", "remove", str(team)]) == 0
    assert "team-tool" not in p.catalog()
    defaults = json.loads((p.defaults_path()).read_text())
    assert "preset_dirs" not in defaults
    assert not p.writable_accepted()


def test_presets_dirs_add_writable_marks_one_listed_already_that_is_skipped(tmp_path, trees, capsys):
    """Listed while it was safe, a workspace since: skipped - add --writable takes it again (it was "listed already")."""
    workspace, team = team_dir(tmp_path)
    assert p.main(["dirs", "add", str(team)]) == 0
    trees.append(workspace)
    assert "team-tool" not in p.catalog()
    assert p.main(["dirs", "add", "--writable", str(team)]) == 0, capsys.readouterr().err
    assert "team-tool" in p.catalog()
    assert json.loads(p.defaults_path().read_text())["preset_dirs"] == [str(team)]


def test_presets_dirs_writable_never_takes_sandbox_ais_own_folders(trees, capsys):
    assert p.main(["dirs", "add", "--writable", str(p.BUILTIN)]) == 1
    assert "built-in presets" in capsys.readouterr().err


def run_cli(tmp_path, *args):
    import os
    import subprocess
    env = {**os.environ, "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_STATE_HOME": str(tmp_path / "state"),
           "XDG_DATA_HOME": str(tmp_path / "data"), "XDG_CACHE_HOME": str(tmp_path / "cache"),
           "SANDBOX_AI_NO_UPDATE_CHECK": "1"}
    return subprocess.run([str(ROOT / "sandbox-ai"), *args], env=env, capture_output=True, text=True, timeout=120,
                          stdin=subprocess.DEVNULL)


def test_presets_dirs_writable_through_the_real_entry_point_and_defaults_set(tmp_path):
    """sandbox-ai presets dirs add (no terminal: refused with the way on), --writable, then `defaults set preset_dirs`
    keeps the folder accepted - and refuses another one in the same workspace that nobody accepted."""
    workspace, team = team_dir(tmp_path)
    state = tmp_path / "state" / "sandbox-ai"
    state.mkdir(parents=True)
    (state / "exposed.json").write_text(json.dumps([str(workspace)]))
    result = run_cli(tmp_path, "presets", "dirs", "add", str(team))
    assert result.returncode == 1 and "--writable" in result.stderr, result.stderr
    result = run_cli(tmp_path, "presets", "dirs", "add", "--writable", str(team))
    assert result.returncode == 0, result.stderr
    result = run_cli(tmp_path, "presets", "list")
    assert result.returncode == 0 and "team-tool" in result.stdout, result.stdout + result.stderr
    result = run_cli(tmp_path, "defaults", "set", "preset_dirs", json.dumps([str(team)]))
    assert result.returncode == 0, result.stderr
    other = workspace / "other"
    other.mkdir()
    result = run_cli(tmp_path, "defaults", "set", "preset_dirs", json.dumps([str(team), str(other)]))
    assert result.returncode != 0 and "cannot hold presets" in result.stderr, result.stderr


# --- F2/F3: the prompt library - a built-in prompt edited, a kept name saved again: asked, then done ------------------

pr = load("sandbox_ai_prompts_r14", "prompts.py")


@pytest.fixture
def asking(monkeypatch):
    """A terminal whose human answers ANSWERS in turn; the questions asked are returned."""
    fixes = pr._fixes()
    asked, answers = [], []
    monkeypatch.setattr(pr, "_fixes", lambda: fixes)
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: asked.append(question) or answers.pop(0))
    return asked, answers


def test_prompts_edit_of_a_built_in_prompt_offers_its_copy_and_edits_that(tmp_path, monkeypatch, asking, capsys):
    asked, answers = asking
    answers.append("y")
    editor = tmp_path / "editor.sh"
    editor.write_text("#!/bin/sh\nsed -i 's/^description: .*/description: mine now/' \"$1\"\n")
    editor.chmod(0o755)
    monkeypatch.setenv("VISUAL", str(editor))
    assert pr.main(["edit", "Code review"]) == 0, capsys.readouterr().err
    assert asked and "copy" in asked[0] and "Code review (mine)" in asked[0]
    kept = pr.find("Code review (mine)")
    assert not kept["builtin"] and kept["description"] == "mine now"
    assert pr.find("Code review")["builtin"], "the built-in one stays as it is"
    # Again: the copy of yours is there - it is edited, nothing asked.
    asked.clear()
    assert pr.main(["edit", "Code review"]) == 0 and not asked


def test_prompts_edit_of_a_built_in_prompt_without_a_terminal_is_refused_with_the_copy(capsys):
    assert pr.main(["edit", "Code review"]) == 1
    assert "prompts copy" in capsys.readouterr().err


def test_prompts_save_of_a_kept_name_asks_to_replace_it(asking, capsys):
    asked, answers = asking
    assert pr.main(["save", "notes", "--text", "first"]) == 0
    answers.append("y")
    assert pr.main(["save", "notes", "--text", "second"]) == 0, capsys.readouterr().err
    assert asked and "replace" in asked[0]
    assert pr.find("notes")["text"].strip() == "second"
    answers.append("n")
    assert pr.main(["copy", "Code review", "notes"]) == 1, "No: nothing replaced"
    assert pr.find("notes")["text"].strip() == "second"


def test_the_web_interface_asks_for_a_preset_folder_sandboxes_can_write_then_adds_it():
    """The host refuses it without --writable: the page gets a confirmation of its own (preset-dir-writable), and the
    same Add with {"confirm_writable": true} adds it with --writable there - never a line to copy."""
    web = load("webui_r14", "webui.py")
    sent = []
    refusal = ("sandbox-ai presets: /srv/p/team cannot hold presets: it lies in /srv/p, a folder sandboxes could write "
               "in an earlier run (an agent must not write what it is started with); to read presets from it all the "
               "same: sandbox-ai presets dirs add --writable /srv/p/team\n")

    def runner(host, args, timeout=120, input=None):
        sent.append(list(args))
        return (0, "preset directory /srv/p/team added\n", "") if "--writable" in args else (1, "", refusal)
    api = web.Api(runner)
    with pytest.raises(web.Refused) as refused:
        api.dispatch("POST", "/api/hosts/ct1/preset-dirs", {"directory": "/srv/p/team", "confirm": True})
    assert refused.value.status == 400 and getattr(refused.value, "confirm", None) == "preset-dir-writable"
    assert "sandbox-ai presets dirs add" not in str(refused.value), "no command to copy"
    answer = api.dispatch("POST", "/api/hosts/ct1/preset-dirs", {"directory": "/srv/p/team", "confirm": True,
                                                                  "confirm_writable": True})
    assert answer["output"].startswith("preset directory") and sent[-1] == ["presets", "dirs", "add", "--writable",
                                                                           "/srv/p/team"]
    script = (ROOT / "sandbox" / "web" / "app.js").read_text()
    assert 'e.confirm === "preset-dir-writable"' in script and "confirm_writable: true" in script


# --- F4: a toolchain this host cannot run under Bubblewrap, and Podman is not installed: Podman offered, installed -----

def test_a_toolchain_bubblewrap_cannot_run_offers_podman_installed_when_it_is_not(needing, monkeypatch):
    s = r05.s
    monkeypatch.setattr(s.shutil, "which", lambda name: None if name == "podman" else f"/usr/bin/{name}")
    monkeypatch.setattr(s.sys, "platform", "linux")
    monkeypatch.setattr(s.FIXES.hostinit(), "install_command",
                        lambda tools, manager=None: ["sudo", "apt-get", "install", "-y", *tools])
    a = r05.parsed("--toolchain", "odd", "--backend", "bwrap")
    with pytest.raises(s.FIXES.Missing) as caught:
        s.plan_toolchains(a)
    tool, option = caught.value.fixes
    assert tool["kind"] == "tool" and tool["commands"] == [["sudo", "apt-get", "install", "-y", "podman"]]
    assert option["options"] == {"add": ["--backend", "podman"], "remove": ["--backend"]}
    assert option["verdict"] == "offered" and "libsandboxainone.so.1" in str(caught.value)


# --- F5: a live attach into a Bubblewrap sandbox this host's C library cannot run it in: kept, the restart with Podman -

from test_toolchains import Launcher, running  # noqa: E402,F401  (the fixture of a running sandbox)
import test_toolchains as tt  # noqa: E402


def test_a_live_attach_bubblewrap_cannot_run_is_kept_for_the_restart_with_podman(running, tmp_path, signing_key):
    t, r = tt.t, running
    key, trusted = signing_key
    t.add("odd", tt.catalog(tmp_path, [tt.entry(tmp_path, name="odd", needs={"glibc": "2.17",
                                                                              "libraries": ["libsandboxainone.so.1"]})],
                            key, name="odd.json"), out=lambda line: None, keys=trusted)
    kept = []
    options = {**r.options, "keeper": lambda record, value, add=True: kept.append(value) or True}
    record = {**r.record, "backend": "bwrap"}
    real = t.session_of
    t.session_of = lambda record: "claude-5"
    try:
        with pytest.raises(ValueError, match="libsandboxainone.so.1.*--toolchain odd is kept.*sandbox-ai resume "
                                             "claude-5 --restart --backend podman") as caught:
            t.attach(record, "odd", glibc=lambda: (2, 39), has_library=lambda name: False, **options)
        assert caught.value.restart == ["resume", "claude-5", "--restart", "--backend", "podman"] and kept == ["odd"]
    finally:
        t.session_of = real


# --- F7: a skill folder given to a start without a folder for skills: kept in its kit start-NAME, then the restart ---

from test_kits_live import L as KL, live, skill  # noqa: E402,F401  (the fixture of a running start)


def test_a_skill_for_a_start_without_kit_folders_is_kept_and_its_restart_offered(live):
    live.make("bare", "claude", options=("--no-default-kit",))
    folder = skill(live.tmp / "loose", "x")
    with pytest.raises(ValueError, match="no read-only folder for skills") as caught:
        KL.attach("bare", skill=str(folder), out=live.out)
    assert caught.value.code == "keep" and "make" not in str(caught.value)
    (fix,) = caught.value.fixes
    assert fix["commands"] == [["sandbox-ai", "kits", "attach", "bare", "--skill", str(folder), "--keep"]]
    with pytest.raises(ValueError, match="kept in kit start-bare.*sandbox-ai resume bare --restart") as caught:
        KL.attach("bare", skill=str(folder), keep=True, out=live.out)
    assert caught.value.code == "restart" and caught.value.restart == ["resume", "bare", "--restart"]
    kit = KL.kits().kits_dir() / "start-bare" / "claude" / "skills" / "x" / "SKILL.md"
    assert kit.is_file(), "its later starts have it"
    assert "--kit" in live.sessions.load("bare")["options"]
    # The fix done (the app's, the web's): the attach again says the restart, not the keep again.
    with pytest.raises(ValueError) as caught:
        KL.attach("bare", skill=str(folder), out=live.out)
    assert caught.value.code == "restart"
