"""Guards of the test process against threads left on sockets (loaded by conftest.py).

1. accept_on_closed(): the threads that wait in accept() on a socket that was closed meanwhile (a test closed a
   listener while a server's thread still accepted on it). Such a thread is no harmless leftover: it stays blocked on
   the old socket, and when a signal without a handler reaches it (the SIGCHLD of a child that ends while the other
   threads block it - CPython blocks every signal around its vfork), the kernel restarts that accept() on the same
   descriptor NUMBER - by then another socket's, often a later test's server: the thread takes that server's
   connections. 2026-12-21 (core suite of 0.2.86): a relay closed this way in test_llm_loops took the token request
   of test_login_keepalive's FakeOAuth server, the test failed, and the server's own thread - woken for that request
   - waited in accept() for good. A test stops a server's accept loop before it closes the listener (ProxyServer:
   server.close([listener]); a loop of its own: listener.shutdown(socket.SHUT_RDWR), then join its thread).

2. bounded_shutdown(): socketserver's shutdown() waits for serve_forever() to end, for ever when its thread hangs (as
   above: in accept() for a connection another thread took) - the fixture's teardown then held the whole run for 43
   minutes. Here it waits at most SHUTDOWN_WAIT seconds, wakes the thread with a connection of its own, and fails
   saying where the thread was.

3. guarded_close(): the tests' own servers (a thread of the test in accept() on a listener, about a hundred of them)
   close their listener as a test ends, mostly while that thread still waits - the pattern of 1. A listening socket
   closed from a test's code is shut down first (the accept() returns, one called later fails at once) and closed
   once no other thread is in accept() on it. Closes from the product's code are left as they are: a thread they
   leave behind fails the test (conftest.py: no_thread_accepts_on_a_closed_socket)."""
import contextlib
import socket
import socketserver
import sys
import threading
import time

# The guard's own clock: a test may patch time.monotonic / time.sleep (an iterator of times) - the guard, which
# runs in that test's teardown, must not consume it.
_monotonic, _sleep = time.monotonic, time.sleep
import traceback

SHUTDOWN_WAIT = 30.0  # seconds a server's shutdown() waits for its serve_forever() before the test fails
_real_shutdown = socketserver.BaseServer.shutdown
_real_close = socket.socket.close
TESTS = __file__.rsplit("/", 1)[0] + "/"


def accept_on_closed(threads=None):
    """{thread: where it is} of the THREADS (default: all) waiting in, or about to repeat, an accept() on a closed
    socket: socket.accept() with a closed self, or ProxyServer.accept_loop with a closed listener and not stopped."""
    frames = sys._current_frames()
    found = {}
    for thread in threads if threads is not None else threading.enumerate():
        frame = frames.get(thread.ident)
        while frame is not None:
            code, local = frame.f_code, frame.f_locals
            sock = None
            if code.co_name == "accept" and code.co_filename.endswith("socket.py"):
                sock = local.get("self")
            elif code.co_name == "accept_loop":
                sock = local.get("listener")
                stopped = local.get("stopped")
                if stopped is not None and getattr(stopped, "is_set", lambda: False)():
                    sock = None  # (stopped: it ends without another accept)
            if isinstance(sock, socket.socket) and sock.fileno() < 0:
                found[thread] = "".join(traceback.format_stack(frames.get(thread.ident), limit=6))
                break
            frame = frame.f_back
    return found


def left_on_closed_sockets(before, wait=2.0):
    """Threads started since BEFORE (a set of threads) that still wait in accept() on a closed socket after WAIT
    seconds (a loop that was told to stop may need a moment), with where each is."""
    deadline = _monotonic() + wait
    while True:
        found = accept_on_closed([thread for thread in threading.enumerate() if thread not in before])
        if not found or _monotonic() >= deadline:
            return found
        _sleep(0.05)


