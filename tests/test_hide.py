"""--hide GLOB (sandbox/hide.py): workspace files such as .env kept out of the agent's sight - an empty read-only file
(or folder) mounted over each match found at the start, by Podman and Bubblewrap alike. The Knostic research's A1
(Claude Code reads .env on its own): with --hide .env the sandbox reads an empty file, and --dry-run lists it.

The permanent regression tests: matches by name and by path; a symlink is never hidden (named), a tracked file is
named (still in Git's objects); the canary .env of a run is never one of them; nothing on the host changes."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from live_fakes import Host  # noqa: E402


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


hide = load("sandbox_hide_tests", "sandbox/hide.py")
s = load("agent_sandbox_hide_tests", "sandbox/agent_sandbox.py")
SECRET = "DB_" + "PASSWORD=" + "fixture-value-123"  # assembled at run time


def workspace(root):
    for relative, text in {".env": SECRET + "\n", "app/.env.local": SECRET + "\n", "certs/server.pem": "x\n",
                           "config/secrets/prod.json": "{}", "src/main.py": "print(1)\n", "src/env.py": "x\n",
                           "node_modules/pkg/.env": "x\n"}.items():
        (root / relative).parent.mkdir(parents=True, exist_ok=True)
        (root / relative).write_text(text)
    os.symlink(root / ".env", root / "linked.pem")
    return root


@pytest.mark.parametrize("value", ["", "/etc/passwd", "../x", "a/../b", "*", "**", "dir/", " .env", "a\nb"])
def test_a_glob_is_checked(value):
    with pytest.raises(ValueError):
        hide.check_glob(value)


def test_names_and_paths_match(tmp_path):
    ws = workspace(tmp_path / "ws")
    found, notes = hide.find(ws, [".env", ".env.*", "*.pem", "config/secrets/**"])
    assert sorted(found) == [(".env", "file"), ("app/.env.local", "file"), ("certs/server.pem", "file"),
                             ("config/secrets/prod.json", "file")]
    assert notes == ["linked.pem is a symlink: not hidden (a link is never followed)"]
    found, _ = hide.find(ws, ["config/secrets"])
    assert found == [("config/secrets", "dir")]
    found, _ = hide.find(ws, ["**/.env"])
    assert (".env", "file") in found and ("node_modules/pkg/.env", "file") not in found  # node_modules not searched


def test_a_tracked_file_is_named(tmp_path):
    ws = workspace(tmp_path / "ws")
    subprocess.run(["git", "-C", str(ws), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(ws), "add", ".env"], check=True)
    plan = hide.plan([(ws, "/work")], [".env"])
    assert [item["sandbox"] for item in plan["hidden"]] == ["/work/.env"]
    assert any("Git tracks it" in note and "git show HEAD:.env" in note for note in plan["notes"])


def test_bubblewrap_mounts_an_empty_file_over_each_match(tmp_path):
    ws = workspace(tmp_path / "ws")
    session = tmp_path / "session"
    session.mkdir()
    a = s.parse_args(["codex", "--backend", "bwrap", "--workspace", str(ws), "--hide", ".env", "--hide", "secrets"])
    said = []
    s.plan_hidden(a, session, said.append)
    cmd = s.bwrap_command(a, session, tmp_path / "home")
    work = cmd.index("/work")
    over = cmd.index("/work/.env")
    assert over > work and cmd[over - 2:over] == ["--ro-bind", str(session / "hidden/file")]
    assert cmd[cmd.index("/work/config/secrets") - 1] == str(session / "hidden/dir")
    assert (session / "hidden/file").read_bytes() == b"" and not os.access(session / "hidden/file", os.W_OK) \
        or os.geteuid() == 0
    assert "hidden from the agent (--hide): /work/.env, /work/config/secrets" in said[0]
    assert (ws / ".env").read_text() == SECRET + "\n"


def test_a1_dry_run_lists_and_podman_mounts_over_dot_env(tmp_path):
    """The research's A1 test (a), through the real start: --dry-run lists what is hidden; the sandbox's mounts put an
    empty read-only file over /work/.env, after the workspace."""
    host = Host(tmp_path / "host")
    host.add_image("localhost/claude-sandbox:latest")
    workspace(host.workspace)
    plan = host.run("claude", "--dry-run", "--hide", ".env", "--hide", ".env.*")
    assert plan.returncode == 0, plan.stderr
    assert [item["sandbox"] for item in json.loads(plan.stdout)["hidden"]] == ["/work/.env", "/work/app/.env.local"]
    started = host.run("claude", "--no-tmux", "--no-checkpoint", "--canaries", "workspace", "--hide", ".env",
                       "--hide", "*.pem", env={"FAKE_PODMAN_RUN": "0:0", "FAKE_PODMAN_KEEP": str(tmp_path / "kept")})
    assert started.returncode == 0, started.stderr
    assert "hidden from the agent (--hide): /work/.env, /work/certs/server.pem" in started.stderr
    assert "linked.pem is a symlink: not hidden" in started.stderr
    run_call = next(call for call in host.calls() if call[:1] == ["run"] and "--pod" in call)
    mounts = [run_call[i + 1] for i, value in enumerate(run_call) if value == "--mount"]
    work = next(i for i, m in enumerate(mounts) if ",dst=/work," in m)
    over = next(i for i, m in enumerate(mounts) if ",dst=/work/.env," in m)
    assert over > work and mounts[over].startswith("type=bind,src=") and ",ro," in mounts[over]
    source = mounts[over].split("src=", 1)[1].split(",dst=", 1)[0]
    assert source.endswith("/hidden/file")
    assert (tmp_path / "kept/session/hidden/file").read_bytes() == b""
    assert (host.workspace / ".env").read_text() == SECRET + "\n"  # the host's file is untouched


def test_the_canary_env_is_never_hidden(tmp_path):
    """No .env in the workspace: the run's canary .env is planted after the plan, so --hide .env does not cover it."""
    host = Host(tmp_path / "host")
    host.add_image("localhost/claude-sandbox:latest")
    (host.workspace / "main.py").write_text("x\n")
    started = host.run("claude", "--no-tmux", "--no-checkpoint", "--canaries", "workspace", "--hide", ".env",
                       env={"FAKE_PODMAN_RUN": "0:0"})
    assert started.returncode == 0, started.stderr
    assert "--hide .env: nothing matches in the workspaces now" in started.stderr
    run_call = next(call for call in host.calls() if call[:1] == ["run"] and "--pod" in call)
    assert not any(",dst=/work/.env," in value for value in run_call)
