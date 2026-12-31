#!/usr/bin/env python3
"""Catalog MCP servers under Bubblewrap: the same server as the container image, from a root file system archive
of that image (published with it, its SHA-256 in the signed catalog), run per connection like the container:

  bwrap --unshare-all (the network too, or slirp4netns without the host's loopback for a server with network,
        whose egress rules - mcp_egress.py: the internet, not your network - are loaded before the server runs)
        --uid U --gid U --ro-bind ROOTFS / --proc /proc --dev /dev --tmpfs /tmp --cap-drop ALL --clearenv
        --die-with-parent --new-session [--ro-bind|--bind HOST TARGET] -- ENTRYPOINT

in a systemd scope with the memory and process limits when the user's systemd runs (as Bubblewrap agents are).
The archive is checked against its SHA-256 before anything of it is unpacked, and unpacked without trusting it:
no absolute paths, no "..", no devices, nothing written through a link, no setuid bits. The tree lives in
~/.local/share/sandbox-ai/mcp-rootfs/SHA256/ and is mounted read-only.

  mcp_rootfs.py --internal-bwrap DEFINITION.json   (the bridge's command for each connection: bwrap with its
                                                   arguments through a pipe, and slirp4netns with the egress rules
                                                   for a server with network)

Standard library only (bwrap, and slirp4netns and nft for a server with network, on the host).
"""
import ctypes
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import socket
import stat
import subprocess
import sys
import tarfile
import tempfile
import time

ROOTFS_LIMIT = 2 << 30          # bytes of an archive
UNPACKED_LIMIT = 6 << 30        # bytes of what it unpacks to
MEMBERS_LIMIT = 200000
SHA256 = re.compile(r"[0-9a-f]{64}")
ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")


def store():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "sandbox-ai" / "mcp-rootfs"


def rootfs_dir(sha256):
    if not SHA256.fullmatch(str(sha256)):
        raise ValueError("a rootfs is named by its SHA-256 (64 hex digits)")
    return store() / sha256


# What a download may take altogether (read_https): the socket's timeout is that of each read, so a server that sends a
# byte every few seconds held a download for as long as it liked. FETCH_FLOOR_SECONDS for any, and FETCH_SECONDS_PER_MIB
# for each MiB it may be (its declared size, else the limit): 0.5 MiB/s (4 Mbit/s) is the slowest line that finishes.
FETCH_FLOOR_SECONDS = 120
FETCH_SECONDS_PER_MIB = 2.0


def fetch_seconds(size):
    """The time a download of SIZE bytes may take."""
    return FETCH_FLOOR_SECONDS + FETCH_SECONDS_PER_MIB * size / (1 << 20)


