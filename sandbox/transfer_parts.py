#!/usr/bin/env python3
"""What a session's start names that lies beside its state, brought to the host it is copied or moved to before
anything is checked or sent there (session_state.py, sessions.py): its kits. Its secrets' store there, opened
before anything is sent (store_open). And its start there, said as it goes.

A kit of yours (--kit NAME) is packed where the session is - this machine, or the source host of a relay: `sandbox-ai
kits pack NAME --json` - and given to the target as the standard input of `sandbox-ai kits receive --json` there (two
commands of this machine; the hosts need not know each other, nothing is kept here). The target checks it as data and
never replaces a kit of that name it has: one with other content stays as it is and is said. A built-in kit is every
sandbox-ai's own; a host whose sandbox-ai knows no `kits receive` is said with what updates it - the copy goes on,
and the start's own plan there offers the kit as before.

Standard library only."""
import json
import re
import sys
import time

SECONDS = 120
START_SECONDS = 900   # the start on the host: its image is built there first when it is missing
SAID_INTERVAL = 1.0   # seconds between two lines passed on of what the host says while it starts


def store_open(s, host, options, run, out, command, terminal=None, call=None, move=False):
    """Whether the secrets a start of OPTIONS names can be read on HOST: True when it names none, when HOST's store
    is open, or when nothing could be read (the check there has the last word). A locked store (encrypted with that
    host's primary password; `secrets status --json` there) is unlocked there on a terminal - its password typed
    here, into that host (`secrets unlock` over hosts.argv with a terminal) - and looked at again; without one, or
    when it stays locked: said with that host's unlock command, False - nothing is sent, nothing is paused.
    (Live 2026-12-25: found out by the start there, after everything was sent and kept.)"""
    import subprocess
    hosts = s.hosts()
    shown = s.launcher().printable

    def locked():
        status, said, _ = run(host, ["secrets", "status", "--json"], timeout=60)
        state = json.loads(said) if status == 0 else None
        return isinstance(state, dict) and state.get("locked") is True
    try:
        named = hosts.missing_secrets(host, list(options), here=[], there=[], via=run)
        if not named or not locked():
            return True
    except Exception:  # noqa: BLE001 - not answered or not read: the start there says what it lacks
        return True
    names = ", ".join(sorted({str(secret) for secret, _, _ in named}))[:200]
    there = shown(host)
    if terminal is None:
        terminal = s.launcher().FIXES.on_terminal()
    if terminal:
        out(f"sandbox-ai session {command}: the secrets on {there} are locked and its start names {shown(names)}: "
            f"its primary password is asked now (typed here, into {there})")
        try:
            (call or subprocess.call)(hosts.argv(host, ["secrets", "unlock"], tty=True))
            if not locked():
                return True
        except (OSError, ValueError, RecursionError):
            pass
    unlock = "sandbox-ai secrets unlock" if host == hosts.LOCAL else f"sandbox-ai hosts run {there} -- secrets unlock"
    out(f"sandbox-ai session {command}: the secrets on {there} are locked (encrypted with its primary password) and "
        f"its start names {shown(names)}: {unlock} - nothing was sent" + ("; nothing was stopped" if move else ""))
    return False


def update_there(s, host, message, command, fix=False, hooks=None):
    """The sandbox-ai on HOST, which is too old for this copy or move (MESSAGE: the refusal, said first), updated
    there and then - the host's own signed update, `sandbox-ai hosts update HOST` -: asked once on a terminal, done
    without asking with FIX (--fix). True: updated - the caller looks again and goes on. ValueError: declined, no
    terminal and no --fix, or the update failed - MESSAGE with the command and the option that does it. HOOKS:
    {"terminal", "read", "run_command"} of hosts.fix_there, for tests. (User rule 2026-12-25: never a refusal that
    only names a command; before: "update it (sandbox-ai hosts update HOST), then copy it again".)"""
    there = s.launcher().printable(host)
    update = s.launcher().FIXES.fix("host", f"update-{host}", f"on {there}: its sandbox-ai is older than this copy "
                                    "needs", f"update sandbox-ai on {there} (its own signed update)",
                                    [["sandbox-ai", "hosts", "update", host]], duration="a minute or two")
    return bool(s.hosts().fix_there(host, message, [update], fix=fix, again=f"{command} it again", **(hooks or {})))


def kit_names(options):
    """The kits OPTIONS (a start's canonical options) name with --kit, each once, in their order."""
    found, index = [], 0
    options = [str(value) for value in options]
    while index < len(options):
        name, equals, value = options[index].partition("=")
        if name == "--kit":
            if not equals:
                index += 1
                value = options[index] if index < len(options) else ""
            if value and value not in found:
                found.append(value)
        index += 1
    return found