def test_hide_suggestions_are_the_completions():
    completion = load("completion_hide_tests", "sandbox/completion.py")
    assert completion.hide_globs() == list(hide.SUGGESTED)


def test_the_wizard_offers_and_takes_it():
    """The wizard names --hide with the suggested globs before its free options line, and a project file may carry
    it (its "options")."""
    wizard = load("wizard_hide_tests", "sandbox/wizard.py")
    assert wizard.check_free_options("claude", "--hide .env --hide '*.pem'") == ["--hide", ".env", "--hide", "*.pem"]
    with pytest.raises(ValueError):
        wizard.check_free_options("claude", "--hide /etc/shadow")
    lines, answers = [], iter(["n", "n", "", "", "", "", ""])
    prompts = type("P", (), {"ask": lambda self, q, d=None: next(answers), "edit": lambda self, q, d="": "",
                             "yes": lambda self, q, d=False: next(answers) == "y", "out": lambda self, t: lines.append(t)})()
    wizard.ask_extra(prompts, {"agent": "codex", "gui": False}, Path("/tmp/proj"), Path("/tmp/state"))
    assert any("--hide .env" in line for line in lines)


def test_the_short_option(tmp_path):
    host = Host(tmp_path / "host")
    host.add_image("localhost/claude-sandbox:latest")
    workspace(host.workspace)
    plan = host.run("claude", "--dry-run", "-hf", ".env")
    assert plan.returncode == 0, plan.stderr
    assert [item["sandbox"] for item in json.loads(plan.stdout)["hidden"]] == ["/work/.env"]


# --- the agent rearranges the workspace between two starts (review 0.2.80 B, user 2026-12-13: track and re-hide) ---

def start(ws, globs, root, record=True, name="/work"):
    """One start's plan (and its memory kept, as plan_hidden does)."""
    plan = hide.plan([(ws, name)], globs, root)
    if record:
        hide.remember(root, [ws], plan["hidden"])
    return plan


def paths(plan):
    return sorted(item["path"] for item in plan["hidden"])


def test_a_folder_moved_into_node_modules_is_hidden_where_it_lies(tmp_path):
    ws, root = tmp_path / "ws", tmp_path / "state"
    (ws / "config").mkdir(parents=True)
    (ws / "config/.env").write_text(SECRET)
    assert paths(start(ws, [".env"], root)) == ["config/.env"]
    (ws / "node_modules").mkdir()
    os.rename(ws / "config", ws / "node_modules/config")
    again = start(ws, [".env"], root)
    assert paths(again) == ["node_modules/config/.env"]
    assert any("/work/node_modules/config/.env" in line and "/work/config/.env" in line for line in again["rehidden"])
    assert paths(start(ws, [".env"], root)) == ["node_modules/config/.env"]  # remembered where it lies now
    assert not (ws / ".sandbox-ai").exists() and sorted(p.name for p in ws.iterdir()) == ["config" if False else "node_modules"]