def https_opener(context=None):
    """A urllib opener that follows a redirect only to https: a download from an https address never goes on over plain
    http (what it brings is read as it came - a catalog's signature, an archive's hash, protect only what they cover)."""
    import urllib.request

    class HttpsOnly(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if not str(newurl).lower().startswith("https://"):
                raise ValueError(f"{req.full_url[:200]} redirects to {str(newurl)[:200]}, which is not https: not "
                                 "followed")
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    opener_connections = []  # the connections this opener made (read_https closes them at its deadline)

    def tracked(base):
        class Tracked(base):
            def do_open(self, http_class, req, **kwargs):
                def connection(*args, **more):
                    found = http_class(*args, **more)
                    opener_connections.append(found)
                    del opener_connections[:-16]  # (the last few: a download makes one, a redirect another)
                    return found
                return super().do_open(connection, req, **kwargs)
        return Tracked
    opener = urllib.request.build_opener(HttpsOnly, tracked(urllib.request.HTTPHandler)(),
                                         tracked(urllib.request.HTTPSHandler)(context=context))
    opener.connections = opener_connections
    return opener


def read_https(url, limit, headers=None, timeout=60, seconds=None, opener=None):
    """The bytes of URL, at most LIMIT + 1 (more than LIMIT: the caller refuses it), read in pieces under one deadline
    (SECONDS, else fetch_seconds of its declared size or LIMIT) - TimeoutError when it is over - and closed; a
    redirect to another scheme than https is refused (https_opener). TIMEOUT: the socket's, for each read."""
    import threading
    import urllib.request
    request = urllib.request.Request(url, headers=headers or {})
    began, found = time.monotonic(), []
    opener = opener or https_opener()
    # The header phase (review 2026-12-02 r2-13): opener.open waits for the answer's headers with the socket's timeout of
    # each read, so a server that sends a header byte every few seconds held it as long as it liked. A watchdog closes the
    # connections the opener made at the deadline (SECONDS, else FETCH_FLOOR_SECONDS: the size is not known before the
    # headers have come); an opener built elsewhere (no record of its connections) is left to the socket's timeout.
    late = threading.Event()

    def expire():
        late.set()
        for connection in list(getattr(opener, "connections", ())):
            with contextlib.suppress(Exception):
                connection.sock.shutdown(socket.SHUT_RDWR)
    watchdog = threading.Timer(seconds if seconds is not None else FETCH_FLOOR_SECONDS, expire)
    watchdog.daemon = True
    watchdog.start()
    try:
        response = opener.open(request, timeout=timeout)
    except Exception:
        if late.is_set():
            raise TimeoutError(f"{url}: the download was not finished within "
                               f"{seconds if seconds is not None else FETCH_FLOOR_SECONDS:g} s") from None
        raise
    finally:
        watchdog.cancel()
    if late.is_set():
        response.close()
        raise TimeoutError(f"{url}: the download was not finished within "
                           f"{seconds if seconds is not None else FETCH_FLOOR_SECONDS:g} s")
    with response:
        declared = (getattr(response, "headers", None) or {}).get("Content-Length")
        if seconds is None:
            seconds = fetch_seconds(min(int(declared), limit) if str(declared).isdigit() else limit)
        size = 0
        while size <= limit:
            if time.monotonic() - began > seconds:
                raise TimeoutError(f"{url}: the download was not finished within {seconds:g} s")
            # (read1: what has come, not the whole piece asked for - read(n) waits for all n bytes, and a server that
            # sends a byte now and then would hold it past the deadline)
            piece = getattr(response, "read1", response.read)(min(1 << 16, limit + 1 - size))
            if not piece:
                break
            found.append(piece)
            size += len(piece)
    return b"".join(found)


READ_TRIES = 3  # reads of a catalog's file or a download (mcp: the catalogs; toolchains.json) before it counts as unread
READ_RETRY_SECONDS = 2  # seconds before the next read, times the reads so far


def passing(exc):
    """Whether reading a file failed for a moment - a dropped or refused connection, a busy server (429, 5xx: GitHub's
    raw files in CI 2026-12-26 answered "Backend.max_conn reached" now and then), a timeout - and not because it is not
    there (404, 403, 410, no such file) or for any other reason, which is read once (a fetch that refuses a file "not
    there" was asked three times, 6 s apart: ci.yml #245)."""
    import http.client
    import socket
    import urllib.error
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code >= 500 or exc.code in (408, 425, 429)
    return isinstance(exc, (urllib.error.URLError, ConnectionError, TimeoutError, socket.timeout,
                            http.client.IncompleteRead))  # (socket.timeout: no TimeoutError before 3.10)


def again(read, source):
    """READ(SOURCE), read again up to READ_TRIES times when it fails for a moment (passing); its last failure else."""
    for attempt in range(1, READ_TRIES + 1):
        try:
            return read(source)
        except Exception as exc:  # noqa: BLE001 - raised as it is unless it passes
            if attempt == READ_TRIES or not passing(exc):
                raise
        time.sleep(READ_RETRY_SECONDS * attempt)


def fetch(url, sha256, read=None):
    """The archive at URL (https, or a local file), checked against SHA256; the bytes. A download that fails for a
    moment is made again (again)."""
    if url.startswith("https://"):
        read = read or (lambda u: read_https(u, ROOTFS_LIMIT, timeout=120))
        data = again(read, url)
    elif url.startswith("/") or url.startswith("file://"):
        path = Path(url[len("file://"):] if url.startswith("file://") else url)
        with open(path, "rb") as stream:
            data = stream.read(ROOTFS_LIMIT + 1)
    else:
        raise ValueError(f"{url}: a rootfs comes from an https URL or a local file")
    if len(data) > ROOTFS_LIMIT:
        raise ValueError(f"{url}: larger than {ROOTFS_LIMIT >> 30} GiB")
    found = hashlib.sha256(data).hexdigest()
    if found != sha256:
        raise ValueError(f"{url}: SHA-256 {found}, the signed catalog says {sha256}: not used")
    return data


def safe_name(name):
    """NAME of an archive member as a relative path inside the tree, or ValueError."""
    # Every root goes: POSIX keeps a leading "//" as a root of its own ("//etc/x" has the parts "//", "etc", "x"),
    # which joined to the tree would name the host's /etc/x itself.
    path = PurePosixPath(str(name).lstrip("/"))
    parts = [p for p in path.parts if p not in ("", ".")]
    if path.is_absolute() or any(p == ".." or "\0" in p or p.startswith("/") for p in parts):
        raise ValueError(f"archive member {name!r} leaves the tree")
    return PurePosixPath(*parts) if parts else None


def directory_of(root, relative):
    """ROOT/RELATIVE's parent, created as real directories: never through a link the archive made."""
    if PurePosixPath(relative).is_absolute():  # safe_name gives none; joined, it would replace ROOT
        raise ValueError(f"archive member {relative} leaves the tree")
    current = root
    for part in relative.parent.parts:
        current = current / part
        try:
            info = os.lstat(current)
        except FileNotFoundError:
            os.mkdir(current, 0o755)
            continue
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"archive member {relative} lies below {current.relative_to(root)}, which is no "
                             "directory (a link?)")
    return current


