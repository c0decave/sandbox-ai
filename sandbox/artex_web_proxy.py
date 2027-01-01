"""ARTEX's console through sandbox-ai's web interface (`sandbox-ai web serve`): a browser anywhere opens the console of
a start with --artex on any host, behind the web interface's own login - no SSH tunnel of the user's own.

ARTEX's console is a web application on its host's 127.0.0.1:PORT that wants to be the root of its origin (its pages
and its API at /). So each console gets a port of its own beside the service's (the same address, the same
certificate): https://NAME:PROXY/ is that console. Every connection to it is let through only with a live session of
the web interface (its cookie: cookies do not tell ports apart, so the browser sends it there too; it is taken out of
what goes on to ARTEX); without one it is refused. A console on another host is reached through an SSH forward the
service holds (the host's own SSH settings: its key, port and known hosts), one on this machine directly.

What goes on to the console: the request as it came, with Host, Origin and Referer as the console's own address (its
patches refuse other origins) and `Connection: close` (each request is checked on its own); a WebSocket is passed on
both ways until it ends. The standard library only; webui.py loads this file from beside it.
"""
import contextlib
import socket
import ssl
import subprocess
import threading
import time

HEAD_LIMIT = 64 << 10  # a request's head at most (its body is passed on as it comes)
HEAD_DEADLINE = 10  # seconds a connection has for its TLS handshake and its request's head, however slowly they come
MAX_CONNECTIONS = 64  # connections one console proxy serves at once (each a thread): one more is closed at once
CONNECT_TIMEOUT = 10  # seconds for the console (or its forward) to take a connection
FORWARD_WAIT = 15  # seconds an SSH forward may take to open its local port
IDLE = 8 * 3600  # a console proxy nobody used for this long is closed
PORT_TRIES = 16  # the ports after the service's own that are tried first (then any free one)
REFUSED = (b"HTTP/1.1 401 Unauthorized\r\nContent-Type: text/plain; charset=utf-8\r\nConnection: close\r\n"
           b"Cache-Control: no-store\r\n\r\nLog in to sandbox-ai's web interface first, then open the console from its "
           b"page Sessions (ARTEX console...).\n")
BAD = b"HTTP/1.1 400 Bad Request\r\nContent-Type: text/plain; charset=utf-8\r\nConnection: close\r\n\r\n"
OTHER_PAGE = (b"HTTP/1.1 403 Forbidden\r\nContent-Type: text/plain; charset=utf-8\r\nConnection: close\r\n"
              b"Cache-Control: no-store\r\n\r\nA request of another page: only the console's own page and a link "
              b"opened in the browser reach the console.\n")
GONE = (b"HTTP/1.1 502 Bad Gateway\r\nContent-Type: text/plain; charset=utf-8\r\nConnection: close\r\n\r\n"
        b"ARTEX's console does not answer (the session is paused or ended, or its forward ended): open it again from "
        b"sandbox-ai's page Sessions.\n")


def read_head(conn):
    """(head bytes up to and with the blank line, what came after it) of a request on CONN, or (None, b"")."""
    data = b""
    while b"\r\n\r\n" not in data:
        if len(data) > HEAD_LIMIT:
            return None, b""
        chunk = conn.recv(8192)
        if not chunk:
            return None, b""
        data += chunk
    head, _, rest = data.partition(b"\r\n\r\n")
    return head + b"\r\n\r\n", rest


def parse_head(head):
    """(request line, [(name, value)]) of HEAD, or None when it is no HTTP/1.x request."""
    try:
        lines = head.decode("latin-1").split("\r\n")
    except UnicodeDecodeError:
        return None
    line = lines[0]
    parts = line.split(" ")
    if len(parts) != 3 or not parts[2].startswith("HTTP/1.") or not parts[1].startswith("/"):
        return None
    headers = []
    for text in lines[1:]:
        if not text:
            continue
        name, sep, value = text.partition(":")
        if not sep or not name or name != name.strip():
            return None
        headers.append((name, value.strip()))
    return line, headers


def from_another_page(headers):
    """Whether the request of HEADERS ([(name, value)]) comes from another page than the console's own: its Origin is
    not https://HOST (the console's address as the browser named it), or the browser says it is another site's or
    origin's (Sec-Fetch-Site) and no navigation. Cookies do not tell ports apart, so another console's page (another
    sandbox's, beside this one) and every other page of this name carry the web interface's session; and the Origin
    goes on as the console's own (its own check of the origin sees none of this): a request of such a page acted on
    this console with the user's login (review 092 web r1). A link or the web interface's Open console - a
    navigation - still opens it."""
    found = {}
    for name, value in headers:
        found.setdefault(name.lower(), value.strip())
    host = found.get("host", "").lower()
    origin = found.get("origin")
    if origin is not None and (not host or origin.lower() != f"https://{host}"):
        return True
    site = found.get("sec-fetch-site", "").lower()
    opened = found.get("sec-fetch-mode", "").lower() == "navigate" and \
        found.get("sec-fetch-dest", "document").lower() == "document"  # (a frame of another page: refused)
    return bool(site) and site not in ("same-origin", "none") and not opened


