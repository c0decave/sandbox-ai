"""transfer_guard.py: what keeps a copy, move or import from leaving things behind or blocking the next one - the marker
of the process that owns a staging folder (a dead owner's folder is removed, its pause undone), the lock of one
transfer per session (an flock: never stale), SIGTERM as an exception so that the clean-up runs, the diagnosis of a
folder that cannot be used (which folder, why) and the measure of the room a transfer needs."""
import errno
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_transfer_guard_test", ROOT / "sandbox/transfer_guard.py")
g = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(g)


def dead_pid():
    """A pid that belonged to a process that has ended."""
    process = subprocess.Popen([sys.executable, "-c", "pass"])
    process.wait()
    return process.pid


# --- the owner of a staging folder ---------------------------------------------------------------------------------

def test_a_staging_folder_of_a_dead_process_is_removed_and_one_of_a_live_one_is_kept(tmp_path):
    mine, theirs, no_marker = tmp_path / ".import-live", tmp_path / ".transfer-dead", tmp_path / ".import-new"
    for folder in (mine, theirs, no_marker):
        folder.mkdir()
        (folder / "big.bin").write_bytes(b"x" * 100)
    g.claim(mine)
    g.claim(theirs, extra={"thaw": "work"})
    marker = json.loads((theirs / g.OWNER).read_text())
    marker["pid"] = dead_pid()
    (theirs / g.OWNER).write_text(json.dumps(marker))
    (tmp_path / "other").mkdir()
    reaped = []
    found = g.reap(tmp_path, on_reaped=lambda name, info: reaped.append((name, info.get("thaw"))))
    assert found == [".transfer-dead"] and reaped == [(".transfer-dead", "work")]
    assert mine.is_dir() and not theirs.exists() and (tmp_path / "other").is_dir()
    assert no_marker.is_dir(), "a folder without a marker is a start's just made one: left alone while it is young"
    os.utime(no_marker, (1, 1))
    assert g.reap(tmp_path) == [".import-new"] and not no_marker.exists(), "unless it is old (made before markers)"


def test_a_reused_pid_is_not_the_owner(tmp_path):
    folder = tmp_path / ".transfer-x"
    folder.mkdir()
    g.claim(folder)
    marker = json.loads((folder / g.OWNER).read_text())
    marker["start"] = "999999999"  # (the process with this pid began at another time: the pid was reused)
    (folder / g.OWNER).write_text(json.dumps(marker))
    assert g.reap(tmp_path) == [".transfer-x"]


# --- one transfer of a session at a time ---------------------------------------------------------------------------

