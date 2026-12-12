"""install.sh and the shell start files (review of install, packaging, update and macOS, 2026-12-11): the PATH block
is put where the user's shell reads it, and a start file that cannot be written is said - never a traceback, never
only a hint that lies."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()
ROOT = Path(__file__).resolve().parents[1]
BEGIN = "# >>> sandbox-ai >>>"


@pytest.fixture(autouse=True)
def nothing_left(tmp_path):
    yield
    home_guard.remove(tmp_path)


def install(tmp_path, *args, **extra):
    """install.sh --user --from the checkout, in a temporary HOME (nothing of this machine's)."""
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "SANDBOX_AI_OSV_DUMPS": "http://127.0.0.1:9",
           "SANDBOX_AI_NO_TIMER": "1", "SHELL": "/bin/bash", **extra}
    return subprocess.run(["bash", str(ROOT / "install.sh"), "--user", "--from", str(ROOT), "--no-app-deps",
                           "--no-app-terminal", "--no-packages", *args], capture_output=True, text=True, env=env,
                          timeout=180)


def test_a_start_file_that_cannot_be_written_is_said_and_the_path_is_told(tmp_path):
    """A ~/.bashrc that cannot be changed (a directory here - root writes through any mode -, in real life a read-only
    link into a managed dotfiles store): no traceback, one line that names the file, the command that does it by
    hand, and no "source ~/.bashrc" that would change nothing."""
    home = tmp_path / "home"
    (home / ".bashrc").mkdir(parents=True)
    result = install(tmp_path)
    assert result.returncode == 0, result.stderr
    assert "Traceback" not in result.stderr, result.stderr
    assert "~/.bashrc" in result.stderr and "could not" in result.stderr, result.stderr
    assert f'export PATH="{home}/.local/bin:$PATH"' in result.stderr, result.stderr
    assert "source ~/.bashrc" not in result.stderr, result.stderr
    # ... and uninstalling does not stumble over it either
    gone = install(tmp_path, "--uninstall")
    assert gone.returncode == 0 and "Traceback" not in gone.stderr, gone.stderr


def test_a_zsh_login_shell_on_linux_gets_a_zshrc_too(tmp_path):
    """zsh does not read ~/.bashrc: with SHELL=zsh and no ~/.zshrc yet the block goes into one (as on macOS)."""
    result = install(tmp_path, SHELL="/usr/bin/zsh")
    assert result.returncode == 0, result.stderr
    home = tmp_path / "home"
    assert BEGIN in (home / ".zshrc").read_text()
    assert BEGIN in (home / ".bashrc").read_text()
    assert "source ~/.zshrc" in result.stderr, result.stderr
    again = install(tmp_path, "--uninstall", SHELL="/usr/bin/zsh")
    assert again.returncode == 0, again.stderr
    assert BEGIN not in (home / ".zshrc").read_text()


def test_without_zsh_no_zshrc_is_made_on_linux(tmp_path):
    assert install(tmp_path).returncode == 0
    assert not (tmp_path / "home/.zshrc").exists()


def test_zdotdir_is_where_zsh_reads_its_rc(tmp_path):
    """ZDOTDIR moves zsh's start files: the block goes there, and uninstalling finds it there."""
    home = tmp_path / "home"
    zdot = home / ".config" / "zsh"
    zdot.mkdir(parents=True)
    (zdot / ".zshrc").write_text("setopt nobeep\n")
    result = install(tmp_path, SHELL="/usr/bin/zsh", ZDOTDIR=str(zdot))
    assert result.returncode == 0, result.stderr
    assert BEGIN in (zdot / ".zshrc").read_text()
    assert not (home / ".zshrc").exists(), "the file zsh does not read is not made"
    assert install(tmp_path, "--uninstall", SHELL="/usr/bin/zsh", ZDOTDIR=str(zdot)).returncode == 0
    assert (zdot / ".zshrc").read_text() == "setopt nobeep\n"


