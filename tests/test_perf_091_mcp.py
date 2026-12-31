"""Performance and RAM round of 0.2.91 (MCP): the relays read and copy what they pass on once.

- mcp_http.py (Burp's and x64dbg's endpoints, remote servers): an answer is read in pieces joined once at its end, an
  SSE stream searched for the end of an event only where the newest piece added to it (8 MiB in one event: 0.55 s of
  the relay per call, peak 8x the answer -> 0.05 s, 5x); a message goes out without one more copy of it for its newline.
- The relay in front of every server (runtime.py --internal-mcp-serve, and the run's relay to a server's socket) reads
  its pipes and sockets with 64 KiB buffers: a 2 MiB answer in about 31 reads instead of 489.
- mcp_bridge.py (the agent's side of every server): the agent's line is joined once at its newline (an 8 MiB request
  was copied and split again with every 64 KiB read: 0.27 s of the bridge -> 0.02 s).

The guards count (reads, bytes held at the peak) or compare one big piece of work with the same work in four smaller
pieces (a quadratic cost shows as a multiple; the machine's speed cancels out) - never a time of their own.
"""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


H = load("mcp_http_for_perf_091", SANDBOX / "mcp_http.py")

FAKE_SERVER = r'''
import json, os, sys
text = "x" * int(os.environ["FAKE_SIZE"])
out = sys.stdout.buffer
for line in sys.stdin.buffer:
    message = json.loads(line)
    if "id" not in message or "method" not in message:
        continue
    if message["method"] == "initialize":
        result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "f", "version": "1"}}
    else:
        result = {"content": [{"type": "text", "text": text}], "isError": False}
    out.write((json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}) + "\n").encode())
    out.flush()
'''

# The relay as the host runs it, but dumpable (runtime.py's entry makes its relay not dumpable: /proc/PID/io unread).
RELAY = r'''
import importlib.util, sys
spec = importlib.util.spec_from_file_location("runtime_relay_for_perf", sys.argv[1])
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)
rt.mcp_serve(sys.argv[2], [sys.executable, "-I", sys.argv[3]], cwd=sys.argv[4], gateway={"server": "fake", "rules": []})
'''


class Sock:
    def settimeout(self, _timeout):
        pass


class Answer:
    """An HTTP answer of the endpoint whose body comes in PIECES (http.client's read1)."""

    def __init__(self, pieces, kind, length=None):
        self.pieces, self.kind, self.status, self.length = list(pieces), kind, 200, length

    def getheader(self, name, default=None):
        return self.kind if name == "Content-Type" else default

    def isclosed(self):
        return not self.pieces

    def read1(self, _size):
        return self.pieces.pop(0) if self.pieces else b""


def read(body, kind, size=65536, wanted=1):
    bridge = H.Bridge.__new__(H.Bridge)
    bridge.timeout = 60
    pieces = [body[at:at + size] for at in range(0, len(body), size)]
    return H.Bridge.read_answer(bridge, Sock(), Answer(pieces, kind), time.monotonic() + 60,
                                {"jsonrpc": "2.0", "id": wanted, "method": "tools/call"})


def answer_body(size, ident=1):
    return json.dumps({"jsonrpc": "2.0", "id": ident, "result": {"content": [{"type": "text", "text": "x" * size}]}},
                      separators=(",", ":")).encode()


def sse(*bodies, newline=b"\r\n"):
    return b"".join(b"event: message" + newline + b"data: " + body + newline + newline for body in bodies)


def cpu(work, rounds=3):
    """The least CPU time (process_time) of ROUNDS runs of WORK."""
    best = None
    for _ in range(rounds):
        began = time.process_time()
        work()
        spent = time.process_time() - began
        best = spent if best is None else min(best, spent)
    return max(best, 1e-4)


# --- mcp_http.py: an answer read once --------------------------------------------------------------------------------

@pytest.mark.parametrize("size", [1, 2, 3, 7, 64, 65536])
@pytest.mark.parametrize("newline", [b"\n", b"\r\n"])
def test_an_sse_answer_in_pieces_gives_what_it_gives_whole(size, newline):
    """Events split anywhere (a CRLF, the blank line that ends an event, between two events) read as the whole body
    parses: notifications before the response, the stream left at the response."""
    note = b'{"jsonrpc":"2.0","method":"notifications/progress","params":{"progress":1}}'
    body = sse(note, b'{"jsonrpc":"2.0","id":7,"result":{"a":"b\\r\\nc"}}', b'{"jsonrpc":"2.0","id":8,"result":{}}',
               newline=newline)
    found, whole = read(body, "text/event-stream", size=size, wanted=7), H.parse_answer("text/event-stream", body)
    # (up to the response - or, where the piece that brought it brought more whole events, those too)
    assert len(found) >= 2 and found == whole[:len(found)]
    assert found[1]["id"] == 7 and found[0]["method"] == "notifications/progress"
    assert len(found) == (3 if size >= len(body) else 2)


