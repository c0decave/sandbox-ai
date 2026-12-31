"""The safety of a session's copy, move, duplicate and import (user reports 2026-12-09, todos2.txt): the check before a
copy is bounded and light (a small archive, never the HOME), the room is measured on both disks before anything is
sent and a full disk is said without a traceback, a destination that cannot be used is named exactly (not the folder
far above it), caches and downloads are not copied unless asked, a transfer ended from outside (the app's window
closed: SIGTERM) cleans up and the next one is never blocked by what it left, and every phase and count is said as
`--progress json` lines. The parts below the launcher's dry run with only the process boundaries stood in for; the
real entry point in test_session_state_live.py."""
import errno
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tarfile
import threading

import pytest

from test_session_state import Host, crafted, export, isolated, m, make_session, members, put, st  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]


def progress_lines(buffer):
    return [json.loads(line) for line in buffer.getvalue().splitlines() if line.startswith("{")]


# --- caches and downloads are not copied by default (item 5) ---------------------------------------------------------

def realistic_home(home):
    put(home, ".claude/projects/-work/conv.jsonl", '{"type": "user"}\n' * 100)
    put(home, ".claude/settings.json", "{}")
    put(home, ".cache/pip/wheels/big.whl", b"w" * 500_000)
    put(home, ".cache/uv/archive-v0/x.bin", b"u" * 300_000)
    put(home, ".npm/_cacache/content-v2/sha512/ab", b"n" * 200_000)
    put(home, ".cargo/registry/cache/crate.crate", b"c" * 100_000)
    put(home, ".local/share/uv/python/cpython/bin/python3", b"p" * 400_000)
    put(home, "project/__pycache__/m.cpython-311.pyc", b"x" * 1000)
    put(home, "project/m.py", "x = 1\n")


def test_caches_and_downloads_are_left_out_by_default_and_listed_with_their_size(tmp_path, st):
    home, _ = make_session(tmp_path)
    realistic_home(home)
    result, out = export(st, tmp_path)
    found = members(out)
    assert "work/home/.claude/projects/-work/conv.jsonl" in found and "work/home/project/m.py" in found
    assert not [name for name in found if "/.cache/" in name or "_cacache" in name or "__pycache__" in name
                or ".cargo/registry" in name], "no cache goes along"
    # (uv's own Pythons are a toolchain: they go along - a host may be offline - as gc keeps them unless asked)
    assert "work/home/.local/share/uv/python/cpython/bin/python3" in found
    regenerable = result["regenerable"]
    assert regenerable["bytes"] == 500_000 + 300_000 + 200_000 + 100_000 + 1000
    assert regenerable["folders"] == 5 and regenerable["files"] == 5
    left = {item["path"]: item for item in result["left_out"] if item.get("regenerable")}
    assert left[".cache/pip"]["bytes"] == 500_000 and "--include-caches" in left[".cache/pip"]["why"], left
    text = "\n".join(st.export_lines(result))
    assert "regenerable" in text and "--include-caches" in text
    taken, out2 = export(st, tmp_path, include_caches=True)
    assert "work/home/.cache/pip/wheels/big.whl" in members(out2) and taken["regenerable"]["bytes"] == 0
    assert out.stat().st_size < out2.stat().st_size


def test_the_estimate_counts_without_reading_and_says_what_the_caches_are(tmp_path, st):
    home, workspace = make_session(tmp_path)
    realistic_home(home)
    put(workspace, "a.txt", "12345")
    found = st.si().locate("work")
    with_caches = st.si().estimate(found, include_caches=True, workspace=str(workspace))
    without = st.si().estimate(found, workspace=str(workspace))
    assert with_caches["files"] - without["files"] == 5 and without["regenerable"]["bytes"] == 1_101_000
    assert with_caches["bytes"] - without["bytes"] == 1_101_000 and without["workspace_bytes"] == 5
    assert without["files"] == 4  # (uv's own Python goes along: a toolchain)


def test_a_duplicate_does_not_copy_the_caches_either(tmp_path, st):
    home, _ = make_session(tmp_path)
    realistic_home(home)
    made = st.duplicate(m, "work", "work-2")
    copied = Path(made["home"])
    assert (copied / ".claude/projects/-work/conv.jsonl").exists() and not list((copied / ".cache").rglob("*.whl"))
    full = st.duplicate(m, "work", "work-3", include_caches=True)
    assert (Path(full["home"]) / ".cache/pip/wheels/big.whl").exists()


# --- the room, measured before anything is sent (item 4) ---------------------------------------------------------------

def test_a_full_disk_while_the_archive_is_written_is_said_and_leaves_no_partial_file(tmp_path, st, monkeypatch):
    home, _ = make_session(tmp_path)
    put(home, ".claude/projects/-work/a.jsonl", "x" * 1000)
    put(home, ".claude/projects/-work/b.jsonl", "y" * 1000)
    real = tarfile.TarFile.addfile
    calls = []

    def failing(self, info, fileobj=None):
        calls.append(info.name)
        if info.name.endswith("b.jsonl"):
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(self, info, fileobj)
    monkeypatch.setattr(tarfile.TarFile, "addfile", failing)
    out = tmp_path / "out" / "w.tar.gz"
    out.parent.mkdir()
    with pytest.raises(st.module("transfer_guard").NoSpace, match="no space left on the disk of .*out.*while writing "
                                                                   "the archive"):
        st.export_state(m, "work", str(out))
    assert os.listdir(out.parent) == [], "no archive and no partial file is left"


