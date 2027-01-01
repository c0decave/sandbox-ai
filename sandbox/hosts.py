#!/usr/bin/env python3
"""sandbox-ai hosts: other machines (or Proxmox LXC containers) whose sandbox-ai this one manages over SSH.

  sandbox-ai hosts list [--json] [--cached|--refresh]  the hosts, "local" first, each with its sandbox-ai version
                                                       and whether an update is available (asked over SSH, kept
                                                       10 minutes; --cached asks no host)
  sandbox-ai hosts add NAME USER@HOST [--port N] [--identity FILE] [--description TEXT] [--command PATH]
                       [--update-sudo]
  sandbox-ai hosts set NAME [--ssh USER@HOST] [--port N] [--identity FILE] [--description TEXT] [--command PATH]
                       [--update-sudo on|off]          change its settings in place ("" takes an
                                                       optional one out; a new address's host key is
                                                       learnt anew)
  sandbox-ai hosts remove NAME
  sandbox-ai hosts test NAME [--json]                  SSH, the host's sandbox-ai version, its doctor
  sandbox-ai hosts update NAME...|--all [--version X.Y.Z [--allow-downgrade]] [--sudo] [--jobs N]
                       [--installation user|system|all] [--json]
                                                       the host's own `sandbox-ai update` (signed, as install.sh
                                                       installed it): old -> new version per host, a summary
  sandbox-ai hosts update NAME...|--all --mode off|notify|download|auto [--at HH:MM[-HH:MM]] [--json]
                                                       the host's own update mode (sandbox-ai update mode there,
                                                       its timer as the SSH user); hosts list shows each one's
  sandbox-ai hosts install NAME [--user|--system [--prefix DIR]] [--sudo|--no-sudo] [--from-here|--download
                       [--version X.Y.Z]] [--json]     install sandbox-ai there: this machine's copy (default) or
                                                       the signed release the host downloads; for the SSH user, or
                                                       for every user as root (SSH as root, or with sudo)
  sandbox-ai hosts uninstall NAME [--installation user|system] [--purge [--secrets] [--mcp-data]] [--stop-running]
                       [--sudo|--no-sudo] [--remove-from-list] [--dry-run] [--yes] [--json]
                                                       remove sandbox-ai there (its own sandbox-ai uninstall, after
                                                       its table of what goes and a question); the host stays in
                                                       the list unless --remove-from-list
  sandbox-ai hosts run NAME [--llm-tunnel yes|no|ask] -- ARGS...  `sandbox-ai ARGS` on that host (e.g. -- list --json);
                                                       a start whose --llm server NAME cannot reach: asked about a
                                                       tunnel from here (llm tunnel), closed with the start

The desktop app and the web interface (sandbox-ai web) use the same list (~/.config/sandbox-ai/hosts.json) and
reach each host the same way: SSH with your keys, never a password prompt (BatchMode), the host key learnt at the
first contact and checked strictly from then on, each argument quoted on its own. Nothing listens on the network
on the hosts: they only need sshd and sandbox-ai. A non-interactive SSH login reads no ~/.bashrc on Debian, so the
remote command runs ~/.local/bin/sandbox-ai (the SSH user's own installation, install.sh's place) when there is
one - the one a terminal there finds first, through the PATH block in ~/.bashrc - else the sandbox-ai on its PATH.

A host may have several installations: the user's own and a system one (PREFIX/lib/sandbox-ai, its commands in
PREFIX/bin), a pip or pipx one, a package. hosts list names each (--json: "installations", with the one a terminal
there runs and the one the app's commands run; "differ" when those are not the same one); update and uninstall take
--installation user|system for another one than the one the commands run.

A key file that others can read is refused by ssh ("UNPROTECTED PRIVATE KEY FILE"): add and test make your own
key files (the host's --identity, else ~/.ssh/id_*; regular files you own, never through a symbolic link)
private (0600), say so, and try the connection again; a key folder that others can write to is named, not
changed. An --identity lies in your HOME (a regular file, not a link) and is changed only if it holds a private
key. Writers of hosts.json (add, set, remove, the web interface) hold hosts_file_lock (hosts.json.lock beside it).

An update runs the host's own `sandbox-ai update`: install.sh's signed update of the installation there (a user
one in ~/.local/share/sandbox-ai, or a system one in PREFIX/lib/sandbox-ai, which needs root: --sudo, or the
host's update_sudo, runs it as `sudo -n`, which never asks for a password; when sudo wants one, a terminal asks:
this one, or a terminal tab of the app or the web interface). A checkout, a pip installation or a package is not
updated over SSH: it is named, with the way to update it. --all updates every host of the list (not this
machine: sandbox-ai update).

Standard library only.
"""
import argparse
import collections
import concurrent.futures
import contextlib
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import socket
import stat
import subprocess
import sys
import importlib.util
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent


def launch_log():
    """launchlog.py, the one copy of this process (launcher.log; DEBUG lines with SANDBOX_AI_DEBUG=1)."""
    loaded = sys.modules.get("sandbox_ai_launchlog")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_launchlog", HERE / "launchlog.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        loaded = sys.modules.setdefault("sandbox_ai_launchlog", module)
    return loaded


LOG = launch_log()
LOCAL = "local"


def _hosts_artex():
    """hosts_artex.py beside this file (ARTEX's words of `hosts run`), loaded once."""
    loaded = sys.modules.get("sandbox_ai_hosts_artex")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_hosts_artex", HERE / "hosts_artex.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        loaded = sys.modules.setdefault("sandbox_ai_hosts_artex", module)
    return loaded


artex_tunnel_option, artex_start, artex_port_of, local_port_for = (
    getattr(_hosts_artex(), name) for name in ("artex_tunnel_option", "artex_start", "artex_port_of", "local_port_for"))
NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}")
TARGET = re.compile(r"(?:[A-Za-z0-9_][A-Za-z0-9_.-]{0,31}@)?(?:[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?|\[[0-9A-Fa-f:.]+\])")
COMMAND = re.compile(r"[A-Za-z0-9_./~-]{1,200}")
CONNECT_TIMEOUT = 10
LIMIT = 1 << 20
KEYS = {"ssh", "port", "identity", "description", "command", "update_sudo"}
# The keys ssh tries without -i (ssh_config's IdentityFile defaults).
DEFAULT_KEYS = ("id_rsa", "id_ecdsa", "id_ecdsa_sk", "id_ed25519", "id_ed25519_sk", "id_dsa")
# What ssh says about a key file others can read (it then ignores the key).
TOO_OPEN = re.compile(r"Permissions 0?[0-7]{3,4} for '([^'\n]{1,4096})' are too open"
                      r"|Load key \"([^\"\n]{1,4096})\": bad permissions")
HOMES = ("/home/", "/root/", "/Users/", "/var/home/")  # a lib/sandbox-ai below them is a user's own
STATUS_TTL = 600  # seconds a host's version and update check are kept (hosts list)
UPDATE_TIMEOUT = 900
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:[.+-][0-9A-Za-z.+-]+)?")
# What sudo -n says when it would need a password (or a terminal to ask for one), and when it is not allowed.
SUDO_PASSWORD = ("a password is required", "a terminal is required", "no tty present", "askpass")
SUDO_REFUSED = ("not in the sudoers", "is not allowed to run sudo", "may not run sudo")
# The README's command: the release's install.sh, which carries the release keys (the file on main carries none)
INSTALL_HINT = ("install it there with install.sh (see the README: curl -fsSL https://github.com/c0decave/sandbox-ai/"
                "releases/latest/download/install.sh | bash); it updates signed from then on")


def config_file():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "hosts.json"


def known_hosts_file():
    """sandbox-ai's own known_hosts: the keys of the hosts it manages, apart from yours (~/.ssh/known_hosts is
    read too, for keys you accepted already)."""
    return config_file().with_name("known_hosts")


def printable(text):
    """TEXT safe for a terminal: the launcher's printable, control, bidi and other non-printable characters escaped (a
    test keeps both the same; the launcher took a third of `hosts list` to load for it)."""
    return "".join(c if c in "\n\t" or c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256
                   else f"\\u{ord(c):04x}" for c in str(text))


def check(name, entry):
    """ENTRY (a host of the file) checked: {"ssh", "port", "identity", "description", "command"}."""
    if not isinstance(name, str) or not NAME.fullmatch(name) or name == LOCAL:
        raise ValueError(f"{printable(name)!r}: a host's name is 1-32 of a-z, 0-9, '_', '-' (not {LOCAL})")
    if not isinstance(entry, dict) or set(entry) - KEYS:
        raise ValueError(f"host {name}: allowed keys are {', '.join(sorted(KEYS))}")
    target = entry.get("ssh")
    if not isinstance(target, str) or not TARGET.fullmatch(target) or target.startswith("-"):
        raise ValueError(f"host {name}: ssh is USER@HOST or HOST: {printable(target)!r}")
    port = entry.get("port", 22)
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise ValueError(f"host {name}: port is 1-65535")
    identity = entry.get("identity")
    if identity is not None:
        check_identity(name, identity)
    description = entry.get("description", "")
    if not isinstance(description, str) or len(description) > 200 or not description.isprintable():
        raise ValueError(f"host {name}: description is one line of at most 200 characters")
    command = entry.get("command")
    if command is not None and (not isinstance(command, str) or not COMMAND.fullmatch(command)
                                or command.startswith("-") or "~" in command.removeprefix("~/")):
        raise ValueError(f"host {name}: command is the path of sandbox-ai there (absolute, or ~/..., not starting "
                         "with '-')")
    update_sudo = entry.get("update_sudo", False)
    if not isinstance(update_sudo, bool):
        raise ValueError(f"host {name}: update_sudo is true or false")
    return {"ssh": target, "port": port, **({"identity": identity} if identity else {}),
            "description": description, **({"command": command} if command else {}),
            **({"update_sudo": True} if update_sudo else {})}


def check_identity(name, identity):
    """Refuse host NAME's IDENTITY (its key file, for ssh -i) unless it is an absolute path (or ~/...) inside your
    HOME, also with its links resolved, and, if it exists, a regular file (not a symbolic link, a folder or a
    device): add and test make the key file private (0600), which must never reach a file elsewhere."""
    if not isinstance(identity, str) or any(c in identity for c in "\n\r\0") or not identity \
            or not os.path.isabs(os.path.expanduser(identity)):
        raise ValueError(f"host {name}: identity is an absolute path (or ~/...)")
    home = os.path.normpath(str(Path.home()))
    path = os.path.normpath(os.path.expanduser(identity))
    real_home, real = os.path.realpath(home), os.path.realpath(path)

    def below(inner, outer):
        return inner.startswith(outer.rstrip("/") + "/") and inner != outer
    if not below(path, home) or not below(real, real_home):
        raise ValueError(f"host {name}: identity {printable(identity)} lies outside your HOME ({printable(home)}); "
                         "give a key file there, e.g. ~/.ssh/id_ed25519")
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return  # not there (yet): ssh says so at the connection
    except OSError as exc:
        raise ValueError(f"host {name}: identity {printable(identity)}: {exc.strerror}") from None
    if not stat.S_ISREG(info.st_mode):
        kind = "a symbolic link" if stat.S_ISLNK(info.st_mode) else "not a regular file"
        raise ValueError(f"host {name}: identity {printable(identity)} is {kind}; give the key file itself")


HOSTS_LOCK_TIMEOUT = 15  # seconds hosts_file_lock waits for another writer of hosts.json
_held_locks = threading.local()


