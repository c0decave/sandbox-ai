"""Readable output of the list and show commands: aligned tables, sections, colour only for a terminal.

Colour follows the usual conventions: only when the output is a terminal, never with NO_COLOR set or
TERM=dumb, always with FORCE_COLOR. Texts that may come from a sandbox are passed through printable()
by the callers before they get here; this module only lays them out.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
import time

CODES = {"bold": "1", "dim": "2", "ok": "32", "warn": "33", "bad": "31", "accent": "36", "muted": "90",
         "blue": "34", "magenta": "35",
         "orange": "38;5;208", "violet": "38;5;141"}  # 256 colours: every terminal of the last decades


def colour_enabled(stream=None):
    stream = stream or sys.stdout
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return bool(getattr(stream, "isatty", lambda: False)()) and os.environ.get("TERM", "") != "dumb"


def style(text, kind, enabled=None):
    """TEXT in the colour or weight KIND (a key of CODES) when colour is on."""
    if not text or kind not in CODES or not (colour_enabled() if enabled is None else enabled):
        return text
    return f"\033[{CODES[kind]}m{text}\033[0m"


def visible_len(text):
    """Length without colour codes."""
    length, skipping = 0, False
    for char in text:
        if char == "\033":
            skipping = True
        elif skipping and char == "m":
            skipping = False
        elif not skipping:
            length += 1
    return length


def width():
    return max(60, shutil.get_terminal_size((100, 24)).columns)


def table(headers, rows, out=print, indent=2, empty="(none)", colour=None, truncate=None, stream=None):
    """Rows under headers, columns aligned; the last column wraps at the terminal's width, indented
    under itself - or, with TRUNCATE ("left": a path's end is kept, "right", "middle": a path's start and last
    folder are kept, path_shortened), is cut to it with an ellipsis. Cells may already carry colour codes (such a
    cell is never cut)."""
    colour = colour_enabled() if colour is None else colour
    pad = " " * indent
    rows = [[str(cell) for cell in row] for row in rows]
    if not rows:
        out(f"{pad}{style(empty, 'muted', colour)}")
        return
    widths = [max([visible_len(h) for h in [headers[i]]] + [visible_len(r[i]) for r in rows])
              for i in range(len(headers))]
    lead = sum(widths[:-1]) + 2 * (len(headers) - 1)
    # (a wrapped rest is indented by 2 more; a cut cell is never wrapped: it takes the line to the terminal's edge -
    #  "~/…/press-the-awesome-way" was cut 2 characters short of the room it had; cli review R5)
    room = max(20, width() - indent - lead - (0 if truncate else 2))

    def line(cells, kind=None):
        parts = [cell + " " * (w - visible_len(cell)) for cell, w in zip(cells[:-1], widths[:-1])]
        cut = truncate and "\033" not in cells[-1]
        last = [path_shortened(cells[-1], room, stream) if truncate == "middle" else
                shortened(cells[-1], room, truncate == "left", stream)] if cut else wrap(cells[-1], room)
        first = "  ".join(parts + [last[0]]).rstrip()
        out(pad + (style(first, kind, colour) if kind else first))
        for more in last[1:]:
            out(pad + " " * (lead + (2 if len(cells) > 1 else 0)) + more)
    line(headers, "bold")
    for row in rows:
        line(row)


def ellipsis(stream=None):
    """The mark of a shortened text: "…" where the output can carry it, else "..."."""
    encoding = str(getattr(stream or sys.stdout, "encoding", "") or "").lower().replace("-", "")
    return "\u2026" if encoding in ("utf8", "utf_8") else "..."


def shortened(text, room, left=False, stream=None):
    """TEXT in at most ROOM characters: cut at its end (LEFT: at its start, so a path keeps its last folders), the
    cut marked with an ellipsis."""
    text = str(text)
    if len(text) <= room:
        return text
    mark = ellipsis(stream)
    head, gap, note = text.partition("  ")
    if left and gap and len(note) + 2 + len(mark) + 8 <= room:  # "PATH  (a note)": the path is cut, the note stays
        return shortened(head, room - len(note) - 2, True, stream) + gap + note
    keep = max(room - len(mark), 1)
    return mark + text[-keep:] if left else text[:keep] + mark


def path_shortened(text, room, stream=None):
    """A path in at most ROOM characters with its start (~/ and its first folder) and its last folder kept, the middle
    cut ("~/src/…/web-app"); a "PATH  (a note)" keeps its note. A last folder that does not fit is cut at its end
    ("~/…/press-the-aw…"); a path without folders as shortened(left=True) cuts it."""
    text = str(text)
    if len(text) <= room:
        return text
    mark = ellipsis(stream)
    head, gap, note = text.partition("  ")
    if gap and len(note) + 2 + len(mark) + 8 <= room:
        return path_shortened(head, room - len(note) - 2, stream) + gap + note
    parts = text.split("/")
    if len(parts) > 2:
        last = parts[-1] or "/".join(parts[-2:])
        for keep in (2, 1):
            candidate = "/".join(parts[:keep]) + "/" + mark + "/" + last
            if keep < len(parts) - 1 and len(candidate) <= room:
                return candidate
        lead = parts[0] + "/" + mark + "/"
        if len(lead) + 8 <= room:  # the last folder's start, then: "~/…/press-the-aw…"
            return lead + shortened(last, room - len(lead), False, stream)
    return shortened(text, room, True, stream)


def home_short(path, home=None):
    """PATH with your HOME directory written as ~ ("~/src/app"); any other path as it is."""
    path = str(path)
    home = (home if home is not None else os.path.expanduser("~")).rstrip("/")
    if home and home != "~" and (path == home or path.startswith(home + "/")):
        return "~" + path[len(home):]
    return path


ISO_TIME = re.compile(r"(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2}):(\d{2})")


def utc_seconds(value):
    """The seconds of an ISO time in UTC ("2026-11-16T08:00:00Z", fractions and +00:00 allowed), or None (without
    calendar or datetime: the commands the app polls stay light)."""
    found = ISO_TIME.match(value) if isinstance(value, str) else None  # (not strptime: it loads calendar)
    if not found:
        return None
    year, month, day, hour, minute, second = (int(part) for part in found.groups())
    if not (1 <= month <= 12 and 1 <= day <= 31 and hour < 24 and minute < 60 and second < 62):
        return None
    year -= month <= 2
    era = year // 400  # days since 1970-01-01 of the date (H. Hinnant's days_from_civil)
    of_era = year - era * 400
    of_year = (153 * (month + (-3 if month > 2 else 9)) + 2) // 5 + day - 1
    days = era * 146097 + of_era * 365 + of_era // 4 - of_era // 100 + of_year - 719468
    return days * 86400 + hour * 3600 + minute * 60 + second


def ago(value, now=None):
    """An ISO time (UTC) as Docker says how long ago it was: "just now", "5 minutes ago", "an hour ago",
    "3 days ago", "2 weeks ago", "4 months ago"; "-" when it is none."""
    then = utc_seconds(value)
    if then is None:
        return "-"
    seconds = max(0, (time.time() if now is None else now) - then)
    for unit, size, limit in (("minute", 60, 60), ("hour", 3600, 48), ("day", 86400, 14), ("week", 604800, 9),
                              ("month", 2629746, 24), ("year", 31556952, None)):
        count = int(seconds // size)
        if seconds < 60:
            return "just now"
        if limit is None or count < limit:
            if count == 1:
                return f"{'an' if unit == 'hour' else 'a'} {unit} ago"
            return f"{count} {unit}s ago"
    return "-"


def wrap(text, room):
    """TEXT split at spaces into lines of at most ROOM visible characters (long words stay whole)."""
    if visible_len(text) <= room:
        return [text]
    lines, current = [], ""
    for word in text.split(" "):
        candidate = f"{current} {word}" if current else word
        if current and visible_len(candidate) > room:
            lines.append(current)
            current = word
        else:
            current = candidate
    return lines + [current] if current else lines


def paragraph(text, kind=None, out=print, indent=0, colour=None):
    """TEXT (a note, a warning: one sentence or more) wrapped at the terminal's width, each line indented by INDENT
    (its rest by 2 more) and in the colour KIND (a key of CODES) when colour is on."""
    colour = colour_enabled() if colour is None else colour
    for number, line in enumerate(wrap(str(text), max(20, width() - indent - 2))):
        line = " " * (indent + (2 if number else 0)) + line
        out(style(line, kind, colour) if kind else line)


def section(title, out=print, colour=None, note=""):
    """A heading line (with an optional dimmed NOTE)."""
    colour = colour_enabled() if colour is None else colour
    out(style(title, "accent", colour) + (f"  {style(note, 'muted', colour)}" if note else ""))


def pairs(items, out=print, indent=2, colour=None):
    """KEY  value lines with the keys aligned."""
    colour = colour_enabled() if colour is None else colour
    items = [(str(k), str(v)) for k, v in items]
    if not items:
        return
    key_width = max(len(k) for k, _ in items)
    for key, value in items:
        out(" " * indent + style(key.ljust(key_width), "bold", colour) + "  " + value)


def wrapped_pairs(items, out=print, indent=2, colour=None):
    """Like pairs(), each value wrapped at the terminal's width under itself (a long one: a sentence, a list)."""
    colour = colour_enabled() if colour is None else colour
    items = [(str(k), str(v)) for k, v in items]
    if not items:
        return
    key_width = max(len(k) for k, _ in items)
    room = max(20, width() - indent - key_width - 2)
    for key, value in items:
        lines = wrap(value, room)
        out(" " * indent + style(key.ljust(key_width), "bold", colour) + "  " + lines[0])
        for more in lines[1:]:
            out(" " * (indent + key_width + 2) + more)