def test_the_room_for_a_duplicate_is_measured_first(tmp_path, st, monkeypatch):
    home, _ = make_session(tmp_path)
    put(home, ".claude/projects/-work/a.jsonl", "x" * 100_000)
    guard = st.module("transfer_guard")
    monkeypatch.setattr(guard, "free_bytes", lambda path: 100)
    with pytest.raises(guard.NoSpace, match="needs .* and keeps 512.0 MiB free, 100 B is free") as refused:
        st.duplicate(m, "work", "work-2")
    assert str(m.root()) in str(refused.value)
    assert not [p for p in m.root().iterdir() if p.name.startswith((".transfer-", ".import-"))]
    assert [p.name for p in m.root().iterdir() if (p / "session.json").exists()] == ["work"]


def test_an_import_that_cannot_hold_what_is_coming_says_what_it_needs_and_has_before_reading_it(tmp_path, st,
                                                                                                monkeypatch):
    make_session(tmp_path)
    _, out = export(st, tmp_path)
    guard = st.module("transfer_guard")
    monkeypatch.setattr(guard, "free_bytes", lambda path: 2 << 30)
    with pytest.raises(guard.NoSpace, match=r"needs 7\.5 GiB and keeps 512\.0 MiB free, 2\.0 GiB is free"):
        st.import_archive(m, out, "there", yes=True, expect={"bytes": int(7.5 * (1 << 30)), "workspace_bytes": 0})
    assert not [p for p in m.root().iterdir() if p.name != "work" and not p.name.endswith(".lock")]
    ok = st.import_archive(m, out, "there", yes=True, expect={"bytes": 1 << 20, "workspace_bytes": 0})
    assert ok["imported"]


def test_a_full_disk_while_an_archive_is_read_is_said_and_leaves_nothing(tmp_path, st, monkeypatch):
    home, _ = make_session(tmp_path)
    put(home, ".claude/projects/-work/a.jsonl", "x" * 5000)
    _, out = export(st, tmp_path)
    real = os.write
    seen = []

    def failing(fd, data):
        seen.append(len(data))
        if len(data) == 5000:
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(fd, data)
    monkeypatch.setattr(os, "write", failing)
    with pytest.raises(st.module("transfer_guard").NoSpace, match="no space left on the disk of .* while reading the "
                                                                   "archive"):
        st.import_archive(m, out, "there", yes=True)
    monkeypatch.setattr(os, "write", real)
    assert not [p for p in m.root().iterdir() if p.name.startswith(".import-")]


# --- the destination that cannot be used is named exactly (item 5) ---------------------------------------------------------

def workspace_archive(tmp_path, st, target):
    _, workspace = make_session(tmp_path)
    put(workspace, "src/app.py", "x = 1\n")
    result, out = export(st, tmp_path, with_workspace=True)
    return workspace, out


def test_a_workspace_that_cannot_be_made_names_the_folder_that_stops_it_not_a_bare_errno(tmp_path, st, monkeypatch):
    workspace, out = workspace_archive(tmp_path, st, None)
    blocked = tmp_path / "mnt-ext"
    blocked.mkdir()
    real = os.access
    monkeypatch.setattr(os, "access", lambda path, mode, **kw: False if str(path) == str(blocked) and mode & os.W_OK
                        else real(path, mode, **kw))
    target = blocked / "projects" / "sandbox-ai"
    with pytest.raises(ValueError) as refused:
        st.import_archive(m, out, "there", [f"{workspace}={target}"], yes=True)
    said = str(refused.value)
    assert f"{target} cannot be made here: {blocked}, the nearest folder that exists, is not writable by you" in said
    assert "--map" in said and "Errno" not in said
    assert not [p for p in m.root().iterdir() if p.name.startswith(".import-")] and not target.exists()


def test_a_folder_that_fails_while_the_workspace_is_placed_is_named_with_its_path(tmp_path, st, monkeypatch):
    workspace, out = workspace_archive(tmp_path, st, None)
    target = tmp_path / "ext" / "projects" / "sandbox-ai"
    real = Path.mkdir

    def failing(self, *args, **kwargs):
        if str(self) == str(target.parent):
            raise PermissionError(errno.EACCES, "Permission denied", str(tmp_path / "ext"))
        return real(self, *args, **kwargs)
    monkeypatch.setattr(Path, "mkdir", failing)
    with pytest.raises(ValueError) as refused:
        st.import_archive(m, out, "there", [f"{workspace}={target}"], yes=True)
    said = str(refused.value)
    assert f"the workspace's files cannot be placed in {target}" in said and "Permission denied" in said
    assert str(tmp_path / "ext") in said and "--map" in said and "Errno" not in said
    monkeypatch.setattr(Path, "mkdir", real)
    assert not [p for p in m.root().iterdir() if p.name.startswith(".import-") or p.name not in ("work",)
                and not p.name.endswith(".lock")]