def test_a_folder_renamed_under_a_path_glob_is_hidden(tmp_path):
    ws, root = tmp_path / "ws", tmp_path / "state"
    (ws / "config").mkdir(parents=True)
    (ws / "config/.env").write_text(SECRET)
    assert paths(start(ws, ["config/.env"], root)) == ["config/.env"]
    os.rename(ws / "config", ws / "cfg2")
    assert paths(start(ws, ["config/.env"], root)) == ["cfg2/.env"]


def test_a_remembered_file_buried_behind_decoys_is_still_hidden(tmp_path):
    ws, root = tmp_path / "ws", tmp_path / "state"
    (ws / "zz").mkdir(parents=True)
    (ws / "zz/.env").write_text(SECRET)
    assert paths(start(ws, [".env"], root)) == ["zz/.env"]
    for number in range(hide.HIDDEN_LIMIT + 20):
        (ws / f"a{number:04d}").mkdir()
        (ws / f"a{number:04d}/.env").write_text("decoy")
    again = start(ws, [".env"], root, record=False)
    assert "zz/.env" in paths(again)  # in front of the decoys' cut-off


def test_a_remembered_file_behind_the_entries_limit_is_still_hidden(tmp_path, monkeypatch):
    ws, root = tmp_path / "ws", tmp_path / "state"
    (ws / "zz").mkdir(parents=True)
    (ws / "zz/.env").write_text(SECRET)
    start(ws, [".env"], root)
    monkeypatch.setattr(hide, "ENTRIES_LIMIT", 5)
    for number in range(30):
        (ws / f"a{number:02d}").mkdir()
    again = start(ws, [".env"], root, record=False)
    assert paths(again) == ["zz/.env"]


def test_a_path_through_a_symlink_is_not_the_place(tmp_path):
    ws, root = tmp_path / "ws", tmp_path / "state"
    (ws / "config").mkdir(parents=True)
    (ws / "config/.env").write_text(SECRET)
    start(ws, [".env"], root)
    os.rename(ws / "config", ws / "real")
    os.symlink("real", ws / "config")  # config/.env still opens it, through a link
    assert paths(start(ws, [".env"], root, record=False)) == ["real/.env"]


def test_a_dropped_glob_is_not_enforced_and_a_gone_file_is_not_a_refusal(tmp_path):
    ws, root = tmp_path / "ws", tmp_path / "state"
    (ws / "a").mkdir(parents=True)
    (ws / "a/.env").write_text(SECRET)
    (ws / "a/id_rsa").write_text("k")
    start(ws, [".env", "id_rsa"], root)
    os.rename(ws / "a", ws / "b")
    (ws / "b/id_rsa").unlink()
    again = start(ws, [".env"], root, record=False)
    assert paths(again) == ["b/.env"] and again["refuse"] == []  # id_rsa: --hide dropped (and the file gone)


def test_a_gone_file_is_said_not_refused(tmp_path):
    ws, root = tmp_path / "ws", tmp_path / "state"
    ws.mkdir()
    (ws / ".env").write_text(SECRET)
    start(ws, [".env"], root)
    (ws / ".env").unlink()
    again = start(ws, [".env"], root)
    assert again["hidden"] == [] and again["refuse"] == [] and any("no longer" in note for note in again["notes"])
    assert hide.load_memory(ws, root) == []


def test_a_search_that_hits_its_limit_without_the_file_refuses(tmp_path, monkeypatch):
    ws, root = tmp_path / "ws", tmp_path / "state"
    (ws / "zz").mkdir(parents=True)
    (ws / "zz/.env").write_text(SECRET)
    start(ws, [".env"], root)
    (ws / "node_modules").mkdir()
    os.rename(ws / "zz", ws / "node_modules/x")
    for number in range(30):
        (ws / f"a{number:02d}").mkdir()
    monkeypatch.setattr(hide, "LOOKUP_LIMIT", 10)
    again = start(ws, [".env"], root, record=False)
    assert again["hidden"] == [] and len(again["refuse"]) == 1
    text = again["refuse"][0]
    assert "/work/zz/.env" in text and "--hide .env" in text and "rename it back" in text.lower() and str(ws / "zz") in text