def test_a_block_left_in_home_zshrc_before_zdotdir_was_set_is_removed(tmp_path):
    home = tmp_path / "home"
    (home / ".config/zsh").mkdir(parents=True)
    (home / ".zshrc").write_text("setopt nobeep\n")
    assert install(tmp_path, SHELL="/usr/bin/zsh").returncode == 0
    assert BEGIN in (home / ".zshrc").read_text()
    gone = install(tmp_path, "--uninstall", SHELL="/usr/bin/zsh", ZDOTDIR=str(home / ".config/zsh"))
    assert gone.returncode == 0, gone.stderr
    assert (home / ".zshrc").read_text() == "setopt nobeep\n"


@pytest.mark.skipif(not shutil.which("zsh"), reason="no zsh here")
def test_zsh_started_with_zdotdir_finds_the_commands(tmp_path):
    home = tmp_path / "home"
    zdot = home / ".config" / "zsh"
    zdot.mkdir(parents=True)
    assert install(tmp_path, SHELL="/usr/bin/zsh", ZDOTDIR=str(zdot)).returncode == 0
    found = subprocess.run(["zsh", "-i", "-c", "command -v sandbox-ai"], capture_output=True, text=True, timeout=60,
                           env={"HOME": str(home), "ZDOTDIR": str(zdot), "PATH": "/usr/bin:/bin"})
    assert found.stdout.strip() == str(home / ".local/bin/sandbox-ai"), found.stderr


def test_a_mac_gets_no_desktop_entry(tmp_path):
    """A .desktop file is for Linux desktops; on macOS (a stand-in uname says Darwin) none is written."""
    fake = tmp_path / "fake-bin"
    fake.mkdir()
    (fake / "uname").write_text("#!/bin/sh\n[ \"$1\" = -s ] && echo Darwin || /bin/uname \"$@\"\n")
    (fake / "uname").chmod(0o755)
    result = install(tmp_path, PATH=f"{fake}:/usr/bin:/bin", SHELL="/bin/zsh")
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "home/.local/share/applications/sandbox-ai-app.desktop").exists()
    assert (tmp_path / "home/.local/bin/sandbox-ai").is_symlink()


def test_install_sh_uninstall_turns_the_timers_off_too(tmp_path):
    """The update timer (and the schedules' one) would run the removed installation every 15 minutes, for ever: docs
    say `./install.sh --uninstall` does what `sandbox-ai uninstall` does, and that turns them off first. Fakes stand
    in for systemctl; only the unit files sandbox-ai wrote (their marker line) are touched."""
    assert install(tmp_path).returncode == 0
    home = tmp_path / "home"
    units = home / ".config" / "systemd" / "user"
    units.mkdir(parents=True)
    update = "# Written by sandbox-ai update mode; removed by update mode off and sandbox-ai uninstall."
    schedule = "# Written by sandbox-ai schedule enable; removed by schedule disable and sandbox-ai uninstall."
    for name, marker in (("sandbox-ai-update", update), ("sandbox-ai-schedule", schedule)):
        for suffix in (".timer", ".service"):
            (units / f"{name}{suffix}").write_text(f"{marker}\n[Unit]\nDescription=x\n")
    (units / "mine.timer").write_text("[Timer]\n")  # someone else's: stays
    fake = tmp_path / "fake-bin"
    fake.mkdir()
    log = tmp_path / "systemctl.log"
    (fake / "systemctl").write_text(f'#!/bin/sh\necho "$@" >> {log}\n')
    (fake / "systemctl").chmod(0o755)
    result = install(tmp_path, "--uninstall", PATH=f"{fake}:/usr/bin:/bin")
    assert result.returncode == 0, result.stderr
    assert sorted(path.name for path in units.iterdir()) == ["mine.timer"]
    calls = log.read_text()
    assert "disable --now sandbox-ai-update.timer" in calls and "disable --now sandbox-ai-schedule.timer" in calls
    # a dry run only lists
    assert install(tmp_path, "--uninstall", "--dry-run").returncode == 0
