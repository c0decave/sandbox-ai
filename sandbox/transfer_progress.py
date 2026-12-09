#!/usr/bin/env python3
"""What a session's export, import, duplicate, copy or move says of how far it is: the phase it is in and the bytes and
files done of the total, as lines of standard error - `--progress json` for the desktop app and scripts, `--progress
text` for a person, `--progress none` (the default away from a terminal) for neither.

A JSON line is one object that begins {"event": ..., "phase": ...}:

  {"event": "phase", "phase": "packing", "step": 2, "steps": 6, "text": "...", "bytes_total": N, "files_total": M}
  {"event": "progress", "phase": "packing", "step": 2, "steps": 6, "bytes_done": N, "bytes_total": M,
   "files_done": F, "files_total": T}                  (at most a few a second; the totals are estimates)
  {"event": "done", "phase": "done", "ok": true}

The phases, in the order a copy or move goes through them: "checking" (this machine and the host, before anything is
paused or sent), "packing" (the state written into an archive here; part of "transferring" when it is streamed),
"transferring" (the archive on its way), "unpacking" (read and written there), "importing" (checked and kept there),
"starting" (the session started there), "cleaning" (partial files and the pause taken away), "done".

parse(line) reads such a line back (None for any other line). Standard library only."""
import json
import sys
import time

PHASES = ("checking", "packing", "transferring", "unpacking", "importing", "starting", "cleaning", "done")
MODES = ("none", "text", "json")
JSON_INTERVAL = 0.2   # seconds between two "progress" lines
TEXT_INTERVAL = 2.0   # seconds between two lines of text


def human(size):
    size = float(size)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if size < 1024 or unit == "GiB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GiB"


def default_mode(stream=None):
    """text on a terminal, else none."""
    stream = stream or sys.stderr
    try:
        return "text" if stream.isatty() else "none"
    except (AttributeError, ValueError, OSError):
        return "none"


def clean_count(value):
    """VALUE (said by another process) as a count: a whole number from 0 to 10**15, else None."""
    return value if type(value) is int and 0 <= value < 10 ** 15 else None


def clean_text(value, limit=200):
    """VALUE (said by another process) as one line of printable characters, at most LIMIT of them; None for any other."""
    if not isinstance(value, str):
        return None
    return "".join(c if c.isprintable() else " " for c in value)[:limit].strip() or None


def parse(line):
    """The event of a line of --progress json ({"event", "phase", ...}), or None for any other line."""
    line = str(line).strip()
    if not line.startswith('{"event"'):
        return None
    try:
        found = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if isinstance(found, dict) and found.get("event") in ("phase", "progress", "done") and \
            isinstance(found.get("phase"), str):
        return found
    return None


class Progress:
    """The phases and counts of one operation, said as MODE (none, text, json) on STREAM (standard error). STEPS: the
    phases this operation goes through (their number and place are said with each line)."""

    def __init__(self, mode="none", stream=None, steps=None, clock=time.monotonic):
        if mode not in MODES:
            raise ValueError(f"--progress is one of {', '.join(MODES)}")
        self.mode, self.stream, self.clock = mode, stream or sys.stderr, clock
        self.steps = list(steps) if steps else None
        self.name, self.bytes_done, self.bytes_total, self.files_done, self.files_total = None, 0, None, 0, None
        self.last_progress, self.pending = None, None
        self.text = None
        self.listeners = []  # functions(event): every event, whatever the mode (tests, forwarding)

    def fields(self, event):
        found = {"event": event, "phase": self.name}
        if self.steps and self.name in self.steps:
            found.update(step=self.steps.index(self.name) + 1, steps=len(self.steps))
        return found

    def emit(self, found):
        """Say FOUND: a "progress" event at most every JSON_INTERVAL (TEXT_INTERVAL) seconds - the last one that was
        held back goes out at the next phase, flush() or finish()."""
        for listener in self.listeners:
            listener(found)
        if self.mode == "none":
            return
        now = self.clock()
        if found["event"] == "progress":
            if self.last_progress is not None and now - self.last_progress < (JSON_INTERVAL if self.mode == "json"
                                                                              else TEXT_INTERVAL):
                self.pending = found
                return
            self.last_progress = now
        self.write(found)

    def write(self, found):
        self.pending = None
        try:
            if self.mode == "json":
                self.stream.write(json.dumps(found) + "\n")
            else:
                self.stream.write(self.line(found) + "\n")
            self.stream.flush()
        except (OSError, ValueError):  # a closed standard error: the operation goes on
            self.mode = "none"

    def flush(self):
        """The last count that was held back, said now."""
        if self.pending is not None and self.mode != "none":
            self.write(self.pending)

    def line(self, found):
        step = f"[{found['step']}/{found['steps']}] " if "step" in found else ""
        text = found.get("text") or found["phase"]
        if found["event"] == "progress":
            done, total = found.get("bytes_done"), found.get("bytes_total")
            count = f"{human(done)} of {human(total)}" if total else human(done or 0)
            files = found.get("files_done")
            more = f", {files} of {found['files_total']} files" if files is not None and found.get("files_total") \
                else f", {files} files" if files else ""
            return f"{step}{text}: {count}{more}"
        return f"{step}{text}"

    def phase(self, name, text=None, bytes_total=None, files_total=None):
        """A new phase NAME (TEXT: what to say of it, else its name); the counts start again."""
        if name not in PHASES:
            raise ValueError(f"not a phase: {name}")
        self.flush()
        self.name, self.text = name, text or name
        self.last_progress = None
        self.bytes_done, self.files_done = 0, 0
        self.bytes_total, self.files_total = bytes_total, files_total
        found = self.fields("phase")
        found["text"] = self.text
        if bytes_total is not None:
            found["bytes_total"] = bytes_total
        if files_total is not None:
            found["files_total"] = files_total
        self.emit(found)

    def advance(self, bytes_done=None, files_done=None):
        """The counts so far of the phase (absolute, not added)."""
        if bytes_done is not None:
            self.bytes_done = bytes_done
        if files_done is not None:
            self.files_done = files_done
        found = self.fields("progress")
        found.update(text=self.text, bytes_done=self.bytes_done, files_done=self.files_done)
        if self.bytes_total is not None:
            found["bytes_total"] = self.bytes_total
        if self.files_total is not None:
            found["files_total"] = self.files_total
        self.emit(found)

    def forward(self, found):
        """An event another process said (the host's import: its "importing" phase), as one of this operation's own.
        What a host says is never trusted: its text is cut to printable characters, a count is a whole number or
        nothing."""
        if isinstance(found, dict) and found.get("phase") in PHASES:
            if found.get("event") == "phase":
                self.phase(found["phase"], clean_text(found.get("text")), clean_count(found.get("bytes_total")),
                           clean_count(found.get("files_total")))
            elif found.get("event") == "progress" and found.get("phase") == self.name:
                self.advance(clean_count(found.get("bytes_done")), clean_count(found.get("files_done")))

    def finish(self, ok=True):
        self.flush()
        self.name = "done"
        found = {"event": "done", "phase": "done", "ok": bool(ok)}
        self.emit(found)
