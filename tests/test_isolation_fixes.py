"""Review 0.2.80 B (launcher/isolation), decided by the user 2026-12-13: the unclear refusals (a ~user path option, a kept
HOME whose folder the agent replaced by a file) and, below, the other holes of that review. Permanent regression tests;
the starts run through the real entry point against a fake Podman (live_fakes.Host)."""
import importlib.util
import os
from pathlib import Path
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


s = load("agent_sandbox_isolation_fixes_tests", "sandbox/agent_sandbox.py")


# --- 5: two refusals that said nothing useful ---------------------------------------------------------------------

@pytest.mark.parametrize("option", ["--workspace", "--state-dir", "--log-dir", "--copy", "--mount", "--auth-file"])
def test_a_path_option_with_an_unknown_user_names_the_option_and_the_value(tmp_path, option):
    host = Host(tmp_path / "host")
    host.add_image("localhost/claude-sandbox:latest")
    value = "~nosuchuser9/x" + (":.x" if option == "--copy" else ":/mnt/x:ro" if option == "--mount" else "")
    done = host.run("claude", "--dry-run", option, value)
    assert done.returncode == 1
    assert "Could not determine home directory" not in done.stderr
    assert f"{option} ~nosuchuser9/x" in done.stderr and "nosuchuser9" in done.stderr and "no such user" in done.stderr


def test_a_path_with_your_own_home_or_a_known_user_is_no_error(tmp_path):
    s.check_user_homes(s.parse_args(["claude", "--workspace", "~/x", "--state-dir", "~root/x"]))


@pytest.mark.parametrize("name", [".claude", ".config"])
def test_a_kept_home_whose_folder_the_agent_replaced_by_a_file_is_moved_aside_and_the_start_goes_on(tmp_path, name):
    host = Host(tmp_path / "host")
    host.add_image("localhost/claude-sandbox:latest")
    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    (state / name).write_text("the agent was here")
    done = host.run("claude", "--no-tmux", "--no-checkpoint", "--state-dir", str(state), env={"FAKE_PODMAN_RUN": "0:0"})
    assert done.returncode == 0, done.stderr
    assert "File exists" not in done.stderr
    assert f"{name} of the HOME was a file, not a folder" in done.stderr and "moved to" in done.stderr
    assert (state / name).is_dir() or not (state / name).exists()
    moved = [p for p in state.iterdir() if p.name.startswith(name + ".moved-")]
    assert len(moved) == 1 and moved[0].read_text() == "the agent was here"


def test_a_folder_blocked_by_a_file_elsewhere_is_said_with_the_way_out(tmp_path):
    error = FileExistsError(17, "File exists", str(tmp_path / "home/.local/share"))
    text = s.explain_os_error(error)
    assert str(tmp_path / "home/.local/share") in text and "file" in text and "mv " in text
    assert s.explain_os_error(ValueError("x")) is None
