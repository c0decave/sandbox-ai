"""What trusting a project file (.sandbox-ai.json) means, shown before anything is trusted. No Qt.

A trusted file gives every later start of its project its settings, so the question names every key that will be
trusted, marks what weakens the sandbox (a laxer security mode, canaries off, a kept HOME, debug logs, widening
options, the project's own ruleset and MCP servers), and shows the changes against the version trusted LAST. Never
against the file in the folder: whoever can write the folder (the agent too) wrote that one, so a diff against it
shows nothing of what that writer put there. The app keeps a copy of every version it saw trusted (backend:
keep_trusted_copy); without one (trusted elsewhere, or nothing trusted yet) the whole file is shown as new.

A project file on another host is reviewed the same way through that host's sandbox-ai (`wizard trust --show --json`,
then `wizard trust --digest` of exactly what was shown): its document as read there, measured against that host's
defaults, diffed against the version the app saw trusted last (backend.shown_baseline): host_question.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import os
from pathlib import Path

from . import backend
from .files import printable, printable_text
from .i18n import tr

WARN = "⚠"  # marks a line that weakens the sandbox (the question is plain text: no colour there)
ORDER = ("agent", "options", "workspaces", "agent_args", "mcp_servers", "rules", "mode", "canaries", "keep",
         "log_debug", "name", "budget", "description")


def user_defaults(sai):
    """The human's defaults.json ({} when there is none or it cannot be read): the mode and canaries a project
    file is measured against."""
    try:
        path = sai.launcher.defaults_file()
        document = json.loads(backend.read_bounded(path, 1 << 16).decode())
    except (OSError, ValueError, AttributeError, RecursionError, UnicodeDecodeError):
        return {}
    return document if isinstance(document, dict) else {}


def marks(sai, document, defaults=None):
    """What in DOCUMENT weakens the sandbox, as the launcher judges it (modes.project_marks: options read as the
    launcher reads them, every workspace): [{"key", "why", ...}]. DEFAULTS: those of the host the file is on
    ({"mode", "canaries"}); None: this machine's. A launcher without that judgement: every key is marked."""
    defaults = user_defaults(sai) if defaults is None else defaults
    judge = getattr(getattr(sai.launcher, "MODES", None), "project_marks", None)
    if judge is None:
        return [{"key": key, "why": "unknown"} for key in document if key not in ("version", "agent")]
    return judge(sai.launcher, document, defaults)


def why_text(mark):
    why = mark.get("why")
    if why == "mode":
        return tr("a laxer security mode than your default ({mode})", mode=printable(mark.get("default", "")))
    if why == "workspace":
        return (tr("read-only for the agent, outside the project") if mark.get("read_only")
                else tr("writable for the agent, outside the project"))
    return {
        "canaries": tr("fewer canary tokens: a secret leaving is noticed less often"),
        "keep": tr("the sandbox HOME is kept after the start: what the agent wrote there stays and runs again"),
        "log_debug": tr("debug logs: the logs keep much more of what passes"),
        "rules": tr("the project's own ruleset decides requests (it may allow what is asked otherwise)"),
        "mcp_servers": tr("the project defines its own MCP servers (programs with their own folders and network)"),
        "workspaces": tr("further folders the agent sees in every start of the project"),
        "agent_args": tr("arguments for the agent itself: they can change what it does"),
    }.get(why, tr("widens what the sandbox may do or see"))


def weakening(sai, document, defaults=None):
    """{key: why} of the top-level keys of DOCUMENT that weaken the sandbox against the defaults (DEFAULTS: those of
    the host the file is on, {"mode", "canaries"}; None: this machine's); options are in option_warnings()."""
    return {mark["key"]: why_text(mark) for mark in marks(sai, document, defaults)
            if mark.get("why") not in ("option", "workspace")}