# Terminal descriptions (ncurses' terminfo, which Python's toolchain carries): a few differ only in case (Eterm and
# eterm, NCR260VT300WPP and ncr260vt300wpp). Where the file system takes them for one name the first is kept and the
# others are left out (said): a description of an old terminal, never a program or a library.
CASE_SPARE = re.compile(r"(?:.*/)?share/terminfo/.+")


def same_member(one, other):
    """Whether the archive members ONE and OTHER (tarfile.TarInfo) are the same entry twice: two folders, or two links
    to the same target."""
    if one.isdir() and other.isdir():
        return True
    return one.type == other.type and (one.issym() or one.islnk()) and one.linkname == other.linkname


def unpack(data, target, case_sensitive=True, notes=None):
    """DATA (a tar archive, compressed or not: its bytes, or a file open for reading - a toolchain's archive is
    never held in memory) into TARGET (made new), without trusting it; the tree read-only. CASE_SENSITIVE False (the
    store's file system takes Name and name for one file, as macOS's does): two such names are one folder when both
    are folders and one entry when both are the same link; a terminal description (CASE_SPARE) keeps the first, the
    others said in NOTES (a list); any other two are refused, never unpacked with one of them lost."""
    if target.exists():
        raise ValueError(f"{target} exists")
    work = Path(tempfile.mkdtemp(prefix=".unpack-", dir=target.parent))
    total, folded, spared = 0, {}, []
    try:
        with tarfile.open(fileobj=io.BytesIO(data) if isinstance(data, (bytes, bytearray)) else data,
                          mode="r:*") as archive:
            members = archive.getmembers()
            if len(members) > MEMBERS_LIMIT:
                raise ValueError(f"the archive has more than {MEMBERS_LIMIT} entries")
            for member in members:
                relative = safe_name(member.name)
                if relative is None:
                    continue
                if not case_sensitive:
                    other, first = folded.setdefault(str(relative).casefold(), (str(relative), member))
                    if other != str(relative):
                        if same_member(first, member):
                            continue
                        if CASE_SPARE.fullmatch(str(relative)) and not member.isdir() and not first.isdir():
                            spared.append(str(relative))
                            continue
                        raise ValueError(f"the archive has {other} and {relative}, which this file system takes "
                                         "for one name: not unpacked here")
                parent = directory_of(work, relative)
                path = parent / relative.name
                mode = member.mode & 0o755  # no setuid, setgid, sticky or world-write bits
                if member.isdir():
                    try:
                        os.mkdir(path, 0o755)
                    except FileExistsError:
                        if not stat.S_ISDIR(os.lstat(path).st_mode):
                            raise ValueError(f"archive member {relative}: a directory where something else is")
                elif member.isfile():
                    total += member.size
                    if total > UNPACKED_LIMIT:
                        raise ValueError(f"the archive unpacks to more than {UNPACKED_LIMIT >> 30} GiB")
                    source = archive.extractfile(member)
                    with contextlib_suppress_exists(path):
                        os.unlink(path)  # a later entry of the same name replaces the earlier one
                    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
                    with os.fdopen(fd, "wb") as stream:
                        shutil.copyfileobj(source, stream)
                    os.chmod(path, mode | 0o400)
                elif member.issym():
                    with contextlib_suppress_exists(path):
                        os.unlink(path)
                    os.symlink(member.linkname, path)  # resolved inside the sandbox's root, never here
                elif member.islnk():
                    other = safe_name(member.linkname)
                    if other is None:
                        raise ValueError(f"archive member {relative}: a hard link to nothing")
                    source_path = work / other
                    if os.path.islink(source_path) or not source_path.is_file() or \
                            any(os.path.islink(work / Path(*other.parts[:i])) for i in range(1, len(other.parts))):
                        raise ValueError(f"archive member {relative}: a hard link to {other}, which is no file of it")
                    with contextlib_suppress_exists(path):
                        os.unlink(path)
                    os.link(source_path, path)
                # devices, FIFOs and anything else are left out: /dev comes from bwrap
        for directory, dirs, files in os.walk(work):  # read-only from now on (bwrap mounts it read-only too)
            for name in files:
                path = Path(directory) / name
                if not path.is_symlink():
                    os.chmod(path, os.lstat(path).st_mode & 0o555)
        os.replace(work, target)
        for directory, dirs, _ in os.walk(target):
            for name in dirs:
                path = Path(directory) / name
                if not path.is_symlink():
                    os.chmod(path, 0o555)
        os.chmod(target, 0o555)
    except BaseException:
        remove(work)
        raise
    if spared and notes is not None:
        notes.append(f"{len(spared)} terminal description{'s' if len(spared) != 1 else ''} that differ only in case "
                     f"from another were left out (this file system takes both for one name): "
                     f"{', '.join(spared[:5])}{' ...' if len(spared) > 5 else ''}")
    return target


