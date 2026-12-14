"""`sandbox-ai session new-from` and `session preset`: a new sandbox, or a preset of yours, from the settings of a
session (session_new.py). Only process boundaries are mocked."""
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_sessions_for_new_test", ROOT / "sandbox/sessions.py")
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)
new = m.session_new()


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    for name in ("w1", "w2", "mnt", "other"):
        (tmp_path / name).mkdir()


def make_session(tmp_path, name="alpha", options=None, agent_args=(), agent="codex"):
    directory = m.session_dir(name)
    (directory / "home").mkdir(parents=True, exist_ok=True)
    options = options if options is not None else [
        "--workspace", f"{tmp_path}/w1,{tmp_path}/w2", "--mount", f"{tmp_path}/mnt:/mnt/x:ro", "--backend", "podman",
        "--mcp", "files"]
    m.save(name, {"agent": agent, "options": options, "agent_args": list(agent_args), "backend": "podman",
                  "workspace": str(tmp_path / "w1"), "cwd": str(tmp_path / "w1"), "created": "2026-10-31T00:00:00Z",
                  "pod": f"agent-session-{name}"})


def run(argv, capsys):
    status = m.cli(argv)
    captured = capsys.readouterr()
    run.err = captured.err
    return status, captured.out


# --- new-from -----------------------------------------------------------------------------------------------------

def test_new_from_has_the_settings_and_the_workspaces_under_a_free_name(tmp_path):
    make_session(tmp_path, agent_args=["--model", "small"])
    plan = new.new_plan(m, "alpha")
    assert plan["name"] == "alpha-2" and plan["agent"] == "codex" and plan["from"] == "alpha"
    assert plan["command"][:4] == ["codex", "--session", "alpha-2", "--no-config"], "the project file is not read again"
    assert plan["workspaces"] == [f"{tmp_path}/w1", f"{tmp_path}/w2"] and plan["with_workspaces"] is True
    assert ["--mcp", "files"] == plan["options"][-2:] and ["--", "--model", "small"] == plan["command"][-3:]
    assert plan["line"].startswith("sandbox-ai codex --session alpha-2 --no-config ")
    assert plan["problems"] == [] and plan["dropped"] == []


def test_new_from_without_workspaces_keeps_the_rest(tmp_path):
    make_session(tmp_path)
    plan = new.new_plan(m, "alpha", "beta", with_workspaces=False)
    assert "--workspace" not in plan["options"] and plan["workspaces"] == [] and plan["with_workspaces"] is False
    assert f"{tmp_path}/mnt:/mnt/x:ro" in plan["options"], "a mount is a setting, not a workspace"
    assert plan["name"] == "beta"


def test_new_from_with_a_workspace_of_its_own_replaces_the_old_ones(tmp_path):
    make_session(tmp_path)
    plan = new.new_plan(m, "alpha", workspaces=[str(tmp_path / "other")])
    assert plan["workspaces"] == [str(tmp_path / "other")] and plan["with_workspaces"] is True
    assert plan["options"][:2] == ["--workspace", str(tmp_path / "other")] and str(tmp_path / "w1") not in plan["line"]
    missing = new.new_plan(m, "alpha", workspaces=[str(tmp_path / "missing")])  # (made at the start, not refused)
    assert missing["workspaces"] == [str(tmp_path / "missing")] and not (tmp_path / "missing").exists()
    (tmp_path / "file").write_text("x")
    with pytest.raises(ValueError, match="is a file, not a folder"):
        new.new_plan(m, "alpha", workspaces=[str(tmp_path / "file" / "sub")])
    with pytest.raises(ValueError, match="absolute"):
        new.new_plan(m, "alpha", workspaces=["relative"])


def test_new_from_leaves_out_what_belongs_to_the_old_run(tmp_path):
    make_session(tmp_path, options=["--workspace", f"{tmp_path}/w1", "--tmux-socket-dir", "/run/x", "--pod-name",
                                    "agent-session-alpha", "--state-dir", f"{tmp_path}/home-of-alpha", "--backend",
                                    "podman"])
    plan = new.new_plan(m, "alpha")
    for word in ("--tmux-socket-dir", "--pod-name", "--state-dir", "/run/x", "agent-session-alpha"):
        assert word not in plan["options"]
    assert plan["dropped"] == ["--pod-name", "--tmux-socket-dir"]
    assert plan["command"].count("--session") == 1


def test_new_from_refuses_a_lent_vpn_and_says_why(tmp_path, capsys):
    make_session(tmp_path, options=["--workspace", f"{tmp_path}/w1", "--vpn", "tor", "--vpn-lent-by", "run-1"])
    status, out = run(["new-from", "alpha"], capsys)
    assert status == 1 and out == "" and "lent by another run" in run.err
    status, out = run(["new-from", "alpha", "--json"], capsys)
    assert status == 1 and json.loads(out)["problems"] and "--vpn-lent-by" in run.err


