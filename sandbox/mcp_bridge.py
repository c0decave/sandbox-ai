#!/usr/bin/env python3
"""sandbox-ai MCP bridge: the agent's stdio connected to an MCP server's socket; standard library only.

Mounted into the sandbox read-only, at /sandbox/mcp_bridge.py, beside runtime.py (agent_sandbox.py MCP_BRIDGE_PATH).
Every MCP server the agent uses runs it (`python3 -I /sandbox/mcp_bridge.py --internal-mcp-bridge SOCKET`); it is a
file of its own because Python compiles the script it is started with at every start, and runtime.py is ~1 MB
(0.5 s per server and agent start) against this file's few milliseconds. runtime.py keeps mcp_bridge and its
helpers as thin calls into this module (the one implementation), the host's checks use it as well.
"""
import contextlib
import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

PROC_FD = "/proc/self/fd"  # (runtime.py's PROC_FD)

# (connect_long: runtime.py's copy, which the supervisor's start needs without this file)
def connect_long(client, path):
    """Connect CLIENT to the socket PATH, also where its name is too long for a socket (bind_long's counterpart):
    through the directory's descriptor under /proc on Linux."""
    path = Path(path)
    if len(os.fsencode(str(path))) <= 100 or not os.path.isdir(PROC_FD):
        client.connect(str(path))
        return
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        client.connect(f"{PROC_FD}/{directory}/{path.name}")
    finally:
        os.close(directory)


MCP_SWITCHED = ("the human restarted it for this sandbox with other limits or folders (sandbox-ai mcp change): call it "
                "again - the agent's next connection reaches the new one")

MCP_BRIDGE_REPLAY_SECONDS = 20  # how long the bridge waits for the new instance to answer the agent's initialize
MCP_BRIDGE_QUICK_ENDS = 3  # connections in a row that end before they carry anything, then the bridge ends too
MCP_BRIDGE_QUICK_SECONDS = 1.0  # ... and before they have lasted this long (an instance the human switched is not a crash)
MCP_BRIDGE_REMEMBER = 1 << 20  # an agent's line longer than this is never its initialize (not parsed)
MCP_TOOLS_CHANGED = b'{"jsonrpc": "2.0", "method": "notifications/tools/list_changed"}\n'


def mcp_bridge_connect(socket_path):
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        connect_long(client, socket_path)  # (a host's long HOME: the name may be too long for a socket)
    except OSError as exc:
        client.close()
        raise RuntimeError(f"MCP server socket unavailable: {socket_path}: {exc}") from None
    return client


def mcp_bridge_replay(socket_path, initialize, initialized, number, answered=None):
    """A new connection to SOCKET_PATH that has had the agent's INITIALIZE (its message, with the bridge's own id
    NUMBER: the answer stays here, or is appended to the list ANSWERED) and INITIALIZED (its line, or None) - (socket, what came after the answer) - or None
    when the server does not answer it with a result in MCP_BRIDGE_REPLAY_SECONDS."""
    deadline = time.monotonic() + MCP_BRIDGE_REPLAY_SECONDS
    client = None
    while client is None:
        try:
            client = mcp_bridge_connect(socket_path)
        except RuntimeError:
            if time.monotonic() > deadline:
                return None
            time.sleep(0.2)
    ident = f"sandbox-ai-bridge-{number}"
    try:
        client.settimeout(max(0.5, deadline - time.monotonic()))
        client.sendall((json.dumps({**initialize, "id": ident}) + "\n").encode())
        buffer = b""
        while True:
            line, newline, rest = buffer.partition(b"\n")
            if newline:
                buffer = rest
                with contextlib.suppress(ValueError):
                    message = json.loads(line)
                    if isinstance(message, dict) and message.get("id") == ident:
                        if "result" not in message:
                            raise OSError("the new instance refused the agent's initialize")
                        if answered is not None:
                            answered.append(message)
                        break
                continue  # (what the server says before its answer - a log line, a notification - is dropped here)
            remaining = deadline - time.monotonic()
            if remaining <= 0 or len(buffer) > MCP_BRIDGE_REMEMBER:
                # (a server that keeps talking without answering holds the bridge no longer than the deadline, and
                # keeps no unbounded buffer: a line longer than any the agent's side tracks is no answer)
                raise OSError("the new instance did not answer the agent's initialize")
            client.settimeout(max(0.05, remaining))
            data = client.recv(65536)
            if not data:
                raise OSError("the new instance ended")
            buffer += data
        if initialized:
            client.sendall(initialized)
        client.settimeout(None)
        return client, buffer
    except OSError:
        client.close()
        return None