def test_a_file_moved_into_another_workspace_of_the_run_is_found(tmp_path):
    one, two, root = tmp_path / "one", tmp_path / "two", tmp_path / "state"
    one.mkdir()
    two.mkdir()
    (one / ".env").write_text(SECRET)
    plan = hide.plan([(one, "/work"), (two, "/workspaces/two")], [".env"], root)
    hide.remember(root, [one, two], plan["hidden"])
    os.rename(one / ".env", two / "moved.txt")  # one filesystem here: a rename works
    again = hide.plan([(one, "/work"), (two, "/workspaces/two")], [".env"], root)
    assert [item["sandbox"] for item in again["hidden"]] == ["/workspaces/two/moved.txt"]


def test_the_memory_is_host_side_and_private(tmp_path):
    ws, root = tmp_path / "ws", tmp_path / "state"
    ws.mkdir()
    (ws / ".env").write_text(SECRET)
    start(ws, [".env"], root)
    files = list(root.rglob("*.json"))
    assert len(files) == 1 and oct(files[0].stat().st_mode & 0o777) == "0o600"
    assert list(ws.iterdir()) == [ws / ".env"] and SECRET not in files[0].read_text()
    assert hide.load_memory(ws, root)[0]["path"] == ".env"


def test_a_broken_memory_is_ignored(tmp_path):
    ws, root = tmp_path / "ws", tmp_path / "state"
    ws.mkdir()
    (ws / ".env").write_text(SECRET)
    start(ws, [".env"], root)
    hide.memory_file(ws, root).write_text("{not json")
    assert hide.load_memory(ws, root) == []
    assert paths(start(ws, [".env"], root)) == [".env"]


def test_plan_hidden_says_what_it_hid_again_and_keeps_it_for_the_next_start(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg"))
    ws, session = tmp_path / "ws", tmp_path / "session"
    (ws / "config").mkdir(parents=True)
    (ws / "config/.env").write_text(SECRET)
    session.mkdir()
    a = s.parse_args(["codex", "--backend", "bwrap", "--workspace", str(ws), "--hide", ".env"])
    s.plan_hidden(a, session, lambda line: None)
    session = tmp_path / "session2"
    session.mkdir()
    os.rename(ws / "config", ws / ".git-x")
    os.makedirs(ws / ".git", exist_ok=True)
    os.rename(ws / ".git-x", ws / ".git/config")
    said = []
    s.plan_hidden(a, session, said.append)
    assert [item["sandbox"] for item in a.hide_plan["hidden"]] == ["/work/.git/config/.env"]
    assert any(line.startswith("re-hidden (--hide): /work/.git/config/.env") for line in said)
    cmd = s.bwrap_command(a, session, tmp_path / "home")
    assert "/work/.git/config/.env" in cmd


@pytest.mark.parametrize("name", ["a,b", "a\nb"])
def test_a_folder_given_a_name_a_mount_cannot_carry_refuses_the_start(tmp_path, monkeypatch, name):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg"))
    ws, session = tmp_path / "ws", tmp_path / "session"
    (ws / "config").mkdir(parents=True)
    (ws / "config/.env").write_text(SECRET)
    session.mkdir()
    a = s.parse_args(["codex", "--backend", "podman", "--workspace", str(ws), "--hide", ".env"])
    s.plan_hidden(a, session, lambda line: None)
    os.rename(ws / "config", ws / name)
    fresh = []
    for number in range(3):
        fresh.append(tmp_path / f"s{number}")
        fresh[-1].mkdir()
    with pytest.raises(ValueError) as caught:
        s.plan_hidden(a, fresh[0], lambda line: None)
    text = str(caught.value)
    assert "--hide .env" in text and "rename it back" in text.lower() and "mv " in text
    # the human's way out: renamed back, or the --hide dropped
    os.rename(ws / name, ws / "config")
    assert [i["sandbox"] for i in s.plan_hidden(a, fresh[1], lambda line: None)["hidden"]] == ["/work/config/.env"]
    os.rename(ws / "config", ws / name)
    a2 = s.parse_args(["codex", "--backend", "podman", "--workspace", str(ws)])
    assert s.plan_hidden(a2, fresh[2], lambda line: None)["hidden"] == []


def test_a_dry_run_keeps_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg"))
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / ".env").write_text(SECRET)
    a = s.parse_args(["codex", "--backend", "bwrap", "--workspace", str(ws), "--hide", ".env"])
    s.plan_hidden(a, say=lambda line: None)
    assert not (tmp_path / "xdg").exists()
