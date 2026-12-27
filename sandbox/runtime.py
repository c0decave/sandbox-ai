#!/usr/bin/env python3
"""sandbox-ai runtime: the code that runs inside the sandbox; standard library only.

Only this file is mounted into the sandbox (read-only, at /sandbox/runtime.py). It holds the
bootstrap that becomes PID 1 of the outer sandbox, the guard that verifies Firejail before the
agent starts, the egress and file loggers, the virtual display, the terminal relay for
detachable sessions and the MCP serve/bridge ends. The host launcher (agent_sandbox.py)
loads it for the few helpers both sides share, never the other way round.
"""
import base64
import binascii
import collections
import contextlib
import errno
import ctypes
import fcntl
import functools
import gzip
import hashlib
import heapq
import ipaddress
import io
import itertools
import json
import math
import os
import posixpath
from pathlib import Path
import re
import secrets
import select
import shutil
import shlex
import signal
import socket
if __name__ == "__main__":
    # In the sandbox ssl is loaded at the start, before anything is restricted (the proxy's TLS). The host's launcher
    # loads this file for the helpers both sides share: its functions import ssl where they need it (4 ms of every
    # command that loads the launcher).
    import ssl  # noqa: F401
import stat
import struct
import subprocess
import sys
import tempfile
import termios
import threading
import time
import unicodedata
import urllib.parse
import weakref
import zlib

MCP_BRIDGE_FILE = "mcp_bridge.py"  # the bridge's own module, beside this file (sandbox/mcp_bridge.py)
AGENT_HELPERS_FILE = "agent_helpers.py"  # the agent's hooks, Git helper and the like, beside this file


def sibling_module(name, file):
    """The module FILE beside this file as NAME (loaded once): the code the agent's sandbox starts on its own (Python
    compiles the script it is started with at every start: this file is 1 MB, those are small) and that this file
    keeps one implementation of. The only sibling this file loads."""
    module = sys.modules.get(name)
    if module is None:
        import importlib.util
        path = Path(__file__).resolve().with_name(file)
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        try:
            exec(part_code(path), module.__dict__)  # (in a sandbox from its source alone: see part_code)
        except BaseException:
            sys.modules.pop(name, None)
            raise
    return module


# Where a sandbox or container has this code (the agent's /sandbox, the browser's MOUNT, the VPN container's /vpn): there
# a cache beside it could be one the sandbox put there, so its parts run from their source alone.
SANDBOX_ROOTS = ("/sandbox/", "/sandbox-browser/", "/vpn/")


def part_code(path):
    """The code of the source file PATH. In a sandbox or container (SANDBOX_ROOTS) compiled from the source alone: no
    bytecode cache is read or written there, so none the agent put beside it ever runs. Elsewhere (the launcher on the
    host, which loads this file at every command) cached like an import's. vpn_runtime.py has the same."""
    path = str(path)
    if path.startswith(SANDBOX_ROOTS):
        return compile(Path(path).read_bytes(), path, "exec", dont_inherit=True)
    from importlib.machinery import SourceFileLoader
    name = Path(path).stem
    return SourceFileLoader(name, path).get_code(name)


AGENT_HELPERS = sibling_module("sandbox_ai_agent_helpers", AGENT_HELPERS_FILE)  # (hook_client, git_credential ...)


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