def mcp_bridge(socket_path):
    """Agent sandbox: connect the agent's stdio to an MCP server socket. When the connection ends while the agent's
    input is open (`sandbox-ai mcp change` switched the run's relay to another instance; an agent never starts an MCP
    server's command again, so "Transport closed" until a restart of the agent was all it got), the bridge connects
    again, replays the agent's initialize and initialized, says the tools may have changed
    (notifications/tools/list_changed) and goes on: the agent's next call reaches the new instance. A line the agent
    sends while it connects again waits for the new connection. A request the old connection took and never answered
    is answered with MCP_SWITCHED (an error); the agent's initialize, when it was open, with the new instance's answer."""
    state = {"sock": mcp_bridge_connect(socket_path), "initialize": None, "initialized": None, "closed": False,
             "replayed": None, "init_key": None}
    changed = threading.Condition()  # (guards state and pending)
    pending = {}  # the requests sent on a connection and not answered: json.dumps(id) -> (id, the connection)
    input_ended = threading.Event()

    def remember(line):
        """The agent's LINE: (key, id) of a request that is to be tracked, or None."""
        if len(line) > MCP_BRIDGE_REMEMBER or not line.lstrip().startswith(b"{"):
            return None
        with contextlib.suppress(ValueError, RecursionError):
            message = json.loads(line)
            if not isinstance(message, dict):
                return None
            if message.get("method") == "initialize" and "id" in message:
                state["initialize"] = {key: value for key, value in message.items() if key != "id"}
                state["init_key"] = json.dumps(message["id"])
            elif message.get("method") == "notifications/initialized":
                state["initialized"] = line + b"\n"
            if "method" in message and message.get("id") is not None:
                return json.dumps(message["id"]), message["id"]
        return None

    def send(data, request=None):
        key = request[0] if request else None
        with changed:
            sock = state["sock"]
            if request:
                pending[key] = (request[1], sock)
        try:
            sock.sendall(data)
            return
        except OSError:
            pass
        with changed:  # the connection ended: the line waits for the next one
            if request:
                if key == state["init_key"]:
                    return  # (the replay carries the agent's initialize and answers it)
                if key not in pending or pending[key][1] is not sock:
                    return  # (answered with the error already)
                del pending[key]
            changed.wait_for(lambda: state["sock"] is not sock or state["closed"],
                             timeout=MCP_BRIDGE_REPLAY_SECONDS + 5)
            sock = None if state["closed"] else state["sock"]
            if sock is not None and request:
                pending[key] = (request[1], sock)
        if sock is not None and data == state["replayed"]:
            return  # (the agent's initialized that waited for the new connection: the replay has sent it)
        if sock is not None:
            with contextlib.suppress(OSError):
                sock.sendall(data)

    def upstream():
        # The agent's line so far, in PIECES joined once at its newline: adding each read to all before it (and
        # splitting all of it again) copied an 8 MiB request 128 times - 0.25 s of the bridge (perf round 0.2.91).
        pieces = []
        try:
            while data := os.read(0, 65536):
                *lines, last = data.split(b"\n")
                if lines:
                    lines[0] = b"".join([*pieces, lines[0]])
                    pieces = []
                if last:
                    pieces.append(last)
                for line in lines:
                    send(line + b"\n", remember(line))
            if pieces:
                send(b"".join(pieces))
        except OSError:
            pass
        input_ended.set()
        with changed:
            sock = state["sock"]
        with contextlib.suppress(OSError):
            sock.shutdown(socket.SHUT_WR)
    threading.Thread(target=upstream, daemon=True).start()

    tail = [b"\n"]  # the last byte the agent was given

    def write(data):
        view = memoryview(data)
        while view:
            view = view[os.write(1, view):]
        tail[0] = data[-1:] or tail[0]

    # PARTIAL: the pieces of the server's line so far (SIZE: their bytes), joined once at its newline, as upstream's
    heard = {"partial": [], "size": 0, "skipping": False}

    def unheard():
        """A new connection: nothing of a line of the old one is kept."""
        heard.update(partial=[], size=0, skipping=False)

    def hear(data):
        """The server's DATA carries answers: a request answered is no longer open."""
        if heard["skipping"]:
            _, newline, data = data.partition(b"\n")
            if not newline:
                return
            heard["skipping"] = False
        *lines, last = data.split(b"\n")
        if lines:
            lines[0] = b"".join([*heard["partial"], lines[0]])
            heard["partial"], heard["size"] = [], 0
        if last:
            heard["partial"].append(last)
            heard["size"] += len(last)
        if heard["size"] > MCP_BRIDGE_REMEMBER:
            heard.update(partial=[], size=0, skipping=True)
        if not pending:
            return
        for line in lines:
            if len(line) > MCP_BRIDGE_REMEMBER or not line.lstrip().startswith(b"{") or b'"id"' not in line:
                continue
            with contextlib.suppress(ValueError, RecursionError):
                message = json.loads(line)
                if isinstance(message, dict) and "method" not in message and ("result" in message or "error" in message):
                    with changed:
                        pending.pop(json.dumps(message.get("id")), None)

    def give_up(old, answer):
        """The connection OLD is replaced: each request it still has open is answered - the agent's initialize with
        ANSWER (the new instance's), the others with the error MCP_SWITCHED."""
        with changed:
            open_ones = [(key, ident) for key, (ident, sock) in pending.items() if sock is old]
            for key, _ in open_ones:
                del pending[key]
            init_key = state["init_key"]
        for key, ident in open_ones:
            if key == init_key and answer is not None:
                message = {**answer, "id": ident}
            else:
                message = {"jsonrpc": "2.0", "id": ident, "error": {"code": -32000, "message": MCP_SWITCHED}}
            write((json.dumps(message) + "\n").encode())

    quick, number = 0, 0
    try:
        while True:
            carried, began = False, time.monotonic()
            unheard()
            try:
                while data := state["sock"].recv(65536):
                    carried = True
                    hear(data)
                    write(data)
            except (ConnectionResetError, OSError):
                pass  # the server instance ended without reading everything
            lasted = time.monotonic() - began >= MCP_BRIDGE_QUICK_SECONDS
            quick = 0 if carried or lasted else quick + 1
            if input_ended.is_set() or state["initialize"] is None or quick >= MCP_BRIDGE_QUICK_ENDS:
                return 0
            number += 1
            answer = []
            replayed = mcp_bridge_replay(socket_path, state["initialize"], state["initialized"], number, answer)
            if replayed is None:
                return 0
            with changed:
                old, (state["sock"], rest) = state["sock"], replayed
                state["replayed"] = state["initialized"]
                changed.notify_all()
            old.close()
            if input_ended.is_set():  # (the end of the agent's input came while this one was made: it goes on to it)
                with contextlib.suppress(OSError):
                    state["sock"].shutdown(socket.SHUT_WR)
            if tail[0] != b"\n":  # a line the old server left half: the notice is a line of its own
                write(b"\n")
            write(MCP_TOOLS_CHANGED)
            give_up(old, answer[0] if answer else None)
            unheard()
            if rest:
                hear(rest)
                write(rest)
    finally:
        with changed:
            state["closed"] = True
            changed.notify_all()


def main(argv):
    if len(argv) == 3 and argv[1] == "--internal-mcp-bridge":
        return mcp_bridge(argv[2])
    print("usage: mcp_bridge.py --internal-mcp-bridge SOCKET", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
