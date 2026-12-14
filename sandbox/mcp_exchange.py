#!/usr/bin/env python3
"""The folder an MCP server works on (its /work): the exchange folder, the empty one, the project, or a folder of yours.

(User 2026-12-13, after the security report M1: an MCP server had been given the host's / as its /work, and sandbox-ai
mounted it recursively, /proc and every file system below it included: "we use a and b and this has to be chosen by
start of mcp server, default is b with the warning of diskspace usage".)

  exchange   the default. An empty folder made for the session (per session: kept while the session is kept, removed
             with it, never shared with another session or server). The server has it as /work, the agent as
             /mcp/SERVER: "copy what the server shall work on into /mcp/SERVER; what it writes appears there". The
             server sees nothing of the project or the disk unless the agent puts it there.
  empty      the same folder, but only the server sees it (the agent's sandbox does not mount it).
  workspace  the start's project folder (the old default), only where chosen.
  FOLDER     a folder of this machine you choose - never refused (you decide), never mounted recursively: no /proc,
             /sys, /dev or other file system below it comes along.

This file holds what has no need of the launcher: the words, the sizes and the free space a start says, and emptying
a folder. (The file systems below a folder that Bubblewrap's bind carries along are covered in mcp_rootfs.py.)

Standard library only.
"""
import errno
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

EXCHANGE = "exchange"
EMPTY = "empty"
WORKSPACE = "workspace"
WORDS = (EXCHANGE, EMPTY, WORKSPACE)
AGENT_ROOT = "/mcp"  # where the agent's sandbox has the exchange folders: AGENT_ROOT/SERVER
POINTS = "points"  # in a start's folder of the session: the mount points of AGENT_ROOT/SERVER (agent_mounts)
SERVER_NAME = re.compile(r"[A-Za-z0-9_-]{1,32}")  # (the launcher's MCP_NAME)
HERE = Path(__file__).resolve().parent
LOW_BYTES = 2 << 30  # below this much free on the folder's file system the start says so loudly (never refuses)
FOLDER_NAME = re.compile(r"[a-z0-9][a-z0-9_.-]{0,63}")


def word_of(text):
    """"exchange", "empty" or "workspace" for TEXT as a folder is chosen (the word, or its marker @word), else None."""
    word = str(text).strip().lower().lstrip("@")
    return word if word in WORDS and str(text).strip() in (word, "@" + word) else None


def agent_path(server):
    """Where the agent sees the exchange folder of SERVER: /mcp/SERVER."""
    return f"{AGENT_ROOT}/{server}"


def size_text(count):
    """'1.5 GiB', '300 MiB', '12 KiB' of COUNT bytes."""
    value = float(max(int(count), 0))
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:.0f} {unit}" if unit == "B" or value >= 10 else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TiB"


def free_bytes(path):
    """The bytes free for you on the file system PATH is (or would be) on: its first existing parent; None where it
    cannot be told."""
    probe = Path(path)
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    try:
        info = os.statvfs(probe)
    except OSError:
        return None
    return info.f_bavail * info.f_frsize


def disk_note(server, host, free, low=LOW_BYTES):
    """(text, loud) the start says of SERVER's exchange folder HOST: where it is, that the agent copies into it at
    /mcp/SERVER, that the copies take space on that disk, and the space free there (FREE bytes, None: unknown); LOUD
    below LOW: the warning is stronger, the folder is made all the same."""
    where = (f"MCP server {server}: its /work is an exchange folder of this session ({host}; /mcp/{server} in your "
             f"sandbox): copy there what it shall work on, what it writes appears there; copies take space on the "
             f"host's disk")
    if free is None:
        return where + " (the free space there could not be read)", False
    if free < low:
        return (f"{where}: only {size_text(free)} are free on that disk, less than {size_text(low)} - a large copy "
                f"may fill it; the folder goes with the session (sandbox-ai mcp exchange START NAME --empty empties it sooner)", True)
    return f"{where}: {size_text(free)} are free there", False


def folder_size(path, limit=20000):
    """(bytes, complete) the files below PATH take (not following links, not crossing into another file system), at
    most LIMIT entries looked at; complete is False where it stopped early."""
    total, seen = 0, 0
    try:
        device = os.lstat(path).st_dev
    except OSError:
        return 0, True
    pending = [str(path)]
    while pending:
        current = pending.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    seen += 1
                    if seen > limit:
                        return total, False
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    total += info.st_blocks * 512 if hasattr(info, "st_blocks") else info.st_size
                    if entry.is_dir(follow_symlinks=False) and info.st_dev == device:
                        pending.append(entry.path)
        except OSError:
            continue
    return total, True


