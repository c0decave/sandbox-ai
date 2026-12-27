#!/usr/bin/env python3
"""The project file of a session's duplicate in another folder (session_state.duplicate; moved out of
session_state.py, which is at the size limit). Standard library only."""
import hashlib
import os
from pathlib import Path


def here_path(path):
    """PATH by the name the launcher gives a workspace: its links resolved (session_state.here_path)."""
    if not isinstance(path, str) or not os.path.isabs(path):
        return path
    try:
        return os.path.realpath(path)
    except (OSError, ValueError):
        return path


PROJECT_FILE = ".sandbox-ai.json"


def project_bytes(l, path):
    """(bytes, None) of the project file PATH, read once as a start reads it (a regular file, no link, no larger than
    a start takes: read_config_bytes); (None, None) when there is none, (None, why) for anything else by that name
    (a link, a folder, a pipe: an agent works in that folder, and a look and then a read were two questions)."""
    try:
        return l.read_config_bytes(path), None
    except FileNotFoundError:
        return None, None
    except (OSError, ValueError) as exc:
        return None, str(exc)


def own_project_file(s, workspace, folder, result, printable=str):
    """A duplicate in another FOLDER than the original's WORKSPACE gets a project file of its own (user 2026-12-14: the
    same .sandbox-ai.json only for the same folder): the original's, copied there (the copy of the folder brought it
    already) and trusted where the original's is trusted with exactly these bytes - its own from now on, a change of
    the one never the other's. An untrusted one is copied with the folder's files but never trusted; a project file
    the folder has of its own is never overwritten, and neither is one it is trusted with (a start refuses a trusted
    file that is missing or changed: the agent there took its limits away) - said in RESULT's notes. Never an error:
    the session is made already (review 2026-12-14 c: a folder, a pipe, a file made in between by that name, a
    folder that is not written ended the duplicate in one, or held it)."""
    if not isinstance(workspace, str) or not isinstance(folder, str) or here_path(folder) == here_path(workspace):
        return
    l = s.launcher()
    source, target = Path(workspace) / PROJECT_FILE, Path(folder) / PROJECT_FILE
    data, _ = project_bytes(l, source)
    if data is None:
        return
    digest = hashlib.sha256(data).hexdigest()
    known = l.trusted_configs(note=lambda line: None)
    trusted = known.get(str(l.config_key(source))) == digest
    notes = result.setdefault("notes", [])
    own = f"{printable(folder)} has a project file of its own: it is kept as it is (the new session starts with the " \
        "original's settings all the same)"
    there, other = project_bytes(l, target)
    if other or there not in (None, data):
        notes.append(own)
        return
    if not trusted:  # (nobody trusted it: never written into a folder of the human's choice)
        return
    if known.get(str(l.config_key(target)), digest) != digest:
        notes.append(f"{printable(folder)} has a trusted project file of its own (not the one that is there now): the "
                     "original's is not put in its place")
        return
    try:
        if there is None:
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
        l.trust_config(target, digest)
    except FileExistsError:  # (made there between the look and the making: the folder's own)
        notes.append(own)
    except OSError as exc:
        notes.append(f"{printable(str(target))}: the original's project file is not the new session's own "
                     f"({printable(exc.strerror or exc)}): put one there and trust it (sandbox-ai wizard trust FILE)")
    else:
        notes.append(f"{printable(str(target))}: the original's project file, its own from now on (trusted as the "
                     "original's)")