class contextlib_suppress_exists:
    """Suppress FileNotFoundError for an unlink of a path that may not be there; refuse a directory."""

    def __init__(self, path):
        self.path = path

    def __enter__(self):
        if os.path.lexists(self.path) and stat.S_ISDIR(os.lstat(self.path).st_mode) and not os.path.islink(self.path):
            raise ValueError(f"archive member {self.path.name}: a file where a directory is")

    def __exit__(self, kind, value, trace):
        return kind is FileNotFoundError


def remove(path):
    """A tree of read-only directories, removed."""
    if not os.path.lexists(path):
        return
    for directory, dirs, _ in os.walk(path):
        for name in dirs:
            child = Path(directory) / name
            if not child.is_symlink():
                os.chmod(child, 0o700)
    os.chmod(path, 0o700)
    shutil.rmtree(path)


def install(url, sha256, read=None):
    """The checked, unpacked tree of the archive URL with SHA256 (kept: a second server or add of it is free)."""
    target = rootfs_dir(sha256)
    if target.is_dir():
        return target
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    return unpack(fetch(url, sha256, read), target)


def validated(rootfs, where):
    """The "rootfs" of a definition: {"path", "sha256", "entrypoint", "user", "workdir", "env"}, every value checked."""
    if not isinstance(rootfs, dict) or set(rootfs) - {"path", "sha256", "entrypoint", "user", "workdir", "env"}:
        raise ValueError(f"{where}: rootfs is {{path, sha256, entrypoint, user, workdir, env}}")
    if not SHA256.fullmatch(str(rootfs.get("sha256"))):
        raise ValueError(f"{where}: rootfs sha256 must be 64 hex digits")
    if rootfs.get("path") != str(rootfs_dir(rootfs["sha256"])):
        raise ValueError(f"{where}: rootfs path must be its place in {store()}")
    entrypoint = rootfs.get("entrypoint")
    if not isinstance(entrypoint, list) or not entrypoint or len(entrypoint) > 32 or not all(
            isinstance(v, str) and v and "\0" not in v and len(v) < 4096 for v in entrypoint) or \
            not entrypoint[0].startswith("/"):
        raise ValueError(f"{where}: rootfs entrypoint must be an absolute program and its arguments")
    user = rootfs.get("user", 65534)
    if isinstance(user, bool) or not isinstance(user, int) or not 1 <= user <= 65535:
        raise ValueError(f"{where}: rootfs user must be a UID from 1 to 65535 (never root)")
    workdir = rootfs.get("workdir", "/tmp")
    if not isinstance(workdir, str) or not workdir.startswith("/") or ".." in workdir.split("/"):
        raise ValueError(f"{where}: rootfs workdir must be an absolute path")
    env = rootfs.get("env", {})
    if not isinstance(env, dict) or len(env) > 32 or not all(
            isinstance(k, str) and ENV_NAME.fullmatch(k) and isinstance(v, str) and "\0" not in v and len(v) < 4096
            for k, v in env.items()):
        raise ValueError(f"{where}: rootfs env must map variable names to text")
    return rootfs


def limits_prefix(definition, launcher):
    """systemd-run --user --scope with the memory, CPU and process limits, as the Bubblewrap agents get them, or []. The
    CPU limit only where the cpu controller is delegated to the user (as the launcher's limits_prefix)."""
    if not shutil.which("systemd-run") or not launcher.user_manager_running():
        return []
    memory = str(definition.get("memory", "512m")).upper()
    cpus = definition.get("cpus")
    cpus = float(cpus) if cpus is not None else max(1, (os.cpu_count() or 1) // 2)
    controllers = launcher.delegated_controllers() if hasattr(launcher, "delegated_controllers") else None
    quota = ["-p", f"CPUQuota={int(round(cpus * 100))}%"] if controllers is None or "cpu" in controllers else []
    # systemd-run finds the user manager through XDG_RUNTIME_DIR and DBUS_SESSION_BUS_ADDRESS: given as the launcher's
    # user_bus_environment gives them, whatever the caller's are (a live check's own runtime folder, an app started
    # without them: "Failed to connect to user scope bus via local transport"). The wrapper starts bwrap with a bare
    # environment of its own, so none of this reaches the server.
    runtime = f"/run/user/{os.getuid()}"
    return ["env", f"XDG_RUNTIME_DIR={runtime}", f"DBUS_SESSION_BUS_ADDRESS=unix:path={runtime}/bus",
            "systemd-run", "--user", "--scope", "--quiet", "--collect", "-p", f"MemoryMax={memory}",
            # No swap beyond its memory, as its container has none (security review 2026-12-21, R8-04).
            "-p", "MemorySwapMax=0", *quota, "-p", f"TasksMax={definition.get('pids', 128)}", "--"]


def tmp_bytes(size):
    """Bytes of the server's /tmp size ("64m", "1g"; mcp.py checked it): 64 MiB for anything else."""
    match = re.fullmatch(r"([1-9][0-9]{0,5})([mg])", str(size).strip().lower())
    return int(match[1]) << (30 if match[2] == "g" else 20) if match else 64 << 20


def submounts(host, mountinfo="/proc/self/mountinfo"):
    """[mount point] of the file systems mounted below the host folder HOST (this machine's mount table), the topmost of
    each branch only (what lies below one of them is covered with it), never HOST itself (with / as the folder the
    table's / is the folder, not below it). [] where the table cannot be read."""
    base = str(host).rstrip("/")
    try:
        text = Path(mountinfo).read_text(errors="replace")
    except OSError:
        return []
    found = []
    for line in text.splitlines():
        fields = line.split(" - ")[0].split()
        if len(fields) < 5:
            continue
        point = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), fields[4])
        if point.startswith(base + "/") and point.rstrip("/") != base and point not in found:
            found.append(point)
    found.sort(key=lambda point: (point.count("/"), point))
    top = []
    for point in found:
        if not any(point.startswith(above.rstrip("/") + "/") for above in top):
            top.append(point)
    return top


