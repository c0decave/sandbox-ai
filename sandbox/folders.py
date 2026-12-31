#!/usr/bin/env python3
"""sandbox-ai folder: make a folder of this host that a start names and that is not there yet.

  sandbox-ai folder create [--] DIR...     make each DIR (with the folders above it), empty, yours alone (0700)
  sandbox-ai folder own --root DIR [--json] [--] NAME...
                                           make you the owner of each NAME in DIR again, with all it holds
  sandbox-ai folder list --root DIR [--json] [--] [NAME]
                                           what the folder NAME in DIR (default: DIR itself) holds: names, kinds, sizes
  sandbox-ai folder put --root DIR [--replace] [--json] [--] NAME < FILE
                                           keep standard input as the file NAME in DIR (never over one that is there)
  sandbox-ai folder get --root DIR [--] NAME > FILE
                                           the file NAME in DIR on standard output
  sandbox-ai folder browse [--files] [--hidden] [--json] [--] [PATH]
                                           the folders (and files) of PATH, default your HOME: what a chooser of a
                                           path on this host lists (`sandbox-ai hosts ls HOST PATH` from elsewhere)

What a start offers for a --mount whose folder is not there (fixes.py: "the folder DIR of --mount DIR:/mnt/x:ro is
not there -> make it, empty"), and what the app and the web interface run for it on the start's host. A folder that
is there already is left as it is (its mode too). Checked as a start checks a folder it is given, before anything is
made: an absolute path (or ~/...); no dangling link and no link an agent may have planted in a tree a sandbox can
write on the way (the launcher's check_planted); nothing but folders above it; a folder you can write. What a start
would warn about for that folder (your HOME's settings, sandbox-ai's own folders, the kernel's trees, a folder of
sockets) is said here too and the folder is made all the same: which folders a sandbox gets is yours to decide.

own: what a rootless Podman sandbox wrote as one of your subordinate UIDs cannot be edited, moved or deleted by you;
`podman unshare` changes its owner back (links themselves, never what they point to; nothing of another file system
mounted there). DIR must be a folder a sandbox was given, or one below it; NAME a path below DIR. What the app's file
manager runs for a sandbox folder of another host (Take ownership…).

list, put, get: a file into or out of a sandbox's folder over standard input and output - what the web interface
runs on a session's host for its upload and download (`sandbox-ai hosts run HOST -- folder get ...` from here). The
same DIR and NAME as own; no link is followed (not in NAME's folders either), only regular files are read or written;
put writes beside the name first (0600) and renames it once all of it arrived, refuses a file that is there unless
--replace, and never makes a folder.

Standard library only.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

HERE = Path(__file__).resolve().parent
_launcher = None


def launcher():
    """agent_sandbox.py, loaded once: its checks of a host path a sandbox is given."""
    global _launcher
    if _launcher is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_launcher_for_folders", HERE / "agent_sandbox.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _launcher = loaded
    return _launcher


def create(value, warn=None, out=None):
    """Make the folder VALUE (with the folders above it, each 0700) and return it, resolved; one that is there is
    left as it is. ValueError says in words what is in the way. WARN(text): the risks a start would say of it as a
    --mount (default: the launcher's warner); OUT(line): that it was made."""
    l = launcher()
    given = os.path.expanduser(str(value))
    shown = l.printable(str(value))
    if not os.path.isabs(given):
        raise ValueError(f"{shown}: give an absolute folder of this host (or ~/...)")
    if any(c in given for c in (",", "\n", "\r", "\0")):
        raise ValueError(f"{shown}: a folder a start mounts has no comma or control character in its path")
    source = Path(os.path.normpath(given))
    if any(path.is_symlink() and not path.exists() for path in (source, *source.parents)):
        raise ValueError(f"{shown}: its path holds a symbolic link that leads nowhere; remove the link, or give the "
                         "folder it should be")
    l.check_planted(source, "folder create", l.exposed_before())
    folder = source.resolve(strict=False)
    if folder.exists():
        if not folder.is_dir():
            raise ValueError(f"{l.printable(str(folder))} is a file, not a folder")
        return folder
    parent = folder.parent
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    if not parent.is_dir():
        raise ValueError(f"{l.printable(str(folder))} cannot be made: {l.printable(str(parent))} is a file, not a "
                         "folder")
    if not os.access(parent, os.W_OK | os.X_OK):
        raise ValueError(f"{l.printable(str(folder))} cannot be made: {l.printable(str(parent))} is not writable for "
                         "you")
    try:
        folder.mkdir(mode=0o700, parents=True)
        for made in (folder, *folder.parents):  # (0700 whatever the umask: yours alone, each one made here)
            if made == parent:
                break
            os.chmod(made, 0o700)
    except OSError as exc:
        raise ValueError(f"{l.printable(str(folder))} cannot be made: {exc.strerror or exc}") from None
    (out or print)(f"sandbox-ai folder: created {l.printable(str(folder))} (empty, yours alone)")
    l.check_given_path(folder, "--mount", True, warn=warn)  # (said, never refused: you decide what a sandbox gets)
    return folder


# -- what a rootless Podman sandbox wrote as a subordinate ID: yours again --

SUBUID = "/etc/subuid"
OWN_TIMEOUT = 600  # seconds one NAME may take
# Run by `podman unshare` inside rootless Podman's user namespace (UID 0 there is the user, 1.. the subordinate IDs).
# Walks with directory descriptors and O_NOFOLLOW, stays below the root, checks the entry is the one checked before,
# changes links themselves. Prints a JSON summary. The same text as the app's files.OWNERSHIP_HELPER (a test compares).
OWNERSHIP_HELPER = r'''
import json, os, stat, sys
root, relative = sys.argv[1], sys.argv[2]
dev, ino, uid, gid = (int(value) for value in sys.argv[3:7])
D = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
LIMIT, DEPTH = 200000, 64
done = {"changed": 0, "skipped": [], "error": None}
count = [0]

def inside(fd):
    try:
        where = os.readlink("/proc/self/fd/%d" % fd)
    except OSError:
        return
    if where != root and not where.startswith(root.rstrip("/") + "/"):
        raise ValueError("no longer below the folder")

def mount(fd):
    try:
        with open("/proc/self/fdinfo/%d" % fd) as lines:
            for line in lines:
                if line.startswith("mnt_id:"):
                    return ("mount", int(line.split()[1]))
    except (OSError, ValueError, IndexError):
        pass
    return ("device", os.fstat(fd).st_dev)

def own(dir_fd, name, shown, depth):
    info = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
    count[0] += 1
    if count[0] > LIMIT:
        raise ValueError("more than %d files and folders" % LIMIT)
    if depth and not stat.S_ISLNK(info.st_mode):  # (a file system mounted there: neither its top nor what it holds; a
        # file mounted there alone neither)
        try:
            probe = os.open(name, D if stat.S_ISDIR(info.st_mode) else os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC,
                            dir_fd=dir_fd)
        except OSError:
            if stat.S_ISDIR(info.st_mode):
                raise
            probe = None
        try:
            other = probe is not None and mount(probe) != mount(dir_fd)
        finally:
            if probe is not None:
                os.close(probe)
        if other:
            done["skipped"].append([shown, "another file system is mounted there (a mount point): not walked"])
            return
    if (info.st_uid, info.st_gid) != (uid, gid):
        try:
            os.chown(name, uid, gid, dir_fd=dir_fd, follow_symlinks=False)
            done["changed"] += 1
        except OSError as exc:
            if len(done["skipped"]) < 50:
                done["skipped"].append([shown, exc.strerror or str(exc)])
    if stat.S_ISDIR(info.st_mode):
        if depth >= DEPTH:
            done["skipped"].append([shown, "nested too deep"])
            return
        fd = os.open(name, D, dir_fd=dir_fd)
        try:
            inside(fd)
            for child in sorted(os.listdir(fd)):
                own(fd, child, shown + "/" + child, depth + 1)
        finally:
            os.close(fd)

try:
    names = [part for part in relative.split("/") if part not in ("", ".")]
    if not names or ".." in names or relative.startswith("/"):
        raise ValueError("not a path below the folder")
    fd = os.open(root, D)
    try:
        for part in names[:-1]:
            child = os.open(part, D, dir_fd=fd)
            os.close(fd)
            fd = child
        inside(fd)
        top = os.stat(names[-1], dir_fd=fd, follow_symlinks=False)
        if (top.st_dev, top.st_ino) != (dev, ino) or stat.S_ISLNK(top.st_mode):
            raise ValueError("replaced since it was checked")
        own(fd, names[-1], names[-1], 0)
    finally:
        os.close(fd)
except (OSError, ValueError) as exc:
    done["error"] = str(exc)
print(json.dumps(done))
'''


def subordinate_ranges(path=None, uid=None):
    """[(first, count)] of the subordinate IDs /etc/subuid delegates to the user (by name or by UID)."""
    import pwd
    uid = os.getuid() if uid is None else uid
    names = {str(uid)}
    try:
        names.add(pwd.getpwuid(uid).pw_name)
    except KeyError:
        pass
    ranges = []
    try:
        with open(path or SUBUID, encoding="utf-8", errors="replace") as lines:
            for line in lines:
                fields = line.strip().split(":")
                if len(fields) == 3 and fields[0] in names and fields[1].isdigit() and fields[2].isdigit() \
                        and int(fields[1]) > 0 and int(fields[2]) > 0:
                    ranges.append((int(fields[1]), int(fields[2])))
    except OSError:
        pass
    return ranges


def sandbox_root(value):
    """The folder VALUE, resolved, when it is a folder a sandbox was given or one below it (the launcher's registry
    of such trees); ValueError otherwise."""
    l = launcher()
    given = os.path.expanduser(str(value))
    shown = l.printable(str(value))
    if not os.path.isabs(given):
        raise ValueError(f"{shown}: give an absolute folder of this host (or ~/...)")
    root = Path(given).resolve(strict=False)
    if not root.is_dir():
        raise ValueError(f"{shown} is not a folder")
    for tree in l.exposed_before():
        try:
            tree = Path(tree).resolve(strict=False)
        except OSError:
            continue
        if root == tree or tree in root.parents:
            return root
    raise ValueError(f"{shown} is no folder a sandbox was given, and below none: taking ownership works only below "
                     "a sandbox's folder")


def own(root, name, podman=None, run=subprocess.run):
    """Make the user own NAME (a path below the sandbox folder ROOT, sandbox_root's) and all it holds. Returns
    (entries changed, [(path, why not)]); ValueError says in words what is in the way."""
    l = launcher()
    shown = l.printable(str(name))
    names = [part for part in str(name).split("/") if part not in ("", ".")]
    if not names or ".." in names or str(name).startswith("/") or "\0" in str(name):
        raise ValueError(f"{shown}: name a file or folder below {l.printable(str(root))}")
    relative = "/".join(names)
    try:
        info = os.lstat(root / relative)
    except OSError as exc:
        raise ValueError(f"{shown}: {exc.strerror or exc}") from None
    if stat.S_ISLNK(info.st_mode):
        raise ValueError(f"{shown} is a symbolic link; links are not followed")
    if info.st_uid != os.getuid() and not any(first <= info.st_uid < first + count
                                              for first, count in subordinate_ranges()):
        raise ValueError(f"{shown} belongs to UID {info.st_uid}: neither you nor one of your subordinate IDs "
                         "(/etc/subuid), so no rootless Podman sandbox of yours made it")
    if sys.platform == "darwin" and podman is None:
        return own_here(root, relative, shown)
    podman = podman or shutil.which("podman")
    if not podman:
        raise ValueError("Podman was not found: taking ownership needs rootless Podman (podman unshare)")
    try:
        done = run([podman, "unshare", sys.executable, "-I", "-c", OWNERSHIP_HELPER, str(root), relative,
                    str(info.st_dev), str(info.st_ino), "0", "0"], stdin=subprocess.DEVNULL, capture_output=True,
                   text=True, timeout=OWN_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise ValueError(f"{shown}: podman unshare took longer than {OWN_TIMEOUT} s and was stopped; what it changed "
                         "so far stays changed") from None
    except OSError as exc:
        raise ValueError(f"podman unshare: {exc.strerror or exc}") from None
    try:
        summary = json.loads(done.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError, RecursionError):
        summary = None
    if done.returncode != 0 or not isinstance(summary, dict):
        raise ValueError("podman unshare failed: " + l.printable((done.stderr or done.stdout).strip()[-500:]))
    if summary.get("error"):
        raise ValueError(f"{shown}: {l.printable(str(summary['error']))}")
    skipped = [(str(item[0]), str(item[1])) for item in summary.get("skipped") or []
               if isinstance(item, list) and len(item) == 2]
    return int(summary.get("changed") or 0), skipped


OWN_LIMIT, OWN_DEPTH = 200000, 64  # (the helper's LIMIT and DEPTH)


def own_here(root, relative, shown):
    """own() on macOS (live audit r3, R7): Podman's containers run in podman machine's VM, `podman unshare` does not
    exist with its remote client, and nothing needs it - what a sandbox writes through the machine's share is the
    user's file on the Mac, whatever UID wrote it in the container. So the walk is done here: an entry that is
    someone else's after all (made with sudo) is taken where the system lets the user (chown), else said with its
    owner. Links are never followed; (entries changed, [(path, why not)])."""
    uid, gid, changed, skipped, count = os.getuid(), os.getgid(), 0, [], 0
    pending = [(root / relative, relative, 0)]
    while pending:
        path, name, depth = pending.pop()
        try:
            info = os.lstat(path)
        except OSError as exc:
            skipped.append((name, exc.strerror or str(exc)))
            continue
        count += 1
        if count > OWN_LIMIT:
            raise ValueError(f"{shown}: more than {OWN_LIMIT} files and folders")
        if info.st_uid != uid:
            try:
                os.chown(path, uid, gid, follow_symlinks=False)
                changed += 1
            except OSError as exc:
                if len(skipped) < 50:
                    skipped.append((name, f"belongs to UID {info.st_uid}, and macOS does not let you take it "
                                          f"({exc.strerror or exc}): no sandbox of yours made it"))
        if stat.S_ISDIR(info.st_mode):
            if depth >= OWN_DEPTH:
                skipped.append((name, "nested too deep"))
                continue
            if os.path.ismount(path) and depth:
                skipped.append((name, "another file system is mounted there (a mount point): not walked"))
                continue
            try:
                children = sorted(os.listdir(path), reverse=True)
            except OSError as exc:
                skipped.append((name, exc.strerror or str(exc)))
                continue
            pending += [(path / child, f"{name}/{child}", depth + 1) for child in children]
    return changed, skipped


def own_command(a, out=print):
    """`folder own --root DIR NAME...`: 0 when every NAME was taken; --json: {"changed", "skipped", "problems"}."""
    l = launcher()
    changed, skipped, problems = 0, [], []
    try:
        root = sandbox_root(a.root)
    except ValueError as exc:
        root, problems = None, [str(exc)]
    for name in a.names if root is not None else ():
        try:
            count, left = own(root, name)
            changed, skipped = changed + count, skipped + left
        except ValueError as exc:
            problems.append(str(exc))
    if a.json:
        out(json.dumps({"changed": changed, "skipped": skipped, "problems": problems}))
        return 1 if problems else 0
    for problem in problems:
        print(f"sandbox-ai folder: {problem}", file=sys.stderr)
    if root is not None:
        out(f"{changed} file(s) and folder(s) are yours again in {l.printable(str(root))}")
        for path, why in skipped[:50]:
            out(f"  not changed: {l.printable(path)} ({l.printable(why)})")
    return 1 if problems else 0


LIST_LIMIT = 2000   # the most entries `folder list` names
COPY_CHUNK = 1 << 20


def below(root, name, what="a file"):
    """(the folder of NAME below ROOT as an open descriptor, NAME's last part, NAME shown): each part of NAME's way
    opened from the one above it and never through a link (O_NOFOLLOW), so nothing leads out of ROOT. NAME "" or
    ".": ROOT itself, with the last part None. ValueError in words."""
    l = launcher()
    shown = l.printable(str(name))
    parts = [part for part in str(name).split("/") if part not in ("", ".")]
    if ".." in parts or str(name).startswith("/") or "\0" in str(name):
        raise ValueError(f"{shown}: name {what} below {l.printable(str(root))}")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        folder = os.open(root, flags)
    except OSError as exc:
        raise ValueError(f"{l.printable(str(root))}: {exc.strerror or exc}") from None
    for part in parts[:-1]:
        try:
            deeper = os.open(part, flags, dir_fd=folder)
        except OSError as exc:
            os.close(folder)
            raise ValueError(f"{shown}: {l.printable(part)} is no folder there ({exc.strerror or exc}; links are not "
                             "followed)") from None
        os.close(folder)
        folder = deeper
    return folder, (parts[-1] if parts else None), shown


def listed(root, name=""):
    """{"path": NAME, "entries": [{"name", "kind": dir|file|link|other, "size"}], "more": cut at LIST_LIMIT} of the
    folder NAME below ROOT (sandbox_root's), folders first, by name."""
    folder, last, shown = below(root, name, "a folder")
    try:
        if last is not None:
            try:
                deeper = os.open(last, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=folder)
            except OSError as exc:
                raise ValueError(f"{shown} is no folder there ({exc.strerror or exc})") from None
            os.close(folder)
            folder = deeper
        entries = []
        with os.scandir(folder) as found:
            for entry in found:
                try:
                    info = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                kind = "link" if stat.S_ISLNK(info.st_mode) else "dir" if stat.S_ISDIR(info.st_mode) else \
                    "file" if stat.S_ISREG(info.st_mode) else "other"
                entries.append({"name": entry.name, "kind": kind, "size": info.st_size if kind == "file" else None})
    finally:
        os.close(folder)
    entries.sort(key=lambda entry: (entry["kind"] != "dir", entry["name"]))
    path = "/".join(part for part in str(name).split("/") if part not in ("", "."))
    return {"path": path, "entries": entries[:LIST_LIMIT], "more": len(entries) > LIST_LIMIT}


BROWSE_LIMIT = 1000   # the most entries `folder browse` names (the rest: "more", type the path)
BROWSE_SCAN = 20000   # the most entries of one folder it reads (a folder of millions is never read whole)


def browse(value="", files=False, hidden=False):
    """The folder VALUE of this machine ("": this user's HOME; ~/... is in it) for a chooser of a path here - the
    web's, a host's for the app: {"path" (the folder listed), "home", "parent" (None at /), "entries": [{"name",
    "kind": dir|file|link|other, "size" (files), "target" and "to_dir" (links: named, never followed)}], "more" (cut
    at BROWSE_LIMIT), "hidden" (names with a leading dot left out), "problem" (why it cannot be read: the folder is
    still the one listed), "missing" (the path asked for, not there yet: listed at the nearest folder that is),
    "selected" (a file asked for: its folder listed, its name here)}. Folders and links only unless FILES; hidden
    names only with HIDDEN. Names only: nothing is opened but the folder, nothing made or changed. ValueError for a
    path that is no absolute one."""
    l = launcher()
    home = os.path.expanduser("~")
    given = str(value or "").strip() or home
    if given == "~" or given.startswith("~/"):
        given = home + given[1:]
    if not given.startswith("/") or any(c in given for c in ("\0", "\n", "\r")):
        raise ValueError(f"{l.printable(str(value))}: give an absolute path of this host (or ~/...)")
    path = "/" + os.path.normpath(given).lstrip("/")
    result = {"path": path, "home": home, "parent": None, "entries": [], "more": False, "hidden": 0,
              "problem": None}
    if os.path.lexists(path) and not os.path.isdir(path):
        result["selected"] = os.path.basename(path)
        path = os.path.dirname(path) or "/"
    asked = path
    while path != "/" and not os.path.isdir(path):
        path = os.path.dirname(path) or "/"
    if path != asked:
        result["missing"] = asked
    result["path"], result["parent"] = path, None if path == "/" else os.path.dirname(path)
    entries, seen = [], 0
    try:
        with os.scandir(path) as found:
            for entry in found:
                seen += 1
                if seen > BROWSE_SCAN:
                    result["more"] = True
                    break
                try:
                    info = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                kind = "link" if stat.S_ISLNK(info.st_mode) else "dir" if stat.S_ISDIR(info.st_mode) else \
                    "file" if stat.S_ISREG(info.st_mode) else "other"
                if not files and kind not in ("dir", "link"):
                    continue
                if entry.name.startswith(".") and not hidden:
                    result["hidden"] += 1
                    continue
                item = {"name": entry.name, "kind": kind, "size": info.st_size if kind == "file" else None}
                if kind == "link":
                    try:
                        item["target"] = os.readlink(entry.path)
                    except OSError:
                        item["target"] = None
                    item["to_dir"] = os.path.isdir(entry.path)
                    if not files and not item["to_dir"]:
                        # (choosing a folder: a link to a file is no choice - but one that leads nowhere is named)
                        if os.path.exists(entry.path):
                            continue
                entries.append(item)
    except OSError as exc:
        result["problem"] = l.printable(exc.strerror or str(exc))
        entries = []
    entries.sort(key=lambda item: (item["kind"] != "dir", item["name"].casefold(), item["name"]))
    result["entries"] = entries[:BROWSE_LIMIT]
    result["more"] = result["more"] or len(entries) > BROWSE_LIMIT
    return result


def browse_command(a, out=print):
    """`folder browse [PATH]`: 0 with the listing (its problem in it); 1 for a path that is no absolute one."""
    l = launcher()
    try:
        found = browse(a.path, files=a.files, hidden=a.hidden)
    except ValueError as exc:
        print(f"sandbox-ai folder: {exc}", file=sys.stderr)
        return 1
    if a.json:
        out(json.dumps(found))
        return 0
    t = textout()
    t.section(t.home_short(l.printable(found["path"])), out)
    if found["problem"]:
        out(t.style(f"  cannot be read: {found['problem']}", "bad"))
    if found["entries"] or not found["problem"]:
        t.grid(["KIND", "SIZE", "NAME"],
               [[entry["kind"], "" if entry.get("size") is None else size_words(entry["size"]),
                 l.printable(entry["name"]) + ("/" if entry["kind"] == "dir" else "") +
                 (f" -> {l.printable(entry.get('target') or '?')}" if entry["kind"] == "link" else "")]
                for entry in found["entries"]], right=(1,), out=out, empty="(empty)")
    if found["more"]:
        out(t.style(f"  (more than {BROWSE_LIMIT} entries: type the path)", "muted"))
    if found["hidden"]:
        out(t.style(f"  ({found['hidden']} hidden: --hidden)", "muted"))
    return 0


def size_words(size):
    """SIZE in bytes for a reader: 5 B, 12.0 KiB, 3.4 MiB, 1.2 GiB."""
    size = float(size)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if size < 1024 or unit == "TiB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TiB"


def textout():
    """textout.py beside this file (aligned tables, colour only for a terminal): the one copy of this process."""
    loaded = sys.modules.get("sandbox_ai_textout")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_textout", HERE / "textout.py")
        made = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(made)
        loaded = sys.modules.setdefault("sandbox_ai_textout", made)
    return loaded


def put(root, name, source, replace=False):
    """Keep what SOURCE (a binary stream) gives as the file NAME below ROOT: written beside it first (0600), renamed
    once all of it arrived. Returns the bytes kept. ValueError: a file there already (without REPLACE), a name that
    is a folder or a link, no room."""
    l = launcher()
    folder, last, shown = below(root, name)
    temporary = None
    try:
        if last is None:
            raise ValueError(f"{shown}: name the file")
        try:
            there = os.stat(last, dir_fd=folder, follow_symlinks=False)
        except FileNotFoundError:
            there = None
        if there is not None and not stat.S_ISREG(there.st_mode):
            raise ValueError(f"{shown} is there and is no regular file: nothing was written")
        if there is not None and not replace:
            raise ValueError(f"{shown} is there already: nothing was written (--replace writes over it)")
        temporary = f".{last[:200]}.sandbox-ai-part-{os.getpid()}-{os.urandom(4).hex()}"
        target = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600,
                         dir_fd=folder)
        count = 0
        try:
            with os.fdopen(target, "wb") as stream:
                while True:
                    chunk = source.read(COPY_CHUNK)
                    if not chunk:
                        break
                    stream.write(chunk)
                    count += len(chunk)
            os.rename(temporary, last, src_dir_fd=folder, dst_dir_fd=folder)
        except OSError as exc:
            raise ValueError(f"{shown}: {exc.strerror or exc}: nothing was kept") from None
        temporary = None
        return count
    except OSError as exc:
        raise ValueError(f"{shown}: {exc.strerror or exc}") from None
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary, dir_fd=folder)
            except OSError:
                pass
        os.close(folder)


