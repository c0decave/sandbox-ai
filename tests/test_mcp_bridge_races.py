"""The agent's MCP bridge (runtime.mcp_bridge) against a plain socket server that ends its connections on cue: the
reconnect after `sandbox-ai mcp change` in the cases the relay's own test does not reach (review 2026-12-03 r1)."""
import importlib.util
import json
from pathlib import Path
import queue
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTIFICATION = {"jsonrpc": "2.0", "method": "notifications/tools/list_changed"}


class Server:
    """A socket server: each connection answers an initialize at once (after DELAYS[n] seconds for the n-th), records
    the lines it gets, and is ended by end() / left open until the bridge ends its writing side."""

    def __init__(self, directory, delays=(), tail=b""):
        self.path = str(directory / "s.sock")
        self.delays, self.tail = list(delays), tail
        self.connections, self.lines, self.closed = [], [], []
        self.listener = socket.socket(socket.AF_UNIX)
        self.listener.bind(self.path)
        self.listener.listen(8)
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            try:
                connection, _ = self.listener.accept()
            except OSError:
                return
            number = len(self.connections)
            self.connections.append(connection)
            threading.Thread(target=self.serve, args=(connection, number), daemon=True).start()

    def serve(self, connection, number):
        delay = self.delays[number] if number < len(self.delays) else 0
        for line in connection.makefile("rb"):
            message = json.loads(line)
            self.lines.append((number, message))
            if message.get("method") == "initialize":
                time.sleep(delay)
                answer = {"jsonrpc": "2.0", "id": message["id"], "result": {"n": number}}
                with_error = (json.dumps(answer) + "\n").encode()
                try:
                    connection.sendall(with_error)
                except OSError:
                    return
        self.closed.append(number)  # (the bridge ended its writing side)
        connection.close()

    def end(self, number, tail=b""):
        if tail:
            self.connections[number].sendall(tail)
        self.connections[number].shutdown(socket.SHUT_RDWR)

    def wait_connections(self, count, seconds=10):
        deadline = time.monotonic() + seconds
        while len(self.connections) < count and time.monotonic() < deadline:
            time.sleep(0.02)
        return len(self.connections) >= count


@pytest.fixture
def bridge_world():
    directory = Path(tempfile.mkdtemp(prefix="br-", dir="/tmp"))
    made = []

    def start(**config):
        server = Server(directory, **config)
        process = subprocess.Popen([sys.executable, "-I", str(ROOT / "sandbox" / "mcp_bridge.py"),
                                    "--internal-mcp-bridge", server.path], stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE)
        out = queue.Queue()
        threading.Thread(target=lambda: [out.put(line) for line in process.stdout], daemon=True).start()
        made.append((server, process))

        def send(message):
            process.stdin.write((json.dumps({"jsonrpc": "2.0", **message}) + "\n").encode())
            process.stdin.flush()
        return server, process, out, send
    yield start
    for server, process in made:
        if process.poll() is None:
            process.kill()
        server.listener.close()
    shutil.rmtree(directory, ignore_errors=True)


INIT = {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}


def test_the_agents_input_ending_while_the_bridge_connects_again_ends_the_bridge(bridge_world):
    """The end of the agent's input is passed on to the connection the bridge has when it ends: during a replay (the new
    instance is slow to answer) that was the old one, and the new connection, never told, kept the bridge alive for
    ever."""
    server, process, out, send = bridge_world(delays=(0, 1.5))
    send(INIT)
    assert json.loads(out.get(timeout=10))["result"] == {"n": 0}
    send({"method": "notifications/initialized"})
    time.sleep(0.5)  # (the first connection has it: nothing of the agent's waits for the next one)
    server.end(0)
    assert server.wait_connections(2)
    deadline = time.monotonic() + 10
    while not any(number == 1 for number, _ in server.lines) and time.monotonic() < deadline:
        time.sleep(0.02)
    process.stdin.close()  # the replay's initialize is still unanswered (the server waits 1.5 s)
    assert process.wait(15) == 0


