# Part 0 of sandbox/runtime.py: runtime.py runs it in its own namespace (run_part), first of its parts, so that the
# names are the ones of runtime.py - and a program of its own: the terminal's two relays (attach, shell), which run
# for the life of every session, start from this file alone (TERMINAL_RELAY_PATH; tmux_command). Python compiles the
# script it is started with at every start, and in a sandbox runtime.py's parts are compiled from their source
# (part_code): with all of them each relay took 0.3 s of CPU and held 36 MiB for the session's life; from this file
# a tenth of that and a third (tests/test_perf_091_sandbox.py). So this part needs nothing of the others: the
# relays, the clients of attach and shell and their helpers (LazyRegex, the sockets, wait_ready), standard library
# only, its own imports.
import collections
import contextlib
import ctypes
import errno
import fcntl
import json
import math
import os
import re
import select
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import termios
import threading
import time
from pathlib import Path

TERMINAL_RELAY_FILE = "runtime_00_terminal_relay.py"
TERMINAL_RELAY_PATH = f"/sandbox/{TERMINAL_RELAY_FILE}"  # where the agent's sandbox has it (beside runtime.py)


class LazyRegex:
    """re.compile(PATTERN, FLAGS), done at the pattern's first use instead of at import: this file holds about a hundred
    patterns, and compiling them took 12 ms of every process that loads it (the launcher, every command that reads its
    helpers); most processes use a few. Used as a compiled pattern is: match, search, fullmatch, sub, subn, split,
    findall, finditer, pattern, flags, groups and groupindex; the first of them compiles it (re's own cache makes a
    second compile of the same text cheap) and puts the real pattern's methods in this object, so that the next use
    costs what a compiled pattern's does. A pattern that does not compile fails at its first use, not at import
    (tests/test_performance_round3.py compiles every one)."""

    _METHODS = ("match", "search", "fullmatch", "sub", "subn", "split", "findall", "finditer")

    def __init__(self, pattern, flags=0):
        self._source, self._flags = pattern, flags

    def compiled(self):
        """The real pattern (compiled now when it was not)."""
        found = self.__dict__.get("_real")
        if found is None:
            found = re.compile(self._source, self._flags)
            self.__dict__.update({name: getattr(found, name) for name in self._METHODS},
                                 pattern=found.pattern, flags=found.flags, groups=found.groups,
                                 groupindex=found.groupindex, _real=found)
        return found

    def __getattr__(self, name):
        if name.startswith("_") or name == "compiled":  # (a copy or a pickle looks for __deepcopy__ before __init__ ran)
            raise AttributeError(name)
        return getattr(self.compiled(), name)

    def __repr__(self):
        return f"LazyRegex({self._source!r}, {self._flags!r})"


# Connections served at once by a relay (security review SAI-12): each attach is a thread, a pty and a tmux client,
# each shell a thread and a command's process group - every process of the sandbox may connect, and all of them count
# against the run's process limit, which the supervisor and the proxy share. More are refused before anything is
# allocated for them.
RELAY_AT_ONCE = {"attach": 16, "shell": 32}


PROC_FD = "/proc/self/fd"


def bind_long(server, path):
    """Bind SERVER to PATH, whose name is too long for a socket (107 bytes on Linux, 104 on macOS): through the
    directory's descriptor under /proc on Linux, else (macOS) through a short link to the directory made for the
    moment in the temporary folder."""
    path = Path(path)
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        if os.path.isdir(PROC_FD):
            server.bind(f"{PROC_FD}/{directory}/{path.name}")
            return
    finally:
        os.close(directory)
    links = tempfile.mkdtemp(prefix="sai-", dir=tempfile.gettempdir())
    try:
        os.symlink(path.parent, os.path.join(links, "d"))
        server.bind(os.path.join(links, "d", path.name))
    finally:
        shutil.rmtree(links, ignore_errors=True)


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


def listen_unix(socket_path):
    """Listening Unix socket that appears under its name only once it accepts."""
    path = Path(socket_path)
    # bind() creates the file before listen(); a client waiting for the file
    # would otherwise be refused in between.
    staging = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}")
    staging.unlink(missing_ok=True)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        if len(str(staging)) <= 100:
            server.bind(str(staging))
        else:
            bind_long(server, staging)
        server.listen(16)
    except BaseException:
        server.close()
        raise
    os.replace(staging, path)
    return server


# What an accept() may meet while its listener is fine: no descriptor to be had (EMFILE: this process's, ENFILE: the
# system's), no memory or buffers for one more, a connection gone before it was taken. The loop waits a moment and
# goes on; any other error (the listener closed) ends it.
ACCEPT_TRANSIENT = frozenset({errno.EMFILE, errno.ENFILE, errno.ENOBUFS, errno.ENOMEM, errno.ECONNABORTED,
                              errno.EPROTO})


def accept_transient(exc, pause=0.1, sleep=time.sleep):
    """True, after PAUSE seconds (no busy loop), when EXC - an accept()'s OSError - is one of ACCEPT_TRANSIENT and the
    loop should go on; False when it should end (the listener closed or broken, a timeout: not this one's to judge).
    The accept loops of the supervisor and the relays ended at the first EMFILE for good: the run's control socket
    (net allow, approvals, workspace add), the agent's hooks, a host port's relay, the terminal's relay."""
    if isinstance(exc, OSError) and not isinstance(exc, socket.timeout) and exc.errno in ACCEPT_TRANSIENT:
        sleep(pause)
        return True
    return False


def read_frames(buffer):
    """Complete frames from BUFFER and the unconsumed remainder."""
    frames = []
    while len(buffer) >= 5:
        size = struct.unpack("!I", buffer[1:5])[0]
        if len(buffer) < 5 + size:
            break
        frames.append((buffer[:1], buffer[5:5 + size]))
        buffer = buffer[5 + size:]
    return frames, buffer


def not_dumpable(libc=None):
    """PR_SET_DUMPABLE 0 for this process: a process of the same user - the agent's - cannot open /proc/PID/fd/N, environ
    or mem of it (without CAP_SYS_PTRACE, which it has not), so it cannot write into the pipes this process holds to the
    supervisor (system lines of the log and the notes: "agent-sandbox: ..." forged) nor read its memory. True when set."""
    try:
        return (libc or ctypes.CDLL(None, use_errno=True)).prctl(4, 0, 0, 0, 0) == 0
    except (OSError, AttributeError):
        return False


def attach_relay(socket_path, command):
    """Inside the sandbox: run COMMAND (tmux attach) on its own pty per connection."""
    not_dumpable()  # (what it runs is not: exec makes a process dumpable again)
    return serve_relay(socket_path, relay_terminal, command, at_once=RELAY_AT_ONCE["attach"])


def relay_listener(socket_path):
    """The listening socket of a relay: SOCKET_PATH "fd:N" is the descriptor N the guard inherited from the supervisor
    (take_relays: the socket lies where no process of the sandbox can replace it), else a path it is bound to here."""
    found = re.fullmatch(r"fd:([0-9]{1,6})", str(socket_path))
    if not found:
        return listen_unix(socket_path)
    fd = int(found.group(1))
    if not stat.S_ISSOCK(os.fstat(fd).st_mode):
        raise OSError(errno.ENOTSOCK, f"descriptor {fd} is no socket")
    os.set_inheritable(fd, False)  # never a command's (a tmux client, a shell): only this relay accepts on it
    return socket.socket(fileno=fd)