# Emptying and removing: the exchange folder is the agent's to write while this runs (`mcp exchange --empty` and the
# app's button on a running start), so nothing in it is reached by its path twice: a folder is opened without following
# a link (O_NOFOLLOW) and what is in it is listed and removed through that descriptor. By path - look whether it is a
# link, then list it - a folder the agent swapped for a link to a folder of the host in between was listed through the
# link, and the host's files were removed (review 0.2.80 f).
FOLDER_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
OPEN_DEPTH = 64  # folders held open below one another: a deeper one is moved up to the top and removed from there


def open_folder(name, parent=None):
    """A descriptor of the folder NAME (in the folder of descriptor PARENT; None: a path), never through a link - OSError
    where it is a link or no folder. A folder without any right (the agent's chmod 0) is made the owner's first."""
    try:
        return os.open(name, FOLDER_FLAGS, dir_fd=parent)
    except PermissionError:
        try:
            os.chmod(name, 0o700, dir_fd=parent, follow_symlinks=False)
        except (NotImplementedError, OSError):  # (Linux before glibc 2.32: by the entry itself, opened as a path)
            if not hasattr(os, "O_PATH"):
                raise
            fd = os.open(name, os.O_PATH | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), dir_fd=parent)
            try:
                if stat.S_ISDIR(os.fstat(fd).st_mode):
                    os.chmod(f"/proc/self/fd/{fd}", 0o700)
            finally:
                os.close(fd)
        return os.open(name, FOLDER_FLAGS, dir_fd=parent)


def clear_folder(fd, top=None, depth=0, parked=None):
    """Everything in the folder of descriptor FD removed, links as links; the number of its entries that were. TOP: the
    descriptor of the folder the removal began in, DEPTH how far below it FD is: a folder OPEN_DEPTH below is moved up
    into TOP (PARKED gets its name there) and removed from there, so that a tree nested without end (mkdir -p a/a/a/...)
    takes neither a descriptor nor a call per level."""
    top, first = (fd, parked is None) if top is None else (top, False)
    parked = [] if parked is None else parked
    with os.scandir(fd) as entries:
        names = [(entry.name, entry.is_dir(follow_symlinks=False)) for entry in entries]
    removed = 0
    for name, folder in names:
        removed += 1
        child = None
        if folder:
            try:
                child = open_folder(name, fd)
            except OSError:
                child = None  # (gone, or no folder any more: removed as what it is now)
        if child is None:
            try:
                os.unlink(name, dir_fd=fd)
            except FileNotFoundError:
                pass
            except OSError:  # (a folder by now)
                try:
                    os.rmdir(name, dir_fd=fd)
                except FileNotFoundError:
                    pass
            continue
        try:
            if depth >= OPEN_DEPTH:
                aside = f".removing-{os.urandom(8).hex()}"
                os.rename(name, aside, src_dir_fd=fd, dst_dir_fd=top)
                parked.append(aside)
                continue
            try:
                os.fchmod(child, 0o700)  # (a folder made read-only by a program of the server: its files could not go)
            except OSError:
                pass
            clear_folder(child, top, depth + 1, parked)
        finally:
            os.close(child)
        try:
            os.rmdir(name, dir_fd=fd)
        except FileNotFoundError:
            pass
    while first and parked:
        aside = parked.pop()
        try:
            child = open_folder(aside, top)
        except OSError:
            continue
        try:
            clear_folder(child, top, 1, parked)
        finally:
            os.close(child)
        try:
            os.rmdir(aside, dir_fd=top)
        except FileNotFoundError:
            pass
    return removed


def empty_folder(path):
    """The folder PATH made empty, itself kept (its mode too): everything in it removed, links as links, never
    leaving it (clear_folder). The number of entries removed; ValueError for a link or no folder."""
    try:
        fd = os.open(path, FOLDER_FLAGS)
    except OSError:
        raise ValueError(f"{path} is no folder of the exchange") from None
    try:
        return clear_folder(fd)
    finally:
        os.close(fd)


