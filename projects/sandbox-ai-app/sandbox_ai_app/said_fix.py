"""The launcher's "What fixes it (copy these lines)" is never shown as it is (dead-end audit r4 P1; the user: "Wir
wollen immer direkt aus der App eine Lösung haben!"): the one reader of that block for the whole app.

A command of sandbox-ai that is refused for something a few commands fix (no Podman, an image to build, an MCP server
to add: sandbox/fixes.py refusal, doctor) ends its words with

    What fixes it (copy these lines), then run it again:
      sudo apt install -y podman
    Or run it again with --fix: ...

Every result of a command is read here once (backend's call: note - the block's commands, the host the command ran on),
and everything that shows a command's words asks here what they carry (found): widgets.inform's warning has "Run in a
terminal…" beside OK, a page's notice (widgets.NoticeLabel, set_notice, notice_about, the text window) that button
beside it, a short notice becomes the warning with it. The words themselves are shown without the block (shown): the
refusal, then what the button does. Pressed, the commands run in a terminal tab of the app on the host the command ran
on - root's lines (sudo, brew, podman: sudo asks for its password there) as one script, sandbox-ai's own each as that
host's sandbox-ai runs it - and then what was refused runs again (again.py; a notice: its page's read).

Only root's lines and sandbox-ai's own are run, each a short line of plain words (as the web UI's reader of the same
block: webui said_fix); anything else is shown without a button. A text cut or put on one line by its page (the last
300 characters of the error output) is still recognised by what the command's result said (NOTED).
"""
from __future__ import annotations

import re
import shlex

from . import applog
from .files import printable, printable_text
from .i18n import tr

LOCAL = "local"
MARK = "(copy these lines)"
HEAD = re.compile(r"What fixes it \(copy these lines\)[^:\n]*:")
BLOCK = re.compile(r"^[^\n]*?What fixes it \(copy these lines\)[^\n]*:[ \t]*\n((?:[ \t]+\S[^\n]*(?:\n|$))+)", re.M)
THERE = re.compile(r"on ([A-Za-z0-9][A-Za-z0-9_.-]{0,63}): ")
# (what the launcher says below the block: the option that does the same without asking - the button does it here)
OR_LINE = re.compile(r"^[ \t]*Or [^\n]{1,80}(?: with --[a-z-]+: sandbox-ai does it first, without asking\.| on a "
                     r"terminal: sandbox-ai asks there, then does it\.)[ \t]*(?:\n|$)", re.M)
ROOT_WORDS = ("sudo", "brew", "podman")
OWN = "sandbox-ai"
NOTED = {}  # {the block's first command line: Fix}, the newest last
NOTED_KEPT = 32
SEEN = []  # tests: (title, Fix or None) of every message whose words carried a block (widgets.inform)


class Fix:
    """What a block says to run: COMMANDS ([[word, ...]]) on HOST (None: the host the page that shows it works on)."""

    def __init__(self, commands, host=None):
        self.commands, self.host = [list(command) for command in commands], host

    def lines(self):
        return [shlex.join(command) for command in self.commands]


def runnable(commands):
    """Whether COMMANDS are what a terminal of the app may run for a block: at most 8, each root's (ROOT_WORDS) or
    sandbox-ai's own, of printable words."""
    return bool(commands) and len(commands) <= 8 and all(
        len(command) > 1 and command[0] in (*ROOT_WORDS, OWN) and len(command) <= 64
        and all(word and len(word) <= 1000 and word == printable(word) and not re.search(r"[\0\n\r]", word)
                for word in command) for command in commands)


def parse(text):
    """Fix of the block in TEXT (its host: the one its root lines name, "on NAME: sudo ..."), or None."""
    found = BLOCK.search(str(text or ""))
    if not found:
        return None
    commands, host = [], None
    for line in found[1].splitlines():
        line = line.strip()
        named = THERE.match(line)
        if named:
            host, line = named[1], line[named.end():]
        try:
            commands.append(shlex.split(line))
        except ValueError:
            return None
    return Fix(commands, host) if runnable(commands) else None


