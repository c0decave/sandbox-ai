#!/usr/bin/env python3
"""The fix plan: what a start, a live action or the host lacks, and what makes each - offered, not only refused.

A refusal because something is missing (an image not built, an MCP server not added, a toolchain not in the store,
an identity, a tool of the host) is a Missing: a ValueError that says what today's refusal says and carries its
fixes. One fix is a dict:

  id        KIND:NAME (image:claude, mcp:jadx, toolchain:go@1.24, login:codex, tool:podman)
  kind      image, variant, mcp, mcp-update, mcp-network, toolchain, login, identity, kit, plugin, secret, vpn, llm, service, tool, host,
            value (a value of a preset that only you can say - a task, a target: manual, with the command that gives
            it; a start on a terminal asks for it), folder (a --mount's folder that is not there: made, empty), project (the workspace's project file, which a
            start with --no-config does not read: the start without it, the file trusted first where it is not),
            option (a change of the start's own options)
  name      the thing's name
  missing   what is not there, in words ("the image of claude (localhost/claude-sandbox:latest) is not built")
  title     what the fix does ("build it")
  commands  [[argv]]: the commands that do it, in order, as they are typed (sandbox-ai ..., or the host's package
            manager for a tool - those are never run for you)
  duration  a hint ("~5 min", "minutes", "a download", "seconds"), or ""
  unsigned  True: the fix adds something nobody signed (an MCP server built here, an unsigned catalog's entry)
  security  what is security-relevant about it, in words ("" for nothing): always said in the question
  network   True: the fix opens network for the sandbox or a server beside it
  terminal  True: its command talks to the human (a login): run on a terminal only, its output not captured
  needed    False: the start goes on without it too (a login: the agent asks for it itself)
  options   {"add": [words], "remove": [option names], "flags": [option names]}: a fix that changes the start's own
            options instead of the host (add --with claude; start without --dns): "remove" takes each option out with
            its value, "flags" each one that takes none; the start goes on with them. None for every other fix
  choice    the name of the question this fix is one answer of: fixes with the same choice are alternatives (add
            the agent, or take another worker) - one is chosen by the human (its letter on a terminal, its id with
            --fix-only), never by "all" or --fix
  terms     the id of a license the fix accepts for you ("" for none; toolchain_recipes.TERMS): such a fix is one
            answer of a question of its own (choice: asked alone, No first, never done by "all" or --fix), its
            command carries the option that accepts, and the modes high and paranoid refuse it
  start     for a fix with options: the whole command line of the start as it would be then
  verdict   offered (sandbox-ai does it after a yes, or with --fix), manual (its commands are shown, never run: they
            need root, or a value only you have), refused (the security mode does not take it: not offered, the laxer
            mode that would is named in "why")
  why       for manual and refused: why

The command line asks on a terminal (questions "all", the default: one question for everything - Fix all, Choose,
Cancel; "each": one per fix; your default fix_questions), runs the fixes with their output, and the start goes on;
--fix does them without asking; without a terminal and without --fix the refusal ends with the commands, one per
line, to copy. A fix the start goes on without (needed False) is done only when it is chosen (Choose, each, or
--fix-only), never by "all" or --fix. The security mode is never widened by an offer (judge). `AGENT ... --fix-plan` prints the plan as
JSON for the app and the web interface, which ask in their own windows and run the same commands.

Standard library only.
"""
import contextlib
import importlib.util
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
QUESTIONS = ("all", "each")  # the default fix_questions: one question for everything, or one per fix
VERDICTS = ("offered", "manual", "refused")
STRICT = ("high", "paranoid")  # the modes that take nothing unsigned and open no network by an offer
LAXER = "medium"  # the strictest mode that takes what STRICT refuses of a fix
TAIL_LINES = 15  # of a failed fix's output, said with the refusal
YES = ("", "y", "yes", "j", "ja", "a", "all", "alle")
CHOOSE = ("c", "choose", "w", "waehlen", "wählen")
# The sandbox-ai commands a fix may be (their first word): what the app and the web interface run of a plan a host
# answered - never anything else that host's answer names.
COMMANDS = ("build", "images", "mcp", "toolchain", "identities", "login", "vpn", "plugins", "kits", "hosts", "llm",
            "secrets", "publish-logins", "folder", "wizard", "workspace")


# Why a fix that needs root is only shown where nobody can be asked (and to programs: the app and the web interface
# open a terminal of their own for it). On a terminal the command line asks once and then runs the shown `sudo ...`
# line itself: sudo asks for the password itself - sandbox-ai never reads, keeps or pipes one (with_root).
ROOT_WHY = "it needs root: on a terminal sandbox-ai asks first, then runs it (sudo asks for the password itself)"
ROOT_SECURITY = "runs with sudo, which asks for your password itself"
# A package manager that needs no root (Homebrew on a Mac): a host package all the same - asked about, never by --fix.
PACKAGE_WHY = "a host package: on a terminal sandbox-ai asks first, then installs it"
PACKAGE_SECURITY = "installs a package on this host"


def sudo_line(item):
    return any(command[:1] == ["sudo"] and len(command) > 1 for command in item.get("commands") or [])


def rooted(item):
    """A fix that is only shown because a command of it needs root - a `sudo ...` line among its commands - or
    installs a host package without root (PACKAGE_WHY: brew)."""
    return item.get("verdict") == "manual" and (
        sudo_line(item) or bool(item.get("commands")) and item.get("why") == PACKAGE_WHY)


def with_root(fixes, terminal, fix_all=False, only=()):
    """FIXES as a terminal takes them: one that needs root (rooted) is offered there - asked about with the others,
    then its `sudo ...` line run on this terminal, where sudo asks for the password itself. Never without a TERMINAL
    (a program gets it as manual, with its lines), and never by FIX_ALL (--fix, --yes) alone: only when named
    (ONLY: --fix-only ID), the explicit yes to that line."""
    if not terminal:
        return list(fixes)
    return [{**item, "verdict": "offered", "terminal": True, "why": "",
             "security": "; ".join(part for part in (
                 item.get("security"), ROOT_SECURITY if sudo_line(item) else PACKAGE_SECURITY) if part)}
            if rooted(item) and (not fix_all or item["id"] in only) else item for item in fixes]


class Missing(ValueError):
    """A refusal because something is missing that can be provided: its message is the refusal as it was said before
    there were offers (scripts and the app's checks read it), FIXES what makes each missing thing."""

    def __init__(self, message, fixes=()):
        super().__init__(message)
        self.fixes = [dict(item) for item in fixes]