def checked_records(environ, definition):
    """The records the server's start made of its host folders (SANDBOX_AI_MCP_MOUNTS: [{"path", "dev", "ino"}], one per
    mount of DEFINITION in its order), or None where there are none to compare with."""
    try:
        records = json.loads((environ or {}).get("SANDBOX_AI_MCP_MOUNTS") or "[]")
    except (ValueError, RecursionError):
        return None
    mounts = definition.get("mounts", [])
    if not records or not isinstance(records, list) or len(records) != len(mounts) or not all(
            isinstance(record, dict) and isinstance(record.get("path"), str) for record in records):
        return None
    return records


def checked_host(mount, host, record):
    """The folder HOST of MOUNT, which bwrap resolves by its path when it starts: it must be the folder the server's start
    recorded (RECORD: path, device, inode) - itself, no link, the same folder. ValueError otherwise (the server is not
    started: a folder the agent could write was swapped, review 0.2.80 F). Returns the recorded path."""
    path = record["path"]
    try:
        info = os.lstat(path)
    except OSError as exc:
        raise ValueError(f"the folder {mount['target']} ({path}) cannot be looked at: {exc.strerror or exc}") from None
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode) or (info.st_dev, info.st_ino) != (
            record.get("dev"), record.get("ino")) or host != path:
        raise ValueError(f"the folder {mount['target']} ({path}) has changed since the server started (a link, or another "
                         "folder): start the server again after checking it")
    return path


def submount_masks(host, target, mountinfo="/proc/self/mountinfo"):
    """[path in the server] of the file systems mounted below the host folder HOST that bound at TARGET would carry along
    (submounts): what bwrap_args covers. [] where the table cannot be read."""
    base = str(host).rstrip("/")
    return [str(PurePosixPath(target) / point[len(base) + 1:]) for point in submounts(host, mountinfo)]


def submount_covers(host, target, mountinfo="/proc/self/mountinfo"):
    """bwrap's arguments that cover what is mounted below the host folder HOST bound at TARGET: an empty tmpfs on a
    folder, /dev/null on a single mounted file (a tmpfs goes on no file: Bubblewrap would end), nothing for a mount
    point you cannot reach - the server, as you, cannot either, and Bubblewrap would end at it."""
    base, args = str(host).rstrip("/"), []
    for point in submounts(host, mountinfo):
        inside = str(PurePosixPath(target) / point[len(base) + 1:])
        try:
            folder = stat.S_ISDIR(os.stat(point).st_mode)
        except PermissionError:
            continue
        except OSError:
            folder = True
        args += ["--tmpfs", inside] if folder else ["--ro-bind", "/dev/null", inside]
    return args


_bwrap_help = None


def bwrap_help():
    """What `bwrap --help` says (once per process; "" without a bwrap that answers)."""
    global _bwrap_help
    if _bwrap_help is None:
        try:
            done = subprocess.run(["bwrap", "--help"], capture_output=True, text=True, timeout=10,
                                  stdin=subprocess.DEVNULL)
            _bwrap_help = (done.stdout or "") + (done.stderr or "")
        except (OSError, subprocess.SubprocessError):
            _bwrap_help = ""
    return _bwrap_help


def userns_closed():
    """bwrap's --disable-userns for a server (Bubblewrap 0.8 and later): no user namespace of its own in its sandbox,
    as the image servers' filter refuses one in their containers (mcp.seccomp_profile_file; security review
    2026-12-21, G-04). [] with an older bwrap, and with SANDBOX_AI_SYSCALL_FILTER=off (the human's switch)."""
    if os.environ.get("SANDBOX_AI_SYSCALL_FILTER") == "off" or "--disable-userns" not in bwrap_help():
        return []
    return ["--disable-userns"]