def test_an_sse_answer_without_the_response_is_read_to_its_end_in_pieces():
    body = sse(b'{"jsonrpc":"2.0","method":"n"}') + b"data: {\"jsonrpc\":\"2.0\",\"method\":\"tail\"}\r"
    for size in (1, 5, 4096):
        assert read(body, "text/event-stream", size=size) == H.parse_answer("text/event-stream", body)


def test_a_json_answer_in_pieces_is_the_body_as_it_came():
    body = answer_body(300_000)
    assert read(body, "application/json", size=4096) == body


def test_an_sse_answer_is_read_in_linear_time():
    """One 8 MiB event against four of 2 MiB: the same bytes. Each piece added to all before it and the whole text
    replaced and searched again made the big one 3-4 times the four small ones (444 ms of 8 MiB)."""
    big = sse(answer_body(8 << 20))
    small = sse(answer_body(2 << 20))
    # (the least of 7 rounds and 5 ms of room: a shared CI runner measured 29 against 12 ms once - CI #257; the old
    # code is 3-4 times, far above the bound)
    one = cpu(lambda: read(big, "text/event-stream"), rounds=7)
    four = cpu(lambda: [read(small, "text/event-stream") for _ in range(4)], rounds=7)
    assert one < 2.2 * four + 0.005, f"8 MiB in one event: {one * 1000:.0f} ms, 4 x 2 MiB: {four * 1000:.0f} ms"


def test_a_json_answer_is_read_in_linear_time():
    big, small = answer_body(8 << 20), answer_body(2 << 20)
    one = cpu(lambda: read(big, "application/json"), rounds=7)
    four = cpu(lambda: [read(small, "application/json") for _ in range(4)], rounds=7)
    assert one < 2.2 * four + 0.005, f"8 MiB: {one * 1000:.0f} ms, 4 x 2 MiB: {four * 1000:.0f} ms"


def peak(work):
    tracemalloc.start()
    try:
        work()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def test_a_big_answer_is_held_fewer_times_at_once():
    """RAM: the bytes the relay holds at the peak of one 8 MiB answer, as multiples of it (before: an SSE event 8x,
    a JSON body 2x, its line out 3x)."""
    body = answer_body(8 << 20)
    stream = sse(body)
    assert peak(lambda: read(stream, "text/event-stream")) < 6.5 * len(stream)
    pieces = [body[at:at + 65536] for at in range(0, len(body), 65536)]
    bridge = H.Bridge.__new__(H.Bridge)
    bridge.timeout = 60
    assert peak(lambda: H.Bridge.read_answer(bridge, Sock(), Answer(pieces, "application/json"), time.monotonic() + 60,
                                             {"jsonrpc": "2.0", "id": 1, "method": "x"})) < 1.5 * len(body)

    class Null(io.RawIOBase):
        def writable(self):
            return True

        def write(self, data):
            return len(data)
    out = io.TextIOWrapper(io.BufferedWriter(Null()), encoding="utf-8")
    writer = H.Bridge.__new__(H.Bridge)
    writer.tokens, writer.out, writer.write_lock = [], out, threading.Lock()
    message = json.loads(body)
    assert peak(lambda: writer.write(message)) < 2.5 * len(body)


def test_the_line_out_is_the_message_and_its_newline():
    out = io.StringIO()
    writer = H.Bridge.__new__(H.Bridge)
    writer.tokens, writer.out, writer.write_lock = ["s3cr3t-token"], out, threading.Lock()
    writer.write({"jsonrpc": "2.0", "id": 1, "result": {"text": "said s3cr3t-token ä"}})
    assert out.getvalue() == '{"jsonrpc":"2.0","id":1,"result":{"text":"said [token] ä"}}\n'


# --- the relay in front of every server: few reads for a big answer -------------------------------------------------

def reads_of(pid):
    with open(f"/proc/{pid}/io") as status:
        return {key: int(value) for key, _, value in (line.partition(":") for line in status)}["syscr"]