def fix(kind, name, missing, title, commands=(), duration="", unsigned=False, security="", network=False,
        terminal=False, needed=True, manual="", refused="", options=None, choice="", ident=None, terms=""):
    """One fix (the module's docstring). MANUAL: why its commands are only shown; REFUSED: why it is not offered.
    OPTIONS ({"add": [words], "remove": [option names]}): a fix that changes the start's own options instead of the
    host (start_options); CHOICE: the name of the question it is one answer of (alternatives) - a manual fix with the
    same CHOICE is the way that is yours to take (shown; the start needs no more once one way was chosen). IDENT: its
    id where KIND:NAME would be another fix's (two ways for one thing)."""
    commands = [[str(word) for word in command] for command in commands]
    change = None
    if options:
        change = {"add": [str(word) for word in options.get("add") or []],
                  "remove": [str(word) for word in options.get("remove") or []]}
        if options.get("flags"):  # (only where a fix takes out an option without a value)
            change["flags"] = [str(word) for word in options["flags"]]
    verdict = "refused" if refused else "manual" if manual or not (commands or change) else "offered"
    return {"id": str(ident or f"{kind}:{name}"), "kind": kind, "name": str(name), "missing": str(missing),
            "title": str(title),
            "commands": commands, "duration": str(duration or ""), "unsigned": bool(unsigned),
            "security": str(security or ""), "network": bool(network), "terminal": bool(terminal),
            "needed": bool(needed), "verdict": verdict, "options": change, "choice": str(choice or ""), "start": "",
            "terms": str(terms or ""),
            "why": str(refused or manual or ("" if commands or change else "nothing sandbox-ai can do for you"))}


def start_options(argv, items):
    """ARGV (a start's: the agent, its options, "--", the agent's own arguments) as the fixes ITEMS change it: each
    fix's options removed (--name VALUE and --name=VALUE, wherever they stand before the "--"; a flag of "flags"
    alone) and its words added at the end of the options. A fix without "options" changes nothing."""
    at = argv.index("--") if "--" in argv else len(argv)
    options, rest = list(argv[:at]), list(argv[at:])
    for item in items:
        change = item.get("options") or {}
        kept, skip = [], False
        for word in options:
            if skip:
                skip = False
            elif word in change.get("flags", ()):
                continue
            elif word in change.get("remove", ()):
                skip = True
            elif not any(word.startswith(name + "=") for name in change.get("remove", ())):
                kept.append(word)
        options = [*kept, *change.get("add", ())]
    return [*options, *rest]


def with_starts(fixes, argv):
    """FIXES, each one that changes the start's options with "start": the whole command line of the start as it
    would be then (for the refusal's lines and the plan), from the start's ARGV."""
    return [{**item, "start": command_text(["sandbox-ai", *start_options(argv, [item])])} if item.get("options")
            else item for item in fixes]


def groups(fixes):
    """[(choice or None, [fixes])] of FIXES in their order: the answers of one question (the same "choice", all
    offered) together, every other fix on its own."""
    found = []
    for item in fixes:
        choice = item.get("choice") if item["verdict"] == "offered" else ""
        if choice and found and found[-1][0] == choice:
            found[-1][1].append(item)
        else:
            found.append((choice or None, [item]))
    return found


def unique(fixes):
    """FIXES, each id once (the first said wins: the refusal's own before what the look ahead found)."""
    found = {}
    for item in fixes:
        found.setdefault(item["id"], item)
    return list(found.values())


def judge(fixes, mode):
    """FIXES as the security mode MODE takes them: an offer never widens the mode. In high and paranoid a fix that
    adds something unsigned or opens network is refused (not offered, never run by --fix), naming the laxer mode
    that would take it; what was refused or manual stays so. Building a local image and adding a signed catalog's
    entry are offered in every mode that takes the thing itself."""
    judged = []
    for item in fixes:
        item = dict(item)
        if item["verdict"] == "offered" and mode in STRICT and (item["unsigned"] or item["network"]):
            what = "add something nobody signed" if item["unsigned"] else "open network"
            item["verdict"] = "refused"
            item["why"] = (f"not offered in the security mode {mode}: it would {what}; the mode {LAXER} takes it "
                           f"(--mode {LAXER})")
        elif item["verdict"] == "offered" and mode in STRICT and item.get("terms"):
            # A license is yours to accept: in the strict modes never by an offer's yes, only by your own command.
            item["verdict"] = "refused"
            item["why"] = (f"not offered in the security mode {mode}: it accepts a license, which is yours to do - "
                           + " && ".join(command_text(command) for command in item["commands"]))
        judged.append(item)
    return judged


def command_text(command):
    return shlex.join(command)


def marks(item):
    """What is always said of a fix that is unsigned or security-relevant: ", UNSIGNED", "; SECURITY: ..."."""
    return (", UNSIGNED" if item["unsigned"] else "") + (f"; SECURITY: {item['security']}" if item["security"] else "")


def what(item):
    """One fix in a line: what it does, with its command, how long, and whether it is unsigned or security-relevant:
    "build it: sandbox-ai build claude (~5 min)"."""
    commands = " && ".join(command_text(command) for command in item["commands"])
    if item.get("options") and not commands:  # (a change of the start's own options: the words it adds)
        commands = " ".join(item["options"]["add"]) or "without " + " ".join(
            [*item["options"].get("flags", []), *item["options"]["remove"]])
    return (item["title"] + marks(item) + (f": {commands}" if commands else "")
            + (f" ({item['duration']})" if item["duration"] else ""))


def numbered(fixes):
    """[(number, choice or None, [fixes])]: groups(FIXES) numbered as the plan shows them - the groups of one missing
    thing (a VPN profile: your own not done for you, a Tor profile only you choose) under one number, your own way
    first."""
    found, numbers = [], {}
    for choice, members in groups(fixes):
        number = numbers.setdefault(members[0]["missing"], len(numbers) + 1)
        found.append((number, choice, members))
    return sorted(found, key=lambda group: (group[0], bool(group[1])))


def listing(fixes):
    """The plan's lines for a terminal: each missing thing numbered, below it what is done (or why it is not) - one
    missing thing with several ways once, each way below it."""
    lines, said = [], set()
    for number, choice, members in numbered(fixes):
        item = members[0]
        more = number in said
        if not more:
            said.add(number)
            lines.append(f"  {number}. {item['missing']}" + ("" if item["needed"] else
                                                           " (optional: the start goes on without it)"))
        if choice and len(members) == 1:  # (a way only you choose: asked on its own, No its default)
            lines.append(f"     -> {'or, ' if more else ''}if you want it so: {what(item)}")
        elif choice:  # the answers of one question, lettered: one of them is chosen
            lines.append(f"     -> {'or ' if more else ''}one of:")
            lines += [f"        {LETTERS[index]}) {what(member)}" for index, member in enumerate(members)]
        elif item["verdict"] == "offered":
            lines.append(f"     -> {'or: ' if more else ''}{what(item)}")
        elif item["verdict"] == "manual":
            lines.append(f"     -> {'or ' if more else ''}not done for you ({item['why']}): "
                         + (" && ".join(command_text(c) for c in item["commands"]) or item["title"]))
        else:
            lines.append(f"     -> {item['why']}")
    return lines


