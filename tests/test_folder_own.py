"""`sandbox-ai folder own --root DIR NAME...`: what a rootless Podman sandbox wrote as a subordinate UID becomes the user's
again (podman unshare chown), only below a folder a sandbox was given, never through a link - what the app's file manager
runs for a sandbox folder of another host (Take ownership…; remote parity P4)."""
import importlib.util
import json
import os
from pathlib import Path
import stat
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("folders_own_under_test", ROOT / "sandbox" / "folders.py")
F = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(F)


@pytest.fixture
def given(tmp_path, monkeypatch):
    """A folder a sandbox was given, with a podman whose `unshare` runs the command as it is."""
    work = tmp_path / "work"
    (work / "out" / "deep").mkdir(parents=True)
    (work / "out" / "deep" / "file").write_text("x")
    podman = tmp_path / "podman"
    podman.write_text('#!/bin/sh\n[ "$1" = unshare ] || exit 64\nshift\nexec "$@"\n')
    podman.chmod(0o755)
    monkeypatch.setattr(F.shutil, "which", lambda name: str(podman) if name == "podman" else None)
    monkeypatch.setattr(F.launcher(), "exposed_before", lambda: [work])
    monkeypatch.setattr(F, "SUBUID", str(tmp_path / "subuid"))
    (tmp_path / "subuid").write_text(f"{os.getuid()}:100000:65536\n")
    return work


def run(*words):
    said = []
    return F.main(list(words), out=said.append), said


def test_the_helper_is_the_apps():
    """One text in two places (the app runs it here, the command on a host): they never drift."""
    app = (ROOT / "projects/sandbox-ai-app/sandbox_ai_app/files.py").read_text()
    start = app.index("OWNERSHIP_HELPER = r'''") + len("OWNERSHIP_HELPER = r'''")
    assert app[start:app.index("'''", start)] == F.OWNERSHIP_HELPER


@pytest.mark.skipif(os.getuid() != 0, reason="makes a file of a subordinate UID (root in the test sandbox)")
def test_what_a_subordinate_uid_wrote_becomes_the_users(given):
    try:
        for path in (given / "out", given / "out" / "deep", given / "out" / "deep" / "file"):
            os.chown(path, 1234, 1234)
    except OSError:
        pytest.skip("this user namespace maps no other UID")
    (given.parent / "subuid").write_text(f"{os.getuid()}:1000:1000\n")
    status, said = run("own", "--root", str(given), "--json", "--", "out")
    answer = json.loads(said[0])
    assert status == 0 and answer == {"changed": 3, "skipped": [], "problems": []}
    assert {os.lstat(p).st_uid for p in (given / "out", given / "out" / "deep" / "file")} == {0}


def test_the_users_own_files_are_walked_and_said_in_words(given):
    status, said = run("own", "--root", str(given), "out")
    assert status == 0 and said[0].startswith("0 file(s) and folder(s) are yours again in ")


def test_only_below_a_folder_a_sandbox_was_given(given, tmp_path, capsys):
    other = tmp_path / "other"
    (other / "x").mkdir(parents=True)
    status, said = run("own", "--root", str(other), "--json", "x")
    answer = json.loads(said[0])
    assert status == 1 and answer["changed"] == 0 and "only below a sandbox's folder" in answer["problems"][0]
    assert run("own", "--root", str(given / "out"), "deep")[0] == 0   # (a folder below one is fine)
    assert run("own", "--root", "relative", "x")[0] == 1 and "absolute" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["../other", "/etc", "out/../../x", ""])
def test_a_name_that_leaves_the_folder_is_refused(given, name):
    status, said = run("own", "--root", str(given), "--json", "--", name)
    assert status == 1 and "below" in json.loads(said[0])["problems"][0]


def test_a_link_is_never_followed_and_a_strangers_file_is_left(given, tmp_path, monkeypatch):
    (given / "link").symlink_to(tmp_path)
    status, said = run("own", "--root", str(given), "--json", "link", "gone", "out")
    answer = json.loads(said[0])
    assert status == 1 and len(answer["problems"]) == 2
    assert "symbolic link" in answer["problems"][0] and "gone" in answer["problems"][1]
    real = os.lstat
    monkeypatch.setattr(F.os, "lstat", lambda path, *a, **k: os.stat_result((stat.S_IFDIR | 0o755, 1, 1, 1, 4242, 4242, 0, 0, 0, 0))
                        if str(path).endswith("/out") else real(path, *a, **k))
    status, said = run("own", "--root", str(given), "--json", "out")
    assert status == 1 and "UID 4242" in json.loads(said[0])["problems"][0]


def test_without_podman_it_says_so(given, monkeypatch):
    monkeypatch.setattr(F.shutil, "which", lambda name: None)
    status, said = run("own", "--root", str(given), "--json", "out")
    assert status == 1 and "Podman was not found" in json.loads(said[0])["problems"][0]


def test_the_command_is_reached_through_sandbox_ai(given):
    import subprocess
    done = subprocess.run([sys.executable, str(ROOT / "sandbox" / "main.py"), "folder", "own", "--help"], capture_output=True, text=True)
    assert done.returncode == 0 and "--root DIR" in done.stdout


def test_on_a_mac_nothing_is_run_through_podman_unshare(given, tmp_path, monkeypatch):
    """Live audit r3, R7: with podman machine `podman unshare` does not exist ("cannot use command ... with the remote
    podman client") - and nothing needs it: what a sandbox writes through the machine's share is the user's on the
    Mac. The walk is done here, on the host: all yours -> 0 changed, exit 0."""
    podman = tmp_path / "podman"
    podman.write_text('#!/bin/sh\necho \'Error: cannot use command "podman unshare" with the remote podman client\' >&2\n'
                      "exit 125\n")
    monkeypatch.setattr(sys, "platform", "darwin")
    status, said = run("own", "--root", str(given), "--json", "--", "out")
    assert (status, json.loads(said[0])) == (0, {"changed": 0, "skipped": [], "problems": []})
    status, said = run("own", "--root", str(given), "--", "out")
    assert status == 0 and "0 file(s) and folder(s) are yours again" in said[0]
    monkeypatch.setattr(F.shutil, "which", lambda name: None)  # (not even looked for)
    assert run("own", "--root", str(given), "--json", "--", "out")[0] == 0


@pytest.mark.skipif(os.getuid() != 0, reason="makes a file of another UID (root in the test sandbox)")
def test_on_a_mac_a_strangers_file_below_is_taken_or_said(given, monkeypatch):
    try:
        os.chown(given / "out" / "deep" / "file", 1234, 1234)
    except OSError:
        pytest.skip("this user namespace maps no other UID")
    (given / "out" / "link").symlink_to("/etc")
    monkeypatch.setattr(sys, "platform", "darwin")
    status, said = run("own", "--root", str(given), "--json", "--", "out")
    assert (status, json.loads(said[0])) == (0, {"changed": 1, "skipped": [], "problems": []})  # (root may: chowned)
    assert os.lstat(given / "out" / "deep" / "file").st_uid == os.getuid()
    os.chown(given / "out" / "deep" / "file", 1234, 1234)
    monkeypatch.setattr(F.os, "chown", lambda *a, **k: (_ for _ in ()).throw(PermissionError(1, "Operation not permitted")))
    status, said = run("own", "--root", str(given), "--json", "--", "out")
    answer = json.loads(said[0])
    assert status == 0 and answer["changed"] == 0 and answer["skipped"][0][0] == "out/deep/file"
    assert "UID 1234" in answer["skipped"][0][1]
