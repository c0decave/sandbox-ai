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
    return backend.settings_file().parent / "notes" / folder_name(host or LOCAL) / folder_name(session)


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