LETTERS = "abcdefgh"


def show_listing(fixes, stream=None):
    """The plan's lines (listing) on standard error - on a terminal each wrapped at its width under its text
    (textout.fitted): a line of what is not done for you, with its reason and command, went far past the right edge."""
    stream = stream or sys.stderr
    lines = "\n".join(listing(fixes))
    if not lines:
        return
    try:
        if getattr(stream, "isatty", lambda: False)():
            spec = importlib.util.spec_from_file_location("sandbox_ai_textout_for_fixes", HERE / "textout.py")
            shown = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(shown)
            lines = shown.fitted(lines, shown.stream_columns(stream), own=True)
    except (OSError, ImportError, AttributeError, ValueError):
        pass
    print(lines, file=stream, flush=True)


def block(fixes):
    """The commands that fix FIXES, one per line, to copy: those sandbox-ai would run and those only you can, of
    what the start needs (a refused one is no command here: its mode does not take it)."""
    return [command_text(command) for item in fixes if item["verdict"] != "refused" and item["needed"]
            and not (item.get("choice") and item["verdict"] == "offered") for command in item["commands"]]


def refusal(message, fixes, flag="--fix", again="start again", listed=False, asked=False):
    """What a refusal with FIXES says: MESSAGE (the refusal as before), then the complete block of commands that fix
    it, one per line, and the option that does them without asking; what the mode refuses with its laxer mode.
    LISTED: the list of everything missing was said already (asked about on a terminal): not said twice. ASKED: this
    is a terminal, and the question was just declined - "on a terminal sandbox-ai asks" is not said to someone who
    sits at one (dead-end audit r4, Q13)."""
    lines = [str(message)]
    # MESSAGE is the refusal that came first; where more is missing than it names, everything is said at once (the
    # user, 2026-11-29: one refusal was shown, and the next only once it was solved) - the list a terminal gets.
    needed = [item for item in fixes if item["needed"]]
    if not listed and len({item["missing"] for item in needed}) > 1:
        lines.append("Everything that is missing:")
        lines += listing(needed)
    commands = block(fixes)
    if commands:
        # For a `hosts run` of another machine (via_host.py): a command that is not sandbox-ai's own - root's
        # package line - is marked as this host's; sandbox-ai's own are written as that machine types them.
        there = os.environ.get("SANDBOX_AI_VIA_HOST") or ""
        there = f"on {there}: " if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", there) else ""
        lines.append("What fixes it (copy these lines), then " + again + ":")
        lines += [f"  {'' if command.startswith('sandbox-ai ') else there}{command}" for command in commands]
    doable = [item for item in fixes if item["verdict"] == "offered" and item["needed"] and not item.get("options")
              and not item.get("choice")]
    if flag and any(not item["terminal"] for item in doable):
        lines.append(f"Or {again} with {flag}: sandbox-ai does it first, without asking.")
    elif flag and doable and asked:
        lines.append(f"Or {again}: sandbox-ai asks again, then does it.")
    elif flag and doable:  # (what asks for a value or a login: only on a terminal, where the start asks first)
        lines.append(f"Or {again} on a terminal: sandbox-ai asks there, then does it.")
    changes = [item for item in fixes if item["verdict"] == "offered" and item.get("options")]
    if changes:  # (a choice only you make: never taken by --fix; --fix-only ID names one)
        lines.append("Start it one of these ways instead:" if len(changes) > 1 else "Start it this way instead:")
        # (one that needs a command of yours first - a project file to look at and trust - with it, in its order)
        lines += ["  " + " && ".join([*map(command_text, item["commands"]), item["start"]]) if item["start"]
                  else f"  {what(item)}" for item in changes]
    chosen = [item for item in fixes if item["verdict"] == "offered" and item.get("choice") and not item.get("options")]
    for item in chosen:  # (a fix only you choose - a Tor profile for a VPN profile you named: never taken by --fix)
        lines.append(f"{item['missing']}: or, if you want it so, {what(item)}"
                     + (f" (--fix-only {item['id']} does it)" if flag else ""))
    for item in fixes:
        if item["verdict"] == "refused":
            lines.append(f"{item['missing']}: {item['why']}")
        elif item["verdict"] == "manual" and item["needed"]:
            lines.append(f"{item['missing']}: not done for you - {item['why']}")
    return "\n".join(lines)


def said_on_terminal(text):
    """TEXT (a refusal's lines) for someone who sits at a terminal and was just asked: ROOT_WHY and PACKAGE_WHY say
    "on a terminal sandbox-ai asks first" - here it did, so they say that it asks again."""
    return str(text).replace("on a terminal sandbox-ai asks first, then", "sandbox-ai asks again when you run this "
                                                                           "again, then")


SECRET_SET = re.compile(r"sandbox-ai secrets set (?P<name>[A-Za-z0-9_][A-Za-z0-9_.-]{0,127})\b")


def secret_fix(name, what=""):
    """The fix for the secret NAME that is not kept (WHAT: who wants it, in words): kept now, its value typed in this
    terminal (never shown, never in the scrollback: `sandbox-ai secrets set` asks for it)."""
    return fix("secret", name, f"there is no secret {name}" + (f" ({what})" if what else ""),
               "keep it now: its value is asked in this terminal, never shown",
               [["sandbox-ai", "secrets", "set", name]], duration="seconds", terminal=True)


def secret_offered(name, what="", read=None, terminal=None, run_command=None):
    """A secret NAME a command just named that is not kept (WHAT: who wants it): on a terminal asked once and kept
    right there (secret_fix: `sandbox-ai secrets set NAME`, its value typed here, never shown). True: it is kept now.
    False without a terminal, declined, or when it failed: the caller says its note, with the command."""
    if not (on_terminal() if terminal is None else terminal):
        return False
    item = secret_fix(name, what)
    if answer(f"{item['missing']}: {item['title']}? [Y/n]", read) not in YES[:5]:
        return False
    return (run_command or run_one)(item["commands"][0], True)[0] == 0


# `COMMAND ... --fix` of a command for a running sandbox or a host (mode, limits, attach, net, mcp start, hosts run:
# main.FIX_ANSWERS): the answer to the one question such a command asks on a terminal - resume it, start it again,
# build what it lacks - given ahead, for scripts and for `hosts run HOST -- ...` without a terminal. The dispatcher
# takes the option off the command line and sets this variable for the command (dead-end audit r4, Q11). Never a
# yes to a `sudo ...` line (with_root) or to a choice that is only the human's.
FIX_ENV = "SANDBOX_AI_FIX"


def assumed(environ=None):
    """--fix was given to this command (FIX_ENV): its question is answered with yes, without a terminal too."""
    return (os.environ if environ is None else environ).get(FIX_ENV) == "1"