def test_new_from_refuses_a_name_that_is_taken_or_not_a_name(tmp_path):
    make_session(tmp_path)
    make_session(tmp_path, "beta")
    with pytest.raises(ValueError, match="there already"):
        new.new_plan(m, "alpha", "beta")
    with pytest.raises(ValueError, match="not a session name"):
        new.new_plan(m, "alpha", "../x")
    with pytest.raises(ValueError, match="No session named"):
        new.new_plan(m, "nobody")
    assert new.new_plan(m, "alpha")["name"] == "alpha-2"
    make_session(tmp_path, "alpha-2")
    assert new.new_plan(m, "alpha")["name"] == "alpha-3", "the next free name"


def test_new_from_prints_the_command_line_and_does_not_start(tmp_path, capsys, monkeypatch):
    make_session(tmp_path)
    started = []
    monkeypatch.setattr(new.subprocess, "run", lambda *a, **k: started.append(a))
    status, out = run(["new-from", "alpha", "--name", "gamma"], capsys)
    assert status == 0 and "sandbox-ai codex --session gamma --no-config" in out and "not started" in out
    assert started == [] and not m.session_dir("gamma").exists(), "nothing was made"


def test_new_from_start_runs_the_launcher_with_the_line(tmp_path, capsys, monkeypatch):
    make_session(tmp_path)
    calls = []

    def fake(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0, "started\n", "")
    monkeypatch.setattr(new.subprocess, "run", fake)
    status, out = run(["new-from", "alpha", "--name", "gamma", "--without-workspaces", "--start", "--json"], capsys)
    assert status == 0 and json.loads(out)["started"] is True
    command, kwargs = calls[0]
    assert command[1] == "-I" and command[3:7] == ["codex", "--session", "gamma", "--no-config"]
    assert "--workspace" not in command and kwargs["capture_output"] is True, "JSON output is not mixed with the start's"


def test_new_from_start_that_fails_says_its_last_lines(tmp_path, capsys, monkeypatch):
    make_session(tmp_path)
    monkeypatch.setattr(new.subprocess, "run", lambda c, **k: subprocess.CompletedProcess(c, 3, "", "no image\n"))
    with pytest.raises(ValueError, match="did not start \\(exit status 3\\)\n  no image"):
        m.cli(["new-from", "alpha", "--start", "--json"])


def test_new_from_workspace_and_without_workspaces_are_one_choice(tmp_path):
    make_session(tmp_path)
    with pytest.raises(ValueError, match="one of them"):
        m.cli(["new-from", "alpha", "--without-workspaces", "--workspace", str(tmp_path / "other")])


def test_new_from_on_a_host_asks_that_host(tmp_path, capsys, monkeypatch):
    asked = []
    answer = {"from": "alpha", "agent": "codex", "name": "alpha-2", "line": "sandbox-ai codex --session alpha-2",
              "workspaces": ["/srv/w"], "options": [], "problems": [], "dropped": [], "started": False}
    monkeypatch.setattr(m.session_inspect(), "remote", lambda host, args, timeout=300: asked.append((host, args))
                        or answer)
    status, out = run(["new-from", "alpha", "--host", "ct1", "--name", "x", "--without-workspaces", "--start"], capsys)
    assert status == 0 and asked == [("ct1", ["new-from", "alpha", "--name", "x", "--without-workspaces", "--start"])]
    assert "sandbox-ai codex --session alpha-2" in out
    status, out = run(["new-from", "alpha", "--host", "ct1", "--workspace", "/srv/a", "--json"], capsys)
    assert asked[-1] == ("ct1", ["new-from", "alpha", "--workspace", "/srv/a"]) and json.loads(out)["name"] == "alpha-2"


# --- preset -------------------------------------------------------------------------------------------------------

def read_preset(tmp_path, ident):
    return json.loads((tmp_path / "config" / "sandbox-ai" / "presets" / f"{ident}.json").read_text())