def option_warnings(sai, options):
    """The options of OPTIONS that weaken the sandbox or widen what it may do or see, however they are written (short
    forms such as -A or -kp, bundles, -x=VALUE: read as the launcher reads them, backend.weakening_options), each as
    its long name with its value."""
    return [f"{name} {value}".rstrip() if value is not None else name
            for name, value in backend.weakening_options(sai.launcher, [str(v) for v in options])]


def option_why(widening):
    """Why the option WIDENING (as option_warnings gives it) is marked."""
    if widening == "--ask allow":
        return tr("asks nothing: every question is allowed at once")
    return tr("widens what the sandbox may do or see")


def short(value, limit=160):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    text = printable(text)
    return text if len(text) <= limit else text[:limit - 1] + "…"


def whole(value):
    """VALUE in full on one line (nothing cut: what is trusted is all shown)."""
    return printable(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))


def summary(sai, document, defaults=None):
    """Lines naming every key of DOCUMENT (the known ones in a fixed order, any other after them), the weakening
    ones marked: what the question says will be trusted. Nothing is cut: every option, every workspace and every
    agent argument is shown in full, the workspaces and agent arguments one per line."""
    weak = weakening(sai, document, defaults)
    lines = []
    for key in [k for k in ORDER if k in document] + sorted(k for k in document if k not in ORDER and k != "version"):
        value = document[key]
        if key == "options":
            text = " ".join(printable(str(v)) for v in value) if isinstance(value, list) else whole(value)
            lines.append(f"  options: {text or tr('(none)')}")
            for widening in option_warnings(sai, value if isinstance(value, list) else []):
                lines.append(f"    {WARN} {printable(widening)}: " + option_why(widening))
            continue
        if key in ("workspaces", "agent_args") and isinstance(value, list):
            if not value:
                lines.append(f"  {key}: {tr('(none)')}")
                continue
            lines.append(f"  {WARN} {key}: {weak[key]}" if key in weak else f"  {key}:")
            if key == "workspaces":
                shown = [mark for mark in marks(sai, document, defaults) if mark.get("why") == "workspace"]
                notes = {mark["value"]: why_text(mark) for mark in shown}
                lines += [f"    {WARN} {whole(item)} - {notes[item]}" if item in notes else f"    {whole(item)}"
                          for item in value]
            else:
                lines += [f"    {whole(item)}" for item in value]
            continue
        if key == "mcp_servers" and isinstance(value, dict):
            text = ", ".join(printable(str(name)) for name in sorted(value))
        else:
            text = whole(value)
        line = f"  {printable(key)}: {text}"
        if key in weak:
            line = f"  {WARN} {printable(key)}: {text} - {weak[key]}"
        lines.append(line)
    return lines


def diff_details(sai, directory, new_text):
    """The details of the question: the changes against the version trusted last (or the note that there is none
    the app knows), then the whole file that will be trusted."""
    state, old = sai.trusted_baseline(directory)
    return baseline_details(state, old.decode("utf-8", "replace") if state == "kept" else None, new_text)


def baseline_details(state, old_text, new_text):
    """The details for a baseline (STATE "kept" with OLD_TEXT, "unknown" or "none"; see backend.trusted_baseline)
    and the NEW_TEXT that will be trusted."""
    parts = []
    if state == "kept":
        changes = "\n".join(difflib.unified_diff(old_text.splitlines(), new_text.splitlines(), tr("trusted before"),
                                                 tr("to be trusted"), lineterm=""))
        parts.append(tr("Changes against the version you trusted last:"))
        parts.append(printable_text(changes) if changes else tr("No change."))
    elif state == "unknown":
        parts.append(tr("A different version was trusted before, but this app has no copy of it (trusted elsewhere): "
                        "read the whole file below."))
    else:
        parts.append(tr("Nothing was trusted for this file before: all of it is new."))
    parts += ["", tr("The whole file that will be trusted:"), printable_text(new_text)]
    return "\n".join(parts)


NOT_ASKED = object()  # question(read=...): the caller does not know which version of the file its board was read from