def test_idle_instances_in_a_row_do_not_end_the_bridge(bridge_world):
    """Five `mcp change` in a row with no call between them (a human trying limits): each new connection carried
    nothing yet, three of them in a row ended the bridge as a crash loop would. A connection that lived is no quick end."""
    server, process, out, send = bridge_world()
    send(INIT)
    assert json.loads(out.get(timeout=10))["result"] == {"n": 0}
    send({"method": "notifications/initialized"})
    for number in range(5):
        time.sleep(1.5)  # (the new instance is used for a while)
        assert server.wait_connections(number + 1)
        server.end(number)
        assert json.loads(out.get(timeout=10)) == NOTIFICATION, number
    assert process.poll() is None, "the bridge goes on"
    process.stdin.close()
    assert process.wait(15) == 0


def test_a_server_that_ends_each_connection_at_once_ends_the_bridge(bridge_world):
    """A crash loop (an instance that answers initialize and ends) is not followed for ever."""
    server, process, out, send = bridge_world()
    send(INIT)
    assert json.loads(out.get(timeout=10))["result"] == {"n": 0}
    for number in range(8):
        if process.poll() is not None:
            break
        assert server.wait_connections(number + 1)
        server.end(number)
        time.sleep(0.3)
    assert process.wait(30) == 0


def test_a_line_cut_by_the_end_of_a_connection_does_not_swallow_the_next_message(bridge_world):
    """A server that ended in the middle of a line leaves half a line: the notification that tools may have changed is a
    line of its own, not glued to it."""
    server, process, out, send = bridge_world()
    send(INIT)
    assert json.loads(out.get(timeout=10))["result"] == {"n": 0}
    send({"method": "notifications/initialized"})
    server.end(0, tail=b'{"jsonrpc": "2.0", "method": "notificati')
    lines = []
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and NOTIFICATION not in [x for x in map(parse, lines)]:
        try:
            lines.append(out.get(timeout=0.5))
        except queue.Empty:
            pass
    assert NOTIFICATION in [parse(x) for x in lines], lines
    process.stdin.close()
    process.wait(15)


def parse(line):
    try:
        return json.loads(line)
    except ValueError:
        return None


def drain(out, count, seconds=10):
    got, deadline = [], time.monotonic() + seconds
    while len(got) < count and time.monotonic() < deadline:
        try:
            got.append(json.loads(out.get(timeout=0.2)))
        except queue.Empty:
            pass
    return got


def test_a_request_open_when_the_connection_ends_is_answered_with_an_error(bridge_world):
    """A call the old instance took and never answered (the human switched it in that instant) waited for the
    agent's own timeout: the bridge answers it with the switched error, and not a request the relay answered."""
    server, process, out, send = bridge_world()
    send(INIT)
    assert json.loads(out.get(timeout=10))["result"] == {"n": 0}
    send({"method": "notifications/initialized"})
    send({"id": 5, "method": "tools/call", "params": {"name": "x"}})  # never answered by this server
    send({"id": 6, "method": "initialize", "params": {}})  # answered (the test server answers every initialize)
    assert json.loads(out.get(timeout=10))["id"] == 6
    deadline = time.monotonic() + 10
    while not any(m.get("id") == 5 for _, m in server.lines) and time.monotonic() < deadline:
        time.sleep(0.02)
    server.end(0)
    got = drain(out, 2)
    errors = [m for m in got if "error" in m]
    assert len(errors) == 1 and errors[0]["id"] == 5 and "sandbox-ai mcp change" in errors[0]["error"]["message"], got
    assert NOTIFICATION in got
    assert all(m.get("id") != 6 for m in got)
    process.stdin.close()
    assert process.wait(15) == 0


def test_an_initialize_open_when_the_connection_ends_is_answered_by_the_replay(bridge_world):
    """The switch between the agent's initialize and its answer: the new instance's answer goes to the agent with
    the agent's own id, and the new server is not asked twice."""
    server, process, out, send = bridge_world(delays=(5, 0))
    send(INIT)
    deadline = time.monotonic() + 10
    while not server.lines and time.monotonic() < deadline:
        time.sleep(0.02)
    server.end(0)
    got = drain(out, 2)
    answers = [m for m in got if "id" in m]
    assert answers == [{"jsonrpc": "2.0", "id": 1, "result": {"n": 1}}], got
    time.sleep(0.5)
    assert sum(1 for number, m in server.lines if number == 1 and m.get("method") == "initialize") == 1
    process.stdin.close()
    assert process.wait(15) == 0
