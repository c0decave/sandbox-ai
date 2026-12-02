"""Review r2 of the logs sandbox-ai writes: each test failed before its fix, unless it says it keeps something so."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bridge = load("sandbox_bridge_logs_r2", "bridge.py")
vpn_runtime = load("vpn_runtime_logs_r2", "vpn_runtime.py")


def test_broker_log_is_cut_when_a_writer_that_holds_it_open_made_it_too_big(tmp_path):
    """broker.log is the stderr of the broker (and of an SSH process) for as long as the bridge lives: no rotation."""
    log = tmp_path / "broker.log"
    writer = os.open(log, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)  # (as the broker's stderr)
    try:
        os.write(writer, b"old line\n" * 300)
        assert bridge.bound_log(log, limit=4096) is False and not (tmp_path / "broker.log.1").exists()
        os.write(writer, b"x" * 5000 + b"\n")
        assert bridge.bound_log(log, limit=4096) is True
        assert log.stat().st_size == 0 and (tmp_path / "broker.log.1").stat().st_size == 300 * 9 + 5001
        os.write(writer, b"after\n")  # (the same descriptor goes on, from the start of the emptied file)
        assert log.read_bytes() == b"after\n"
        assert (tmp_path / "broker.log.1").stat().st_mode & 0o777 == 0o600
        assert not [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")]
    finally:
        os.close(writer)


def test_bound_log_leaves_a_missing_file_a_link_and_a_small_file_alone(tmp_path):
    assert bridge.bound_log(tmp_path / "none.log", limit=1) is False
    target = tmp_path / "target"
    target.write_bytes(b"y" * 100)
    (tmp_path / "broker.log").symlink_to(target)
    assert bridge.bound_log(tmp_path / "broker.log", limit=10) is False and target.read_bytes() == b"y" * 100
    small = tmp_path / "small.log"
    small.write_bytes(b"z")
    assert bridge.bound_log(small, limit=10) is False


def test_the_daemon_logs_of_the_vpn_container_are_cut_while_the_daemon_writes(tmp_path):
    """wireguard-go retries a handshake for as long as the tunnel stands, into a log in /run (memory) that was never cut."""
    log = tmp_path / "wireguard-go.log"
    writer = os.open(log, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        os.write(writer, b"ERROR: handshake did not complete\n" * 200)
        (tmp_path / "unrelated.log").write_bytes(b"u" * 10000)
        assert vpn_runtime.bound_logs(tmp_path, limit=1000) == ["wireguard-go.log"]
        assert log.stat().st_size == 0 and (tmp_path / "wireguard-go.log.1").stat().st_size == 34 * 200
        os.write(writer, b"next\n")
        assert log.read_bytes() == b"next\n"
        assert (tmp_path / "unrelated.log").stat().st_size == 10000, "only the daemons' own logs"
        assert vpn_runtime.bound_logs(tmp_path, limit=1000) == []
    finally:
        os.close(writer)
    assert vpn_runtime.bound_logs(tmp_path / "missing") == []


# -- mcp.split_log and the relay's record lines --

mcp = load("sandbox_mcp_logs_r2", "mcp.py")
agent_sandbox = load("agent_sandbox_logs_r2", "agent_sandbox.py")
runtime = agent_sandbox.RUNTIME


def test_a_line_longer_than_one_read_is_a_note_in_the_log_not_two_broken_pieces(tmp_path):
    """readline(1 MiB) cut a longer line in two: the first half (no newline, not JSON) and the second half (which began
    anywhere) were both written to supervisor.log, and a record after it was read from the middle of the second."""
    import io
    import json
    record = {"event": "call", "tool": "t", "decision": "allow", "why": "x" * (3 << 20)}
    after = {"event": "call", "tool": "later", "decision": "allow"}
    stream = io.BytesIO(b"sandbox-ai-mcp-call " + json.dumps(record).encode() + b"\n" +
                        b"sandbox-ai-mcp-call " + json.dumps(after).encode() + b"\nplain line\n")
    mcp.split_log(tmp_path, stream)
    calls = [json.loads(line) for line in (tmp_path / "mcp-calls.jsonl").read_text().splitlines()]
    assert [c["tool"] for c in calls] == ["later"]
    log = (tmp_path / "supervisor.log").read_text()
    assert log.count("cut here") == 1 and "plain line" in log and len(log) < 10000, len(log)


def test_a_record_with_a_long_text_is_cut_by_the_relay_below_the_readers_line(capsys):
    """A server's error text or a resource name of megabytes made a record line the log reader had to break."""
    import io
    import json
    import threading
    gateway = object.__new__(runtime.McpGateway)
    gateway.server, gateway.plain, gateway.lock, gateway.out = "srv", False, threading.Lock(), io.StringIO()
    gateway.emit("sandbox-ai-mcp-call", {"event": "call", "tool": "read", "decision": "deny",
                                         "reason": "r" * (3 << 20), "client": {"cmdline": ["a" * 5000] * 50}})
    line = gateway.out.getvalue()
    assert len(line) < runtime.McpGateway.RECORD_LIMIT and line.endswith("\n") and line.count("\n") == 1
    kind, _, rest = line.partition(" ")
    record = json.loads(rest)
    assert kind == "sandbox-ai-mcp-call" and record["tool"] == "read" and record["decision"] == "deny"
    assert record["cut"] is True and len(record["reason"]) < 4100
    gateway.out = io.StringIO()
    gateway.emit("sandbox-ai-mcp-call", {"event": "call", "tool": "t", "reason": "short"})
    assert "cut" not in json.loads(gateway.out.getvalue().partition(" ")[2]), "a small record is as it was"


def test_a_record_that_is_too_big_in_its_many_fields_keeps_its_event_and_decision():
    record = {"event": "call", "tool": "t", "decision": "ask", **{f"field{i}": "v" * 3999 for i in range(90)}}
    line = runtime.McpGateway.limited(record)
    import json
    cut = json.loads(line)
    assert len(line) <= runtime.McpGateway.RECORD_LIMIT and cut["tool"] == "t" and cut["decision"] == "ask" and cut["cut"]