def prose(text, out=print, kind=None, indent=0, colour=None):
    """TEXT (a hint, a note under a table) wrapped at the terminal's width, each further line indented by 2 more, in
    the colour of KIND (a key of CODES) when colour is on."""
    colour = colour_enabled() if colour is None else colour
    for index, line in enumerate(wrap(str(text), max(20, width() - indent - 2))):
        out(" " * (indent + (2 if index else 0)) + (style(line, kind, colour) if kind else line))


def grid(headers, rows, right=(), out=print, indent=2, empty="(none)", colour=None, footer=None):
    """Like table(), with the columns whose index is in RIGHT aligned to the right (sizes, counts, shares) and an
    optional FOOTER row (a total) under a rule, in bold. The last column wraps at the terminal's width. Cells may
    already carry colour codes."""
    colour = colour_enabled() if colour is None else colour
    pad = " " * indent
    # (a row or footer with fewer cells than headers is padded, never an IndexError - a footer one cell short ended
    # gc --usage of 59 kept starts: user report 2026-12-30; one with more keeps its last ones in the last column)
    count = len(headers)

    def fitted(row):
        cells = [str(cell) for cell in row]
        return cells[:count - 1] + [" ".join(c for c in cells[count - 1:] if c)] if len(cells) > count else \
            cells + [""] * (count - len(cells))
    rows = [fitted(row) for row in rows]
    footer = fitted(footer) if footer else None
    if not rows and not footer:
        out(f"{pad}{style(empty, 'muted', colour)}")
        return
    every = [list(headers)] + rows + ([footer] if footer else [])
    widths = [max(visible_len(r[i]) for r in every) for i in range(len(headers))]
    lead = sum(widths[:-1]) + 2 * (len(headers) - 1)
    room = max(20, width() - indent - lead - 2)  # (a wrapped rest is indented by 2 more)
    right = set(right)

    def cell(text, index):
        gap = " " * (widths[index] - visible_len(text))
        return gap + text if index in right else text + gap

    def line(cells, kind=None):
        last = len(cells) - 1
        # a size ("12.0 KiB") is never split over two lines
        kept = re.sub(r"(\d) ((?:[KMGT]i)?B\b)", "\\1\0\\2", cells[last])
        tail = [part.replace("\0", " ") for part in wrap(kept, room)] if last not in right else \
            [cell(cells[last], last)]
        first = "  ".join([cell(c, i) for i, c in enumerate(cells[:last])] + [tail[0]]).rstrip()
        out(pad + (style(first, kind, colour) if kind else first))
        for more in tail[1:]:
            out(pad + " " * (lead + (2 if last else 0)) + more)
    line(list(headers), "bold")
    for row in rows:
        line(row)
    if footer:
        out(pad + style("-" * (lead + min(widths[-1], room + 2)), "muted", colour))
        line(footer, "bold")