def note(result, host=None):
    """RESULT ((status, out, err) of a command that ran on HOST) read for a block: kept (NOTED), so a page that shows
    only a part of its words still offers the fix. Returns RESULT."""
    try:
        if isinstance(result, tuple) and len(result) == 3 and result[0] != 0:
            said = f"{result[2] or ''}\n{result[1] or ''}"
            if MARK in said:
                fix = parse(said)
                if fix is not None:
                    fix.host = fix.host or host or LOCAL
                    key = fix.lines()[0]
                    NOTED.pop(key, None)
                    NOTED[key] = fix
                    while len(NOTED) > NOTED_KEPT:
                        NOTED.pop(next(iter(NOTED)))
    except Exception as _exc:  # noqa: BLE001 - a reader never changes a command's outcome
        applog.swallowed("said_fix", "note: the result is not read", _exc)
    return result


def carries(text):
    """Whether TEXT has the block's words at all (cheap: asked for every text a label gets)."""
    return MARK in str(text or "")


def found(text, ran_on=None):
    """Fix of what TEXT carries - its block, or the words of a block a command's result had lately (a text cut or
    put on one line) - on RAN_ON where the block names no host; None: no block, or nothing a terminal may run."""
    said = str(text or "")
    if MARK not in said:
        return None
    fix = parse(said)
    if fix is None:
        flat = " ".join(said.split())
        fix = next((noted for key, noted in reversed(list(NOTED.items())) if key in flat), None)
    if fix is None:
        return None
    return Fix(fix.commands, fix.host or ran_on)


def shown(text):
    """TEXT without the block (its head line, its commands, the launcher's "Or ... with --fix"): what is said beside
    the button that runs them. TEXT itself when it carries none."""
    said = str(text or "")
    if MARK not in said:
        return text
    fix = found(said)
    if BLOCK.search(said) is not None:
        said = BLOCK.sub("", said)  # (every block: a summary of several failures carries one per failure)
    else:  # (cut or on one line: the head, and the commands a result named)
        said = HEAD.sub("", said)
        for line in (fix.lines() if fix is not None else ()):
            said = said.replace(line, "")
    said = OR_LINE.sub("", said)
    return "\n".join(line.rstrip() for line in said.splitlines() if line.strip()).strip() if "\n" in said \
        else " ".join(said.split())


def block_text(fix):
    """FIX as the launcher's block: what a text carries on after its own words (block_after)."""
    return "What fixes it (copy these lines):\n" + "\n".join("  " + (f"on {fix.host}: " if fix.host and fix.host != LOCAL
                                                                 else "") + line for line in fix.lines())


def inside(said, limit=None):
    """What a command SAID (a text, an exception) as the words that go INTO another text - between brackets, into a
    sentence: without the block, whose last line a closing bracket would become a part of (audit r6 F1: `sudo
    modprobe 'tun)'`); at most LIMIT characters (negative: its end). The block follows the whole text: block_after."""
    words = printable_text(shown(str(said)) if said is not None else "")
    return words if limit is None else words[limit:] if limit < 0 else words[:limit]


def block_after(said):
    """The block SAID carries, on lines of its own, to add after the text its words were put into (inside); ""
    when it carries none a terminal may run."""
    fix = found(str(said)) if said is not None and MARK in str(said) else None
    return "\n" + block_text(fix) if fix is not None else ""


def ending(said, fallback=""):
    """The last line of what a command SAID - what a caller keeps of a failure - unless it carries a block: then
    its words whole and the block after them (audit r6 F2: the last line of a block is a command, "Not read:   sudo
    modprobe tun", the reason gone and nothing to press). FALLBACK for nothing said."""
    text = str(said or "").strip()
    if not text:
        return fallback
    if MARK in text and found(text) is not None:
        return inside(text) + block_after(text)
    return text.splitlines()[-1]


def bracketed(said, limit=None):
    """" (what a command SAID)" for the end of a line - "HOST: no answer (…)" - with its block after the bracket;
    "" for nothing said."""
    words = inside(said, limit)
    return (f" ({words})" if words else "") + block_after(said)