def without_cookie(value, name):
    """The Cookie header VALUE without the cookie NAME (the web interface's session: never ARTEX's to see)."""
    kept = [part.strip() for part in value.split(";") if part.strip() and part.strip().partition("=")[0] != name]
    return "; ".join(kept)


def upstream_head(line, headers, console_port, cookie_name):
    """The head that goes on to the console on 127.0.0.1:CONSOLE_PORT: its own Host, Origin and Referer, the session
    cookie taken out, Connection: close unless it is a WebSocket's upgrade."""
    own = f"127.0.0.1:{console_port}"
    upgrade = any(n.lower() == "upgrade" and v.lower() == "websocket" for n, v in headers)
    out = [line]
    for name, value in headers:
        low = name.lower()
        if low in ("host", "connection", "keep-alive", "proxy-connection", "x-forwarded-for", "forwarded"):
            continue
        if low == "origin":
            value = f"http://{own}"
        elif low == "referer":
            path = value.split("://", 1)[-1]
            value = f"http://{own}" + (path[path.index("/"):] if "/" in path else "/")
        elif low == "cookie":
            value = without_cookie(value, cookie_name)
            if not value:
                continue
        out.append(f"{name}: {value}")
    out.append(f"Host: {own}")
    out.append("Connection: Upgrade" if upgrade else "Connection: close")
    return ("\r\n".join(out) + "\r\n\r\n").encode("latin-1")


def cut_off(sock):
    """SOCK's connection ended (the plain socket's shutdown: whatever read waits on it ends)."""
    with contextlib.suppress(OSError):
        socket.socket.shutdown(sock, socket.SHUT_RDWR)


def pipe(a, b):
    """Bytes from A to B and from B to A until either side ends."""
    def one(src, dst):
        try:
            while True:
                data = src.recv(65536)
                if not data:
                    break
                dst.sendall(data)
        except OSError:
            pass
        finally:
            for sock, how in ((dst, socket.SHUT_WR), (src, socket.SHUT_RD)):
                with contextlib.suppress(OSError):
                    sock.shutdown(how)
    back = threading.Thread(target=one, args=(b, a), daemon=True)
    back.start()
    one(a, b)
    back.join(timeout=3600)


class ConsoleProxy:
    """One console: a listener on (BIND, port) whose connections, each with a live session (ALLOWED(headers)), go on
    to 127.0.0.1:UPSTREAM (the console itself, or its forward), the console's own port CONSOLE_PORT named to it."""

    def __init__(self, bind, ports, context, allowed, upstream, console_port, cookie_name, forward=None,
                 family=socket.AF_INET):
        self.allowed, self.upstream, self.console_port, self.cookie_name = allowed, upstream, console_port, cookie_name
        self.forward, self.context, self.used, self.closed = forward, context, time.monotonic(), False
        self.places = threading.BoundedSemaphore(MAX_CONNECTIONS)
        self.listener = socket.socket(family, socket.SOCK_STREAM)
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        for port in ports:
            try:
                self.listener.bind((bind, port))
                break
            except OSError:
                continue
        else:
            self.listener.close()
            raise OSError("no free port for the console beside the service")
        self.listener.listen(32)
        self.port = self.listener.getsockname()[1]
        self.thread = threading.Thread(target=self.accept, daemon=True)
        self.thread.start()

    def alive(self):
        return not self.closed and (self.forward is None or self.forward.poll() is None)

    def accept(self):
        while not self.closed:
            try:
                conn, _ = self.listener.accept()
            except OSError:
                return
            if not self.places.acquire(blocking=False):  # (every place taken: closed at once, no thread)
                with contextlib.suppress(OSError):
                    conn.close()
                continue
            try:
                threading.Thread(target=self.serve, args=(conn,), daemon=True).start()
            except RuntimeError:
                self.places.release()
                with contextlib.suppress(OSError):
                    conn.close()

    def serve(self, raw):
        conn = None
        # The handshake and the head within HEAD_DEADLINE in all: a per-read timeout alone let a client that sends a
        # byte now and then hold its place without end.
        # (the TLS socket once there: the plain one is detached from its descriptor by wrap_socket)
        held = [raw]
        cut = threading.Timer(HEAD_DEADLINE, lambda: cut_off(held[0]))
        cut.daemon = True
        try:
            raw.settimeout(30)
            cut.start()
            conn = self.context.wrap_socket(raw, server_side=True) if self.context else raw
            held[0] = conn
            head, rest = read_head(conn)
            cut.cancel()
            parsed = parse_head(head) if head else None
            if parsed is None:
                conn.sendall(BAD)
                return
            line, headers = parsed
            if not self.allowed({name: value for name, value in headers}):
                conn.sendall(REFUSED)
                return
            if from_another_page(headers):
                conn.sendall(OTHER_PAGE)
                return
            self.used = time.monotonic()
            try:
                up = socket.create_connection(("127.0.0.1", self.upstream), timeout=CONNECT_TIMEOUT)
            except OSError:
                conn.sendall(GONE)
                return
            with up:
                up.settimeout(None)
                conn.settimeout(None)
                up.sendall(upstream_head(line, headers, self.console_port, self.cookie_name) + rest)
                pipe(conn, up)
        except (OSError, ssl.SSLError, ValueError):
            pass
        finally:
            cut.cancel()
            with contextlib.suppress(OSError):
                (conn or raw).close()
            self.places.release()

    def close(self):
        self.closed = True
        with contextlib.suppress(OSError):  # (a closed socket alone does not wake accept())
            self.listener.shutdown(socket.SHUT_RDWR)
        with contextlib.suppress(OSError):
            self.listener.close()
        if self.thread is not threading.current_thread():
            self.thread.join(timeout=5)
        if self.forward is not None and self.forward.poll() is None:
            self.forward.terminate()
            with contextlib.suppress(subprocess.TimeoutExpired):
                self.forward.wait(timeout=5)