def serve_relay(socket_path, handler, *args, at_once=None):
    """Accept connections on SOCKET_PATH (relay_listener) for ever: HANDLER(connection, *ARGS) in a thread of its own
    per connection, AT_ONCE of them at most (None: no limit) - one more is closed at once, before a thread, a pty or
    a process is made for it."""
    server = relay_listener(socket_path)
    slots = threading.BoundedSemaphore(at_once) if at_once else None

    def serve(connection):
        try:
            handler(connection, *args)
        finally:
            if slots is not None:
                slots.release()
    while True:
        try:
            connection, _ = server.accept()
        except OSError as exc:
            if accept_transient(exc):
                continue
            raise
        if slots is not None and not slots.acquire(blocking=False):
            connection.close()  # too many at once: this one is refused (the client sees the relay close)
            continue
        try:
            threading.Thread(target=serve, args=(connection,), daemon=True).start()
        except RuntimeError:  # no thread to be had (the sandbox's process limit): this attachment only
            if slots is not None:
                slots.release()
            connection.close()
            time.sleep(0.1)


def wait_ready(read, write=(), timeout=None):
    """select.select(READ, WRITE, [], TIMEOUT)[:2] for descriptors of any number: select() refuses those of 1024
    and above (FD_SETSIZE) with ValueError, which a busy proxy reaches (four descriptors per connection: both sides
    and their duplicates for the kill switch), so that from then on every new connection failed. A peer's end, an
    error or a closed descriptor counts as readable, as with select(): the next recv() tells which."""
    poller, wanted = select.poll(), {}
    for objects, mask in ((read, select.POLLIN | select.POLLPRI), (write, select.POLLOUT)):
        for item in objects:
            fd = item if isinstance(item, int) else item.fileno()
            if fd < 0:
                raise ValueError("file descriptor cannot be a negative integer")
            wanted.setdefault(fd, [0, []])
            wanted[fd][0] |= mask
            wanted[fd][1].append((item, mask))
    for fd, (mask, _) in wanted.items():
        poller.register(fd, mask)
    milliseconds = None if timeout is None else max(0, math.ceil(timeout * 1000))
    readable, writable = [], []
    for fd, events in poller.poll(milliseconds):
        broken = events & (select.POLLHUP | select.POLLERR | select.POLLNVAL)
        for item, mask in wanted.get(fd, (0, ()))[1]:
            if mask & select.POLLOUT:
                if events & select.POLLOUT or broken:
                    writable.append(item)
            elif events & (select.POLLIN | select.POLLPRI) or broken:
                readable.append(item)
    return readable, writable


# --- the terminal's output: whole frames ---------------------------------------------------------------------------
#
# A full-screen interface redraws by erasing its rows and writing them again (Ink: Qwen Code, Gemini CLI, Claude
# Code). tmux 3.3 (Debian 12's, in the images) passes such a frame on in pieces, one per read of the pane (4 KiB),
# and does not hold them for the application's synchronized update (DEC mode 2026; tmux 3.7 does): a terminal that
# paints between two pieces shows rows erased and not yet written again - the flicker. The relay therefore sends the
# tmux client's output in bursts - until it has been quiet for TERMINAL_QUIET, at most TERMINAL_HOLD after its first
# byte, or TERMINAL_BURST bytes - each burst one synchronized update, so that a terminal with the mode (xterm.js in
# the app, kitty, WezTerm, foot, Ghostty, iTerm2, Windows Terminal, Alacritty ...) paints it whole; terminals without
# it ignore the mode. The stream's own updates (tmux's, from its terminal-overrides) are merged into the bursts'.
# A burst ends only between sequences and characters: the rest of an unfinished one goes with the next burst.

SYNC_BEGIN, SYNC_END = b"\x1b[?2026h", b"\x1b[?2026l"
SYNC_MARK = LazyRegex(rb"\x1b\[\?2026([hl])")
CSI_FINAL = LazyRegex(rb"[\x40-\x7e]")
ESC_FINAL = LazyRegex(rb"[\x30-\x7e]")
TERMINAL_QUIET = 0.005  # s without output: the frame is complete (tmux's pieces of one follow within 1-3 ms)
TERMINAL_HOLD = 0.025  # s at most from a burst's first byte (steady output still flows, 40 bursts a second)
TERMINAL_BURST = 256 << 10  # bytes at most in one burst
TERMINAL_RAW = 1 << 20  # bytes of a sequence that never ends: sent as they are, and no burst is wrapped after them


def sequence_end(data, start):
    """Whether the escape sequence at START (an ESC, the last one in DATA) is complete in DATA."""
    if start + 1 >= len(data):
        return False
    kind = data[start + 1]
    if kind == 0x5B:  # CSI: parameters and intermediates, then a final byte
        return CSI_FINAL.search(data, start + 2) is not None
    if kind == 0x5D:  # OSC: no ESC follows (this is the last), so only BEL can end it here
        return data.find(b"\x07", start + 2) >= 0
    if kind in b"P_^X":  # DCS, APC, PM, SOS: end with ESC \ only
        return False
    if 0x20 <= kind <= 0x2F:  # intermediates (ESC ( B), then a final byte
        return ESC_FINAL.search(data, start + 2) is not None
    return True  # ESC and its final byte


def safe_cut(data):
    """How much of DATA ends outside every escape sequence and UTF-8 character; the rest is still coming."""
    end = len(data)
    last = data.rfind(b"\x1b")
    if last >= 0 and not sequence_end(data, last):
        end = last
    start = end
    while start > 0 and end - start < 3 and 0x80 <= data[start - 1] < 0xC0:
        start -= 1
    if start > 0 and data[start - 1] >= 0xC0:
        lead = data[start - 1]
        if end - start + 1 < (2 if lead < 0xE0 else 3 if lead < 0xF0 else 4):
            end = start - 1
    return end