def resume_offered(name, state="paused", then="go on", read=None, terminal=None, run_command=None,
                   words=None, directory=None):
    """A command for a running sandbox named the start NAME, which is STATE - paused, or stopped: on a terminal
    asked once ("NAME is paused: resume it now and THEN? [Y/n]"; with --fix, assumed(): not asked) and
    resumed right here (`sandbox-ai resume NAME`, WORDS: its further words; without attaching - this command goes
    on). True: it was resumed. False: nobody to ask, declined, or the resume failed (it said why) - the caller's
    refusal stands, with its line (dead-end audit r4, Q6, Q7: the one helper of every such command)."""
    shown = str(name)
    if not resume_asked(f"{shown} is {state}", then, "resume it" if state == "paused" else "start it again",
                        read=read, terminal=terminal, directory=directory, name=shown):
        return False
    if paused_by_canary(directory):  # (the yes named the canary: its explicit answer's command)
        answered = (run_command or run_one)(["sandbox-ai", "canaries", "resume", shown], False)[0] == 0
        if state == "paused" or not answered:  # (a stopped one: the mark is off now, and it is started below)
            return answered
    return (run_command or run_one)(["sandbox-ai", "resume", shown, *(words or [])], False)[0] == 0


def paused_refusal(directory, shown, then=None, resume=None, subject=None):
    """The refusal of a command for the start SHOWN that is paused - after resume_offered (find_awake) found nobody
    to ask or a no: code "paused" with .resume (RESUME: the start to resume, default SHOWN) - "SHOWN is paused:
    resume it first (sandbox-ai resume SHOWN), then THEN" (SUBJECT: another word for SHOWN there); or, when a
    canary paused it (DIRECTORY: the start's, with its paused file), canary_refusal's: code canary-paused, the
    canary named, its answer the human's alone. The one text of every such command (weekly review 2026-12-27, B22: a dozen sites said a canary's pause as the human's,
    code paused - a program then offered the plain resume, which the canary's gate refuses)."""
    if directory and paused_by_canary(directory):
        return canary_refusal(directory, shown, "resume it" + (f" and {then}" if then else ""))
    error = ValueError(f"{subject or shown} is paused: resume it first (sandbox-ai resume {shown})" +
                       (f", then {then}" if then else ""))
    error.code, error.resume = "paused", str(resume or shown)
    return error


CANARY_MARK = "canary-mark"  # in the start's directory: a canary paused it, and the human has not answered yet


def canary_lines(directory):
    """The lines of what says a canary paused the start in DIRECTORY and was not answered: its paused file while it
    is paused ("canary", then what it met: canary.py), else its durable mark (CANARY_MARK: the same lines, kept when
    the paused file goes with a stop, an end, a reboot - and brought by an import of a marked archive). [] for none.
    Only canary code writes CANARY_MARK: one there whose words a full disk cut short (empty, "can", unreadable) is a
    canary's still - never read as the human's pause (an empty paused file), which a plain resume thaws."""
    for name in ("paused", CANARY_MARK):
        try:
            path = Path(str(directory)) / name
        except TypeError:
            return []
        try:
            with open(path, "rb") as stream:
                lines = stream.read(2048).decode(errors="replace").splitlines()
        except OSError:
            if name == CANARY_MARK and os.path.lexists(path):
                return ["canary", ""]
            continue
        if lines and lines[0].startswith("canary"):
            return lines
        if name == CANARY_MARK:
            return ["canary", ""]
    return []


def paused_by_canary(directory):
    """The start whose directory is DIRECTORY was paused by a canary (canary.py writes so into its paused file), not
    by the human - or was, and ended, was stopped or copied before the human answered (canary_lines): letting it run
    on is the human's answer alone, never a command's --fix."""
    return bool(directory) and bool(canary_lines(directory))


def canary_said(directory):
    """What the canary that paused the start in DIRECTORY met, in one line (canary.py writes its record's summary
    below the word "canary"); "" when it said nothing, or for any other pause."""
    lines = canary_lines(directory) if directory else []
    if len(lines) < 2:
        return ""
    return "".join(char for char in lines[1] if char.isprintable())[:300].strip()


def canary_keep(directory, said=None):
    """The durable mark of a canary's pause, written into DIRECTORY (the start's): by canary.py as it pauses, by
    every end of a paused start before its paused file goes (a stop, an end), by an import of a marked archive
    (SAID: what the canary met there). Nothing for a start no canary paused. Never raises."""
    try:
        target = Path(str(directory)) / CANARY_MARK
        if said is None:
            lines = canary_lines(directory)
            if not lines or target.exists():
                return
            said = lines[1] if len(lines) > 1 else ""
        said = "".join(char for char in " ".join(str(said).split()) if char.isprintable())[:300]
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(f"canary\n{said}\n")
    except (OSError, TypeError, ValueError):
        pass


def canary_clear(directory):
    """The human answered the canary (canary_gate said True for a path that lets it run on, `sandbox-ai canaries
    resume`): the durable mark goes. Only those paths call this (tests/test_canary_pause_rule.py scans)."""
    try:
        (Path(str(directory)) / CANARY_MARK).unlink(missing_ok=True)
    except (OSError, TypeError):
        pass


CANARY_CODE = "canary-paused"  # the refusal of canary_gate (--json, the web interface, the app: a dialog of its own)
CANARY_WHY = "a planted credential was read or sent"


def canary_text(directory):
    """ "by a canary (a planted credential was read or sent: WHAT)": the words after "NAME is paused"."""
    said = canary_said(directory)
    return f"by a canary ({CANARY_WHY}{': ' + said if said else ''})"


def canary_state(directory):
    """ "is paused" while the start in DIRECTORY is paused, "was paused" for one that ended or was stopped or copied
    with the canary unanswered (only its mark is left)."""
    try:
        return "is paused" if (Path(str(directory)) / "paused").exists() else "was paused"
    except (OSError, TypeError):
        return "is paused"


def canary_refusal(directory, shown, action="resume it", declined=False):
    """The refusal of canary_gate: code CANARY_CODE, .canary what the canary met, .resume the start to answer for."""
    state = canary_state(directory)
    error = ValueError(
        f"{shown} {state} {canary_text(directory)}: " + (
            ("it stays paused" if state == "is paused" else "it stays as it is") + ", as you answered" if declined else
            f"to {action} is your answer alone, never a flag's or a script's - asked on a terminal; or "
            + ("continue it first" if state == "is paused" else "answer the canary first")
            + f" with: sandbox-ai canaries resume {shown}") +
        (f" (end it instead: sandbox-ai stop {shown})" if state == "is paused" else
         f" (remove it instead: sandbox-ai delete {shown})"))
    error.code, error.canary, error.resume = CANARY_CODE, canary_said(directory), str(shown)
    return error