def test_preset_turns_the_folders_into_values_with_their_paths_as_defaults(tmp_path, capsys):
    make_session(tmp_path)
    status, out = run(["preset", "alpha", "--as", "my-alpha", "--title", "Alpha again", "--json"], capsys)
    assert status == 0 and json.loads(out)["id"] == "my-alpha"
    document = read_preset(tmp_path, "my-alpha")
    assert document["title"] == "Alpha again" and document["agents"] == ["codex"]
    assert document["options"][:4] == ["--workspace", "{workspace},{workspace_2}", "--mount", "{mnt}:/mnt/x:ro"]
    assert document["values"]["workspace"] == {"label": "Workspace", "kind": "folder",
                                               "default": f"{tmp_path}/w1"}
    assert document["values"]["workspace_2"]["default"] == f"{tmp_path}/w2"
    assert document["values"]["mnt"]["default"] == f"{tmp_path}/mnt"
    assert str(tmp_path) not in json.dumps(document["options"]), "no folder of this machine is in the options"
    presets = new.presets_module()
    assert presets.problems(document, "x", origin="yours") == [], "a preset the launcher takes"
    path = tmp_path / "config" / "sandbox-ai" / "presets" / "my-alpha.json"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_preset_runs_out_of_the_box_through_the_presets_own_expansion(tmp_path):
    make_session(tmp_path)
    new.make_preset(m, "alpha", "my-alpha")
    presets = new.presets_module()
    document = presets.read(tmp_path / "config" / "sandbox-ai" / "presets" / "my-alpha.json", origin="yours")
    options = presets.expand(document, {}, extras=False)
    assert options[:4] == ["--workspace", f"{tmp_path}/w1,{tmp_path}/w2", "--mount", f"{tmp_path}/mnt:/mnt/x:ro"]
    other = presets.expand(document, {"workspace": str(tmp_path / "other")}, extras=False)
    assert other[1] == f"{tmp_path}/other,{tmp_path}/w2", "adapted elsewhere: one value replaced"


def test_preset_without_workspaces_has_none(tmp_path):
    make_session(tmp_path)
    result = new.make_preset(m, "alpha", "no-ws", with_workspaces=False)
    document = read_preset(tmp_path, "no-ws")
    assert "--workspace" not in document["options"] and list(document["values"]) == ["mnt"]
    assert "without its workspaces" in document["description"] and result["values"] == document["values"]


def test_preset_never_holds_a_login_or_a_credential(tmp_path):
    key = "sk-" + "a1B2c3D4" * 5
    make_session(tmp_path, options=["--workspace", f"{tmp_path}/w1", "--copy-auth", "--git-token-file",
                                    f"{tmp_path}/token", "--env", f"API={key}", "--secret-env", "TOKEN=my-secret",
                                    "--session", "alpha", "--no-config", "--backend", "podman"])
    result = new.make_preset(m, "alpha", "clean")
    text = (tmp_path / "config" / "sandbox-ai" / "presets" / "clean.json").read_text()
    assert key not in text and "--copy-auth" not in json.loads(text)["options"]
    assert "--git-token-file" not in json.loads(text)["options"] and f"{tmp_path}/token" not in text
    assert "--session" not in json.loads(text)["options"]
    assert "--secret-env" in json.loads(text)["options"] and "TOKEN=my-secret" in text, "a secret is named, not given"
    assert any("copy-auth" in item for item in result["left_out"])
    assert any("credential" in item for item in result["left_out"])
    assert any("--git-token-file" in note for note in result["notes"])


def test_preset_keeps_a_ruleset_beside_it(tmp_path):
    rules = {"version": 1, "defaults": {"http": "ask"}, "http": [{"id": "pypi", "host": "pypi.org",
                                                                  "decision": "allow"}]}
    ruleset = tmp_path / "mine.rules.json"
    ruleset.write_text(json.dumps(rules))
    make_session(tmp_path, options=["--workspace", f"{tmp_path}/w1", "--rules", str(ruleset)])
    result = new.make_preset(m, "alpha", "with-rules")
    document = read_preset(tmp_path, "with-rules")
    assert document["rules"] == "with-rules.rules.json" and "--rules" not in document["options"]
    assert json.loads((tmp_path / "config" / "sandbox-ai" / "presets" / "with-rules.rules.json").read_text()) == rules
    assert result["rules"].endswith("with-rules.rules.json")


def test_preset_does_not_replace_unasked_and_checks_its_id(tmp_path, capsys):
    make_session(tmp_path)
    new.make_preset(m, "alpha", "mine")
    with pytest.raises(ValueError, match="is there already"):
        new.make_preset(m, "alpha", "mine")
    assert new.make_preset(m, "alpha", "mine", title="Second", replace=True)["id"] == "mine"
    assert read_preset(tmp_path, "mine")["title"] == "Second"
    with pytest.raises(ValueError, match="lower-case"):
        new.make_preset(m, "alpha", "Not Valid")
    with pytest.raises(ValueError, match="No session named"):
        new.make_preset(m, "nobody", "x")


def test_preset_refuses_what_it_cannot_carry(tmp_path):
    make_session(tmp_path, options=["--workspace", f"{tmp_path}/w1", "--env", "TEXT={workspace}"])
    with pytest.raises(ValueError, match="in braces"):
        new.make_preset(m, "alpha", "braces")
    assert not (tmp_path / "config" / "sandbox-ai" / "presets" / "braces.json").exists(), "nothing written"