def replaced_note(sai, directory, document, read=None):
    """What the human must know before DOCUMENT replaces the project file now in DIRECTORY, as lines of text ([] when
    nothing is lost): the file is not the version the board was READ from (its sha256, None: none - the board is of
    nothing read from a file; the agent or another window wrote it since, or it could not be used then), or it holds
    keys this sandbox-ai does not know (never written: the launcher would refuse the file). What it holds is kept as
    a copy (backend.keep_replaced_copy) when it is written."""
    launcher = sai.launcher
    try:
        data = backend.read_bounded(Path(os.fspath(directory)) / launcher.CONFIG_NAME, launcher.CONFIG_LIMIT)
    except (OSError, ValueError):
        return []  # (none there; a link or a larger file is refused by the write itself)
    if data == (json.dumps(document, indent=2) + "\n").encode():
        return []
    lines = []
    if hashlib.sha256(data).hexdigest() != read:
        lines.append(tr("The file in the folder is not the version this board was read from (it was changed since - by "
                        "the agent or another window -, or it could not be used then): writing replaces what it holds "
                        "now, which the board does not show."))
    try:
        old = json.loads(data.decode())
    except (ValueError, RecursionError, UnicodeDecodeError):
        old = None
    unknown = sorted(printable(k) for k in old if k not in launcher.CONFIG_KEYS) if isinstance(old, dict) else []
    if unknown:
        lines.append(tr("Keys it holds that this sandbox-ai does not know are not written (the launcher would refuse "
                        "the file): {keys}.", keys=", ".join(unknown)))
    if lines:
        lines.append(tr("The file as it is now is kept in {folder}.", folder=printable(backend.replaced_copies_dir())))
    return lines


def question(sai, directory, document, intro, new_text=None, read=NOT_ASKED):
    """(text, details) of the question before DOCUMENT is written into DIRECTORY/.sandbox-ai.json and trusted (or,
    with NEW_TEXT, before those exact bytes are trusted): INTRO, every key, what weakens, and the details. READ: the
    sha256 of the file the board was read from (None: of none; replaced_note names what writing then replaces)."""
    new_text = new_text if new_text is not None else json.dumps(document, indent=2) + "\n"
    note = replaced_note(sai, directory, document, read) if read is not NOT_ASKED else []
    return question_text(sai, document, "\n\n".join([intro, *note]) if note else intro), \
        diff_details(sai, directory, new_text)


def question_text(sai, document, intro, defaults=None):
    lines = [intro, "", tr("What will be trusted:"), *summary(sai, document, defaults)]
    weak = weakening(sai, document, defaults)
    if weak or option_warnings(sai, document.get("options", []) if isinstance(document.get("options"), list) else []):
        lines += ["", tr("Lines marked {mark} weaken the sandbox: trust them only if you chose them.", mark=WARN)]
    return "\n".join(lines)


def host_question(sai, shown, intro, baseline, defaults):
    """(text, details) of the question before the project file SHOWN (backend.host_project_show) is trusted on its
    host: INTRO, every key of its document as that host's sandbox-ai read it, what weakens against that host's
    DEFAULTS, and the changes against BASELINE (backend.shown_baseline) with the whole document."""
    document = shown["document"]
    state, old_text = baseline
    return question_text(sai, document, intro, defaults), baseline_details(state, old_text,
                                                                          backend.shown_text(document))


def config_path(text):
    """The project file of TEXT (a folder or its .sandbox-ai.json, absolute): its path, or None."""
    text = (text or "").strip()
    if not backend.valid_directory(text):
        return None
    return text if text.endswith("/.sandbox-ai.json") else text.rstrip("/") + "/.sandbox-ai.json"

def unshown(document):
    """The keys of a project file that no part of the board shows ({key: value}): named above the board and in the
    question, never carried along silently."""
    return {k: v for k, v in document.items()
            if k in ("mode", "canaries", "keep", "log_debug", "name", "budget", "description")}


def path_text(directory):
    return str(Path(os.fspath(directory)) / ".sandbox-ai.json")