def document(stdout):
    try:
        found = json.loads(stdout)
    except (TypeError, ValueError, RecursionError):
        return None
    return found if isinstance(found, dict) else None


def send_kits(source, target, options, run, out, command, shown=str, offer=None, older=None):
    """Each kit OPTIONS name, packed on SOURCE (a host, or "local") and received on TARGET; said by OUT in a line
    each. The names that are on TARGET now. Never ends the copy: what could not be brought is said, and the start's
    plan there has the last word. OFFER(host, message) -> True once TARGET's sandbox-ai, too old for a kit, was
    updated (hosts.update_offered): the kit is sent again (r8 C8-4). OLDER(host, status, stdout, stderr): whether that
    answer is a sandbox-ai's older than this one (hosts.too_old_there: its version, never the words alone)."""
    older_there = older or (lambda *answer: False)
    there, brought = shown(target), []
    for name in kit_names(options):
        try:
            status, stdout, _ = run(source, ["kits", "pack", name, "--json"], timeout=SECONDS)
        except (OSError, ValueError):
            continue
        packed = document(stdout) if status == 0 else None
        if packed is None or packed.get("builtin") or not isinstance(packed.get("files"), list):
            continue  # (a built-in kit, none of that name there, an older sandbox-ai: nothing to send)
        for again in (True, False):
            try:
                status, stdout, stderr = run(target, ["kits", "receive", "--json"], input=json.dumps(packed),
                                             timeout=SECONDS)
            except (OSError, ValueError) as exc:
                status, stdout, stderr = 1, "", str(exc)
            older = older_there(target, status, stdout, stderr)  # (its version: weekly review 2026-12-27, B2)
            if not (again and offer and older and
                    offer(target, f"{there}: its sandbox-ai is too old to take the kit {shown(name)}")):
                break
        answer = document(stdout) if status == 0 else None
        state = answer.get("status") if answer else None
        if state == "written":
            withheld = [path for path in packed.get("withheld") or [] if isinstance(path, str)]
            out(f"sandbox-ai session {command}: the kit {shown(name)} was copied to {there} "
                f"({len(packed['files'])} files" + (f"; {len(withheld)} with a secret-looking line left out: "
                                                    + ", ".join(shown(path) for path in withheld[:5])
                                                    if withheld else "") + ")")
            brought.append(name)
        elif state == "same":
            brought.append(name)
        elif state == "differs":
            out(f"sandbox-ai session {command}: warning: {there} has a kit {shown(name)} of its own with other "
                "content: it is kept as it is there, and the session starts with that one")
            brought.append(name)
        elif older:
            out(f"sandbox-ai session {command}: warning: the kit {shown(name)} could not be copied to {there} (its "
                f"sandbox-ai is older): sandbox-ai hosts update {there}")
        else:
            last = (f"{stderr or stdout or ''}".strip().splitlines() or [f"exit status {status}"])[-1]
            out(f"sandbox-ai session {command}: warning: the kit {shown(name)} could not be copied to {there}: "
                f"{shown(last)[:300]}")
    return brought


# --- the start there, said as it goes -----------------------------------------------------------------------------------

_via_host = None