# One colour per state word, for every command's tables (list, hosts, mcp, images ...): the same word looks the same
# everywhere. A word not here stays as it is.
STATES = {
    "ok": ("running", "up", "ok", "yes", "on", "allowed", "valid", "green", "passed", "ready", "connected", "current",
           "logged in", "healthy", "active", "enabled", "done", "verified", "open", "installed", "in use", "signed",
           "allow", "used", "trusted"),
    "warn": ("paused", "starting", "stopping", "pending", "asked", "ask", "outdated", "expiring", "partial", "degraded",
             "updating", "waiting", "stale", "unknown", "warning", "shadowed", "locked", "unsigned", "not synced",
             "skipped", "changed", "in the keychain"),
    "bad": ("failed", "error", "down", "dead", "blocked", "denied", "refused", "expired", "missing", "broken", "red",
            "killed", "crashed", "unreachable", "invalid", "no login", "orphaned", "damaged", "signature bad", "deny",
            "block", "unreadable"),
    "muted": ("stopped", "kept", "off", "no", "none", "disabled", "exited", "gone", "idle", "-", "(none)",
              "ended", "on request", "muted"),
}
# (the states of agents, approvals, artex, bridge, cairn, canaries, devices, hosts, images, kits: cli tables slice B)
for _kind, _words in {"ok": ("in use", "attached", "installed", "reviewed", "allow"),
                      "warn": ("left", "suspended", "partly working", "abandoned", "held", "not installed",
                               "not built", "warn"),
                      "bad": ("does not work", "block", "deny", "fail"),
                      "muted": ("revoked", "ended", "no data yet")}.items():
    STATES[_kind] += tuple(word for word in _words if word not in STATES[_kind])
