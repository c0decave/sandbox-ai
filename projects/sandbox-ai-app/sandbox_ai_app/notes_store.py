"""What notes.py keeps and writes, without a widget (its file system and SSH steps run in the window's threads):
a session's notes on this machine (~/.config/sandbox-ai/app/notes/HOST/SESSION/NAME.md, folders 0700, files 0600,
written through a temporary file renamed over the note, never through a link) and a note written as notes/NAME.md
into the session's workspace (files.Root, remote.RemoteRoot: never through a link the agent put there)."""
from __future__ import annotations

import os
from pathlib import Path
import re

from . import applog, backend, terminal_text as T
from .files import printable
from .i18n import tr

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}")  # a note's name: its file NAME.md
LIMIT = 1 << 20  # characters of one note (a larger file is not read: it is no note of this window's)
LOCAL = "local"


def folder_name(value):
    """VALUE (a host's or a session's name) as one folder name: what is not a letter, digit, '_', '.' or '-' is '_';
    never '.' or '..' or empty."""
    name = re.sub(r"[^A-Za-z0-9_.-]", "_", str(value or ""))[:80]
    return name if name.strip(".") else "_" + name


def notes_folder(host, session):
    """The folder of notes kept by a session's name (before 0.2.87; session_folder takes it over)."""
    return host_folder(host) / folder_name(session)


def host_folder(host):
    return backend.settings_file().parent / "notes" / folder_name(host or LOCAL)


BY_ID = "_id"     # notes/HOST/_id/ID: a session's notes by its id (a session's name begins with a letter or digit)
ENDED = "_ended"  # notes/HOST/_ended/ID-STAMP: the notes of an earlier session of that id, kept apart
STAMP = ".session"  # in a session's folder: when the session it belongs to was made


def session_folder(host, ident, name="", created=""):
    """The folder of the notes of the session IDENT on HOST (made, 0700): kept by its id, which a rename keeps, not by
    the name shown (class review round 2, R2A-4: renamed, its notes were gone; a new session of an old name got
    another's). NAME: the name shown - the folder kept by that name before is taken over. CREATED: when the session
    was made - a session id is its first name, so an earlier session of that id (ended and removed, deleted) had the
    same one: its notes are kept apart (ENDED), never shown to this one."""
    root = host_folder(host)
    folder = root / BY_ID / folder_name(ident or name)
    try:
        folder.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        stamped = _stamp(folder)
        if stamped and created and stamped != str(created):
            set_aside(host, ident or name)
        for legacy in dict.fromkeys(root / folder_name(word) for word in (name, ident) if word):
            if legacy.is_dir() and not legacy.is_symlink() and note_names(legacy):
                if not folder.exists():
                    os.replace(legacy, folder)
                else:
                    _merge(legacy, folder)
        folder.mkdir(exist_ok=True, mode=0o700)
        if created and not _stamp(folder):
            write_private(folder / STAMP, str(created)[:64])
    except OSError as exc:
        applog.log("WARNING", "notes", f"the notes of session {printable(ident)} on {printable(host)}: {exc}")
    return folder


def set_aside(host, ident):
    """The notes of the session IDENT on HOST moved apart (ENDED: kept, never shown to a session); nothing when none."""
    root = host_folder(host)
    folder = root / BY_ID / folder_name(ident)
    if not folder.is_dir() or folder.is_symlink():
        return
    stamp = re.sub(r"[^0-9A-Za-z]", "", _stamp(folder) or "")[:20] or "unknown"
    aside = root / ENDED / folder_name(f"{ident}-{stamp}")
    aside.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    number = 1
    while aside.exists():
        number += 1
        aside = aside.with_name(folder_name(f"{ident}-{stamp}-{number}"))
    os.replace(folder, aside)


def carry_notes(host, ident, to_host, to_ident, move=False):
    """After a copy (MOVE: a move) of the session IDENT of HOST to TO_HOST as TO_IDENT: its notes go along - all on this
    machine, notes/TO_HOST/_id/TO_IDENT (an earlier session's notes of that id there set aside first); a move leaves
    none behind. The copy's own creation time is taken at its first open (no stamp carried)."""
    source = host_folder(host) / BY_ID / folder_name(ident)
    if not source.is_dir() or source.is_symlink() or not note_names(source):
        return
    target = host_folder(to_host) / BY_ID / folder_name(to_ident)
    if target == source:
        return
    set_aside(to_host, to_ident)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if move:
        os.replace(source, target)
    else:
        target.mkdir(mode=0o700)
        _merge(source, target, keep=True)
    with _suppressed():
        os.unlink(target / STAMP)


def _stamp(folder):
    try:
        path = Path(folder) / STAMP
        return "" if path.is_symlink() else path.read_text(encoding="utf-8", errors="replace")[:64].strip()
    except OSError:
        return ""


def write_private(path, text):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)


def _merge(source, target, keep=False):
    """The notes of SOURCE into TARGET where TARGET has none of that name (casefolded); SOURCE removed unless KEEP."""
    for name in note_names(source):
        if taken_name(target, name) is None:
            write_note(target, name, read_note(source, name))
        if not keep:
            remove_note(source, name)
    if not keep:
        with _suppressed():
            os.unlink(Path(source) / STAMP)
        with _suppressed():
            os.rmdir(source)


def valid_name(name):
    return bool(NAME.fullmatch(str(name or ""))) and not str(name).endswith((" ", "."))


def note_names(folder):
    """The names of the notes in FOLDER, sorted (case folded); none when it is not there."""
    try:
        found = [entry.name[:-3] for entry in os.scandir(folder)
                 if entry.name.endswith(".md") and entry.is_file(follow_symlinks=False) and valid_name(entry.name[:-3])]
    except OSError:
        return []
    return sorted(found, key=str.casefold)