def remove_tree(path):
    """PATH removed with all below it: a link is removed itself, a folder's mode made writable on the way."""
    try:
        fd = open_folder(str(path))
    except FileNotFoundError:
        return
    except OSError:  # (a link, a file)
        with_missing_ok(path)
        return
    try:
        clear_folder(fd)
    finally:
        os.close(fd)
    try:
        os.rmdir(path)
    except FileNotFoundError:
        pass


def with_missing_ok(path):
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass


# --- the agent's /mcp: a read-only folder of mount points, each server's folder bound onto its own ----------------------
#
# Review 0.2.80 (F): the folders of the exchange were bound into the agent's sandbox through ONE bind of their parent at
# /mcp, writable. The agent could rename /mcp/NAME and put a link to / in its place between sandbox-ai's check and the
# engine's own resolution of the path when a server's container started: the server would have had the host's / as its
# /work. Now the agent's /mcp is POINTS (a folder of sandbox-ai's with an empty mount point per server), read-only, and
# the folder of each server is bound onto its mount point: a mount point can neither be renamed nor removed (EBUSY),
# nothing can be added above it, and the host's folder where the exchange folders lie is not in the agent's sandbox at all.


def identity(path):
    """[device, inode] of the folder PATH itself (never through a link)."""
    info = os.lstat(path)
    return [info.st_dev, info.st_ino]


def real_folder(path):
    """Whether PATH is a folder itself (no link, no file)."""
    try:
        return stat.S_ISDIR(os.lstat(path).st_mode)
    except OSError:
        return False


def make_folder(path, mode=0o700):
    """The folder PATH, made where it is not there; ValueError where it is a link or no folder (the agent has nothing to
    do with these, but it is never followed all the same)."""
    path = Path(path)
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise ValueError(f"{path} is a link or no folder: something put it there; remove it (sandbox-ai never follows it)")
    try:
        path.mkdir(mode=mode, parents=True, exist_ok=True)
    except OSError as exc:
        raise ValueError(f"{path} cannot be made: {exc.strerror or exc}") from None
    return path


def folder_names(base):
    """The servers whose exchange folder is there, as a real folder, in BASE/exchange (sorted)."""
    try:
        names = sorted(entry.name for entry in os.scandir(Path(base) / EXCHANGE) if SERVER_NAME.fullmatch(entry.name))
    except OSError:
        return []
    return [name for name in names if real_folder(Path(base) / EXCHANGE / name)]


def make_point(base, server):
    """The empty mount point of SERVER's folder in BASE/POINTS (made, 0755, where it is not there); ValueError for a
    name no server has or where something else than a folder is there."""
    if not SERVER_NAME.fullmatch(str(server)):
        raise ValueError(f"{server!r} is not the name of an MCP server")
    return make_folder(Path(base) / POINTS / server, 0o755)


def agent_mounts(base, dry_run=False, servers=()):
    """[(host, sandbox, mode)] the agent's sandbox mounts for the exchange folders of BASE (mcp.exchange_base): BASE/POINTS
    read-only at /mcp, then the folder of each server there is (BASE/exchange/NAME) writable at /mcp/NAME - each on a
    mount point of its own, which that folder holds (make_point). SERVERS: those the start names (the folder is made
    where it is not there; a link or file in its place is left out: the server's own start refuses it in words) besides
    those whose folder is there. DRY_RUN: named, nothing made. ValueError for a link or file where a folder of
    sandbox-ai's own belongs."""
    base = Path(base)
    names = sorted({name for name in servers if SERVER_NAME.fullmatch(str(name))} | (
        set() if dry_run else set(folder_names(base))))
    mounts = [(base / POINTS, AGENT_ROOT, "ro")]
    if dry_run:
        return mounts + [(base / EXCHANGE / name, agent_path(name), "rw") for name in names]
    make_folder(base / EXCHANGE)
    make_folder(base / POINTS, 0o755)
    for name in names:
        try:
            make_folder(base / EXCHANGE / name)
            make_point(base, name)
        except ValueError:
            continue
        mounts.append((base / EXCHANGE / name, agent_path(name), "rw"))
    return mounts


# --- a server attached to a running start: its folder mounted at its mount point, live ------------------------------------
#
# As a live workspace is (workspaces.py: nothing runs in the sandbox): a helper of the user's own enters the sandbox's
# user namespace, clones the server's folder there (open_tree, still the folder that was checked: device and inode) and
# moves the clone onto /mcp/NAME in each of the sandbox's own mount namespaces (move_mount). /mcp must be the folder of
# mount points the start mounted (its device and inode), and the mount point the empty one there - nothing else is
# ever mounted on.

