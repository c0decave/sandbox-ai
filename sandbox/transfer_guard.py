#!/usr/bin/env python3
"""What keeps a session's copy, move, duplicate or import from leaving things behind or blocking the next one
(session_state.py):

- claim(FOLDER) marks a staging folder (.import-*, .transfer-*) with its owner's pid and start time; reap(ROOT)
  removes the staging folders of processes that are gone (killed with the app that ran them: a 7.5 GiB archive left
  in the sessions folder made the next copy fail with "no space left"), and gives back what they held (a session they
  paused). A pid that was reused by another process is no owner.
- transfer_lock(DIRECTORY, WHAT) allows one transfer of a session at a time - an flock, so that it is never stale: a
  process that died holds nothing.
- terminable() turns SIGTERM and SIGHUP into an exception (Interrupted) for the duration of a transfer, so that its
  finally blocks run: the pause is undone, the partial files removed, the connection ended. Only the first signal:
  one that follows while the clean-up runs is ignored.
- folder_problem(PATH, create) says which folder stops PATH from being used and why - not "[Errno 13] Permission
  denied: '/mnt/ext'" for a folder far above the one that was meant.
- room(NEEDS) measures what each disk is asked to hold against what it has free, and no_space(EXC, FOLDER) says a full
  disk without a traceback.

Standard library only."""
import contextlib
import errno
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import threading
import time

OWNER = "owner.json"
STAGING = (".import-", ".transfer-")
YOUNG = 3600           # seconds a staging folder without a marker is left alone (one an older sandbox-ai made)
RESERVE = 512 << 20    # bytes a transfer leaves free on each disk it writes
FOREIGN = 86400        # seconds a staging folder of another PID namespace is left alone


def human(size):
    size = int(size or 0)
    for unit, shift in (("GiB", 30), ("MiB", 20), ("KiB", 10)):
        if size >= 1 << shift:
            return f"{size / (1 << shift):.1f} {unit}"
    return f"{size} B"


# --- the owner of a staging folder ------------------------------------------------------------------------------------

def start_of(pid):
    """The start time of process PID as a string (Linux: clock ticks after boot, /proc/PID/stat field 22; elsewhere
    `ps -o lstart=`), or None when it is gone."""
    try:
        text = Path(f"/proc/{int(pid)}/stat").read_text()
        return text.rpartition(")")[2].split()[19]
    except (OSError, IndexError, ValueError):
        pass
    try:
        done = subprocess.run(["ps", "-o", "lstart=", "-p", str(int(pid))], capture_output=True, text=True, timeout=10,
                              stdin=subprocess.DEVNULL)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() or None


def pid_namespace():
    """The PID namespace this process is in (Linux), else None: a pid of another one says nothing about this one's."""
    try:
        return os.readlink("/proc/self/ns/pid")
    except OSError:
        return None


def claim(folder, extra=None):
    """Mark FOLDER as made by this process (OWNER: its pid and start time, its PID namespace, the time, EXTRA's
    words)."""
    record = {"pid": os.getpid(), "start": start_of(os.getpid()), "ns": pid_namespace(), "at": time.time(),
              **(extra or {})}
    path = Path(folder) / OWNER
    temporary = path.with_name(OWNER + ".new")
    temporary.write_text(json.dumps(record))
    os.replace(temporary, path)


def alive(record):
    """Whether the process a marker names still runs (the pid is used, by the same process); None when it cannot be
    told (another PID namespace)."""
    try:
        pid = int(record["pid"])
    except (KeyError, TypeError, ValueError):
        return False
    if record.get("ns") not in (None, pid_namespace()):
        return None  # (made in another PID namespace - a container, a sandbox: its pid says nothing here)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass  # (another user's process: it exists)
    except OSError:
        return False
    started = record.get("start")
    return started is None or start_of(pid) in (None, started)


def reap(root, on_reaped=None, young=YOUNG, prefixes=STAGING):
    """Remove the staging folders of PREFIXES in ROOT whose owner is gone (a folder without a marker only when it is
    older than YOUNG seconds); ON_REAPED(name, the marker) is called first, to give back what the owner held. The names
    removed. Never raises: a folder that cannot be removed is left."""
    removed = []
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return removed
    for name in names:
        path = Path(root) / name
        try:
            info = os.lstat(path)
        except OSError:
            continue
        if not name.startswith(tuple(prefixes)) or not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            continue
        try:
            record = json.loads((path / OWNER).read_text())
            record = record if isinstance(record, dict) else None
        except (OSError, ValueError, RecursionError):
            record = None
        if record is None:
            if time.time() - info.st_mtime < young:
                continue
            record = {}
        elif (known := alive(record)) is None:
            if time.time() - info.st_mtime < FOREIGN:
                continue  # (not ours to judge: left alone until it is a day old)
        elif known:
            continue
        with contextlib.suppress(Exception):  # noqa: BLE001 - giving back what it held never keeps the rest
            if on_reaped is not None:
                on_reaped(name, record)
        shutil.rmtree(path, ignore_errors=True)
        if not path.exists():
            removed.append(name)
    return removed


# --- one transfer of a session at a time ----------------------------------------------------------------------------------

class Busy(ValueError):
    """Another copy or move of the session runs."""