def read_note(folder, name):
    path = Path(folder) / f"{name}.md"
    try:
        if path.is_symlink() or path.stat().st_size > 4 * LIMIT:
            return ""
        return path.read_text(encoding="utf-8", errors="replace")[:LIMIT]
    except OSError:
        return ""


def write_note(folder, name, text):
    """TEXT as the note NAME of FOLDER (made 0700 where it is not there): a temporary file renamed over it, 0600."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / f"{name}.md"
    temporary = folder / f".{name}.md.{os.getpid()}.tmp"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(str(text)[:LIMIT])
        os.replace(temporary, path)
    except BaseException:
        with _suppressed():
            os.unlink(temporary)
        raise


def remove_note(folder, name):
    with _suppressed():
        os.unlink(Path(folder) / f"{name}.md")


def taken_name(folder, name, ignoring=None):
    """The name of the note in FOLDER that NAME is the same as, compared casefolded - or None. Review 2026-12-02 r3-7:
    on a file system that ignores case (macOS, a supported platform) "plan" is the file Plan.md: it was replaced by a
    new note of that name. IGNORING: a note's own name (its rename, which may change only the case)."""
    wanted = str(name).casefold()
    for other in note_names(folder):
        if other.casefold() == wanted and other != ignoring:
            return other
    return None


def create_note(folder, name):
    """A new, empty note NAME in FOLDER (made 0700 where it is not there, the file 0600); False where one of that name
    - casefolded - is there already. Made exclusively (O_EXCL, never through a link): a name that only the file system
    finds equal (case) or a note written meanwhile is never replaced by an empty one."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    if taken_name(folder, name) is not None:
        return False
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(folder / f"{name}.md", flags, 0o600)
    except FileExistsError:
        return False
    os.close(fd)
    return True


def rename_note(folder, old, new):
    """The note OLD named NEW; False where NEW is taken (casefolded: taken_name). A rename that only changes the
    case of its own name is allowed - a file system that ignores case finds NEW "there" already, it is OLD."""
    source, target = Path(folder) / f"{old}.md", Path(folder) / f"{new}.md"
    if taken_name(folder, new, ignoring=old) is not None:
        return False
    if old.casefold() != new.casefold() and target.exists():
        return False
    os.rename(source, target)
    return True


class _suppressed:
    def __enter__(self):
        return self

    def __exit__(self, kind, value, trace):
        return kind is not None and issubclass(kind, OSError)


def typed_text(text, bracketed):
    """(TEXT as it is typed into a terminal, a note on what changed or "", or None where it is too large): control
    characters left out; one line where the program has not asked for bracketed paste (a line break would be Enter)."""
    clean = T.without_controls(str(text)).strip("\r\n")
    check = T.check_paste(clean, bracketed)
    if check.too_large:
        return None, tr("Not sent: the note is larger than {limit} characters.", limit=T.PASTE_LIMIT)
    if check.runs:
        clean = re.sub(r"(?:[ \t]*(?:\r\n|\r|\n)){2,}", "\n", clean)  # (a blank line: one space, not two)
        return T.one_line(clean), tr("Sent as one line: the program has not asked for bracketed paste (a line break "
                                     "would act as Enter).")
    return clean, ""


def sandbox_path(name):
    """The path of the note NAME sent as a file, as the agent sees it (the session's workspace is its /work)."""
    return f"/work/notes/{name}.md"


def write_into_workspace(sai, instance, name, text):
    """The note written as notes/NAME.md into INSTANCE's workspace (on its host: over SSH, as the Files page does);
    its path in the sandbox. ValueError (said to the human) where it cannot be."""
    from . import files
    record = instance.record if isinstance(getattr(instance, "record", None), dict) else {}
    workspace = record.get("workspace") or getattr(instance, "project", "") or ""
    if not workspace or not str(workspace).startswith("/"):
        raise ValueError(tr("The session names no workspace: send the note as text instead."))
    data = str(text).encode("utf-8")
    host = getattr(instance, "host", LOCAL) or LOCAL
    if host == LOCAL:
        root = files.Root(workspace)
    else:
        from . import remote
        target = _host_target(sai, host)
        if target is None:
            raise ValueError(tr("{host} is not a host reached over SSH: send the note as text instead.",
                                host=printable(host)))
        root = remote.RemoteRoot(target, str(workspace))
    try:
        try:
            root.make_folder("", "notes")
        except (files.Refused, OSError):
            pass  # (there already - or a link the agent put there: the walk to notes/NAME.md never follows one)
        root.write_file(f"notes/{name}.md", data, mode=0o644)
    except files.Refused as exc:
        raise ValueError(str(exc)) from None
    finally:
        if hasattr(root, "close"):
            with _suppressed():
                root.close()
    return sandbox_path(name)


def _host_target(sai, host):
    from . import files, remote
    try:
        entries = sai.host_entries()
    except Exception as _exc:  # noqa: BLE001 - no hosts file, an older sandbox-ai: none
        applog.swallowed("notes", "the hosts of sandbox-ai not read", _exc)
        return None
    for entry in entries:
        if isinstance(entry, dict) and entry.get("name") == host and entry.get("kind") == "ssh" and entry.get("ssh"):
            try:
                target = remote.Target.parse(entry["ssh"], entry.get("identity") or "")
                if entry.get("port") and int(entry["port"]) != 22:
                    target.port = int(entry["port"])
                return target
            except (files.Refused, TypeError, ValueError):
                return None
    return None