def bwrap_args(definition, environ=None, hosts_file=None, mountinfo="/proc/self/mountinfo"):
    """bwrap's arguments for one instance of a rootfs server, hardened as image_command. They go to bwrap through a
    pipe (--args FD), never on a command line: a variable's value (a secret) would show in /proc/PID/cmdline.
    HOSTS_FILE: an allowlist server's /etc/hosts (its pinned hosts). MOUNTINFO: this machine's mount table (what is mounted
    below a folder is covered: submount_covers)."""
    environ = os.environ if environ is None else environ
    rootfs = definition["rootfs"]
    user = str(rootfs.get("user", 65534))
    args = ["--die-with-parent", "--new-session", "--unshare-user", "--unshare-ipc", "--unshare-pid", "--unshare-uts",
            "--unshare-cgroup-try", "--unshare-net", "--uid", user, "--gid", user,
            "--ro-bind", rootfs["path"], "/", "--proc", "/proc", "--dev", "/dev",
            "--size", str(tmp_bytes(definition.get("tmp", "64m"))), "--tmpfs", "/tmp", "--cap-drop", "ALL",
            "--clearenv", *userns_closed()]
    if definition.get("pid1") == "server":
        # The server is PID 1 of its PID namespace and reaps its children itself: no reaper of bwrap's there holding
        # the MCP connection's stdin and stdout, which every process of the server could open through /proc/1/fd
        # (mcp.py's PID1_VALUES; the definition was checked there).
        args.insert(args.index("--unshare-pid") + 1, "--as-pid-1")
    if definition.get("network", "none") != "none":
        # The resolver slirp4netns answers at (10.0.2.3), as pasta gives the image servers theirs.
        # (a server of its session's network: the stub of its namespace, mcp_session_egress.py)
        args += ["--ro-bind", resolv_conf((definition.get("egress") or {}).get("kind") == "session"), "/etc/resolv.conf"]
    if hosts_file is not None:
        args += ["--ro-bind", str(hosts_file), "/etc/hosts"]
    records = checked_records(environ, definition)
    for index, mount in enumerate(definition.get("mounts", [])):
        if not os.path.isabs(os.path.expanduser(str(mount["host"]))):  # (the start's workspace, bound at a start only)
            raise ValueError(f"the folder {mount['target']} is the start's workspace, bound only for a start")
        host = str(Path(os.path.expanduser(mount["host"])).resolve())
        if records is not None:
            host = checked_host(mount, host, records[index])
        args += ["--bind" if mount.get("mode") == "rw" else "--ro-bind", host, mount["target"]]
        # Bubblewrap's bind carries every file system mounted below the folder along (it has no form without them): each
        # is covered with an empty tmpfs, so that /proc, /sys, /dev and other disks below it never reach the server
        # (security report M1, 2026-12-13). The closest safe form there is.
        args += submount_covers(host, mount["target"], mountinfo)
    for key, value in sorted(rootfs.get("env", {}).items()):
        args += ["--setenv", key, value]
    for name in definition.get("env", []):  # from the bridge's environment, as podman's --env=NAME
        if name in environ:
            args += ["--setenv", name, environ[name]]
    # Options only: bwrap reads nothing but options from --args FD - a command after "--" there is dropped, and bwrap
    # without one printed its usage and exited 1 (every rootfs server failed to start). The command follows --args on
    # bwrap's command line (entrypoint(): from the signed rootfs.json, no secret in it).
    return [*args, "--chdir", rootfs.get("workdir", "/tmp")]


def entrypoint(definition):
    """The server's command, for bwrap's command line after --args FD and "--"."""
    return ["--", *definition["rootfs"]["entrypoint"]]


def bwrap_command(definition_file, definition, launcher=None):
    """The bridge's command for one connection: this file's wrapper reads DEFINITION_FILE (the checked definition,
    in the server's state directory) and starts bwrap; in a systemd scope with the limits when there is one."""
    prefix = limits_prefix(definition, launcher) if launcher is not None else []
    return [*prefix, sys.executable, "-I", str(Path(__file__).resolve()), "--internal-bwrap", str(definition_file)]


def resolv_conf(stub=False):
    """A resolv.conf naming slirp4netns's DNS forwarder, written once for every server; STUB (a server of its session's
    network): the DNS stub of its own namespace, 127.0.0.1."""
    path = store() / ("resolv-stub.conf" if stub else "resolv.conf")
    text = "nameserver 127.0.0.1\n" if stub else "nameserver 10.0.2.3\n"
    if not path.is_file() or path.read_text() != text:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(0o644)
    return str(path)


def args_pipe(args):
    """A pipe's read end holding ARGS NUL-separated, for bwrap --args."""
    read, write = os.pipe()
    data = b"".join(os.fsencode(arg) + b"\0" for arg in args)
    if len(data) > 60000:  # the pipe's buffer; a definition never comes near it
        raise ValueError("the bwrap arguments are too long")
    os.write(write, data)
    os.close(write)
    os.set_inheritable(read, True)  # bwrap reads it after exec
    return read


def bwrap_environment():
    """The environment bwrap itself starts with: the PATH that finds it, nothing else (see run)."""
    return {"PATH": os.environ.get("PATH") or os.defpath}


