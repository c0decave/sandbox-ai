"""Class review 0.2.87, round 1, group R3 (B18 edge input): the app started in a folder that is gone."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def in_gone_folder(tmp_path, *argv):
    """ARGV (python ...) run from a folder deleted after the shell went into it - a removed worktree, a cleaned /tmp
    dir (as the CLI's user reports B18.1)."""
    gone = tmp_path / "gone"
    gone.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    env = {**os.environ, "PYTHONPATH": str(ROOT), "HOME": str(home)}
    return subprocess.run(["sh", "-c", 'cd "$1" && rmdir "$1" && shift && exec "$@"', "sh", str(gone), *argv],
                          cwd=tmp_path, capture_output=True, text=True, env=env, timeout=120), home


@pytest.mark.parametrize("argv", (["-m", "sandbox_ai_app", "--version"],
                                  ["-c", "import sys, sandbox_ai_app.launch as l; sys.exit(l.main(['app', '--version']))"],
                                  ["-c", "import sandbox_ai_app.main"]))
def test_the_app_starts_from_a_folder_that_is_gone(tmp_path, argv):
    """__main__, the launch command and main: no FileNotFoundError traceback at import (os.getcwd() for each import
    path entry), and the app goes on in HOME, so its later relative lookups and child processes have a folder."""
    done, _ = in_gone_folder(tmp_path, sys.executable, *argv)
    assert done.returncode == 0 and "Traceback" not in done.stderr, done.stderr


def test_the_app_goes_on_in_home_and_never_imports_from_the_gone_folder(tmp_path):
    done, home = in_gone_folder(tmp_path, sys.executable, "-c",
                                "import os, sys, sandbox_ai_app.main; print(os.getcwd()); "
                                "print(any(p in ('', '.') or not os.path.isabs(p) for p in sys.path))")
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == [str(home), "False"], done.stdout + done.stderr
