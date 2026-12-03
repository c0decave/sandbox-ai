"""User report 2026-12-03: `sandbox-ai service add RUN android-emulator` in a folder that was deleted meanwhile (a
release's dist/ folder) said only "sandbox-ai service: [Errno 2] No such file or directory". A command run where the
current folder is gone says so, with what to do (cd to a folder that exists), through the real entry point."""
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def run_in_gone_folder(tmp_path, *args):
    folder = tmp_path / "gone"
    folder.mkdir()
    env = {**os.environ, "HOME": str(tmp_path / "home"), "XDG_STATE_HOME": str(tmp_path / "state"),
           "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_DATA_HOME": str(tmp_path / "data")}
    return subprocess.run([str(ROOT / "sandbox-ai"), *args], cwd=folder, env=env, capture_output=True, text=True,
                          timeout=60, preexec_fn=lambda: os.rmdir(folder))


def test_a_command_in_a_deleted_folder_says_that_the_folder_is_gone(tmp_path):
    # (a start reads its workspace from the current folder: refused with what to do)
    done = run_in_gone_folder(tmp_path, "claude", "--dry-run")
    assert done.returncode != 0
    assert "[Errno 2]" not in done.stderr
    assert "current folder" in done.stderr and "cd " in done.stderr, done.stderr


def test_service_add_needs_no_folder_and_works_in_a_deleted_one(tmp_path):
    """User report 2026-12-03 (again, on a host with an older sandbox-ai): `sandbox-ai service add RUN
    android-emulator` in a deleted release folder said "[Errno 2] No such file or directory". It reads no folder:
    it goes on (from HOME) and says what it says anywhere - here that no such start runs."""
    done = run_in_gone_folder(tmp_path, "service", "add", "nosuch", "android-emulator")
    assert "[Errno 2]" not in done.stderr and "current folder" not in done.stderr, done.stderr
    assert "nothing named nosuch" in done.stderr, done.stderr


def test_a_command_that_needs_no_folder_still_works_there(tmp_path):
    done = run_in_gone_folder(tmp_path, "--version")
    assert done.returncode == 0, done.stderr


# --- user report 2026-12-03: a new start's tab on another host: every entry of its menu greyed out ----------------

def load_hosts():
    import importlib.util
    spec = importlib.util.spec_from_file_location("sandbox_hosts_tab_tag", ROOT / "sandbox" / "hosts.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_hosts_command_line_carries_the_app_tab_of_its_start():
    """The app finds a start's session by the tag its tab gives it (SANDBOX_AI_APP_TAB, kept in run.json as app_tab);
    a start on another host never got it (ssh passes no variables): the remote script exports it first. Only names of
    the app's own variables, only a value of letters and digits."""
    h = load_hosts()
    line = h.remote_command({}, ["claude", "--workspace", "/w"], env={"SANDBOX_AI_APP_TAB": "0123abcd"})
    script = h.neutral_script(line)
    assert script.startswith("export SANDBOX_AI_APP_TAB=0123abcd; ") and "exec sandbox-ai claude" in script
    assert h.neutral_script(h.remote_command({}, ["claude"])).startswith("if ")  # nothing without it
    for bad in ({"PATH": "/x"}, {"SANDBOX_AI_APP_TAB": "x; rm -rf ~"}, {"SANDBOX_AI_APP_TAB": ""}):
        try:
            h.remote_command({}, ["claude"], env=bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_commands_that_read_no_folder_still_work_in_a_deleted_folder(tmp_path):
    """The app's background calls, a shell's `eval "$(sandbox-ai completion bash)"`, a Tab press and help pages run
    from wherever their shell was; they must not be refused (and must print nothing about the folder)."""
    for args in (["list", "--json"], ["completion", "bash"], ["__complete", "sandbox-ai", "l"], ["net", "--help"],
                 ["hosts", "list"]):
        done = run_in_gone_folder(tmp_path, *args)
        assert "current folder" not in done.stderr, (args, done.stderr)