LOG_DIR = Path("/sandbox/log")
VNC_DIR = Path("/sandbox/vnc")
TMUX_DIR = "/sandbox/tmux"
ATTACH_SOCKET = f"{TMUX_DIR}/attach.sock"
# `sandbox-ai shell NAME`: one more shell (or a command) in the sandbox, started by the relay on this socket - inside
# the same confinement as the agent's tmux windows (shell_relay).
SHELL_SOCKET = f"{TMUX_DIR}/shell.sock"
# Where the two relays' sockets really lie (security review SAI-14): RELAY_DIR, a folder below the session's tmux
# folder that the supervisor makes before Firejail starts. It binds both sockets there itself and hands the listening
# descriptors to the guard (SealedRelays, take_relays); inside Firejail the folder is mounted read-only
# (firejail_command). TMUX_DIR itself is writable by every process of the sandbox - the agent runs as the same user -
# and a socket published there could be unlinked and bound again by any of them: the next `sandbox-ai attach` or
# `shell` then gave its keys and its command to that process and showed what it sent back. A name in RELAY_DIR
# cannot be replaced from inside (a read-only mount; the folder is a mount point, so it cannot be renamed or removed
# either), and a relay that was ended leaves a socket nobody listens on: the client fails, it never reaches another
# process. ATTACH_SOCKET and SHELL_SOCKET are the places of sandboxes started before 0.1.117 (still running ones).
RELAY_DIR = f"{TMUX_DIR}/relay"
RELAY_ATTACH = f"{RELAY_DIR}/attach.sock"
RELAY_SHELL = f"{RELAY_DIR}/shell.sock"
RELAY_HANDOFF = f"{RELAY_DIR}/guard.sock"
RELAY_FDS = (3, 4)           # the guard's descriptors of the two listeners (attach, shell), as its script names them
RELAY_HANDOFF_SECONDS = 120  # the supervisor waits this long for the guard (Firejail's start), the guard for it
# Connections served at once by a relay (security review SAI-12): each attach is a thread, a pty and a tmux client,
# each shell a thread and a command's process group - every process of the sandbox may connect, and all of them count
# against the run's process limit, which the supervisor and the proxy share. More are refused before anything is
# allocated for them.
RELAY_AT_ONCE = {"attach": 16, "shell": 32}
GUI_CONFIG = Path("/sandbox/session/gui.json")
SESSION_CONFIG = Path("/sandbox/session/config.json")
# `sandbox-ai secrets give RUN NAME --env`: the secrets given while it runs, for new shells - beside config.json, where
# a start puts --secret-env (0600, written by the host; /opt/toolchains/env.sh sources it: BASH_ENV, profile.d) - and
# their names alone (what `sandbox-ai untrusted` leaves out of an environment, as config.json's secret_names).
LIVE_SECRET_FILE = "/sandbox/session/secret-env.sh"
LIVE_SECRET_NAMES = Path("/sandbox/session/secret-env-names.json")
# Display helpers run without any capability or privilege gain.
DROP_ALL = ["setpriv", "--bounding-set=-all", "--inh-caps=-all", "--ambient-caps=-all", "--no-new-privs", "--"]
FILE_RECENT_LIMIT = 4096
# The same action on the same path again within this many seconds is not logged again (files.jsonl): reads and
# writes of the same files over and over (a transcript, a database, a test suite's modules) filled 8 GB in 4 days.
FILE_REPEAT_SECONDS = 30
# Reads (a file closed unwritten) were 99 % of files.jsonl - every module a test run imports, every file grep or git
# looks at - and no reader shows them one by one (the timeline shows changes; logs and report count them). By default
# ("folders") they are summed: one record per folder and FILE_REPEAT_SECONDS with the reads, the files and the first
# FILE_READ_NAMES names; "files" (defaults file_reads) logs each file's read as before, "off" none.
FILE_READS = ("folders", "files", "off")
FILE_READ_NAMES = 5
FILE_READ_FOLDERS = 4096  # folders summed per window at most; the reads in more are summed below their first two
FILE_READ_OVERFLOW = 64   # folders (/work/node_modules), in at most this many records; beyond, one without a folder
FILE_READ_KNOWN = 16384   # names told apart per window, of all folders (the supervisor's memory)
# Records of reads per window at most: a recursive grep reads every folder of a tree at once (231 records every 30 s
# for sandbox-ai's own repository); beyond this many the deepest folders are merged into their parents.
FILE_READ_RECORDS = 32
INOTIFY_EVENTS = {0x8: "write", 0x10: "read", 0x100: "create", 0x200: "delete", 0x40: "move-from", 0x80: "move-to"}


def x_socket(display):
    return Path("/tmp/.X11-unix/X" + display[1:])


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


