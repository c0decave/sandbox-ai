"""install.sh --full[=GROUPS] (user 2026-12-13: "how and when is a complete installation of all components started? can
it be done?" - choosable, with a preview): after the program the rest - sandbox-ai install --plan first, then, on a
terminal, one question (--yes: none), otherwise it does what it was told. The groups are chosen; a system installation
leaves it to the user; a failure is a line, never a failure of the installation. Run end to end through install.sh
with a fake source of OSV's dumps (the one group that needs no Podman)."""
import os
from pathlib import Path
import pty
import select
import subprocess
import sys
import time

import shutil

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_install import ROOT, copy_of, environment, install, installed, osv_server  # noqa: E402,F401
from test_install import room_for_the_osv_build  # noqa: E402


@pytest.fixture
def room(tmp_path):
    """Where a test that builds the copy from OSV's dumps installs: a place with the 2 GiB free the build asks for
    (packages.MIN_FREE), as in test_install.py - on a machine whose temporary folders are smaller the build refuses
    (rightly) and the copy is never made, which is no failure of --full; the test is skipped with its reason."""
    place = room_for_the_osv_build(tmp_path)
    if place is None:
        pytest.skip("no temporary location of this machine has the 2 GiB free that the build from OSV's dumps asks for "
                    "(packages.MIN_FREE); the check itself is tested in test_packages_cmd.py")
    yield place
    if place != tmp_path:
        shutil.rmtree(place, ignore_errors=True)


def full(tmp_path, *args, **extra):
    return install(tmp_path, "--from", str(ROOT), "--no-packages", *args, SANDBOX_AI_OSV_DUMPS=extra.pop(
        "osv"), SANDBOX_AI_SOURCE=extra.pop("source"), **extra)


def test_full_says_the_plan_first_then_installs_when_nobody_can_be_asked(room, osv_server):
    tmp_path = room
    result = full(tmp_path, "--full=data", osv=osv_server, source=f"{osv_server}/o/r")
    assert result.returncode == 0, result.stderr
    err = result.stderr
    assert "--full: what the rest of the installation takes" in err
    assert "to install" in err and "download" in err and "data:malicious-packages" in err
    assert err.index("to install") < err.index("fetching"), "the sizes come before the first download"
    assert (copy_of(tmp_path) / "osv-malicious.json").is_file(), "no terminal to ask: it does what it was told"
    assert "install all of this now?" not in err


def test_the_groups_are_chosen_and_checked(tmp_path, osv_server):
    refused = install(tmp_path, "--from", str(ROOT), "--full=images,nothing")
    assert refused.returncode != 0 and "--full takes groups" in refused.stderr
    assert not installed(tmp_path).exists(), "refused before anything was installed"
    for argument in ("--yes", "--accept-license"):
        refused = install(tmp_path, "--from", str(ROOT), argument, *(["codeql"] if argument != "--yes" else []))
        assert refused.returncode != 0 and "go with --full" in refused.stderr, argument
    refused = install(tmp_path, "--check", "--full")
    assert refused.returncode != 0 and "--full goes with an installation" in refused.stderr
    # nothing asked for: the program alone, as before
    result = full(tmp_path, osv=osv_server, source=f"{osv_server}/o/r")
    assert result.returncode == 0 and "--full" not in result.stderr


def test_a_system_installation_leaves_it_to_the_user(tmp_path, osv_server):
    """root's Podman is not the user's: said in one line, the installation itself succeeds (here: only the user's
    path of the script is run; the message is the script's own for a mode that is not user)."""
    script = (ROOT / "install.sh").read_text()
    assert "if [[ $mode != user ]]; then\n    note \"--full builds the images" in script
    assert script.count("\nfull_setup\n") == 1 and script.count("\n  full_setup\n") == 1, "both ends call it"