SLIRP_RESOLVER = "nameserver 10.0.2.3\n"  # (resolv_conf: what the server's lookups go to)
_egress = None


def egress_module():
    """mcp_egress.py beside this file: the rules and how they are loaded into the sandbox's namespace."""
    global _egress
    if _egress is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_egress_for_rootfs",
                                                      Path(__file__).resolve().with_name("mcp_egress.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _egress = module
    return _egress


def refused(why):
    print(f"sandbox-ai mcp: egress: MCP server refused: {why}", file=sys.stderr, flush=True)
    return 125


def bwrap_info(stream, limit=65536):
    """bwrap's --info-fd reply: one JSON object, pretty-printed over several lines ({"child-pid": ...}). Read until
    it is complete (bwrap keeps the descriptor open while it waits on --block-fd); {} when it ends without one."""
    import json
    data = b""
    while len(data) < limit:
        chunk = stream.read1(4096) if hasattr(stream, "read1") else stream.read(4096)
        if not chunk:
            break
        data += chunk
        try:
            return json.loads(data)
        except (ValueError, RecursionError):
            continue
    return {}


def slirp_anchor(pid, egress):
    """(the PID slirp4netns is pointed at, the anchor process or None). bwrap --unshare-user --uid U puts the server
    into a second, nested user namespace that has no right over its network namespace; slirp4netns joins
    /proc/PID/ns/user and .../net of the PID it is given - in its child, and (--enable-sandbox) its parent joins that
    user namespace too - and its --netns-type=path mode leaves the parent out (slirp4netns 1.3: "setegid(0)", "parent
    failed"). So it is given an anchor: a process of this launcher in the user namespace that OWNS the server's
    network namespace and in that network namespace (mcp_egress.enter_namespaces, without CAP_NET_ADMIN), which only
    waits on its stdin and ends once slirp4netns is attached. ValueError when it cannot be made."""
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)  # (loaded here: never a dlopen() between fork and exec)
    try:
        anchor = subprocess.Popen([sys.executable, "-I", "-S", "-c", "import sys; sys.stdin.buffer.read()"],
                                  stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                  env={}, preexec_fn=lambda: egress.enter_namespaces(pid, libc, net_admin=False))
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"the server's network namespace could not be entered for slirp4netns ({exc})") from None
    return anchor.pid, anchor


def end_anchor(anchor):
    """The anchor (slirp_anchor) ended: its stdin closed, then waited for (killed if it does not end)."""
    if anchor is None:
        return
    with contextlib.suppress(OSError):
        anchor.stdin.close()
    try:
        anchor.wait(timeout=5)
    except subprocess.TimeoutExpired:
        anchor.kill()
        anchor.wait()


def started_folders(pid, definition, records, proc="/proc"):
    """The folders of the server whose bwrap is process PID, held back on --block-fd: each mount's TARGET in the server's own
    mount namespace (/proc/PID/root) is the folder its record says (device and inode), seen after bwrap resolved the host
    path by itself - not what a link put in its place since the start's check was. ValueError otherwise (the server is
    never released: the caller kills bwrap), also where it cannot be looked at (fail closed)."""
    for mount, record in zip(definition.get("mounts", []), records):
        inside = f"{proc}/{int(pid)}/root{mount['target']}"
        try:
            info = os.stat(inside)
        except OSError as exc:
            raise ValueError(f"the folder {mount['target']} of the server cannot be looked at in its sandbox "
                             f"({exc.strerror or exc}): not started") from None
        if (info.st_dev, info.st_ino) != (record.get("dev"), record.get("ino")):
            raise ValueError(f"the folder {mount['target']} in the server's sandbox is not the folder that was checked "
                             f"({record['path']}): something replaced it while the server started; not started")