class SealedRelays:
    """The supervisor's side of the terminals' relays (RELAY_DIR above): the two listening sockets, bound here before
    Firejail starts, and their handing over to the guard - once, to the first process of the sandbox that asks
    (the guard: nothing of the agent runs before it has them). Published under their names only then, so a client
    that waits for the socket file (sessions.wait_ready) finds it when the session is about to start, not before."""
    NAMES = ("attach", "shell")

    def __init__(self, directory=RELAY_DIR, sandboxed=None):
        self.directory = Path(directory)
        self.sandboxed = os.getpid() == 1 if sandboxed is None else sandboxed
        self.listeners, self.handoff, self.handed = {}, None, threading.Event()
        try:
            os.mkdir(self.directory, 0o700)
        except FileExistsError:  # (a start's folder is new: only what a supervisor before left would be here)
            info = os.lstat(self.directory)
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
                raise OSError(errno.EEXIST, f"{self.directory} is there and is no folder of the sandbox's own") from None
            for entry in os.scandir(self.directory):
                if entry.is_dir(follow_symlinks=False):
                    raise OSError(errno.EEXIST, f"{self.directory} holds a folder ({entry.name})") from None
                os.unlink(entry.path)
        os.chmod(self.directory, 0o700)
        try:
            for name in self.NAMES:
                listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.listeners[name] = listener
                if len(str(self.staging(name))) <= 100:
                    listener.bind(str(self.staging(name)))
                else:
                    bind_long(listener, self.staging(name))
                os.chmod(self.staging(name), 0o600)
                listener.listen(16)
            self.handoff = listen_unix(str(self.handoff_path))
            os.chmod(self.handoff_path, 0o600)
        except BaseException:
            self.close()
            raise

    @property
    def handoff_path(self):
        return self.directory / Path(RELAY_HANDOFF).name

    def staging(self, name):
        return self.directory / f".{name}.sock.new"

    def path(self, name):
        return self.directory / f"{name}.sock"

    def refused(self, connection):
        """Why the peer of CONNECTION does not get the listeners, or None: another user, or (where this supervisor
        is the first process of the sandbox's PID namespace) a process that does not show in it."""
        try:
            pid, uid, _ = Attribution.peer(connection)
        except (OSError, struct.error):
            return "its peer cannot be told"
        if uid != os.getuid():
            return f"user {uid} is not the sandbox's"
        if self.sandboxed and pid <= 0:
            return "its peer is no process of this sandbox"
        return None

    def hand_over(self, connection):
        """The two listeners to CONNECTION's peer (SCM_RIGHTS), their names published first; then they are the
        guard's alone (serve closes this side's copies)."""
        for name in self.NAMES:
            os.replace(self.staging(name), self.path(name))
        socket.send_fds(connection, [b"relays"], [self.listeners[name].fileno() for name in self.NAMES])
        self.handed.set()

    def serve(self, stop=None, timeout=RELAY_HANDOFF_SECONDS, clock=time.monotonic):
        """Hand the listeners over once (hand_over), to the first peer not refused, within TIMEOUT seconds or until
        STOP is set; then everything of this side is closed. True when they were handed over."""
        deadline = clock() + timeout
        try:
            self.handoff.settimeout(0.5)
            while not self.handed.is_set() and clock() < deadline and not (stop is not None and stop.is_set()):
                try:
                    connection, _ = self.handoff.accept()
                except socket.timeout:
                    continue
                except OSError as exc:
                    if accept_transient(exc):
                        continue
                    break
                with connection:
                    refused = self.refused(connection)
                    if refused:
                        print(f"agent-sandbox: the terminal relays' sockets were asked for and not given ({refused})",
                              file=sys.stderr)
                        continue
                    try:
                        connection.settimeout(10)
                        self.hand_over(connection)
                    except OSError as exc:
                        print(f"agent-sandbox: the terminal relays' sockets could not be handed to the guard ({exc})",
                              file=sys.stderr)
                        break
        finally:
            self.close()
        return self.handed.is_set()

    def close(self):
        handoff, self.handoff = self.handoff, None
        listeners, self.listeners = self.listeners, {}
        for listener in (*listeners.values(), handoff):
            if listener is not None:
                with contextlib.suppress(OSError):
                    listener.close()
        with contextlib.suppress(OSError):
            os.unlink(self.handoff_path)
        if not self.handed.is_set():  # never published: no name is left that looks like a relay's
            for name in self.NAMES:
                with contextlib.suppress(OSError):
                    os.unlink(self.staging(name))


