"""Fixes only their human can run - root's (sudo: a package, catatonit, sshfs, `modprobe tun`, the user's IDs, a udev
rule) or a program's own (podman machine start) - run right from the app (user 2026-12-25: "Wir wollen immer direkt
aus der App eine Lösung haben!"), never shown as a command to copy: in a terminal tab of the app on the host the fix is
for, where sudo asks for its password (the app never sees it), as the host update with sudo already does.

- runnable(item): whether a fix of a plan or of the doctor has commands to run so (manual or not sandbox-ai's own).
- run(parent, sai, host, commands, title, ended, ask): asked once (the commands named; ask=False: the human pressed
  the fix's own button), then SandboxAI.host_commands_terminal in the window's terminal tab; ENDED(status) at its end.
"""
from __future__ import annotations

import shlex

from . import applog
from .files import printable, printable_text
from .i18n import tr

LOCAL = "local"


def runnable(item):
    """Whether the fix ITEM ({commands, verdict, ...}) has commands a terminal can run (a list of word lists)."""
    commands = item.get("commands") if isinstance(item, dict) else None
    return bool(commands) and all(isinstance(command, list) and command and all(isinstance(word, str) for word in command)
                                  for command in commands) and item.get("verdict") != "refused"


def script_text(commands):
    return " && ".join(shlex.join(command) for command in commands)


def run(parent, sai, host, commands, title, ended=None, ask=True, what=""):
    """COMMANDS on HOST in a terminal tab of the app (TITLE), after one question when ASK (WHAT: what it fixes); ENDED
    (status) when it ends. True when it runs."""
    from . import widgets
    host = host or LOCAL
    where = tr("this computer") if host == LOCAL else printable(host)
    runs = tr("It runs in a terminal on this computer; sudo asks for your password there.") if host == LOCAL else \
        tr("It runs in a terminal on {host}; sudo asks for your password there.", host=printable(host))
    if ask and not widgets.confirm(parent, title, "\n".join(line for line in (printable_text(what), runs) if line),
                                   tr("Run in a terminal"), details=script_text(commands)):
        return False
    try:
        argv = sai.host_commands_terminal(host, commands)
    except (OSError, ValueError) as exc:
        widgets.warn(parent, title, printable_text(exc))
        return False
    from .update_offer import window_of  # (also from a dialog of the window)
    in_terminal = getattr(window_of(parent), "in_terminal", None)
    if not callable(in_terminal):
        widgets.warn(parent, title, tr("No terminal to run it in: {command}", command=script_text(commands)))
        return False
    applog.log("INFO", "root_fix", f"{printable(title)}: runs in a terminal on {host}: {script_text(commands)[:500]}")
    return bool(in_terminal(argv, f"{where}: {title}", embedded=True, ended=ended))


def offered_for(parent, sai, host, error, title, then=None):
    """ERROR (a refusal of the launcher, raised in this process: a folder it cannot make here) with a fix of root's -
    sudo, its commands shown - run in a terminal tab on HOST after one question, and THEN once it ended well. True
    when it was offered (the human answers it), False when ERROR carries none: say ERROR then (dead-end round R02:
    "Not created: ... not writable for you" was all a workspace below a folder of root's got)."""
    found = [item for item in getattr(error, "fixes", None) or [] if isinstance(item, dict) and runnable(item)
             and item.get("verdict") == "manual" and any(command[:1] == ["sudo"] for command in item["commands"])]
    if not found:
        return False

    def ended(status):
        if status == 0 and then is not None:
            then()
    commands = [command for item in found for command in item["commands"]]
    run(parent, sai, host, commands, title, ended=ended, what=printable_text(str(error)).split("\n")[0])
    return True


def problem_action(page, sai, host, item, then=None):
    """(label, callable) of a start's problem row (prerequisites) for the manual fix ITEM: its commands run in a
    terminal tab on HOST (the button is the choice: no second question; sudo asks there), and once they ended well
    THEN (the start again, which checks what it lacks anew)."""
    def ended(status):
        if status == 0 and then is not None:
            then()

    def act():
        title = printable(item.get("missing") or item.get("title") or tr("Fix"))[:80]
        run(page, sai, host, item["commands"], title, ended=ended, ask=False)
    return tr("Run in a terminal…"), act
