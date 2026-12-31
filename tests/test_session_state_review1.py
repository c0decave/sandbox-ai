"""Review 1 of 0.2.73 (security and correctness of a session's copy, move, export and import): each test is a defect
the review found, written first."""
import errno
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import sys
import tarfile

import pytest

from test_session_state import crafted, isolated, m, make_session, members, st  # noqa: F401
from test_session_state_transfer import StreamHost

ROOT = Path(__file__).resolve().parents[1]


def module(name):
    spec = importlib.util.spec_from_file_location(f"review1_{name}", ROOT / "sandbox" / f"{name}.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


# --- a session that was paused is thawed, whatever stops the pause half way ------------------------------------------

def test_a_marker_that_cannot_be_written_after_the_pause_does_not_leave_the_session_frozen(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    states, calls = ["running"], []
    monkeypatch.setattr(m, "status", lambda key, data: states[-1])
    monkeypatch.setattr(m, "pause", lambda key: calls.append("pause") or states.append("paused"))
    monkeypatch.setattr(m, "resume", lambda key: calls.append("thaw") or states.append("running"))

    def full():
        raise OSError(errno.ENOSPC, "No space left on device")
    for keep in (False, True):
        states[:] = ["running"]
        calls.clear()
        with pytest.raises(OSError):
            with st.snapshot(m, "work", keep_paused=keep, on_paused=full):
                pass
        assert calls == ["pause", "thaw"], f"keep_paused={keep}: the pause is given back when the marker fails"


def test_a_signal_between_the_pause_and_its_note_does_not_leave_the_session_frozen(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    states, calls = ["running"], []
    monkeypatch.setattr(m, "status", lambda key, data: states[-1])
    guard = st.module("transfer_guard")

    def pause(key):
        states.append("paused")
        calls.append("pause")
        raise guard.Interrupted("ended by SIGTERM")  # (frozen, then the signal arrives before pause returns)
    monkeypatch.setattr(m, "pause", pause)
    monkeypatch.setattr(m, "resume", lambda key: calls.append("thaw") or states.append("running"))
    with pytest.raises(guard.Interrupted):
        with st.snapshot(m, "work"):
            pass
    assert calls == ["pause", "thaw"]


# --- an archive's configuration never names a path that leaves the folder a --map placed ------------------------------

def test_a_workspace_with_dots_cannot_leave_the_folder_a_map_names(tmp_path, st):
    there = tmp_path / "there"
    there.mkdir()
    start = {"agent": "claude", "options": [], "agent_args": [], "cwd": "/srv/w", "workspace": "/srv/w/../../escape"}
    path = crafted(tmp_path / "a.tar.gz", [("evil/home/a", "file", b"x", 0o644)], start=start)
    with pytest.raises(st.ImportRefused, match=r"\.\."):
        st.import_archive(m, path, "x", [f"/srv/w={there}"], yes=True)
    start["workspace"], start["cwd"] = "/srv/w", "/srv/w/x/../../.."
    path = crafted(tmp_path / "b.tar.gz", [("evil/home/a", "file", b"x", 0o644)], start=start)
    with pytest.raises(st.ImportRefused, match=r"\.\."):
        st.import_archive(m, path, "x", [f"/srv/w={there}"], yes=True)


def test_a_path_option_with_dots_is_refused_too(tmp_path, st):
    start = {"agent": "claude", "options": ["--workspace", "/srv/w", "--mount", "/srv/w/../../etc"], "agent_args": [],
             "cwd": "/srv/w", "workspace": "/srv/w"}
    path = crafted(tmp_path / "a.tar.gz", [("evil/home/a", "file", b"x", 0o644)], start=start)
    with pytest.raises(st.ImportRefused, match=r"\.\."):
        st.import_archive(m, path, "x", [f"/srv/w={tmp_path}"], yes=True)


# --- a size that is no size ---------------------------------------------------------------------------------------------

def test_a_member_with_a_negative_size_is_refused(tmp_path, st):
    path = tmp_path / "neg.tar.gz"
    with tarfile.open(path, "w:gz", format=tarfile.PAX_FORMAT) as tar:
        info = tarfile.TarInfo("evil/home/a")
        info.pax_headers = {"size": "-4096"}
        tar.addfile(info)
    with pytest.raises(st.ImportRefused):
        st.import_archive(m, path, "x", yes=True)
    assert not [p for p in m.root().iterdir() if p.name.startswith((".import-", ".transfer-"))]


# --- a workspace's place that is an empty folder that cannot be replaced (a mount point) --------------------------------

def test_the_workspace_goes_into_an_empty_folder_that_cannot_be_replaced(tmp_path, st, monkeypatch):
    source = tmp_path / "staged"
    (source / "src").mkdir(parents=True)
    (source / "src" / "app.py").write_text("x = 1\n")
    target = tmp_path / "mnt"
    target.mkdir()
    real = os.rename

    def rename(a, b, *args, **kw):
        if str(b) == str(target):
            raise OSError(errno.EBUSY, "Device or resource busy", str(b))  # (a mount point)
        return real(a, b, *args, **kw)
    monkeypatch.setattr(os, "rename", rename)
    real_rmdir = Path.rmdir

    def rmdir(self):
        if str(self) == str(target):
            raise OSError(errno.EBUSY, "Device or resource busy", str(self))
        return real_rmdir(self)
    monkeypatch.setattr(Path, "rmdir", rmdir)
    st.place_tree(source, target)
    assert (target / "src" / "app.py").read_text() == "x = 1\n" and not source.exists()


# --- what a host says of its progress is never trusted -----------------------------------------------------------------

def test_a_host_cannot_put_escapes_or_junk_numbers_into_the_progress():
    tp = module("transfer_progress")
    seen = []
    progress = tp.Progress("none")
    progress.listeners.append(seen.append)
    progress.forward({"event": "phase", "phase": "importing", "text": "kept\x1b]0;pwned\x07 \x1b[2J",
                      "bytes_total": "lots", "files_total": -3})
    progress.forward({"event": "progress", "phase": "importing", "bytes_done": {"a": 1}, "files_done": float("nan")})
    progress.forward({"event": "progress", "phase": "importing", "bytes_done": True, "files_done": 10 ** 30})
    assert seen
    for event in seen:
        assert all(c.isprintable() for c in str(event.get("text", ""))), event
        for key in ("bytes_total", "files_total", "bytes_done", "files_done"):
            value = event.get(key)
            assert value is None or (type(value) is int and 0 <= value < 10 ** 18), (key, event)
    out = io.StringIO()
    progress = tp.Progress("text", out)
    progress.forward({"event": "phase", "phase": "importing", "text": "x\x1b[31mred", "bytes_total": 5})
    assert "\x1b" not in out.getvalue()


# --- the output of a host is bounded ---------------------------------------------------------------------------------

def test_a_host_that_floods_its_output_is_cut_not_held_in_memory(monkeypatch):
    hosts = module("hosts")
    monkeypatch.setattr(hosts, "argv", lambda name, args, **kw: ["ssh", name, *args])
    monkeypatch.setattr(hosts, "STREAM_OUTPUT_LIMIT", 100_000, raising=False)
    script = ("import sys\n"
              "sys.stdin.buffer.read()\n"
              "sys.stdout.write('o' * 3_000_000)\n"
              "sys.stderr.write('e' * 3_000_000 + chr(10))\n")

    def popen(command, **kwargs):
        return subprocess.Popen([sys.executable, "-c", script], **kwargs)
    status, out, err = hosts.run_with_stream("h", ["x"], lambda stream: stream.write(b"hello"), popen=popen)
    assert status == 0 and len(out) <= 150_000 and len(err) <= 150_000


# --- the note that a start ends with its login: only where it is true -------------------------------------------------

def test_the_login_note_is_for_rootless_podman_only(tmp_path):
    endcause = module("endcause")
    linger = tmp_path / "linger"
    linger.mkdir()
    ssh = {"SSH_CONNECTION": "192.0.2.1 5000 192.0.2.9 22", "USER": "dev"}
    assert endcause.logout_ends_sandboxes(ssh, linger, backend="podman", uid=1000)
    assert endcause.logout_ends_sandboxes(ssh, linger, backend="bwrap", uid=1000) is None, "bwrap: the supervisor's own"
    assert endcause.logout_ends_sandboxes(ssh, linger, backend="podman", uid=0) is None, "rootful: not a user session"
    (linger / "alice").write_text("")
    assert endcause.logout_ends_sandboxes({"SSH_CLIENT": "x", "LOGNAME": "alice"}, linger, backend="podman",
                                          uid=1000) is None


# --- what takes a HOME away leaves a session alone while its state is being copied ------------------------------------------

def test_gc_pack_and_delete_leave_a_session_alone_while_it_is_being_copied(tmp_path, st, monkeypatch):
    home, _ = make_session(tmp_path)
    (home / "conv.jsonl").write_text("the conversation")
    monkeypatch.setattr(m, "lost", lambda key, data: False)
    guard = st.module("transfer_guard")
    assert guard.busy(m.session_dir("work")) is False
    with guard.transfer_lock(m.session_dir("work"), "copy to ct1"):
        assert guard.busy(m.session_dir("work")) is True
        result = m.starts().pack_homes([{"name": "work", "id": "work"}])
        assert not result["packed"] and "copy or move" in result["skipped"][0]["reason"]
        with pytest.raises(ValueError, match="copy, move or duplicate of .* runs"):
            m.delete("work", yes=True)
        assert (home / "conv.jsonl").read_text() == "the conversation"
    assert guard.busy(m.session_dir("work")) is False
    assert m.delete("work", yes=True) == 0


def test_a_duplicate_of_a_packed_home_unpacks_it_first_and_measures_the_room_for_it(tmp_path, st, monkeypatch):
    home, _ = make_session(tmp_path)
    (home / ".claude").mkdir()
    (home / ".claude" / "conv.jsonl").write_text("x" * 200_000)
    m.homepack().pack(m.session_dir("work"))
    guard = st.module("transfer_guard")
    monkeypatch.setattr(guard, "free_bytes", lambda path: 100)
    with pytest.raises(guard.NoSpace, match="needs 195.3 KiB"):
        st.duplicate(m, "work", "work-2", out=lambda line: None)


def test_a_connection_that_ends_while_the_state_is_on_its_way_does_not_say_nothing_was_copied(tmp_path, st, monkeypatch):
    make_session(tmp_path)
    states = ["running"]
    monkeypatch.setattr(m, "status", lambda key, data: states[-1])
    monkeypatch.setattr(m, "pause", lambda key: states.append("paused"))
    monkeypatch.setattr(m, "resume", lambda key: states.append("running"))

    class Dropped(StreamHost):
        def run_stream(self, host, args, writer, timeout=7200, idle=600, on_event=None):
            if "--check" in args:
                return super().run_stream(host, args, writer, timeout, idle, on_event)
            writer(io.BytesIO())
            return 255, "", "client_loop: send disconnect: Broken pipe\n"
    host, lines = Dropped(), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 1
    said = " ".join(lines)
    # (the host asked whether it kept it - it does not say: said so, never "nothing was copied"; R2 C7)
    assert "whether it kept work cannot be told yet" in said and "nothing was copied" not in said, lines
    assert "sandbox-ai hosts run ct1 -- session status work" in said, lines
    assert states[-1] == "running"


def test_a_long_check_of_the_checkpoints_says_that_it_lives(tmp_path, st):
    import hashlib
    staged = tmp_path / "checkpoints"
    (staged / "meta").mkdir(parents=True)
    for index in range(3):
        data = f"content {index}".encode()
        digest = hashlib.sha256(data).hexdigest()
        (staged / "objects" / digest[:2]).mkdir(parents=True, exist_ok=True)
        (staged / "objects" / digest[:2] / digest[2:]).write_bytes(data)
    ticks = []
    st.verify_checkpoints(staged, lambda: ticks.append(1))
    assert len(ticks) == 3


def test_a_name_the_import_would_refuse_is_left_out_of_the_export_not_the_cause_of_its_refusal(tmp_path, st):
    home, _ = make_session(tmp_path)
    (home / ".claude").mkdir()
    (home / ".claude" / "conv.jsonl").write_text("the conversation")
    names = ["C:\\temp\\x.txt", "tab\there", "new\nline", "bell\x07", "latin-\udce9.txt", "ok name.txt"]
    for name in names:
        with open(os.path.join(os.fsencode(home), os.fsencode(name)), "wb") as handle:
            handle.write(b"x")
    (home / "dir\\sub").mkdir()
    (home / "dir\\sub" / "inner.txt").write_text("x")
    out = tmp_path / "w.tar.gz"
    result = st.export_state(m, "work", str(out))
    left = {item["path"]: item["why"] for item in result["left_out"]}
    assert "ok name.txt" in {Path(n).name for n in members(out)}, "a plain name goes along"
    shown = ["C:\\temp\\x.txt", "tab here", "new\\nline", "bell\\x07", "latin-\\udce9.txt", "dir\\sub"]
    for name in shown:
        assert name in left and "name" in left[name], (name, left)
    imported = st.import_archive(m, out, "copy", yes=True)
    assert (Path(imported["home"]) / ".claude" / "conv.jsonl").read_text() == "the conversation"


def test_a_sparse_header_with_endless_extension_blocks_is_not_read(tmp_path, st):
    """tarfile reads a GNU sparse header's extension blocks into a list without a limit: a few KiB of gzip would be
    gigabytes of memory. An export holds no sparse file: the header is refused where it is read."""
    import gzip
    import tracemalloc
    header = tarfile.TarInfo("evil/home/big").tobuf(tarfile.GNU_FORMAT)
    block = bytearray(header[:512])
    block[156:157] = b"S"
    block[482] = 1  # isextended
    block[386:386 + 24] = b"0" * 24
    from tarfile import calc_chksums
    chk = calc_chksums(bytes(block))[0]
    block[148:156] = b"%06o\0 " % chk
    extension = bytearray(512)
    extension[504] = 1
    body = bytes(block) + bytes(extension) * 200_000
    path = tmp_path / "sparse.tar.gz"
    with gzip.open(path, "wb") as handle:
        handle.write(body)
    tracemalloc.start()
    try:
        with pytest.raises(st.ImportRefused, match="a sparse file"):  # (refused where the header is read, not "damaged")
            st.import_archive(m, path, "x", yes=True)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 50 << 20, f"{peak >> 20} MiB held for a header"


@pytest.mark.parametrize("flag", [0x04, 0x08, 0x10, 0x02])
def test_a_damaged_gzip_header_is_a_refused_archive_not_a_traceback(tmp_path, st, flag):
    """tarfile fails on a damaged gzip header with an AttributeError or a TypeError of its own (Python 3.11)."""
    import gzip
    good = gzip.compress(b"x" * 2000)
    for cut in (10, 12, 14, 20):
        path = tmp_path / "bad.tar.gz"
        path.write_bytes(good[:3] + bytes([flag]) + good[4:cut] + (b"\xff\xff" if flag == 0x04 else b""))
        with pytest.raises(st.ImportRefused):
            st.import_archive(m, path, "x", yes=True)
    path.write_bytes(good[:3] + bytes([flag]) + good[4:])
    with pytest.raises(st.ImportRefused):
        st.import_archive(m, path, "x", yes=True)


def test_a_checkpoint_manifest_that_unpacks_into_gigabytes_is_refused_unread(tmp_path, st, monkeypatch):
    import gzip
    import hashlib
    import json
    monkeypatch.setattr(st, "MANIFEST_LIMIT", 1 << 20)
    staged = tmp_path / "checkpoints"
    (staged / "meta").mkdir(parents=True)
    (staged / "manifests").mkdir()
    ident = "20260101T000000Z-abcd1234"
    cp = st.module("checkpoints")
    if not cp.ID.fullmatch(ident):
        ident = cp.new_id(None)
    (staged / "meta" / f"{ident}.json").write_text(json.dumps({"schema": cp.SCHEMA, "id": ident, "roots": []}))
    with gzip.open(staged / "manifests" / f"{ident}.json.gz", "wb") as handle:
        for _ in range(8):
            handle.write(b"0" * (1 << 20))
    with pytest.raises(st.ImportRefused, match="once unpacked"):
        st.verify_checkpoints(staged)
    (staged / "meta" / f"{ident}.json").write_text(" " * (5 << 20))
    with pytest.raises(st.ImportRefused, match="is larger than"):
        st.verify_checkpoints(staged)