def accepting_on(listener):
    """The threads (but this one) waiting in accept() on LISTENER (a socket.socket)."""
    frames = sys._current_frames()
    found = []
    for thread in threading.enumerate():
        if thread is threading.current_thread():
            continue
        frame = frames.get(thread.ident)
        while frame is not None:
            if (frame.f_code.co_name == "accept" and frame.f_code.co_filename.endswith("socket.py")
                    and frame.f_locals.get("self") is listener):
                found.append(thread)
                break
            frame = frame.f_back
    return found


def close_listener(listener, wait=5.0):
    """Close LISTENER, a listening socket a thread of the test may wait in accept() on: shut it down first (an
    accept() blocked on it returns, one called later fails at once), wait for no thread to be in accept() on it
    any more, then close it - a thread blocked on a socket that is closed under it takes the connections of the
    next socket with that descriptor number (see above)."""
    with contextlib.suppress(OSError):
        listener.shutdown(socket.SHUT_RDWR)
    deadline = _monotonic() + wait
    while accepting_on(listener) and _monotonic() < deadline:
        _sleep(0.01)
    listener.close()


def serving_thread(server):
    """The thread running SERVER's serve_forever(), or None."""
    frames = sys._current_frames()
    for thread in threading.enumerate():
        frame = frames.get(thread.ident)
        while frame is not None:
            if frame.f_code.co_name == "serve_forever" and frame.f_locals.get("self") is server:
                return thread
            frame = frame.f_back
    return None


def bounded_shutdown(self, wait=None):
    """socketserver.BaseServer.shutdown(), waiting at most WAIT (SHUTDOWN_WAIT) seconds for serve_forever() to end;
    AssertionError, with the serving thread's stack, when it does not."""
    shut_down = getattr(self, "_BaseServer__is_shut_down", None)
    if shut_down is None:  # (another socketserver than the one this was written against)
        return _real_shutdown(self)
    self._BaseServer__shutdown_request = True
    if shut_down.wait(SHUTDOWN_WAIT if wait is None else wait):
        return
    thread = serving_thread(self)
    where = "".join(traceback.format_stack(sys._current_frames().get(thread.ident), limit=8)) if thread else "?"
    # A connection of its own lets a thread that waits in accept() go on and see the shutdown (it does not stay).
    address = getattr(self, "server_address", None)
    if getattr(self, "address_family", None) in (socket.AF_INET, socket.AF_INET6) and address:
        try:
            with socket.create_connection(address[:2], timeout=1):
                pass
        except OSError:
            pass
        shut_down.wait(2)
    raise AssertionError(
        f"{type(self).__name__} at {address}: shutdown() waited {SHUTDOWN_WAIT if wait is None else wait:.0f} s for "
        "serve_forever() to end - its thread hangs (in accept(): another thread took the connection it was woken "
        "for, e.g. an accept loop on a listener a test closed while it ran - see tests/socket_guard.py). Where it "
        f"was:\n{where}")


def from_tests(frame):
    """Whether FRAME's code - the first frame outside the socket and contextlib modules - is the tests'."""
    while frame is not None and frame.f_code.co_filename.endswith(("/socket.py", "/contextlib.py")):
        frame = frame.f_back
    return frame is not None and frame.f_code.co_filename.startswith(TESTS)


def guarded_close(self):
    """socket.socket.close(); a listening socket closed from the tests' code with another thread in accept() on it is
    shut down first and closed once that thread is out of accept() (3. above)."""
    try:
        listening = self.fileno() >= 0 and self.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN)
    except OSError:
        listening = False
    if listening and from_tests(sys._getframe(1)) and accepting_on(self):
        with contextlib.suppress(OSError):
            self.shutdown(socket.SHUT_RDWR)
        deadline = _monotonic() + 5
        while accepting_on(self) and _monotonic() < deadline:
            _sleep(0.01)
    return _real_close(self)


def install():
    socketserver.BaseServer.shutdown = bounded_shutdown
    socket.socket.close = guarded_close
