"""`sandbox-ai folder list|put|get --root DIR NAME`: a file into or out of a sandbox's folder over standard input and
output (0.2.87) - what the web interface runs on a session's host for its upload and download (remote parity, R11).
Only below a folder a sandbox was given, never through a link, regular files only."""
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("folders_files_under_test", ROOT / "sandbox" / "folders.py")
F = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(F)


@pytest.fixture
def given(tmp_path, monkeypatch):
    work = tmp_path / "work"
    (work / "out").mkdir(parents=True)
    (work / "out" / "report.txt").write_bytes(b"hello\n")
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "secret").write_text("no")
    os.symlink(tmp_path / "outside", work / "way-out")
    os.symlink(tmp_path / "outside" / "secret", work / "out" / "link")
    monkeypatch.setattr(F.launcher(), "exposed_before", lambda: [work])
    return work


def test_a_folder_is_listed_with_kinds_and_sizes_folders_first(given):
    found = F.listed(F.sandbox_root(given))
    assert found == {"path": "", "more": False, "entries": [{"name": "out", "kind": "dir", "size": None},
                                                             {"name": "way-out", "kind": "link", "size": None}]}
    found = F.listed(F.sandbox_root(given), "out/")
    assert [(e["name"], e["kind"], e["size"]) for e in found["entries"]] == [("link", "link", None),
                                                                              ("report.txt", "file", 6)]
    for bad in ("way-out", "../outside", "/etc", "out/report.txt", "nope"):
        with pytest.raises(ValueError):
            F.listed(F.sandbox_root(given), bad)


def test_a_file_is_kept_whole_and_never_over_one_that_is_there_or_through_a_link(given):
    root = F.sandbox_root(given)
    assert F.put(root, "out/new.bin", io.BytesIO(b"\x00\x01" * 700000)) == 1400000
    kept = given / "out" / "new.bin"
    assert kept.read_bytes() == b"\x00\x01" * 700000 and (kept.stat().st_mode & 0o777) == 0o600
    with pytest.raises(ValueError, match="there already"):
        F.put(root, "out/new.bin", io.BytesIO(b"x"))
    assert F.put(root, "out/new.bin", io.BytesIO(b"x"), replace=True) == 1 and kept.read_bytes() == b"x"
    for bad in ("way-out/planted", "out/link", "../x", "/tmp/x", "out", "", "out/none/x"):
        with pytest.raises(ValueError):
            F.put(root, bad, io.BytesIO(b"planted"), replace=True)
    assert (given.parent / "outside" / "secret").read_text() == "no" and os.listdir(given.parent / "outside") == ["secret"]
    assert sorted(os.listdir(given / "out")) == ["link", "new.bin", "report.txt"], "no part file is left"

    class Broken(io.BytesIO):
        def read(self, *args):
            raise OSError(5, "Input/output error")
    with pytest.raises(ValueError, match="nothing was kept"):
        F.put(root, "out/half", Broken())
    assert sorted(os.listdir(given / "out")) == ["link", "new.bin", "report.txt"]


def test_a_file_is_read_out_and_nothing_else(given):
    root, out = F.sandbox_root(given), io.BytesIO()
    assert F.get(root, "out/report.txt", out) == 6 and out.getvalue() == b"hello\n"
    for bad in ("out/link", "way-out/secret", "out", "../outside/secret", "out/none"):
        with pytest.raises(ValueError):
            F.get(root, bad, io.BytesIO())


def test_a_folder_no_sandbox_was_given_is_refused(given, capsys):
    assert F.main(["list", "--root", str(given.parent / "outside")], out=lambda line: None) == 1
    assert "no folder a sandbox was given" in capsys.readouterr().err


def test_the_commands_through_the_real_entry_point(given, tmp_path):
    """put < FILE, list --json, get > FILE as `sandbox-ai folder` runs them (its own process: real pipes)."""
    code = ("import importlib.util, sys\n"
            f"spec = importlib.util.spec_from_file_location('f', {str(ROOT / 'sandbox' / 'folders.py')!r})\n"
            "f = importlib.util.module_from_spec(spec); spec.loader.exec_module(f)\n"
            f"f.launcher().exposed_before = lambda: [{str(given)!r}]\n"
            "sys.exit(f.main(sys.argv[1:]))\n")
    run = lambda words, data=None: subprocess.run([sys.executable, "-c", code, *words], input=data,  # noqa: E731
                                                  capture_output=True, timeout=60)
    done = run(["put", "--root", str(given), "--json", "--", "out/up.bin"], b"payload")
    assert done.returncode == 0 and json.loads(done.stdout) == {"name": "out/up.bin", "bytes": 7}, done.stderr
    done = run(["put", "--root", str(given), "--", "out/up.bin"], b"again")
    assert done.returncode == 1 and b"there already" in done.stderr and done.stdout == b""
    listed = json.loads(run(["list", "--root", str(given), "--json", "out"]).stdout)
    assert {"name": "up.bin", "kind": "file", "size": 7} in listed["entries"]
    done = run(["get", "--root", str(given), "--", "out/up.bin"])
    assert done.returncode == 0 and done.stdout == b"payload"
    done = run(["get", "--root", str(given), "--", "out/link"])
    assert done.returncode == 1 and done.stdout == b"" and b"links are not followed" in done.stderr