del _kind, _words
STATE_KIND = {word: kind for kind, words in STATES.items() for word in words}


def state(word, colour=None):
    """WORD (a state: running, stopped, failed ...) in its one colour; any other word as it is."""
    kind = STATE_KIND.get(str(word).strip().lower())
    return style(word, kind, colour) if kind else word


# --- what a styled text means: help pages and messages ------------------------------------------------------------
# One place for every command (helpstyle.py's help pages, main.py's and the launcher's messages): headings, commands,
# options and their values in a help; errors, warnings and notes in what sandbox-ai says on standard error.
CODES.update({"failure": "1;31", "heading": "1;4", "command": "1;36", "option": "36", "metavar": "35", "error": "31",
              "warning": "33", "note": "36", "number": "1", "label": "1"})

# "sandbox-ai net allow: ", "agent-sandbox: ": the start of a message of sandbox-ai's own; its label, if any.
MESSAGE = re.compile(r"^((?:sandbox-ai(?: [a-z][\w./-]*)*|agent-sandbox(?: [a-z][\w-]*)?|install\.sh|build_image\.sh)"
                     r":)( (warning|error|note|hint|debug):)?(?= |$)")
# What makes a message without a label an error: refused, failed, not found ... (a note says none of them).
FAILURE = re.compile(r"\b(?:errors?|fail(?:s|ed|ure)?|refus(?:e|es|ed)|cannot|can't|could not|unknown|not found|"
                     r"no such|invalid|denied|not allowed|(?:is|are) required|not running|unreadable|damaged|"
                     r"missing|no run|no start|not a|nothing named|no sandbox is running|no host [^\s;]+(?=;))\b",
                     re.IGNORECASE)  # (nothing named, no sandbox, no host NAME;: what stop, devices, hosts end with)


def message(text, colour=None, stream=None, error=False):
    """TEXT - one or more lines sandbox-ai says on standard error - with each of its own messages marked: an error
    ("sandbox-ai net: no run named 'web'", "...: error: ...") red, a warning yellow, a note's label in its colour, a
    debug line dimmed, the "sandbox-ai X:" before it in bold; any other line (a tool's own output) as it is. ERROR:
    each message without a label is an error (what ended a command). COLOUR: None decides for STREAM (standard
    error)."""
    colour = colour_enabled(stream or sys.stderr) if colour is None else colour
    if not colour or not text:
        return text
    lines = text.split("\n")
    for index, line in enumerate(lines):
        if _failed_start(line):
            return "\n".join([*(_message_line(before, error) for before in lines[:index]),
                              *_failure_block(lines[index:])])
    return "\n".join(_message_line(line, error) for line in lines)


def _message_line(line, error=False):
    found = MESSAGE.match(line)
    if not found or "\033" in line:
        return line
    prefix, label, kind = found.group(1), found.group(2) or "", found.group(3)
    rest = line[found.end():]
    if kind == "debug":
        return style(line, "muted")
    if kind in ("note", "hint"):
        return style(prefix, "label", True) + " " + style(label.strip(), "note", True) + rest
    kind = kind or ("error" if error or FAILURE.search(rest) else None)
    if kind is None:
        return style(prefix, "label", True) + rest
    return style(prefix, "label", True) + (" " if label else "") + style(label.strip() + rest, kind, True)