class TerminalBursts:
    """The tmux client's output gathered into bursts (above): add() what was read, due() is the seconds until the
    burst goes (None: nothing waits), take() the bytes to send then, finish() the rest at the end."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.pending = bytearray()
        self.first = self.last = 0.0
        self.inner = False  # the stream's own synchronized update is open: the burst's stays open with it
        self.stuck = False  # all that waits is an unfinished sequence: it waits for more output
        self.wrap = True

    def add(self, data):
        now = self.clock()
        if not self.pending:
            self.first = now
        self.pending += data
        self.last, self.stuck = now, False

    def due(self):
        if not self.pending:
            return None
        if len(self.pending) >= TERMINAL_BURST and not self.stuck:
            return 0
        deadline = self.last + TERMINAL_HOLD if self.stuck else min(self.last + TERMINAL_QUIET,
                                                                      self.first + TERMINAL_HOLD)
        return max(0, deadline - self.clock()) if len(self.pending) < TERMINAL_RAW else 0

    def take(self):
        now = self.clock()
        if self.wrap:
            cut = safe_cut(self.pending)
            if cut == 0 and len(self.pending) < TERMINAL_RAW and not (self.stuck and now - self.last >= TERMINAL_HOLD):
                self.stuck = True
                return b""
            self.wrap = cut > 0  # a sequence too long or never finished: the stream's state is unknown after it
        if not self.wrap:
            data, self.pending = bytes(self.pending), bytearray()
            return data
        body, self.pending = bytes(self.pending[:cut]), self.pending[cut:]
        self.first, self.stuck = now, False
        marks = SYNC_MARK.findall(body)
        if marks:
            self.inner = marks[-1] == b"h"
            body = SYNC_MARK.sub(b"", body)
        return SYNC_BEGIN + body + (b"" if self.inner else SYNC_END)

    def finish(self):
        """Everything left, and the end of a synchronized update still open (the terminal paints again)."""
        data, self.pending = bytes(self.pending), bytearray()
        if self.wrap and self.inner:
            data += SYNC_END
        return data


EXCLUSIVE_SHELL_ENV = "SANDBOX_AI_EXCLUSIVE_SHELL"  # "1": the human's shells' ptys are exclusive as well (--env NAME of the host)


def exclusive_tty(fd, ioctl=fcntl.ioctl):
    """TIOCEXCL on the pty slave FD: a further open of the slave (/dev/pts/N, or /proc/PID/fd/N of a process that holds
    it) fails with EBUSY for a process without CAP_SYS_ADMIN - the agent's, which has none (Firejail drops them). Every
    pty of the sandbox is in one devpts instance with one user, so without it the agent could open the slave of the
    human's pty, read what is typed there (a passphrase) and paint into it. It also fails the command's own open of
    /dev/tty (its controlling terminal: the kernel checks the flag there too - tested, Linux 7): git's prompt for a
    login, sudo and a pinentry then find no terminal, ssh falls back to its standard input. So it is set where no such
    prompt is: the attach client's pty (tmux's client alone runs on it, and every key the human types passes through
    it); the human's shells (the window "shell", `sandbox-ai shell`) only when asked for (EXCLUSIVE_SHELL_ENV). True
    when set."""
    try:
        ioctl(fd, termios.TIOCEXCL)
        return True
    except OSError:
        return False


def shells_exclusive(environ=None):
    """Whether the human's shells' ptys are made exclusive (EXCLUSIVE_SHELL_ENV is 1 in ENVIRON, default this process's)."""
    return (os.environ if environ is None else environ).get(EXCLUSIVE_SHELL_ENV) == "1"


def relay_terminal(connection, command):
    connection.settimeout(10)
    frames, buffer = [], b""
    try:
        # The first frame carries the window size; apply it before the client starts.
        while not frames:
            chunk = connection.recv(4096)
            if not chunk:
                break
            frames, buffer = read_frames(buffer + chunk)
    except OSError:
        frames = []
    if not frames:
        connection.close()
        return
    connection.settimeout(None)
    master, slave = os.openpty()
    exclusive_tty(slave)
    def resize(payload):
        if len(payload) == 4:
            rows, columns = struct.unpack("!HH", payload)
            fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))
    pending = []
    for kind, payload in frames:
        if kind == b"r":
            resize(payload)
        else:
            pending.append(payload)
    try:
        # Session leader with the pty as controlling terminal, so SIGWINCH arrives.
        child = subprocess.Popen(command, stdin=slave, stdout=slave, stderr=slave, start_new_session=True,
                                 preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
    except OSError:
        os.close(master)
        os.close(slave)
        connection.close()
        return
    os.close(slave)
    bursts = TerminalBursts()
    try:
        for payload in pending:
            os.write(master, payload)
        while True:
            # Output waits for the end of its burst; keys and resizes never wait.
            ready = wait_ready([connection, master], (), bursts.due())[0]  # (descriptors of any number)
            if master in ready:
                try:
                    data = os.read(master, 65536)
                except OSError:
                    data = b""  # EIO: the client exited
                if not data:
                    connection.sendall(bursts.finish())
                    break
                bursts.add(data)
            if bursts.due() == 0:
                out = bursts.take()
                if out:
                    connection.sendall(out)
            if connection in ready:
                data = connection.recv(65536)
                if not data:
                    break
                frames, buffer = read_frames(buffer + data)
                for kind, payload in frames:
                    if kind == b"r":
                        resize(payload)
                    else:
                        view = memoryview(payload)
                        while view:
                            view = view[os.write(master, view):]
    except OSError:
        pass
    finally:
        connection.close()
        os.close(master)
        if child.poll() is None:
            child.send_signal(signal.SIGHUP)
        child.wait()


# --- the sandbox's output on the human's terminal (security review SAI-08) -------------------------------------------
#
# `sandbox-ai attach` and `sandbox-ai shell` write what the sandbox sends to the terminal of the human, whose parser
# then acts on it: the namespaces do not isolate that parser. A terminal answers some sequences with text of its
# own, sent back as if typed (to the sandbox, while attached): its clipboard (OSC 52 "?"), its window's title (CSI 21
# t), its font and settings (OSC 50, DECRQSS, XTGETTCAP). Others reach beyond the screen: a string to the printer, a
# notification, a file "download" (OSC 1337), the working directory a new tab opens in (OSC 7), a hyperlink whose
# target is not what it shows (OSC 8), a moved or resized window. And DCS, APC, PM and SOS strings are parsers of
# their own (Sixel, Kitty graphics, tmux passthrough) with a history of faults. TerminalFilter stands between the
# two, on the side of the human: it parses the stream as a terminal would and passes on
#
# - text (valid UTF-8; never a C1 control character, raw or encoded), the usual C0 controls;
# - the cursor, colour, erase, scroll, mode and charset sequences an interface draws with (CSI and ESC sequences,
#   bounded, of a known shape);
# - colours set or reset (OSC 4, 10-12, 104, 110-112) and, only with "clipboard" (the desktop app's terminal, which
#   asks), a clipboard text SET (OSC 52: your terminal - or the desktop app - decides whether a program may; read never.
#   By default it is held back like the read and said at the end: what the sandbox puts on your clipboard is what you
#   paste into a shell next - security check 2026-12-13, F2);
# - unless "strict": the queries whose answer is numbers or the terminal's own name and version (the cursor's
#   position, device attributes, a mode's state, the window's size, a colour) - interfaces wait for them (crossterm
#   ends when the cursor's position does not come), and nothing of the human's is in them;
#
# and drops everything else: every other OSC, every DCS, APC, PM and SOS string to its end, the clipboard's and the
# title's query, the answerback (ENQ), printer and window operations, sequences too long, malformed or cut off.
# What is dropped never reaches the terminal, so it is in no state the stream left it in.
#
# SANDBOX_AI_TERMINAL_FILTER on the host chooses: unset or "on" (above), "clipboard" ("on" and a clipboard text set
# passes: for a terminal that asks or that you trust with it), "strict" (no query at all, no clipboard), or "off" (the
# bytes as they come: only for a terminal you trust with them). Output that goes to a file or a pipe is
# never changed (sandbox-ai shell NAME -- cat FILE > COPY): only a terminal is a parser.

TERMINAL_FILTER_ENV = "SANDBOX_AI_TERMINAL_FILTER"
TERMINAL_FILTERS = ("on", "clipboard", "strict", "off")
FILTER_CSI_LIMIT = 256       # bytes of one CSI sequence (parameters and all)
FILTER_OSC_LIMIT = 1 << 20   # bytes of one OSC string that may pass (a clipboard text as base64)
# Text: runs of the C0 controls a screen needs (BEL BS HT LF VT FF CR SO SI), printable ASCII, DEL and well-formed
# UTF-8 - but never U+0080-U+009F (C2 80-9F: the C1 controls, which some terminals take as CSI, OSC, DCS ... too).
FILTER_TEXT = LazyRegex(rb"(?:[\x07-\x0f\x20-\x7f]|\xc2[\xa0-\xbf]|[\xc3-\xdf][\x80-\xbf]|\xe0[\xa0-\xbf][\x80-\xbf]"
                         rb"|[\xe1-\xec\xee\xef][\x80-\xbf]{2}|\xed[\x80-\x9f][\x80-\xbf]|\xf0[\x90-\xbf][\x80-\xbf]{2}"
                         rb"|[\xf1-\xf3][\x80-\xbf]{3}|\xf4[\x80-\x8f][\x80-\xbf]{2})+")
FILTER_CSI = LazyRegex(rb"\x1b\[([\x30-\x3f]*)([\x20-\x2f]*)([\x40-\x7e])")
FILTER_CSI_OPEN = LazyRegex(rb"\x1b\[[\x30-\x3f]*[\x20-\x2f]*")
FILTER_CSI_SKIP = LazyRegex(rb"[\x20-\x3f]*")
FILTER_CSI_PARAMS = LazyRegex(rb"([<=>?]?)([0-9;:]*)")
FILTER_ESC = LazyRegex(rb"\x1b([\x20-\x2f]+)([\x30-\x7e])")
FILTER_ESC_OPEN = LazyRegex(rb"\x1b[\x20-\x2f]+")
FILTER_STRING_END = LazyRegex(rb"[\x07\x18\x1a\x1b]")
FILTER_OSC_TEXT = LazyRegex(rb"[\x20-\x7e]*")
FILTER_CLIPBOARD = LazyRegex(rb"[a-z0-7]{0,16};[A-Za-z0-9+/=]*")
# ESC with one intermediate: a character set's designation (ESC ( B ...) and the DEC line and screen tests (ESC # 8).
# Never ESC SP (8-bit controls on: S8C1T) nor ESC % (leave UTF-8: raw C1 bytes would be controls again).
FILTER_ESC_INTERMEDIATES = b"()*+-./#"
# ESC and one byte, what an interface draws with: save and restore the cursor (7, 8), the keypad's modes (=, >), index,
# next line, tab set, reverse index (D, E, H, M), single shifts (N, O) and the full reset (c: `tput reset`).
FILTER_ESC_FINALS = b"78=>DEHMNOc"
# CSI with intermediates, as (intermediates + final): cursor style, soft reset, conformance level, the rectangle
# operations, the SGR and colour stacks, columns and shifts. Everything else of that shape is a report or unknown.
FILTER_CSI_INTERMEDIATE = frozenset({b" q", b'"q', b"!p", b'"p', b"$r", b"$t", b"$v", b"$x", b"$z", b"${", b"$}",
                                     b"$~", b"$|", b"*x", b"*|", b" @", b" A", b"'}", b"'~", b"#{", b"#}", b"#p",
                                     b"#q", b"#P", b"#Q"})
FILTER_WINDOW_STACK = (22, 23)                      # CSI Ps t: the title's stack (nothing is reported)
FILTER_WINDOW_SIZES = (11, 13, 14, 15, 16, 18, 19)  # ... reports of numbers only: state, position, sizes
FILTER_OSC_COLOURS = (4, 10, 11, 12)                # set (a query: "?" where the colour goes)
FILTER_OSC_RESETS = (104, 110, 111, 112)


class TerminalFilter:
    """What of the sandbox's output reaches the human's terminal (above): feed(DATA) is what to write for it. STRICT:
    no query passes and no clipboard text. `dropped` counts what was held back, by kind (for a note and the tests)."""

    def __init__(self, strict=False, clipboard=False):
        self.strict, self.clipboard = strict, clipboard and not strict
        self.pending = b""           # the start of a sequence or character whose end has not come
        self.string = None           # "osc" (kept in `held`) or "drop" (DCS, APC, PM, SOS) while a string is open
        self.held = bytearray()
        self.escape = False          # the last byte of a string so far was ESC (ESC \ ends it)
        self.skipping = False        # inside a CSI sequence too long to keep
        self.dropped = collections.Counter()

    def csi(self, params, intermediates, final):
        """"pass", "query" (a report of numbers or the terminal's own name: passes unless strict) or a reason it is
        dropped, for a CSI sequence of this shape."""
        shape = FILTER_CSI_PARAMS.fullmatch(params)
        if shape is None:
            return "malformed"
        prefix, numbers = shape.groups()
        if intermediates:
            if intermediates == b"$" and final == b"p" and prefix in (b"", b"?"):
                return "query"  # DECRQM: a mode's state
            return "pass" if not prefix and intermediates + final in FILTER_CSI_INTERMEDIATE else "report"
        if prefix == b"?":
            return "pass" if final in b"hlJKrs" else "query" if final in b"nu" else "report"
        if prefix == b">":
            return "pass" if final in b"mu" else "query" if final in b"cq" else "report"
        if prefix:
            return "pass" if final == b"u" else "report"
        if final in b"cn":
            return "query"  # device attributes, the device's status, the cursor's position
        if final in b"xiy":
            return "report"  # DECREQTPARM, the printer (media copy), DECTST
        if final == b"t":
            first = numbers.split(b";", 1)[0].split(b":", 1)[0]
            operation = int(first) if first.isdigit() and len(first) <= 3 else 0
            return "pass" if operation in FILTER_WINDOW_STACK else "query" if operation in FILTER_WINDOW_SIZES \
                else "window"
        return "pass"

    def osc(self, text):
        """"pass", "query" or a reason it is dropped, for the OSC string TEXT (without its introducer and end)."""
        if FILTER_OSC_TEXT.fullmatch(text) is None:
            return "osc"
        code, _, rest = text.partition(b";")
        number = int(code) if code.isdigit() and len(code) <= 5 else -1
        if number == 52:
            if rest.endswith(b";?") or rest == b"?":
                return "clipboard read"
            if self.strict or FILTER_CLIPBOARD.fullmatch(rest) is None:
                return "clipboard"
            return "pass" if self.clipboard else "clipboard write"
        if number in FILTER_OSC_COLOURS:
            return "osc" if not rest else "query" if b"?" in rest else "pass"
        if number in FILTER_OSC_RESETS:
            return "pass" if b"?" not in rest else "osc"
        return "osc"

    def verdict(self, verdict):
        """Whether a sequence with this VERDICT passes; counted when not."""
        if verdict == "pass" or verdict == "query" and not self.strict:
            return True
        self.dropped[verdict] += 1
        return False

    def feed(self, data):
        data = self.pending + bytes(data)
        self.pending = b""
        out, position, end = [], 0, len(data)
        while position < end:
            if self.string is not None:
                position = self.in_string(data, position, out)
                continue
            if self.skipping:  # the rest of a CSI sequence too long: to its final byte
                position = FILTER_CSI_SKIP.match(data, position).end()
                if position < end:
                    self.skipping = False
                    position += 0x40 <= data[position] <= 0x7e
                continue
            text = FILTER_TEXT.match(data, position)
            if text is not None:
                out.append(text.group())
                position = text.end()
                continue
            byte = data[position]
            if byte == 0x1b:
                position = self.escape_at(data, position, out)
                if position is None:
                    break  # (its end has not come: kept in pending)
            elif byte >= 0xc2 and self.cut_character(data, position):
                self.pending = data[position:]
                break
            else:
                # A control that is not passed on (ENQ: the answerback; NUL), a C1 control (encoded: both its bytes),
                # a byte that is no UTF-8.
                encoded_c1 = byte == 0xc2 and position + 1 < end and 0x80 <= data[position + 1] <= 0x9f
                self.dropped["control" if byte < 0x20 or encoded_c1 else "bytes"] += 1
                position += 2 if encoded_c1 else 1
        return b"".join(out)

    @staticmethod
    def cut_character(data, position):
        """The bytes from POSITION to DATA's end are the start of one UTF-8 character whose rest has not come."""
        lead = data[position]
        need = 2 if lead < 0xe0 else 3 if lead < 0xf0 else 4 if lead < 0xf5 else 0
        return len(data) - position < need and all(0x80 <= byte <= 0xbf for byte in data[position + 1:])

    def escape_at(self, data, position, out):
        """The escape sequence at POSITION: passed on (to OUT) or dropped; where the stream goes on, or None when the
        sequence is not complete yet (kept in pending)."""
        end = len(data)
        if position + 1 >= end:
            self.pending = data[position:]
            return None
        kind = data[position + 1]
        if kind == 0x5b:  # CSI
            found = FILTER_CSI.match(data, position)
            if found is not None:
                if found.end() - position > FILTER_CSI_LIMIT:
                    self.dropped["too long"] += 1
                elif self.verdict(self.csi(*found.groups())):
                    out.append(found.group())
                return found.end()
            reached = FILTER_CSI_OPEN.match(data, position).end()
            if reached < end:  # a byte no CSI sequence holds: the sequence is dropped, the byte is read on its own
                self.dropped["malformed"] += 1
                return reached
            if end - position > FILTER_CSI_LIMIT:
                self.dropped["too long"] += 1
                self.skipping = True
                return end
            self.pending = data[position:]
            return None
        if kind == 0x5d:  # OSC: kept to its end, then judged
            self.string, self.held, self.escape = "osc", bytearray(), False
            return position + 2
        if kind in b"PX^_k":  # DCS, SOS, PM, APC and screen's and tmux's title (ESC k): dropped to their end
            self.string, self.escape = "drop", False
            self.dropped["string"] += 1
            return position + 2
        if 0x20 <= kind <= 0x2f:
            found = FILTER_ESC.match(data, position)
            if found is not None:
                if len(found.group(1)) == 1 and found.group(1) in FILTER_ESC_INTERMEDIATES:
                    out.append(found.group())
                else:
                    self.dropped["escape"] += 1
                return found.end()
            reached = FILTER_ESC_OPEN.match(data, position).end()
            if reached < end or end - position > 8:
                self.dropped["malformed"] += 1
                return reached
            self.pending = data[position:]
            return None
        if 0x30 <= kind <= 0x7e:
            if kind in FILTER_ESC_FINALS:
                out.append(data[position:position + 2])
            else:  # DECID (a report), a string's end without a string, locking shifts, whatever else there is
                self.dropped["escape"] += 1
            return position + 2
        self.dropped["malformed"] += 1  # ESC and a control, or a byte that is none of a sequence: the ESC is dropped
        return position + 1

    def in_string(self, data, position, out):
        """Inside an OSC, DCS, APC, PM or SOS string: on to its end (BEL for an OSC, ESC \\ for all) or to what ends
        it without one (CAN, SUB, another escape sequence). An OSC complete and allowed is passed on then."""
        end = len(data)
        if self.escape:
            self.escape = False
            if data[position] == 0x5c:
                self.string_ended(out, True)
                return position + 1
            self.string_ended(out, False)
            self.pending = b""
            return self.resume_escape(data, position, out)
        found = FILTER_STRING_END.search(data, position)
        stop = found.start() if found is not None else end
        if self.string == "osc" and self.held is not None:
            if len(self.held) + stop - position > FILTER_OSC_LIMIT:
                self.held = None  # too long to pass: dropped to its end
                self.dropped["too long"] += 1
            else:
                self.held += data[position:stop]
        if found is None:
            return end
        byte = data[stop]
        if byte == 0x1b:
            self.escape = True
        elif byte == 0x07 and self.string == "drop":
            pass  # (BEL ends an OSC only)
        else:
            self.string_ended(out, byte == 0x07)
        return stop + 1

    def resume_escape(self, data, position, out):
        """An ESC inside a string was followed by something else than a backslash: the string is over, and that ESC
        with what follows (DATA from POSITION) is a sequence of its own."""
        rest = b"\x1b" + data[position:]
        reached = self.escape_at(rest, 0, out)
        if reached is None:
            return len(data)  # (pending holds the ESC and what came of the sequence)
        return position + reached - 1

    def string_ended(self, out, terminated):
        kind, held = self.string, self.held
        self.string, self.held = None, bytearray()
        if kind != "osc":
            return
        if held is None:
            return
        if not terminated:
            self.dropped["malformed"] += 1
        elif self.verdict(self.osc(bytes(held))):
            out.append(b"\x1b]" + bytes(held) + b"\x1b\\")


def terminal_filter(fd, environ=None):
    """The filter of what the sandbox writes to the descriptor FD of the human's side (TerminalFilter), or None: FD is
    no terminal (a file or a pipe takes the bytes as they are), or SANDBOX_AI_TERMINAL_FILTER is off. A value that is
    none of TERMINAL_FILTERS counts as "strict": a mistyped choice never opens more than was meant."""
    choice = ((os.environ if environ is None else environ).get(TERMINAL_FILTER_ENV) or "on").strip().lower()
    if choice == "off":
        return None
    try:
        if not os.isatty(fd):
            return None
    except (OSError, ValueError, TypeError):
        return None
    return TerminalFilter(strict=choice not in ("on", "clipboard"), clipboard=choice == "clipboard")


def filter_note(filters):
    """The lines (or None) for the human after an attach or a shell: the sandbox asked their terminal for its clipboard,
    or tried to set it, and how often - not passed on, but worth knowing."""
    screens = [screen for screen in filters if screen is not None]
    asked = sum(screen.dropped.get("clipboard read", 0) for screen in screens)
    sets = sum(screen.dropped.get("clipboard write", 0) for screen in screens)  # (strict: the human chose, no word)
    lines = []
    if asked:
        lines.append(f"agent-sandbox: the sandbox asked your terminal for the clipboard's text {asked} time"
                     f"{'s' if asked != 1 else ''} (OSC 52); the request was not passed on")
    if sets:
        lines.append(f"agent-sandbox: the sandbox tried to put text on your clipboard {sets} time"
                     f"{'s' if sets != 1 else ''} (OSC 52); it was not passed on ({TERMINAL_FILTER_ENV}=clipboard "
                     "lets it through)")
    return "\n".join(lines) or None


def attach_frame(kind, payload):
    """Host-to-sandbox terminal frame: b"d" input bytes or b"r" (rows, columns)."""
    return kind + struct.pack("!I", len(payload)) + payload


def connect_relay(client, socket_path):
    """Connect CLIENT to the terminal relay's SOCKET_PATH. The directory is writable from the sandbox: a symlink
    there could point at another socket of the user (on the host; in the container, the supervisor's) and receive
    the keystrokes. Opened without following one, checked to be a socket of this user, connected through it."""
    fd = os.open(socket_path, os.O_PATH | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid():
            raise OSError(errno.EPERM, "not a socket owned by you")
        client.connect(f"/proc/self/fd/{fd}")
    finally:
        os.close(fd)


def attach_probe(socket_path):
    """--internal-attach-probe (macOS: through podman exec): 0 while the terminal relay accepts, else 1."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(2)
        try:
            connect_relay(client, socket_path)
        except OSError:
            return 1
    return 0


ATTACH_SAID = 4096
# --internal-attach-client's exit status when nothing answers on the relay's socket (macOS: the host's attach says why,
# attach_machine; the relay's errno is never the message).
ATTACH_UNREACHABLE = 3


class RelayUnreachable(RuntimeError):
    """The terminal relay's socket refused the attach (ECONNREFUSED: it is there, nobody listens - the sandbox has
    ended) or is gone; ERRNO says which. The host's attach says what became of the session (sessions.relay_gone)."""

    def __init__(self, text, errno_):
        super().__init__(text)
        self.relay_errno = errno_


def attach_client(socket_path, stdin=0, stdout=1, said=None):
    """The client of an attach: a dumb byte pipe. Nothing from the sandbox is executed. It runs on the host (Linux),
    or, on macOS, in the container (--internal-attach-client through `podman exec`: the socket is in podman
    machine's VM, and a Unix socket does not cross its shared folders). SAID (a bytearray): gets the last
    ATTACH_SAID bytes received (tmux's last words: "no sessions" when the session it attaches to is gone). What is
    written to a terminal passes TerminalFilter first (terminal_filter)."""
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        connect_relay(client, socket_path)
    except OSError as exc:
        client.close()
        raise RelayUnreachable(f"Session terminal relay not reachable: {socket_path}: {exc}", exc.errno) from None
    interactive = os.isatty(stdin)
    def send_size():
        size = os.get_terminal_size(stdin) if interactive else os.terminal_size((80, 24))
        client.sendall(attach_frame(b"r", struct.pack("!HH", size.lines, size.columns)))
    try:
        send_size()
        gone = False
    except (ConnectionResetError, BrokenPipeError):
        # The relay said its last words and went (the agent ended at once) before the window size: what it said is
        # still shown and kept (SAID: tmux's "no sessions"), nothing is sent.
        gone = True
    # The SIGWINCH handler only wakes the loop: a frame sent from the handler could land
    # inside a partially sent input frame and corrupt the stream.
    wake_read, wake_write = os.pipe()
    os.set_blocking(wake_write, False)
    def resized(*_):
        try:
            os.write(wake_write, b"r")
        except BlockingIOError:
            pass
    saved = termios.tcgetattr(stdin) if interactive else None
    previous = signal.signal(signal.SIGWINCH, resized) if interactive else None
    if interactive:
        import tty
        tty.setraw(stdin)
    sources = [client] if gone else [stdin, client, wake_read]
    screen = terminal_filter(stdout)
    try:
        while True:
            ready, _, _ = select.select(sources, [], [])
            if wake_read in ready:
                os.read(wake_read, 4096)
                send_size()
            if stdin in ready:
                data = os.read(stdin, 65536)
                if data:
                    client.sendall(attach_frame(b"d", data))
                else:
                    sources = [client, wake_read]
            if client in ready:
                data = client.recv(65536)
                if not data:
                    break
                if said is not None:
                    said += data
                    del said[:-ATTACH_SAID]
                view = memoryview(screen.feed(data) if screen is not None else data)
                while view:
                    view = view[os.write(stdout, view):]
    except (ConnectionResetError, BrokenPipeError):
        pass  # the relay went (the agent ended) while keys were still being sent: the end of the attach, as EOF is
    finally:
        if interactive:
            termios.tcsetattr(stdin, termios.TCSADRAIN, saved)
            signal.signal(signal.SIGWINCH, previous)
            # Drop terminal answers to queries the sandbox sent just before it closed,
            # so they do not reach the host shell as typed input.
            termios.tcflush(stdin, termios.TCIFLUSH)
        os.close(wake_read)
        os.close(wake_write)
        note = filter_note([screen])
        if note:
            print(note, file=sys.stderr)
        client.close()
    return 0


# --- sandbox-ai shell --------------------------------------------------------------------------------------------
#
# One more shell of the human (or one command) in a running sandbox. Its relay is started beside the attach relay, by
# the guard, inside Firejail (tmux_command), so what it starts has exactly what the agent's own "shell" window has:
# the same user, firewall, connection proxy and CA, environment, capabilities (none), seccomp filter and mounts -
# nothing of the host, no secret the agent does not have. The host's side is a client of frames, as attach_client:
# only bytes and one exit status cross; nothing from the sandbox is executed there.
#
# Frames (attach_frame's form), client to relay: b"c" the request (JSON {"argv", "tty", "term"}) first, b"r" the
# window size, b"d" input, b"e" the end of the input. Relay to client: b"o" output, b"E" error output (without a
# tty), b"x" the exit status (!i), last.

SHELL_FRAME_LIMIT = 1 << 20  # bytes of one frame either way; a larger one ends the connection
SHELL_REQUEST_LIMIT = 256 << 10  # bytes of the request (the command line)
SHELL_TERM = LazyRegex(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}")
SHELL_KILL_GRACE = 5  # seconds the shell's processes have after a SIGHUP (the client went) before SIGKILL
SHELL_CWD = "/work"
SHELL_NO_STATUS = 255  # the client's exit status when the relay ended without one (as ssh's for a lost connection)
# --internal-shell-client's exit status when nothing answers on the shell relay's socket (macOS: the host looks
# whether the relay still accepts - a command's own 254 then stays its status - and says what became of the session)
SHELL_UNREACHABLE = 254
# Bytes of input the relay holds for a command that does not read it yet (and the client for a relay that does not
# take it yet): beyond that the relay reads no more from the client, whose input then waits on its side. Without the
# bound, `yes | sandbox-ai shell NAME -n -- sleep 60` grew the relay inside the sandbox until its memory limit.
SHELL_PENDING_LIMIT = 1 << 20


def hung_up(connection):
    """The other end of CONNECTION (a socket this side does not read now) has closed it."""
    poller = select.poll()
    poller.register(connection, getattr(select, "POLLRDHUP", 0x2000) | select.POLLHUP | select.POLLERR)
    try:
        return any(events & (getattr(select, "POLLRDHUP", 0x2000) | select.POLLHUP | select.POLLERR)
                   for _, events in poller.poll(0))
    except OSError:
        return True


def frames_within(buffer, limit=SHELL_FRAME_LIMIT):
    """The complete frames of BUFFER and its remainder (read_frames); a ValueError when the next frame says it is
    larger than LIMIT: nothing is buffered without bound for a peer that announces gigabytes."""
    frames, rest = read_frames(buffer)
    if len(rest) >= 5 and struct.unpack("!I", rest[1:5])[0] > limit:
        raise ValueError(f"a frame larger than {limit} bytes")
    return frames, rest


def shell_request(payload):
    """(argv, tty, term) of a shell request's JSON PAYLOAD, checked (a ValueError otherwise). ARGV: [] for a shell;
    TERM: the client's terminal type when it is a plain name, else None."""
    if len(payload) > SHELL_REQUEST_LIMIT:
        raise ValueError("the request is too large")
    data = json.loads(payload.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("the request is no JSON object")
    argv = data.get("argv") if data.get("argv") is not None else []
    if not isinstance(argv, list) or not all(isinstance(word, str) and "\0" not in word for word in argv):
        raise ValueError("argv is a list of strings without NUL")
    if not isinstance(data.get("tty"), bool):
        raise ValueError("tty is true or false")
    term = data.get("term")
    return argv, data["tty"], term if isinstance(term, str) and SHELL_TERM.fullmatch(term) else None


def read_available(fd):
    """Bytes read from FD; b"" when none are there now; None at its end (EIO: a pty whose other side closed)."""
    try:
        data = os.read(fd, 65536)
    except BlockingIOError:
        return b""
    except OSError:
        return None
    return data or None


def end_process_group(child, grace=SHELL_KILL_GRACE):
    """CHILD (a session leader) and what it started in its process group: SIGHUP, then SIGKILL after GRACE seconds."""
    for sent in (signal.SIGHUP, signal.SIGKILL):
        with contextlib.suppress(OSError):
            os.killpg(child.pid, sent)
        try:
            child.wait(grace if sent == signal.SIGHUP else None)
            return
        except subprocess.TimeoutExpired:
            continue


def relay_shell(connection, cwd=SHELL_CWD):
    """Inside the sandbox: the one shell request of CONNECTION - its command (bash without one) on a pty of its own,
    or on pipes without a tty - in CWD with this relay's environment (the agent's: the relay runs where the agent's
    tmux windows do) until it ends; then its exit status. The client gone, the command's process group ends."""
    connection.settimeout(10)
    frames, buffer = [], b""
    try:
        while not frames:
            chunk = connection.recv(65536)
            if not chunk:
                raise ValueError("no request")
            frames, buffer = frames_within(buffer + chunk)
        if frames[0][0] != b"c":
            raise ValueError("the first frame is not the request")
        argv, tty, term = shell_request(frames[0][1])
    except (OSError, ValueError, UnicodeDecodeError):
        connection.close()
        return
    connection.settimeout(None)
    frames = frames[1:]

    def send(kind, payload):
        connection.sendall(attach_frame(kind, payload))

    env = dict(os.environ)
    if tty and term:
        env["TERM"] = term
    command = argv or ["bash"]
    master = slave = None
    try:
        if tty:
            master, slave = os.openpty()
            if shells_exclusive():
                exclusive_tty(slave)
            # Session leader with the pty as controlling terminal, so SIGWINCH and Ctrl-C arrive.
            child = subprocess.Popen(command, stdin=slave, stdout=slave, stderr=slave, start_new_session=True,
                                     cwd=cwd if os.path.isdir(cwd) else None, env=env,
                                     preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
        else:
            child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     start_new_session=True, cwd=cwd if os.path.isdir(cwd) else None, env=env)
    except OSError as exc:
        if master is not None:
            os.close(master)
        with contextlib.suppress(OSError):
            said = f"sandbox-ai shell: {command[0]}: {exc.strerror or exc}" + ("\r\n" if tty else "\n")
            send(b"o" if tty else b"E", said.encode("utf-8", "replace"))
            send(b"x", struct.pack("!i", 127 if isinstance(exc, FileNotFoundError) else 126))
        connection.close()
        return
    finally:
        if slave is not None:
            os.close(slave)
    if tty:
        outputs, stdin_fd = {master: b"o"}, master
    else:
        outputs = {child.stdout.fileno(): b"o", child.stderr.fileno(): b"E"}
        stdin_fd = child.stdin.fileno()
    for fd in {*outputs, stdin_fd}:
        os.set_blocking(fd, False)
    pending, state = bytearray(), {"input ended": False}

    def take(frames_):
        for kind, payload in frames_:
            if kind == b"r" and tty and len(payload) == 4:
                rows, columns = struct.unpack("!HH", payload)
                with contextlib.suppress(OSError):
                    fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))
            elif kind == b"d" and not state["input ended"]:
                pending.extend(payload)
            elif kind == b"e":
                state["input ended"] = True

    def pump(fds):
        for fd in fds:
            data = read_available(fd)
            if data is None:
                del outputs[fd]
            elif data:
                send(outputs[fd], data)

    client_gone = False
    try:
        take(frames)
        while True:
            if not tty and stdin_fd is not None and state["input ended"] and not pending:
                child.stdin.close()  # the command reads to its end
                stdin_fd = None
            writers = [stdin_fd] if pending and stdin_fd is not None else []
            # Input the command has not read yet is held up to SHELL_PENDING_LIMIT; beyond it the client's waits on
            # its side (the connection is not read meanwhile, but its end is still seen).
            taking = len(pending) < SHELL_PENDING_LIMIT or stdin_fd is None
            if not taking and hung_up(connection):
                client_gone = True
                break
            readable, writable = wait_ready([connection, *outputs] if taking else list(outputs), writers, 0.2)
            if writable:
                try:
                    del pending[:os.write(stdin_fd, pending)]
                except BlockingIOError:
                    pass
                except OSError:  # the command does not read any more (EPIPE)
                    pending.clear()
            pump([fd for fd in readable if fd in outputs])
            if connection in readable:
                chunk = connection.recv(65536)
                if not chunk:
                    client_gone = True
                    break
                frames, buffer = frames_within(buffer + chunk)
                take(frames)
            if child.poll() is not None:
                # What it wrote just before it ended; a process it left behind with the same output is not waited for.
                deadline = time.monotonic() + 2
                while outputs and time.monotonic() < deadline:
                    readable = wait_ready(list(outputs), (), 0.05)[0]
                    if not readable:
                        break
                    pump(readable)
                status = child.returncode
                send(b"x", struct.pack("!i", status if status >= 0 else 128 - status))
                break
    except (OSError, ValueError):
        client_gone = True
    finally:
        if child.poll() is None:
            if client_gone:
                end_process_group(child)
            else:
                child.wait()
        for stream in (child.stdin, child.stdout, child.stderr):
            if stream is not None:
                with contextlib.suppress(OSError):
                    stream.close()
        if master is not None:
            os.close(master)
        connection.close()