def get(root, name, target):
    """Write the regular file NAME below ROOT to TARGET (a binary stream); the bytes written."""
    folder, last, shown = below(root, name)
    try:
        if last is None:
            raise ValueError(f"{shown}: name the file")
        try:
            source = os.open(last, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=folder)
        except OSError as exc:
            raise ValueError(f"{shown}: {exc.strerror or exc} (links are not followed)") from None
    finally:
        os.close(folder)
    if not stat.S_ISREG(os.fstat(source).st_mode):
        os.close(source)
        raise ValueError(f"{shown} is no regular file")
    with os.fdopen(source, "rb") as stream:
        count = 0
        while True:
            chunk = stream.read(COPY_CHUNK)
            if not chunk:
                break
            target.write(chunk)
            count += len(chunk)
    target.flush()
    return count


def file_command(a, out=print):
    """`folder list|put|get --root DIR NAME`: 0 when done; what is in the way on standard error (never into get's
    output), 1."""
    l = launcher()
    try:
        root = sandbox_root(a.root)
        if a.command == "list":
            found = listed(root, a.name or "")
            if a.json:
                out(json.dumps(found))
            else:
                t = textout()
                t.grid(["KIND", "SIZE", "NAME"],
                       [[entry["kind"], "" if entry["size"] is None else size_words(entry["size"]),
                         l.printable(entry["name"])] for entry in found["entries"]],
                       right=(1,), out=out, indent=0, empty="(empty)")
                if found["more"]:
                    out(t.style(f"(more than {LIST_LIMIT} entries: the rest is not listed)", "muted"))
        elif a.command == "put":
            if sys.stdin.isatty():
                raise ValueError("put reads the file from standard input: sandbox-ai folder put --root DIR NAME < FILE")
            count = put(root, a.name, sys.stdin.buffer, a.replace)
            out(json.dumps({"name": a.name, "bytes": count}) if a.json else
                f"{l.printable(a.name)}: {count} bytes kept in {l.printable(str(root))}")
        else:
            if sys.stdout.isatty():
                raise ValueError("get writes the file to standard output: sandbox-ai folder get --root DIR NAME > FILE")
            get(root, a.name, sys.stdout.buffer)
    except (ValueError, OSError) as exc:
        print(f"sandbox-ai folder: {exc}", file=sys.stderr)
        return 1
    return 0