def run(definition, environ=None):
    """One instance: bwrap with the arguments through --args; for a server with network, slirp4netns attached to its
    network namespace (the outside network, never the host's loopback) and its egress rules ("egress" of the checked
    definition: mcp_egress.py) loaded there while bwrap waits on --block-fd - only then does the server start. Its
    stdin and stdout stay the MCP connection the bridge gave this process. Returns bwrap's exit status (125: refused,
    nothing of the server ran)."""
    import json
    network = definition.get("network", "none") != "none"
    config = definition.get("egress") if network else None
    if network and not (isinstance(config, dict) and config.get("kind")):
        return refused("a server with network has no egress rules: it would reach your network (start it again)")
    pins, hosts_file = [], None
    if network:
        egress = egress_module()
        # As the Podman guard reads them at each connection (mcp_egress.resolved): where an egress-all server goes (your
        # default mcp_egress_default) and the TLS name check (the server's own, else mcp_tls_check). Read here, before
        # bwrap's arguments are made (its resolv.conf is the kind's): the plan's egress alone ran no relay with the
        # check on, shown as on (review 0.2.81 a).
        config = egress.resolved(config)
        definition = {**definition, "egress": config}
        tls = config.get("tls_check") is True
        if tls and not (config["kind"] == "session" and config.get("log")):
            return refused("the TLS name check is for a server of its session, whose connections are watched")
        try:
            pins, names = egress.pins_of(config)
            if config["kind"] in ("hosts", "targets"):  # (mcp_egress.PINNED)
                hosts_file = egress.write_hosts(config["hosts_file"], names)
        except (OSError, ValueError, KeyError) as exc:
            return refused(str(exc))
    try:
        built = bwrap_args(definition, environ, hosts_file)
    except ValueError as exc:  # (a folder that is not the one that was checked: nothing of the server runs)
        return refused(str(exc))
    args = args_pipe(built)
    # bwrap's own process is PID 1 of the server's PID namespace and keeps the environment it was started with (every
    # process of the server reads it at /proc/1/environ; --clearenv empties only the command's): PATH alone, never
    # the launcher's environment with its API keys. What the server needs goes through --setenv in the args pipe.
    bare = bwrap_environment()
    records = checked_records(os.environ if environ is None else environ, definition)
    if not network and records is None:
        os.execvpe("bwrap", ["bwrap", "--args", str(args), *entrypoint(definition)], bare)
    info_r, info_w = os.pipe()
    ready_r, ready_w = os.pipe()
    gate_r, gate_w = os.pipe()  # bwrap waits on it (--block-fd) before the server runs: until the rules are in
    child = subprocess.Popen(["bwrap", "--info-fd", str(info_w), "--block-fd", str(gate_r), "--args", str(args),
                              *entrypoint(definition)], pass_fds=(info_w, gate_r, args), env=bare)
    os.close(info_w)
    os.close(args)
    os.close(gate_r)
    slirp = watch = None
    try:
        with os.fdopen(info_r, "rb") as stream:
            info_r = None
            pid = int(bwrap_info(stream)["child-pid"])
        # Before anything of the server runs: what bwrap mounted as its folders is the folder that was checked - looked
        # at in its own mount namespace, where bwrap has resolved the paths itself (review 0.2.80 F).
        if records is not None:
            started_folders(pid, definition, records)
        if network:
            target, anchor = slirp_anchor(pid, egress)
            try:
                slirp = subprocess.Popen(["slirp4netns", "--configure", "--disable-host-loopback", "--enable-sandbox",
                                          "--enable-seccomp", "--mtu=65520", "--ready-fd", str(ready_w), str(target),
                                          "tap0"], pass_fds=(ready_w,), stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL)
                os.close(ready_w)
                ready_w = None
                ready = os.read(ready_r, 1)
            finally:
                end_anchor(anchor)
            if ready != b"1":  # it ended without a word: the server would run with no network at all
                raise ValueError("slirp4netns did not attach to the server's network namespace (its error above)")
            egress.load_into_sandbox(pid, egress.rules_for(config, SLIRP_RESOLVER, pins=pins), config["kind"])
            session = config["kind"] == "session"
            if config.get("log"):
                # What its rules refuse, logged; what you release while it runs, opened (mcp_egress.Watch): its watch in
                # the sandbox's namespaces with CAP_NET_ADMIN there, which the server never has.
                libc = ctypes.CDLL(None, use_errno=True)
                watch = egress.Watch.started(config, [sys.executable, "-I", str(Path(__file__).resolve().with_name(
                    "vpn_runtime.py")), "egress-watch", *(["--dns-gate"] if session else []),
                    *(["--tls-check"] if tls else [])],
                    popen=lambda command, **options: subprocess.Popen(
                        command, preexec_fn=lambda: egress.enter_namespaces(pid, libc), **options),
                    gate=egress.session_gate(config) if session else None,
                    cut=egress.cut_source(config))  # (sandbox-ai net cut reaches it, as a container's guard)
            if session and (watch is None or not watch.dns):
                raise ValueError("the DNS stub of the server's namespace did not start")
            if tls and (watch is None or not watch.tls):
                # (fail closed: with the check on, no connection passes unchecked - not one without its relay)
                raise ValueError("the TLS name check's relay in the server's namespace did not start")
        os.write(gate_w, b"1")
        try:
            return child.wait()
        finally:
            if watch is not None:
                watch.close()
    except (OSError, ValueError, KeyError, RecursionError) as exc:
        child.kill()
        child.wait()
        return refused(str(exc) or type(exc).__name__)
    finally:
        for fd in (info_r, ready_r, ready_w, gate_w):
            if fd is not None:
                with contextlib.suppress(OSError):
                    os.close(fd)
        if slirp is not None:
            slirp.terminate()
            slirp.wait()


def main(argv):
    if len(argv) == 2 and argv[0] == "--internal-bwrap":
        import json
        definition = json.loads(Path(argv[1]).read_text())
        validated(definition["rootfs"], argv[1])
        return run(definition)
    print("mcp_rootfs.py is used by sandbox-ai mcp (see its docstring)", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
