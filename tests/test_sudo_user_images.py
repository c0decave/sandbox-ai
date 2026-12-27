"""Under sudo a user's images are built in that user's own Podman store, never silently in root's (user report
2026-12-26: `sudo sandbox-ai outdated --update` - rootless Podman keeps one store per user, and root's is looked in by
no sandbox of the user's; a start refuses root).

`build`, `outdated` (its list and --update) and `update --all` run as SUDO_USER (allusers.run_as: root's own copy,
dropped to the user, a clean environment); on a terminal what they would do is shown and asked once, then done with
--yes. Where root's copy cannot be handed to the user, nothing is built: one line, and on a terminal the offer to run
the user's own sandbox-ai as them right away. The doctor asks the user's store about their images. The timer's image
refresh never builds into root's store. The e2e tests run the real ./sandbox-ai as root (this checkout cannot be
root's copy for a user here: the refusal is what they see) with Podman faked; the others stand in for run_as.
"""
import importlib.util
import json
import os
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from live_fakes import Host  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_allusers_sudo_test", ROOT / "sandbox/allusers.py")
au = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(au)
NEEDS_ROOT = pytest.mark.skipif(os.geteuid() != 0, reason="sudo's case is root's: ./sandbox-ai must run as root")


@pytest.fixture
def alice(tmp_path, monkeypatch):
    """A user alice (uid 1000) in a passwd file of the test's own; this process counts as root through sudo."""
    home = tmp_path / "home" / "alice"
    home.mkdir(parents=True)
    passwd = tmp_path / "passwd"
    passwd.write_text(f"alice:x:1000:1000:alice:{home}:/bin/sh\nroot:x:0:0:root:/root:/bin/sh\n")
    monkeypatch.setenv(au.PASSWD_ENV, str(passwd))
    monkeypatch.setenv("SUDO_USER", "alice")
    monkeypatch.delenv(au.EUID_ENV, raising=False)
    monkeypatch.setattr(au.os, "geteuid", lambda: 0)
    monkeypatch.setattr(au, "own_copy", lambda: (sys.executable, str(au.HERE / "main.py")))
    monkeypatch.setattr(au, "open_home", lambda user: os.open(str(home), os.O_RDONLY))
    return {"home": home, "passwd": passwd}


class Runner:
    """run_as stood in for: each call recorded; outdated --json answers LISTED."""

    def __init__(self, listed=None, status=0):
        self.calls, self.listed, self.status = [], listed, status

    def __call__(self, name, command, rest, stdout=None, stderr=None):
        self.calls.append((name, command, list(rest)))
        if stdout is not None and self.listed is not None:
            stdout.write(json.dumps(self.listed).encode())
        return self.status


LISTED = {"items": [{"kind": "image", "name": "claude", "what": "built from other files", "command":
                     "sandbox-ai build claude"}], "count": 1, "read": None, "modes": {"mcp": "notify",
                                                                                      "toolchain": "notify"},
          "security_mode": "standard", "window": "03:00-05:00"}


def test_a_build_under_sudo_runs_as_the_user(alice):
    said, runner = [], Runner()
    assert au.for_sudo_user("build", ["claude"], said.append, terminal=False, runner=runner) == 0
    assert runner.calls == [("alice", "build", ["claude"])]
    assert any("as alice (sudo)" in line for line in said), said


def test_outdated_update_on_a_terminal_shows_the_list_asks_once_and_takes_them_as_the_user(alice, capsys):
    runner = Runner(LISTED)
    status = au.for_sudo_user("outdated", ["--update"], lambda text: None, terminal=True, read=lambda p: "y",
                              runner=runner)
    assert status == 0
    assert runner.calls[0] == ("alice", "outdated", ["--json"]), "the list, read as the user"
    assert runner.calls[1] == ("alice", "outdated", ["--update", "--yes"])
    assert "1 outdated" in capsys.readouterr().out


def test_no_takes_nothing_and_nothing_listed_asks_nothing(alice):
    runner = Runner(LISTED)
    assert au.for_sudo_user("outdated", [], lambda text: None, terminal=True, read=lambda p: "n", runner=runner) == 0
    assert len(runner.calls) == 1
    empty = Runner({**LISTED, "items": [], "count": 0})
    asked = []
    au.for_sudo_user("outdated", ["--update"], lambda text: None, terminal=True,
                     read=lambda p: asked.append(p) or "y", runner=empty)
    assert len(empty.calls) == 1 and asked == []