FAILED_START = re.compile(r"^(?:((?:sandbox-ai(?: [a-z][\w./-]*)*|agent-sandbox(?: [a-z][\w-]*)?):) |(Why: ))"
                          r"Session failed to start")


def _failed_start(line):
    return bool(FAILED_START.match(line)) and "\033" not in line


def _failure_block(lines):
    """The message of a start that failed (sessions.failed_start), from its first line on: that line - the reason -
    red and bold, the warnings below it yellow, its log line muted; what Podman said as it is."""
    found = FAILED_START.match(lines[0])
    lead = found.group(1) or found.group(2)
    mark = style(lead, "label", True) if found.group(1) else lead
    out = [mark + " " + style(lines[0][len(lead):].strip(), "failure", True)]
    for line in lines[1:]:
        if "\033" in line:
            out.append(line)
        elif line.startswith("warning: ") or re.match(r"\+\d+ more warnings in the log", line):
            out.append(style(line, "warning", True))
        elif line.startswith("Log: "):
            out.append(style(line, "muted", True))
        else:
            out.append(line)
    return out


# --- a help page ---------------------------------------------------------------------------------------------------
HEADING = re.compile(r"[A-Z][\w ,'/.()-]{0,58}:")  # "Options:", "Common Commands:", "Examples (more in ...):"
COMMAND_WORDS = re.compile(r"sandbox-ai(?: (?:[a-z][\w-]*|COMMAND|AGENT))*")  # "sandbox-ai net allow"
OPTION = re.compile(r"(?<![\w-])(--?[A-Za-z][\w-]*)")
METAVAR = re.compile(r"(?<![\w-])([A-Z][A-Z0-9_]*(?:[.:|=@,][A-Z0-9_]+)*(?:\.\.\.)?|\{[^}]*\})(?![\w])")


def _synopsis(text, colour, prog=None):
    """A command line of a help (usage, an example): the command bold, its options and placeholders in theirs. PROG
    (the page's own command, "sandbox-ai net" - "+" after it when it has subcommands): only it, and its subcommand,
    is the command of a line that starts with it; the words after are arguments."""
    name = None
    if prog:
        own = prog.rstrip("+")
        if text == own or text.startswith(own + " "):
            name = own
            if prog.endswith("+"):
                sub = re.match(r" [a-z][\w-]*(?= |$)", text[len(own):])
                name += sub.group(0) if sub else ""
    if name is None:
        found = COMMAND_WORDS.match(text)
        name = found.group(0) if found else ""
    if not name:
        return _options(text, colour, values=True)
    return style(name, "command", colour) + _options(text[len(name):], colour, values=True)


def _prog(synopsis):
    """The command of a usage line ("sandbox-ai net allow" of "sandbox-ai net allow [OPTIONS] [RUN]"), "+" after it
    when it takes a subcommand (COMMAND)."""
    found = COMMAND_WORDS.match(synopsis)
    if not found:
        return None
    words = found.group(0).split()
    own = [word for word in words if word not in ("COMMAND", "AGENT")]
    return " ".join(own) + ("+" if "COMMAND" in synopsis.split() else "")


def _options(text, colour, values=False):
    """TEXT with its option names (and with VALUES: its placeholders, "DIR", "[OPTIONS]") styled."""
    parts, last = [], 0
    pattern = re.compile(OPTION.pattern + (r"|" + METAVAR.pattern if values else ""))
    for found in pattern.finditer(text):
        parts.append(text[last:found.start()])
        kind = "option" if found.group(1) else "metavar"
        parts.append(style(found.group(0), kind, colour))
        last = found.end()
    return "".join(parts) + text[last:]


def _entry(head, section, colour, prog=None):
    """The first column of a help's two-column line, styled for what it names."""
    if head.startswith("-"):
        return _options(head, colour, values=True)
    if head.startswith("sandbox-ai"):
        return _synopsis(head, colour, prog)
    if section == "Arguments" or re.fullmatch(r"[A-Z][A-Z0-9_]*(?:[|.][A-Z0-9_]+)*", head):
        return style(head, "metavar", colour)
    if "ommand" in section or section in ("Agents", "Targets"):
        return re.sub(r"[a-z][\w-]*", lambda name: style(name.group(0), "command", colour), head)
    return head