@contextlib.contextmanager
def transfer_lock(directory, what):
    """The session's transfer lock (an flock on DIRECTORY/transfer.lock), held while WHAT ("copy to ct1") runs. Busy
    when another process holds it, naming it. Released when this process ends, however it ends."""
    fd = os.open(Path(directory) / "transfer.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            other = {}
            with contextlib.suppress(OSError, ValueError, RecursionError):
                other = json.loads(os.pread(fd, 4096, 0).decode() or "{}")
            other = other if isinstance(other, dict) else {}
            pid = other.get("pid")
            raise Busy(f"a {str(other.get('what') or 'copy or move')[:80]} of this session is running already"
                       + (f" (pid {pid})" if pid else "") + ": wait for it to end, or cancel it"
                       + (f" (kill {pid})" if pid else "")) from None
        os.ftruncate(fd, 0)
        os.pwrite(fd, json.dumps({"pid": os.getpid(), "what": what, "at": time.time()}).encode(), 0)
        yield
    finally:
        os.close(fd)  # (and with it the lock)


def busy(directory):
    """Whether a transfer of the session whose folder is DIRECTORY runs now (its lock is held): what takes a HOME away
    (gc --pack, delete) or rewrites it (transcripts compacted) leaves a session alone while its state is being read."""
    try:
        fd = os.open(Path(directory) / "transfer.lock", os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        return False  # (never transferred: no lock file)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        except OSError:
            return False
        return False
    finally:
        os.close(fd)


# --- SIGTERM as an exception ------------------------------------------------------------------------------------------

class Interrupted(KeyboardInterrupt):
    """The transfer was ended by a signal (the app's Cancel, a closed terminal): its clean-up runs."""


@contextlib.contextmanager
def terminable():
    """For the duration: SIGTERM and SIGHUP raise Interrupted in the main thread. Nothing in another thread."""
    if threading.current_thread() is not threading.main_thread():
        yield None
        return

    seen = []

    def handler(number, _frame):
        if seen:
            return  # (a second signal - sshd ending the session after the hangup - never ends the clean-up)
        seen.append(number)
        raise Interrupted(f"ended by {signal.Signals(number).name}")
    previous = {number: signal.signal(number, handler) for number in (signal.SIGTERM, signal.SIGHUP)}
    try:
        yield None
    finally:
        for number, old in previous.items():
            signal.signal(number, old)


# --- a folder that cannot be used ---------------------------------------------------------------------------------------

def folder_problem(path, create=False):
    """Why the folder PATH cannot be used, naming the folder that stops it, else None. CREATE: it is made when it is
    not there (a folder to be filled; its parents too): then the nearest folder that exists must take a new entry.
    Nothing is touched: the folders are only looked at."""
    path = os.path.abspath(os.fspath(path))
    here, nearest = "/", None
    for part in [p for p in path.split("/") if p]:
        here = os.path.join(here, part)
        if not os.path.lexists(here):
            break
        if not os.path.isdir(here):
            return f"{here} is a file, not a folder" if here == path else f"{path} cannot be reached: {here} is a " \
                                                                           "file, not a folder"
        nearest = here
        if not os.access(here, os.X_OK):
            return f"{path} cannot be reached: {here} cannot be entered (permission denied)"
    else:
        return None if not create or os.access(path, os.W_OK | os.X_OK) else (
            f"{path} cannot be written: it is not writable by you (permission denied)")
    if not create:
        return None
    nearest = nearest or "/"
    if not os.access(nearest, os.W_OK | os.X_OK):
        return (f"{path} cannot be made here: {nearest}, the nearest folder that exists, is not writable by you "
                "(permission denied)")
    return None


# --- room ------------------------------------------------------------------------------------------------------------

def nearest_existing(path):
    path = os.path.abspath(os.fspath(path))
    while path != "/" and not os.path.lexists(path):
        path = os.path.dirname(path)
    return path


def device(path):
    return os.stat(nearest_existing(path)).st_dev


def free_bytes(path):
    info = os.statvfs(nearest_existing(path))
    return info.f_bavail * info.f_frsize


def room(needs, reserve=RESERVE):
    """What is short: for NEEDS ([(a folder written, bytes it takes)]) the disks (the folders on one disk are summed)
    that do not have the bytes and RESERVE free, each as a sentence with what it needs and has - [] when all fit."""
    groups = {}
    for path, size in needs:
        try:
            groups.setdefault(device(path), []).append((path, size))
        except OSError:
            continue
    problems = []
    for items in groups.values():
        need, first = sum(size for _, size in items), items[0][0]
        try:
            free = free_bytes(first)
        except OSError:
            continue
        if free < need + reserve:
            names = ", ".join(dict.fromkeys(str(path) for path, _ in items))
            problems.append(f"{names} needs {human(need)}" + (f" and keeps {human(reserve)} free" if reserve else "")
                            + f", {human(free)} is free")
    return problems


class NoSpace(ValueError):
    """A disk is full: said with what was done and how much room is left."""


def no_space(exc, folder, written=None, doing=None):
    """A NoSpace for the OSError EXC (ENOSPC, a quota) of writing into FOLDER - what was being done, how much was
    written, what is free - else None."""
    if getattr(exc, "errno", None) not in (errno.ENOSPC, errno.EDQUOT):
        return None
    try:
        free = f" ({human(free_bytes(folder))} free)"
    except OSError:
        free = ""
    return NoSpace(f"no space left on the disk of {folder}{free}" + (f" while {doing}" if doing else "")
                   + (f", after {human(written)}" if written else "")
                   + ": nothing was kept, the partial files are removed. Free space there, or choose another place")