def test_preset_on_a_host_is_written_there(tmp_path, capsys, monkeypatch):
    asked = []
    answer = {"id": "p", "path": "/home/u/.config/sandbox-ai/presets/p.json", "from": "alpha", "agent": "codex",
              "options": [], "values": {}, "left_out": [], "notes": [], "rules": None}
    monkeypatch.setattr(m.session_inspect(), "remote", lambda host, args, timeout=300: asked.append((host, args))
                        or answer)
    status, out = run(["preset", "alpha", "--as", "p", "--host", "ct1", "--without-workspaces", "--replace"], capsys)
    assert status == 0 and asked == [("ct1", ["preset", "alpha", "--as", "p", "--without-workspaces", "--replace"])]
    assert "presets/p.json" in out and "--preset p" in out


# --- review 2026-12-09 --------------------------------------------------------------------------------------------

def test_new_from_refuses_a_workspace_with_a_comma_that_the_launcher_would_split(tmp_path):
    """--workspace takes DIR[,DIR...]: a folder 'a,b' would start as the folders 'a' and 'b' - another folder than the
    one that was chosen (a folder 'a' that is there would be mounted without a word)."""
    make_session(tmp_path)
    (tmp_path / "x").mkdir()
    (tmp_path / "x,y").mkdir()
    with pytest.raises(ValueError, match="comma"):
        new.new_plan(m, "alpha", workspaces=[str(tmp_path / "x,y")])


def test_new_from_prints_the_line_without_a_terminal_control_of_a_saved_value(tmp_path, capsys):
    """An option's value is the session file's: its escape sequences are said as text, never sent to the terminal."""
    make_session(tmp_path, options=["--workspace", f"{tmp_path}/w1", "--mcp", "files", "--label", "a\x1b]0;x\x07b"])
    status, out = run(["new-from", "alpha"], capsys)
    assert "\x1b" not in out and "\x07" not in out, repr(out)


def test_new_from_does_not_take_a_local_path_with_a_scheme_in_it_as_a_remote_folder(tmp_path):
    make_session(tmp_path)
    with pytest.raises(ValueError, match="absolute"):
        new.new_plan(m, "alpha", workspaces=["relative://x"])
    assert new.new_plan(m, "alpha", workspaces=["sshfs://me@box:22:/srv/p"])["workspaces"] == ["sshfs://me@box:22:/srv/p"]


@pytest.mark.parametrize("field", ["title", "description"])
def test_preset_refuses_control_characters_in_its_title_and_description(tmp_path, field):
    make_session(tmp_path)
    with pytest.raises(ValueError):
        new.make_preset(m, "alpha", "mine", **{field: "a\x1b[2Jb\nc"})
    assert not (new.preset_dir() / "mine.json").exists()


def test_preset_is_written_private_and_replace_keeps_the_mode(tmp_path):
    make_session(tmp_path)
    result = new.make_preset(m, "alpha", "mine")
    path = Path(result["path"])
    assert stat.S_IMODE(path.stat().st_mode) == 0o600 and stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    path.chmod(0o644)
    new.make_preset(m, "alpha", "mine", replace=True)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    with pytest.raises(ValueError, match="there already"):
        new.make_preset(m, "alpha", "mine")


def test_preset_notes_never_repeat_a_credential_of_the_agents_own_options(tmp_path):
    """The agent's own leading options (a --settings JSON, a system prompt) are not part of a preset; the note that says
    so names them - never a value that looks like a credential."""
    key = "sk-" + "a1B2c3D4" * 5
    make_session(tmp_path, agent_args=["--model", "small", "--settings", '{"env": {"K": "' + key + '"}}'], agent="claude")
    result = new.make_preset(m, "alpha", "notes-clean")
    text = (tmp_path / "config" / "sandbox-ai" / "presets" / "notes-clean.json").read_text()
    assert key not in text and key not in json.dumps(result), "no credential in the preset or in what is said"
    assert any("--model small" in note for note in result["notes"]), "what is no credential is still named"


def test_a_session_started_in_its_folder_keeps_that_folder_as_its_workspace(tmp_path):
    """A session started with no --workspace worked in the folder it was started in (its record's workspace). 'With its
    workspaces' names that folder: the new sandbox is not left to work wherever the command happens to run (the
    desktop app's own folder), and 'without' still leaves it out."""
    make_session(tmp_path, options=["--backend", "podman", "--mcp", "files"])
    plan = new.new_plan(m, "alpha")
    assert plan["workspaces"] == [str(tmp_path / "w1")] and plan["options"][:2] == ["--workspace", str(tmp_path / "w1")]
    assert new.new_plan(m, "alpha", with_workspaces=False)["workspaces"] == []
    document = new.preset_document(m, "alpha", "mine")[0]
    assert "--workspace" in document["options"] and document["values"]["workspace"]["default"] == str(tmp_path / "w1")
