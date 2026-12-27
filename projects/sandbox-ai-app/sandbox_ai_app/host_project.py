"""A project file (.sandbox-ai.json) written and trusted on a host of `sandbox-ai hosts`, as backend.write_project does
on this machine - for the Board's Apply, the Expert view's Save as project configuration…, and what changes a host's
project file (a kit used in it, an allowance removed for its next start).

Written over the host's SFTP (project_store.ProjectStore: a new file beside it, renamed over it, never when the file
changed since it was read), then exactly those bytes are trusted by that host's sandbox-ai (`wizard trust --digest
SHA256 -- PATH`), which refuses a file it would not read. The question before it is project_trust's: every key, what
weakens against that host's defaults, the changes against the version trusted last."""
from __future__ import annotations

import hashlib
import json

from . import backend
from .files import printable_text
from .host_choice import on_host
from .i18n import tr
from . import project_trust as PT
from .short_notices import short_notice
from .widgets import ask_first, background, warn

NAME = ".sandbox-ai.json"


def path_of(directory):
    return directory.rstrip("/") + "/" + NAME


def read(sai, host, directory):
    """The document of DIRECTORY/.sandbox-ai.json on HOST as its sandbox-ai reads it, or None when there is none (in a
    thread). ValueError for a file that host cannot use."""
    shown = sai.host_project_show(host, path_of(directory))
    if isinstance(shown.get("document"), dict) and not shown.get("problem"):
        return shown["document"]
    if shown.get("problem") and shown.get("digest"):
        raise ValueError(str(shown["problem"]))
    return None


class Review:
    """What backend.review_project gives for a file of this machine, of the answer SHOWN of a host
    (host_project_show): document, digest, data (its text, for a diff), problems, trusted, changed."""

    def __init__(self, shown):
        self.document, self.digest = shown.get("document"), shown.get("digest")
        self.problems = [str(shown["problem"])] if shown.get("problem") else []
        self.trusted = bool(shown.get("trusted"))
        self.changed = bool(shown.get("trusted_digest")) and not self.trusted
        self.data = backend.shown_text(self.document).encode() if isinstance(self.document, dict) else b""


def review(sai, host, directory):
    """Review of DIRECTORY/.sandbox-ai.json on HOST (in a thread); ValueError when it cannot be read there."""
    shown = sai.host_project_show(host, path_of(directory))
    if shown.get("error") or not isinstance(shown.get("document"), dict):
        raise ValueError(str(shown.get("error") or shown.get("problem") or "not read"))
    return Review(shown)


def write(sai, host, directory, document):
    """Write DOCUMENT as DIRECTORY/.sandbox-ai.json on HOST and trust exactly those bytes there (in a thread): its
    path. backend.WrittenNotTrusted when it is written and that host's sandbox-ai did not trust it."""
    from .project_store import ProjectStore
    data = (json.dumps(document, indent=2) + "\n").encode()
    if len(data) > getattr(sai.launcher, "CONFIG_LIMIT", 1 << 20):
        raise ValueError("the configuration is too large")
    if not backend.valid_directory(directory):
        raise ValueError("invalid path")
    store = ProjectStore(sai, host, directory)
    try:
        root = store.open()
        try:
            before = root.read_file(store.relative_name, limit=getattr(sai.launcher, "CONFIG_LIMIT", 1 << 20))
        except FileNotFoundError:
            before = None
        if before is None:
            root.write_file(store.relative_name, data, mode=0o644, create_only=True)
        else:
            backend.keep_replaced_copy(before.data, data)  # (what the human may never have had in a copy)
            root.write_file(store.relative_name, data, expected=before.identity, mode=before.mode or None)
        try:
            store.trust(data, hashlib.sha256(data).hexdigest())
        except Exception as exc:  # noqa: BLE001 - the file is there by now: "not written" would be wrong
            raise backend.WrittenNotTrusted(f"{store.path}: {exc}") from exc
        return store.path
    finally:
        store.close()


def ask_and_write(parent, sai, host, directory, document, intro, source=None, done=None):
    """The question (INTRO, DOCUMENT's keys, what weakens on HOST, the changes against the version trusted last there),
    then DOCUMENT written and trusted as DIRECTORY's project file on HOST. DONE(path) once it is; a refusal is said
    here (DONE(None) then)."""
    done = done or (lambda path: None)
    path = path_of(directory)

    def before():
        try:
            baseline = sai.shown_baseline(sai.host_project_show(host, path))
        except backend.HostTooOld:
            raise
        except ValueError:
            baseline = ("none", None)
        return sai.host_trust_defaults(host), baseline

    def asked(result, error):
        if error is not None:
            warn(parent, tr("Not written"), on_host(host, printable_text(str(error))))
            done(None)
            return
        defaults, (state, old_text) = result
        question = PT.question_text(sai, document, intro, defaults)
        details = PT.baseline_details(state, old_text, backend.shown_text(document))
        if not ask_first(parent, "project-trust", tr("Write and trust"), on_host(host, question),
                         tr("Write and trust"), details=details):
            done(None)
            return
        background(write, sai, host, directory, document, owner=parent, work=True, source=source, timeout=150,
                   done=written)

    def written(result, error):
        if error is not None:
            title = tr("Written, not trusted") if isinstance(error, backend.WrittenNotTrusted) else tr("Not written")
            warn(parent, title, on_host(host, printable_text(str(error))))
            done(None)
            return
        short_notice(parent, tr("Project configuration"), on_host(host, tr("Written and trusted: {path}",
                                                                           path=printable_text(result))))
        done(result)

    background(before, owner=parent, source=source, timeout=150, done=asked)
