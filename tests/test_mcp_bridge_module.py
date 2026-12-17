"""The agent's MCP bridge from its own small file (sandbox/mcp_bridge.py, /sandbox/mcp_bridge.py in the sandbox) and
from runtime.py (an agent configuration an older sandbox-ai wrote): both relay the same, the module stands alone."""
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sandbox import agent_sandbox as s  # noqa: E402


def relay(script, directory):
    """One connection through SCRIPT's bridge to a server that answers every line it gets: (the run, the lines)."""
    path = str(Path(directory) / "s.sock")
    server = socket.socket(socket.AF_UNIX)
    server.bind(path)
    server.listen(1)
    got = []

    def serve():
        connection, _ = server.accept()
        with connection:
            reader = connection.makefile("rb")
            for line in reader:
                got.append(line)
                connection.sendall(b'{"jsonrpc": "2.0", "id": 1, "result": {}}\n')
    threading.Thread(target=serve, daemon=True).start()
    try:
        done = subprocess.run([sys.executable, "-I", str(script), "--internal-mcp-bridge", path], timeout=30,
                              input=b'{"jsonrpc": "2.0", "id": 1, "method": "ping"}\n', capture_output=True)
        return done, got
    finally:
        server.close()


@pytest.mark.parametrize("name", ["mcp_bridge.py", "runtime.py"])
def test_the_bridge_relays_from_either_file(name):
    directory = tempfile.mkdtemp(prefix="bm-", dir="/tmp")
    try:
        done, got = relay(ROOT / "sandbox" / name, directory)
    finally:
        shutil.rmtree(directory, ignore_errors=True)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == {"jsonrpc": "2.0", "id": 1, "result": {}}
    assert [json.loads(line)["method"] for line in got] == ["ping"]


def test_the_module_stands_alone_where_only_it_is_mounted(tmp_path):
    """The sandbox runs it as `python3 -I /sandbox/mcp_bridge.py`: no sibling, no runtime.py needed."""
    lone = tmp_path / "lone"
    lone.mkdir()
    shutil.copy(ROOT / "sandbox" / "mcp_bridge.py", lone / "mcp_bridge.py")
    directory = tempfile.mkdtemp(prefix="bm-", dir="/tmp")
    try:
        done, _ = relay(lone / "mcp_bridge.py", directory)
    finally:
        shutil.rmtree(directory, ignore_errors=True)
    assert done.returncode == 0 and b'"result"' in done.stdout


def test_the_module_refuses_other_arguments():
    done = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox" / "mcp_bridge.py"), "x"], capture_output=True)
    assert done.returncode == 2 and b"usage" in done.stderr


def test_a_missing_socket_is_an_error_not_a_hang(tmp_path):
    begun = time.monotonic()
    done = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox" / "mcp_bridge.py"), "--internal-mcp-bridge",
                           str(tmp_path / "none.sock")], capture_output=True, timeout=30)
    assert done.returncode != 0 and b"unavailable" in done.stderr and time.monotonic() - begun < 10


def test_the_bridge_starts_far_sooner_than_runtime_py(tmp_path):
    """What the file is for: Python compiles the script it starts, and runtime.py with its parts is ~1 MB (0.4 s)
    against ~0.04 s. In the sandbox /sandbox is read-only with no bytecode of its own: every start is cold, so each
    start here gets a fresh, empty pycache_prefix (the checkout's __pycache__ would make runtime.py's parts warm)."""
    def start(name, number):
        begun = time.monotonic()
        subprocess.run([sys.executable, "-X", f"pycache_prefix={tmp_path / f'{name}-{number}'}", "-I",
                        str(ROOT / "sandbox" / name), "--internal-mcp-bridge", "/nonexistent/s"],
                       capture_output=True, timeout=30)
        return time.monotonic() - begun
    small = min(start("mcp_bridge.py", number) for number in range(3))
    big = min(start("runtime.py", number) for number in range(3))
    assert small * 3 < big, (small, big)


def test_the_launcher_names_the_module_in_the_agents_configs():
    assert s.mcp_bridge_args("demo")[:2] == ["-I", "/sandbox/mcp_bridge.py"]
    assert s.MCP_BRIDGE_PATH == "/sandbox/mcp_bridge.py"
    assert s.mcp_bridge_args(s.BROWSER_MCP) == ["-I", s.BROWSER_MCP_PATH]
