#!/usr/bin/env python3
"""The links of a session's HOME and workspace in an export and an import (session_inspect.py, session_state.py).

A tar link member is never written and never read (an import refuses the whole archive for one): the links an export
carries are a file of the archive, links.json - {"links": [{"in": "home" | "workspace", "path": where the link is
(relative, '/'-separated), "to": what it names}]} -, listed in the manifest with its size and SHA-256 as every file.
An import that knows nothing of it (0.2.86 and older) ignores it.

What is carried: a link that stays inside its tree - a relative one in its plain form (first its ".."s, never more
than the folders it lies below, then names), or an absolute one that names a path below the tree's own folder (made
relative). Anything else - a link to another folder of the machine, one through "name/..", which only the file system
can resolve - is left out and named with where it points; nothing is ever followed.

What an import makes of links.json is decided here again, whatever wrote it: the same rule for the target, the link's
own path below the tree, each folder on the way opened without following a link (so a link is made only in a real
folder of the tree, in the folder that was named), never over something that is there. With every link of a tree in
its plain form and inside, no chain of them leads out. They are made last, after every file is placed and checked.

Standard library only."""
import json
import os

FILE = "links.json"
LIMIT = 100_000        # links an export carries, an import makes
TARGET_LIMIT = 4000    # bytes of what a link names
FILE_LIMIT = 64 << 20  # bytes of links.json an import reads
TREES = ("home", "workspace")


def plain(target, depth):
    """TARGET as a link DEPTH folders below its tree's top may name it: its parts joined, or None - an absolute
    path, more ".."s than folders above it, a ".." after a name, a NUL, too long."""
    if not isinstance(target, str) or not target or "\0" in target or target.startswith("/"):
        return None
    try:
        if len(target.encode()) > TARGET_LIMIT:
            return None
    except UnicodeError:
        return None
    parts = [part for part in target.split("/") if part not in ("", ".")]
    ups = 0
    while ups < len(parts) and parts[ups] == "..":
        ups += 1
    if ups > depth or ".." in parts[ups:]:
        return None
    return "/".join(parts) or "."


def carried(target, relative, root=None):
    """What the link at RELATIVE (its path below the tree's top) that names TARGET is carried as; None when it is
    not. ROOT: the tree's own folder on this machine - an absolute TARGET below it is made relative."""
    depth = relative.count("/")
    if isinstance(target, str) and target.startswith("/") and root:
        target = os.path.normpath(target)
        for top in dict.fromkeys((os.path.normpath(root), os.path.realpath(root))):
            if target == top or target.startswith(top.rstrip("/") + "/"):
                below = os.path.dirname(os.path.join(top, relative))
                return plain(os.path.relpath(target, below), depth)
        return None
    return plain(target, depth)


def read(top):
    """The records of TOP/links.json (a staged archive: a regular file this import wrote), [] when it has none or it
    is of another shape."""
    path = os.path.join(top, FILE)
    try:
        if os.path.islink(path) or os.path.getsize(path) > FILE_LIMIT:
            return []
        with open(path, "rb") as stream:
            found = json.loads(stream.read(FILE_LIMIT + 1))
    except (OSError, ValueError, RecursionError):
        return []
    records = found.get("links") if isinstance(found, dict) else None
    return [item for item in records if isinstance(item, dict)][:LIMIT * 2] if isinstance(records, list) else []


def parts_of(path):
    """The parts of a link's own PATH below its tree, or None: relative, no "..", no empty or odd part."""
    if not isinstance(path, str) or not path or path.startswith("/") or "\\" in path or len(path) > 4096 or any(
            not ch.isprintable() for ch in path):
        return None
    parts = path.split("/")
    if any(part in ("", ".", "..") or len(os.fsencode(part)) > 255 for part in parts):
        return None
    return parts


def make(root, records, tree, shown=str):
    """The links of RECORDS that belong to TREE made below the folder ROOT (one this import made or filled):
    {"made": count, "left": [why, at most 50]}. Nothing is followed: each folder on a link's way is opened with
    O_NOFOLLOW from ROOT's own descriptor."""
    made, left = 0, []

    def leave(record, why):
        if len(left) < 50:
            left.append(f"{shown(record.get('path'))[:200]} -> {shown(record.get('to'))[:200]}: {why}")
    wanted = [item for item in records if item.get("in") == tree]
    if tree == TREES[0]:
        for record in records:
            if record.get("in") not in TREES:
                leave(record, "it names no folder of a session")
    if not wanted:
        return {"made": 0, "left": left}
    try:
        top = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError as exc:
        return {"made": 0, "left": [f"{shown(root)}: {exc.strerror or exc}"]}
    try:
        for record in wanted:
            parts = parts_of(record.get("path"))
            if parts is None:
                leave(record, "no path inside its folder")
                continue
            target = plain(record.get("to"), len(parts) - 1)
            if target is None:
                leave(record, "it would lead outside its folder")
                continue
            if made >= LIMIT:
                leave(record, f"more than {LIMIT} links")
                break
            fd = os.dup(top)
            try:
                for part in parts[:-1]:
                    inner = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
                    os.close(fd)
                    fd = inner
                os.symlink(target, parts[-1], dir_fd=fd)
                made += 1
            except FileExistsError:
                leave(record, "something is there already")
            except OSError as exc:
                leave(record, exc.strerror or str(exc))
            finally:
                os.close(fd)
    finally:
        os.close(top)
    return {"made": made, "left": left}


def merged(*results):
    return {"made": sum(item["made"] for item in results), "left": [why for item in results for why in item["left"]][:50]}