@contextlib.contextmanager
def hosts_file_lock(path=None, timeout=HOSTS_LOCK_TIMEOUT):
    """Hold the lock for a read-modify-write of hosts.json (PATH, else config_file()): an flock on PATH.lock
    beside it (0600, this user's, never through a symbolic link), so that the CLI, the app and the web interface
    never lose each other's change. Reentrant within a thread (save() takes it as well); waits at most TIMEOUT
    seconds for another writer, then a ValueError. Yields PATH."""
    path = Path(path or config_file())
    held = getattr(_held_locks, "paths", None)
    if held is None:
        held = _held_locks.paths = set()
    key = str(path.absolute())
    if key in held:
        yield path
        return
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = path.with_name(path.name + ".lock")
    fd = os.open(lock, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
            raise ValueError(f"{printable(lock)}: not a regular file of yours; remove it")
        if stat.S_IMODE(info.st_mode) & 0o077:
            os.fchmod(fd, 0o600)
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if exc.errno not in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EACCES):
                    raise
                if time.monotonic() >= deadline:
                    raise ValueError(f"{printable(path)} is being changed by another sandbox-ai (the app, the web "
                                     "interface or a command); try again") from None
                time.sleep(0.05)
        held.add(key)
        try:
            yield path
        finally:
            held.discard(key)
    finally:
        os.close(fd)  # (and with it the lock)


def load(path=None):
    """{name: host} of the file; an empty list when there is none. A damaged file is an error, never half read."""
    path = Path(path or config_file())
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return {}
    with os.fdopen(fd, "rb") as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError(f"{path}: too large")
    try:
        document = json.loads(data.decode("utf-8"))
    except RecursionError:  # (nested deeper than Python reads: damaged)
        raise ValueError(f"{path}: not valid JSON (nested too deeply)") from None
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValueError(f"{path}: not valid JSON ({exc})") from None
    hosts = document.get("hosts") if isinstance(document, dict) else None
    if not isinstance(hosts, dict):
        raise ValueError(f"{path}: {{\"version\": 1, \"hosts\": {{NAME: {{\"ssh\": \"USER@HOST\"}}}}}}")
    return {name: check(name, entry) for name, entry in hosts.items()}