def test_a_start_folder_that_cannot_be_entered_is_said_before_the_launcher_is_asked(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    _, out = export(st, tmp_path)
    there = tmp_path / "there"
    there.mkdir()
    real = os.access
    monkeypatch.setattr(os, "access", lambda path, mode, **kw: False if str(path) == str(there) and mode & os.X_OK
                        else real(path, mode, **kw))
    workspace = tmp_path / "src" / "proj"
    with pytest.raises(ValueError, match=f"{there} cannot be reached: {there} cannot be entered") as refused:
        st.import_archive(m, out, "there", [f"{workspace}={there}"], yes=True)
    assert "--map" in str(refused.value)


def test_the_launcher_dry_run_that_fails_with_an_oserror_is_said_with_its_step(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    _, out = export(st, tmp_path)

    def broken(key, data):
        raise PermissionError(errno.EACCES, "Permission denied", "/mnt/ext")
    monkeypatch.setattr(m, "check_start", broken)
    with pytest.raises(ValueError, match="while asking the launcher whether it can start: Permission denied: '/mnt/ext'"):
        st.import_archive(m, out, "there", yes=True)


# --- what a process that was ended leaves behind never blocks the next (item 2) ----------------------------------------------

def test_an_import_removes_the_staging_folders_of_dead_processes_and_gives_back_their_pause(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    _, out = export(st, tmp_path)
    guard = st.module("transfer_guard")
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    stale = m.root() / ".transfer-deadbeef"
    stale.mkdir()
    put(stale, "state.tar.gz", b"x" * 1000)
    (stale / guard.OWNER).write_text(json.dumps({"pid": dead.pid, "start": "1", "thaw": "work"}))
    young = m.root() / ".import-alive"
    young.mkdir()
    guard.claim(young)
    thawed = []
    monkeypatch.setattr(st, "thaw", lambda s, key: thawed.append(key))
    st.import_archive(m, out, "there", yes=True)
    assert not stale.exists() and young.is_dir() and thawed == ["work"]


def test_a_move_that_was_ended_leaves_no_archive_and_no_pause_for_the_next_try(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    states, calls = ["running"], []
    monkeypatch.setattr(m, "status", lambda key, data: states[-1])
    monkeypatch.setattr(m, "pause", lambda key: calls.append("pause") or states.append("paused"))
    monkeypatch.setattr(m, "resume", lambda key: calls.append("thaw") or states.append("running"))
    monkeypatch.setattr(m, "stop", lambda key: calls.append("stop"))
    guard = st.module("transfer_guard")

    class Cancelled(StreamHost):
        def run_stream(self, host, args, writer, timeout=7200, idle=600, on_event=None):
            self.calls.append(list(args))
            if "--check" in args:
                return super().run_stream(host, args, writer, timeout, idle, on_event)
            writer(io.BytesIO())
            raise guard.Interrupted("ended by SIGTERM")
    host = Cancelled()
    with pytest.raises(guard.Interrupted):
        st.transfer(m, "work", "ct1", move=True, run=host.run, run_stream=host.run_stream, out=print)
    assert calls == ["pause", "thaw"], "the pause is undone when it is ended"
    assert not [p for p in m.root().iterdir() if p.name.startswith((".transfer-", ".import-"))]
    # ... and the next try is not refused by anything it left.
    states[:] = ["running"]
    calls.clear()
    assert st.transfer(m, "work", "ct1", move=True, run=host.run, run_stream=StreamHost().run_stream, out=print) == 0
    assert calls == ["pause", "stop"]


def test_a_second_transfer_of_the_same_session_is_refused_while_one_runs_and_not_after(tmp_path, st):
    make_session(tmp_path)
    guard = st.module("transfer_guard")
    lines = []
    with guard.transfer_lock(m.session_dir("work"), "move to ct1"):
        # (the lock is a process's: the same process takes it again only through another descriptor - flock)
        host = StreamHost()
        with pytest.raises(guard.Busy, match="a move to ct1 of this session is running already"):
            st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append)
        assert host.calls == [], "nothing was asked of the host"
    host = StreamHost()
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 0


# --- the transfer: light check first, then the state streamed (items 1, 3, 4) ----------------------------------------------

HELP = "usage: sandbox-ai session import [--progress {none,text,json}] [--expect-bytes N] [--expect-workspace-bytes N]"


class StreamHost(Host):
    """Host with the streamed archive: what `session import -` there gets as its standard input."""

    def __init__(self, **kwargs):
        kwargs.setdefault("probe", (0, HELP, ""))
        super().__init__(**kwargs)
        self.events, self.sizes = [], []

    def run_stream(self, host, args, writer, timeout=7200, idle=600, on_event=None):
        self.calls.append(list(args))
        buffer = io.BytesIO()
        writer(buffer)
        self.sizes.append(len(buffer.getvalue()))
        with tarfile.open(fileobj=io.BytesIO(buffer.getvalue())) as tar:
            self.archives.append({member.name: (tar.extractfile(member).read() if member.isfile() else None)
                                  for member in tar})
        for event in self.events:
            on_event and on_event(event)
        return self.imported


def full_import(host):
    return [a for a in host.calls if a[:3] == ["session", "import", "-"] and "--check" not in a]


def test_a_check_sends_a_small_archive_of_its_configuration_never_the_home(tmp_path, st):
    home, _ = make_session(tmp_path)
    put(home, ".claude/projects/-work/conv.jsonl", "x" * 2_000_000)
    host, lines = StreamHost(), []
    assert st.transfer(m, "work", "ct1", check=True, run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    [check] = [c for c in host.calls if c[:3] == ["session", "import", "-"]]
    assert "--check" in check and "--expect-bytes" in check
    assert host.sizes[0] < 20_000 and not any("/home/.claude" in name for name in host.archives[0]), host.sizes
    assert "work/manifest.json" in host.archives[0] and len(host.calls) == 2, "the probe and the check: nothing else"
    assert "nothing kept there" in lines[-1]


def test_a_copy_checks_there_first_then_streams_the_state_and_keeps_no_archive_here(tmp_path, st):
    home, _ = make_session(tmp_path)
    put(home, ".claude/projects/-work/conv.jsonl", "conversation")
    put(home, ".cache/pip/x.whl", b"w" * 1000)
    host, lines = StreamHost(), []
    seen = []
    real_listdir = os.listdir
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    probe, check, imported, resumed = host.calls
    assert probe == ["session", "import", "--help"] and "--check" in check
    assert "--check" not in imported and "--json" in imported and "--progress" in imported
    assert imported[imported.index("--progress") + 1] == "json" and "--expect-bytes" in imported
    assert resumed == ["session", "resume", "work"]
    assert host.archives[1]["work/home/.claude/projects/-work/conv.jsonl"] == b"conversation"
    assert not any(".cache/pip" in name for name in host.archives[1])  # (an empty .cache may go: its caches do not)
    assert not [p for p in m.root().iterdir() if p.name.startswith(".transfer-")], "no temporary archive was made"


def test_a_check_that_fails_there_stops_before_the_session_is_paused_or_anything_is_sent(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    calls = []
    monkeypatch.setattr(m, "status", lambda key, data: "running")
    monkeypatch.setattr(m, "pause", lambda key: calls.append("pause"))
    host, lines = StreamHost(imported=(1, "", "sandbox-ai session: /mnt/ext/x cannot be made here: /mnt/ext, the "
                                              "nearest folder that exists, is not writable by you\n")), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 1
    assert calls == [] and len(host.sizes) == 1, "only the light check was sent"
    text = " ".join(lines)
    assert "cannot be imported on ct1" in text and "/mnt/ext/x cannot be made here" in text


def test_the_room_there_is_asked_with_the_size_of_what_will_be_sent(tmp_path, st):
    home, workspace = make_session(tmp_path)
    put(home, ".claude/projects/-work/a.jsonl", "x" * 10_000)
    put(home, ".cache/pip/big", b"c" * 90_000)
    put(workspace, "w.txt", "w" * 500)
    host = StreamHost()
    assert st.transfer(m, "work", "ct1", with_workspace=True, run=host.run, run_stream=host.run_stream,
                       out=print) == 0
    check = [c for c in host.calls if "--check" in c][0]
    assert int(check[check.index("--expect-bytes") + 1]) >= 10_500
    assert int(check[check.index("--expect-bytes") + 1]) < 90_000, "the caches are not counted: they do not go"
    assert check[check.index("--expect-workspace-bytes") + 1] == "500"
    full = full_import(host)[0]
    assert full[full.index("--expect-bytes") + 1] == check[check.index("--expect-bytes") + 1]


def test_an_older_host_is_called_without_what_it_does_not_know(tmp_path, st):
    make_session(tmp_path)
    host = StreamHost(probe=(0, "usage: sandbox-ai session import", ""))
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=print) == 0
    for call in host.calls:
        assert "--progress" not in call and "--expect-bytes" not in call, call


def test_the_phases_and_the_counts_are_said_as_json_lines(tmp_path, st):
    home, _ = make_session(tmp_path)
    put(home, ".claude/projects/-work/conv.jsonl", "c" * 50_000)
    host, buffer = StreamHost(), io.StringIO()
    host.events = [{"event": "phase", "phase": "importing", "text": "checked and kept there"}]
    progress = st.module("transfer_progress").Progress("json", buffer)
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=print, progress=progress) == 0
    events = progress_lines(buffer)
    phases = [e["phase"] for e in events if e["event"] == "phase"]
    assert phases == ["checking", "transferring", "importing", "starting", "cleaning"], phases
    assert events[-1] == {"event": "done", "phase": "done", "ok": True}
    sent = [e for e in events if e["event"] == "progress" and e["phase"] == "transferring"]
    assert all(e["bytes_total"] >= 50_000 for e in sent), events
    first = events[0]
    assert first["step"] == 1 and first["steps"] == 5


def test_a_failed_transfer_ends_the_progress_with_ok_false(tmp_path, st):
    make_session(tmp_path)
    host, buffer = StreamHost(imported=(1, "", "no\n")), io.StringIO()
    progress = st.module("transfer_progress").Progress("json", buffer)
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=print, progress=progress) == 1
    assert progress_lines(buffer)[-1] == {"event": "done", "phase": "done", "ok": False}


def test_via_file_builds_the_archive_here_after_measuring_the_room(tmp_path, st, monkeypatch):
    home, _ = make_session(tmp_path)
    put(home, ".claude/projects/-work/conv.jsonl", "c" * 100_000)
    guard = st.module("transfer_guard")
    seen = []
    host = StreamHost()
    host.run_file = lambda hostname, args, source, timeout=3600: (seen.append((list(args), Path(source).stat().st_size)),
                                                                  host.imported)[1]
    monkeypatch.setattr(guard, "free_bytes", lambda path: 50_000)
    lines = []
    with pytest.raises(guard.NoSpace, match="needs .* is free"):
        st.transfer(m, "work", "ct1", via_file=True, run=host.run, run_stream=host.run_stream,
                    run_file=host.run_file, out=lines.append)
    assert seen == [] and not [p for p in m.root().iterdir() if p.name.startswith(".transfer-")]
    monkeypatch.setattr(guard, "free_bytes", lambda path: 10 << 30)
    assert st.transfer(m, "work", "ct1", via_file=True, run=host.run, run_stream=host.run_stream,
                       run_file=host.run_file, out=lines.append) == 0
    assert len(seen) == 1 and seen[0][1] > 0 and not [p for p in m.root().iterdir() if p.name.startswith(".transfer-")]


def test_a_disk_that_fills_while_streaming_ends_in_a_message_not_a_traceback(tmp_path, st):
    make_session(tmp_path)
    host, lines = StreamHost(imported=(1, "", "sandbox-ai session: no space left on the disk of /home/u/.local/state "
                                              "(1.0 GiB free) while reading the archive: nothing was kept\n")), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 1
    assert any("no space left on the disk of /home/u" in line for line in lines)
    assert not [line for line in lines if "Traceback" in line]


# --- progress of the other commands ------------------------------------------------------------------------------------------

def test_an_import_says_unpacking_and_importing_with_its_counts(tmp_path, st):
    home, _ = make_session(tmp_path)
    put(home, ".claude/projects/-work/conv.jsonl", "c" * 30_000)
    _, out = export(st, tmp_path)
    buffer = io.StringIO()
    progress = st.module("transfer_progress").Progress("json", buffer)
    st.import_archive(m, out, "there", yes=True, progress=progress, expect={"bytes": 40_000, "workspace_bytes": 0})
    events = progress_lines(buffer)
    assert [e["phase"] for e in events if e["event"] == "phase"] == ["unpacking", "importing"]
    unpacked = [e for e in events if e["event"] == "progress" and e["phase"] == "unpacking"]
    assert unpacked and unpacked[-1]["bytes_done"] >= 30_000 and unpacked[-1]["bytes_total"] == 40_000


def test_an_export_says_packing_with_the_bytes_of_the_state(tmp_path, st):
    home, _ = make_session(tmp_path)
    put(home, ".claude/projects/-work/conv.jsonl", "c" * 30_000)
    buffer = io.StringIO()
    progress = st.module("transfer_progress").Progress("json", buffer)
    st.export_state(m, "work", str(tmp_path / "o.tar.gz"), progress=progress)
    events = progress_lines(buffer)
    assert events[0]["event"] == "phase" and events[0]["phase"] == "packing" and events[0]["bytes_total"] >= 30_000
    assert events[-1]["bytes_done"] >= 30_000


def test_the_progress_lines_are_read_back_and_other_lines_are_not(st):
    tp = st.module("transfer_progress")
    buffer = io.StringIO()
    progress = tp.Progress("json", buffer, clock=iter(range(0, 1000, 10)).__next__)
    progress.phase("packing", "writing the state", bytes_total=100, files_total=4)
    progress.advance(50, 2)
    progress.finish()
    parsed = [tp.parse(line) for line in buffer.getvalue().splitlines()]
    assert [p["event"] for p in parsed] == ["phase", "progress", "done"] and parsed[1]["bytes_done"] == 50
    assert tp.parse("sandbox-ai session copy: it works") is None and tp.parse('{"x": 1}') is None
    assert tp.parse('{"event": "progress"') is None
    quiet = io.StringIO()
    tp.Progress("none", quiet).phase("packing")
    assert quiet.getvalue() == ""
    text = io.StringIO()
    tp.Progress("text", text, steps=["checking", "packing"]).phase("packing", "writing the state", bytes_total=10)
    assert text.getvalue() == "[2/2] writing the state\n"
    with pytest.raises(ValueError, match="one of none, text, json"):
        tp.Progress("xml")


def test_what_is_copied_is_said_by_its_largest_folders(tmp_path, st):
    """"What is copied?" (7.5 GiB, 130 000 files): the transfer names the folders of the HOME that hold most of it."""
    home, _ = make_session(tmp_path)
    put(home, ".rustup/toolchains/stable/lib/libstd.rlib", b"r" * 3_000_000)
    put(home, ".claude/projects/-work/conv.jsonl", b"c" * 2_000_000)
    put(home, "tiny/a.txt", "a")
    found = st.si().locate("work")
    assert st.si().estimate(found)["largest"] == [[".rustup", 3_000_000], [".claude", 2_000_000]]
    host, lines = StreamHost(), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    assert any("most of it: ~/.rustup 2.9 MiB, ~/.claude 1.9 MiB" in line for line in lines), lines


def test_a_home_that_gc_packed_is_unpacked_before_it_is_copied_not_silently_left_out(tmp_path, st):
    """`gc --pack` replaces a stopped session's HOME by an archive: an export found no HOME and copied only the
    configuration - the conversation never arrived - without saying why."""
    home, _ = make_session(tmp_path)
    put(home, ".claude/projects/-work/conv.jsonl", "the conversation")
    m.homepack().pack(m.session_dir("work"))
    assert not home.exists()
    host, lines = StreamHost(), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    assert host.archives[1]["work/home/.claude/projects/-work/conv.jsonl"] == b"the conversation"
    assert any("its HOME was packed (gc --pack): unpacked first" in line for line in lines), lines
    assert (home / ".claude/projects/-work/conv.jsonl").exists(), "(it stays unpacked until the next gc --pack)"
    result, out = export(st, tmp_path, name="work")
    assert "work/home/.claude/projects/-work/conv.jsonl" in members(out)


def test_an_export_of_a_home_that_gc_packed_carries_its_conversation(tmp_path, st):
    """0.2.73 (7309f6a69), the export itself: "A HOME that `gc --pack` packed is unpacked first (an export used to carry
    no conversation for it)". The test above unpacks through the transfer; here `session export` alone is asked."""
    home, _ = make_session(tmp_path)
    put(home, ".claude/projects/-work/conv.jsonl", "the conversation")
    m.homepack().pack(m.session_dir("work"))
    assert not home.exists()
    result, out = export(st, tmp_path, name="work")
    assert members(out)["work/home/.claude/projects/-work/conv.jsonl"] == b"the conversation"


def test_ended_while_it_starts_there_says_that_it_was_imported_and_how_to_go_on(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    guard = st.module("transfer_guard")
    lines = []

    class Ended(StreamHost):
        def run(self, host, args, timeout=120):
            if args[:2] == ["session", "resume"]:
                raise guard.Interrupted("ended by SIGTERM")
            return super().run(host, args, timeout)
    host = Ended()
    with pytest.raises(guard.Interrupted):
        st.transfer(m, "work", "ct1", move=True, run=host.run, run_stream=host.run_stream, out=lines.append)
    # (how to go on: the one command that starts it there and finishes the move - R2 C6)
    assert any("was imported on ct1 as work; its start there was ended" in line and "session move work ct1 --finish"
               in line and "stays here as it was" in line for line in lines), lines


# --- a folder of two spellings (a link in its path): the map holds for both (user 2026-12-13) -----------------------

def test_a_map_of_one_spelling_of_a_folder_holds_for_the_spelling_the_session_recorded(tmp_path, st):
    """User 2026-12-13: a session move made the session's old folder on the other host although another place was
    given in the window ("cannot be made here ... --map"). HOME was a link to another disk (/home/NAME -> /disk/NAME):
    the window listed the folder as the session's options spell it, the session recorded its workspace resolved, and
    the host compared the --map with that one only. The copy sends the map for every spelling of the same folder."""
    real = tmp_path / "mnt" / "ext" / "home" / "user"
    (real / "c0de" / "proj").mkdir(parents=True)
    link = tmp_path / "home" / "user"
    link.parent.mkdir(parents=True)
    link.symlink_to(real)
    data = {"workspace": str(real / "c0de" / "proj"), "cwd": str(real / "c0de" / "proj" / "sub"),
            "options": ["--workspace", str(link / "c0de" / "proj")]}
    sent = st.spelled_maps([f"{link}/c0de/proj=/srv/proj"], data)
    assert f"{link}/c0de/proj=/srv/proj" in sent
    assert f"{real}/c0de/proj=/srv/proj" in sent, sent  # (the resolved spelling, which the session recorded)
    # the other way round: mapped by its resolved name, the options' spelling follows
    sent = st.spelled_maps([f"{real}/c0de=/srv/code"], data)
    assert f"{link}/c0de=/srv/code" in sent or f"{link}/c0de/proj=/srv/code/proj" in sent, sent
    # nothing to add for a folder without a link, and a wrong value is left for the check to refuse
    plain = tmp_path / "plain"
    plain.mkdir()
    assert st.spelled_maps([f"{plain}=/srv/p"], {"workspace": str(plain)}) == [f"{plain}=/srv/p"]
    assert st.spelled_maps(["nonsense"], data) == ["nonsense"]


# --- the state path sends what the config-only path sends (class review round 2, R2A-1 and R2A-3) ----------------

RECEIVED = "/home/other/.config/sandbox-ai/received-rules/ab12.json"


class RulesHost(StreamHost):
    """StreamHost that keeps a ruleset sent to it (`rules receive --json`, the ruleset on standard input) and lists
    the secrets it keeps (`secrets list`)."""

    def __init__(self, kept="NAME STORE\n", **kwargs):
        super().__init__(**kwargs)
        self.received, self.kept = [], kept

    def run(self, host, args, timeout=120, input=None):
        if args[:2] == ["rules", "receive"]:
            self.calls.append(list(args))
            self.received.append(json.loads(input))
            return 0, json.dumps({"path": RECEIVED}), ""
        if args[:2] == ["secrets", "list"]:
            self.calls.append(list(args))
            return 0, self.kept, ""
        return super().run(host, args, timeout)


RULES = {"version": 1, "http": [{"id": "x", "host": "pastebin.com", "methods": ["*"], "path": "/**",
                                 "decision": "deny"}]}


def start_options(archive):
    return json.loads(archive["work/manifest.json"])["parts"]["start"]["options"]


def test_a_copy_with_its_state_sends_its_rules_file_not_this_machines_path(tmp_path, st):
    """Class review round 2 (R2A-1): a Board start runs with --no-config --rules FILE (the app's copy of the project's
    ruleset). The config-only copy sent that ruleset along (R1-1); the copy with its state - the default - still wrote
    this machine's path into the archive's start plan, which the host cannot read (or reads another file of that
    path). The ruleset goes along now on this path too, once, and the archive names its path there."""
    local = tmp_path / "app-rules" / "ab12.json"
    local.parent.mkdir()
    local.write_text(json.dumps(RULES))
    make_session(tmp_path, options=("--rules", str(local), "--no-config"))
    host, lines = RulesHost(), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 0, lines
    assert host.received == [RULES], "sent once, before the check"
    for archive in host.archives:
        options = start_options(archive)
        assert str(local) not in options and options[options.index("--rules") + 1] == RECEIVED, options
    assert [c for c in host.calls if c[:2] == ["session", "resume"]]
    # A ruleset file that is gone here: said, nothing sent or checked there.
    local.unlink()
    host, lines = RulesHost(), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 1
    assert not [c for c in host.calls if c[:3] == ["session", "import", "-"]], host.calls
    assert any(str(local) in line and "ruleset" in line for line in lines), lines


def test_a_copy_with_its_state_takes_the_projects_own_ruleset_along(tmp_path, st, monkeypatch):
    """Class review round 2 (R2A-1): a session whose trusted project file has its own "rules" was refused on the
    state path ("holds only on this machine") although the config-only path sends it (`rules receive`). Both send
    it now; an export (no host) carries it in its start plan (archive version 4: user 2026-12-28 - transfer_mcp.py),
    and its import keeps it."""
    make_session(tmp_path)
    monkeypatch.setattr(m.launcher(), "load_project_config",
                        lambda a: ("/srv/w/.sandbox-ai.json", {"version": 1, "agent": "claude", "rules": RULES}))
    host, lines = RulesHost(), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 0, lines
    assert not any("holds only on this machine" in line for line in lines), lines
    assert host.received == [RULES]
    options = start_options(host.archives[-1])
    assert options[options.index("--rules") + 1] == RECEIVED, options
    result, out = export(st, tmp_path)
    assert not any("holds only on this machine" in line for line in st.export_lines(result))
    import tarfile
    with tarfile.open(out) as tar:
        manifest = json.loads(tar.extractfile(next(n for n in tar.getnames() if n.endswith("/manifest.json"))).read())
    assert manifest["version"] == 4 and manifest["parts"]["start"]["along"]["rules"] == RULES


def test_a_check_with_its_state_sends_the_ruleset_its_dry_run_needs_and_says_so(tmp_path, st):
    """R2A-1: the check (--check) runs the launcher's dry run there, which reads --rules: the ruleset is sent for it
    (kept there by its digest, nothing of the session), and the last line says so."""
    local = tmp_path / "ab12.json"
    local.write_text(json.dumps(RULES))
    make_session(tmp_path, options=("--rules", str(local)))
    host, lines = RulesHost(), []
    assert st.transfer(m, "work", "ct1", check=True, run=host.run, run_stream=host.run_stream,
                       out=lines.append) == 0, lines
    assert host.received == [RULES] and start_options(host.archives[0])[-1] == RECEIVED
    assert "nothing kept there but its ruleset" in lines[-1], lines


def test_a_copy_with_its_state_to_a_host_that_lacks_a_secret_says_which_and_sends_nothing(tmp_path, st,
                                                                                          monkeypatch):
    """Class review round 2 (R2A-3): the config-only copy names the secrets the host keeps none of (R1-2); the copy
    with its state - the default - went on to the import, whose dry run there refused with the launcher's "no secret"
    and no hint. Now the same lines, before the check: status 1, nothing sent, nothing paused."""
    make_session(tmp_path, options=("--secret-env", "GH_TOKEN=gh_token_x"))
    paused = []
    monkeypatch.setattr(m, "pause", lambda key: paused.append(key))
    for move in (False, True):
        host, lines = RulesHost(kept="NAME STORE\nother_secret file\n"), []
        assert st.transfer(m, "work", "ct1", move=move, run=host.run, run_stream=host.run_stream,
                           out=lines.append) == 1, lines
        assert ["secrets", "list"] in host.calls and paused == []
        assert not [c for c in host.calls if c[:3] == ["session", "import", "-"]], host.calls
        said = "\n".join(lines)
        assert "gh_token_x" in said and ("secrets send gh_token_x ct1" in said or "secrets set gh_token_x" in said)
        assert "nothing was started on ct1" in said, said


def test_the_ruleset_a_copy_sent_is_not_asked_about_at_the_import(tmp_path, st, monkeypatch):
    """R2A-1, seen live on macOS: the copy's check said "received-rules/HASH.json: a folder or file it mounts ...
    (--map ... to choose another)" - the ruleset the copy itself had just kept there by `rules receive`. A path in
    this host's received-rules folder is its own ruleset, not one of the archive's folders: not asked about."""
    received = tmp_path / "config" / "sandbox-ai" / "received-rules" / ("e" * 64 + ".json")
    received.parent.mkdir(parents=True)
    received.write_text(json.dumps(RULES))
    other = tmp_path / "elsewhere.json"
    asked = st.asked_options(m, ["--workspace", "/srv/w", "--rules", str(received), "--rules", str(other)], [],
                             workspace="/srv/w")
    assert not any(str(received) in line for line in asked), asked
    assert any(str(other) in line for line in asked), "a file the archive names elsewhere is still asked about"
    mounted = st.asked_options(m, ["--workspace", "/srv/w", f"--mount={received}:/x"], [], workspace="/srv/w")
    assert any(str(received) in line for line in mounted), "only as --rules: a mount of it is asked about"


# --- HOST:NAME: a session of another host, relayed by this machine (remote parity P29) -------------------------------------

def _relay_rig(tmp_path, st, monkeypatch, import_status=0, export_status=0):
    """Two "hosts" as local commands: far's `session export NAME -` is the real one (run in this test's state), the
    target's `session import -` a stand-in that keeps what it read; hosts.run's calls are recorded."""
    import subprocess
    got, ran = tmp_path / "received.tar.gz", []
    receiver = tmp_path / "receiver.py"
    receiver.write_text("import sys, json\ndata = sys.stdin.buffer.read()\n"
                        f"open({str(got)!r}, 'wb').write(data)\n"
                        f"open({str(tmp_path / 'import-words')!r}, 'w').write(json.dumps(sys.argv[1:]))\n"
                        + ("print(json.dumps({'imported': True, 'asked': [], 'warnings': ['a note of the host']}))\n"
                           if import_status == 0 else "print('evil/x is a link', file=sys.stderr)\n")
                        + f"sys.exit({import_status})\n")
    hosts = m.hosts()
    monkeypatch.setattr(hosts, "load", lambda path=None: {"far": {"ssh": "u@far"}, "near": {"ssh": "u@near"}})

    def argv(host, words):
        if words[:2] == ["session", "export"]:
            assert host == "far"
            if export_status:
                return [sys.executable, "-c", f"import sys; print('no session', file=sys.stderr); sys.exit({export_status})"]
            return [sys.executable, str(ROOT / "sandbox" / "main.py"), *words]
        return [sys.executable, str(receiver), host, *words]

    def run(host, words, timeout=120, **kw):
        if list(words)[:2] in (["session", "plan"], ["session", "status"]):
            # (asked first: which folders the source names, whether the target has a session of that name - these
            # say nothing, as an older sandbox-ai; what a relay does with the answers:
            # test_session_transfer_folders.py, test_session_transfer_name.py)
            asked.append((host, list(words)))
            return 0, "", ""
        if list(words) == ["session", "export", "--help"]:
            # (review 2, X11: asked of the source before every relay - this version's export: --hold, --json)
            asked.append((host, list(words)))
            return 0, "Usage:  sandbox-ai session export [OPTIONS] NAME OUT\n  --hold  --json\n", ""
        ran.append((host, list(words)))
        return 0, "", ""
    asked = []
    return argv, run, ran, got


def test_a_session_of_another_host_is_relayed_to_this_machine_or_a_third_host(tmp_path, st, monkeypatch):
    home, workspace = make_session(tmp_path)
    put(home, ".claude/projects/-work/conv.jsonl", '{"type": "user"}\n')
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    said = []
    assert st.relay(m, "far", "work", "local", argv=argv, run=run, out=said.append) == 0
    names = members(got)
    assert any(name.endswith("home/.claude/projects/-work/conv.jsonl") for name in names), "far's real export arrived"
    words = json.loads((tmp_path / "import-words").read_text())
    assert words == ["local", "session", "import", "-", "--as", "work", "--json", "--yes"]
    assert ran == [("local", ["session", "resume", "work"])], "started here; a copy leaves far as it was"
    assert "work of far runs on this machine as work" in said[-1] and any("a note of the host" in line for line in said)
    # a move to a third host under another name: started there, then stopped on the source
    ran.clear()
    assert st.relay(m, "far", "work", "near", "moved", ["/a=/b"], move=True, replace=True, with_workspace=True, argv=argv,
                    run=run, out=said.append) == 0
    words = json.loads((tmp_path / "import-words").read_text())
    assert words == ["near", "session", "import", "-", "--as", "moved", "--json", "--yes", "--map=/a=/b", "--replace"]
    # (a move asks the source first whether its export holds the session paused until it is stopped: --hold)
    assert ran == [("near", ["session", "resume", "moved"]),
                   ("far", ["session", "stop", "work"])]
    assert "work stopped on far; its HOME stays until" in said[-1]
    # --check: nothing started, nothing stopped
    ran.clear()
    assert st.relay(m, "far", "work", "near", check=True, argv=argv, run=run, out=said.append) == 0
    assert ran == [] and "--check" in json.loads((tmp_path / "import-words").read_text()) and "checked, nothing kept" in said[-1]


def test_a_relay_that_fails_at_either_end_says_where_and_starts_nothing(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    said = []
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch, import_status=1)
    assert st.relay(m, "far", "work", "near", move=True, argv=argv, run=run, out=said.append) == 1
    assert "cannot be imported on near" in said[0] and "evil/x is a link" in said[1]
    assert ran == [], "no start (its help was asked of far: read only)"
    said.clear()
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch, export_status=1)
    assert st.relay(m, "far", "work", "local", argv=argv, run=run, out=said.append) == 1
    assert "could not be exported on far" in said[0] and "no session" in said[1] and ran == []
    for source, target, why in (("far", "far", "where the session is"), ("nowhere", "near", "no host nowhere"),
                                ("local", "near", "no host local"), ("far", "elsewhere", "no host elsewhere")):
        with pytest.raises(ValueError, match=why):
            st.relay(m, source, "work", target, argv=argv, run=run, out=said.append)
    with pytest.raises(ValueError, match="confirm it with --yes"):
        st.relay(m, "far", "work", "near", include_secrets=True, argv=argv, run=run, out=said.append)


def test_the_command_line_takes_host_name_and_refuses_what_a_relay_cannot_do(tmp_path, st, monkeypatch):
    seen = []
    monkeypatch.setattr(st, "relay", lambda s, source, name, target, *a, **k: seen.append((source, name, target, a, k)) or 0)
    assert m.cli(["copy", "far:work", "local", "--as", "mine", "--check"]) == 0
    assert seen[0][:3] == ("far", "work", "local") and seen[0][3][0] == "mine" and seen[0][4]["check"] is True
    with pytest.raises(ValueError, match="not with --config-only"):
        m.cli(["move", "far:work", "near", "--config-only"])


def test_export_to_standard_output_is_the_archive_and_nothing_else(tmp_path, st):
    import subprocess
    make_session(tmp_path)
    done = subprocess.run([sys.executable, str(ROOT / "sandbox" / "main.py"), "session", "export", "work", "-", "--json"],
                          capture_output=True, timeout=120)
    assert done.returncode == 0, done.stderr
    with tarfile.open(fileobj=io.BytesIO(done.stdout)) as tar:
        assert any(name.endswith("manifest.json") for name in tar.getnames())
    assert json.loads(done.stderr.decode().strip().splitlines()[-1])["files"] >= 1