def free_port():
    probe = socket.socket()
    try:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]
    finally:
        probe.close()


def wait_open(port, process, seconds=FORWARD_WAIT, clock=time.monotonic, sleep=time.sleep):
    """Whether 127.0.0.1:PORT takes a connection within SECONDS while PROCESS (the forward) runs."""
    end = clock() + seconds
    while clock() < end:
        if process.poll() is not None:
            return False
        with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
        sleep(0.2)
    return False


class Proxies:
    """The console proxies of a running service: BIND and MAIN_PORT (the service's own address), CONTEXT (its TLS),
    ALLOWED(headers) (a live session), FORWARD_ARGV(host, local_port, console_port) (the SSH forward's command line
    for another host), LOCAL (this machine's host name)."""

    def __init__(self, bind, main_port, context, allowed, forward_argv, cookie_name, local="local",
                 family=socket.AF_INET, popen=subprocess.Popen):
        self.bind, self.main_port, self.context, self.allowed = bind, main_port, context, allowed
        self.forward_argv, self.cookie_name, self.local, self.family, self.popen = (
            forward_argv, cookie_name, local, family, popen)
        self.lock, self.open_ = threading.Lock(), {}

    def open(self, host, name, console_port):
        """The port of the proxy for the console of start NAME on HOST at its 127.0.0.1:CONSOLE_PORT: the one open
        already (alive, the same console), else a new one. ValueError when its forward does not open."""
        with self.lock:
            self.prune()
            found = self.open_.get((host, name))
            if found is not None and found.alive() and found.console_port == console_port:
                found.used = time.monotonic()
                return found.port
            if found is not None:
                found.close()
            forward, upstream = None, console_port
            if host != self.local:
                upstream = free_port()
                forward = self.popen(self.forward_argv(host, upstream, console_port), stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                if not wait_open(upstream, forward):
                    said = ""
                    if forward.poll() is None:
                        forward.terminate()
                    with contextlib.suppress(Exception):
                        said = forward.communicate(timeout=5)[1].decode("utf-8", "replace").strip()[-300:]
                    raise ValueError(f"the forward to {host}'s console did not open" + (f": {said}" if said else ""))
            ports = [*(self.main_port + i for i in range(1, PORT_TRIES + 1) if self.main_port + i < 65536), 0]
            try:
                proxy = ConsoleProxy(self.bind, ports, self.context, self.allowed, upstream, console_port,
                                     self.cookie_name, forward, self.family)
            except OSError:
                if forward is not None:
                    forward.terminate()
                raise
            self.open_[(host, name)] = proxy
            return proxy.port

    def prune(self, now=None):
        now = time.monotonic() if now is None else now
        for key, proxy in list(self.open_.items()):
            if not proxy.alive() or now - proxy.used > IDLE:
                proxy.close()
                del self.open_[key]

    def close_all(self):
        with self.lock:
            for proxy in self.open_.values():
                proxy.close()
            self.open_.clear()
