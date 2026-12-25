"""A listener is never closed while a thread still waits in accept() on it (2026-12-21, core suite of 0.2.86).

The failure: test_login_keepalive's token server (FakeOAuth) lost the token request of its test to the accept loop of
a relay a test of test_llm_loops had closed minutes before, the test failed, and the server's own thread - woken for
that request - waited in accept() for good: the fixture's shutdown() held the whole run for 43 minutes.

Why: the relay's helper closed its listener while the proxy's accept loop was blocked in accept() on it. That thread
stays blocked on the old socket. When a signal without a handler reaches it - the SIGCHLD of a child that ends while
the other threads block it (CPython blocks every signal around its vfork, and the launcher's main() starts many
children) - Linux restarts the accept() with its old arguments: the same descriptor NUMBER, by then FakeOAuth's
listening socket. So ProxyServer.close([listener]) ends its accept loops before it returns (the listener may then be
closed), an accept loop ends once its listener is closed, the tests' helpers stop a server before they close its
listener (conftest.py fails a test that leaves a thread in accept() on a closed socket), and a socketserver's
shutdown() in the tests fails after a while instead of waiting for ever (tests/socket_guard.py)."""
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time

import pytest

import socket_guard

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("sandbox_runtime_accept_after_close", "sandbox/runtime.py")


def listening():
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    return listener


def accept_loops(server):
    return [thread for thread in threading.enumerate() if getattr(thread, "_target", None) == server.accept_loop]


def test_close_returns_once_the_accept_loops_of_its_listeners_ended(tmp_path):
    """The listeners may be closed right after close(): no accept loop is left that could still wait on them (before:
    each loop slept 0.1 s after its accept() failed, and close() returned at once)."""
    server = rt.ProxyServer({"allow": {}}, os.open(os.devnull, os.O_WRONLY), run_dir=tmp_path)
    listeners = [listening(), listening()]
    server.serve(listeners)
    time.sleep(0.1)  # (both loops in accept())
    started = [thread for _, thread in server.accepting]
    assert len(started) == 2 and all(thread.is_alive() for thread in started)
    server.close(listeners)
    assert not any(thread.is_alive() for thread in started)
    assert server.accepting == []
    for listener in listeners:
        listener.close()


def test_an_accept_loop_ends_once_its_listener_is_closed(tmp_path):
    """A closed listener never accepts again: its loop ends (before: it tried again every 0.1 s for ever)."""
    server = rt.ProxyServer({"allow": {}}, os.open(os.devnull, os.O_WRONLY), run_dir=tmp_path)
    listener = listening()
    listener.close()
    thread = threading.Thread(target=server.accept_loop, args=(listener,), daemon=True)
    thread.start()
    thread.join(2)
    alive = thread.is_alive()
    server.stopped.set()
    assert not alive


# The kernel's side, in a process of its own (a thread left in accept() would take the connections of this run's next
# servers): only the proxy's accept loop takes SIGCHLD, as when every other thread blocks it.
SCENARIO = r"""
import importlib.util, json, os, pathlib, signal, socket, subprocess, sys, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
root, how, run_dir = sys.argv[1:4]
sys.path.insert(0, os.path.join(root, "tests"))
import socket_guard
spec = importlib.util.spec_from_file_location("rt", os.path.join(root, "sandbox", "runtime.py"))
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)
signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGCHLD})  # (every thread started from here on blocks it too)

taken = []


class Server(rt.ProxyServer):
    def accept_loop(self, listener):
        signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGCHLD})
        return super().accept_loop(listener)

    def take_slot(self, client):  # (what it accepted, where: the listener's address, or another's)
        taken.append(list(client.getsockname()))
        client.close()


class Answer(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *args):
        pass


server = Server({"allow": {}}, os.open(os.devnull, os.O_WRONLY), run_dir=pathlib.Path(run_dir))
listener = socket.socket()
listener.bind(("127.0.0.1", 0))
listener.listen()
server.serve([listener])
time.sleep(0.3)  # (its accept loop waits in accept())
number = listener.fileno()
if how == "stopped first":
    server.close([listener])
listener.close()
httpd = ThreadingHTTPServer(("127.0.0.1", 0), Answer)  # the next server: the lowest free number, the listener's
left = sorted(thread.name for thread in socket_guard.accept_on_closed())
child = subprocess.Popen(["true"])
os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)  # (it ended: its SIGCHLD is out)
time.sleep(0.3)
first = socket.create_connection(httpd.server_address, timeout=5)  # (the new server does not accept yet)
time.sleep(0.5)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
try:
    with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_address[1]}/", timeout=5) as response:
        answer = response.read().decode()
except Exception as exc:
    answer = type(exc).__name__
child.wait()
print(json.dumps({"same_number": httpd.fileno() == number, "left": left, "answer": answer,
                  "taken": list(httpd.server_address) in taken}), flush=True)
os._exit(0)  # (the server's thread may wait in accept() for good: the failure shown)
"""