@pytest.mark.skipif(not Path("/proc/self/io").exists(), reason="counts the reads in /proc/PID/io (Linux)")
def test_the_relay_reads_a_big_answer_in_few_reads(tmp_path):
    """2 MiB answers through the relay (runtime.py's mcp_serve with its gateway): with io's 8 KiB buffers its reads of
    the server's pipe were 489 a call; with 64 KiB about 31."""
    server = tmp_path / "fake_server.py"
    server.write_text(FAKE_SERVER)
    script = tmp_path / "relay.py"
    script.write_text(RELAY)
    folder = Path(tempfile.mkdtemp(prefix="perf091-", dir="/tmp"))  # (a socket's name has 107 bytes at most)
    sock = folder / "s.sock"
    relay = subprocess.Popen([sys.executable, "-I", str(script), str(SANDBOX / "runtime.py"), str(sock), str(server),
                              str(tmp_path)], env={**os.environ, "FAKE_SIZE": str(2 << 20)},
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 30
        while not sock.exists():
            assert relay.poll() is None and time.monotonic() < deadline, "the relay did not listen"
            time.sleep(0.02)
        with socket.socket(socket.AF_UNIX) as client:
            client.connect(str(sock))
            stream = client.makefile("rb", buffering=1 << 16)

            def call(message):
                client.sendall((json.dumps(message) + "\n").encode())
                return json.loads(stream.readline())
            call({"jsonrpc": "2.0", "id": 0, "method": "initialize",
                  "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}})
            client.sendall(b'{"jsonrpc": "2.0", "method": "notifications/initialized"}\n')
            call({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "big", "arguments": {}}})
            before, calls = reads_of(relay.pid), 10
            for ident in range(2, 2 + calls):
                answer = call({"jsonrpc": "2.0", "id": ident, "method": "tools/call", "params": {"name": "big",
                                                                                                  "arguments": {}}})
                assert answer["id"] == ident and len(answer["result"]["content"][0]["text"]) == 2 << 20
            per_call = (reads_of(relay.pid) - before) / calls
        assert per_call < 120, f"{per_call:.0f} reads per 2 MiB answer"
    finally:
        relay.kill()
        relay.wait(10)
        sock.unlink(missing_ok=True)
        folder.rmdir()


def test_the_relays_pipes_and_sockets_read_in_64_kib():
    rt_source = (SANDBOX / "runtime_02_mcp_seccomp_isolation.py").read_text()
    assert "stderr=subprocess.PIPE, bufsize=MCP_READ_BUFFER)" in rt_source  # (the server's pipes)
    assert 'connection.makefile("rb", buffering=MCP_READ_BUFFER)' in rt_source  # (the agent's connection)
    assert rt_source.count('sock.makefile("rb", buffering=MCP_READ_BUFFER)') == 2  # (a running server's socket)
    assert "MCP_READ_BUFFER = 64 << 10" in (SANDBOX / "runtime_01_terminal_shell_mcp.py").read_text()


# --- mcp_bridge.py: the agent's line joined once ---------------------------------------------------------------------

def child_cpu(pid):
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")


@pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="reads the bridge's CPU time in /proc (Linux)")
def test_the_agents_bridge_takes_a_big_request_in_linear_time():
    """Four requests of 8 MiB against sixteen of 2 MiB through mcp_bridge.py: the same bytes. Every read added to all
    before it and split again made the big ones about three times the small ones (8 MiB: 0.27 s each). The server
    gets every line as the agent wrote it."""
    folder = Path(tempfile.mkdtemp(prefix="perf091-", dir="/tmp"))
    path = folder / "s.sock"
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(str(path))
    listener.listen()
    got = []

    def serve():
        connection, _ = listener.accept()
        with connection, connection.makefile("rb", buffering=1 << 16) as lines:
            for line in lines:
                message = json.loads(line)
                got.append((message["id"], len(line)))
                connection.sendall((json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": {}}) + "\n").encode())
    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    bridge = subprocess.Popen([sys.executable, "-I", str(SANDBOX / "mcp_bridge.py"), "--internal-mcp-bridge", str(path)],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        answers = bridge.stdout

        def send(ident, size):
            line = json.dumps({"jsonrpc": "2.0", "id": ident, "method": "tools/call",
                               "params": {"name": "write", "arguments": {"text": "y" * size}}}).encode() + b"\n"
            bridge.stdin.write(line)
            bridge.stdin.flush()
            assert json.loads(answers.readline())["id"] == ident
            return len(line)
        sent = [(0, send(0, 10))]
        began = child_cpu(bridge.pid)
        sent += [(ident, send(ident, 2 << 20)) for ident in range(1, 17)]
        small = child_cpu(bridge.pid) - began
        began = child_cpu(bridge.pid)
        sent += [(ident, send(ident, 8 << 20)) for ident in range(17, 21)]
        big = child_cpu(bridge.pid) - began
        assert got == sent, "a line reached the server otherwise than the agent wrote it"
        tick = 1 / os.sysconf("SC_CLK_TCK")
        assert big < 2 * small + 3 * tick, f"4 x 8 MiB: {big * 1000:.0f} ms, 16 x 2 MiB: {small * 1000:.0f} ms"
    finally:
        bridge.stdin.close()
        bridge.wait(10)
        bridge.stdout.close()
        with contextlib.suppress(OSError):
            listener.shutdown(socket.SHUT_RDWR)  # (wakes an accept that never got its connection)
        thread.join(10)
        listener.close()
        path.unlink(missing_ok=True)
        folder.rmdir()