def shell_relay(socket_path, cwd=SHELL_CWD):
    """--internal-shell-relay: inside the sandbox, beside the attach relay: one shell (relay_shell) per connection."""
    not_dumpable()
    return serve_relay(socket_path, relay_shell, cwd, at_once=RELAY_AT_ONCE["shell"])


def write_all(fd, data):
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view):]


def shell_client(socket_path, argv=(), tty=False, stdin=0, stdout=1, stderr=2, watch=None):
    """The client of `sandbox-ai shell`: ARGV (a shell without) run by the shell relay at SOCKET_PATH, on a pty there
    when TTY, else on pipes (output and error output apart, input to its end). A pipe of frames: nothing from the
    sandbox is executed. Runs on the host (Linux) or in the container (macOS: --internal-shell-client through podman
    exec). The command's exit status (0-255); SHELL_NO_STATUS when the relay ended without one. WATCH: called every
    second while it waits, what it returns (a line, or None) said once on STDERR when it changes (a session paused
    under the shell: its relay is frozen, and the terminal would wait without a word). What the command writes passes
    TerminalFilter where STDOUT or STDERR is a terminal (terminal_filter); a file or a pipe gets its bytes unchanged."""
    request = json.dumps({"argv": [str(word) for word in argv], "tty": bool(tty),
                          "term": os.environ.get("TERM", "")}).encode()
    if len(request) > SHELL_REQUEST_LIMIT:  # (the relay would close the connection without a word)
        raise RuntimeError(f"the command line is {len(request)} bytes as the shell's request; a shell takes at most "
                           f"{SHELL_REQUEST_LIMIT} bytes: give long input on its standard input (sandbox-ai shell "
                           "NAME -n -- COMMAND < FILE), or put it into a file in the workspace")
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        connect_relay(client, socket_path)
    except OSError as exc:
        client.close()
        raise RelayUnreachable(f"Sandbox shell relay not reachable: {socket_path}: {exc}", exc.errno) from None
    interactive = bool(tty) and os.isatty(stdin)
    wake_read, wake_write = os.pipe()
    os.set_blocking(wake_write, False)

    # Frames for the relay wait here and leave as the relay takes them (never a blocking send: a relay that holds
    # back the input of a command that does not read it must still be read from, or both would wait on each other);
    # input is read only while less than SHELL_PENDING_LIMIT waits.
    outgoing = bytearray()

    def send_size():
        size = os.get_terminal_size(stdin) if interactive else os.terminal_size((80, 24))
        outgoing.extend(attach_frame(b"r", struct.pack("!HH", size.lines, size.columns)))

    def resized(*_):  # only wakes the loop (attach_client: a frame sent from here could split another)
        try:
            os.write(wake_write, b"r")
        except BlockingIOError:
            pass
    saved = previous = None
    status, buffer = None, b""
    sources, sending = [stdin, client, wake_read], True
    screens = {b"o": terminal_filter(stdout), b"E": terminal_filter(stderr)}
    watched = [None]
    try:
        client.sendall(attach_frame(b"c", request))
        if tty:
            send_size()
        if interactive:
            import tty as tty_module
            saved = termios.tcgetattr(stdin)
            previous = signal.signal(signal.SIGWINCH, resized)
            tty_module.setraw(stdin)
        while status is None:
            readers = [fd for fd in sources if fd != stdin or len(outgoing) < SHELL_PENDING_LIMIT]
            ready, writable, _ = select.select(readers, [client] if outgoing and sending else [], [],
                                               1.0 if watch is not None else None)
            if watch is not None:
                said = watch()
                if said != watched[0]:
                    if said:
                        with contextlib.suppress(OSError):
                            write_all(stderr, (said + ("\r\n" if interactive else "\n")).encode("utf-8", "replace"))
                    watched[0] = said
            try:
                if writable:
                    try:
                        del outgoing[:client.send(outgoing, socket.MSG_DONTWAIT)]
                    except (BlockingIOError, InterruptedError):
                        pass
                if wake_read in ready:
                    os.read(wake_read, 4096)
                    if tty:
                        send_size()
                if stdin in ready:
                    data = os.read(stdin, 65536)
                    if data:
                        outgoing.extend(attach_frame(b"d", data))
                    else:
                        outgoing.extend(attach_frame(b"e", b""))
                        sources = [client, wake_read]
            except (BrokenPipeError, ConnectionResetError):
                # The relay has stopped reading (the command ended): what it sent before is still read, with the
                # exit status; nothing more is sent.
                sources, sending = [client], False
                outgoing.clear()
                ready = [client]
            if client in ready:
                data = client.recv(65536)
                if not data:
                    break
                frames, buffer = frames_within(buffer + data)
                for kind, payload in frames:
                    if screens.get(kind) is not None:
                        payload = screens[kind].feed(payload)
                    try:
                        if kind == b"o":
                            write_all(stdout, payload)
                        elif kind == b"E":
                            write_all(stderr, payload)
                    except BrokenPipeError:
                        # Our output was closed (| head): the command ends with the connection, as with SIGPIPE.
                        status = 128 + signal.SIGPIPE
                        break
                    if kind == b"x" and len(payload) == 4:
                        status = struct.unpack("!i", payload)[0]
    except (ConnectionResetError, BrokenPipeError, ValueError):
        pass  # the relay went, or sent what is no frame: the end, without a status
    except KeyboardInterrupt:  # Ctrl-C without a tty: the command ends with the connection
        status = 128 + signal.SIGINT
    finally:
        if saved is not None:
            termios.tcsetattr(stdin, termios.TCSADRAIN, saved)
            # Drop terminal answers to queries the sandbox sent just before it closed (attach_client).
            termios.tcflush(stdin, termios.TCIFLUSH)
        if previous is not None:
            signal.signal(signal.SIGWINCH, previous)
        os.close(wake_read)
        os.close(wake_write)
        client.close()
        note = filter_note(screens.values())
        if note:
            with contextlib.suppress(OSError):
                write_all(stderr, (note + "\n").encode())
    return SHELL_NO_STATUS if status is None else max(0, min(255, status))