def scenario(how, tmp_path):
    done = subprocess.run([sys.executable, "-c", SCENARIO, str(ROOT), how, str(tmp_path)], capture_output=True,
                          text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.splitlines()[-1])


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the kernel's restart of accept() shown is Linux's")
def test_a_listener_closed_under_its_accept_loop_takes_the_next_servers_connections(tmp_path):
    """The failure itself (what the tests' helpers did): a connection to the next server is accepted by the old accept
    loop, and the guard of conftest.py sees that thread in accept() on a closed socket."""
    result = scenario("closed only", tmp_path)
    assert result["same_number"], result
    # (Python 3.9 names the thread "Thread-1", later ones "Thread-1 (accept_loop)")
    assert result["left"] in (["Thread-1 (accept_loop)"], ["Thread-1"]) and result["taken"], result


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the kernel's restart of accept() shown is Linux's")
def test_a_proxy_stopped_before_its_listener_is_closed_leaves_the_next_server_its_connections(tmp_path):
    """server.close([listener]), then listener.close(): no thread is in accept() on the closed listener any more (before:
    close() returned with the loop still in accept() - on Linux about to wake, on macOS, whose shutdown() does not wake
    it, for good), and the next server gets its connections."""
    result = scenario("stopped first", tmp_path)
    assert result == {"same_number": True, "left": [], "answer": "ok", "taken": False}, result


def test_close_listener_lets_a_thread_waiting_in_accept_go_first():
    """socket_guard.close_listener (the tests' own accept loops): shut down, the thread is out of accept(), closed."""
    listener = listening()
    errors = []

    def wait():
        try:
            listener.accept()
        except OSError as exc:
            errors.append(exc)
    thread = threading.Thread(target=wait, daemon=True)
    thread.start()
    deadline = time.monotonic() + 5
    while not socket_guard.accepting_on(listener) and time.monotonic() < deadline:
        time.sleep(0.01)
    socket_guard.close_listener(listener)
    thread.join(5)
    assert not thread.is_alive() and errors and listener.fileno() == -1
    assert socket_guard.accept_on_closed([thread]) == {}


def test_a_servers_shutdown_fails_instead_of_waiting_for_ever(monkeypatch):
    """The 43 minutes: socketserver's shutdown() waits for serve_forever(), whose thread hung in accept(). In the tests
    it gives up after SHUTDOWN_WAIT seconds and fails saying where that thread is."""
    import http.server
    monkeypatch.setattr(socket_guard, "SHUTDOWN_WAIT", 0.5)
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)
    release, waiting = threading.Event(), threading.Event()
    real = httpd.get_request

    def stuck():  # (as accept() for a connection another thread took)
        waiting.set()
        release.wait(10)
        return real()
    httpd.get_request = stuck
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    socket.create_connection(httpd.server_address, timeout=5).close()
    assert waiting.wait(5)
    started = time.monotonic()
    with pytest.raises(AssertionError, match=r"shutdown\(\) waited") as failed:
        httpd.shutdown()
    assert time.monotonic() - started < 5
    assert "stuck" in str(failed.value)  # (where the serving thread was)
    release.set()
    thread.join(5)
    httpd.server_close()
    assert not thread.is_alive()