def test_update_all_shows_its_plan_then_does_it_as_the_user(alice, monkeypatch):
    monkeypatch.setattr(au, "sudo_self_update", lambda rest, say, environ=None: None)
    runner = Runner()
    au.for_sudo_user("update", ["--all"], lambda text: None, terminal=True, read=lambda p: "y", runner=runner)
    assert runner.calls == [("alice", "update", ["--all", "--dry-run"]), ("alice", "update", ["--all", "--yes"])]


def test_it_does_not_apply_without_sudo_or_for_another_engine(alice, monkeypatch):
    runner = Runner()
    assert au.for_sudo_user("build", ["claude", "--podman-url", "unix:///x"], print, runner=runner) is None
    assert au.for_sudo_user("build", ["--help"], print, runner=runner) is None
    assert au.for_sudo_user("update", ["--check"], print, runner=runner) is None
    monkeypatch.delenv("SUDO_USER")
    assert au.for_sudo_user("build", ["claude"], print, runner=runner) is None
    monkeypatch.setenv("SUDO_USER", "root")
    assert au.for_sudo_user("build", ["claude"], print, runner=runner) is None
    assert runner.calls == []


def test_where_roots_copy_cannot_run_as_the_user_nothing_is_built_and_it_is_offered(alice, monkeypatch):
    def refused():
        raise ValueError("other users cannot reach /root")
    monkeypatch.setattr(au, "own_copy", refused)
    said, runner = [], Runner()
    assert au.for_sudo_user("build", ["claude"], said.append, terminal=False, runner=runner) == 1
    assert runner.calls == [] and said[0].startswith("sandbox-ai build: error: nothing built: the images are alice's")
    started = []

    class Done:
        def __init__(self, argv, **more):
            started.append(argv)
    monkeypatch.setattr(au.subprocess, "Popen", Done)
    monkeypatch.setattr(au, "drop_command", lambda user, argv, **more: ["runuser", "-u", user["name"], "--", *argv])
    status = au.for_sudo_user("outdated", ["--update"], said.append, terminal=True, read=lambda p: "",
                              runner=runner, copy_runner=lambda process, out, err: 0)
    assert status == 0 and started and started[0][:4] == ["runuser", "-u", "alice", "--"]
    assert started[0][-3:] == ["outdated", "--update", "--yes"] and "exec sandbox-ai" in " ".join(started[0])


def test_the_doctor_asks_the_users_store_about_their_images(alice, monkeypatch):
    monkeypatch.setattr(au, "drop_command", lambda user, argv, **more: ["runuser", "-u", user["name"], "--", *argv])
    argv = au.sudo_podman(["podman", "image", "inspect", "localhost/claude-sandbox:latest"])
    assert argv[:4] == ["runuser", "-u", "alice", "--"] and argv[-3:] == ["image", "inspect",
                                                                          "localhost/claude-sandbox:latest"]
    assert any(word == f"HOME={alice['home']}" for word in argv)
    assert au.sudo_podman(["podman", "--remote", "--url", "x", "ps"])[:1] == ["podman"]


# -- through the real entry point (as root, this checkout is no copy a user can be handed: the refusal) --

def sudo_env(host, tmp_path):
    passwd = tmp_path / "passwd"
    home = tmp_path / "alice"
    home.mkdir(exist_ok=True)
    passwd.write_text(f"alice:x:1000:1000:alice:{home}:/bin/sh\n")
    plain = tmp_path / "plain-bin"
    plain.mkdir(exist_ok=True)
    if not (plain / "podman").exists():
        (plain / "podman").symlink_to(host.bin / "podman")
    # (no uidshim: this is root through sudo)
    return {"PATH": f"{plain}:/usr/bin:/bin", "SUDO_USER": "alice", au.PASSWD_ENV: str(passwd), "FAKE_PYTHON": ""}


@NEEDS_ROOT
@pytest.mark.parametrize("words", [["build", "claude"], ["outdated", "--update", "--yes"], ["update", "--all", "--yes"]])
def test_e2e_nothing_is_built_into_roots_store_under_sudo(tmp_path, words):
    host = Host(tmp_path / "h")
    host.add_image("localhost/claude-sandbox:latest", labels={"sandbox-ai.build-hash": "0" * 64})
    if au.copy_problem(au.HERE, 0, os.path.realpath(sys.executable)) is None:
        pytest.skip("this checkout could be root's own copy here: it would run as alice (the in-process tests)")
    done = host.run(*words, env=sudo_env(host, tmp_path), timeout=300)
    assert done.returncode == 1, done.stdout + done.stderr
    assert f"sandbox-ai {words[0]}: error: nothing built: the images are alice's" in done.stderr, done.stderr
    assert host.builds() == [], "never into root's store"