def canary_gate(directory, shown, action="resume it", read=None, terminal=None, answered=False, said=None):
    """THE rule of a sandbox a canary paused (a planted credential was read or sent; canary.py writes "canary" into
    the start's paused file, and the mark CANARY_MARK that outlives it): what a canary paused runs on only after
    the human's explicit canary answer - in this start or in any copy of it. Every path that thaws, resumes,
    restarts or stops-to-restart the start in DIRECTORY (SHOWN: its name), starts it again after it ended or was
    stopped, or copies, duplicates, exports or moves it asks here first - sessions.thaw and sessions.stop(by=...)
    of a kept start, starts.pause_run of a run without one, session_state.export_state of every copy;
    tests/test_canary_pause_rule.py scans for sites that go around it. False: no canary paused
    it (the human's own pause, running, stopped) - go on as ever. True: the human answered, go on: ANSWERED (the
    answer was given - `sandbox-ai canaries resume`, a question that named the canary), or a yes on this terminal
    to "SHOWN is paused by a canary (...: WHAT): ACTION now? [y/N]" - No first, and anything but a yes is a no.
    Else a ValueError with the code CANARY_CODE (canary_refusal): without a terminal - a script, --fix, --yes, the
    web interface's and the app's calls - nothing ever answers for the human; they ask in a dialog of their own
    and send `sandbox-ai canaries resume NAME`. Ending it (stop, delete) never comes here: it does not run on -
    and a stop keeps the mark (canary_keep), which only the answer takes off (canary_clear)."""
    if not paused_by_canary(directory):
        return False
    if answered:
        return True
    if not (on_terminal() if terminal is None else terminal):
        raise canary_refusal(directory, shown, action)
    state = canary_state(directory)  # (SAID: "Session NAME is paused", "NAME is stopped (why)")
    head = f"{shown} {state}" if not said else said if state == "is paused" else f"{said}, and was paused"
    if answer(f"{head} {canary_text(directory)}: {action} now? [y/N]", read) not in YES[1:5]:
        raise canary_refusal(directory, shown, action, declined=True)
    return True


COPY_ENV = "SANDBOX_AI_COPYING"  # this process (its PID) copies a start: it never resumes what it reads


@contextlib.contextmanager
def copying():
    """A command that copies a start (session export, duplicate, copy, move; transfer_canary.copies): inside, no
    question resumes it and no --fix does (resume_asked: False) - what a paused start cannot be asked is left out
    of the copy, said there. A copy of a start a canary paused asked its one question (canary_gate: "copy it"); a
    second one, "resume it and go on with the change", let its yes resume the source and take the mark off the
    copy (live round 7, H3). For this process only: a command it runs asks as ever."""
    before = os.environ.get(COPY_ENV)
    os.environ[COPY_ENV] = str(os.getpid())
    try:
        yield
    finally:
        if before is None:
            os.environ.pop(COPY_ENV, None)
        else:
            os.environ[COPY_ENV] = before


def in_copy(environ=None):
    return (os.environ if environ is None else environ).get(COPY_ENV) == str(os.getpid())


def resume_asked(said, then="go on", verb="resume it", read=None, terminal=None, directory=None, name=None):
    """The question of resume_offered alone, for a command that resumes in its own way (attach, shell: SAID "Session
    NAME is stopped (why)"): "SAID: VERB now and THEN? [Y/n]" on a terminal; with --fix (assumed) a yes without
    asking, said in one line. False without a terminal or declined. A pause a canary made (DIRECTORY: the start's,
    with its paused file) is canary_gate's question - never --fix's yes, No first; the caller then resumes with
    that answer (sessions.resume(canary=True), `sandbox-ai canaries resume`); without a terminal or declined, its
    refusal (canary_refusal; NAME: the start's, else DIRECTORY's own name) is raised: the caller's "resume it first"
    named a resume that refuses again. Never in a copy (copying)."""
    if in_copy():
        return False
    if paused_by_canary(directory):
        # (its refusal - code CANARY_CODE, `canaries resume NAME` - is the command's: "NAME is paused: resume it
        # first (sandbox-ai resume NAME)" named a resume that only refuses again - weekly review 2026-12-27, R2-B)
        return canary_gate(directory, name or Path(str(directory)).name, f"{verb} and {then}", read=read,
                           terminal=terminal, said=said)
    if assumed():
        say(f"{said}: {verb} now (--fix)")
        return True
    if not (on_terminal() if terminal is None else terminal):
        return False
    return answer(f"{said}: {verb} now and {then}? [Y/n]", read) in YES[:5]


def trust_offered(path, terminal=None, run_command=None):
    """A command met the project file PATH, which is not what you trusted (changed since, or never trusted): on a
    terminal `sandbox-ai wizard trust PATH` runs right here - it shows the file as it takes effect and asks before
    it trusts anything. True: it is trusted now, and the command goes on (dead-end audit r4, Q10). False without a
    terminal or when you did not trust it; never by --fix: trusting is the human's alone."""
    if not (on_terminal() if terminal is None else terminal):
        return False
    say(f"{path} is not what you trusted (changed since, or never trusted): it is shown now, and once you trust it "
        "this command goes on")
    return (run_command or run_one)(["sandbox-ai", "wizard", "trust", str(path)], True)[0] == 0


DECLINED = -75  # a fix's command, run in this process, whose own question the human answered with no (run_command's
# status: hosts trust-key's "Trust what it shows now?"); never an exit status of a process


def restart_offered(error, words=None, read=None, terminal=None, run_command=None):
    """A live action's refusal ERROR that only a new start lifts (its .restart, or WORDS: the words after sandbox-ai
    of that start, live_refusal's "restart"): on a terminal asked once - No first, the agent's sandbox starts again -
    and that start run right here, on this terminal; its exit status. None when nothing names a restart, without a
    terminal or declined: the refusal with its line stands (dead-end audit r2, C14)."""
    words = [str(word) for word in (getattr(error, "restart", None) or words or [])]
    asked = on_terminal() if terminal is None else terminal
    if not words or not (asked or assumed()):
        return None
    line = " ".join(["sandbox-ai", *words])
    if not assumed() and answer(f"restart it now ({line}; its conversation continues)? [y/N]", read) not in YES[1:5]:
        return None
    return (run_command or run_one)(["sandbox-ai", *words], bool(asked))[0]


def next_offered(what, command, read=None, terminal=None, run_command=None):
    """The next step a command names after its change (COMMAND: sandbox-ai's own, said as a line for pipes): on a
    terminal asked once - "WHAT now? [Y/n]" - and run right here. Its exit status; None when nobody was asked or it
    was declined (dead-end audit r2, C26)."""
    if not (on_terminal() if terminal is None else terminal):
        return None
    if answer(f"{what} now ({command_text(command)})? [Y/n]", read) not in YES[:5]:
        return None
    return (run_command or run_one)(list(command), True)[0]


def step_asked(what, command, read=None, terminal=None):
    """The question of next_offered alone, for a step a command does in its own process (COMMAND: how it is said as
    a line - a sync, a build of a copy, an ask-again): "WHAT now (COMMAND)? [Y/n]" on a terminal; with --fix
    (assumed) a yes without asking, said in one line. False without a terminal or declined (dead-end round 9)."""
    if assumed():
        say(f"{what} now (--fix): {command_text(command)}")
        return True
    if not (on_terminal() if terminal is None else terminal):
        return False
    return answer(f"{what} now ({command_text(command)})? [Y/n]", read) in YES[:5]