# --- the control socket's client (macOS: the host's commands through `podman exec`) ----------------------------------
#
# The supervisor listens on CONTROL_DIR/control.sock, a host directory the agent cannot see (part 12: sandbox-ai net,
# mode, approvals, spend and the like). macOS: the container runs in podman machine's Linux VM, and a Unix socket made
# on one side of its shared folders (virtiofs) cannot be connected from the other. The launcher marks such a run
# (config.json "machine": {"host": the Mac's address as the VM reaches it}); then the supervisor listens in
# VM_CONTROL_DIR (the container's own /run, hidden from the agent as the control directory is), and the host's
# commands reach it through `podman exec ... runtime.py --internal-control-client`. That client runs in the sandbox's
# PID namespace, where control_peer_refused refuses every peer: a request of it is taken only with the token the
# launcher wrote into the run's directory (EXEC_TOKEN, part 12). It is here, with what it needs, so that runtime.py
# runs it from this part alone (TERMINAL_ENTRIES there): once for every such command of the host, ~300 -> ~50 ms of CPU
# and 35 -> ~20 MiB in the VM (moved out of parts 12 and 13 in 0.2.92, nothing changed).

CONTROL_DIR = Path("/sandbox/control")
VM_CONTROL_DIR = Path("/run/sandbox-control")
# The control client's exit status when the supervisor's control socket is not there (yet): the host says "does not
# answer yet", as for a socket of its own (net.ask_machine; a start registered a moment ago is still coming up).
CONTROL_NOT_UP = 3
CONTROL_REQUEST_LIMIT = 65536
CONTROL_LIMIT = 4 << 20  # bytes of one request (rules reload sends the human's rulesets; up to 1 MiB each file)