def take_relays(handoff=RELAY_HANDOFF, timeout=RELAY_HANDOFF_SECONDS, targets=RELAY_FDS):
    """The guard, inside Firejail and before anything of the agent runs: the relays' two listening sockets from the
    supervisor (SealedRelays.serve), as this process's descriptors TARGETS (attach, shell), inherited by what it
    executes next (tmux_command's script, which gives each relay its own and closes them for everything else)."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(timeout)
        connect_long(client, handoff)
        message, fds, _, _ = socket.recv_fds(client, 64, len(targets) + 1)
    try:
        if message != b"relays" or len(fds) != len(targets) or \
                not all(stat.S_ISSOCK(os.fstat(fd).st_mode) for fd in fds):
            raise OSError(errno.EPROTO, "the supervisor did not hand over the two relay sockets")
        high = [fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, max(targets) + 16) for fd in fds]
    finally:
        for fd in fds:
            with contextlib.suppress(OSError):
                os.close(fd)
    for fd, target in zip(high, targets):
        os.dup2(fd, target, inheritable=True)
        os.close(fd)
    return tuple(targets)


PARTS = (
    "runtime_01_terminal_shell_mcp.py",
    "runtime_02_mcp_seccomp_isolation.py",
    "runtime_03_nested_logging.py",
    "runtime_04_proxy_memory_tls.py",
    "runtime_05_spend_websocket.py",
    "runtime_06_llm_requests.py",
    "runtime_07_llm_translate.py",
    "runtime_08_llm_traffic_packages_dns.py",
    "runtime_09_url_guard_attacks.py",
    "runtime_10_proxy_exchange.py",
    "runtime_11_proxy_server.py",
    "runtime_12_rules_hooks_nft.py",
    "runtime_13_mode_killswitch_control.py",
    "runtime_14_approvals_publish.py",
    "runtime_15_secret_guard_untrusted.py",
    "runtime_16_tcp_capture.py",
    "runtime_17_udp_relay.py",
    "runtime_18_quic.py",
    "runtime_19_name_follow.py",
    "runtime_20_publish_check.py",
    "runtime_21_package_guard.py",
)


class RuntimeParts:
    """This file's code is in parts (PARTS, beside it): each runs in this module's namespace, in order."""

    @staticmethod
    def run_part(file):
        """Run the part FILE in this module's namespace (its code: part_code, cached on the host alone)."""
        exec(part_code(Path(__file__).resolve().with_name(file)), globals())

    @classmethod
    def run_all(cls):
        for file in PARTS:
            cls.run_part(file)


RuntimeParts.run_all()