def test_help_and_the_usage_name_it():
    out = subprocess.run(["bash", str(ROOT / "install.sh"), "--help"], capture_output=True, text=True, timeout=60)
    for word in ("--full[=GROUPS]", "--yes", "--accept-license NAME", "sandbox-ai install --plan"):
        assert word in out.stdout, word


def ask(tmp_path, answer, osv, source):
    """install.sh --full on a terminal (a pseudo terminal for standard input and error): what it asks, then ANSWER."""
    master, slave = pty.openpty()
    env = environment(tmp_path, SANDBOX_AI_OSV_DUMPS=osv, SANDBOX_AI_SOURCE=source)
    process = subprocess.Popen(["bash", str(ROOT / "install.sh"), "--user", "--from", str(ROOT), "--no-packages",
                                "--no-app-deps", "--no-app-terminal", "--full=data"], stdin=slave, stdout=subprocess.PIPE,
                               stderr=slave, env=env, close_fds=True)
    os.close(slave)
    seen, answered, deadline = b"", False, time.time() + 90
    while time.time() < deadline:
        ready, _, _ = select.select([master], [], [], 0.5)
        if ready:
            try:
                chunk = os.read(master, 65536)
            except OSError:
                break
            if not chunk:
                break
            seen += chunk
        if not answered and b"install all of this now? [y/N]" in seen:
            os.write(master, answer.encode() + b"\n")
            answered = True
        if process.poll() is not None and not ready:
            break
    process.wait(timeout=30)
    os.close(master)
    return process.returncode, seen.decode("utf-8", "replace"), answered


def test_on_a_terminal_it_asks_once_and_a_no_installs_nothing(tmp_path, osv_server):
    status, said, asked = ask(tmp_path, "n", osv_server, f"{osv_server}/o/r")
    assert status == 0 and asked, said[-600:]
    assert "--full: not started" in said and "sandbox-ai install --all" in said
    assert not copy_of(tmp_path).exists()


def test_on_a_terminal_a_yes_installs(room, osv_server):
    tmp_path = room
    status, said, asked = ask(tmp_path, "y", osv_server, f"{osv_server}/o/r")
    assert status == 0 and asked, said[-600:]
    assert (copy_of(tmp_path) / "osv-malicious.json").is_file()
    assert said.count("install all of this now?") == 1, "asked once"


def test_piped_into_bash_the_steps_never_read_the_rest_of_the_script(tmp_path, room, osv_server):
    """Review 0.2.80 (e): `curl ... | bash -s -- --full` runs the script from standard input, and the steps of
    `sandbox-ai install --all` inherited that pipe: one that reads its standard input (a question nobody can answer
    there) took the rest of the script, and the installation ended without its last steps. No terminal: the steps
    read nothing (as the plan and the package guard's copy already did)."""
    # (the shim in tmp_path: the room for the build may be a folder whose programs cannot be run, as /var/tmp here)
    shim, record = tmp_path / "shim", tmp_path / "read-by-the-step"
    shim.mkdir()
    (shim / "python3").write_text('#!/bin/bash\ncase " $* " in *" install --all "*) cat > "$RECORD" ;; esac\n'
                                  'exec /usr/bin/python3 "$@"\n')
    (shim / "python3").chmod(0o755)
    env = {**environment(room, SANDBOX_AI_OSV_DUMPS=osv_server, SANDBOX_AI_SOURCE=f"{osv_server}/o/r"),
           "PATH": f"{shim}:/usr/bin:/bin", "RECORD": str(record)}
    result = subprocess.run(["bash", "-s", "--", "--user", "--from", str(ROOT), "--no-packages", "--no-app-deps",
                             "--no-app-terminal", "--full=data"], input=(ROOT / "install.sh").read_text(),
                            capture_output=True, text=True, env=env, timeout=180)
    assert result.returncode == 0, result.stderr[-800:]
    assert record.is_file() and record.read_text() == "", "a step read what bash had not run yet: " + \
        record.read_text()[:200]
    assert (copy_of(room) / "osv-malicious.json").is_file()
