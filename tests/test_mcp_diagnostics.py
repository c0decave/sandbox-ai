"""What an MCP server did wrong lands in its MCP log (the user, 2026-11-29: "wir haben IMMER WIEDER probleme mit
unserer mcp servern, aber weder in den mcp logs noch in anderen sieht man was das problem ist. z.b. radare2 ist da
aber man kann dateien nicht öffnen lassen"): a failed tool call with its error text, a server that ended by itself
with its exit status and its last line of error output - next to its own error output (mcp-server: lines), which was
there already. `sandbox-ai mcp logs NAME` shows all of it in one place."""
import importlib.util
import io
import json
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("runtime_for_mcp_diagnostics", "runtime.py")

# A server that answers every tools/call as r2mcp with patch 0003 answers an open_file it cannot do: a failed call.
FAILING = r'''
import json, sys
for line in sys.stdin:
    message = json.loads(line)
    if message.get("method") == "tools/call":
        text = ("Failed to open file /work/r2probe/true: no such file in this server's container. This server opens "
                "files below /work only")
        print(json.dumps({"jsonrpc": "2.0", "id": message["id"],
                          "result": {"content": [{"type": "text", "text": text}], "isError": True}}), flush=True)
'''
# A server that dies between calls: its last word on stderr, exit status 3.
DYING = r'''
import sys
sys.stdin.readline()
print("r2mcp: fatal: cannot load libr_core.so", file=sys.stderr, flush=True)
sys.exit(3)
'''


def serve(code):
    out = io.StringIO()
    sock = Path(tempfile.mkdtemp(prefix="mcp-", dir="/tmp")) / "s.sock"
    threading.Thread(target=rt.mcp_serve, args=(str(sock), [sys.executable, "-I", "-c", code]),
                     kwargs={"cwd": "/", "out": out}, daemon=True).start()
    deadline = time.monotonic() + 5
    while not sock.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    return sock, out


def records(out, event, seconds=5):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        found = [json.loads(line.split(" ", 1)[1]) for line in out.getvalue().splitlines()
                 if line.startswith("sandbox-ai-mcp-call ")]
        found = [record for record in found if record.get("event") == event]
        if found:
            return found
        time.sleep(0.02)
    return []


def test_a_failed_tool_call_is_logged_with_its_error_text():
    sock, out = serve(FAILING)
    with socket.socket(socket.AF_UNIX) as client:
        client.connect(str(sock))
        client.sendall((json.dumps({"jsonrpc": "2.0", "id": 7, "method": "tools/call",
                                    "params": {"name": "open_file", "arguments": {"file_path": "/work/r2probe/true"}}})
                        + "\n").encode())
        client.settimeout(5)
        answer = json.loads(client.makefile("r").readline())
    assert answer["result"]["isError"] is True  # passed on unchanged
    result, = records(out, "result")
    assert result["tool"] == "open_file" and result["is_error"] is True
    assert result["why"].startswith("Failed to open file /work/r2probe/true: no such file in this server's container")


def test_a_tool_call_answered_with_an_error_logs_its_message():
    code = FAILING.replace('"result": {"content": [{"type": "text", "text": text}], "isError": True}',
                           '"error": {"code": -32602, "message": "Missing required parameter: file_path"}')
    sock, out = serve(code)
    with socket.socket(socket.AF_UNIX) as client:
        client.connect(str(sock))
        client.sendall((json.dumps({"jsonrpc": "2.0", "id": 8, "method": "tools/call",
                                    "params": {"name": "open_file", "arguments": {}}}) + "\n").encode())
        client.settimeout(5)
        client.makefile("r").readline()
    result, = records(out, "result")
    assert result["is_error"] is True and result["why"] == "-32602: Missing required parameter: file_path"


def test_a_server_that_ends_by_itself_says_why_in_its_log():
    sock, out = serve(DYING)
    with socket.socket(socket.AF_UNIX) as client:
        client.connect(str(sock))
        client.sendall(b'{"jsonrpc": "2.0", "method": "notifications/initialized"}\n')
        client.settimeout(10)
        assert client.makefile("r").readline() == ""  # the connection ends with the server
    ended, = records(out, "server-exited", seconds=10)
    assert ended["why"] == "exit status 3: r2mcp: fatal: cannot load libr_core.so", ended


def test_a_successful_call_carries_no_why():
    code = FAILING.replace('"isError": True', '"isError": False')
    sock, out = serve(code)
    with socket.socket(socket.AF_UNIX) as client:
        client.connect(str(sock))
        client.sendall((json.dumps({"jsonrpc": "2.0", "id": 9, "method": "tools/call",
                                    "params": {"name": "open_file", "arguments": {}}}) + "\n").encode())
        client.settimeout(5)
        client.makefile("r").readline()
    result, = records(out, "result")
    assert result["is_error"] is False and "why" not in result


def test_mcp_logs_follow_prints_what_its_supervisor_log_gets(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    m = load("mcp_for_diagnostics", "mcp.py")
    log = m.state_dir("radare2") / "supervisor.log"
    log.parent.mkdir(parents=True)
    log.write_text("mcp-server: first\n")
    said = []

    def later(_seconds):
        with open(log, "a") as stream:
            stream.write("mcp-server: [ERROR] open_file: Failed to open file /work/x: no such file\n")
    assert m.logs("radare2", lines=5, follow=True, out=said.append, rounds=1, sleep=later) == 0
    assert "    mcp-server: first" in said
    assert said[-1] == "mcp-server: [ERROR] open_file: Failed to open file /work/x: no such file", said