def host_for(fix, widget=None, ran_on=None):
    """The host FIX runs on: the one it names, else RAN_ON, else the one WIDGET's page works on."""
    if fix.host:
        return fix.host
    from . import unlock_offer
    return ran_on or unlock_offer.host_of(widget) or LOCAL


def label(host):
    """The button's words."""
    return tr("Run in a terminal…") if host in (None, "", LOCAL) else \
        tr("Run in a terminal on {host}…", host=printable(host))


def listed(fix, host):
    """What the fix does, for the warning that has its button: where, and its commands."""
    from .live_fixes import place
    return tr("What fixes it {place}:", place=place(host or LOCAL)) + "\n" + "\n".join(
        "  " + printable(line) for line in fix.lines())


def steps(commands):
    """COMMANDS as what runs one after the other in a terminal: ("root", [commands in a row]) or ("own", command)."""
    found_ = []
    for command in commands:
        if command[0] == OWN:
            found_.append(("own", command))
        elif found_ and found_[-1][0] == "root":
            found_[-1][1].append(command)
        else:
            found_.append(("root", [command]))
    return found_


def run(parent, sai, host, fix, then=None, ask=False, said=""):
    """FIX's commands on HOST in terminal tabs of the app, one after the other while each ends well, then THEN (what
    was refused, again). ASK: asked once first, the commands named (a notice's button: its words do not show them).
    True when it runs."""
    from . import widgets
    from .update_offer import window_of
    host = host or LOCAL
    title = tr("What fixes it")
    if not runnable(fix.commands):
        return False
    if ask and not widgets.confirm(parent, title, "\n\n".join(part for part in (printable_text(shown(said)),
                                                                             listed(fix, host)) if part),
                                   tr("Run in a terminal")):
        return False
    window = window_of(parent)
    in_terminal = getattr(window, "in_terminal", None)
    if not callable(in_terminal):
        widgets.warn(parent, title, tr("No terminal could be opened here.") + "\n" + listed(fix, host))
        return False
    left = steps(fix.commands)
    where = tr("this computer") if host == LOCAL else printable(host)

    def go():
        if not left:
            applog.log("INFO", "said_fix", f"what fixes it on {printable(host)} is done")
            if then is not None:
                then()
            return
        kind, what = left.pop(0)
        try:
            argv = sai.host_commands_terminal(host, what) if kind == "root" else \
                sai.command(*what[1:]) if host == LOCAL else sai.host_terminal(host, *what[1:])
        except (OSError, ValueError) as exc:
            widgets.warn(parent, title, printable_text(exc))
            return
        words = shlex.join(what) if kind == "own" else " && ".join(shlex.join(command) for command in what)
        applog.log("INFO", "said_fix", f"runs in a terminal on {printable(host)}: {words[:500]}")

        def ended(status):
            if status == 0:
                go()
            else:
                widgets.warn(parent, title, tr("Not fixed: {what}", what=printable(words)[:300]) + "\n"
                             + tr("exit status {status}", status=status), modal=False)
        if not in_terminal(list(argv), f"{where}: {printable(words)[:60]}", embedded=True, ended=ended):
            widgets.warn(parent, title, tr("No terminal could be opened here."))
    go()
    return True


def box_button(box, parent, fix, then=None, ran_on=None):
    """"Run in a terminal…" in BOX (a warning whose words carried the block FIX is of - widgets.inform): it runs the
    commands on the host the command ran on, then THEN (what failed). The button, or None."""
    from PySide6.QtWidgets import QMessageBox
    from . import unlock_offer
    sai = unlock_offer.sai_of(parent)
    if sai is None:
        return None
    host = host_for(fix, parent, ran_on)
    button = box.addButton(label(host), QMessageBox.ButtonRole.AcceptRole)
    button.setObjectName("said_fix_button")
    button.clicked.connect(lambda *_: run(parent, sai, host, fix, then))
    return button