def help_page(text, colour=None, stream=None):
    """A help page (helpstyle.py lays them out) coloured for a terminal: the headings ("Usage:", "Options:" ...), the
    command, the options and their placeholders, the commands of a list, the examples' command lines. Only colour is
    added: without it (COLOUR False, or None and STREAM - standard output - no terminal) TEXT comes back as it is."""
    colour = colour_enabled(stream or sys.stdout) if colour is None else colour
    if not colour or not text:
        return text
    out, section, in_usage, prog, synopsis_at = [], "", False, None, None
    for line in text.split("\n"):
        if not line.strip():
            in_usage = False
            out.append(line)
            continue
        usage = re.match(r"(Usage:)(\s+)(.*)", line)
        if usage:
            in_usage, section = True, "Usage"
            prog = prog or _prog(usage.group(3))
            out.append(style(usage.group(1), "heading", True) + usage.group(2) + _synopsis(usage.group(3), True, prog))
            continue
        if in_usage:
            lead = line[:len(line) - len(line.lstrip())]
            out.append(lead + _synopsis(line.lstrip(), True, prog))
            continue
        if HEADING.fullmatch(line):
            section = line[:-1]
            out.append(style(line, "heading", True))
            continue
        hint = re.match(r"(Run ')([^']+)(' .*)", line)
        if hint:
            out.append(hint.group(1) + style(hint.group(2), "command", True) + hint.group(3))
            continue
        entry = re.match(r"(  )(\S.*?)((?:\s{2,}\S.*)?)$", line)
        if entry and not line.startswith("   "):
            synopsis_at = 2 if entry.group(2).startswith("sandbox-ai") else None
            out.append(entry.group(1) + _entry(entry.group(2), section, True, prog) + entry.group(3))
            continue
        more = re.match(r"( +)([\[(|].*?)((?:\s{2,}\S.*)?)$", line)
        if synopsis_at is not None and more and len(more.group(1)) > synopsis_at:  # a synopsis, continued
            out.append(more.group(1) + _options(more.group(2), True, values=True) + more.group(3))
            continue
        out.append(line)
    return "\n".join(out)


def fields(items, out=print, indent=2, colour=None, key_style="bold"):
    """Like pairs() - one item's KEY  value lines, the keys aligned - with each value wrapped at the terminal's width,
    its rest indented under the value. A KEY of "" continues the field above (a second line of its own)."""
    colour = colour_enabled() if colour is None else colour
    items = [(str(k), str(v)) for k, v in items]
    if not items:
        return
    key_width = max(visible_len(k) for k, _ in items)
    room = max(20, width() - indent - key_width - 2)
    for key, value in items:
        lead = " " * indent + (style(key, key_style, colour) if key else "") + " " * (key_width - visible_len(key) + 2)
        rest = wrap(value, room)
        out((lead + rest[0]).rstrip())
        for more in rest[1:]:
            out(" " * (indent + key_width + 2) + more)


def size_text(count):
    """COUNT bytes as people read them: "104 B", "12.0 KiB", "3.4 MiB", "1.2 GiB"; "-" when it is none."""
    if not isinstance(count, (int, float)) or isinstance(count, bool) or count < 0:
        return "-"
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if count < 1024 or unit == "TiB":
            return f"{int(count)} B" if unit == "B" else f"{count:.1f} {unit}"
        count /= 1024
    return "-"


def local_time(value):
    """An ISO time (UTC) in this machine's time zone, to the minute ("2026-12-30 14:05"); "-" when it is none."""
    seconds = utc_seconds(value)
    return "-" if seconds is None else time.strftime("%Y-%m-%d %H:%M", time.localtime(seconds))


def wrapped_grid(headers, rows, wrapped=(), right=(), out=print, indent=2, empty="(none)", colour=None, floor=12):
    """Like grid(), for a table with more than one long text column: the columns whose index is in WRAPPED (and the
    last one) are narrowed - the widest first, none below its header, its longest word or FLOOR - until a row fits
    the terminal, each of their cells wrapped within its column and the row's further lines under it. A table that
    fits is one line per row, as grid() lays it out. Cells may already carry colour codes (a single word: a state)."""
    colour = colour_enabled() if colour is None else colour
    pad = " " * indent
    count = len(headers)
    rows = [[str(cell) for cell in row][:count] + [""] * (count - len(row)) for row in rows]
    if not rows:
        out(f"{pad}{style(empty, 'muted', colour)}")
        return
    widths, narrow = _narrowed(headers, rows, wrapped, indent, floor)
    right = set(right)

    def pieces(text, index):
        if index not in narrow:
            return [text]
        kept = re.sub(r"(\d) ((?:[KMGT]i)?B\b)", "\\1\0\\2", text)  # (a size is never split over two lines)
        return [part.replace("\0", " ") for part in wrap(kept, widths[index])] or [""]

    def line(cells, kind=None):
        parts = [pieces(cell, index) for index, cell in enumerate(cells)]
        for number in range(max(len(part) for part in parts)):
            texts = []
            for index, part in enumerate(parts):
                text = part[number] if number < len(part) else ""
                gap = " " * max(0, widths[index] - visible_len(text))
                texts.append(gap + text if index in right else text + gap)
            shown = "  ".join(texts).rstrip()
            out(pad + (style(shown, kind, colour) if kind else shown))
    line(list(headers), "bold")
    for row in rows:
        line(row)