def step_offered(what, command, read=None, terminal=None, run_command=None):
    """next_offered for a step --fix answers too (step_asked): its exit status, run right here; None when nobody was
    asked or it was declined (dead-end round 9)."""
    if not step_asked(what, command, read, terminal):
        return None
    return (run_command or run_one)(list(command), bool(on_terminal() if terminal is None else terminal))[0]


def choice_asked(question, read=None, terminal=None):
    """A yes to QUESTION that is the human's alone (it widens or ends something: No first, never --fix's yes), asked
    on a terminal only: "QUESTION? [y/N]". False without a terminal or declined (dead-end round 9)."""
    if in_copy() or not (on_terminal() if terminal is None else terminal):
        return False
    return answer(f"{question}? [y/N]", read) in YES[1:5]


def recognised(message):
    """The fixes a refusal MESSAGE names itself, for the refusals of modules that carry none: a secret that is not
    kept ("no secret NAME; keep one with: sandbox-ai secrets set NAME", "the secret NAME (...) is missing; ... keep
    it with: sandbox-ai secrets set NAME") - the --service, --vpn, --secret-env, --api-key, --git-token-secret,
    --publish and --llm refusals alike. [] for any other refusal."""
    found = []
    text = str(message)
    for match in SECRET_SET.finditer(text):
        name = match["name"]
        # (an MCP server's: "needs the variable NAME: set it, or keep it with ...", "takes V from the secret NAME, which
        # is not there: ...")
        said = re.search(r"(?:no secret %s\b|the secret %s \([^)]*\) is missing|MCP server \S+ needs the variable %s:"
                         r"|MCP server \S+ takes \S+ from the secret %s, which is not there)"
                         % ((re.escape(name),) * 4), text[:match.start()])
        if said and name not in {item["name"] for item in found}:
            found.append(secret_fix(name))
    if SETUP_TOKEN_MISSING in text:  # (--auth-setup-token: claude_token.check_start - dead-end round R15)
        found.append(setup_token_fix())
    return found


SETUP_TOKEN_MISSING = "no Claude setup token is kept; keep one with: sandbox-ai login claude --setup-token"


def setup_token_fix():
    """The fix for a start with --auth-setup-token while no Claude setup token is kept: kept now, the token (what
    `claude setup-token` printed) typed in this terminal, never shown - `sandbox-ai login claude --setup-token` asks
    for it, or reads it from standard input (the app's and the web's terminal alike)."""
    return fix("login", "claude-setup-token", "no Claude setup token is kept (--auth-setup-token)",
               "keep it now: the token claude setup-token printed is asked in this terminal, never shown",
               [["sandbox-ai", "login", "claude", "--setup-token"]], duration="seconds", terminal=True)


def unlock_fix():
    """The fix for secrets that are locked (encrypted with the primary password) where a start or a command reads
    one: unlocked now, the password asked in this terminal, never shown (`sandbox-ai secrets unlock`)."""
    return fix("secret", "unlock", "the secrets are locked (encrypted with the primary password)",
               "unlock them now: the primary password is asked in this terminal, never shown",
               [["sandbox-ai", "secrets", "unlock"]], duration="seconds", terminal=True, ident="secrets:unlock")


def on_terminal():
    """A question can be asked here: standard input and standard error are a terminal."""
    try:
        return sys.stdin is not None and sys.stdin.isatty() and sys.stderr.isatty()
    except (AttributeError, ValueError):
        return False


def say(text):
    print(f"agent-sandbox: {text}", file=sys.stderr, flush=True)


def answer(question, read=None):
    """The human's answer to QUESTION on the terminal, lower-case; None at the end of input (Ctrl-D)."""
    prompt = f"agent-sandbox: {question} "
    try:
        if read is not None:
            return read(prompt).strip().lower()
        # (the question on standard error, where the list is: standard output may be a file or a pipe)
        print(prompt, end="", file=sys.stderr, flush=True)
        return input().strip().lower()
    except EOFError:
        print(file=sys.stderr)
        return None


def ask(fixes, questions="all", read=None, out=say, about="this start"):
    """The fixes of FIXES the human wants done (a list, [] for none), asked on the terminal. QUESTIONS "all": the
    whole list, then one question - Enter or y: all that the start needs and are offered; c: each one asked; n:
    none. "each": one question per fix. What the start goes on without (a login) is done only when chosen: asked
    with c or "each", No its default. What is manual or refused is listed, never asked. READ, OUT: for tests."""
    offered = [item for item in fixes if item["verdict"] == "offered"]
    plain = [item for item in offered if not item.get("choice")]
    needed = [item for item in plain if item["needed"]]
    out(f"{about} needs what is not there yet:")
    show_listing(fixes)
    if not offered:
        return []
    each, chosen = questions == "each", []
    if needed and not each:
        groups_numbered = numbered(fixes)
        which = sorted({number for number, _, members in groups_numbered if any(m in needed for m in members)})
        # (the numbers of what it does when the start needs more than it does: what else it needs is not done
        # by this answer - your own VPN profile, a choice asked next)
        named = "" if all(number in which for number, _, members in groups_numbered
                          if any(m["needed"] for m in members)) else " (" + ", ".join(map(str, which)) + ")"
        # A list with a `sudo ...` line takes an explicit yes: a bare Enter runs nothing as root (audit r3, C15).
        sudo = any(sudo_line(item) for item in needed)
        reply = answer(f"Do {'it' if len(needed) == 1 else 'these ' + str(len(needed))}{named} now and go on? "
                       + ("[y]es, all / [c]hoose / [N]o (sudo: type y):" if sudo else
                          "[Y]es, all / [c]hoose / [n]o:"), read)
        if reply in (YES[1:] if sudo else YES):
            chosen, plain = list(needed), []
        elif reply not in CHOOSE:
            return []
    elif not each:
        plain = []  # (only a choice to make, or what the start goes on without: no question for "all")
    for item in plain:
        enter = item["needed"] and not sudo_line(item)  # (a bare Enter is a yes: never to a `sudo ...` line)
        reply = answer(f"{what(item)}? " + ("[Y/n]" if enter else "[y/N]"), read)
        if reply is None:
            return []
        if reply in YES if enter else reply in YES[1:]:
            chosen.append(item)
    # A choice between ways to go on is the human's alone: asked by its letters, none of them the default.
    for number, choice, members in numbered(fixes):
        if not choice:
            continue
        if len(members) == 1:  # (one way only you choose - a Tor profile for the VPN profile you named: No first)
            if any(item["missing"] == members[0]["missing"] for item in chosen):
                continue  # (what it is another way for is being done: not asked about too)
            if answer(f"{number}: {what(members[0])}? [y/N]", read) in YES[1:]:
                chosen.append(members[0])
            continue
        letters = LETTERS[:len(members)]
        reply = answer(f"{number}: which one? [" + "/".join(letters) + "], or [n]one:", read)
        if reply and len(reply) == 1 and reply in letters:
            chosen.append(members[letters.index(reply)])
    return chosen


