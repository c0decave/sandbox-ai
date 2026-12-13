"""A project file (.sandbox-ai.json) read, written and trusted on its host (ProjectStore) - the editor's helper: every
method runs in the editor's threads (project_editor hands them to widgets.background), never on the GUI thread."""
from __future__ import annotations

import hashlib
import json
import posixpath
from dataclasses import dataclass

from . import applog, files
from .files import printable_text
from .i18n import tr

NAME = ".sandbox-ai.json"
LOCAL = "local"


@dataclass
class Loaded:
    """What was read: TEXT (None: the file is not there), IDENTITY and MODE for the write, TRUSTED (True/False; None: not
    known or not applicable), DIGEST of the bytes."""
    text: str | None
    identity: tuple | None = None
    mode: int = 0
    trusted: bool | None = None
    digest: str | None = None
    problem: str | None = None  # why the bytes cannot be edited as text (shown, the editor read-only)
    bytes_: bytes = b""


class Saved:
    """The result of a write: IDENTITY of the new file, TRUSTED (True: the bytes were trusted as before; False: left as they
    are; None: not applicable), NOTE (what could not be done after it)."""

    def __init__(self, identity, trusted, note=""):
        self.identity, self.trusted, self.note = identity, trusted, note


class ProjectStore:
    """One project file: where (HOST: "local", a host of sandbox-ai, or None for another system's files; FOLDER: the folder
    as that host names it) and how it is read and written (ROOT: a files.Root or remote.RemoteRoot, made by open() when
    none was given - then closed again by close(); RELATIVE: the folder below it)."""

    def __init__(self, sai, host, folder, root=None, relative="", name=NAME):
        self.sai, self.host, self.folder, self.name = sai, host, folder, name
        self.root, self.relative, self.owned = root, relative, root is None
        self.lock_digest = None

    @property
    def remote(self):
        return bool(self.root is not None and getattr(self.root, "remote", False)) or self.host not in (None, LOCAL)

    @property
    def path(self):
        return posixpath.join(self.folder, self.name) if self.folder else self.name

    @property
    def relative_name(self):
        return posixpath.join(self.relative, self.name) if self.relative else self.name

    def open(self):
        if self.root is not None:
            return self.root
        if self.host in (None, LOCAL):
            self.root = files.Root(self.folder)
        else:
            from . import remote
            from . import remote_chooser as RC
            self.root = remote.RemoteRoot(RC.host_target(self.sai, self.host), self.folder, ssh=RC.SSH,
                                          known_hosts=RC.KNOWN_HOSTS, config=RC.SSH_CONFIG)
        return self.root

    def close(self):
        root, self.root = self.root, None
        if root is not None and self.owned and hasattr(root, "close"):
            try:
                root.close()
            except Exception as exc:  # noqa: BLE001 - a connection that is gone
                applog.swallowed("project_editor", "closing the connection", exc)

    # -- reading --

    def read(self):
        """Loaded: the file as it is now (in a thread: it may be on another host)."""
        root = self.open()
        try:
            data = root.read_file(self.relative_name, limit=files.TEXT_LIMIT)
        except FileNotFoundError:
            return Loaded(None, trusted=True)  # (a new file: made by the human, trusted when saved)
        if data.truncated:
            return Loaded(None, data.identity, data.mode, problem=tr(
                "This file is longer than {size}: it is not edited here.", size=files.size_text(files.TEXT_LIMIT)),
                bytes_=data.data)
        text = files.text_of(data.data)
        digest = hashlib.sha256(data.data).hexdigest()
        if text is None:
            return Loaded(None, data.identity, data.mode, digest=digest, problem=tr(
                "This file is not text (UTF-8): open it in the file manager's hex editor."), bytes_=data.data)
        return Loaded(text, data.identity, data.mode, self.trust_of(digest), digest, bytes_=data.data)

    def trust_of(self, digest):
        """Whether exactly the bytes of DIGEST are trusted for this file on its host (None: not known)."""
        try:
            if self.host in (None, ""):
                return None
            if self.host == LOCAL:
                launcher = self.sai.launcher
                key = launcher.config_key(self.path)
                return launcher.trusted_configs(note=lambda _line: None).get(str(key)) == digest
            shown = self.sai.host_project_show(self.host, self.path)
            return bool(shown.get("trusted")) and shown.get("digest") == digest
        except Exception as exc:  # noqa: BLE001 - not known: the file is saved, not trusted
            applog.swallowed("project_editor", "whether the project file is trusted", exc)
            return None

    # -- writing --

    def write(self, text, loaded, newline="\n", in_place=False, bom=False):
        """Write TEXT (as the bytes it makes with NEWLINE) over the file LOADED was read from - never when it changed since
        (files.Changed), as a new file when there was none - and trust those bytes when the file was trusted before.
        Returns Saved."""
        data = (("\ufeff" if bom else "") + text.replace("\n", newline)).encode("utf-8")
        if len(data) > files.TEXT_LIMIT:
            raise files.Refused(tr("The file would be longer than {size}.", size=files.size_text(files.TEXT_LIMIT)))
        root = self.open()
        if loaded.text is None and loaded.identity is None:
            identity = root.write_file(self.relative_name, data, mode=0o644, create_only=True)
        else:
            identity = root.write_file(self.relative_name, data, expected=loaded.identity, in_place=in_place,
                                       mode=loaded.mode or None)
        digest = hashlib.sha256(data).hexdigest()
        if not loaded.trusted:
            return Saved(identity, False if loaded.trusted is False else None)
        note = ""
        try:
            self.trust(data, digest)
            trusted = True
        except Exception as exc:  # noqa: BLE001 - written: said, the file stays untrusted
            note = printable_text(str(exc))
            trusted = False
        return Saved(identity, trusted, note)

    def trust(self, data, digest):
        if self.host in (None, ""):
            raise ValueError(tr("Not a host of sandbox-ai: nothing to trust here."))
        if self.host == LOCAL:
            from . import backend
            self.sai.launcher.trust_config(self.path, digest=digest)
            backend.keep_trusted_copy(data)
            return
        try:
            document = json.loads(data.decode("utf-8"))
        except (ValueError, RecursionError):  # (damaged, or nested deeper than Python reads)
            document = None
        status, out, err = self.sai.host_project_trust(self.host, self.path, digest, document)
        if status != 0:
            raise ValueError((err or out or "").strip()[-300:] or f"exit status {status}")