_modules = {}


def module(name):
    if name not in _modules:
        spec = importlib.util.spec_from_file_location(f"sandbox_{name}_for_mcp_exchange", HERE / f"{name}.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _modules[name] = loaded
    return _modules[name]


CLONE_NEWNS, CLONE_NEWUSER = 0x00020000, 0x10000000
SYS_MOVE_MOUNT = 429
MOVE_MOUNT_F_EMPTY_PATH, MOVE_MOUNT_T_EMPTY_PATH = 0x4, 0x40
MNT_DETACH, UMOUNT_NOFOLLOW = 2, 8
PROC = Path("/proc")
UNSURE = 4  # the helper's exit status when what it did may not have been undone


def mount_point(name, base_identity):
    """(fd of /mcp, fd of /mcp/NAME) in the current mount namespace, neither through a link. /mcp must be the folder of
    mount points of the start (BASE_IDENTITY: device, inode)."""
    try:
        base = os.open(AGENT_ROOT, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        raise OSError(errno.ENOENT, f"the sandbox has no {AGENT_ROOT} of its own") from None
    try:
        info = os.fstat(base)
        if [info.st_dev, info.st_ino] != list(base_identity):
            raise OSError(errno.ESTALE, f"{AGENT_ROOT} in the sandbox is not the folder of mount points of its session "
                                        "(started by an older sandbox-ai): nothing is mounted there; restart it")
        target = os.open(name, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=base)
    except BaseException:
        os.close(base)
        raise
    return base, target


def covered(target, placeholder):
    """Something is mounted on the mount point: what opens there is not its empty folder (PLACEHOLDER)."""
    info = os.fstat(target)
    return [info.st_dev, info.st_ino] != list(placeholder)


def mount_at(c, name, tree_fd, base_identity, placeholder):
    """Mount TREE_FD on /mcp/NAME of the current mount namespace; False where something is mounted there already (the
    start mounted the folder: nothing is stacked on it)."""
    ws = module("workspaces")
    base, target = mount_point(name, base_identity)
    try:
        if covered(target, placeholder):
            return False
        ws.check(c.syscall(SYS_MOVE_MOUNT, tree_fd, b"", target, b"", MOVE_MOUNT_F_EMPTY_PATH | MOVE_MOUNT_T_EMPTY_PATH),
                 f"mount {AGENT_ROOT}/{name}")
        return True
    finally:
        os.close(target)
        os.close(base)


def unmount_at(c, name, base_identity, placeholder):
    """What mount_at mounted on /mcp/NAME of the current mount namespace, detached again (an add that failed in a later
    namespace takes it out of the earlier ones)."""
    ws = module("workspaces")
    base, target = mount_point(name, base_identity)
    try:
        busy = covered(target, placeholder)
    finally:
        os.close(target)
        os.close(base)
    if busy:
        ws.check(c.umount2(f"{AGENT_ROOT}/{name}".encode(), MNT_DETACH | UMOUNT_NOFOLLOW), f"unmount {AGENT_ROOT}/{name}")


def helper(request, proc=PROC, c=None):
    """In this (fresh, single-threaded) process: enter the user namespace of REQUEST's "user", then mount "source" (still
    "identity": a clone of it, writable, nosuid, nodev) on /mcp/"name" in the mount namespace of every pid of "targets".
    "starts": the processes' start times when they were found (a PID that names another process now is refused). An add
    that fails in one namespace is taken out of those it reached (Unsure where that fails too)."""
    ws = module("workspaces")
    c = c or ws.libc()
    name, targets = request["name"], [int(pid) for pid in request["targets"]]
    if request.get("op") != "add" or not SERVER_NAME.fullmatch(str(name)):
        raise OSError(errno.EINVAL, "not a mount point of the exchange")
    user_pid, starts = int(request["user"]), request.get("starts") or {}
    user = os.open(Path(proc) / str(user_pid) / "ns" / "user", os.O_RDONLY | os.O_CLOEXEC)
    namespaces = [os.open(Path(proc) / str(pid) / "ns" / "mnt", os.O_RDONLY | os.O_CLOEXEC) for pid in targets]
    for pid in [user_pid, *targets]:  # after the namespaces were opened: what the descriptors hold is that process's
        if ws.start_time(pid, proc) is None or ws.start_time(pid, proc) != starts.get(str(pid)):
            raise OSError(errno.ESRCH, f"process {pid} of the sandbox is gone (its PID may name another process now): "
                                       "try again")
    ws.check(c.setns(user, CLONE_NEWUSER), "enter the sandbox's user namespace")
    # A mount namespace of our own, owned by the sandbox's user namespace, may clone the host's folder; each namespace
    # needs a clone of its own. Writable (the exchange), nosuid, nodev (workspaces.clone: without mount_setattr, nothing).
    ws.check(c.unshare(CLONE_NEWNS), "a private mount namespace")
    trees = [ws.clone(c, request["source"], request["identity"], "rw") for _ in namespaces]
    reached = []
    try:
        for index, fd in enumerate(namespaces):
            ws.check(c.setns(fd, CLONE_NEWNS), "enter a mount namespace of the sandbox")
            if mount_at(c, name, trees[index], request["base"], request["placeholder"]):
                reached.append(index)
    except OSError as exc:
        failed = False
        for index in reached:
            try:
                ws.check(c.setns(namespaces[index], CLONE_NEWNS), "enter a mount namespace of the sandbox")
                unmount_at(c, name, request["base"], request["placeholder"])
            except OSError:
                failed = True
        if failed:
            raise ws.Unsure(exc.errno or errno.EIO, f"{exc.strerror or exc}; and it could not be taken out again of "
                                                    "every mount namespace it reached") from None
        raise
    return 0


def run_helper(name, found, source, source_identity, base_identity, placeholder, proc=PROC, runner=None):
    """Run helper() in a process of its own: (status, error text). Only the sandbox's own mount namespaces (never one
    the agent made), each PID with its start time."""
    ws = module("workspaces")
    targets = ws.own_namespaces(found, proc)
    if not targets:
        return 1, "no mount namespace of the sandbox found"
    starts = {str(pid): ws.start_time(pid, proc) for pid in [found["user"], *targets]}
    gone = [pid for pid, value in starts.items() if value is None]
    if gone:
        return 1, f"process {gone[0]} of the sandbox is gone (has it ended?)"
    request = {"op": "add", "user": found["user"], "name": name, "targets": targets, "source": source,
               "identity": source_identity, "base": base_identity, "placeholder": placeholder, "starts": starts}
    command = [sys.executable, "-I", str(Path(__file__).resolve()), "--internal-helper", json.dumps(request)]
    try:
        result = (runner or subprocess.run)(command, capture_output=True, text=True, timeout=60,
                                            stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return UNSURE, "the helper did not finish within 60 s"
    return result.returncode, result.stderr.strip()[-500:]


def helper_main(argument):
    try:
        return helper(json.loads(argument))
    except OSError as exc:
        print(exc.strerror or str(exc), file=sys.stderr)
        return UNSURE if isinstance(exc, module("workspaces").Unsure) else 1


def attach_live(record, base, server, finder=None, runner=None, proc=PROC):
    """SERVER's exchange folder of BASE (mcp.exchange_base) mounted at /mcp/SERVER in the running sandbox RECORD: "mounted",
    or None where the server has no folder there (it works on another one). ValueError where the folder is a link, the
    sandbox's processes are not found, or the helper fails. FINDER, RUNNER, PROC: for tests."""
    if not SERVER_NAME.fullmatch(str(server)):
        raise ValueError(f"{server!r} is not the name of an MCP server")
    base = Path(base)
    folder = base / EXCHANGE / server
    try:
        info = os.lstat(folder)
    except OSError:
        return None
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"{folder} (the exchange folder of {server}) is a link or no folder - something put it there; "
                         "remove it (sandbox-ai never follows it)")
    point = make_point(base, server)
    found = (finder or module("devices").sandbox_processes)(record)
    if not found:
        raise ValueError("the sandbox's processes were not found (has it ended?)")
    status, error = run_helper(server, found, str(folder), identity(folder), identity(base / POINTS), identity(point),
                               proc=proc, runner=runner)
    if status:
        raise ValueError((error or "the helper failed") + ("; it may still be mounted in a part of the sandbox"
                                                           if status == UNSURE else ""))
    return "mounted"


if __name__ == "__main__" and len(sys.argv) == 3 and sys.argv[1] == "--internal-helper":
    raise SystemExit(helper_main(sys.argv[2]))
