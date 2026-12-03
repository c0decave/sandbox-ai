"""mcp_bridge_replay against a new instance that keeps talking and never answers (review 2026-12-03 r4)."""
import socket
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sandbox import agent_sandbox as s  # noqa: E402

FLOODS = [b'{"jsonrpc": "2.0", "method": "notifications/message"}\n', b"x" * 1024]


@pytest.mark.parametrize("flood", FLOODS, ids=["lines", "no-newline"])
def test_replay_ends_at_its_deadline(flood, tmp_path, monkeypatch):
    """Lines that are no answer, or bytes without a newline, never hold the bridge past MCP_BRIDGE_REPLAY_SECONDS
    nor grow a buffer without limit."""
    monkeypatch.setattr(s.RUNTIME.mcp_bridge_module(), "MCP_BRIDGE_REPLAY_SECONDS", 1)
    monkeypatch.setattr(s.RUNTIME.mcp_bridge_module(), "MCP_BRIDGE_REMEMBER", 4096)
    path = tmp_path / "f.sock"
    server = s.RUNTIME.listen_unix(str(path))
    stop = threading.Event()

    def hostile():
        connection, _ = server.accept()
        connection.settimeout(0.05)
        with connection:
            while not stop.is_set():
                try:
                    connection.sendall(flood)
                except (OSError, socket.timeout):
                    time.sleep(0.01)
    threading.Thread(target=hostile, daemon=True).start()
    began = time.monotonic()
    try:
        result = s.RUNTIME.mcp_bridge_replay(str(path), {"jsonrpc": "2.0", "method": "initialize"}, None, 1)
    finally:
        stop.set()
        server.close()
    assert result is None
    assert time.monotonic() - began < 5
