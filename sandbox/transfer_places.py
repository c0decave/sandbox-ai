#!/usr/bin/env python3
"""The folders an import filled with a session's workspace, noted so that the same copy or move run again goes into
the place its first run made (session_state.py, transfer_folders.py).

An import never writes into a folder that has files: so a copy that was run again - after it was done, or after it
died half way through a large workspace - found the folder of its own first run "has files already" and made a
further copy beside it (NAME-2, NAME-3 ...), or was refused with the same --map it was given (review 2026-12-25, X9).

The note (transfer-places.json in sandbox-ai's state folder, written under a lock) says for a folder - by its
resolved path - who filled it:

  "origin"   the session it came from: an id its machine made for it (origin_of: never its name - two machines both
             have a session "work")
  "ids"      the folder itself, as [device, inode]: a folder of that path that is another one by now (the human put
             something else there) is not the import's
  "session"  the session here it was made for (its id); None while the import runs - one that died there left a
             folder nobody names, and the next run of the same copy goes on in it
  "aside"    where the files that were there before lie while they are replaced (put back when the import fails,
             removed when it is kept; one a dead import left is put back or removed by the next)

reusable() is the one rule: the same origin, the same folder, and either no session was made (half done) or the
session it was made for is the one this run replaces (--replace) or is gone and --replace was said. Anything else is a
folder with files as before: never written into. Standard library only."""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import time

FILE = "transfer-places.json"
KEPT = 2000   # notes kept, the oldest dropped first
ASIDE = ".sandbox-ai-replaced-"


def origin_of(key, data):
    """The id of the session KEY (its record DATA) that says "this session" to another machine: made of what only it
    has (its volume id - new for every session -, the time it was made), never readable back."""
    data = data if isinstance(data, dict) else {}
    words = [str(key), str(data.get("volume_id") or ""), str(data.get("created") or "")]
    return hashlib.sha256("\0".join(["sandbox-ai transfer origin", *words]).encode()).hexdigest()[:32]


def an_origin(value):
    return isinstance(value, str) and 8 <= len(value) <= 64 and all(ch in "0123456789abcdefghijklmnopqrstuvwxyz-"
                                                                    for ch in value)


def real(folder):
    try:
        return os.path.realpath(folder)
    except (OSError, ValueError):
        return str(folder)


def identity(folder):
    """[device, inode] of the folder FOLDER; None when it is none (missing, a file, a link)."""
    try:
        info = os.lstat(folder)
    except (OSError, ValueError):
        return None
    import stat
    return [info.st_dev, info.st_ino] if stat.S_ISDIR(info.st_mode) else None


@contextlib.contextmanager
def locked(root):
    Path(root).mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(Path(root) / (FILE + ".lock"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def read(root):
    try:
        with open(Path(root) / FILE, encoding="utf-8") as stream:
            found = json.load(stream)
    except (OSError, ValueError, RecursionError):
        return {}
    return {path: record for path, record in found.items()
            if isinstance(path, str) and isinstance(record, dict)} if isinstance(found, dict) else {}


def write(root, notes):
    if len(notes) > KEPT:
        oldest = sorted(notes, key=lambda path: notes[path].get("at") or 0)
        notes = {path: notes[path] for path in oldest[-KEPT:]}
    temporary = Path(root) / f"{FILE}.{secrets.token_hex(4)}.new"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(notes, stream, indent=1)
    os.replace(temporary, Path(root) / FILE)


def record_of(root, folder):
    return read(root).get(real(folder))


def note(root, folder, origin, session=None, ids=None, aside=None):
    """FOLDER noted as filled for the session ORIGIN (IDS: the folders it is or becomes - the one that is there and
    the staged one that is renamed onto it; default: as it is now). The note."""
    path = real(folder)
    found = [value for value in (ids if ids is not None else [identity(path)]) if value]
    record = {"origin": origin, "ids": found, "session": session, "at": time.time(), **({"aside": aside} if aside
                                                                                         else {})}
    with locked(root):
        notes = read(root)
        notes[path] = record
        write(root, notes)
    return record


def put_back(root, folder, record):
    """The note of FOLDER as it was (RECORD; None: none)."""
    with locked(root):
        notes = read(root)
        if record is None:
            notes.pop(real(folder), None)
        else:
            notes[real(folder)] = record
        write(root, notes)


def ours(root, folder, origin):
    """The note of FOLDER when it is the folder an import filled for the session ORIGIN, else None."""
    record = record_of(root, folder)
    if not record or not an_origin(origin) or record.get("origin") != origin:
        return None
    here = identity(real(folder))
    return record if here is not None and here in (record.get("ids") or []) else None


def reusable(record, replace, lives, replaced=None):
    """Whether the folder of the note RECORD (ours) is filled again by this run: nobody was given it (an import that
    died), or the session it was made for is the one this run replaces (REPLACED: its id; REPLACE) or is gone
    (LIVES(id) says no) and REPLACE was said."""
    if not record:
        return False
    session = record.get("session")
    if session is None:
        return True
    if not replace:
        return False
    return session == replaced or not lives(session)


def aside_of(folder):
    return f"{real(folder).rstrip('/')}{ASIDE}{secrets.token_hex(4)}"


def settle_aside(folder, record):
    """What a dead import left of a replacement (the note's "aside"): put back where FOLDER is gone, else removed -
    only a folder beside FOLDER that carries the name an import gives it."""
    aside = (record or {}).get("aside")
    path = real(folder)
    if not isinstance(aside, str) or not aside.startswith(path.rstrip("/") + ASIDE) or os.path.islink(aside) \
            or not os.path.isdir(aside):
        return
    if not os.path.lexists(path):
        with contextlib.suppress(OSError):
            os.rename(aside, path)
        return
    shutil.rmtree(aside, ignore_errors=True)