def for_here(text, there):
    """TEXT, a line a host said, with each command of sandbox-ai's it names written as this machine types it
    (`sandbox-ai hosts run THERE -- ...`: via_host.rewritten) - its doctor, its plugins, its checkpoint are that
    host's, not this machine's (dead-end audit r4, Q13). As it is when THERE is no host's name."""
    global _via_host
    import re
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", str(there)) or "sandbox-ai " not in text or \
            f"sandbox-ai hosts run {there} " in text:
        return text
    if _via_host is None:
        import importlib.util
        from pathlib import Path
        spec = importlib.util.spec_from_file_location("sandbox_ai_via_host_for_transfer",
                                                      Path(__file__).resolve().parent / "via_host.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _via_host = loaded  # (published once it ran: another thread never sees it half loaded)
    # A command of this machine's about THERE itself (sandbox-ai hosts update THERE): typed here, never there - r8 C8-5,
    # "hosts run oldh -- hosts update oldh" updated the wrong machine
    own = re.compile(r"(?<![\w/.-])sandbox-ai hosts [a-z-]+ " + re.escape(str(there)) + r"(?![\w.-])")
    parts, at = [], 0
    for found in own.finditer(text):
        parts += [_via_host.rewritten(text[at:found.start()], there), found.group(0)]
        at = found.end()
    return "".join(parts) + _via_host.rewritten(text[at:], there)


class Said:
    """What a host says while a session starts there, passed on to standard error as it comes: "HOST: line", printable
    only (a host's words are data), at most a line every SAID_INTERVAL seconds - a build's hundreds of steps become a
    line now and then, the first one at once."""

    def __init__(self, there, shown=str, stream=None, clock=time.monotonic):
        self.there, self.shown, self.stream, self.clock, self.last = there, shown, stream, clock, None

    def line(self, text):
        text = self.shown(text).strip()
        now = self.clock()
        if not text or text.startswith('{"event"') or (self.last is not None and now - self.last < SAID_INTERVAL):
            return
        self.last = now
        stream = self.stream or sys.stderr
        try:
            stream.write(f"  {self.there}: {for_here(text[:300], self.there)}\n")
            stream.flush()
        except (OSError, ValueError):
            pass


class ImportAsk(ValueError):
    """A refusal of `session import` that a terminal can answer: KIND "name" (a session of the name VALUE is here
    already: replace it, or another name) or "workspace" (its workspace VALUE, a path of the machine it came from, is
    not here: the folder it lies in here). Its message is the refusal as scripts read it."""

    def __init__(self, message, kind, value):
        super().__init__(message)
        self.kind, self.value = kind, value


def import_asked(a, name_pattern, work, read=None, terminal=None, out=None):
    """WORK(name, maps, replace) - `session import`'s work with the options of A - and, where it is refused with an
    ImportAsk, the question `session copy` asks, on a terminal: the session's name here is taken - [r]eplace it,
    another name (typed), or cancel; its workspace is not here - the folder it lies in here (typed), or cancel.
    Then the import again (dead-end audit r4, Q8). Asked only for an archive in a file (standard input is read
    once), never with --json; declined or nobody to ask: the refusal, with its options."""
    import os
    import re
    name, maps, replace = a.new_name, list(a.map or []), a.replace
    if terminal is None:
        terminal = sys.stdin is not None and sys.stdin.isatty() and sys.stderr.isatty()
    say = out or (lambda text: print(text, file=sys.stderr))

    def typed(text):
        if read is not None:
            return read(text)
        sys.stderr.write(text)
        sys.stderr.flush()
        return sys.stdin.readline() or None
    for _ in range(8):
        try:
            return work(name, maps, replace)
        except ImportAsk as exc:
            if not terminal or a.file == "-" or getattr(a, "json", False):
                raise
            # (the archive's words are untrusted: nothing of them reaches the terminal unprintable)
            shown = "".join(ch if ch.isprintable() else "?" for ch in str(exc.value))[:300]
            if exc.kind == "name":
                said = typed(f"sandbox-ai session import: there is a session {shown} here already. [r]eplace it "
                             "(deleted first, its HOME too), another name for this one (type it), or [c]ancel (Enter): ")
                said = "" if said is None else str(said).strip()
                if said.lower() in ("", "c", "cancel", "n", "no"):
                    raise
                if said.lower() in ("r", "replace"):
                    replace = True
                elif re.fullmatch(name_pattern, said):
                    name = said
                else:
                    say(f"sandbox-ai session import: {said[:60]!r} is no session name")
            else:
                said = typed(f"sandbox-ai session import: its workspace {shown} is not on this machine. The "
                             "folder it lies in here (Enter: cancel): ")
                said = "" if said is None else str(said).strip()
                if not said:
                    raise
                folder = os.path.abspath(os.path.expanduser(said))
                if os.path.isdir(folder):
                    maps = [*maps, f"{exc.value}={folder}"]
                else:
                    say(f"sandbox-ai session import: {folder[:300]!r} is no folder here")
    raise ValueError("nothing was imported: no answer")


def unreached(hosts, there, status, stderr, late="did not answer in time"):
    """(what happened, what to do) in words for a host THERE whose command ended with STATUS 124, 126, 127 or 255:
    it did not answer in time, has no sandbox-ai (126/127 with the shell's "not found" - it was reached: said so,
    with the install; dead-end audit r4, Q5), or was not reached over SSH."""
    if status == 124:
        return f"{there} {late}", f"check the connection: sandbox-ai hosts test {there}"
    if getattr(hosts, "not_installed", lambda *a: False)(status, stderr or ""):
        return (f"sandbox-ai is not installed on {there} (exit status {status})",
                f"install it there: sandbox-ai hosts install {there}")
    return f"{there} was not reached over SSH (exit status {status})", f"check the connection: sandbox-ai hosts test {there}"


def start_there(hosts, host, name, run, there, shown=str):
    """(exit status, stdout, stderr) of `session resume NAME` on HOST - with what it says passed on while it works
    (Said) when RUN is sandbox-ai's own way to a host (hosts.run; a caller's own RUN - a test, the app's - is called
    as it is)."""
    words = ["session", "resume", name]
    lines = getattr(hosts, "run_lines", None)
    if run in (getattr(hosts, "run", None), getattr(hosts, "run_reached", 0)) and callable(lines):
        return lines(host, words, Said(there, shown).line, timeout=START_SECONDS)
    return run(host, words, timeout=START_SECONDS)


def mcp_folder_given(s, host, there, command, said, run, fix=False):
    """The host's refusal of a state (SAID: its last lines) because an MCP server's own definition there mounts a
    folder that is not there (transfer_parts.advice): that server given the project of the start that uses it
    there (mcp set NAME --mount TARGET=workspace, over RUN) - asked once on a terminal, without asking with --fix.
    True: given, the check runs again; False: no such refusal; ValueError: declined or nobody to ask - the refusal
    with the command for here (r8 C8-11)."""
    found = re.search(r"MCP server ([A-Za-z0-9_-]{1,32}): --mount (/[^=\s]*)=", " ".join(said))
    if not found:
        return False
    server, target = found.groups()
    words = ["mcp", "set", server, "--mount", f"{target}=workspace"]
    h = s.hosts()
    item = h.FIXES().fix("mcp", f"{server}@{host}", f"on {there}: the MCP server {server} mounts a folder that is not "
                         f"there at {target}", f"give {server} on {there} the project of the start that uses it at "
                         f"{target}", [["sandbox-ai", "hosts", "run", host, "--", *words]])

    def over_the_connection(_command, _terminal=False):
        status, out, err = run(host, words, timeout=120)
        return status, (err or out or "").strip().splitlines()[-12:]
    return bool(h.fix_there(host, f"sandbox-ai session {command}: {server} is an MCP server with its own definition "
                                  f"on {there}, which mounts a folder that is not on {there}; nothing was "
                                  f"{'moved' if command == 'move' else 'copied'}", [item], fix=fix,
                            again=f"{command} it again", run_command=over_the_connection, about=there))


def source_after_move(s, shown, there, delete_source, source_ask, out, delete, command, where="here", lacking=0,
                      behind=None):
    """The session a move left behind, stopped, once it runs on the other host (its state arrived complete: the
    import there checks every file against the manifest): deleted with its HOME when DELETE_SOURCE, or after a yes
    on a terminal (asked once, No first: the logins and caches that were not copied go with it); else it stays, with
    the command that deletes it. LACKING: how many entries of its HOME did not go along (home_lacking: named by the
    move before this) - their only copy is this HOME, so DELETE_SOURCE alone does not delete it: it is asked on a
    terminal with that said, and stays without one. BEHIND: what LACKING is, in words (else "N entries ...")."""
    behind = (behind or f"{lacking} {'entry' if lacking == 1 else 'entries'} of its HOME did not go along (named "
              "above)") if lacking else ""
    on_terminal = source_ask is not None or s.launcher().FIXES.on_terminal()
    if lacking and delete_source and not on_terminal:
        out(f"sandbox-ai session move: {shown} stopped {where}, not deleted: {behind} and would be "
            f"gone with it; once you have them or do not need them: {command}")
        return False
    if (not delete_source or lacking) and on_terminal:
        question = (f"sandbox-ai session move: {shown} runs on {there}. Delete it {where} now, its HOME too ("
                    + (f"{behind} and would be gone; " if lacking else "")
                    + "logins and caches that were not copied go with it)? [y/N] ")
        if source_ask is None:
            sys.stderr.write(question)
            sys.stderr.flush()
            said = sys.stdin.readline()
        else:
            said = source_ask(question)
        delete_source = str(said or "").strip().lower() in ("y", "yes", "j", "ja")
    if delete_source:
        try:
            failed = delete()
        except (ValueError, OSError) as exc:
            failed = s.launcher().printable(exc)
        if not failed:
            out(f"sandbox-ai session move: {shown} deleted {where}, its HOME too")
            return True
        out(f"sandbox-ai session move: {shown} could not be deleted {where}"
            + (f" ({failed})" if isinstance(failed, str) else "") + f": {command}")
        return False
    out(f"sandbox-ai session move: {shown} stopped {where}; its HOME stays until: {command}")
    return False


# --- the steps after a copy or a move, done right here (dead-end round 9, slice 2) ------------------------------------

def attach_offered(s, host, name, there):
    """The session NAME a copy or move started on HOST (THERE: how it is said): attached right here - `sandbox-ai
    hosts run HOST -- session attach NAME`, this machine's own attach for "local" -, asked once on a terminal (it was
    the line "attach: sandbox-ai hosts run HOST -- session attach NAME"). Its exit status; None: not asked/declined."""
    via = [] if host == s.hosts().LOCAL else ["hosts", "run", str(host), "--"]
    return s.launcher().FIXES.next_offered(f"attach to {s.launcher().printable(name)} on {there}",
                                           ["sandbox-ai", *via, "session", "attach", str(name)])


def continued(s, result):
    """The session an import or a duplicate made here (RESULT), continued right here - asked once on a terminal; its
    resume asks what it asks (a canary's mark: its own question, No first) - in place of "continue it: sandbox-ai
    resume NAME" alone. Its exit status; None when nobody was asked or it was declined."""
    if not result.get("imported") or result.get("canary") is not None or not result.get("name"):
        return None
    return s.launcher().FIXES.next_offered(f"continue {s.launcher().printable(result['name'])}",
                                           ["sandbox-ai", "resume", str(result["name"])])


def again_on_source(s, run, source, name, verb, here, shown):
    """`session VERB NAME` (stop, resume) of a relay's source SOURCE (HERE: how it is said) tried again right here,
    asked once on a terminal - --fix without asking (else it runs on both hosts, or stays paused). Whether it was."""
    return bool(s.launcher().FIXES.step_asked(f"{verb} {shown} on {here} again", [
        "sandbox-ai", "hosts", "run", source, "--", "session", verb, name])) and \
        run(source, ["session", verb, name], timeout=300 if verb == "stop" else 120)[0] == 0


def newer_offered(s, exc, a, argv):
    """An import refused as the archive was made by a newer sandbox-ai (EXC; A, ARGV: the `session import` and its
    words): this one updated right here - its own signed update, asked once on a terminal, never by --fix alone -
    and the import run again in the updated one ("update this one (sandbox-ai update)" was the line). Its exit
    status; None: not that refusal, an archive on standard input (read already), --json, or declined."""
    said = str(exc) if isinstance(exc, ValueError) else ""
    if "made by a newer sandbox-ai" not in said or not argv or a.file == "-" or a.json:
        return None
    fixes = s.launcher().FIXES
    updated = fixes.next_offered(f"the archive {s.launcher().printable(a.file)}: {said.rpartition(': ')[0]}: update "
                                 "this one", ["sandbox-ai", "update"])
    if updated is None:
        return None
    return updated or fixes.run_one(["sandbox-ai", "session", *argv], True)[0]


def newer_refused(said):
    """Whether a host's refusal SAID (its last lines) is its import's of an archive made by a newer sandbox-ai - one
    that carries what it does not know yet: a canary's mark, the project's MCP servers or ruleset. That host's
    sandbox-ai is older: its update is what helps, never "update this one (sandbox-ai update)" - the host's own
    words for itself, read here as this machine's (copy review 2026-12-29, C2)."""
    return "made by a newer sandbox-ai" in str(said or "")


def newer_message(command, shown, there, marked=False):
    """The refusal said first when the update of THERE is offered for a state it refused as newer (newer_refused);
    MARKED: the archive carries a canary's mark."""
    if marked:
        return (f"sandbox-ai session {command}: a canary had paused {shown}, and the sandbox-ai on {there} is too old "
                "to keep that mark: nothing was sent")
    return (f"sandbox-ai session {command}: the sandbox-ai on {there} is older and cannot take a session's state as "
            "this one sends it: nothing was sent")


def advice(there, said):
    """The lines after a host's refusal of a state (SAID: its last lines): where an MCP server's own definition there
    stopped it (its folder is not on that host: nothing of the session's --map changes that), how to give it a folder
    that every start there has; else the --map hint for the session's own folders - not after a refusal that names
    --map itself, a damaged archive, or one that its update answers (newer_refused): no folder stopped those."""
    found = re.search(r"MCP server ([A-Za-z0-9_-]{1,32}): --mount (/[^=\s]*)=", said)
    if not found:
        quiet = "--map" in said or " is damaged" in said or newer_refused(said)
        return [] if quiet else ["  (folders of this machine that lie elsewhere there: --map LOCAL=REMOTE)"]
    server, target = found.groups()
    return [f"  {server} is an MCP server with its own definition on {there}, which mounts a folder that is not on "
            f"{there}: give it a folder that is there: sandbox-ai hosts run {there} -- mcp set {server} --mount "
            f"{target}=workspace (the project of the start that uses it; exchange: a folder of the session), or add "
            f"it there again (a sandbox-ai there that does not know workspace or exchange as a folder is older: "
            f"sandbox-ai hosts update {there})"]
