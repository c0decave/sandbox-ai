"""Review r3 of the logs sandbox-ai writes: each test failed before its fix, unless it says it keeps something so."""
import gzip
import importlib.util
import json
import os
from pathlib import Path
import sys

import pytest
from launcher_source import launcher_source  # noqa: E402
from parts_source import module_source  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bridge = load("sandbox_bridge_logs_r3", "bridge.py")


def test_bridge_jsonl_is_cut_into_compressed_parts_without_losing_a_record(tmp_path, monkeypatch):
    """The bridge's own log (what was called, decided, moved) was appended to for as long as the bridge lives: no limit.
    Past BRIDGE_LOG_LIMIT its text goes into a compressed part beside it (kept up to BRIDGE_LOG_ARCHIVE), the next
    record starts a new file: it is an audit record, so nothing is dropped while the parts fit."""
    monkeypatch.setattr(bridge, "bridge_dir", lambda ident: tmp_path)
    monkeypatch.setattr(bridge, "BRIDGE_LOG_LIMIT", 4096)
    runtime = bridge.module("runtime")
    monkeypatch.setattr(runtime, "SHARED_ROTATE_GRACE", 0)
    stamps = iter(range(1, 10000))  # (a part is named by the second: a test is faster than that)
    real = runtime.rotate_shared_log
    monkeypatch.setattr(runtime, "rotate_shared_log", lambda path, limit=None: real(path, limit, when=next(stamps)))
    for number in range(200):
        bridge.append_log("deadbeef", {"event": "call", "n": number, "pad": "x" * 60})
    log = tmp_path / "bridge.jsonl"
    parts = sorted(tmp_path.glob("bridge.jsonl.*.gz"))
    assert parts, "nothing was cut"
    assert log.stat().st_size <= 4096 + 200
    seen = []
    for part in parts:
        seen += [json.loads(line)["n"] for line in gzip.decompress(part.read_bytes()).splitlines()]
    seen += [json.loads(line)["n"] for line in log.read_text().splitlines()]
    assert sorted(seen) == list(range(200))
    assert not [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")]


def test_a_running_supervisors_log_is_trimmed_in_place_while_its_writer_appends(tmp_path):
    """supervisor.log was trimmed at a start and a resume only (sessions.trim_log, which replaces the file); a start that
    runs for months wrote on without limit. The running supervisor's own thread (watch_supervisor_log) trims it in
    place: its writer holds the file open for appending and goes on writing into the same file."""
    sessions = load("sandbox_sessions_logs_r3", "sessions.py")
    log = tmp_path / "supervisor.log"
    writer = os.open(log, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        os.write(writer, b"".join(b"agent-sandbox: line %07d\n" % index for index in range(100_000)))  # ~2.7 MB
        assert sessions.trim_held_log(log, keep=1 << 20, limit=4 << 20) == 0  # small enough: as it is
        os.write(writer, b"".join(b"agent-sandbox: line %07d\n" % index for index in range(100_000, 200_000)))
        removed = sessions.trim_held_log(log, keep=1 << 20, limit=4 << 20)
        data = log.read_bytes()
        assert removed > (5 << 20) - (1 << 20) - 100 and len(data) <= (1 << 20) + 200
        assert b"older output removed" in data.split(b"\n", 1)[0] and data.endswith(b"line 0199999\n")
        os.write(writer, b"after the trim\n")  # (the same descriptor goes on, to the end of the emptied file)
        assert log.read_bytes().endswith(b"line 0199999\nafter the trim\n")
    finally:
        os.close(writer)
    assert sessions.trim_held_log(tmp_path / "missing.log") == 0
    assert sessions.trim_held_log(log, None, None) == 0  # SANDBOX_AI_SUPERVISOR_LOG_MIB=0: never
    target = tmp_path / "target"
    target.write_bytes(b"x" * 100)
    (tmp_path / "link.log").symlink_to(target)
    assert sessions.trim_held_log(tmp_path / "link.log", keep=10, limit=20) == 0 and target.read_bytes() == b"x" * 100


def test_the_watch_trims_with_the_supervisor_limits_until_stopped(tmp_path, monkeypatch):
    import threading
    sessions = load("sandbox_sessions_logs_r3", "sessions.py")
    monkeypatch.setenv("SANDBOX_AI_SUPERVISOR_LOG_MIB", "1")
    log = tmp_path / "supervisor.log"
    log.write_bytes(b"agent-sandbox: a line of the log\n" * 100_000)  # 3.3 MB, limit 1 MiB, keep half
    stop = threading.Event()
    thread = threading.Thread(target=sessions.watch_supervisor_log, args=(str(log), stop, 0.01), daemon=True)
    thread.start()
    for _ in range(300):
        if log.stat().st_size < (1 << 20):
            break
        stop.wait(0.01)
    stop.set()
    thread.join(5)
    assert log.stat().st_size <= (1 << 19) + 200 and not thread.is_alive()


def test_a_session_start_gives_its_supervisor_the_path_of_its_log(tmp_path):
    """sessions.launch sets SANDBOX_AI_SUPERVISOR_LOG for the supervisor's thread (agent_sandbox reads it)."""
    source = module_source("sessions")
    assert '"SANDBOX_AI_SUPERVISOR_LOG": str(directory / "supervisor.log")' in source
    assert 'os.environ.get("SANDBOX_AI_SUPERVISOR_LOG")' in launcher_source()


def test_the_web_uis_log_beside_the_dsh_chat_is_cut_at_its_limit(tmp_path, monkeypatch):
    """sandbox-ai-web.log in DSH's home was appended to by every chat for as long as its web UI wrote: no limit. Past
    WEB_LOG_LIMIT it becomes sandbox-ai-web.log.1 (replacing the one before) and a new one begins."""
    chat = load("dsh_chat_logs_r3", "dsh_chat.py")
    monkeypatch.setattr(chat, "WEB_LOG_LIMIT", 2048)

    class Web:
        def __init__(self):
            self.stdout = iter([b"dsh web line %04d with some padding to fill the log\n" % n for n in range(200)])

        def wait(self):
            return 0

    log = tmp_path / ".dsh/sandbox-ai-web.log"
    log.parent.mkdir()
    log.write_text("from an earlier chat\n")
    notes = []
    out = type("Out", (), {"note": lambda self, text: notes.append(text), "write": lambda self, *a: None})()
    session = chat.Chat(["dsh"], out, popen=lambda *a, **k: Web())
    session.start_web(["--x"], log_path=log)
    for _ in range(300):
        if any("ended" in note for note in notes):
            break
        import time
        time.sleep(0.01)
    older = log.with_name(log.name + ".1")
    assert older.is_file() and log.stat().st_size <= 2048 + 100 and older.stat().st_size <= 2048 + 100
    assert log.read_text().rstrip().endswith("dsh web line 0199 with some padding to fill the log")


def test_a_follow_look_says_what_it_skipped(tmp_path, capsys):
    """`logs --since END --lines N` gave the newest N of the new lines and `tail`'s byte bound read only the newest
    VIEW_BYTES of what was written since: the rest of it went unsaid (the app's Follow asks for 20,000 lines every 2 s).
    The look says it: skipped_lines (cut by --lines) and gap_bytes (never read), 0 when nothing was left out."""
    logs = load("sandbox_logs_logs_r3", "logs.py")
    path = tmp_path / "supervisor.log"
    path.write_bytes(b"first\n")
    first = logs.tail(path)
    assert first["skipped_lines"] == 0 and first["gap_bytes"] == 0
    with open(path, "ab") as stream:
        stream.write(b"".join(b"line %d\n" % n for n in range(50)))
    cut = logs.tail(path, lines=10, since=first["end"], inode=first["inode"])
    assert [l for l in cut["lines"]][0] == "line 40" and cut["skipped_lines"] == 40 and cut["gap_bytes"] == 0
    wide = logs.tail(path, lines=0, since=first["end"], inode=first["inode"], limit=64)
    assert wide["gap_bytes"] > 0 and wide["gap_bytes"] == wide["start"] - first["end"]
    # the command line says it too (--follow's looks)
    said = []
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        with open(path, "ab") as stream:
            stream.write(b"".join(b"more %d\n" % n for n in range(40)))
    logs.VIEW_BYTES = 1 << 20
    original = logs.tail
    logs.tail = lambda *a, **k: original(*a, **{**k, "limit": 100}) if k.get("since") is not None else original(*a, **k)
    try:
        logs.show_log("supervisor", str(tmp_path), 3, True, False, out=said.append, rounds=1, sleep=sleep)
    finally:
        logs.tail = original
    assert any("skipped" in line and "written faster than" in line for line in said), said
