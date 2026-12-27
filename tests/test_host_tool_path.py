"""Live audit 2026-12-25 (R2): a macOS host over non-interactive SSH has PATH=/usr/bin:/bin:/usr/sbin:/sbin (Homebrew
comes from ~/.zprofile, a login shell's file). sandbox-ai there said "Podman: not found / podman machine: none" though
both exist, and the app's fixes (`brew ...`, `podman machine ...`) ended in "command not found". Every script
sandbox-ai runs on a host, and sandbox-ai itself, finds the usual tool folders: one place each (hosts.PATH_HEAD,
main.usual_path)."""
import importlib.util
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BARE = "/usr/bin:/bin:/usr/sbin:/sbin"


def load(name):
    spec = importlib.util.spec_from_file_location(f"tool_path_{name}", ROOT / "sandbox" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_line(line, home, path=BARE):
    """What ssh's remote shell does with LINE: `$SHELL -c LINE`."""
    return subprocess.run(["/bin/sh", "-c", line], env={"HOME": str(home), "PATH": path}, capture_output=True,
                          text=True, timeout=30)


def test_a_script_for_a_host_finds_a_tool_of_the_users_own_folder(tmp_path):
    h = load("hosts")
    tool = tmp_path / ".local" / "bin" / "brew-fixture"
    tool.parent.mkdir(parents=True)
    tool.write_text("#!/bin/sh\necho brewed\n")
    tool.chmod(0o755)
    done = run_line(h.neutral_command("brew-fixture"), tmp_path)
    assert (done.returncode, done.stdout) == (0, "brewed\n"), done.stderr


def test_the_path_head_adds_only_folders_that_exist_and_are_missing_behind_what_is_there(tmp_path):
    h = load("hosts")
    (tmp_path / ".local" / "bin").mkdir(parents=True)
    own = f"{tmp_path}/.local/bin"
    added = [folder for folder in ("/opt/homebrew/bin", "/opt/homebrew/sbin", "/usr/local/bin", "/usr/local/sbin")
             if os.path.isdir(folder)] + [own]
    done = run_line(h.neutral_command('printf %s "$PATH"'), tmp_path)
    assert done.stdout == ":".join([BARE, *added]), done.stdout
    again = run_line(h.neutral_command('printf %s "$PATH"'), tmp_path, path=done.stdout)
    assert again.stdout == done.stdout  # nothing twice
    assert "/nonexistent" not in done.stdout


def test_neutral_script_gives_the_script_without_the_head():
    h = load("hosts")
    assert h.neutral_script(h.neutral_command("exec true")) == "exec true"
    assert h.neutral_script(h.remote_command({}, ["doctor"])).startswith("if ")
    assert h.PATH_HEAD in h.neutral_script(h.neutral_command("exec true"), head=True)


def test_every_remote_command_carries_the_head():
    h = load("hosts")
    for line in (h.remote_command({}, ["doctor"]), h.remote_command({"command": "/opt/x/sandbox-ai"}, ["doctor"]),
                 h.remote_command({}, ["update"], sudo="batch"),
                 h.remote_command({}, ["claude"], env={"SANDBOX_AI_APP_TAB": "0123abcd"})):
        assert h.neutral_script(line, head=True).startswith(h.PATH_HEAD), line
        assert h.neutral_script(line, head=True).count(h.PATH_HEAD) == 1


def test_sandbox_ai_itself_adds_the_usual_folders(tmp_path):
    m = load("main")
    homebrew, own = tmp_path / "opt/homebrew/bin", tmp_path / "home/.local/bin"
    homebrew.mkdir(parents=True)
    own.mkdir(parents=True)
    env = {"PATH": BARE, "HOME": str(tmp_path / "home")}
    m.usual_path(env, folders=(str(homebrew), str(tmp_path / "none"), "~/.local/bin"))
    assert env["PATH"] == f"{BARE}:{homebrew}:{own}"
    m.usual_path(env, folders=(str(homebrew), "~/.local/bin"))
    assert env["PATH"] == f"{BARE}:{homebrew}:{own}"  # nothing twice
    empty = {"HOME": str(tmp_path / "home")}
    m.usual_path(empty, folders=(str(homebrew),))
    assert empty["PATH"].endswith(str(homebrew)) and not empty["PATH"].startswith(":")


def bare_without(name, folder):
    """FOLDER: a PATH folder with every command of BARE but NAME (links to them), the bare path of a host that has NAME
    nowhere in it - a CI runner has Podman in /usr/bin (ubuntu-24.04's image), which the bare path finds first."""
    folder.mkdir()
    for part in BARE.split(":"):
        try:
            entries = sorted(os.scandir(part), key=lambda entry: entry.name)
        except OSError:
            continue
        for entry in entries:
            if entry.name != name and not (folder / entry.name).exists() and not (folder / entry.name).is_symlink():
                (folder / entry.name).symlink_to(entry.path)
    return str(folder)


def test_the_real_entry_point_finds_podman_of_a_folder_the_bare_path_lacks(tmp_path):
    """e2e: `sandbox-ai doctor --json` with the PATH of a non-interactive SSH command and a podman only in
    ~/.local/bin: it is found (the fixture answers --version)."""
    home = tmp_path / "home"
    tool = home / ".local" / "bin" / "podman"
    tool.parent.mkdir(parents=True)
    tool.write_text("#!/bin/sh\necho 'podman version 5.4.0'\n")
    tool.chmod(0o755)
    env = {"HOME": str(home), "PATH": bare_without("podman", tmp_path / "bare"),
           "XDG_STATE_HOME": str(tmp_path / "state"), "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_DATA_HOME": str(tmp_path / "data"),
           "SANDBOX_AI_SECRETS": "file"}
    done = subprocess.run([str(ROOT / "sandbox-ai"), "doctor"], env=env, capture_output=True, text=True, timeout=120)
    lines = [line for line in (done.stdout + done.stderr).splitlines() if "odman" in line]
    assert not any("not found" in line for line in lines if line.lstrip().lower().startswith(("fail podman:", "fail  podman:"))), lines
    assert any("5.4.0" in line for line in lines), done.stdout + done.stderr