def save(hosts, path=None):
    """Write HOSTS to the file, atomically, under hosts_file_lock (a read-modify-write holds it around its load()
    as well)."""
    path = Path(path or config_file())
    with hosts_file_lock(path):
        fd, temporary = tempfile.mkstemp(prefix=".hosts-", dir=path.parent)
        try:
            with os.fdopen(fd, "w") as stream:
                os.fchmod(stream.fileno(), 0o600)
                json.dump({"version": 1, "hosts": hosts}, stream, indent=2)
                stream.write("\n")
            os.replace(temporary, path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise


def entries(path=None):
    """[{"name", "kind", ...}]: this machine, then each host of the file."""
    return [{"name": LOCAL, "kind": "local", "description": "this machine"},
            *({"name": name, "kind": "ssh", **entry} for name, entry in sorted(load(path).items()))]


# One SSH connection per host, shared by the commands that follow within a minute (the web interface and the app
# poll every few seconds: each would pay a full handshake otherwise). The master is started on its own, detached
# from every pipe (a master that ssh backgrounds itself keeps the first command's stderr open), in a folder that is
# this user's alone: XDG_RUNTIME_DIR/sandbox-ai/ssh, else (macOS) ~/Library/Caches/sandbox-ai/ssh, else
# $TMPDIR/sandbox-ai-UID/ssh (each folder sandbox-ai makes 0700 and checked to be the user's).
# The app, the web interface and the CLI are separate processes: a lock file beside the socket (flock) lets one of
# them at a time check, clean up and start a host's master; a command that finds it taken connects on its own
# meanwhile (through the master if one answers) instead of waiting. A start that failed is not tried again for
# MASTER_RETRY seconds (the lock file keeps its time for the other processes); commands connect on their own
# meanwhile. The start is spent out of the command's own timeout. A command through the master that fails as ssh
# (exit status 255), or gets no answer at all, is tried once more on its own connection and the master is asked to
# exit: one whose TCP connection died still answers -O check. SANDBOX_AI_SSH_MULTIPLEX=0 switches it off.
CONTROL_PERSIST = 60
MASTER_RETRY = 60
CONNECTION = ("ssh", "port", "identity", "command")  # what a shared connection is made for (its socket's name)
# A socket's path is at most 104 bytes on macOS (108 on Linux), and ssh binds PATH.<16 random characters> first.
SOCKET_LIMIT = 104 - 1 - 17
_failed = {}  # str(control path) -> time.monotonic() of a master start that failed in this process
_failed_lock = threading.Lock()
# A shared connection that carried a command of this process less than MASTER_TRUSTED seconds ago (well inside its
# ControlPersist) is used without asking it first - `ssh -O check`, a process for each command: the web interface's
# polls asked it before every read (performance round 0.2.92, remote: 2 -> 1 ssh per command; the app does the same).
MASTER_TRUSTED = 30
_carried = {}  # str(control path) -> time.monotonic() when a command through it ended (one per host: bounded)


def temp_root(base=None, make=True):
    """BASE/sandbox-ai-UID (BASE: $TMPDIR, else /tmp) when it is this user's folder (made 0700 when MAKE; not a link,
    nobody else's, no bit for others) - else, when another user made it first or it is a link, the user's own
    $XDG_CACHE_HOME/sandbox-ai/run (~/.cache: nobody else can make that; made 0700 when MAKE): never a folder another
    user owns. (hosts.temp_root, secret_store.temp_root and remotefs.temp_root are the same.)"""
    temporary = Path(base or os.environ.get("TMPDIR") or "/tmp") / f"sandbox-ai-{os.getuid()}"
    try:
        if make:
            with contextlib.suppress(FileExistsError):
                os.mkdir(temporary, 0o700)
        info = os.lstat(temporary)
    except FileNotFoundError:
        return temporary  # (not made yet: a question makes nothing)
    except OSError:
        info = None
    if info is not None and stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077:
        return temporary
    cache = os.environ.get("XDG_CACHE_HOME") or ""
    fallback = Path(cache if os.path.isabs(cache) else Path.home() / ".cache") / "sandbox-ai" / "run"
    if make:
        with contextlib.suppress(OSError):
            fallback.mkdir(mode=0o700, parents=True, exist_ok=True)
    return fallback


def control_folders(platform=None):
    """[(folder, mode bits it must not have)]: the folders sandbox-ai makes for the control sockets, the socket
    folder last (see above)."""
    platform = platform or sys.platform
    if os.environ.get("XDG_RUNTIME_DIR"):  # the user's alone (0700, by its definition)
        top = [(Path(os.environ["XDG_RUNTIME_DIR"]) / "sandbox-ai", 0o002)]
    elif platform == "darwin":
        top = [(Path.home() / "Library" / "Caches" / "sandbox-ai", 0o022)]
    else:
        top = [(temp_root(make=False), 0o077)]  # (another user's sandbox-ai-UID is never used: temp_root)
    return [*top, (top[0][0] / "ssh", 0o077)]


def private_folder(folder, forbidden):
    """FOLDER made (0700) unless it exists; True when it is a folder of this user's (not a symbolic link) without
    the mode bits FORBIDDEN."""
    with contextlib.suppress(FileExistsError):
        os.mkdir(folder, 0o700)
    info = os.lstat(folder)
    return stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & forbidden


def control_path(entry, platform=None):
    """The control socket for ENTRY's connection, or None (switched off, no private folder for it, a path too long
    for a socket or one ssh would read differently)."""
    if os.environ.get("SANDBOX_AI_SSH_MULTIPLEX", "1") == "0":
        return None
    folders = control_folders(platform)
    key = hashlib.sha256(json.dumps([entry.get(name) for name in CONNECTION]).encode()).hexdigest()[:16]
    path = folders[-1][0] / key
    if len(os.fsencode(path)) > SOCKET_LIMIT or re.search(r"[\s\"'%]", str(path)):
        return None
    try:
        if platform == "darwin" or (platform is None and sys.platform == "darwin") or \
                folders[0][0].name == "run":  # ~/Library/Caches, the cache's sandbox-ai (temp_root's fallback)
            folders[0][0].parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not all(private_folder(folder, forbidden) for folder, forbidden in folders):
            return None
    except OSError:
        return None
    return path


# A forward of a Unix socket on a host to one here (the app shows the browser of a start on another host through it:
# `ssh -N -L LOCAL:REMOTE`). One folder per forward, 0700 under the control folders' top (XDG_RUNTIME_DIR/sandbox-ai/fwd,
# ~/Library/Caches/sandbox-ai/fwd on macOS), never a path a sandbox mounts; its socket's path at most SOCKET_LIMIT bytes
# (104 on macOS).
FORWARD_REMOTE = re.compile(r"/[A-Za-z0-9_.@+=,~/-]{1,4000}")


def socket_size(platform=None):
    """The size of a socket's path on this machine (sun_path): 104 bytes on macOS and the BSDs, 108 on Linux."""
    platform = sys.platform if platform is None else platform
    return 108 if platform.startswith("linux") else 104


def forward_problem(remote, platform=None):
    """Why REMOTE (the path of a socket on the host, as that host's own record names it) is not forwarded, or None: a
    host chooses it, and ssh reads LOCAL:REMOTE by its colons. This machine's ssh also refuses a REMOTE as long as a
    socket's path here may be (socket_size) - with only "Bad local forwarding specification" (live 2027-01-01)."""
    if not isinstance(remote, str) or not FORWARD_REMOTE.fullmatch(remote) or ".." in remote.split("/"):
        return "not a plain absolute path"
    size, most = len(os.fsencode(remote)), socket_size(platform) - 1
    if size > most:
        return (f"its path there is too long for this machine's ssh to forward ({size} bytes, at most {most}): a "
                "shorter XDG_STATE_HOME on that host makes it shorter")
    return None


def forward_folder(platform=None):
    """A new folder (0700, this user's alone, nobody else's, never a link) for one forward's socket, and the socket's
    path in it, as (folder, socket); ValueError when no private folder can be made or its socket's path is too long."""
    top = control_folders(platform)[0]
    for parent, forbidden in (top, (temp_root(), 0o077)):
        try:
            parent.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            if not private_folder(parent, forbidden) or not private_folder(parent / "fwd", 0o077):
                continue
            folder = parent / "fwd" / os.urandom(4).hex()
            socket_path = folder / "v.sock"
            if len(os.fsencode(socket_path)) > SOCKET_LIMIT or re.search(r"[\s\"':%]", str(socket_path)):
                continue
            os.mkdir(folder, 0o700)
            return folder, socket_path
        except OSError:
            continue
    raise ValueError("no private folder for the forward's socket (its path would be too long for a socket)")


def forward_argv(name, local, remote, path=None, platform=None):
    """The command line that forwards the socket REMOTE on host NAME to the socket LOCAL here: this host's own ssh
    settings (ssh_base: its identity, port, known_hosts, ConnectTimeout, keep-alives, no prompt), on a connection of
    its own (never the shared one: the forward ends with the process), ExitOnForwardFailure, a stale LOCAL replaced.
    ValueError: no such host, a path ssh would read differently."""
    problem = forward_problem(remote, platform)
    if problem:
        raise ValueError(f"{remote!r}: {problem}")
    if not isinstance(local, (str, os.PathLike)) or not os.path.isabs(local) or re.search(r"[\s\"':%\0]", str(local)):
        raise ValueError(f"{local!r}: not a plain absolute path")
    hosts = load(path)
    if name not in hosts:
        raise ValueError(f"no host {printable(name)}; see: sandbox-ai hosts list")
    base = ssh_base(hosts[name])
    return [*base[:-2], "-o", "ControlMaster=no", "-o", "ControlPath=none", "-o", "ExitOnForwardFailure=yes",
            "-o", "StreamLocalBindUnlink=yes", "-N", "-L", f"{local}:{remote}", "--", base[-1]]


def master_lock(path):
    """An open descriptor of PATH.lock (made 0600, never through a symbolic link, this user's), or None."""
    try:
        fd = os.open(f"{path}.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    except OSError:
        return None
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        os.close(fd)
        return None
    return fd


def master_failed(path, fd=None):
    """Whether a master start for PATH failed less than MASTER_RETRY seconds ago, in this process or (its time in
    the lock file FD) in another one."""
    with _failed_lock:
        when = _failed.get(str(path))
    if when is not None and time.monotonic() - when < MASTER_RETRY:
        return True
    if fd is None:
        return False
    try:
        noted = float(os.pread(fd, 32, 0).decode("ascii") or "nan")
    except (OSError, ValueError, UnicodeDecodeError):
        return False
    return -1 < time.time() - noted < MASTER_RETRY  # (-1: the time as written, rounded)


def note_master(path, fd, ok):
    """Remember whether the master start for PATH worked (in this process, and in the lock file FD)."""
    with _failed_lock:
        if ok:
            _failed.pop(str(path), None)
        else:
            _failed[str(path)] = time.monotonic()
    with contextlib.suppress(OSError):
        os.ftruncate(fd, 0)
        if not ok:
            os.pwrite(fd, f"{time.time():.3f}".encode(), 0)


def ensure_master(entry, path, runner=subprocess.run, deadline=None):
    """Whether commands for ENTRY go through the shared connection at PATH: one answers there, this call started
    it, or another process or thread is checking or starting it right now and one may answer (the command then
    uses it if it does, else connects on its own). False when it could not be started (or failed less than
    MASTER_RETRY seconds ago): the command connects on its own, as without multiplexing. DEADLINE
    (time.monotonic()) bounds the check and the start: they are spent out of the command's own timeout."""
    def budget(limit):
        return limit if deadline is None else min(limit, deadline - time.monotonic())
    if master_failed(path) or budget(1) < 1:
        return False
    fd = master_lock(path)
    if fd is None:
        return False
    try:
        if master_failed(path, fd):
            return False
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno not in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EACCES):
                return False
            # Another process or thread checks or starts it: never wait for that (an unreachable host would
            # hold every poll for its whole ConnectTimeout).
            return path.exists()
        base = ssh_base(entry, control=path)
        check = [base[0], *base[1:-2], "-O", "check", "--", entry["ssh"]]
        try:
            if path.exists() and runner(check, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL, timeout=budget(10)).returncode == 0:
                note_master(path, fd, True)
                return True
            if budget(1) < 1:
                return False
            # Under the lock nobody else is starting a master here: a socket that does not answer is one that
            # ended (or never finished starting).
            with contextlib.suppress(FileNotFoundError):
                if path.is_socket():
                    path.unlink()
            plain = ssh_base(entry)
            start = [plain[0], *plain[1:-2], "-o", f"ControlPath={path}", "-o", "ControlMaster=yes",
                     "-o", f"ControlPersist={CONTROL_PERSIST}", "-f", "-N", "--", entry["ssh"]]
            ok = runner(start, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        timeout=budget(CONNECT_TIMEOUT + 5)).returncode == 0
        except (OSError, subprocess.TimeoutExpired) as exc:
            LOG.debug("hosts", f"the shared SSH connection to {entry['ssh']} could not be checked or started", exc)
            ok = False
        if not ok:
            LOG.debug("hosts", f"no shared SSH connection to {entry['ssh']}: each command connects on its own")
        note_master(path, fd, ok)
        return ok
    finally:
        os.close(fd)  # (and with it the lock)


def master_carried(path):
    """Whether the shared connection at PATH carried a command of this process less than MASTER_TRUSTED seconds ago
    (and its socket is there): used then without `ssh -O check`."""
    with _failed_lock:
        when = _carried.get(str(path))
    return when is not None and time.monotonic() - when < MASTER_TRUSTED and path.exists()


def live_master(name, path=None, runner=subprocess.run):
    """(entry, control socket) of host NAME's shared connection when one answers right now - it carried a command of
    this process a moment ago (master_carried), or `ssh -O check` (answered by the master on this machine: no round
    trip to the host) - else None; never one started here. `hosts run` without a terminal goes through it (a
    connection of its own costs the whole handshake: 0.29 s of 0.4 s on a LAN; performance round 0.2.92, remote p2)."""
    if name == LOCAL:
        return None
    entry = load(path).get(name)
    control = control_path(entry) if entry else None
    if control is None or not control.exists() or master_failed(control):
        return None
    if master_carried(control):
        return entry, control
    base = ssh_base(entry, control=control)
    try:
        ok = runner([base[0], *base[1:-2], "-O", "check", "--", entry["ssh"]], stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        ok = False
    return (entry, control) if ok else None


def note_carried(path, ok):
    """Remember that the shared connection at PATH carried a command just now (OK), or forget it (it failed: the next
    command asks it first)."""
    with _failed_lock:
        if ok:
            _carried[str(path)] = time.monotonic()
        else:
            _carried.pop(str(path), None)


def stop_master(entry, path=None, runner=subprocess.run, timeout=5, how="exit"):
    """Ask the shared connection for ENTRY (at PATH, else its usual place) to exit (HOW "exit": its sessions end
    too; for a host that was removed or whose connection settings changed) or to stop taking new sessions (HOW
    "stop": the commands running through it go on; for a master that seems dead). Best effort, at most TIMEOUT
    seconds."""
    path = path or control_path(entry)
    if path is None or not path.exists():
        return False
    note_carried(path, False)
    try:
        base = ssh_base(entry, control=path)
        return runner([base[0], *base[1:-2], "-O", how, "--", entry["ssh"]], stdin=subprocess.DEVNULL,
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout).returncode == 0
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False


def ssh_base(entry, tty=False, control=None):
    """The ssh command line for ENTRY up to the remote command: no prompt, the host key strictly checked once
    known (the first key is learnt: accept-new), into sandbox-ai's own known_hosts as well."""
    known = known_hosts_file()
    if '"' in str(known):
        raise ValueError(f"{known}: a path with a double quote cannot be given to ssh")
    known.parent.mkdir(mode=0o700, parents=True, exist_ok=True)  # accept-new writes the first key there
    options = ["-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new",
               # Quoted for ssh's own word splitting: a path with a space would otherwise be two files, neither of
               # them sandbox-ai's, and accept-new would accept any key at every connection.
               "-o", f'UserKnownHostsFile="{known}" "~/.ssh/known_hosts"', "-o", f"ConnectTimeout={CONNECT_TIMEOUT}",
               "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=4", "-p", str(entry["port"])]
    if entry.get("identity"):
        options += ["-o", "IdentitiesOnly=yes", "-i", os.path.expanduser(entry["identity"])]
    if control is not None:
        # Use the shared connection if it answers, else connect as usual (never become a master here).
        options += ["-o", f"ControlPath={control}", "-o", "ControlMaster=no"]
    if tty:
        # A terminal (a tab of the app, the web's, a terminal window) shows what ssh says too: with a terminal it says
        # "Connection to HOST closed." at every end - noise under the command's own output (user report 2026-11-19).
        # Its errors (refused, no key, a changed host key) are still said.
        options += ["-o", "LogLevel=ERROR"]
    return ["ssh", "-tt" if tty else "-T", *options, "--", entry["ssh"]]


SUDO = {"batch": "sudo -n -- ", "prompt": "sudo -- "}


def command_word(command):
    """A host's own COMMAND for the remote shell, quoted; a leading ~/ as "$HOME"/ (a quoted ~ is not expanded, so
    ~/bin/sandbox-ai would name a folder called ~)."""
    if command.startswith("~/"):
        return '"$HOME"/' + shlex.quote(command[2:])
    return shlex.quote(command)


# The one line ssh hands the remote user's login shell ($SHELL -c LINE) is read by that shell, whichever it is: sh,
# bash, zsh, but also fish (inside '...' it takes \' and \\ as escapes, and has no if/then) or csh and tcsh (a line
# break inside '...' is an error there, ! is history). shlex.quote is POSIX only. So the line is always
# /bin/sh -c '...' with the script inside in characters each of them reads alike - printable ASCII but ' " \ $ `
# and ! - and every other byte as \0NNN, which sh itself turns back into the script (printf %b, POSIX) and runs.
# No login shell parses an argument, and none needs to be POSIX.
NEUTRAL_PLAIN = frozenset(chr(code) for code in range(32, 127)) - set("'\"\\$`!")


NEUTRAL_HEAD, NEUTRAL_TAIL = "/bin/sh -c 'v=$(printf %b \"", "X\"); eval \"${v%X}\"'"

# What every script for a host begins with: the folders tools are usually in, behind the PATH the command got (never
# before it: what was found stays the one found), each only when it exists and is not there yet. A command over SSH
# reads no login file: on macOS its PATH is /usr/bin:/bin:/usr/sbin:/sbin, without Homebrew (~/.zprofile adds it for
# login shells only) - sandbox-ai there said "Podman: not found" beside a running podman machine, and a fix the app
# ran there (`brew install ...`, `podman machine start`) ended in "command not found" (live audit 2026-12-25, R2).
# The same folders as main.USUAL_FOLDERS (sandbox-ai itself, however it was started).
PATH_HEAD = ('for d in /opt/homebrew/bin /opt/homebrew/sbin /usr/local/bin /usr/local/sbin "$HOME/.local/bin"; do '
             'case ":$PATH:" in *":$d:"*) ;; *) if [ -d "$d" ]; then PATH="$PATH:$d"; fi ;; esac; done; export PATH; ')


def neutral_command(script):
    """The line for ssh that runs the POSIX sh SCRIPT on the remote host whatever the login shell there is, with
    the usual tool folders on its PATH (PATH_HEAD)."""
    if script.startswith(PATH_HEAD):
        script = script[len(PATH_HEAD):]
    encoded = "".join(char if char in NEUTRAL_PLAIN else
                      "".join(f"\\0{byte:03o}" for byte in char.encode("utf-8", "surrogateescape"))
                      for char in PATH_HEAD + script)
    # (X: command substitution drops the script's last line breaks, never the X after them.)
    return f"{NEUTRAL_HEAD}{encoded}{NEUTRAL_TAIL}"


def neutral_script(line, head=False):
    """The script of a LINE neutral_command made (what the remote sh runs; with its PATH_HEAD only when HEAD), or
    None for another line."""
    if not (line.startswith(NEUTRAL_HEAD) and line.endswith(NEUTRAL_TAIL)):
        return None
    encoded = line[len(NEUTRAL_HEAD):len(line) - len(NEUTRAL_TAIL)].encode("utf-8", "surrogateescape")
    script = re.sub(rb"\\0([0-7]{3})", lambda match: bytes([int(match.group(1), 8)]), encoded).decode(
        "utf-8", "surrogateescape")
    return script[len(PATH_HEAD):] if script.startswith(PATH_HEAD) and not head else script


# The sandbox-ai a host's commands run when its entry names none (--command): the SSH user's own installation
# (install.sh's ~/.local/bin/sandbox-ai) when there is one, else the one on the PATH of the SSH command. A terminal
# there finds the same: install.sh's PATH block (and Debian's, Fedora's ~/.profile) put ~/.local/bin first - but a
# non-interactive SSH command reads none of them, and found a system installation in /usr/local/bin instead (user
# report 2026-11-23: the terminal on coding-101 ran the user's 0.1.188, the app's commands and its Update the system's
# 0.1.234). Every command of the app, its terminals and its checks (a start's --help) goes to this one.
OWN_COMMAND = '"$HOME/.local/bin/sandbox-ai"'
# An installation's own command (hosts.installations: DATA/current/sandbox-ai of install.sh's user or system one).
EXECUTABLE = re.compile(r"/[^\0\n\r]{1,400}/current/sandbox-ai")


# The variables a command line for a host may carry to its sandbox-ai there (ssh passes none): the desktop app's
# tag of the terminal tab a start runs in, by which it finds the start's session (run.json app_tab).
# ... and the name `hosts run` knows this host by (via_host.py: the host's sandbox-ai then names its hint commands as
# this machine types them, `sandbox-ai hosts run NAME -- ...`).
# ... and the notes of what worked (launchlog.note) in debug mode: this machine's --debug, SANDBOX_AI_DEBUG or a front
# end's debug setting (SANDBOX_AI_NOTES) asks the host's sandbox-ai for them too.
# ... and what the terminal the command runs in lets the sandbox's output do (runtime.TerminalFilter): the app's tab and
# the web page's terminal ask before a program puts text on the clipboard, so their attach and shell pass a clipboard
# text on - on a host too (without it the host's attach held every copy back: no Copy to the clipboard bar, the user
# 2026-12-28).
VIA_HOST_ENV = "SANDBOX_AI_VIA_HOST"
NOTES_ENV = "SANDBOX_AI_NOTES"
TERMINAL_FILTER_ENV = "SANDBOX_AI_TERMINAL_FILTER"
REMOTE_ENV = frozenset({"SANDBOX_AI_APP_TAB", VIA_HOST_ENV, NOTES_ENV, TERMINAL_FILTER_ENV})
REMOTE_ENV_VALUE = re.compile(r"[A-Za-z0-9]{1,64}")
REMOTE_ENV_VALUES = {VIA_HOST_ENV: re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"),  # (a host's name: no shell word)
                     TERMINAL_FILTER_ENV: re.compile(r"on|clipboard|strict|off")}


# The terminal filter's "clipboard" came with 0.2.80 (runtime.TERMINAL_FILTERS): an older sandbox-ai reads a value it
# does not know as "strict", which also holds back the terminal's answers to a program's queries - a crossterm agent
# then waits for them for ever (0.2.90 review M3). "on", "strict" and "off" every version with the filter knows.
TERMINAL_CLIPBOARD_SINCE = (0, 2, 80)


def asking_terminal_env(environ=None, host=LOCAL, path=None):
    """{TERMINAL_FILTER_ENV: ...} for a terminal that asks before it writes the clipboard: "clipboard", or the choice
    made in ENVIRON (default this process's); a choice that is none of the filter's counts as "strict", as there.
    HOST: where the command runs - "clipboard" only to one whose sandbox-ai is known to take it
    (TERMINAL_CLIPBOARD_SINCE, its last status: known_version); to another, nothing ({}), as before."""
    choice = ((os.environ if environ is None else environ).get(TERMINAL_FILTER_ENV) or "").strip().lower()
    value = "clipboard" if not choice else choice if REMOTE_ENV_VALUES[TERMINAL_FILTER_ENV].fullmatch(choice) \
        else "strict"
    if value == "clipboard" and host != LOCAL:
        key = known_version(host, path)[1]
        if key is None or key < TERMINAL_CLIPBOARD_SINCE:
            return {}
    return {TERMINAL_FILTER_ENV: value}


def remote_exports(env):
    """The script's first words for ENV ({name: value} of REMOTE_ENV): "export NAME=VALUE; " each; ValueError for
    another name or a value that is not letters and digits."""
    words = ""
    for name, value in sorted((env or {}).items()):
        if name not in REMOTE_ENV or not isinstance(value, str) or \
                not REMOTE_ENV_VALUES.get(name, REMOTE_ENV_VALUE).fullmatch(value):
            raise ValueError(f"not a variable for a host's command: {printable(str(name))[:80]}")
        words += f"export {name}={value}; "
    return words


def remote_command(entry, args, sudo=None, executable=None, env=None):
    """The one string ssh hands the remote shell (neutral_command: whatever login shell the user has there):
    sandbox-ai with ARGS, each quoted; the host's own command (--command), else ~/.local/bin/sandbox-ai, else the one
    on PATH (OWN_COMMAND); EXECUTABLE: that installation's own command instead (installations: update and uninstall
    of the one chosen). SUDO: "batch" runs it as `sudo -n` (refused rather than asking for a password), "prompt" as
    `sudo` (in a terminal, which asks); sandbox-ai's path is found as you either way. ENV: variables of REMOTE_ENV
    exported first (remote_exports)."""
    exports = remote_exports(env)
    if exports:
        inner = remote_command(entry, args, sudo, executable)
        return neutral_command(exports + neutral_script(inner))
    quoted = " ".join(shlex.quote(str(arg)) for arg in args)
    prefix = SUDO[sudo] if sudo else ""
    if executable is not None:
        if not EXECUTABLE.fullmatch(executable) or "/../" in executable:
            raise ValueError(f"not an installation's command: {printable(executable)[:200]}")
        return neutral_command(f"exec {prefix}{shlex.quote(executable)} {quoted}".rstrip())
    if entry.get("command"):
        return neutral_command(f"exec {prefix}{command_word(entry['command'])} {quoted}".rstrip())
    if sudo:
        return neutral_command(f'if [ -x {OWN_COMMAND} ]; then exec {prefix}{OWN_COMMAND} {quoted}; else exec '
                               f'{prefix}"$(command -v sandbox-ai || echo sandbox-ai)" {quoted}; fi')
    return neutral_command(f'if [ -x {OWN_COMMAND} ]; then exec {OWN_COMMAND} {quoted}; '
                           f'else exec sandbox-ai {quoted}; fi')


def argv(name, args, tty=False, path=None, sudo=None, control=None, executable=None, env=None, notes=None):
    """The command line that runs `sandbox-ai ARGS` on host NAME (LOCAL: this machine's sandbox-ai); SUDO,
    EXECUTABLE, ENV: see remote_command (ENV: for another host only; here the caller's own environment holds it).
    NOTES: the host's sandbox-ai says its notes of what worked (SANDBOX_AI_NOTES; default: in debug mode here)."""
    if any(not isinstance(arg, str) or "\0" in arg for arg in args):
        raise ValueError("an argument is not a string without NUL")
    if args and not args[0].strip():  # (never sent: there it is only "unknown command ''")
        raise ValueError("no agent or command given (the first word is empty): name the agent to start or a command")
    if sudo not in (None, *SUDO):
        raise ValueError(f"sudo is one of {', '.join(SUDO)}")
    if name == LOCAL:
        # launcher/main.py runs main.py from its cached bytecode (12 ms of each command the web interface runs every
        # few seconds - performance round 0.2.91, web); a copy without it runs main.py itself
        here = Path(__file__).resolve().parent
        stub = here / "launcher" / "main.py"
        command = [sys.executable, "-I", str(stub if stub.is_file() else here / "main.py"), *args]
        return ["sudo", *(["-n"] if sudo == "batch" else []), "--", *command] if sudo else command
    hosts = load(path)
    if name not in hosts:
        raise ValueError(f"no host {printable(name)}; see: sandbox-ai hosts list")
    entry = hosts[name]
    if notes or notes is None and LOG.notes_shown():  # (debug mode here: the host's notes of what worked too)
        env = {**(env or {}), NOTES_ENV: "1"}
    return [*ssh_base(entry, tty, control=None if tty else control),
            remote_command(entry, args, sudo, executable, env)]


def json_failure_left_out(status, out):
    """OUT (the standard output of a sandbox-ai command that ended with STATUS) without the shared answer of a failing
    --json command ({"ok": false, "error": ..., "status": STATUS}: main.json_failure, 0.2.92): its readers here - the
    web interface's, a transfer's, the app's - take standard output whatever the status and say standard error's
    words when it holds no JSON; that answer only repeats them."""
    text = str(out or "")
    if not status or not text.startswith('{"ok": false, "error": ') or text.count("\n") > 1:
        return out
    try:
        found = json.loads(text)
    except (ValueError, RecursionError):
        return out
    shared = isinstance(found, dict) and set(found) == {"ok", "error", "status"} and found["ok"] is False and \
        found["status"] == status and isinstance(found["error"], str)
    return "" if shared else out


def run(name, args, input=None, timeout=120, path=None, runner=subprocess.run, sudo=None, executable=None,
        notes=None, shared=None):
    """(exit status, stdout, stderr) of `sandbox-ai ARGS` on host NAME; 255 when SSH itself failed, 124 when it
    did not end within TIMEOUT seconds (starting the shared connection included). EXECUTABLE: an installation's own
    command there (remote_command). NOTES: it says its notes of what worked too (a front end in its debug mode;
    default: in debug mode here - launchlog.notes_shown). SHARED: the control socket of the host's shared connection
    that the caller ensured just now (ensure_master: not asked again)."""
    begun = time.monotonic()
    deadline = begun + timeout
    control = entry = None
    if name != LOCAL and runner is subprocess.run:  # (tests give a runner of their own: one command each)
        entry = load(path).get(name)
        control = (shared if shared is not None else control_path(entry)) if entry else None
        if control is not None and shared is None and not master_carried(control) and \
                not ensure_master(entry, control, deadline=deadline):
            control = None
    status, out, err, answered = run_once(name, args, input, deadline - time.monotonic(), timeout, path, runner,
                                          sudo, control, executable, notes)
    if control is not None:
        note_carried(control, status not in (124, 127, 255) and "Control socket connect(" not in (err or ""))
    if control is not None and (status == 255 or status == 124 and not answered):
        # The master may be dead (it still answers -O check, locally): it stops taking new sessions (-O stop, so
        # the commands running through it on that host go on), and the next command makes a new one. The command
        # runs once more on a connection of its own only when it never reached the host (the master refused the
        # session): a command that may have run (a timeout, a connection lost on the way) is never run twice.
        stop_master(entry, control, how="stop")
        if status == 255 and mux_refused(out, err):
            status, out, err, _ = run_once(name, args, input, max(deadline - time.monotonic(),
                                                                  min(timeout, CONNECT_TIMEOUT + 5)),
                                           timeout, path, runner, sudo, None, executable, notes)
    ran(name, f"sandbox-ai {LOG.command_line(args)}", begun, status, err)
    return status, json_failure_left_out(status, out), err


def ran(name, what, begun, status, err):
    """The line of a command on host NAME in launcher.log: DEBUG when it worked, INFO with the end of its error output
    when the command said no; that SSH could not reach the host (255, no answer: 124, no ssh: 127) once until it
    answers again (the app polls the hosts' status)."""
    text = f"{name}: {what} ({time.monotonic() - begun:.1f} s): exit status {status}"
    unreachable = status in (124, 127, 255)
    key = ("host reached", name)
    if unreachable:
        LOG.changed(key, False, "hosts", f"{text}: {LOG.tail(err)}", "WARNING")
        return
    if LOG.state(key) is False:
        LOG.changed(key, True, "hosts", f"{name} answers again")
    if status == 0:
        LOG.debug("hosts", text)
    else:
        LOG.info("hosts", f"{text}: {LOG.tail(err)}")


# What ssh itself says when the shared connection could not even open a session (nothing reached the remote host):
# a line of its own at the start of stderr, never what the remote command printed (mux_refused).
MUX_REFUSED = re.compile(r"(?:mux_client_\w+|muxclient|mux_master\w*): .*|"
                         r"Control socket connect\(.*\): (?:Connection refused|No such file or directory)|"
                         r"ControlSocket .* already exists, disabling multiplexing|"
                         r"Session open refused by peer|master (?:refused|is not running).*")


def mux_refused(out, err):
    """ssh's shared connection refused the session (MUX_REFUSED), so the command never reached the host: stdout is
    empty and the first line of stderr (after ssh's own "Warning: Permanently added" notes) is one of ssh's mux
    errors. Anything the remote command wrote first (a word like "Control socket" in its own errors) is no refusal:
    a command that may have run is never run twice."""
    if out:
        return False
    for line in (err or "").splitlines():
        line = line.strip()
        if not line or line.startswith("Warning: Permanently added"):
            continue
        return bool(MUX_REFUSED.fullmatch(line))
    return False


# What a command's standard output and error may come to in all while run() keeps them (bytes): past it the command is
# ended (status 125). The web interface and the app list what a host holds - a connection log with the answers' bodies
# up to response_body_limit each, 200 records at most - and a host that answers without end (or a log an agent filled
# with large answers) must not make this process hold gigabytes (review 0.2.77 f).
OUTPUT_LIMIT = 64 << 20


def bounded_run(command, input=None, capture_output=True, text=True, timeout=None, stdin=None, limit=None, env=None):
    """subprocess.run(COMMAND, capture_output=True, text=True) that keeps at most LIMIT bytes (OUTPUT_LIMIT) of standard
    output and error together: past it the command is killed and the result is exit status 125 with a message in place
    of its output. TimeoutExpired as subprocess.run raises it (with what was read so far)."""
    limit = OUTPUT_LIMIT if limit is None else limit
    process = subprocess.Popen(command, stdin=subprocess.PIPE if input is not None else stdin,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    pieces, size, over, lock = {"out": [], "err": []}, [0], threading.Event(), threading.Lock()

    def read(stream, key):
        with contextlib.suppress(OSError, ValueError):
            while True:
                data = stream.read1(65536)
                if not data:
                    return
                with lock:
                    size[0] += len(data)
                    if size[0] > limit:
                        over.set()
                        with contextlib.suppress(OSError):
                            process.kill()
                        return
                    pieces[key].append(data)

    def write():
        with contextlib.suppress(OSError, ValueError):
            process.stdin.write(input.encode("utf-8") if isinstance(input, str) else input)
        with contextlib.suppress(OSError, ValueError):
            process.stdin.close()
    threads = [threading.Thread(target=read, args=(process.stdout, "out"), daemon=True),
               threading.Thread(target=read, args=(process.stderr, "err"), daemon=True)]
    if input is not None:
        threads.append(threading.Thread(target=write, daemon=True))
    for thread in threads:
        thread.start()
    try:
        process.wait(timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
        for thread in threads:
            thread.join(2)
        raise subprocess.TimeoutExpired(command, timeout, b"".join(pieces["out"]), b"".join(pieces["err"])) from None
    for thread in threads:
        thread.join(5)
    if over.is_set():
        process.wait()
        return subprocess.CompletedProcess(command, 125, "", f"its output is larger than {limit >> 20} MiB: stopped")
    texts = {}
    for key in ("out", "err"):  # (the pieces go once joined: the answer is held twice at most, not three times)
        joined = b"".join(pieces[key])
        pieces[key].clear()
        texts[key] = joined.decode("utf-8", "replace")
        del joined
    return subprocess.CompletedProcess(command, process.returncode, texts["out"], texts["err"])


def run_once(name, args, input, seconds, timeout, path, runner, sudo, control, executable=None, notes=None):
    """(status, stdout, stderr, whether anything was answered) of one try of run() within SECONDS."""
    command = argv(name, args, path=path, sudo=sudo, control=control, executable=executable, notes=notes)
    # (here: NOTES in the environment of this machine's sandbox-ai - another host's gets it exported, argv)
    extra = {"env": {**os.environ, NOTES_ENV: "1"}} if notes and name == LOCAL else {}
    if seconds <= 0:
        return 124, "", f"sandbox-ai on {name}: no answer within {timeout} s", False
    if runner is subprocess.run:
        runner = bounded_run  # (tests give a runner of their own)
    try:
        done = runner(command, input=input, capture_output=True, text=True, timeout=seconds,
                      **({} if input is not None else {"stdin": subprocess.DEVNULL}), **extra)
    except subprocess.TimeoutExpired as exc:
        return 124, "", f"sandbox-ai on {name}: no answer within {timeout} s", bool(exc.stdout or exc.stderr)
    except OSError as exc:
        return 127, "", f"{command[0]}: {exc.strerror}", False
    return done.returncode, done.stdout, done.stderr, True


def run_with_file(name, args, source, timeout=3600, path=None, runner=subprocess.run):
    """(exit status, stdout, stderr) of `sandbox-ai ARGS` on host NAME with the file SOURCE as its standard input, byte
    for byte (a session's archive for `session import -`: no rsync or scp needed there, only sshd and sandbox-ai; what
    arrives is checked by the import there). A connection of its own (no shared one: a long transfer never holds up
    the commands of the app). 255 when SSH failed, 124 when it did not end within TIMEOUT seconds, 127 without ssh."""
    begun = time.monotonic()
    command = argv(name, args, path=path)
    if runner is subprocess.run:
        runner = bounded_run  # (the host's answer kept up to OUTPUT_LIMIT, as run() keeps it; tests give their own)
    try:
        with open(source, "rb") as stream:
            done = runner(command, stdin=stream, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        status, out, err = 124, "", f"sandbox-ai on {name}: no answer within {timeout} s"
    except OSError as exc:
        status, out, err = 127, "", f"{command[0]}: {exc.strerror or exc}"
    else:
        status = done.returncode
        out, err = (value.decode("utf-8", "replace") if isinstance(value, bytes) else value or ""
                    for value in (done.stdout, done.stderr))
    ran(name, f"sandbox-ai {LOG.command_line(args)} < {Path(source).name}", begun, status, err)
    return status, json_failure_left_out(status, out), err


class CountedStream:
    """The standard input of a command that WRITER writes: every byte that goes in counts as a sign of life."""

    def __init__(self, stream, alive):
        self.stream, self.alive = stream, alive

    def write(self, data):
        written = self.stream.write(data)
        self.alive()
        return written

    def flush(self):
        self.stream.flush()
        self.alive()

    def writable(self):
        return True


def end_group(process, grace=3):
    """End the command PROCESS leads (a group of its own: ssh and what it started), politely, then for good."""
    for number in (signal.SIGTERM, signal.SIGKILL):
        with contextlib.suppress(OSError):
            os.killpg(process.pid, number)
        try:
            process.wait(grace)
            return
        except subprocess.TimeoutExpired:
            continue
    with contextlib.suppress(OSError, subprocess.TimeoutExpired):
        process.wait(grace)


STREAM_OUTPUT_LIMIT = 4 << 20  # bytes of a host's standard output, and of its standard error, a streamed command keeps


def run_lines(name, args, on_line, timeout=900, path=None, popen=subprocess.Popen):
    """(exit status, stdout, stderr) of `sandbox-ai ARGS` on host NAME, each line of its standard error given to
    ON_LINE(text) as it comes (a start there that builds a missing image: minutes of work that is said, not waited
    out in silence). A connection of its own; 124 when it did not end within TIMEOUT seconds, 127 without ssh. An
    exception from outside (a cancel) ends the connection and what it started, and raises on."""
    begun = time.monotonic()
    command = argv(name, args, path=path)
    try:
        process = popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                        start_new_session=True)
    except OSError as exc:
        text = f"{command[0]}: {exc.strerror or exc}"
        ran(name, f"sandbox-ai {LOG.command_line(args)}", begun, 127, text)
        return 127, "", text
    out, err, kept = [], collections.deque(), [0, 0]

    def read_out():
        for chunk in iter(lambda: process.stdout.read(65536), b""):
            if kept[0] < STREAM_OUTPUT_LIMIT:
                out.append(chunk[:STREAM_OUTPUT_LIMIT - kept[0]])
                kept[0] += len(chunk)

    def read_err():
        for line in iter(lambda: process.stderr.readline(65536), b""):
            text = line.decode("utf-8", "replace")
            err.append(text)
            kept[1] += len(line)
            while kept[1] > STREAM_OUTPUT_LIMIT and len(err) > 1:
                kept[1] -= len(err.popleft().encode("utf-8", "replace"))
            with contextlib.suppress(Exception):  # noqa: BLE001 - a listener never ends the command
                on_line(text.rstrip("\r\n"))
    readers = [threading.Thread(target=target, daemon=True) for target in (read_out, read_err)]
    for thread in readers:
        thread.start()
    late = False
    try:
        try:
            process.wait(timeout)
        except subprocess.TimeoutExpired:
            late = True
            end_group(process)
    except BaseException:
        end_group(process)
        raise
    finally:
        for thread in readers:
            thread.join(10)
    stdout, stderr = b"".join(out).decode("utf-8", "replace"), "".join(err)
    status = process.returncode
    if late:
        status, stderr = 124, (stderr + "\n" if stderr else "") + f"sandbox-ai on {name}: no answer within {timeout} s"
    ran(name, f"sandbox-ai {LOG.command_line(args)}", begun, status, stderr)
    return status, json_failure_left_out(status, stdout), stderr


def run_with_stream(name, args, writer, timeout=3600, idle=600, on_event=None, path=None, popen=subprocess.Popen):
    """(exit status, stdout, stderr) of `sandbox-ai ARGS` on host NAME while WRITER(stream) writes its standard input
    - a session's state, packed as it is sent: no archive is kept here, and none needs the room. A connection of its
    own (no shared one: a long transfer never holds up the commands of the app). Bounded: 124 when it did not end within
    TIMEOUT seconds, or when no byte went in and nothing was said for IDLE seconds (a link that hangs, a host that
    stopped reading); 255 when SSH failed, 127 without ssh. What the host says of its progress (a line of `--progress
    json`: {"event": ...}) goes to ON_EVENT(event) and is not part of the error output. A WRITER that raises (a
    cancel: Interrupted, an export that is refused) ends the connection and everything it started, and raises
    on."""
    begun = time.monotonic()
    command = argv(name, args, path=path)
    seen = [time.monotonic()]
    reasons = []
    out, err = [], collections.deque()

    def alive():
        seen[0] = time.monotonic()
    try:
        process = popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                        start_new_session=True)
    except OSError as exc:
        status, text = 127, f"{command[0]}: {exc.strerror or exc}"
        ran(name, f"sandbox-ai {LOG.command_line(args)} < (a stream)", begun, status, text)
        return status, "", text

    kept = [0, 0]  # bytes of the host's standard output and error kept: the rest is read and dropped

    def read_out():
        for chunk in iter(lambda: process.stdout.read(65536), b""):
            if kept[0] < STREAM_OUTPUT_LIMIT:
                out.append(chunk[:STREAM_OUTPUT_LIMIT - kept[0]])
                kept[0] += len(chunk)
            alive()

    def read_err():
        for line in iter(lambda: process.stderr.readline(65536), b""):  # (a line without end is cut: bounded)
            alive()
            text = line.decode("utf-8", "replace")
            event = None
            if text.startswith('{"event"'):
                with contextlib.suppress(ValueError, RecursionError):
                    event = json.loads(text)
            if isinstance(event, dict) and on_event is not None:
                with contextlib.suppress(Exception):  # noqa: BLE001 - a listener never ends the transfer
                    on_event(event)
            elif event is None:
                err.append(text)  # (what it said last is kept: its error comes at the end)
                kept[1] += len(line)
                while kept[1] > STREAM_OUTPUT_LIMIT and len(err) > 1:
                    kept[1] -= len(err.popleft().encode("utf-8", "replace"))

    done = threading.Event()

    def watch():
        while not done.wait(0.2):
            now = time.monotonic()
            if now - begun > timeout:
                reasons.append(f"sandbox-ai on {name}: no answer within {timeout} s")
            elif now - seen[0] > idle:
                reasons.append(f"sandbox-ai on {name}: the host took no byte and said nothing for {idle} s "
                               "(the connection may hang): ended")
            else:
                continue
            end_group(process)
            return
    readers = [threading.Thread(target=target, daemon=True) for target in (read_out, read_err, watch)]
    for thread in readers:
        thread.start()
    try:
        try:
            writer(CountedStream(process.stdin, alive))
        except (BrokenPipeError, ConnectionResetError):
            pass  # (the host ended before it had it all: what it says of that follows)
        finally:
            with contextlib.suppress(OSError, ValueError):
                process.stdin.close()
        try:
            process.wait(max(0.1, timeout - (time.monotonic() - begun)) if not reasons else 5)
        except subprocess.TimeoutExpired:
            if not reasons:
                reasons.append(f"sandbox-ai on {name}: no answer within {timeout} s")
            end_group(process)
    except BaseException:
        end_group(process)  # (a cancel, a refused export: the connection goes with everything it started)
        raise
    finally:
        done.set()
        for thread in readers[:2]:
            thread.join(10)
    stdout, stderr = b"".join(out).decode("utf-8", "replace"), "".join(err)
    if reasons:
        status, stderr = 124, (stderr + "\n" if stderr else "") + reasons[0]
    else:
        status = process.returncode
    ran(name, f"sandbox-ai {LOG.command_line(args)} < (a stream)", begun, status, stderr)
    return status, json_failure_left_out(status, stdout), stderr




def run_json(name, args, timeout=120, path=None, runner=subprocess.run):
    """The JSON a `sandbox-ai ARGS --json` prints on host NAME, or a ValueError with what it said."""
    status, out, err = run(name, args, timeout=timeout, path=path, runner=runner)
    try:
        return json.loads(out)
    except (ValueError, RecursionError):
        raise ValueError(f"{name}: sandbox-ai {' '.join(args[:2])}: exit status {status}: "
                         f"{printable((err or out).strip()[-500:])}") from None


# --- key files others can read (ssh refuses them) ---------------------------------------------------------

def key_candidates(entry):
    """The key files ssh uses for ENTRY: its identity, else the default ones in ~/.ssh."""
    if entry.get("identity"):
        return [Path(os.path.expanduser(entry["identity"]))]
    return [Path.home() / ".ssh" / name for name in DEFAULT_KEYS]


def looks_like_private_key(fd):
    head = os.pread(fd, 80, 0)
    return head.startswith(b"-----BEGIN ") and b"PRIVATE KEY-----" in head.split(b"\n", 1)[0]


def protect_key(path, require_key=False):
    """Make the key file PATH private (0600) when group or others can read it: ({"path", "was", "now"} or None,
    a warning or None). Only a regular file this user owns, never through a symbolic link; REQUIRE_KEY (a path
    taken from ssh's output, not one of the host's keys): only a file that holds a private key."""
    shown = printable(str(path))
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
    except FileNotFoundError:
        return None, None
    except OSError as exc:
        if exc.errno != errno.ELOOP:
            return None, f"{shown}: {exc.strerror}"
        target = Path(path).resolve()
        try:
            too_open = stat.S_IMODE(target.stat().st_mode) & 0o077
        except OSError:
            too_open = False
        return None, (f"{shown} is a symbolic link to {printable(str(target))}, which others can read: left "
                      f"alone; make it private yourself: chmod 600 {printable(str(target))}") if too_open else None
    try:
        info = os.fstat(fd)
        mode = stat.S_IMODE(info.st_mode)
        if not stat.S_ISREG(info.st_mode) or not mode & 0o077:
            return None, None
        if info.st_uid != os.getuid():
            return None, (f"{shown} can be read by others (mode {mode:04o}), so ssh refuses it, but it belongs to "
                          f"another user: left alone; its owner can run: chmod 600 {shown}")
        if require_key and not looks_like_private_key(fd):
            return None, None
        os.fchmod(fd, 0o600)
        return {"path": str(path), "was": f"{mode:04o}", "now": "0600"}, None
    except OSError as exc:
        return None, f"{shown}: {exc.strerror}"
    finally:
        os.close(fd)


def protect_keys(entry, output=""):
    """([fixed], [warnings]) after making ENTRY's key files private, and the key files ssh's OUTPUT names as too
    open (one an ssh_config names); a key folder that others can write to is named, not changed."""
    fixed, warnings = [], []
    # The host's identity is changed only if it holds a private key, as what ssh's output names (never any file).
    paths = [(path, bool(entry.get("identity"))) for path in key_candidates(entry)]
    for match in TOO_OPEN.finditer(output or ""):
        path = Path(match.group(1) or match.group(2))
        if path.is_absolute() and all(path != known for known, _ in paths):
            paths.append((path, True))
    directories = {Path.home() / ".ssh"}
    for path, require_key in paths:
        done, warning = protect_key(path, require_key)
        if done:
            fixed.append(done)
        if warning:
            warnings.append(warning)
        if done or os.path.lexists(path):
            directories.add(path.parent)
    for directory in sorted(directories):
        try:
            info = directory.lstat()
        except OSError:
            continue
        if stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) & 0o022:
            warnings.append(f"{printable(str(directory))} can be written by others (mode "
                            f"{stat.S_IMODE(info.st_mode):04o}): they could replace your keys there; left alone; "
                            f"make it yours alone: chmod 700 {printable(str(directory))}")
    return fixed, warnings


def fixed_text(change):
    return (f"{printable(change['path'])} could be read by others (mode {change['was']}), which ssh refuses: made "
            f"private ({change['now']})")


def run_fixing(name, args, timeout=30, path=None, runner=subprocess.run, sudo=None, executable=None, shared=None):
    """run() for host NAME with its key files made private first, and once more when ssh still refuses a key
    file as too open: (status, out, err, fixed, warnings). SHARED: see run()."""
    entry = None if name == LOCAL else load(path).get(name)
    fixed, warnings = protect_keys(entry) if entry else ([], [])
    status, out, err = run(name, args, timeout=timeout, path=path, runner=runner, sudo=sudo, executable=executable,
                           shared=shared)
    if entry and status != 0 and TOO_OPEN.search(err or ""):
        more, more_warnings = protect_keys(entry, err)
        fixed += more
        warnings += [warning for warning in more_warnings if warning not in warnings]
        if more:
            status, out, err = run(name, args, timeout=timeout, path=path, runner=runner, sudo=sudo,
                                   executable=executable)
    return status, out, err, fixed, warnings


def test(name, path=None, runner=subprocess.run):
    """{"name", "ssh", "version", "doctor": [...], "error", "fixed": [...], "warnings": [...]}: whether NAME
    answers and how its sandbox-ai is; "fixed": the key files made private on the way (protect_keys); "problem" (when
    it did not answer): what ssh_failure found - host-key-changed, key-refused, not-installed -, "unreachable" (no
    connection: refused, timed out, no route) or None."""
    result = {"name": name, "ssh": False, "version": None, "doctor": None, "error": None}
    status, out, err, result["fixed"], result["warnings"] = run_fixing(name, ["--version"], path=path,
                                                                        runner=runner)
    if status != 0:
        result["problem"], result["error"] = ssh_failure(name, status, out, err)
        if result["problem"] is None and status in (124, 255):  # (for programs: never only a text - audit r3, C11)
            result["problem"] = "unreachable"
        return result
    result["ssh"], result["version"] = True, out.strip()
    try:
        result["doctor"] = run_json(name, ["doctor", "--json"], timeout=90, path=path, runner=runner)
    except ValueError as exc:
        result["error"] = str(exc)
    return result


def failure(status, out, err, name=None):
    """What a failed remote sandbox-ai said, in one short printable piece (ssh_failure: what ssh said cleaned up,
    with the SSH hint where it fits); NAME: the host, for its words."""
    return ssh_failure(name or "the host", status, out, err)[1]


# --- what ssh said when it failed, and the fixes from here (direct-fix audit 5, F8-F10) -----------------------
# A changed host key, a key the host refuses and a host without sandbox-ai were shown as ssh's raw text: its banner cut
# at 500 characters from the end (mid-word), its carriage returns as "\x0d", its `ssh-keygen -R` line and an
# authorized_keys hint that did not fit. ssh_failure says what it is, short; the app offers the fix right there:
# review_host_key / trust_host_key, key_state / add_to_agent / install_key, and hosts install.

HOST_KEY_CHANGED = re.compile(r"REMOTE HOST IDENTIFICATION HAS CHANGED|Host key for \S{1,300} has changed|"
                              r"Host key verification failed")
KEY_REFUSED = re.compile(r"Permission denied \((?:publickey|password|keyboard-interactive|gssapi-[a-z-]+|hostbased)"
                         r"(?:,[a-z@.-]+)*\)")
# The remote sh found no sandbox-ai to run (dash: "exec: sandbox-ai: not found", bash and zsh: "command not found",
# a --command that names no file: "No such file or directory"); 127 is its status (macOS's sh: 126 for a path).
NOT_INSTALLED = re.compile(r"sandbox-ai: (?:not found|No such file or directory|command not found)")
SSH_HINT = " (SSH: is the key in ~/.ssh/authorized_keys there, and the host reachable?)"


def ssh_lines(text):
    """TEXT's lines without carriage returns or empty lines, each stripped (ssh ends its lines with \r\n)."""
    return [line.strip() for line in str(text or "").replace("\r", "\n").splitlines() if line.strip()]


def tail_words(text, limit=500):
    """The end of TEXT in at most LIMIT characters, cut at a word boundary (never mid-word), "…" in front when cut."""
    text = str(text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[-(limit - 1):]
    space = re.search(r"\s", cut)
    if space and space.start() < limit // 2:
        cut = cut[space.end():]
    return "…" + cut.lstrip()


def ssh_problem(status, err):
    """What a failed command on a host is, from its exit STATUS and what ssh or the remote shell said (ERR):
    "host-key-changed" (the host shows another key than the one known: ssh refused before sending anything),
    "key-refused" (the host did not take the key: not in its authorized_keys, or a key with a passphrase that is not
    in the agent), "not-installed" (the remote shell found no sandbox-ai there) or None."""
    text = str(err or "")
    if status == 255 and HOST_KEY_CHANGED.search(text):
        return "host-key-changed"
    if status == 255 and KEY_REFUSED.search(text):
        return "key-refused"
    if status in (126, 127) and NOT_INSTALLED.search(text):  # (126: macOS's sh for a path that is no file)
        return "not-installed"
    return None


def ssh_failure(name, status, out, err, limit=500):
    """(problem, text) of a failed command on host NAME: PROBLEM as ssh_problem says it, TEXT what happened in one
    short printable line - no carriage returns, never cut mid-word, no banner, no command to copy (the fix is
    offered where it is shown)."""
    problem = ssh_problem(status, err)
    lines = ssh_lines(err or out)
    who = printable(str(name))[:80]
    if problem == "host-key-changed":
        said = "\n".join(lines)
        found = re.search(r"The fingerprint for the (\S{1,40}) key sent by the remote host is\s+(SHA256:[A-Za-z0-9+/=]{1,100})",
                          said)
        now = f" (it shows {printable(found[1])} {printable(found[2])})" if found else ""
        return problem, (f"the SSH host key of {who} changed{now}: this can be an attack (someone between this machine "
                         f"and the host); nothing was sent there")
    if problem == "key-refused":
        found = KEY_REFUSED.search(str(err or ""))
        return problem, (f"{who} refused the SSH key ({found[0]}): it is not in ~/.ssh/authorized_keys there, or "
                         f"its passphrase is not in the ssh-agent")
    if problem == "not-installed":
        found = next((line for line in lines if NOT_INSTALLED.search(line)), "")
        return problem, f"sandbox-ai is not installed on {who} ({printable(tail_words(found, 200))})"
    # One line for the lists and the app: the remote's lines joined by "; " (not escaped: they showed as "\x0a").
    text = printable(tail_words("; ".join(lines), limit)) or f"exit status {status}"
    if status == 255 and re.search(r"no space left on device|disk quota exceeded", text, re.I):
        # (ssh's own write failed - its connection socket in XDG_RUNTIME_DIR, known_hosts: a full disk, not a key or
        # a host that cannot be reached; disk-full audit 2027-01-01)
        text += (f" - the disk ssh writes to is full (on this machine, or on {who}): free space there (sandbox-ai gc "
                 "--check shows what sandbox-ai can free)")
    elif status == 255:
        text += SSH_HINT
    return None, text


def ssh_home():
    """The home folder ssh means by ~ (the user's entry in the password database, not $HOME)."""
    import pwd
    try:
        return Path(pwd.getpwuid(os.getuid()).pw_dir)
    except (KeyError, OSError):
        return Path.home()


def probe_host_key(entry, runner=subprocess.run):
    """[(name, type, key, fingerprint, label)] the host of ENTRY shows now, read by an ssh connection of its own (ENTRY's
    port, identity and your ssh configuration - a ProxyJump, a HostName - as for its commands) into a known_hosts of its
    own that is thrown away; nothing logs in there (every way to authenticate off). NAME: the name ssh looks the host
    up by ("[127.0.0.1]:2222"); LABEL: its type as ssh-keygen -l says it (ED25519). ValueError: no key read."""
    base = ssh_base(entry)
    with tempfile.TemporaryDirectory(prefix="sandbox-ai-hostkey-") as folder:
        known = Path(folder) / "known_hosts"
        options = [f'UserKnownHostsFile="{known}"' if word.startswith("UserKnownHostsFile=") else word
                   for word in base[2:-2]]
        argv = ["ssh", "-T", *options, "-o", "GlobalKnownHostsFile=/dev/null", "-o", "HashKnownHosts=no",
                "-o", "ControlMaster=no", "-o", "ControlPath=none", "-o", "PubkeyAuthentication=no",
                "-o", "PasswordAuthentication=no", "-o", "KbdInteractiveAuthentication=no",
                "-o", "GSSAPIAuthentication=no", "-o", "HostbasedAuthentication=no", "--", entry["ssh"], "true"]
        result = runner(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=CONNECT_TIMEOUT + 20)
        lines = known.read_text(errors="replace").splitlines() if known.exists() else []
        keys = [line.split()[:3] for line in lines if len(line.split()) >= 3 and not line.startswith("#")]
        if not keys:
            raise ValueError(f"{printable(entry['ssh'])}: its host key could not be read ("
                             f"{printable(tail_words('; '.join(ssh_lines(result.stderr)), 300)) or 'no answer'})")
        prints = fingerprints(known, runner)
    return [(name, kind, key, *(prints.get(key) or ("?", kind))) for name, kind, key in keys]


def fingerprints(path, runner=subprocess.run):
    """{key (base64): ("SHA256:...", its type as ssh-keygen says it: ED25519)} of the keys in the known_hosts file
    PATH (ssh-keygen -l)."""
    found = {}
    lines = [line.split() for line in Path(path).read_text(errors="replace").splitlines()]
    result = runner(["ssh-keygen", "-l", "-E", "sha256", "-f", str(path)], stdin=subprocess.DEVNULL,
                    capture_output=True, text=True, timeout=30)
    prints = [(line.split()[1], line.split()[-1].strip("()")) for line in result.stdout.splitlines()
              if len(line.split()) >= 3]
    keys = [words[2] for words in lines if len(words) >= 3 and not words[0].startswith("#")]
    for key, value in zip(keys, prints):
        found[key] = value
    return found


def known_keys(host, runner=subprocess.run):
    """[{"file", "line", "type", "fingerprint", "mine"}] of what the known_hosts files ssh reads for the hosts (this
    sandbox-ai's own, "mine", and yours) hold for the name HOST (ssh-keygen -F: hashed names too)."""
    found = []
    for path, mine in ((known_hosts_file(), True), (ssh_home() / ".ssh" / "known_hosts", False)):
        if not path.is_file():
            continue
        result = runner(["ssh-keygen", "-l", "-E", "sha256", "-F", host, "-f", str(path)], stdin=subprocess.DEVNULL,
                        capture_output=True, text=True, timeout=30)
        line = None
        for said in result.stdout.splitlines():
            at = re.match(r"# Host .* found: line ([0-9]+)", said)
            if at:
                line = int(at[1])
                continue
            words = said.split()
            if len(words) >= 3 and words[2].startswith("SHA256:"):
                found.append({"file": str(path), "line": line, "type": printable(words[1])[:40],
                              "fingerprint": printable(words[2])[:100], "mine": mine})
    return found


def review_host_key(name, path=None, runner=subprocess.run):
    """What the human decides on when host NAME's key changed: {"name", "host" (the name ssh knows it by), "old":
    known_keys (the keys known for it), "new": [{"type", "fingerprint"}] (what it shows now), "known" (True: what it
    shows is known already - nothing to trust)}."""
    entry = load(path).get(name)
    if entry is None:
        raise ValueError(f"no host {printable(name)}; see: sandbox-ai hosts list")
    shown = probe_host_key(entry, runner)
    host = shown[0][0]
    old = known_keys(host, runner)
    new = [{"type": printable(label)[:40], "fingerprint": printable(value)[:100]} for *_, value, label in shown]
    known = {key["fingerprint"] for key in old}
    return {"name": name, "host": printable(host), "old": old, "new": new,
            "known": any(key["fingerprint"] in known for key in new)}


def trust_host_key(name, seen, path=None, runner=subprocess.run):
    """Trust what host NAME shows now, for that host only, after the human saw it: SEEN, the fingerprints the review
    showed - when the host shows another key now, nothing is trusted (ValueError). The old entries for it go from this
    sandbox-ai's own known_hosts (ssh-keygen -R; yours, ~/.ssh/known_hosts, is never written: a key known in either
    file is accepted), the keys it shows now are added there, its shared connection is closed. Returns {"name",
    "host", "trusted": [fingerprint]}."""
    entry = load(path).get(name)
    if entry is None:
        raise ValueError(f"no host {printable(name)}; see: sandbox-ai hosts list")
    shown = probe_host_key(entry, runner)
    now = sorted(value for *_, value, _label in shown)
    if not seen or now != sorted(seen):
        raise ValueError(f"{printable(name)} shows another key now than the one you saw ({', '.join(now)}): nothing "
                         f"was trusted; look at it again")
    host = shown[0][0]
    known = known_hosts_file()
    known.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with hosts_file_lock(path):
        if known.is_file():
            result = runner(["ssh-keygen", "-R", host, "-f", str(known)], stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, timeout=30)
            if result.returncode != 0:
                raise ValueError(f"{known}: the old key of {printable(host)} was not removed: "
                                 f"{printable(tail_words(' '.join(ssh_lines(result.stderr)), 300))}")
            with contextlib.suppress(FileNotFoundError):
                Path(f"{known}.old").unlink()  # (ssh-keygen's copy with the old key)
        before = known.read_bytes() if known.is_file() else b""
        fd = os.open(known, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a") as file:
            file.write(("\n" if before and not before.endswith(b"\n") else "")
                       + "".join(f"{host_name} {kind} {key}\n" for host_name, kind, key, *_ in shown))
        known.chmod(0o600)  # (ssh-keygen -R writes it anew with the umask's mode: which hosts you use is yours)
    stop_master(entry)
    LOG.info("hosts", f"{name}: the host key it shows now is trusted ({', '.join(now)}; {host})")
    return {"name": name, "host": printable(host), "trusted": now}


def identities(entry, runner=subprocess.run):
    """The private key files ssh tries for ENTRY that exist: its identity, else what your ssh configuration says
    (ssh -G: IdentityFile, the defaults among them)."""
    if entry.get("identity"):
        return [Path(os.path.expanduser(entry["identity"]))]
    try:
        result = runner(["ssh", "-T", "-G", "-p", str(entry["port"]), "--", entry["ssh"]], stdin=subprocess.DEVNULL,
                        capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return []
    home, found = ssh_home(), []
    for line in result.stdout.splitlines():
        words = line.split(None, 1)
        if len(words) == 2 and words[0].lower() == "identityfile":
            value = words[1].strip().replace("%d", str(home))
            value = str(home) + value[1:] if value.startswith("~/") else value
            if "%" not in value and Path(value).is_file() and Path(value) not in found:
                found.append(Path(value))
    return found


def agent_keys(runner=subprocess.run, environ=None):
    """The fingerprints of the keys in the ssh-agent, or None when no agent answers."""
    environ = os.environ if environ is None else environ
    if not environ.get("SSH_AUTH_SOCK"):
        return None
    try:
        result = runner(["ssh-add", "-l", "-E", "sha256"], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                        timeout=15, env=dict(environ))
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode not in (0, 1):
        return None
    return {line.split()[1] for line in result.stdout.splitlines() if len(line.split()) >= 2}


def key_state(name, path=None, runner=subprocess.run, environ=None):
    """How host NAME's key stands here: {"identity" (the key file, or None: there is none - install_key with CREATE
    makes ~/.ssh/id_ed25519), "locked" (it has a passphrase and the agent does not hold it: add_to_agent is the fix),
    "public" (its public key can be read: install_key can put it there)}."""
    entry = load(path).get(name)
    if entry is None:
        raise ValueError(f"no host {printable(name)}; see: sandbox-ai hosts list")
    held = agent_keys(runner, environ)
    first = None
    for key in [key for key in identities(entry, runner) if key.is_file()]:
        public = Path(f"{key}.pub")
        encrypted = runner(["ssh-keygen", "-y", "-P", "", "-f", str(key)], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=30).returncode != 0
        mark = None
        if public.is_file():
            said = runner(["ssh-keygen", "-l", "-E", "sha256", "-f", str(public)], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=30).stdout.split()
            mark = said[1] if len(said) >= 2 else None
        state = {"identity": str(key), "locked": encrypted and not (held and mark in held),
                 "public": public.is_file() or not encrypted}
        if state["locked"]:
            return state
        first = first or state
    return first or {"identity": None, "locked": False, "public": False}


@contextlib.contextmanager
def askpass(secret, environ=None):
    """The environment for an ssh, ssh-add that asks for a password or passphrase: the answer is SECRET, given ONCE by
    a helper of its own (SSH_ASKPASS, forced: no terminal needed) - a second question (a wrong one) gets none, so it
    ends instead of asking again. SECRET is in that environment only (never in a file, never an argument)."""
    folder = tempfile.mkdtemp(prefix="sandbox-ai-askpass-")
    try:
        helper = Path(folder) / "askpass"
        helper.write_text('#!/bin/sh\n[ -e "$0.used" ] && exit 1\n: > "$0.used"\n'
                          'printf \'%s\\n\' "$SANDBOX_AI_ASKPASS"\n')
        helper.chmod(0o700)
        env = dict(os.environ if environ is None else environ)
        env.update({"SSH_ASKPASS": str(helper), "SSH_ASKPASS_REQUIRE": "force", "SANDBOX_AI_ASKPASS": secret,
                    "DISPLAY": env.get("DISPLAY") or ":0"})
        yield env
    finally:
        import shutil
        shutil.rmtree(folder, ignore_errors=True)


def start_agent(runner=subprocess.run, environ=None):
    """An ssh-agent for this process and what it starts (its SSH_AUTH_SOCK, SSH_AGENT_PID set in ENVIRON, default
    os.environ) when none answers. True when one answers now."""
    environ = os.environ if environ is None else environ
    if agent_keys(runner, environ) is not None:
        return True
    result = runner(["ssh-agent", "-s"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15)
    for variable in ("SSH_AUTH_SOCK", "SSH_AGENT_PID"):
        found = re.search(rf"{variable}=([^;\s]+)", result.stdout or "")
        if found:
            environ[variable] = found[1]
    return agent_keys(runner, environ) is not None


def add_to_agent(key, passphrase, runner=subprocess.run, environ=None):
    """The key file KEY into the ssh-agent with its PASSPHRASE (asked by the app, never kept): ssh then uses it for
    every host that takes it. An agent is started when none answers. ValueError: not added (a wrong passphrase)."""
    environ = os.environ if environ is None else environ
    if not start_agent(runner, environ):
        raise ValueError("no ssh-agent answers, and none could be started (ssh-agent)")
    with askpass(passphrase, environ) as env:
        result = runner(["ssh-add", str(key)], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
                        env=env, start_new_session=True)
    if result.returncode != 0:
        said = "; ".join(ssh_lines(result.stderr))
        raise ValueError("wrong passphrase" if re.search(r"passphrase|incorrect", said, re.I) or not said else
                         printable(tail_words(said, 300)))
    LOG.info("hosts", f"{printable(str(key))}: added to the ssh-agent")
    return True


AUTHORIZE_SCRIPT = ('umask 077; k=$(cat); [ -n "$k" ] || exit 2; mkdir -p "$HOME/.ssh" && touch '
                    '"$HOME/.ssh/authorized_keys" || exit 1; grep -qxF -- "$k" "$HOME/.ssh/authorized_keys" && exit 0; '
                    '[ -z "$(tail -c 1 "$HOME/.ssh/authorized_keys")" ] || echo >> "$HOME/.ssh/authorized_keys"; '
                    'printf \'%s\\n\' "$k" >> "$HOME/.ssh/authorized_keys"')


def public_key(key, runner=subprocess.run):
    """The public key line of the private key file KEY (KEY.pub, else read from KEY itself), or None."""
    public = Path(f"{key}.pub")
    if public.is_file():
        line = next((line.strip() for line in public.read_text(errors="replace").splitlines() if line.strip()), "")
    else:
        result = runner(["ssh-keygen", "-y", "-P", "", "-f", str(key)], stdin=subprocess.DEVNULL,
                        capture_output=True, text=True, timeout=30)
        line = result.stdout.strip() if result.returncode == 0 else ""
    return line if re.fullmatch(r"(?:ssh|ecdsa|sk)-[A-Za-z0-9@.-]{1,60} [A-Za-z0-9+/=]{20,16000}(?: [^\n]{0,400})?",
                                line) else None


def install_key(name, password, path=None, runner=subprocess.run, environ=None, create=False):
    """Key login on host NAME: its key's public part (key_state's identity) appended to ~/.ssh/authorized_keys there
    (once; as ssh-copy-id does), over one ssh login with the user's PASSWORD there (asked by the app, used for this
    login only, never kept). CREATE: this machine has no key for it yet - ~/.ssh/id_ed25519 is made (no passphrase;
    one of the keys ssh tries by itself) when the host names no key file. Returns the key file. ValueError: not done
    (no key here, a wrong password)."""
    entry = load(path).get(name)
    if entry is None:
        raise ValueError(f"no host {printable(name)}; see: sandbox-ai hosts list")
    key = key_state(name, path, runner, environ).get("identity")
    if key is None and create and not entry.get("identity"):
        made = ssh_home() / ".ssh" / "id_ed25519"
        if not made.exists():
            made.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            result = runner(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C",
                             f"{os.environ.get('USER') or 'user'}@{socket.gethostname()}", "-f", str(made)],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
            if result.returncode != 0:
                raise ValueError(f"{made}: no key made: {printable(tail_words(' '.join(ssh_lines(result.stderr)), 300))}")
            LOG.info("hosts", f"{made}: made (an SSH key for {name})")
        key = str(made)
    line = public_key(key, runner) if key else None
    if line is None:
        raise ValueError(f"no SSH key here whose public part can be read for {printable(name)} ("
                         f"{printable(str(key)) if key else 'none of ~/.ssh/id_*'})")
    base = ssh_base(entry)
    options = ["BatchMode=no" if word == "BatchMode=yes" else word for word in base[2:-2]]
    argv = ["ssh", "-T", *options, "-o", "PubkeyAuthentication=no", "-o", "ControlMaster=no", "-o", "ControlPath=none",
            "-o", "PreferredAuthentications=keyboard-interactive,password", "-o", "NumberOfPasswordPrompts=1",
            "--", entry["ssh"], neutral_command(AUTHORIZE_SCRIPT)]
    with askpass(password, environ) as env:
        result = runner(argv, input=line + "\n", capture_output=True, text=True, timeout=CONNECT_TIMEOUT + 60,
                        env=env, start_new_session=True)
    if result.returncode != 0:
        problem, text = ssh_failure(name, result.returncode, result.stdout, result.stderr)
        raise ValueError("wrong password" if problem == "key-refused" else text)
    LOG.info("hosts", f"{name}: the key {printable(str(key))} is in ~/.ssh/authorized_keys there now")
    return key


# --- the sandbox-ai of a host: its version, its kind of installation, its update -------------------------

def version_key(version):
    """X.Y.Z of VERSION as numbers for comparing (a suffix does not count), or None."""
    found = re.match(r"([0-9]+)\.([0-9]+)\.([0-9]+)", str(version or ""))
    return tuple(int(part) for part in found.groups()) if found else None


AS_GIVEN_SINCE = (0, 1, 78)  # the launcher's --workspaces-as-given (and the rule it switches off) came with it


# The release mode --restart and mcp attach|start --restart take --take-kept, --no-take-kept in, and agents add
# --restart and agents swap every answer of a restart (--again, --again-only, --no-again, --take-kept, --no-take-kept;
# review 2026-12-21 R2-2, R2-7) - set by the lead at the merge. Its presence marks a copy that takes them all (the
# app asks this machine's so); another host's kept version is compared with it (bug class B2).
RESTART_ANSWERS_SINCE = (0, 2, 89)


def known_version(name, path=None):
    """(the version text, its key) of the sandbox-ai on host NAME as its last status found it (hosts list; never
    asked here), or (None, None) when that is not known. This machine: None too (it is this copy)."""
    if name == LOCAL:
        return None, None
    try:
        found = statuses([name], cached=True, path=path).get(name)
    except (OSError, ValueError):
        return None, None
    version = found.get("version") if isinstance(found, dict) else None
    key = version_key(version) if isinstance(version, str) else None
    return (version, key) if key else (None, None)


def older_than(name, since, path=None, verify=False):
    """The version of the sandbox-ai on host NAME when its last status found one older than SINCE (a version key),
    else None (newer, the same, not known, or this machine). VERIFY (a worker or a request's thread: SSH): a kept
    status older than STATUS_TTL that says older is asked again first (verified_version, R2B-2)."""
    version, key = verified_version(name, since, path) if verify else known_version(name, path)
    return version if key and key < since else None


def ask_version(name, path=None, command=None, timeout=30, refresh=False):
    """(the version text, its key) of the sandbox-ai on host NAME: its last status's, else (or with REFRESH) asked
    now (a short `sandbox-ai version --verbose` over SSH, never the slow update check). What is asked is kept: a new
    status that hosts list still refreshes (checked 0: as old as can be), so a host just added is known at its first
    start; in a kept status its version (and when it was read: version_checked), the rest as it was. COMMAND(name,
    args, timeout) -> (status, out, err): how it is asked (default: run). The kept version ((None, None) without
    one) when the host does not answer; (None, None) for this machine."""
    version, key = known_version(name, path)
    if (key and not refresh) or name == LOCAL:
        return version, key
    try:
        status, out, _ = (command or (lambda host, args, timeout: run(host, args, timeout=timeout, path=path)))(
            name, ["version", "--verbose"], timeout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return version, key
    info = installation(out) if status == 0 else {}
    found = version_key(info["version"]) if isinstance(info.get("version"), str) else None
    if not found:
        return version, key
    entry = load(path).get(name)
    if entry is not None:
        with status_lock():
            kept = load_statuses()
            old = kept.get(name)
            asked = {field: info.get(field) for field in ("version", "kind", "path", "prefix")}
            if isinstance(old, dict) and old.get("ssh") == entry["ssh"] and old.get("port") == entry["port"]:
                new = {**old, **asked, "version_checked": int(time.time())}
                available = version_key(old.get("available")) if isinstance(old.get("available"), str) else None
                if available:  # (what its last update check offered, judged against the version it runs now)
                    new.update(update=available > found, ahead=found > available)
            else:
                new = {"name": name, **asked, "available": None, "update": None, "error": None, "fixed": [],
                       "checked": 0, "version_checked": int(time.time()), "ssh": entry["ssh"], "port": entry["port"]}
            kept[name] = new
            save_statuses(kept)
    return info["version"], found


def knows_workspaces_as_given(name, path=None, ask=False):
    """The sandbox-ai on host NAME takes --workspaces-as-given: this machine's always; another host's when the version
    its last status found (hosts list) is 0.1.78 or later; ASK (True, or ask_version's COMMAND): a host whose version
    is not known yet is asked now (one short SSH command), else it counts as older. Older ones do not know the option, and neither do
    they let the directory a start runs in decide /work, so a start there without it is the same."""
    if name == LOCAL:
        return True
    _, key = ask_version(name, path, None if ask is True else ask) if ask else known_version(name, path)
    return bool(key and key >= AS_GIVEN_SINCE)


def installation(text):
    """{"version", "path", "kind", "prefix"} of what `sandbox-ai version --verbose` printed. KIND: "user" (install.sh
    in ~/.local/share/sandbox-ai or XDG_DATA_HOME), "system" (install.sh in PREFIX/lib/sandbox-ai), "package"
    (pyz, AppImage, macOS app), "pip", "checkout", or "unknown" (a version before --verbose: it says only its
    version). "self_update": a package or a pip installation whose own `sandbox-ai update` replaces it (the releases
    after 0.1.98, where whoever runs it may write it)."""
    info = {"version": None, "path": None, "kind": "unknown", "prefix": None}
    for line in text.splitlines():
        if line.startswith("sandbox-ai ") and info["version"] is None:
            found = VERSION.search(line)
            info["version"] = found.group(0) if found else None
        elif line.startswith("installed in: "):
            info["path"] = line[len("installed in: "):].strip()
        elif line.startswith("package: "):
            info["kind"], info["package"] = "package", line[len("package: "):].strip()[:40]
        elif line.startswith("updates: not through install.sh"):
            info["kind"] = "pip"
        elif line.startswith("self-update: "):
            info["self_update"] = line[len("self-update: "):].strip() == "yes"
        elif line.startswith("update mode: ") and line[len("update mode: "):].strip() in UPDATE_MODES:
            info["update_mode"] = line[len("update mode: "):].strip()  # (0.1.122 on: sandbox-ai update mode)
        elif re.match(r"outdated: [0-9]{1,5}\b", line):  # (0.2.2 on: what its last `outdated` found)
            info["outdated"] = int(line.split()[1])
        elif line.startswith("updating: "):  # (0.2.91 on: the update of what runs there that goes on now)
            info["updating"] = re.sub(r" \(sandbox-ai outdated --follow\)$", "", line[len("updating: "):].strip())[:200]
    if info["kind"] == "unknown" and info["path"]:
        found = re.fullmatch(r"(/.*)/versions/[^/]+", info["path"])
        if found is None:
            info["kind"] = "checkout"
        elif found.group(1).endswith("/lib/sandbox-ai") and not found.group(1).startswith(HOMES):
            info["kind"], info["prefix"] = "system", found.group(1)[:-len("/lib/sandbox-ai")] or "/"
        else:
            info["kind"] = "user"
    return info


HOSTS_PARTS = (  # this file's code continues in these parts, beside it (in order)
    "hosts_01_installations_status.py",
    "hosts_02_install_cli.py",
)


class HostsParts:
    """This file's code is in parts (HOSTS_PARTS, beside it): each runs in this module's namespace, in order."""

    @staticmethod
    def run_part(file):
        """Run the part FILE in this module's namespace. Its bytecode is cached like an import's (this file is run
        by many commands, so no part is compiled anew)."""
        from importlib.machinery import SourceFileLoader
        path = str(Path(__file__).resolve().with_name(file))
        exec(SourceFileLoader(file[:-3], path).get_code(file[:-3]), globals())

    @classmethod
    def run_all(cls):
        text = globals().get("__doc__")
        for file in HOSTS_PARTS:
            cls.run_part(file)
        globals()["__doc__"] = text  # (a part's own first line is not this command's: `hosts --help` prints this one)


HostsParts.run_all()


if __name__ == "__main__":
    try:
        sys.exit(cli(sys.argv[1:]))
    except (OSError, ValueError) as exc:
        print(f"sandbox-ai hosts: {printable(exc)}", file=sys.stderr)
        sys.exit(1)