if __name__ == "__main__":
    SANDBOX_PROCESS = True  # (see there: only a process of the sandbox itself is filtered and judged)
    try:
        if len(sys.argv) > 1 and sys.argv[1] == "--internal-bootstrap":
            result = inner_bootstrap()
        elif len(sys.argv) > 2 and sys.argv[1] == "--internal-guard":
            result = inner_guard(json.loads(sys.argv[2]))
        elif len(sys.argv) > 4 and sys.argv[1] == "--internal-mcp-serve" and "--" in sys.argv[3:]:
            # SOCKET [--gateway BASE64-JSON] -- COMMAND (the command may hold a -- of its own)
            options, command = sys.argv[3:sys.argv.index("--", 3)], sys.argv[sys.argv.index("--", 3) + 1:]
            if not command or options and (len(options) != 2 or options[0] != "--gateway"):
                raise ValueError("usage: --internal-mcp-serve SOCKET [--gateway CONFIG] -- COMMAND")
            gateway = json.loads(base64.urlsafe_b64decode(options[1].encode())) if options else None
            # Not dumpable: the server it starts runs as the same user and must not reach the relay's stderr
            # (the records and questions) or its memory through /proc.
            with contextlib.suppress(OSError, AttributeError):
                ctypes.CDLL(None).prctl(4, 0, 0, 0, 0)  # PR_SET_DUMPABLE
            # In a server sandbox the work directory is /work; a catalog server's bridge runs on the host.
            result = mcp_serve(sys.argv[2], command, cwd="/work" if os.path.isdir("/work") else "/", gateway=gateway)
        elif len(sys.argv) == 3 and sys.argv[1] == "--internal-mcp-bridge":
            result = mcp_bridge(sys.argv[2])
        elif len(sys.argv) in (4, 5, 6) and sys.argv[1] == "--internal-proxy":
            # LOG_FD READY_FD [CHANNEL_FD [--no-ask]]: --no-ask, the channel only says who connects
            result = proxy_main(int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]) if len(sys.argv) >= 5 else None,
                                asking=sys.argv[5:] != ["--no-ask"])
        elif len(sys.argv) == 4 and sys.argv[1] == "--internal-hook":
            result = hook_client(sys.argv[2], sys.argv[3])
        elif len(sys.argv) == 5 and sys.argv[1] == "--internal-kit-hook":
            result = kit_hook(sys.argv[2], sys.argv[3], sys.argv[4])
        elif len(sys.argv) >= 2 and sys.argv[1] == "--internal-open":
            result = open_request(sys.argv[2:])
        elif len(sys.argv) >= 2 and sys.argv[1] == "--internal-privacy-check":
            result = privacy_precheck(sys.argv[2:])
        elif len(sys.argv) == 3 and sys.argv[1] == "--internal-git-credential":
            result = git_credential(sys.argv[2])
        elif len(sys.argv) == 3 and sys.argv[1] == "--internal-attach-relay":  # (a path, or fd:N: relay_listener)
            result = attach_relay(sys.argv[2], ["tmux", "attach", "-t", "sandbox"])
        # macOS: the host's sandbox-ai reaches the sockets in podman machine's VM through `podman exec`.
        elif len(sys.argv) == 3 and sys.argv[1] == "--internal-attach-client":
            try:
                result = attach_client(sys.argv[2])
            except RelayUnreachable:  # (said by the host's attach: what became of the session, not an errno)
                result = ATTACH_UNREACHABLE
        elif len(sys.argv) == 3 and sys.argv[1] == "--internal-shell-relay":
            result = shell_relay(sys.argv[2])
        elif len(sys.argv) >= 4 and sys.argv[1] == "--internal-shell-client" and sys.argv[3] in ("tty", "pipe"):
            try:
                result = shell_client(sys.argv[2], sys.argv[4:], tty=sys.argv[3] == "tty")
            except RelayUnreachable:  # (said by the host's shell: what became of the session, not an errno)
                result = SHELL_UNREACHABLE
        elif len(sys.argv) == 3 and sys.argv[1] == "--internal-attach-probe":
            result = attach_probe(sys.argv[2])
        elif len(sys.argv) == 2 and sys.argv[1] == "--internal-control-client":
            result = control_client()
        elif len(sys.argv) >= 2 and sys.argv[1] == "--untrusted":  # in the sandbox: a command without the agent's own
            result = untrusted(sys.argv[2:])
        elif len(sys.argv) >= 2 and sys.argv[1] == AGENT_CONFINE:  # the agent's program, in its tmux window
            result = agent_window_confine(sys.argv[2:])
        elif len(sys.argv) in (4, 5) and sys.argv[1] == AGENT_EXIT_ARG:  # the agent's window: how the agent ended
            result = write_agent_exit(*sys.argv[2:])
        elif len(sys.argv) in (3, 5) and sys.argv[1] == RECORD_END:  # the guard's account of the agent's end
            result = record_end(*sys.argv[2:])
        elif len(sys.argv) >= 2 and sys.argv[1] == EXCLUSIVE_TTY:  # the human's shell window
            result = exclusive_window(sys.argv[2:])
        else:
            print("sandbox-ai runtime: internal entry point; use sandbox-ai", file=sys.stderr)
            result = 2
        sys.exit(result if result >= 0 else 128 - result)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError, RecursionError) as exc:
        print(f"agent-sandbox: {exc}", file=sys.stderr)
        sys.exit(1)