def _narrowed(headers, rows, wrapped, indent, floor):
    """(the widths of wrapped_grid's columns, the indexes of those that wrap)."""
    count = len(headers)
    every = [list(headers)] + rows
    widths = [max(visible_len(row[index]) for row in every) for index in range(count)]
    narrow = set(wrapped) | {count - 1}
    least = {index: max([visible_len(headers[index]), min(floor, widths[index])]
                        + [visible_len(word) for row in rows for word in row[index].split(" ")]) for index in narrow}
    room = width() - indent
    while sum(widths) + 2 * (count - 1) > room:
        candidates = [index for index in narrow if widths[index] > least[index]]
        if not candidates:
            break
        widths[max(candidates, key=lambda index: widths[index])] -= 1
    return widths, narrow


# --- what sandbox-ai says on a terminal, fitted to its width (cli review R1, 2026-12-30) ---------------------------
LIST_MARK = re.compile(r"^(\s+)(\d{1,2}\. |-> |[a-h]\) )")  # "  1. ", "     -> ", "        a) " of a fix plan
CODE = re.compile(r"\033\[[0-9;]*m")


def stream_columns(stream):
    """The width of the terminal STREAM writes to (COLUMNS first, as width()); None when it is no terminal."""
    try:
        if not stream.isatty():
            return None
        if os.environ.get("COLUMNS", "").isdigit() and int(os.environ["COLUMNS"]) > 0:
            return max(40, int(os.environ["COLUMNS"]))
        columns = os.get_terminal_size(stream.fileno()).columns
        return max(40, columns) if columns > 0 else None  # (a terminal that says no size: as it is)
    except (AttributeError, OSError, ValueError):
        return None


def fitted(text, room, own=False):
    """TEXT - one of sandbox-ai's own messages on a terminal ("sandbox-ai logs: ...", "agent-sandbox: ..."), its
    colour codes in it or not - with each of its lines wider than ROOM wrapped at spaces: a line at the margin with
    its rest indented by 2, a line of a list ("  1. ", "     -> ", "        a) ") under its text. A line that starts
    with spaces otherwise (a command to copy, a tool's output quoted) and a text that is no message of sandbox-ai's
    own (a tool's output) stay as they are; so does everything when ROOM is None (no terminal). OWN: TEXT is
    sandbox-ai's own though it starts otherwise (the lines of a fix plan, printed below its message). A question that
    waits for its answer on the same line (it ends with a space: "... [Y/n] ") stays one line: what answers it reads
    it whole."""
    if not room or not isinstance(text, str) or text.endswith(" ") or \
            not (own or MESSAGE.match(CODE.sub("", text))):
        return text
    lines = []
    for line in text.split("\n"):
        bare = CODE.sub("", line)
        if visible_len(line) <= room:
            lines.append(line)
            continue
        found = LIST_MARK.match(bare)
        if found:
            lead = len(found.group(0))
            cut = _visible_index(line, lead)
            head, rest, hang = line[:cut], line[cut:], lead
        elif bare[:1].isspace() or not bare.strip():
            lines.append(line)
            continue
        else:
            head, rest, hang = "", line, 2
        parts = wrap(rest, max(20, room - hang))
        lines += _coloured_on([head + parts[0], *(" " * hang + part for part in parts[1:])])
    return "\n".join(lines)


def _coloured_on(pieces):
    """PIECES (the lines one coloured line was broken into) with a colour open at a break closed at the end of its
    line and opened again after the next one's indent - an error stays red on its second line (cli review R2)."""
    active, shown = "", []
    for piece in pieces:
        lead = len(piece) - len(piece.lstrip(" "))
        body = piece if not active else piece[:lead] + active + piece[lead:]
        codes = CODE.findall(piece)
        if codes:
            active = "" if codes[-1] == "\033[0m" else codes[-1]
        shown.append(body + ("\033[0m" if active and not body.endswith("\033[0m") else ""))
    return shown


