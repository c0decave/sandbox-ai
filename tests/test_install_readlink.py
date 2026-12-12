"""install.sh without GNU `readlink -f` (macOS before 12.3; review of install, packaging, update and macOS)."""
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def nothing_left(tmp_path):
    yield
    home_guard.remove(tmp_path)


def fake_readlink(tmp_path):
    fake = tmp_path / "fake-bin"
    fake.mkdir()
    (fake / "readlink").write_text('#!/bin/sh\n[ "$1" = -f ] && { echo "readlink: illegal option -- f" >&2; exit 1; }\n'
                                   'exec /usr/bin/readlink "$@"\n')
    (fake / "readlink").chmod(0o755)
    return fake


def test_the_installer_finds_its_own_folder_without_readlink_f(tmp_path):
    """Its own folder - and the release keys beside it - come from Python's realpath: from an empty answer of a
    readlink that refuses -f, `dirname` made the folder it runs in the installer's own, and a sandbox/release-signers
    there the list of keys to trust."""
    fake = fake_readlink(tmp_path)
    planted = tmp_path / "elsewhere"
    (planted / "sandbox").mkdir(parents=True)
    (planted / "sandbox" / "release-signers").write_text("not a key at all\n")  # (read, it would stop the check)
    home = tmp_path / "home"
    home.mkdir()
    env = {"HOME": str(home), "PATH": f"{fake}:/usr/bin:/bin", "SANDBOX_AI_NO_TIMER": "1"}
    done = subprocess.run(["bash", str(ROOT / "install.sh"), "--user", "--check", "--source", "http://127.0.0.1:9/o/r"],
                          capture_output=True, text=True, env=env, cwd=planted, timeout=60)
    assert "illegal option" not in done.stderr, done.stderr
    assert "not a release key" not in done.stderr, done.stderr  # (the planted file was not taken for the installer's)
    assert "cannot reach" in done.stderr, done.stderr  # (the check got as far as the network)


def test_an_install_through_a_link_without_readlink_f(tmp_path):
    """The sandbox-ai-update link of an installation runs install.sh through a symbolic link: its tree is found."""
    fake = fake_readlink(tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    env = {"HOME": str(home), "PATH": f"{fake}:/usr/bin:/bin", "SANDBOX_AI_NO_TIMER": "1",
           "SANDBOX_AI_OSV_DUMPS": "http://127.0.0.1:9"}
    done = subprocess.run(["bash", str(ROOT / "install.sh"), "--user", "--from", str(ROOT), "--no-app-deps",
                           "--no-app-terminal", "--no-packages", "--no-modify-rc"], capture_output=True, text=True,
                          env=env, timeout=180)
    assert done.returncode == 0, done.stderr
    link = home / ".local/bin/sandbox-ai-update"
    assert link.is_symlink()
    again = subprocess.run(["bash", str(link), "--check", "--from", str(ROOT)], capture_output=True, text=True, env=env,
                           timeout=60)
    assert again.returncode == 0 and "installed: " in again.stdout, again.stdout + again.stderr