def test_a_second_transfer_of_a_session_is_refused_while_the_first_runs_and_never_after_it_died(tmp_path):
    holder = subprocess.Popen([sys.executable, "-c", f"""
import importlib.util, sys, time
spec = importlib.util.spec_from_file_location('g', {str(ROOT / 'sandbox/transfer_guard.py')!r})
g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
with g.transfer_lock({str(tmp_path)!r}, 'move to ct1'):
    print('held', flush=True)
    time.sleep(60)
"""], stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "held"
        with pytest.raises(g.Busy, match=f"move to ct1 .*pid {holder.pid}") as refused:
            with g.transfer_lock(tmp_path, "copy to ct2"):
                pass
        assert "wait for it" in str(refused.value)
    finally:
        holder.kill()
        holder.wait()
    with g.transfer_lock(tmp_path, "copy to ct2"):  # (the lock of a dead process holds nothing)
        pass


# --- SIGTERM ends a transfer through its clean-up -------------------------------------------------------------------

def test_sigterm_and_sighup_raise_in_the_transfer_so_that_its_finally_blocks_run():
    cleaned, before = [], signal.getsignal(signal.SIGTERM)
    with pytest.raises(g.Interrupted, match="SIGTERM"):
        with g.terminable():
            try:
                os.kill(os.getpid(), signal.SIGTERM)
                for _ in range(100):
                    pass
            finally:
                cleaned.append("done")
    assert cleaned == ["done"] and signal.getsignal(signal.SIGTERM) == before
    with pytest.raises(g.Interrupted, match="SIGHUP"):
        with g.terminable():
            os.kill(os.getpid(), signal.SIGHUP)
            for _ in range(100):
                pass


def test_terminable_leaves_the_signals_alone_off_the_main_thread():
    seen = []
    thread = threading.Thread(target=lambda: seen.append(g.terminable().__enter__()))
    thread.start()
    thread.join()
    assert seen == [None]


# --- a folder that cannot be used: which one, and why ----------------------------------------------------------------

def test_a_folder_that_cannot_be_made_names_the_one_that_stops_it(tmp_path, monkeypatch):
    real = os.access
    blocked = tmp_path / "ext"
    blocked.mkdir()
    monkeypatch.setattr(g.os, "access", lambda path, mode, **kw: False if str(path) == str(blocked) and
                        mode & os.W_OK else real(path, mode, **kw))
    where = blocked / "projects" / "sandbox-ai"
    why = g.folder_problem(where, create=True)
    assert why == (f"{where} cannot be made here: {blocked}, the nearest folder that exists, is not writable by you "
                   "(permission denied)")
    assert g.folder_problem(tmp_path / "free" / "x", create=True) is None
    assert g.folder_problem(blocked, create=False) is None, "an existing folder is only read"
    monkeypatch.setattr(g.os, "access", lambda path, mode, **kw: False if str(path) == str(blocked) and
                        mode & os.X_OK else real(path, mode, **kw))
    assert g.folder_problem(blocked / "a", create=False) == (f"{blocked / 'a'} cannot be reached: {blocked} cannot "
                                                             "be entered (permission denied)")
    (tmp_path / "file").write_text("x")
    assert "is a file, not a folder" in g.folder_problem(tmp_path / "file" / "x", create=True)


def test_no_folder_of_the_path_is_touched_to_find_out(tmp_path):
    seen = []
    real = os.mkdir
    g.os.mkdir = lambda *a, **k: seen.append(a) or real(*a, **k)
    try:
        assert g.folder_problem(tmp_path / "a" / "b" / "c", create=True) is None
    finally:
        g.os.mkdir = real
    assert seen == [] and not (tmp_path / "a").exists()


# --- the room a transfer needs ---------------------------------------------------------------------------------------

def test_room_is_measured_on_each_disk_with_what_is_needed_and_free(tmp_path, monkeypatch):
    GiB = 1 << 30
    free = {}
    monkeypatch.setattr(g, "free_bytes", lambda path: free[str(path)])
    monkeypatch.setattr(g, "device", lambda path: 1 if str(path) in (str(tmp_path), str(tmp_path / "a")) else 2)
    free[str(tmp_path)] = 3 * GiB
    free[str(tmp_path / "other")] = 1 * GiB
    assert g.room([(tmp_path, 2 * GiB)], reserve=GiB // 2) == []
    problems = g.room([(tmp_path, 2 * GiB), (tmp_path / "a", GiB)], reserve=GiB // 2)
    assert len(problems) == 1 and "needs 3.0 GiB" in problems[0] and "3.0 GiB is free" in problems[0] \
        and "512.0 MiB" in problems[0] and str(tmp_path) in problems[0], problems
    problems = g.room([(tmp_path / "other", 2 * GiB)], reserve=0)
    assert len(problems) == 1 and "needs 2.0 GiB" in problems[0] and "1.0 GiB is free" in problems[0]


def test_a_full_disk_is_said_without_a_traceback_and_names_what_was_written(tmp_path):
    exc = OSError(errno.ENOSPC, "No space left on device", str(tmp_path / "x"))
    said = g.no_space(exc, tmp_path, written=123 << 20, doing="writing the archive")
    assert isinstance(said, g.NoSpace) and "no space left on the disk of" in str(said)
    assert "123.0 MiB" in str(said) and "writing the archive" in str(said)
    assert g.no_space(OSError(errno.EACCES, "denied"), tmp_path) is None


def test_a_marker_from_another_pid_namespace_is_not_judged_by_its_pid_until_it_is_a_day_old(tmp_path):
    folder = tmp_path / ".transfer-x"
    folder.mkdir()
    g.claim(folder)
    marker = json.loads((folder / g.OWNER).read_text())
    own = os.readlink("/proc/self/ns/pid")  # (another namespace than this one: on a CI runner 4026531836 is the host's own)
    marker["ns"] = "pid:[4026531836]" if own != "pid:[4026531836]" else "pid:[4026531999]"
    marker["pid"] = dead_pid()  # (a pid of another namespace says nothing: the process may well run there)
    (folder / g.OWNER).write_text(json.dumps(marker))
    assert g.reap(tmp_path) == [] and folder.is_dir()
    os.utime(folder, (1, 1))
    assert g.reap(tmp_path) == [".transfer-x"]


def test_a_second_signal_never_ends_the_clean_up_of_the_first():
    """Live 2026-12-25: a host's export whose connection ended got SIGHUP, then another signal while it cleaned up -
    its staging folder stayed (it could as well have been the thaw of the session it had paused)."""
    cleaned = []
    with pytest.raises(g.Interrupted):
        with g.terminable():
            try:
                os.kill(os.getpid(), signal.SIGHUP)
                for _ in range(1000):
                    pass
            finally:
                os.kill(os.getpid(), signal.SIGTERM)  # (sshd's own end of the session, while the clean-up runs)
                for _ in range(1000):
                    pass
                cleaned.append("thawed")
    assert cleaned == ["thawed"]