def help_style(prog):
    """The layout of this command's help, the one of every command with subcommands (helpstyle.py)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


def main(argv, out=print):
    parser = argparse.ArgumentParser(prog="sandbox-ai folder", description="Make a folder of this host that a start "
                                     "names and that is not there yet; take back what a sandbox wrote in one.", formatter_class=help_style,
                                     epilog="\n\n".join(__doc__.split("\n\n")[1:3]))
    commands = parser.add_subparsers(dest="command", required=True)
    creator = commands.add_parser("create", help="make each folder, empty and yours alone (one that is there stays)",
                                  description="Make each DIR (with the folders above it), empty, yours alone (0700). "
                                              "One that is there is left as it is.")
    creator.add_argument("folders", nargs="+", metavar="DIR", help="an absolute folder of this host (or ~/...)")
    owner = commands.add_parser("own", help="make you the owner again of what a sandbox wrote there as another user",
                                description="Make you the owner of each NAME in DIR and of all it holds, also of "
                                            "what a rootless Podman sandbox wrote as one of your subordinate UIDs "
                                            "(podman unshare chown). Links are changed themselves, never followed.")
    owner.add_argument("--root", required=True, metavar="DIR", help="a folder a sandbox was given, or one below it")
    owner.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    owner.add_argument("names", nargs="+", metavar="NAME", help="a file or folder below DIR")
    lister = commands.add_parser("list", help="what a folder below a sandbox's folder holds",
                                 description="The names, kinds and sizes in the folder NAME below DIR (default: DIR "
                                             "itself). Links are named, never followed.")
    lister.add_argument("--root", required=True, metavar="DIR", help="a folder a sandbox was given, or one below it")
    lister.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    lister.add_argument("name", nargs="?", default="", metavar="NAME", help="a folder below DIR")
    putter = commands.add_parser("put", help="keep standard input as a file below a sandbox's folder",
                                 description="Keep standard input as the file NAME below DIR: written beside it first, "
                                             "renamed once all of it arrived. No link is followed, no folder made.")
    putter.add_argument("--root", required=True, metavar="DIR", help="a folder a sandbox was given, or one below it")
    putter.add_argument("--replace", action="store_true", help="write over a file of that name (default: refused)")
    putter.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    putter.add_argument("name", metavar="NAME", help="the file below DIR")
    getter = commands.add_parser("get", help="a file below a sandbox's folder on standard output",
                                 description="Write the regular file NAME below DIR to standard output. No link is "
                                             "followed.")
    getter.add_argument("--root", required=True, metavar="DIR", help="a folder a sandbox was given, or one below it")
    getter.add_argument("name", metavar="NAME", help="the file below DIR")
    browser = commands.add_parser("browse", help="the folders (and files) of a folder of this host, for a chooser",
                                  description="The folders and links - and files, with --files - of PATH (default: "
                                              "your HOME). Hidden names only with --hidden; links are named with "
                                              "their target, never followed; a path not there yet is listed at the "
                                              "nearest folder that is.")
    browser.add_argument("--files", action="store_true", help="list files too")
    browser.add_argument("--hidden", action="store_true", help="list names with a leading dot too")
    browser.add_argument("--json", action="store_true", help="print the result as JSON (for programs)")
    browser.add_argument("path", nargs="?", default="", metavar="PATH", help="an absolute folder (or ~/...)")
    a = parser.parse_args(argv)
    if a.command == "browse":
        return browse_command(a, out)
    if a.command == "own":
        return own_command(a, out)
    if a.command in ("list", "put", "get"):
        return file_command(a, out)
    status = 0
    for value in a.folders:
        try:
            create(value, out=out)
        except ValueError as exc:
            print(f"sandbox-ai folder: {exc}", file=sys.stderr)
            status = 1
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
