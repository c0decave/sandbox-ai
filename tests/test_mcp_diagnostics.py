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

import pytest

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


SECRET = "hunter2-custom-credential-value"  # a value of the run's (a secret given to it), not one a pattern knows


@pytest.mark.parametrize("redact", [False, True])
def test_a_value_of_the_runs_in_an_error_text_or_on_the_servers_error_output_is_masked(redact, monkeypatch):
    """Review 2026-12-02 r2-5: the call's arguments were masked with the run's own secret values, its error text (the
    log's "why") and the server's error output only by the patterns - a key the server repeated stood in the log.
    The user, 2026-12-12: the record (the call's "why") follows redact_activity - off it holds the text as it was; the
    server's own error output (supervisor.log) and what the agent is told are masked either way."""
    monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", redact)
    code = FAILING.replace('"result": {"content": [{"type": "text", "text": text}], "isError": True}',
                           '"error": {"code": -32000, "message": "auth failed for key ' + SECRET + '"}')
    code = code.replace("import json, sys", "import json, sys\nprint('token was " + SECRET + "', file=sys.stderr, "
                        "flush=True)", 1)
    out = io.StringIO()
    gate = rt.McpGateway({"server": "files"}, out, values=[SECRET])
    sock = Path(tempfile.mkdtemp(prefix="mcp-", dir="/tmp")) / "s.sock"
    threading.Thread(target=rt.mcp_serve, args=(str(sock), [sys.executable, "-I", "-c", code]),
                     kwargs={"cwd": "/", "out": out, "gateway": gate}, daemon=True).start()
    deadline = time.monotonic() + 5
    while not sock.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    errors = io.StringIO()
    real = sys.stderr
    sys.stderr = errors  # (the server's error output goes to the supervisor's log: stderr)
    try:
        with socket.socket(socket.AF_UNIX) as client:
            client.connect(str(sock))
            client.sendall((json.dumps({"jsonrpc": "2.0", "id": 9, "method": "tools/call",
                                        "params": {"name": "open_file", "arguments": {"key": SECRET}}})
                            + "\n").encode())
            client.settimeout(5)
            client.makefile("r").readline()
        result, = records(out, "result")
        deadline = time.monotonic() + 5
        while "token was" not in errors.getvalue() and time.monotonic() < deadline:
            time.sleep(0.02)
    finally:
        sys.stderr = real
    assert result["why"] == "-32000: auth failed for key " + ("[redacted]" if redact else SECRET)
    assert "token was [redacted]" in errors.getvalue() and SECRET not in errors.getvalue()
    assert (SECRET not in out.getvalue()) is redact
    tail = rt.StderrTail(hide=gate.hidden)
    tail.add("fatal: " + SECRET)
    assert SECRET not in tail.why(None, wait=0)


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


def test_a_failed_answer_without_an_error_text_passes_where_the_run_has_secret_values():
    """Review 2026-12-02 r5-1: masking the run's values in the log's "why" raised on an answer without an error text
    (isError with no text, an empty error) - the thread carrying the server's answers ended, and the call hung."""
    gate = rt.McpGateway({"server": "files"}, io.StringIO(), values=[SECRET])
    assert gate.hidden(None) is None and gate.hidden("") == ""
    code = FAILING.replace('"result": {"content": [{"type": "text", "text": text}], "isError": True}',
                           '"result": {"content": [], "isError": True}')
    out = io.StringIO()
    gate = rt.McpGateway({"server": "files"}, out, values=[SECRET])
    sock = Path(tempfile.mkdtemp(prefix="mcp-", dir="/tmp")) / "s.sock"
    threading.Thread(target=rt.mcp_serve, args=(str(sock), [sys.executable, "-I", "-c", code]),
                     kwargs={"cwd": "/", "out": out, "gateway": gate}, daemon=True).start()
    deadline = time.monotonic() + 5
    while not sock.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    with socket.socket(socket.AF_UNIX) as client:
        client.connect(str(sock))
        client.sendall((json.dumps({"jsonrpc": "2.0", "id": 11, "method": "tools/call",
                                    "params": {"name": "open_file", "arguments": {}}}) + "\n").encode())
        client.settimeout(5)
        answer = json.loads(client.makefile("r").readline())
    assert answer["result"]["isError"] is True
    result, = records(out, "result")
    assert result["is_error"] is True and "why" not in result


@pytest.mark.parametrize("line, kept", [
    ("X-Api-Key: abcd1234efgh", "abcd1234efgh"), ("Cookie: session=abcdef12; theme=dark", "abcdef12"),
    ("Set-Cookie: sid=xyz12345; Path=/", "xyz12345"), ("client_secret: 'abcdef'", "abcdef"),
    ("api_key=abcdefghijklmnop", "abcdefghijklmnop"), ("password: hunter22", "hunter22"),
    ("Authorization: Bearer abcdefgh12345", "abcdefgh12345")])
def test_a_secret_a_server_prints_in_a_headers_or_a_configurations_form_is_masked_in_the_log(line, kept):
    """Review 2026-12-02 r5-4: what a server printed of its own configuration or a request's headers reached
    supervisor.log - the request patterns know JSON keys, form fields and options, not "X-Api-Key: ..."."""
    out = io.StringIO()
    rt.relay_server_stderr(io.BytesIO((line + "\nlistening on port 8080\n").encode()), out)
    assert kept not in out.getvalue() and "[redacted]" in out.getvalue() and "port 8080" in out.getvalue()


def test_a_secret_value_with_quotes_or_newlines_is_masked_in_its_json_form():
    """The log shows a call's arguments as JSON text: a value with a quote, a backslash or a newline (a key file) is
    written escaped there, and was not found by a plain replace."""
    import json as _json
    value = 'line-one\nline "two" \\ three'
    gate = rt.McpGateway({"server": "files"}, io.StringIO(), values=[value])
    shown = _json.dumps({"key": value}, ensure_ascii=False)
    assert "line-one" not in gate.hidden(shown) and "two" not in gate.hidden(shown)
    assert gate.hidden(value) == "[redacted]"