def _visible_index(text, count):
    """The index in TEXT after its first COUNT visible characters (colour codes skipped)."""
    seen, index = 0, 0
    while index < len(text) and seen < count:
        found = CODE.match(text, index)
        if found:
            index = found.end()
            continue
        seen, index = seen + 1, index + 1
    return index


def fit_columns(headers, rows, optional, indent=0, last=20, blank_first=False):
    """(HEADERS, ROWS) of a table without the columns it can do without where the terminal is too narrow for all:
    those of OPTIONAL (column indexes, the first given the first left out) are left out one by one until the columns
    before the last one leave it LAST characters at least (table() wraps or cuts it there). BLANK_FIRST: a column
    that says nothing in any row ("-" or empty) goes before them. Everything as it is when it fits."""
    keep = list(range(len(headers)))
    rows = [[str(cell) for cell in row] for row in rows]
    if blank_first:
        blank = [index for index in keep[:-1] if rows and all(CODE.sub("", row[index]).strip() in ("", "-")
                                                              for row in rows)]
        optional = [*blank, *(index for index in optional if index not in blank)]

    def lead(columns):
        return sum(max([visible_len(str(headers[i]))] + [visible_len(row[i]) for row in rows]) for i in columns[:-1]) \
            + 2 * (len(columns) - 1)
    for index in optional:
        if indent + lead(keep) + last <= width():
            break
        if index in keep[:-1]:
            keep.remove(index)
    return [headers[i] for i in keep], [[row[i] for i in keep] for row in rows]

ANSI_CODE = re.compile(r"\033\[[0-9;]*m")


def folded(text, room):
    """TEXT - what sandbox-ai says on standard error, coloured (message()) or not - with each of its own messages
    ("sandbox-ai X: ...", MESSAGE) wider than ROOM broken at its spaces, the rest indented by 2, each piece keeping
    its colour (a terminal's error, never wider than it); any other line (a tool's own output, one with a carriage
    return) as it is."""
    if not text or room < 20:
        return text
    lines = text.split("\n")
    for index, line in enumerate(lines):
        if visible_len(line) <= room or "\r" in line or not MESSAGE.match(ANSI_CODE.sub("", line)):
            continue
        lines[index] = "\n".join(fit(line, room))
    return "\n".join(lines)


def fit(line, room=None):
    """LINE (one line of prose, coloured or not) within ROOM columns (default: the terminal's width): as it is when it
    fits, else broken at its spaces into lines, each further one indented by 2 more than LINE is, a colour open at a
    break closed there and opened again on the next line. A list of lines."""
    room = width() if room is None else room
    if visible_len(line) <= room or room < 20:
        return [line]
    indent = len(line) - len(line.lstrip(" "))
    first, *rest = wrap(line[indent:], room - indent)
    pieces = [" " * indent + first,
              *(" " * (indent + 2) + more for more in wrap(" ".join(rest), room - indent - 2))] if rest else [line]
    active, shown = "", []
    for piece in pieces:
        body = piece if not active else piece[:len(piece) - len(piece.lstrip(" "))] + active + piece.lstrip(" ")
        codes = ANSI_CODE.findall(piece)
        if codes:
            active = "" if codes[-1] == "\033[0m" else codes[-1]
        shown.append(body + ("\033[0m" if active else ""))
    return shown


ZONED_TIME = re.compile(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(?:\.\d+)?(Z|[+-]\d{2}:?\d{2})?$")


def zoned_local_time(value):
    """An ISO time with its zone ("2026-11-09T13:05:00.123456789+01:00", "...Z"; none: UTC) in this machine's time
    zone, to the minute ("2026-11-09 13:05"); a text that is no such time as it is, "-" for none."""
    found = ZONED_TIME.match(value.strip()) if isinstance(value, str) else None
    if not found:
        return "-" if value in (None, "") else str(value)
    zone = found.group(3) or "Z"
    offset = 0 if zone == "Z" else (1 if zone[0] == "+" else -1) * (int(zone[1:3]) * 3600 + int(zone[-2:]) * 60)
    seconds = utc_seconds(f"{found.group(1)}T{found.group(2)}Z")
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(seconds - offset))