def runnable(command):
    """COMMAND as it is run here: `sandbox-ai ...` is this installation's own dispatcher."""
    if command and command[0] == "sandbox-ai":
        # (launcher/main.py runs main.py from its cached bytecode: 6 ms of every command; a copy without it runs main.py)
        stub = HERE / "launcher" / "main.py"
        return [sys.executable, "-I", str(stub if stub.is_file() else HERE / "main.py"), *command[1:]]
    return list(command)


def run_one(command, terminal=False, popen=subprocess.Popen):
    """(exit status, the last lines of its output) of COMMAND run now, its output on standard error as it comes. A
    command that talks to the human (TERMINAL) gets this terminal as it is; its output is then not kept."""
    argv = runnable(command)
    if terminal:
        try:
            return popen(argv, stdout=2).wait(), []
        except OSError as exc:
            return 127, [str(exc)]
    try:
        process = popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        env={**os.environ, "PYTHONUNBUFFERED": "1"})
    except OSError as exc:
        return 127, [str(exc)]
    tail, rest = [], b""
    while True:
        data = os.read(process.stdout.fileno(), 65536)
        if not data:
            break
        try:
            sys.stderr.buffer.write(data)
            sys.stderr.flush()
        except (AttributeError, OSError, ValueError):
            sys.stderr.write(data.decode("utf-8", "replace"))
        *lines, rest = (rest + data).replace(b"\r", b"\n").split(b"\n")
        tail = (tail + [line.decode("utf-8", "replace").rstrip() for line in lines if line.strip()])[-TAIL_LINES:]
    if rest.strip():
        tail = (tail + [rest.decode("utf-8", "replace").rstrip()])[-TAIL_LINES:]
    process.stdout.close()
    return process.wait(), tail


def launch_log():
    """launchlog.py, the one copy of this process (launcher.log): each fix done or failed, with its command."""
    loaded = sys.modules.get("sandbox_ai_launchlog")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_launchlog", HERE / "launchlog.py")
        made = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(made)
        loaded = sys.modules.setdefault("sandbox_ai_launchlog", made)
    return loaded


def run(fixes, out=say, run_command=run_one, printable=str, again="start again"):
    """FIXES done one after the other, each said with its number, its own output, and how long it took. One that
    fails stops no other (review 2026-12-21: the rest were never tried nor named): every fix is done, and when one
    the start needs failed, a ValueError at the end names each that failed (the end of its output and the command
    that tries it again) and those done; one it goes on without (a login) is said and left. Returns the ids done."""
    done, failures, done_numbers = [], [], []
    for number, item in enumerate(fixes, 1):
        out(f"fix {number}/{len(fixes)}: {item['missing']} - {what(item)}…")
        since = time.monotonic()
        failed = None
        for command in item["commands"]:
            status, tail = run_command(command, item["terminal"])
            if status == DECLINED:  # (its own question was answered with no: nothing failed, nothing to try again)
                failed = f"fix {number}/{len(fixes)} not done: you said no - nothing was changed"
                break
            if status != 0:
                took = f"{time.monotonic() - since:.0f} s"
                ended = "".join(f"\n  | {printable(line)}" for line in tail) if tail else \
                    " (what it said is above)"
                failed = (f"fix {number}/{len(fixes)} failed: {command_text(command)} ended with exit status "
                          f"{status} after {took}. Its last lines:{ended}\nTry it again with: "
                          f"{command_text(command)}")
                break
        took = f"{time.monotonic() - since:.0f} s"
        if failed and status == DECLINED:
            launch_log().info("fix", f"{item['id']}: not done: the answer was no")
        elif failed:
            launch_log().warning("fix", f"{item['id']}: failed after {took}: {launch_log().command_line(command)}: exit status "
                                        f"{status}" + (f": {' | '.join(tail[-3:])}" if tail else "")
                                 + ("" if item["needed"] else " (not needed: the start goes on without it)"))
        else:
            launch_log().info("fix", f"{item['id']}: done in {took}: {item['title']}")
        if failed and item["needed"]:  # (said now; the others are done all the same, the start then not)
            failures.append(failed)
            out(failed.split("\n", 1)[0] + (" - going on with the other fixes" if number < len(fixes) else ""))
            continue
        if failed:  # (the start goes on without it: said, never a reason to stop)
            for line in f"{failed} - not needed: going on without it".split("\n"):
                out(line)
            continue
        out(f"fix {number}/{len(fixes)} done in {time.monotonic() - since:.0f} s: {item['title']}"
            + (f" ({item['name']})" if item["name"] else ""))
        done.append(item["id"])
        done_numbers.append(f"fix {number}/{len(fixes)}")
    if failures:
        raise ValueError("\n".join(failures) + (f"\nDone: {', '.join(done_numbers)}." if done_numbers else "")
                         + f"\n(then {again}; nothing was started)")
    return done


def chosen_by_ids(fixes, ids):
    """(the offered fixes --fix-only IDS names, the ids that name none): an id is KIND:NAME as the plan says it."""
    offered = {item["id"]: item for item in fixes if item["verdict"] == "offered"}
    return [offered[i] for i in dict.fromkeys(ids) if i in offered], [i for i in dict.fromkeys(ids) if i not in offered]