def control_client(source=None, out=None, paths=None, timeout=60):
    """--internal-control-client (macOS: `podman exec` runs it in the container for `sandbox-ai net`, `workspace`
    and `mcp`): one request line from SOURCE (stdin) to the supervisor's control socket, its answer to OUT (stdout).
    Only bytes are passed on; the supervisor checks the request's token (control_server)."""
    source = source or sys.stdin.buffer
    out = out or sys.stdout.buffer
    paths = paths or (VM_CONTROL_DIR / "control.sock", CONTROL_DIR / "control.sock")
    # As much as the control server takes (CONTROL_LIMIT: a rules reload sends the human's rulesets).
    line = source.readline(CONTROL_LIMIT + 1)
    if not line.endswith(b"\n") or len(line) > CONTROL_LIMIT:
        print(f"agent-sandbox: one request line of at most {CONTROL_LIMIT >> 20} MiB is expected", file=sys.stderr)
        return 2
    path = next((p for p in paths if Path(p).exists()), None)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(timeout)
        try:
            if path is None:
                raise FileNotFoundError
            client.connect(str(path))
        except FileNotFoundError:  # (its supervisor not listening yet - a start still coming up - or gone since)
            print("agent-sandbox: the sandbox does not answer yet: its control socket is not there", file=sys.stderr)
            return CONTROL_NOT_UP
        client.sendall(line)
        answer = b""
        while not answer.endswith(b"\n") and len(answer) <= CONTROL_REQUEST_LIMIT * 64:
            chunk = client.recv(65536)
            if not chunk:
                break
            answer += chunk
    out.write(answer)
    out.flush()
    return 0


def terminal_relay_main(argv):
    """This file as a program (`python3 -I -S TERMINAL_RELAY_PATH --internal-attach-relay|--internal-shell-relay
    SOCKET`): the relay, as runtime.py's entry points of the same names run it; 2 for anything else."""
    if len(argv) == 2 and argv[0] == "--internal-attach-relay":  # (a path, or fd:N: relay_listener)
        return attach_relay(argv[1], ["tmux", "attach", "-t", "sandbox"])
    if len(argv) == 2 and argv[0] == "--internal-shell-relay":
        return shell_relay(argv[1])
    print("sandbox-ai runtime: internal entry point; use sandbox-ai", file=sys.stderr)
    return 2


# (Run as a part, __file__ is runtime.py's: only this file started on its own is the program.)
if __name__ == "__main__" and os.path.basename(__file__) == TERMINAL_RELAY_FILE:
    try:
        result = terminal_relay_main(sys.argv[1:])
        sys.exit(result if result >= 0 else 128 - result)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError, RecursionError) as exc:
        print(f"agent-sandbox: {exc}", file=sys.stderr)
        sys.exit(1)