def resolve(message, fixes, mode="medium", questions="all", fix_all=False, only=(), attempted=(), terminal=None,
            read=None, out=say, run_command=run_one, printable=str, about="this start", again="start again",
            flag="--fix"):
    """What happens to a refusal MESSAGE with FIXES (a Missing's): the ids done, when everything the start needs was
    done and it can be tried again - else a ValueError: the refusal with the commands that fix it (declined, no
    terminal and no --fix, only manual or refused fixes left, or a fix that failed). FIX_ALL (--fix): the offered
    ones the start needs without asking, never a choice between ways to start; ONLY (--fix-only ID...): those,
    without asking (with --fix: and what else the start needs). ATTEMPTED: the ids done before in
    this start - one that is missing again after its fix is not tried twice."""
    terminal = on_terminal() if terminal is None else terminal
    fixes = with_root(judge(unique(fixes), mode), terminal, fix_all, only)
    again_missing = [item for item in fixes if item["id"] in attempted]
    todo = [item for item in fixes if item["verdict"] == "offered" and item["id"] not in attempted]
    if not any(item["needed"] for item in todo):
        todo = []  # (only what the start goes on without is offered: what it needs is not sandbox-ai's to do)
    if again_missing or not todo:
        note = "".join(f"\n{item['missing']}: still so after its fix ran ({what(item)})" for item in again_missing)
        raise ValueError(refusal(message, fixes, flag=None if again_missing else flag, again=again) + note)
    only = [ident for ident in only if ident not in attempted]  # (what an earlier round of this start did)
    if only or fix_all:
        chosen, unknown = chosen_by_ids(todo, only)
        twice = [item["choice"] for item in chosen if item.get("choice")]
        if len(twice) != len(set(twice)):
            raise ValueError(refusal(message, fixes, flag=flag, again=again) + "\n--fix-only names two answers of "
                             "one choice: one of them")
        if unknown:
            raise ValueError(refusal(message, fixes, flag=flag, again=again) + f"\n--fix-only {', '.join(unknown)}: "
                             f"no fix of that id is offered here (offered: "
                             f"{', '.join(item['id'] for item in todo) or 'none'})")
        if fix_all:  # (what the start needs; what it goes on without only when named; never a choice unnamed)
            chosen += [item for item in todo if item not in chosen and item["needed"] and not item.get("choice")
                       and (not item["terminal"] or terminal)]
            chosen = [item for item in todo if item in chosen]  # (in the order they are done)
    elif terminal:
        chosen = ask(fixes, questions, read=read, out=out, about=about)
    else:
        chosen = []
    if not chosen:
        declined = bool(terminal) and not (only or fix_all)  # (asked on this terminal, and the answer was no)
        said = refusal(message, fixes, flag=flag, again=again, listed=declined, asked=declined)
        raise ValueError(said_on_terminal(said) if declined else said)
    if fix_all or only:
        out(f"{about} needs what is not there yet ({flag}{'' if fix_all else '-only'}: done now, without asking):")
        show_listing(fixes)
    done = run(chosen, out=out, run_command=run_command, printable=printable, again=again)
    answered = {item["choice"] for item in fixes if item.get("choice") and item["id"] in done}
    # (a way you chose for a missing thing settles it: the start without its project file needs the file trusted no more)
    settled = {item["missing"] for item in fixes if item.get("choice") and item["id"] in done}
    left = [item for item in fixes if item["needed"] and item["id"] not in done
            and item.get("choice") not in answered and item["missing"] not in settled]
    if left:  # (declined, manual or refused: what was chosen is done, the start needs the rest too)
        raise ValueError(refusal("Not started: " + "; ".join(dict.fromkeys(item["missing"] for item in left)), left,
                                 flag=flag, again=again, listed=True))
    return done


def plan_json(fixes, mode, questions):
    """The plan as `AGENT ... --fix-plan` prints it: {"fixes": [...], "questions": all|each, "mode"}; each fix with
    "command", its commands in one line as they are typed."""
    judged = judge(unique(fixes), mode)
    return {"fixes": [{**item, "command": " && ".join(command_text(command) for command in item["commands"])
                       or item.get("start") or "",
                       "text": what(item) if item["verdict"] == "offered" else item["why"]} for item in judged],
            "questions": questions if questions in QUESTIONS else QUESTIONS[0], "mode": mode}


def without_options(argv):
    """ARGV without --fix, --fix-only ID and --fix-plan, and their short forms -fx, -fo ID and -fp (before a "--"):
    what a session keeps for its later runs, which fix nothing unasked (the launcher hands it the options as they
    were typed)."""
    kept, skip = [], False
    for index, token in enumerate(argv):
        if token == "--":
            kept += argv[index:]
            break
        if skip:
            skip = False
        elif token in ("--fix-only", "-fo"):
            skip = True
        elif token not in ("--fix", "--fix-plan", "-fx", "-fp") and not token.startswith(("--fix-only=", "-fo=")):
            kept.append(token)
    return kept


# --- the host's own tools: the distribution's package command (hostinit.py) -----------------------------------

_hostinit = None


def hostinit():
    """hostinit.py: the host's package manager and which package brings a tool; Podman's init binary."""
    global _hostinit
    if _hostinit is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("sandbox_ai_hostinit_for_fixes", HERE / "hostinit.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _hostinit = loaded
    return _hostinit


def package_manager(*args, **kwargs):
    return hostinit().package_manager(*args, **kwargs)


def tool_fix(tools, missing=None, manager=None):
    """The fix for host tools that are not installed (TOOLS: their commands): the distribution's package command -
    shown where nobody can be asked; on a terminal asked about, then run with sudo (with_root). Homebrew's needs no
    root (macOS) and says so (PACKAGE_WHY; live audit 2026-12-25, R21: "brew install podman ... it needs root"): a
    host package all the same, asked about on a terminal and run by the app's Fix, never by --fix alone."""
    tools = [str(tool) for tool in tools]
    command = hostinit().install_command(tools, manager)
    said = missing or (f"{', '.join(tools)} {'is' if len(tools) == 1 else 'are'} not installed on this host")
    if not command:
        return fix("tool", ",".join(tools), said, "install " + ", ".join(tools) + " with the host's package manager",
                   manual="sandbox-ai installs no system packages")
    return fix("tool", ",".join(tools), said, "install it" if len(tools) == 1 else "install them", [command],
               manual=ROOT_WHY if command[:1] == ["sudo"] else PACKAGE_WHY)


def tools_missing(tools):
    """The refusal of a command or a part of a start (the browser, a service, ARTEX, Cairn, the SSH proxy) whose
    host TOOLS are not installed: "Required tool missing: TOOL", as it was always said, with the package fix - a
    start asks about it with the rest, a command of its own through need_tools (dead-end audit r4, Q2)."""
    tools = [str(tool) for tool in tools]
    return Missing(f"Required tool missing: {tools[0]}", [tool_fix(tools)])


def need_tools(tools, said, about="this command", again="run it again", yes=False, which=None, **resolving):
    """The host tools TOOLS a command of sandbox-ai's own needs (build, vpn check, mcp add --build: Podman): [] when
    all are installed. Else SAID is refused as a start refuses what it lacks (resolve: tool_fix's package command,
    whatever it offers; YES: the command's --yes), and what was done is returned - the command goes on. Missing
    (its fixes: the package fix, for --json) when the tools are still not there. RESOLVING: resolve's own (tests)."""
    import shutil
    lacking = [str(tool) for tool in tools if not (which or shutil.which)(str(tool))]
    if not lacking:
        return []
    item = tool_fix(lacking)
    try:
        return resolve(said, [item], fix_all=bool(yes), about=about, again=again, flag=None, **resolving)
    except ValueError as exc:
        raise Missing(str(exc), [item]) from None


def init_fix(what=""):
    """The fix for Podman's init binary (catatonit), which a container of an image without an init of its own needs
    from the host (hostinit.py): the distribution's package command, shown."""
    return tool_fix([hostinit().INIT_NAME], missing=f"{hostinit().INIT_NAME}, the init binary Podman's --init takes "
                    "from this host, is not installed" + (f" ({what} needs it)" if what else ""))
