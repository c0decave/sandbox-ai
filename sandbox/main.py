#!/usr/bin/env python3
"""sandbox-ai: one command for everything - the dispatcher of the command line.

`sandbox-ai --help` (help_text) lists every command once, grouped as Docker groups its own: the agents, the commands
used every day, the management commands (each with subcommands, their help laid out by helpstyle.py), the other
commands. The syntax of each is in its own --help.
"""
import os
import sys

# Only os and sys are imported here: `--version`, `--help` and an agent's start (which runs the launcher in a process
# of its own) need nothing else, and pathlib (re, fnmatch, urllib.parse), contextlib, importlib.util and shutil cost
# 15 ms of every command. The commands that need them import them where they use them (HERE is the folder as text;
# here() is it as a Path).
HERE = os.path.dirname(os.path.realpath(__file__))


def here():
    """HERE as a Path (pathlib is loaded only for those who ask; a test may set HERE to a Path)."""
    from pathlib import Path
    return Path(HERE)


PYTHON_COMMANDS = {"claude": ("agent_sandbox.py", "claude"), "codex": ("agent_sandbox.py", "codex"),
                   "opencode": ("agent_sandbox.py", "opencode"), "opencode2": ("agent_sandbox.py", "opencode2"),
                   "hermes": ("agent_sandbox.py", "hermes"),
                   "dsh": ("agent_sandbox.py", "dsh"), "qwen": ("agent_sandbox.py", "qwen"),
                   "goose": ("agent_sandbox.py", "goose"), "openhands": ("agent_sandbox.py", "openhands"), "nanobot": ("agent_sandbox.py", "nanobot"), "letta": ("agent_sandbox.py", "letta"), "pi": ("agent_sandbox.py", "pi"), "omp": ("agent_sandbox.py", "omp"), "vibe": ("agent_sandbox.py", "vibe"), "zcode": ("agent_sandbox.py", "zcode"),
                   "session": ("sessions.py",), "board": ("board_bundle.py",), "checkpoint": ("checkpoints.py",),
                   "list": ("starts.py", "list"), "ps": ("starts.py", "ps"), "rename": ("starts.py", "rename"),
                   "attach": ("starts.py", "attach"), "shell": ("starts.py", "shell"), "pause": ("starts.py", "pause"),
                   "resume": ("starts.py", "resume"), "stop": ("starts.py", "stop"), "delete": ("starts.py", "delete"),
                   "gc": ("starts.py", "gc"),
                   "mcp": ("mcp.py",), "bridge": ("bridge.py",), "bridge-stub": ("bridge.py", "--stub"), "wizard": ("wizard.py",), "login": ("login.py",), "plugins": ("plugins.py",), "kits": ("kitctl.py",), "doctor": ("doctor.py",), "logs": ("logs.py",),
                   "activity": ("activity.py",),
                   "privacy-check": ("privacy.py", "check"), "net": ("net.py",), "notify": ("notify.py",),
                   "approvals": ("approvals.py",), "packages": ("packages.py",), "dns-lists": ("dns_lists.py",), "secret-guard": ("secret_guard.py",), "canaries": ("canary.py",), "safeguards": ("safeguards.py",), "secrets": ("secret_store.py",), "ssh-keys": ("ssh_keys.py",), "llm": ("llm.py",), "vpn": ("vpn.py",), "hosts": ("hosts.py",), "web": ("webui.py",), "defaults": ("defaults_cmd.py",), "keep": ("keep.py",), "team": ("team.py",), "agents": ("agents_live.py",), "browser": ("browser_live.py",), "tor": ("tor_live.py",), "service": ("service_live.py",), "presets": ("presets.py",), "prompts": ("prompts.py",), "demo-device": ("demo_device.py",), "git-logins": ("git_logins.py",), "publish-logins": ("publish_logins.py",), "identities": ("identities.py",), "completion": ("completion.py",), "__complete": ("completion.py", "__complete"),
                   "images": ("images.py",), "devices": ("devices.py",), "limits": ("devices.py", "--limits"),
                   "workspace": ("workspaces.py",), "toolchain": ("toolchains.py",), "usage": ("usage.py",),
                   "rules": ("rules_cmd.py",), "cairn": ("cairn_workers.py",), "mode": ("mode_cmd.py",), "pentest": ("pentest_mode.py",),
                   "top": ("monitor.py", "top"), "stats": ("monitor.py", "stats"),
                   "report": ("report.py",), "scan": ("lint.py",), "schedule": ("schedule.py",), "spend": ("spend.py",), "supply-chain": ("supply_chain.py",), "models": ("cloud_models.py",), "artex": ("artex.py",),
                   "install": ("install.py",), "uninstall": ("uninstall.py",), "outdated": ("outdated.py",),
                   "why": ("why.py",), "folder": ("folders.py",), "policy": ("policy_cmd.py",)}


# `sandbox-ai --help`: every command of the dispatcher once (tests/test_main_help.py checks it), in Docker's groups.
USAGE = ("Usage:  sandbox-ai [OPTIONS] COMMAND\n"
         "        sandbox-ai AGENT [OPTIONS] [-- AGENT ARGS]")
TAGLINE = "Coding agents in sandboxes: sealed off, watched, asked before anything leaves."
HELP = (
    ("Agents", (
        ("claude", "Start Claude Code in a sandbox"),
        ("codex", "Start Codex in a sandbox"),
        ("opencode", "Start OpenCode in a sandbox"),
        ("opencode2", "Start OpenCode 2 in a sandbox"),
        ("hermes", "Start Hermes Agent in a sandbox"),
        ("dsh", "Start DeepSeek Harness in a sandbox"),
        ("qwen", "Start Qwen Code in a sandbox"),
        ("goose", "Start Goose in a sandbox"),
        ("openhands", "Start OpenHands in a sandbox"),
        ("nanobot", "Start nanobot in a sandbox"),
        ("letta", "Start Letta Code in a sandbox"),
        ("pi", "Start Pi in a sandbox"),
        ("omp", "Start oh-my-pi in a sandbox"),
        ("vibe", "Start Mistral Vibe in a sandbox"),
        ("zcode", "Start ZCode in a sandbox"))),
    ("Common Commands", (
        ("list, ps", "What runs and what is kept, grouped by start"),
        ("attach", "Attach this terminal to a start (detach: Ctrl-b d)"),
        ("shell", "Your shell in a running start, under its rules"),
        ("pause", "Freeze a running start"),
        ("resume", "Thaw a paused start, or start a kept one again"),
        ("stop", "Stop a start, or every start of yours on this host"),
        ("delete", "Remove a stopped start with its HOME"),
        ("rename", "Give a start another name"),
        ("logs", "Blocked egress and file access, with suggestions"),
        ("activity", "What the agents did: prompts, tools, files, network"),
        ("login", "Log in inside a sandbox; kept for all sandboxes"),
        ("build", "Build the agent images and the others a start needs"),
        ("install", "Images, MCP servers, toolchains: all, nothing or a part"))),
    ("Management Commands", (
        ("agents", "More agents for a start, each in a terminal; swap its agent"),
        ("approvals", "Answer what running sandboxes ask"),
        ("artex", "ARTEX (--artex): its console's password and its kept data"),
        ("board", "A board or session as one file; take one in"),
        ("bridge", "Let one running session reach another"),
        ("browser", "The sandbox's own browser for a running start, now"),
        ("cairn", "Cairn's board: how each harness fares as its worker"),
        ("canaries", "Decoy files of the runs, and what happened to them"),
        ("checkpoint", "The workspaces as they were; undo what an agent did"),
        ("defaults", "Your defaults for every start (defaults.json)"),
        ("demo-device", "A virtual device to try the device rules"),
        ("devices", "Hand devices to a running sandbox"),
        ("folder", "Make a folder of this host that a start names (a --mount)"),
        ("git-logins", "Git logins for pushes; give a running sandbox one"),
        ("hosts", "Other machines (LXC containers) managed over SSH"),
        ("identities", "Commit identities with their logins"),
        ("images", "The agent images, their extensions, your images"),
        ("kits", "See and change kits (skills, plugins)"),
        ("llm", "LLM servers, local or remote, for --llm; their traffic"),
        ("mcp", "MCP server sandboxes"),
        ("net", "Change what a running sandbox may reach; the kill switch"),
        ("notify", "Questions and alarms to your phone: ntfy, Telegram, WhatsApp"),
        ("dns-lists", "DNS blocklists you tick; the names they refused"),
        ("packages", "The package guard: known malicious packages, your allow-list"),
        ("policy", "The administrator's policy of this host, as a start meets it"),
        ("presets", "Ready setups to start an agent with"),
        ("prompts", "The prompt library: instructions and first prompts"),
        ("publish-logins", "Package registry logins, used by the proxy"),
        ("rules", "Check rulesets, show a start's, reload a running one's"),
        ("schedule", "Start an agent on a timetable or a trigger; its reports"),
        ("secret-guard", "Secrets in outgoing requests: what is found, your allow-list"),
        ("secrets", "API keys and tokens in your keyring; give a run one"),
        ("service", "A service beside a running start, now"),
        ("session", "Sessions: copy or move one; its memory and files, exported"),
        ("spend", "What the model requests cost; budgets that stop a run"),
        ("ssh-keys", "SSH keys the agent never sees: their MCP server, the log"),
        ("stats", "What the runs used over time, by project, run or agent"),
        ("supply-chain", "Check a project's dependencies and CI for supply-chain risks"),
        ("team", "A team of agents, one sandbox each, with a task board"),
        ("toolchain", "Build tools (Go, Rust, a JDK ...) mounted into a sandbox"),
        ("tor", "Whether a start's Tor works: its circuits, from tor itself"),
        ("vpn", "VPN profiles for --vpn (WireGuard, OpenVPN, Tor ...)"),
        ("web", "The web interface (HTTPS, password and TOTP)"),
        ("wizard", "Project setup: create, edit and trust its configuration"),
        ("workspace", "Hand a host folder or file to a running sandbox"))),
    ("Commands", (
        ("completion", "Tab completion for your shell"),
        ("doctor", "Check the host, settings files and kept sessions"),
        ("gc", "Remove leftovers and old kept starts"),
        ("help", "Show this help, or the help of a command"),
        ("keep", "What a running start got, saved into its project file"),
        ("limits", "Change a running sandbox's limits"),
        ("mode", "Change a running sandbox's security mode"),
        ("models", "The cloud models of each agent and their effort levels"),
        ("outdated", "What runs and has an update: MCP servers, toolchains, images"),
        ("pentest", "Pentest Mode of a running sandbox: every restriction lifted"),
        ("plugins", "Install the plugins the kits declare; every marketplace"),
        ("privacy-check", "What the next push would publish that should stay private"),
        ("report", "One report of runs: stats, network, security"),
        ("safeguards", "What the safeguards refused or ended, why, the fix"),
        ("scan", "Hidden text and instructions to the model in files"),
        ("top", "The system monitor: CPU, memory, IO, network per run"),
        ("uninstall", "Remove this installation; --purge: also its data"),
        ("update", "Update an installation made by install.sh (signed)"),
        ("usage", "What a running sandbox uses: CPU, memory, processes"),
        ("version", "Show the version; --verbose: install place, release keys"),
        ("why", "Why a sandbox ended: by what, its last lines, what to do"))),
    ("Global Options", (
        ("-h, --help", "Show this help"),
        ("-V, --version", "Show the version"),
        ("--color WHEN", "Colour: auto (on a terminal, the default), always, never"),
        ("-nc, --no-color", "Without colour (also NO_COLOR=1); after a command too"),
        ("--debug", "Debug mode: notes of actions that worked, debug lines"))),
)
# Commands that reach another user's start for root (USER:NAME, --user USER; allusers.py).
OTHER_USER_COMMANDS = ("stop", "logs", "report", "list", "ps")
# Commands whose start may be HOST:NAME - a start of a host of `sandbox-ai hosts` (as bridge and session take it): run
# there (hosts run HOST ...), as the app and the web interface do for a host's sandboxes. Before, "no start named
# nas:web; nothing runs" (dead-end round R19).
HOST_RUN_COMMANDS = ("limits", "usage", "devices", "checkpoint", "service", "pentest",
                     # (and the commands of a start itself - dead-end round R22: "nothing named nas:web runs or is kept")
                     "attach", "shell", "pause", "resume", "stop", "delete", "rename", "why", "keep")
# The `session` subcommands whose start may be HOST:NAME so too (copy, move and import name a host of their own).
SESSION_HOST_RUN = ("attach", "pause", "resume", "stop", "delete", "status", "options", "parts", "duplicate", "memory",
                    "files")
# The same for the commands whose start stands at one place only - SUBCOMMAND RUN (or --run RUN): net, secrets give,
# git-logins give, approvals blocked ... and mode RUN MODE. Before, "no start named nas:web; nothing runs" there too
# (dead-end round R25). {command: (its subcommands that name a start first, or None: the first word is the start)}.
HOST_RUN_PLACES = {"net": ("show", "untaint", "resume-writes", "peek", "cut", "stop", "allow", "revoke"),
                   "secrets": ("give", "revoke", "list"), "git-logins": ("give", "revoke", "list"),
                   "approvals": ("blocked", "decided", "kinds", "profile", "all", "allow", "deny", "list", "history"),
                   "mode": None,
                   # (the kits and plugins given to a running start - review 0.2.92 mcp r2: "nothing named nas:web")
                   "kits": ("attach", "detach", "restart-agent"), "plugins": ("attach", "detach")}
# The `mcp` subcommands that name a start (NAME START, --for START, exchange START): HOST:START runs there (mcp_on_host).
MCP_HOST_RUN = {"attach": "start", "detach": "start", "change": "start", "exchange": "start", "start": "for_start"}
# Commands for sandbox-ai's own use, not shown: the bridge's stub in a sandbox, the shell completion's questions.
HIDDEN = {"bridge-stub", "__complete"}


COLOUR_CHOICES = ("auto", "always", "never")
# Commands whose words after these run elsewhere, taken as they are: a sandbox-ai on another host (hosts run NAME ...).
PASSED_ON = {("hosts", "run"): 1}


def colour_options(argv):
    """(ARGV without sandbox-ai's own colour options, the choice: "auto", "always", "never" or None). They are taken
    before the command (--no-color, -nc, --color WHEN, --color=WHEN) and after it (--no-color, --color WHEN), up to
    "--" - an agent's own arguments after it are never touched - and not from the words a command passes on to run
    elsewhere (hosts run NAME ...). -nc after a command stays the command's: an agent's --no-config, list's and
    doctor's own --no-color. A --color with a value it does not know stays too (the command says what is wrong)."""
    argv, choice, kept, index = list(argv), None, [], 0
    command, before_command = None, True
    stop = argv.index("--") if "--" in argv else len(argv)
    while index < stop:
        word = argv[index]
        if command is not None and (command, word) in PASSED_ON and index > 0:
            stop = min(stop, index + 1 + PASSED_ON[(command, word)])
            kept.append(word)
            index += 1
            continue
        if word in ("--no-color", "--no-colour") or (word == "-nc" and before_command):
            choice = "never"
        elif word.startswith(("--color=", "--colour=")) and word.split("=", 1)[1] in COLOUR_CHOICES:
            choice = word.split("=", 1)[1]
        elif word in ("--color", "--colour") and index + 1 < stop and argv[index + 1] in COLOUR_CHOICES:
            choice = argv[index + 1]
            index += 1
        else:
            if before_command and not word.startswith("-"):
                command, before_command = word, False
            kept.append(word)
        index += 1
    return kept + argv[stop:], choice


def debug_option(argv):
    """(ARGV without --debug, whether it was given): sandbox-ai's debug mode, before the command or after it, up to
    "--" (an agent's own arguments after it are never touched) and not in the words a command passes on to run
    elsewhere (hosts run NAME ...) nor in those of a hidden command (a Tab press). Without it a command that worked
    says only its result: its notes (a risk you chose and what it means, where to look, what was kept) go to
    launcher.log (launchlog.note)."""
    argv, wanted, kept, index, command = list(argv), False, [], 0, None
    stop = argv.index("--") if "--" in argv else len(argv)
    while index < stop:
        word = argv[index]
        if command is not None and ((command, word) in PASSED_ON or command in HIDDEN):
            stop = index if command in HIDDEN else min(stop, index + 1 + PASSED_ON[(command, word)])
            if command not in HIDDEN:
                kept.append(word)
                index += 1
            continue
        if word == "--debug":
            wanted = True
        else:
            if command is None and not word.startswith("-"):
                command = word
            kept.append(word)
        index += 1
    return kept + argv[index:], wanted


def apply_colour(choice):
    """The colour CHOICE for this process and every program it starts (the commands' scripts, the agents' launcher,
    build_image.sh, install.sh): never sets NO_COLOR, always FORCE_COLOR (over NO_COLOR: the option is the later
    choice), auto or None leave the environment as it is (textout.colour_enabled decides)."""
    if choice == "never":
        os.environ.pop("FORCE_COLOR", None)
        os.environ["NO_COLOR"] = "1"
    elif choice == "always":
        os.environ.pop("NO_COLOR", None)
        os.environ["FORCE_COLOR"] = "1"


def textout():
    """textout.py (styles, colour only where it belongs): the one copy of this process."""
    loaded = sys.modules.get("sandbox_ai_textout")
    if loaded is None:
        made = new_module("sandbox_ai_textout", os.path.join(HERE, "textout.py"))
        made.__spec__.loader.exec_module(made)
        loaded = sys.modules.setdefault("sandbox_ai_textout", made)
    return loaded


SAID = [None]  # (what say() said last: the error of a --json command refused before it ran - refused())


def say(text):
    """One of sandbox-ai's own messages on standard error (an error red, a warning yellow on a terminal), folded at a
    terminal's width (textout.fitted - the dispatcher's own, said before a command runs: build's note ran past 80
    columns; cli review R5)."""
    SAID[0] = text
    shown = textout().message(text, stream=sys.stderr)
    if not isinstance(sys.stderr, LastLines):  # (a command's standard error folds its messages itself)
        room = terminal_columns(sys.stderr)
        shown = textout().fitted(shown, room) if room else shown
    print(shown, file=sys.stderr)


def plain_output():
    """True when standard output gets no colour (textout.colour_enabled's rules: NO_COLOR, FORCE_COLOR, a terminal
    that is not dumb): a page for it is the text as it is, without loading textout.py (re, shutil, time)."""
    if os.environ.get("NO_COLOR"):
        return True
    if os.environ.get("FORCE_COLOR"):
        return False
    return not (bool(getattr(sys.stdout, "isatty", lambda: False)()) and os.environ.get("TERM", "") != "dumb")


def help_columns(fallback=100):
    """The terminal's columns as shutil.get_terminal_size says them (COLUMNS, else standard output's terminal, else
    FALLBACK) - without shutil, which --help and --version never load (test_performance_core_r2)."""
    try:
        columns = int(os.environ.get("COLUMNS", "0"))
    except ValueError:
        columns = 0
    if columns > 0:
        return columns
    try:
        columns = os.get_terminal_size(sys.__stdout__.fileno()).columns
    except (AttributeError, ValueError, OSError):
        columns = 0
    return columns or fallback


def show_help(text):
    """A help page on standard output, coloured on a terminal (textout.help_page); one written by hand that is wider
    than the terminal laid out anew within it (helpstyle.fitted)."""
    width = help_columns()
    # (never wider than a parser's page either - 100 columns at most - on a wide terminal: cli review R3)
    if any(len(line) > min(width, 100) for line in text.split("\n")):
        install_help_style()
        text = sys.modules["sandbox_ai_helpstyle"].fitted(text, max(40, min(width, 100) - 2))
    print(text if plain_output() else textout().help_page(text, stream=sys.stdout))


def help_text():
    """`sandbox-ai --help`: one line per command, the names in one column."""
    column = max(len(name) for _, rows in HELP for name, _ in rows) + 4
    lines = [USAGE, "", TAGLINE]
    for title, rows in HELP:
        lines += ["", f"{title}:", *(f"  {name}".ljust(column) + text for name, text in rows)]
    return "\n".join(lines + ["", "Run 'sandbox-ai COMMAND --help' for more information on a command."])


# The commands with a `list` that run it when given alone (approvals does it itself: also with --json alone).
LISTED_ALONE = {"mcp", "vpn", "llm", "secrets", "identities", "hosts", "presets", "devices", "canaries", "net",
                "git-logins", "publish-logins", "ssh-keys", "board", "bridge", "checkpoint", "notify", "prompts",
                "schedule", "service", "session", "team", "toolchain", "workspace"}
# The commands whose one look is the thing to do alone (policy: show it; stats: the usage; cairn: its workers), and
# those that need a subcommand and show their help alone, as `docker network` does - never argparse's "the following
# arguments are required: command" (cli review R3; R5: a command that has a list lists alone, as above).
SHOWN_ALONE = {"policy": ["show"], "stats": ["usage"], "cairn": ["workers"]}
HELP_ALONE = {"agents", "artex", "browser", "demo-device", "folder", "rules", "tor", "web"}


def version():
    with open(os.path.join(HERE, "agent_sandbox.py")) as source:  # (a line at a time: 1.1 MB, __version__ near the top)
        for line in source:
            if line.startswith("__version__ = "):
                return line.rstrip("\n").split('"')[1]
    return "unknown"


# How a ready-made package of sandbox-ai was made (PACKAGING beside sandbox/, written by its build): it is updated
# by the release's new package (updates.py, package_update.py: it replaces itself), not by install.sh.
PACKAGES = {"pyz": "sandbox-ai.pyz", "appimage": "the AppImage (sandbox-ai-ARCH.AppImage)",
            "macos-app": "the macOS app (sandbox-ai-ARCH.dmg)"}


def packaging():
    """'pyz', 'appimage', 'macos-app' or None (a checkout, install.sh, pip)."""
    try:
        kind = (here().parent / "PACKAGING").read_text().strip()
    except (OSError, UnicodeDecodeError):
        return None
    return kind if kind in PACKAGES else None


def self_update_way():
    """How this copy is updated when install.sh did not install it (a package, a pip installation): "sandbox-ai
    update" where it replaces itself, else the command that does (updates.manual_way)."""
    updates = module("updates")
    return updates.manual_way(updates.installation())


# The agents' launcher keeps a process of its own (python -I agent_sandbox.py AGENT ...): net, the app and the
# sessions recognise a running start by that command line in /proc.
EXECUTED = ("agent_sandbox.py",)


def executed_script(script):
    """The file that runs SCRIPT in a process of its own: launcher/agent_sandbox.py, which runs agent_sandbox.py from
    its cached bytecode under the same name (a script Python runs itself is compiled anew: 55 ms of every start);
    SCRIPT itself in a copy without it."""
    from pathlib import Path
    return Path(executed_path(script))


def executed_path(script):
    """executed_script(SCRIPT) as text (no pathlib: an agent's start only execs it)."""
    stub = os.path.join(HERE, "launcher", script)
    return stub if os.path.isfile(stub) else os.path.join(HERE, script)


def new_module(name, path):
    """A new module NAME for the file PATH, not yet run (importlib.util.spec_from_file_location and module_from_spec,
    which importlib.util re-exports from importlib's own frozen modules: its import is contextlib, functools and
    collections - 3 to 6 ms of every command that loads a script or a module); the file runs with
    module.__spec__.loader.exec_module(module)."""
    try:
        from _frozen_importlib import module_from_spec
        from _frozen_importlib_external import spec_from_file_location
    except ImportError:  # not CPython
        from importlib.util import module_from_spec, spec_from_file_location
    return module_from_spec(spec_from_file_location(name, path))


def run_script(path, args):
    """Runs the command script PATH as __main__ with ARGS in this process, as `python -I PATH ARGS` would (the
    same interpreter, flags and environment) - without a second interpreter start, and from its cached bytecode
    (__pycache__, written by install.sh's compileall) instead of compiling it anew: what the app's polls, which
    run a command every few seconds, wait for. Its exit status is the script's (sys.exit), 0 when it just ends."""
    script = new_module("__main__", path)
    sys.argv = [str(path), *args]
    sys.modules["__main__"] = script
    try:
        script.__spec__.loader.exec_module(script)
    except SystemExit as exc:
        # A command that failed because a secret was to be kept in files without a primary password (secrets set,
        # vpn add ...): the exit status 3, which a program (the app) tells from every other failure.
        shared = sys.modules.get("sandbox_ai_secret_keys")
        if exc.code == 1 and shared is not None and getattr(shared, "refused_no_password", False):
            raise SystemExit(3) from None
        raise
    return 0


def full_said(command, call):
    """CALL() (a command's run), a full file system (an OSError ENOSPC or EDQUOT naming its file, which the command
    did not catch itself) said in one line - what could not be written, which file system, the fix
    (agent_sandbox.full_text) - instead of a Python traceback: `defaults set`, `notify add`, `identities add` ...
    caught their own errors only. A name too long for the file system (ENAMETOOLONG) likewise, the name cut."""
    import errno
    try:
        return call()
    except EOFError:
        # A question nobody can answer (input() or getpass at the end of standard input: a script, the app, `hosts
        # run` without a terminal) and no check of the command before it: one line, never a traceback (audit r3, C1).
        print(f"sandbox-ai {command}: it asks a question, and there is no terminal to answer on (standard input "
              f"ended): run it in a terminal, or give the option that answers it (sandbox-ai {command} --help)",
              file=sys.stderr)
        return 2
    except OSError as exc:
        if exc.errno == errno.ENAMETOOLONG:
            # (pathlib's is_dir/is_file raise it up to Python 3.13: logs, privacy-check, supply-chain check ... with
            # a name of thousands of characters ended in a traceback - weekly review 2026-12-27, R2-B)
            name = "".join(char for char in str(exc.filename or "") if char.isprintable())
            shown = name if len(name) <= 80 else f"{name[:60]}...{name[-16:]}"
            print(f"sandbox-ai {command}: {shown or 'a name'}: the name is too long for the file system "
                  f"({len(name)} characters)", file=sys.stderr)
            return 2
        if exc.errno not in (errno.ENOSPC, errno.EDQUOT) or not exc.filename:
            raise
        try:
            text = module("agent_sandbox").full_text(exc)
        except Exception:  # noqa: BLE001 - the words only: Python's own then
            raise exc from None
        if not text:
            raise
        print(f"sandbox-ai {command}: {text}", file=sys.stderr)
        return 1


def launch_log():
    """launchlog.py, the one copy of this process (launcher.log)."""
    loaded = sys.modules.get("sandbox_ai_launchlog")
    if loaded is None:
        made = new_module("sandbox_ai_launchlog", os.path.join(HERE, "launchlog.py"))
        made.__spec__.loader.exec_module(made)
        loaded = sys.modules.setdefault("sandbox_ai_launchlog", made)
    return loaded


# Commands that only look (the app runs several every few seconds): their lines are DEBUG, and one that fails is said
# once until it says something else (launchlog.changed). The first word after the command decides for the others.
LOOKING_COMMANDS = {"why", "list", "ps", "logs", "activity", "usage", "top", "stats", "safeguards", "doctor", "completion", "__complete", "models", "policy",
                    "version", "--version", "-V"}
LOOKING_WORDS = {"list", "ls", "show", "status", "--status", "catalog", "dirs", "history", "blocked", "decided",
                 "remembered", "kinds", "traffic", "explain", "help", "watch"}
SAID_LINES = 2  # lines of what a failing command said last (its error), kept in its end line


# What acts although its first word looks: typing into an SSH session (ssh-keys watch --type) - said at INFO.
ACTING_FLAGS = {"watch": ("--type",)}


def only_looks(command, rest):
    if rest[:1] and any(flag in rest for flag in ACTING_FLAGS.get(rest[0], ())) and \
            not any(word in ("-h", "--help") for word in rest):
        return False
    return command in LOOKING_COMMANDS or bool(rest[:1]) and rest[0] in LOOKING_WORDS or \
        any(word in ("-h", "--help") for word in rest)


# One of sandbox-ai's own messages with its label: "sandbox-ai update: error: ...", "agent-sandbox: warning: ...".
SAID_LABEL = r"^(?:sandbox-ai(?: [a-z][\w./-]*)*|agent-sandbox(?: [a-z][\w-]*)?): (warning|error): "
SAID_MOST = 40  # labelled lines of one command written to launcher.log; then how many more there were


def terminal_columns(stream):
    """The width of the terminal STREAM writes to (COLUMNS where it is set), or None when STREAM is no terminal (a pipe,
    a file: what a program reads stays as it was said)."""
    try:
        if not stream.isatty():
            return None
        columns = os.environ.get("COLUMNS", "")
        return int(columns) if columns.isdigit() and int(columns) > 0 else os.get_terminal_size(stream.fileno()).columns
    except (AttributeError, OSError, ValueError):
        return None


class LastLines:
    """Standard error while a command runs: everything written goes on to STREAM - on a terminal with sandbox-ai's own
    messages marked (textout.message: an error red, a warning yellow), else unchanged; the last few whole lines are
    kept, without colour (what a command that fails said last: its error, for launcher.log). SAID(level, line): each
    of sandbox-ai's own warnings and errors (SAID_LABEL) as it is said - a command that ends well (exit status 0)
    left no trace of them in launcher.log -, held back while it is among the last HELD lines: a command that fails
    has those in its end line (no line twice; flush_said)."""

    def __init__(self, stream, keep=8, said=None, held=SAID_LINES):
        self.stream, self.keep, self.lines, self._pending = stream, keep, [], ""
        self._colour = None  # decided at the first write (a command that says nothing loads no textout)
        self._room = None  # the terminal's width (0: no terminal) - its own messages are fitted to it (textout.fitted)
        self._said, self._held, self._recent, self._count = said, held, [], 0
        self._label = None
        self._room = False  # the terminal's width (decided at the first write: None when it is no terminal)

    def write(self, text):
        shown = text
        if isinstance(text, str):
            if not self._pending and text:  # (a text that starts a line: one of sandbox-ai's messages, marked)
                if self._colour is None:
                    self._colour = textout().colour_enabled(self.stream)
                if self._room is False:
                    self._room = terminal_columns(self.stream)
                if self._colour:
                    shown = textout().message(text, True)
                if self._room is None:
                    self._room = textout().stream_columns(self.stream) or 0 if self.stream.isatty() else 0
                if self._room:
                    shown = textout().fitted(shown, self._room)
            *whole, self._pending = (self._pending + text).split("\n")
            self._pending = self._pending[-2000:]
            self.lines = [*self.lines, *(line for line in whole if line.strip())][-self.keep:]
            if self._said is not None:
                for line in whole:
                    if line.strip():
                        self._recent.append(line)
                        if len(self._recent) > self._held:
                            self._say(self._recent.pop(0))
        self.stream.write(shown)
        return len(text) if isinstance(text, str) else None

    def line_ended(self):
        """A question's line (written without its end) ended by the answer typed on the terminal: kept as a line."""
        if self._pending:
            pending, self._pending = self._pending, ""
            if pending.strip():
                self.lines = [*self.lines, pending][-self.keep:]

    def _say(self, line):
        if self._label is None:
            import re
            self._label = re.compile(SAID_LABEL)
        found = self._label.match(line.strip())
        if found is None or "\033" in line:
            return
        self._count += 1
        if self._count <= SAID_MOST:
            try:
                self._said(found.group(1).upper(), line.strip())
            except Exception:  # noqa: BLE001 - a log line never changes a command's outcome
                pass

    def flush_said(self, end_line=""):
        """The labelled lines still held, said now - but those END_LINE (the command's end line) quotes already."""
        held, self._recent = self._recent, []
        for line in held:
            if line.strip() not in end_line:
                self._say(line)
        if self._said is not None and self._count > SAID_MOST:
            try:
                self._said("WARNING", f"(and {self._count - SAID_MOST} more of its warnings and errors: not written)")
            except Exception:  # noqa: BLE001 - a log line never changes a command's outcome
                pass

    def last(self, count, own=False):
        """The last COUNT lines said (OWN: only sandbox-ai's own messages, not a tool's output)."""
        lines = [*self.lines, *([self._pending] if self._pending.strip() else [])]
        if own:
            lines = [line for line in lines if line.startswith(("sandbox-ai", "agent-sandbox: "))]
        return " | ".join(line.strip() for line in lines[-count:])

    def __getattr__(self, name):
        return getattr(self.stream, name)


class FittedOut:
    """Standard output on a terminal while a command runs: each whole line of prose wider than the terminal broken at
    its spaces (textout.fit: its rest indented by 2 more) - "no toolchain is in the store (sandbox-ai toolchain
    catalog, then: ...)" ran past 80 columns (cli review R5); a line without a space, with a carriage return or a
    cursor movement (a progress line, a screen), and a text whose line has not ended yet (a question: written when
    flushed, as input() does first) go on as they are. ROOM: the terminal's width."""

    def __init__(self, stream, room):
        import threading
        self.stream, self.room, self._pending = stream, room, ""
        self._lock = threading.Lock()  # (a command's threads print too: a progress line, a watcher)

    def write(self, text):
        if not isinstance(text, str):
            return self.stream.write(text)
        with self._lock:
            *whole, self._pending = (self._pending + text).split("\n")
            if whole:
                self.stream.write("".join(self._shown(line) + "\n" for line in whole))
        return len(text)

    def _shown(self, line):
        if "\r" in line or " " not in line.strip() or steering(line) or len(line) <= self.room:
            return line
        shown = textout()
        return line if shown.visible_len(line) <= self.room else "\n".join(shown.fit(line, self.room))

    def flush(self):
        with self._lock:
            pending, self._pending = self._pending, ""
            if pending:
                self.stream.write(pending)
        self.stream.flush()

    def __getattr__(self, name):  # (fileno, isatty, encoding, buffer ...: the terminal's own)
        return getattr(self.stream, name)


# An escape sequence that is no colour (a cursor movement, a screen cleared): its line is a screen's, never broken.
# (compiled on its first line: `re` costs every --version and --help 5 ms - test_performance_core_r2)
STEERING_PATTERN = r"\033(?:\[[0-9;?]*[A-Za-ln-z]|[^\[])"
_STEERING = []


def steering(line):
    """Whether LINE holds an escape sequence that is no colour (STEERING_PATTERN)."""
    if not _STEERING:
        _STEERING.append(__import__("re").compile(STEERING_PATTERN))
    return _STEERING[0].search(line) is not None
# What prints for a program, or draws a screen of its own: its standard output is never broken into lines.
UNFITTED = {"completion", "__complete", "top", "attach", "shell"}


def fitted_stdout(command, rest):
    """sys.stdout as FittedOut when it is a terminal and COMMAND REST prints for a human (not --json), else None."""
    if command in UNFITTED or any(word in ("--json", "-j", "--jsonl", "--raw", "--") or word.startswith("--json=")
                                  for word in rest):
        return None
    room = terminal_columns(sys.stdout)
    return FittedOut(sys.stdout, room) if room and room >= 40 else None


def json_wanted(command, rest):
    """Whether COMMAND REST was given --json (-j, --json=...) among its own words - not an agent's after a "--"; for
    `hosts run NAME -- WORDS`, among the WORDS run there (what never reached that host is said here)."""
    words = rest
    if command == "hosts" and rest[:1] == ["run"] and "--" in rest:
        words = rest[rest.index("--") + 1:]
    words = words[:words.index("--")] if "--" in words else words
    return any(word in ("--json", "-j") or word.startswith("--json=") for word in words)


# The label a message of sandbox-ai's begins with ("sandbox-ai checkpoint list: ", "sandbox-ai stop: error: "):
# a --json answer's error leaves it out, as the commands' own answers do (vpn, usage, service).
JSON_ERROR_LABEL = r"(?:sandbox-ai|agent-sandbox)(?: [A-Za-z0-9_.@/-]+){0,4}?: (?:error: )?"


def json_error(command, lines):
    """The error a failing --json command COMMAND said in LINES (what it wrote to standard error last): from its last
    line that is one of sandbox-ai's messages on (argparse's usage before it left out), without its label."""
    import re
    lines = [line.rstrip() for line in lines if line.strip()]
    label = re.compile(JSON_ERROR_LABEL)
    found = [index for index, line in enumerate(lines) if label.match(line)]
    lines = lines[found[-1]:] if found else lines[-3:]
    if lines:
        lines[0] = label.sub("", lines[0], count=1) if found else lines[0]
    return "\n".join(lines)


class Written:
    """Standard output that notes whether anything was written to it (a --json command's own answer)."""

    def __init__(self, stream):
        self._stream, self.written = stream, False

    def write(self, text):
        if text:
            self.written = True
        return self._stream.write(text)

    def __getattr__(self, name):
        if name == "buffer":
            self.written = True  # (bytes written past this wrapper: taken as an answer of the command's own)
        return getattr(self._stream, name)


def json_failure(command, status, said, out):
    """A failing --json command's answer on standard output OUT when it printed none of its own: {"ok": false,
    "error": ..., "status": N} - one shared answer for every command (cli review 0.2.92 r1, F1: mcp, net, llm, logs,
    why ... said their errors on standard error only). Standard error says it as before. Never an error itself."""
    import json
    try:
        out.write(json.dumps({"ok": False, "error": said, "status": status}) + "\n")
        out.flush()
    except (OSError, ValueError, AttributeError):  # (a reader gone, no standard output: nothing more to say)
        pass


def refused(command, rest, status):
    """STATUS of COMMAND REST that the dispatcher refused before it ran, having said why (say): with --json also the
    shared answer on standard output (json_failure) - another user's start of a user not there, a host tool it needs
    missing, the shell's folder gone (review 0.2.92 cli r2: said on standard error only)."""
    if status and json_wanted(command, rest):
        json_failure(command, status, json_error(command, (SAID[0] or "").splitlines()), sys.stdout)
    return status


def logged_command(command, rest, call):
    """CALL() - the command COMMAND REST of sandbox-ai - with what was asked and how it ended in launcher.log: its
    command line (secret values taken out), its exit status, time and, when it failed, what it said last; a command
    that changes something (stop, delete, net allow, approvals allow ...) at INFO (WARNING when it failed), one that
    only looks at DEBUG (a failure once, as INFO). Its result or exception unchanged."""
    import time
    log = launch_log()
    log.catch_threads(command)  # (a thread of the command that dies says so in launcher.log)
    looks = only_looks(command, rest)
    shown = log.command_line([command, *rest])
    shown = shown if len(shown) <= 300 else shown[:300] + "..."
    if not looks:  # (a look: its one end line says it, with SANDBOX_AI_DEBUG=1 - the app polls them)
        log.info("command", f"asked: sandbox-ai {shown}")
    begun, status, said = time.monotonic(), 1, None
    saved, printed = sys.stderr, sys.stdout
    tee = sys.stderr = LastLines(saved, said=None if looks else lambda level, line: log.log(level, "command", line))
    fitted = fitted_stdout(command, rest)
    if fitted is not None:
        sys.stdout = fitted
    watched = Written(sys.stdout) if json_wanted(command, rest) else None
    if watched is not None:
        sys.stdout = watched
    try:
        status = call()
        return status
    except SystemExit as exc:
        status = 0 if exc.code is None else exc.code
        raise
    except KeyboardInterrupt:
        status = "interrupted"
        raise
    except BaseException as exc:  # (the traceback goes to the terminal as before)
        said = log.exception_text(exc)
        raise
    finally:
        if sys.stderr is tee:
            sys.stderr = saved
        if watched is not None and sys.stdout is watched:
            sys.stdout = printed
        if fitted is not None and sys.stdout is fitted:
            sys.stdout = printed
            with __import__("contextlib").suppress(OSError, ValueError):
                fitted.flush()  # (a text without its line end, at the end: as it is - a reader gone is the caller's)
        seconds = time.monotonic() - begun
        if isinstance(status, str) and status != "interrupted":  # sys.exit("message"): said as Python exits
            status, said = 1, status
        status = 0 if status is None else status
        failed = status != 0
        if watched is not None and failed and status != "interrupted" and not watched.written:
            json_failure(command, int(status) if isinstance(status, int) else 1,
                         json_error(command, said.splitlines() if said else
                                    [*tee.lines, *([tee._pending] if tee._pending.strip() else [])]), printed)
        said = said or tee.last(SAID_LINES if failed else 1, own=not failed)
        tee.flush_said(said or "")
        text = (f"sandbox-ai {shown}: " + (f"interrupted after {seconds:.1f} s" if status == "interrupted" else
                                           f"exit status {status} after {seconds:.1f} s" if failed else
                                           f"done after {seconds:.1f} s") + (f": {said}" if said else ""))
        if looks:
            # (polled: a failure is said once until the command says something else; working again, it is noted)
            if failed:
                log.changed(("command failed", shown), f"{status}: {said}", "command", text, "INFO")
            else:
                log.debug("command", text)
                if log.state(("command failed", shown)) not in (None, "ok"):
                    log.changed(("command failed", shown), "ok", "command", None)
        else:
            log.log("WARNING" if failed and status != "interrupted" else "INFO", "command", text)
        log.flush()


def complete_unlogged():
    """True when a Tab press (`__complete`, and `completion bash|zsh|fish`, which prints a fixed text) may run without
    launcher.log's bookkeeping, which is launchlog.py's 15 ms:
    one that works logs nothing - a command that only looks writes its end line at DEBUG, so only with SANDBOX_AI_DEBUG
    - except that a success notes "ok" for a failure of the same command line that launcher.states.json holds
    ("command failed"). So: no SANDBOX_AI_DEBUG, and no failure of any looking command noted (that file does not say
    "command failed"); else the command runs logged, as every other does. One that fails with an exception runs
    again logged (it prints nothing until it has the candidates, so nothing is printed twice)."""
    if os.environ.get("SANDBOX_AI_DEBUG", "").strip():
        return False
    state = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    try:
        with open(os.path.join(state, "sandbox-ai", "launcher.states.json"), "rb") as stream:
            return b"command failed" not in stream.read()
    except OSError:
        return True


def install_help_style():
    """Every --help of the command about to run laid out as Docker lays out its own (helpstyle.install), coloured on a
    terminal: the one copy of helpstyle.py of this process, the one the commands' own parsers load."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        loaded = new_module("sandbox_ai_helpstyle", os.path.join(HERE, "helpstyle.py"))
        loaded.__spec__.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_helpstyle", loaded)
    loaded.install()


def module(name):
    loaded = new_module(f"sandbox_{name}_for_main", os.path.join(HERE, f"{name}.py"))
    loaded.__spec__.loader.exec_module(loaded)
    return loaded


def verbose_version():
    """Where this copy lives, which keys its updates must be signed by, and whether the policy demands it."""
    print(f"sandbox-ai {version()}")
    import contextlib
    print(f"installed in: {here().parent}")
    keys = module("release_keys")
    try:
        trusted = keys.load()
    except ValueError as exc:
        trusted = None
        print(f"release keys: unreadable: {exc}")
    if trusted is not None:
        print(f"release keys ({keys.SIGNERS}): {len(trusted) or 'none'}")
        for kind, key in trusted:
            print(f"  {keys.fingerprint(key)} ({kind})")
    try:
        required = module("agent_sandbox").load_policy().get("require_signed_updates", False)
    except ValueError as exc:
        required = None
        print(f"policy: {exc}")
    package = packaging()
    if package or not (here().parent / "install.sh").is_file():
        # (hosts.installation reads these lines: "package: " and "updates: not through install.sh" say the kind,
        # "self-update: yes" that this copy's own `sandbox-ai update` replaces it - the releases after 0.1.98)
        way = self_update_way()
        if package:
            print(f"package: {package}")
            print("updates: " + ("the signed release replaces it (sandbox-ai update)" if way == "sandbox-ai update"
                                 else way))
        else:
            print("updates: not through install.sh (a pip installation: "
                  f"{'the signed wheel of the release, sandbox-ai update' if way == 'sandbox-ai update' else way})")
        print(f"self-update: {'yes' if way == 'sandbox-ai update' else 'no'}")
    elif trusted:
        print("updates: must be signed by one of these keys (sandbox-ai update)")
    elif required:
        print("updates: refused: the administrator's policy requires signed updates, but no release key is trusted")
    else:
        print("updates: checked against SHA256SUMS only (no release key yet)")
    if required:
        print("policy: signed updates required (require_signed_updates); --allow-unsigned is refused")
    with contextlib.suppress(Exception):  # (hosts list reads it: each host's update mode)
        print(f"update mode: {module('updates').settings()['mode']}")
    with contextlib.suppress(Exception):  # (hosts list reads it: what its last outdated check or listing found)
        count, when = module("outdated").last_count()
        if count is not None:
            print(f"outdated: {count} (as of {time_text(when)}; sandbox-ai outdated)")
    with contextlib.suppress(Exception):  # (hosts list reads it: the update of what runs that goes on there now)
        running = module("outdated").running_update()
        if running is not None:
            print(f"updating: {module('outdated').running_text(running) or 'yes'} (sandbox-ai outdated --follow)")
    return 0


def time_text(seconds):
    """A time as every command shows one: this machine's, to the minute ("2026-12-30 14:05"; an ISO time in UTC
    before - review R4); "?" for none. (hosts.installation reads only the count before it.)"""
    import time
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(seconds)) if isinstance(seconds, (int, float)) else "?"


HOMES = ("/home/", "/root/", "/Users/", "/var/home/")


UPDATE_HELP = """Usage:  sandbox-ai update [OPTIONS] [install.sh's other options]
        sandbox-ai update --all [--yes] [--dry-run] [--json] [--newest] [--no-restart] [--hosts [HOST,...|all]]
        sandbox-ai update mode [off|notify|download|auto] [--at HH:MM[-HH:MM]] [--source URL] [--json]

Update this installation to the newest signed release (install.sh, as the same kind of installation: a
system one under its prefix, a user's own for that user). The .pyz, the AppImage, the macOS app and a
pip installation replace themselves with their file of the release (checked the same way).

Options:
  --all              Everything in one go: sandbox-ai itself (signed; the new version does the rest),
                     the MCP servers and toolchains installed (the catalogs read now, signatures
                     checked), the images the starts here use (never all of them), then the running
                     sessions on an older image restarted. The plan first, asked once
  --yes              With --all: without the questions (the plan, the restart)
  --dry-run          With --all: only the plan
  --json             With --all: the plan and the result as JSON (with --yes or --dry-run)
  --newest           With --all: Claude Code, Codex, OpenCode and team at the newest npm release
  --no-restart       With --all: leave the running sessions on their older image
  --hosts [LIST]     With --all: also on these hosts (HOST,HOST or all), each by its own update
  --check            Show the installed and the newest version and its signature; change nothing
                     (every copy, a git checkout too)
  --apply            Install the release update mode download fetched (checked again first)
  --install          Download the newest signed release now, check it and install it (what the app's
                     Install now does; nothing runs in a terminal)
  --rollback         Back to the version before (install.sh keeps the last 2 in versions/; a package
                     keeps the one before its last update)
  --while-running    With --apply, --install or --rollback: also while sandboxes, sessions or MCP servers
                     run (they go on with the version they started with)
  --scheduled        What the update timer runs: the daily check, the download, the install in the window
  --version X.Y.Z    This release instead of the newest
  --source URL       The repository with the releases (Gitea, Forgejo or https://github.com/OWNER/REPO)
  --force            Reinstall the same version
  --allow-downgrade  Install a release older than the installed one
  --user             A user's own installation (also when root updates it)
  --system           A system installation (under --prefix DIR)
  --prefix DIR       The prefix of a system installation
  --uninstall        Remove the installation, its command links and the PATH block
  -h, --help         Show this help

Update mode (sandbox-ai update mode --help): off, notify (the default: a check once a day, a newer
signed release announced), download (also fetched and checked: --apply installs it), auto (also
installed in a window while nothing runs).

The package guard's copy of the known malicious packages is refreshed along with an update and by the
update timer once a day (the signed copy of the release source if it publishes a newer one, else OSV's
dumps built here; also in update mode off, unless packages_sync is off; sandbox-ai packages), and so are
the DNS blocklists you ticked (downloaded from their projects, at most once a day; the update says so;
sandbox-ai dns-lists).

Other hosts: sandbox-ai hosts update NAME (their own signed update), or sandbox-ai hosts update NAME
--from-here (this machine's copy, no release server needed); sandbox-ai hosts update NAME --mode MODE
sets a host's own update mode.

Examples:
  sandbox-ai update --check  the installed and the newest version; nothing changes
  sandbox-ai update          the newest signed release
  sandbox-ai update --all    sandbox-ai, MCP servers, toolchains, the images in use, the restart
  sandbox-ai update mode auto  install new signed releases at night, while nothing runs"""
VERSION_HELP = """Usage:  sandbox-ai version [OPTIONS]

Show the installed version.

Options:
  -v, --verbose  Also where it is installed, the release keys its updates must be signed by and how it
                 is updated
  -h, --help     Show this help

Run 'sandbox-ai --help' for all commands."""


def installation_mode(rest, here=None, euid=None, writable=None):
    """`update` ARGS with the kind of installation this copy is (install.sh decides by who runs it: root makes a
    system installation, anyone else one of their own): a system one (PREFIX/lib/sandbox-ai/versions/X) is
    updated as such (--system --prefix PREFIX), a user's own stays theirs when root updates it (--user). A
    ValueError when a system installation would be updated by someone who cannot write it."""
    from pathlib import Path
    here = Path(here or HERE)
    euid = os.geteuid() if euid is None else euid
    writable = writable or (lambda path: os.access(path, os.W_OK))
    # --uninstall and --check act on an installation too: the one this copy belongs to, unless one is named.
    given = any(arg in ("--user", "--system", "--prefix") or arg.startswith("--prefix=") for arg in rest)
    if given or here.parent.parent.name != "versions":
        return list(rest)
    data = here.parent.parent.parent
    if data.name == "sandbox-ai" and data.parent.name == "lib" and not str(data).startswith(HOMES):
        prefix = data.parent.parent
        if euid != 0 and not writable(data) and "--check" not in rest:  # (a check changes nothing)
            raise ValueError(f"this is a system installation ({data}): update it as root: sudo sandbox-ai update")
        return ["--system", "--prefix", str(prefix), *rest]
    return ["--user", *rest] if euid == 0 else list(rest)


# The folders tools are usually in (Homebrew on Apple silicon and Intel, the user's own): added behind the PATH
# sandbox-ai was started with, each only when it exists and is missing. A command over SSH, a desktop's launcher and
# launchd read no login file: on macOS that PATH is /usr/bin:/bin:/usr/sbin:/sbin, and the doctor said "Podman: not
# found" beside a running podman machine (live audit 2026-12-25, R2). The same folders as hosts.PATH_HEAD.
USUAL_FOLDERS = ("/opt/homebrew/bin", "/opt/homebrew/sbin", "/usr/local/bin", "/usr/local/sbin", "~/.local/bin")


def usual_path(environ=None, folders=USUAL_FOLDERS):
    """ENVIRON's PATH with every folder of FOLDERS that exists and is not in it added behind what is there."""
    environ = os.environ if environ is None else environ
    home = environ.get("HOME") or os.path.expanduser("~")
    parts = [part for part in environ.get("PATH", os.defpath).split(os.pathsep) if part]
    for folder in folders:
        folder = os.path.join(home, folder[2:]) if folder.startswith("~/") else folder
        if folder not in parts and os.path.isdir(folder):
            parts.append(folder)
    environ["PATH"] = os.pathsep.join(parts)


def checkout_updated(root, rest, read=None, terminal=None, run=None):
    """`update` of a git checkout at ROOT done right here: `git pull --ff-only`, then `./install.sh --from ROOT` -
    asked once on a terminal, unasked with --yes (in REST). The exit status; None when nobody was asked (no terminal)
    or it was declined: the refusal with its two lines stands (dead-end audit r2, C15)."""
    import subprocess
    fixes = module("fixes")
    if "--yes" not in rest:
        if not (fixes.on_terminal() if terminal is None else terminal):
            say("sandbox-ai update: or run it with --yes: it does both")
            return None
        if fixes.answer("update it now (git pull --ff-only, then ./install.sh --from .)? [Y/n]", read) \
                not in fixes.YES[:5]:
            return None
    run = run or (lambda command: subprocess.run(command, check=False).returncode)
    for command in (["git", "-C", str(root), "pull", "--ff-only"],
                    ["bash", os.path.join(str(root), "install.sh"), "--from", str(root)]):
        status = run(command)
        if status != 0:
            say(f"sandbox-ai update: {' '.join(command)}: exit status {status}")
            return status or 1
    return 0


def sudo_update(rest, read=None, terminal=None, run=None):
    """`update` of a system installation by someone who cannot write it: on a terminal asked once, then `sudo
    sandbox-ai update REST` run right here - sudo asks for the password itself, sandbox-ai never reads or keeps one.
    Its exit status; None without a terminal or declined (the line stands). Never by --yes alone."""
    import shutil
    import subprocess
    fixes = module("fixes")
    if not (fixes.on_terminal() if terminal is None else terminal):
        return None
    command = ["sudo", shutil.which("sandbox-ai") or "sandbox-ai", "update", *rest]
    # (an explicit yes: a bare Enter runs nothing as root - audit r3, C15)
    if fixes.answer(f"run it as root now ({' '.join(command)}; sudo asks for the password itself)? [y/N]", read) \
            not in fixes.YES[1:5]:
        return None
    return (run or (lambda words: subprocess.run(words, check=False).returncode))(command)


def close_command(command):
    """" (did you mean X?)" for a COMMAND nobody knows when one known is close (a typo), else ""."""
    import difflib
    known = [name for name in (*PYTHON_COMMANDS, *(name for _, rows in HELP for name, _ in rows if " " not in name))
             if not name.startswith("__")]
    near = difflib.get_close_matches(str(command), sorted(set(known)), n=2, cutoff=0.7)
    return f" (did you mean {' or '.join(near)}?)" if near else ""


BASH_CANDIDATES = ("/opt/homebrew/bin/bash", "/usr/local/bin/bash")  # Homebrew on Apple silicon, on Intel


def bash_version(executable):
    """(major, minor) of the bash at EXECUTABLE, or None."""
    import subprocess
    try:
        out = subprocess.run([executable, "-c", 'echo "${BASH_VERSINFO[0]} ${BASH_VERSINFO[1]}"'], capture_output=True,
                             text=True, timeout=10).stdout.split()
        return int(out[0]), int(out[1])
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return None


def find_bash(which=None, version=bash_version, offer=None):
    """A bash of version 4 or later (the scripts use associative arrays): the one on PATH, else Homebrew's (macOS
    ships bash 3.2 as /bin/bash). sys.exit with what to install when there is none - where Homebrew is there, a
    terminal is asked once first and `brew install bash` run right here (OFFER: fixes.next_offered; tests)."""
    if which is None:
        import shutil
        which = shutil.which
    for executable in dict.fromkeys([which("bash"), *BASH_CANDIDATES]):
        if executable and os.access(executable, os.X_OK) and (version(executable) or (0, 0)) >= (4, 0):
            return executable
    if which("bash") is None:
        sys.exit("sandbox-ai: bash is required")
    if which("brew") and offer is not False:
        say("sandbox-ai: bash 4 or later is required (macOS ships 3.2)")
        if (offer or module("fixes").next_offered)("install it", ["brew", "install", "bash"]) == 0:
            return find_bash(which, version, offer=False)
    sys.exit("sandbox-ai: bash 4 or later is required (macOS ships 3.2): brew install bash")


BUILD_VALUE_OPTIONS = {"-pu": "--podman-url", "--podman-url": "--podman-url", "-p": "--pin", "--pin": "--pin",
                       "-u": "--uv", "--uv": "--uv", "-n": "--node", "--node": "--node"}
BUILD_FLAGS = {"-e": "--extension-only", "--extension-only": "--extension-only", "--newest": "--newest"}
# The targets --newest applies to (the newest npm release instead of the reviewed one); the other agents are built at
# their reviewed release only.
BUILD_NEWEST_TARGETS = ("claude", "codex", "opencode", "team")
AGENT_IMAGES = ("codex", "claude", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot",
                "letta", "pi", "omp", "vibe", "zcode")


def build_split(args):
    """([(option, value or None)], target or None, [podman build options after it]) of `sandbox-ai build ARGS`."""
    options, index = [], 0
    while index < len(args):
        token = args[index]
        if token in BUILD_VALUE_OPTIONS and index + 1 < len(args):
            options.append((BUILD_VALUE_OPTIONS[token], args[index + 1]))
            index += 2
        elif token in BUILD_FLAGS:
            options.append((BUILD_FLAGS[token], None))
            index += 1
        else:
            return options, token, args[index + 1:]
    return options, None, []


BUILD_PLAIN_TARGETS = ("team", "cairn", "artex", "browser", "torbrowser", "ssh", "vpn", "tor")
# Built only when named (sandbox-ai build torbrowser, or among several), never by "all": Tor Browser comes from
# archive.torproject.org, which a host without Tor users need not reach.
BUILD_NOT_IN_ALL = ("torbrowser",)


def build_several(args):
    """The targets of `sandbox-ai build claude codex team ...` when there are two or more (agents, team, cairn, artex,
    browser, vpn, tor: each a build of its own, the guide's way to rebuild some images), else None."""
    options, target, extra = build_split(args)
    if target not in (*AGENT_IMAGES, *BUILD_PLAIN_TARGETS):
        return None
    names = [target]
    while extra and extra[0] in (*AGENT_IMAGES, *BUILD_PLAIN_TARGETS):
        names.append(extra[0])
        extra = extra[1:]
    return names if len(names) > 1 else None


def build_all_wanted(args):
    return build_split(args)[1] == "all"


def build_all(args, run=None, out=None):
    """`sandbox-ai build all`: every image sandbox-ai builds - the fifteen agents, the team image, Cairn and ARTEX (their
    own images), the browser, the VPN and Tor images, and every variant of yours (sandbox-ai images) - each a build of its
    own, so one that fails stops none of the others (Tor Browser's image only when named:
    BUILD_NOT_IN_ALL); at the end what was built and what failed. 0 when all were.
    `sandbox-ai build claude codex team` (build_several) is the same for the targets named, in that order."""
    import subprocess
    run = run or subprocess.run
    out = out or (lambda text: print(text, file=sys.stderr, flush=True))
    options, _, extra = build_split(args)
    several = build_several(args)
    word = "several" if several else "all"
    if several:
        extra = extra[len(several) - 1:]
    if any(option == "--pin" for option, _ in options):
        out(f"sandbox-ai build: --pin applies to one agent, not {word}")
        return 2
    allowed = {"agent": {"--podman-url", "--uv", "--node", "--extension-only"},
               "team": {"--podman-url", "--uv", "--node"}, "plain": {"--podman-url"}, "browser": set(),
               "variant": {"--podman-url", "--extension-only"}}
    plan = [(agent, [agent], "agent") for agent in AGENT_IMAGES]
    plan += [("team", ["team"], "team"), ("cairn", ["cairn"], "plain"), ("artex", ["artex"], "plain"),
             ("browser", ["browser"], "browser"), ("torbrowser", ["torbrowser"], "browser"), ("ssh", ["ssh"], "browser"),
             ("vpn", ["vpn"], "plain"), ("tor", ["tor"], "plain")]
    if several:
        plan = [entry for name in several for entry in plan if entry[0] == name]
    else:
        plan = [entry for entry in plan if entry[0] not in BUILD_NOT_IN_ALL]
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("sandbox_ai_images_for_build", os.path.join(HERE, "images.py"))
        images = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(images)
        found = [] if several else images.variants()  # (a name several agents have: NAME@AGENT)
        plan += [(f"variant {name} ({agent})", ["--variant", images.shown_target(name, agent, found)], "variant")
                 for name, agent in found]
    except Exception as exc:  # noqa: BLE001 - the images themselves are still built
        out(f"sandbox-ai build: the variants could not be read ({exc}); building the others")
    executable = find_bash()
    built, failed = [], []
    # A build of claude, codex or opencode builds the team image there again too (build_image.sh): once - by the team's
    # own build when it is among these, else by the last of them.
    members = [entry[0] for entry in plan if entry[0] in ("claude", "codex", "opencode")]
    builds_team = None if any(entry[0] == "team" for entry in plan) else (members[-1] if members else None)
    for number, (label, target, kind) in enumerate(plan, 1):
        given = [part for option, value in options
                 if option in allowed[kind] or option == "--newest" and label in BUILD_NEWEST_TARGETS
                 for part in ([option] if value is None else [option, value])]
        out(f"sandbox-ai build: {word} ({number}/{len(plan)}): {label}")
        # A note every build would say alike (no systemd user session: cgroupfs) is said by the first one only.
        status = run([executable, os.path.join(HERE, "build_image.sh"), *given, *target, *extra], check=False,
                     env={**os.environ, **({"SANDBOX_AI_BUILD_CGROUP_SAID": "1"} if number > 1 else {}),
                          **({"SANDBOX_AI_BUILD_NO_TEAM": "1"} if label != builds_team else {})}).returncode
        (built if status == 0 else failed).append(label)
    out(f"sandbox-ai build: {word}: {len(built)} of {len(plan)} built" +
        (f"; failed: {', '.join(failed)} (each said why above; build one again with sandbox-ai build NAME)"
         if failed else ""))
    return 0 if not failed else 1


def bash(script, args):
    executable = find_bash()
    import signal
    # (Python ignores SIGPIPE, and a signal ignored at its start a script cannot take back: `sandbox-ai build --help |
    # head` said "printf: write error: Broken pipe" - review R4. The script ends as any program whose reader went.)
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    os.execv(executable, [executable, str(script), *args])


# The single commands removed in 0.1.92 (deprecated since 0.1.30) and what took their place.
REMOVED = {"claude-sandbox": "sandbox-ai claude", "codex-sandbox": "sandbox-ai codex",
           "opencode-sandbox": "sandbox-ai opencode", "sandbox-session": "sandbox-ai session",
           "sandbox-mcp": "sandbox-ai mcp", "sandbox-wizard": "sandbox-ai wizard",
           "sandbox-build-image": "sandbox-ai build"}


def cwd_gone():
    """Whether this process's current folder is gone (deleted or moved meanwhile): every relative path, a start's
    workspace and the project file are read from it, and a command said only "[Errno 2] No such file or directory"
    (user report 2026-12-03)."""
    try:
        os.getcwd()
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return False


# Commands that read no folder of the shell's: what only looks (list, doctor, completion scripts and a Tab press),
# stops or attaches, reaches another host - the app's background calls run from wherever it was started, a shell's
# rc file evals `completion bash` - and any help page.
NO_FOLDER_COMMANDS = LOOKING_COMMANDS | {"hosts", "stop", "attach", "session", "login", "help", "service"}


def needs_folder(command, rest):
    """Whether COMMAND (with REST) may read the current folder (see cwd_gone): not a help page, not NO_FOLDER_COMMANDS."""
    return command not in NO_FOLDER_COMMANDS and not any(word in ("-h", "--help") for word in rest)


# The commands for a running sandbox, an image or a host that ask one question on a terminal before they go on
# (resume it, start it again, build what it lacks): `--fix` is that answer given ahead, for scripts and for `hosts run
# HOST -- ...` without a terminal (fixes.assumed; dead-end audit r4, Q11). Never a command with a --fix of its own
# (an agent's start, doctor, hosts, session, team) or one that passes its words on to a start.
FIX_ANSWERS = frozenset(("resume", "mode", "pentest", "limits", "devices", "attach", "shell", "net", "workspace", "kits", "agents",
                         "browser", "service", "toolchain", "secrets", "git-logins", "publish-logins", "mcp",
                         "rules", "usage", "tor", "bridge", "images", "keep", "presets", "llm", "login",
                         "approvals", "dns-lists", "packages", "demo-device"))  # (round 9: their next steps, --fix for scripts)


# The host tools a command of sandbox-ai's own cannot work without, checked before it runs: a missing one is asked
# about and installed as a start's missing Podman is (fixes.need_tools: the package line, sudo asking for its
# password itself; never by a flag alone), then the command goes on - instead of "git is not installed" from its
# depths (dead-end audit r5, T7). {command: (its first word or None, tools, what is said)}.
NEEDS_TOOLS = {"privacy-check": (None, ("git",), "git is not installed on this host; the privacy check reads the "
                                                   "repository with it"),
               "folder": ("own", ("podman",), "Podman is not installed on this host; taking ownership needs "
                                              "rootless Podman (podman unshare)")}


def tools_first(command, rest, platform=None):
    """None when COMMAND has every host tool it needs (NEEDS_TOOLS; installed after a yes on a terminal), else the
    refusal with the package line, said - 1, its exit status."""
    first, tools, said = NEEDS_TOOLS.get(command, (None, (), ""))
    if not tools or (first is not None and rest[:1] != [first]) or any(word in ("-h", "--help") for word in rest) \
            or (command == "folder" and (platform or sys.platform) == "darwin"):  # (macOS: owned without Podman)
        return None
    import shutil
    if all(shutil.which(tool) for tool in tools):
        return None
    try:
        module("fixes").need_tools(tools, f"sandbox-ai {command}: {said}", about=f"sandbox-ai {command}")
    except ValueError as exc:
        say(str(exc))
        return 1
    return None


def on_host(command, rest, load=None):
    """(HOST, REST with NAME in place of HOST:NAME) when REST of a HOST_RUN_COMMANDS command names a start as
    HOST:NAME, HOST one of `sandbox-ai hosts` (LOAD: hosts.load) - one such word before a "--", NAME a start's name
    (never a usb:VENDOR:PRODUCT, which has two colons); else None."""
    if command == "session" and rest[:1] and rest[0] in SESSION_HOST_RUN:
        found = on_host("session-" + rest[0], rest[1:], load)  # (its subcommand first, as that host takes it)
        return None if found is None else (found[0], [rest[0], *found[1]])
    if command == "mcp":
        return mcp_on_host(rest, load)
    if command not in HOST_RUN_PLACES and command.removeprefix("session-") not in (
            SESSION_HOST_RUN if command.startswith("session-") else HOST_RUN_COMMANDS) \
            or not any(":" in word for word in rest):
        return None
    import re
    words = rest[:rest.index("--")] if "--" in rest else rest
    if any(word in ("-h", "--help") for word in words):
        return None
    named = r"[a-z0-9][a-z0-9_-]{0,31}:[A-Za-z0-9][A-Za-z0-9._-]{0,127}"
    if command in HOST_RUN_PLACES:
        found = placed_start(HOST_RUN_PLACES[command], words, named)
        try:
            hosts = (load or module("hosts").load)() if found is not None or command == "net" else {}
        except (OSError, ValueError):
            return None
        if found is None and command == "net":
            found = net_placed_start(words, named, hosts)
        if found is None:
            return None
        index, word, before = found
        host, name = word.split(":", 1)
        if host not in hosts:
            return None
        return host, [*rest[:index], before + name, *rest[index + 1:]]
    found = [(index, word.split(":", 1)) for index, word in enumerate(words)
             if re.fullmatch(named, word)]
    if len(found) != 1:
        return None
    try:
        hosts = (load or module("hosts").load)()
    except (OSError, ValueError):
        return None
    index, (host, name) = found[0]
    if host not in hosts or command in OTHER_USER_COMMANDS and os.geteuid() == 0 and local_user(host):
        return None  # (root's USER:NAME of stop and logs: another user's start here - allusers.py)
    if command in START_NAMED and not start_named(command, rest, index):
        return None  # (a value of an option - --allow-host nas:8443 - is never the start's host)
    return host, [*rest[:index], name, *rest[index + 1:]]


def host_run_here(command, rest, remote, load=None):
    """What of COMMAND REST for a start of a host (REMOTE: on_host's (HOST, REST there)) is done here rather than run
    there whole, its exit status - `service get HOST:START FILE`: the file fetched from there and written here
    (service_live.get_on_host; before, it was written on that host and "-> PATH" named that host's path - review 0.2.92
    mcp r2); --json stays the host's own answer (the app fetches so). None: it runs there."""
    if command == "service" and remote[1][:1] == ["get"] and not json_wanted(command, rest):
        return (load or module)("service_live").get_on_host(remote[0], remote[1])
    return None


def mcp_on_host(rest, load=None):
    """on_host of `sandbox-ai mcp REST`: (HOST, REST with START in place of HOST:START) when its MCP_HOST_RUN
    subcommand names a start of a host (mcp attach NAME HOST:START, start NAME --for HOST:START, exchange HOST:START
    ...) - the start as mcp's own parser reads REST, never a server's name or a target (--allow-host nas:443); else None.
    Before, "nothing named nas:web runs or is kept" (review 0.2.92 mcp r2); the app and the web page run them there."""
    import contextlib
    import io
    import re
    words = rest[:rest.index("--")] if "--" in rest else rest
    if not words or words[0] not in MCP_HOST_RUN or any(word in ("-h", "--help") for word in words):
        return None
    named = r"[a-z0-9][a-z0-9_-]{0,31}:[A-Za-z0-9][A-Za-z0-9._-]{0,127}"
    if not any(re.fullmatch(named, word.partition("=")[2] if word.startswith("--for=") else word) for word in words):
        return None
    try:
        hosts = (load or module("hosts").load)()
    except (OSError, ValueError):
        return None
    if not any(word.removeprefix("--for=").split(":", 1)[0] in hosts for word in words):
        return None  # (no host of yours named: mcp's parser is never loaded for it)
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            parsed, _ = module("mcp").parser().parse_known_args(words)
    except (SystemExit, Exception):  # noqa: BLE001 - not read: the command says what is wrong, here
        return None
    start = getattr(parsed, MCP_HOST_RUN[words[0]], None)
    if getattr(parsed, "helper", None) and start is None:
        start = getattr(parsed, "name", None)  # (attach|detach --helper AGENT START: its one word is the start)
    if not isinstance(start, str) or not re.fullmatch(named, start) or start.split(":", 1)[0] not in hosts:
        return None
    host, name = start.split(":", 1)
    for index, word in enumerate(rest):
        if word == start or word == f"--for={start}":
            return host, [*rest[:index], word[:len(word) - len(start)] + name, *rest[index + 1:]]
    return None


# The commands of a start whose HOST:NAME is taken only where it stands as the start's own name (on_host): starts.py's
# by its parser, the others' NAME comes first.
START_NAMED = ("attach", "shell", "pause", "resume", "stop", "delete", "rename", "why", "keep",
               *(f"session-{sub}" for sub in SESSION_HOST_RUN))


def start_named(command, rest, index):
    """Whether the word at INDEX of REST is the start's name of COMMAND (attach ... rename: as starts.py's parser reads
    REST; why, keep and the session subcommands: their first word)."""
    if command in ("why", "keep") or command.startswith("session-"):
        return index == 0
    starts = module("starts")
    words = rest[:rest.index("--")] if "--" in rest else rest
    try:
        parsed, _ = starts.parser().parse_known_args(starts.launcher_long_forms([command, *words]))
    except SystemExit:
        return False
    return (getattr(parsed, "old", None) if command == "rename" else getattr(parsed, "name", None)) == rest[index]


def local_user(name):
    """Whether NAME is a user of this machine (root's USER:NAME of OTHER_USER_COMMANDS means that user's start)."""
    import pwd
    try:
        pwd.getpwnam(name)
    except (KeyError, OSError):
        return False
    return True


def placed_start(subcommands, words, named):
    """(index, HOST:NAME, what stands before it in that word: "" or "--run=") of the start WORDS of a HOST_RUN_PLACES
    command name at its place: the first word (SUBCOMMANDS None), the word after one of SUBCOMMANDS, or the value of
    --run; None when that is no HOST:NAME (NAMED: its pattern)."""
    import re
    places = []
    if subcommands is None:
        places.append(0)
    elif words[:1] and words[0] in subcommands:
        places.append(1)
    for index, word in enumerate(words):
        if word == "--run":
            places.append(index + 1)
        elif word.startswith("--run="):
            if re.fullmatch(named, word[len("--run="):]):
                return index, word[len("--run="):], "--run="
    for index in places:
        if index < len(words) and re.fullmatch(named, words[index]):
            return index, words[index], ""
    return None


def net_placed_start(words, named, hosts, net=None):
    """(index, HOST:NAME, "") of the start of a `net` subcommand WORDS that stands after its options (net allow
    --allow-host example.org nas:web, net cut --only nas:web all), HOST one of HOSTS: the word net's own parser reads as
    its RUN - never an option's value (--allow-tcp nas:22). None otherwise. Before, such a start ran here: "no start
    named nas:web" (review 0.2.92 network r2). NET: net.py (loaded only when a word may be one)."""
    import re
    candidates = [index for index, word in enumerate(words) if index > 1 and re.fullmatch(named, word)
                  and word.split(":", 1)[0] in hosts]
    if not words or words[0] not in HOST_RUN_PLACES["net"] or not candidates:
        return None
    net = net or module("net")
    probe = "sandbox-ai-start-probe"
    for index in candidates:
        argv = [*words[:index], probe, *words[index + 1:]]
        if argv[0] == "peek":  # (as net.main reads it: the words first, then --part PART)
            rest, kept, options = iter(argv[1:]), [], []
            for word in rest:
                options += [word, next(rest, "")] if word == "--part" else [word] if word.startswith("-") else []
                kept += [] if word.startswith("-") else [word]
            argv = ["peek", *kept, *options]
        try:
            with open(os.devnull, "w") as quiet:
                import contextlib
                with contextlib.redirect_stderr(quiet):
                    parsed = net.parser(lean=argv[0] not in ("allow", "revoke")).parse_args(argv)
        except (SystemExit, Exception):  # noqa: BLE001 - not net's words: left as they are
            continue
        given = getattr(parsed, "run", None)
        positional = [w for w in getattr(parsed, "words", None) or [] if w not in ("on", "off")] \
            if argv[0] in ("cut", "peek") else []
        if given == probe or argv[0] == "cut" and len(parsed.words) == 2 and parsed.words[0] == probe or \
                argv[0] == "peek" and positional == [probe]:
            return index, words[index], ""
    return None


def fix_answer(command, rest, environ=None):
    """REST without `--fix` (before a "--") for a command of FIX_ANSWERS, the answer kept for the command
    (fixes.FIX_ENV); any other command's words as they are."""
    head = rest[:rest.index("--")] if "--" in rest else rest
    if command not in FIX_ANSWERS or "--fix" not in head:
        return rest
    (os.environ if environ is None else environ)["SANDBOX_AI_FIX"] = "1"
    return [word for word in head if word != "--fix"] + rest[len(head):]


def fix_for_host(words, given):
    """WORDS of a command run on a host (on_host's) with the `--fix` that fix_answer took here put back (GIVEN) before
    a "--": there it is the answer given ahead too - ssh carries no SANDBOX_AI_FIX (before, `resume nas:web --fix` ran
    there without it and refused; review 0.2.92 hosts r2)."""
    if not given:
        return list(words)
    head = words.index("--") if "--" in words else len(words)
    return [*words[:head], "--fix", *words[head:]]


def main(argv):
    usual_path()
    # (run for another machine's `hosts run`: the commands this prints are written as that machine types them -
    # loaded only then: via_host.py compiles patterns, and --version, --help and a Tab press import no `re`)
    if os.environ.get("SANDBOX_AI_VIA_HOST"):
        try:
            module("via_host").install(argv)
        except Exception:  # noqa: BLE001 - only the wording of hints
            pass
    argv, choice = colour_options(argv)
    apply_colour(choice)
    argv, debug = debug_option(argv)
    if debug:  # (for this process and every program it starts: the launcher, a command run on its behalf)
        os.environ["SANDBOX_AI_DEBUG"] = "1"
    if argv[:1] == ["help"] and argv[1:2] and argv[1] != "help":
        # sandbox-ai help net: the help of that command; help mcp add: of its subcommand (before, mcp's own page)
        return main([*[word for word in argv[1:] if not word.startswith("-")], "--help"])
    if not argv or argv[0] in ("-h", "--help", "help"):
        show_help(help_text())
        return 0 if argv else 2
    command, rest = argv[0], argv[1:]
    if command.startswith(("--color", "--colour")) and command.split("=", 1)[0] in ("--color", "--colour"):
        # (one colour_options did not take: a value it does not know - never "unknown command '--color=bogus'")
        say("sandbox-ai: --color takes auto, always or never (--color WHEN, --color=WHEN, --no-color), before or "
            "after the command")
        return 2
    if command in REMOVED:
        say(f"sandbox-ai: {command} was removed in 0.1.92; use {REMOVED[command]}")
        return 2
    if command in ("version", "--version", "-V"):
        if rest[:1] in (["-h"], ["--help"]):
            show_help(VERSION_HELP)
            return 0
        if rest[:1] in (["--verbose"], ["-v"]) and len(rest) == 1:
            return verbose_version()
        if rest:
            say(f"sandbox-ai version: unknown argument {rest[0]!r}; usage: sandbox-ai version [--verbose]")
            return refused(command, rest, 2)  # (version --json: the shared answer too - review 0.2.92 cli r3)
        print(f"sandbox-ai {version()}")
        return 0
    given, rest = rest, fix_answer(command, rest)
    fix_given = rest is not given  # (--fix taken: a command for a host's start gets it back - fix_for_host)
    if cwd_gone():
        if needs_folder(command, rest):
            say("sandbox-ai: the current folder of your shell is gone (deleted or moved since you went there): cd to "
                "a folder that exists (cd ~), then run the command again")
            return refused(command, rest, 2)
        # A command that reads no folder goes on from HOME: what it runs (podman, a module's own path checks) would
        # otherwise end in "[Errno 2] No such file or directory" (user report 2026-12-03, service add).
        try:
            os.chdir(os.path.expanduser("~"))
        except OSError:
            pass
    if command in LISTED_ALONE and not rest:
        rest = ["list"]  # (alone it lists, as images, kits, plugins and defaults alone do)
    elif rest and all(word in ("--json", "-j") for word in rest) and (command in LISTED_ALONE or
                                                                     command in SHOWN_ALONE):
        # (mcp --json: what it does alone, as JSON - before, "the following arguments are required: command";
        #  review 0.2.92 cli r2)
        rest = [*(["list"] if command in LISTED_ALONE else SHOWN_ALONE[command]), *rest]
    elif not rest and (command in SHOWN_ALONE or command in HELP_ALONE):
        rest = list(SHOWN_ALONE.get(command, ["--help"]))
    if command in NEEDS_TOOLS:
        lacking = tools_first(command, rest)
        if lacking is not None:
            return refused(command, rest, lacking)
    update_hint(command, rest)
    remote = on_host(command, rest) if not os.environ.get("SANDBOX_AI_VIA_HOST") else None
    if remote is not None:
        done_here = host_run_here(command, rest, remote)  # (never `here`: main's own here() - review 0.2.92 cli r2)
        if done_here is not None:
            return done_here
        return main(["hosts", "run", remote[0], "--", command, *fix_for_host(remote[1], fix_given)])
    if command in OTHER_USER_COMMANDS and any(word == "--user" or word.startswith("--user=") or ":" in word
                                              for word in rest):
        # Another user's start (USER:NAME, --user USER): root runs the command as that user, with root's own copy
        # (allusers.py); one's own name is just the start here.
        try:
            redirected = module("allusers").redirect(command, rest)
        except ValueError as exc:
            say(f"sandbox-ai {command}: {exc}")
            return refused(command, rest, 1)
        if isinstance(redirected, tuple):
            rest = redirected[1]
        elif redirected is not None:
            return redirected
    if command in ("build", "outdated", "update", "mcp", "images", "toolchain") and os.geteuid() == 0 and \
            os.environ.get("SUDO_USER"):
        # Under sudo a user's images are built in that user's own Podman store, never silently in root's - which no
        # sandbox looks in (allusers.for_sudo_user: run as SUDO_USER; else nothing built, asked to run it as them);
        # so are the images and toolchains mcp, images and toolchain pull, build or unpack (allusers.STORE_SUBCOMMANDS).
        try:
            done = module("allusers").for_sudo_user(command, rest, say)
        except ValueError as exc:
            say(f"sandbox-ai {command}: error: {exc}")
            return refused(command, rest, 1)
        if done is not None:
            return done
    if command in PYTHON_COMMANDS:
        script, *prefix = PYTHON_COMMANDS[command]
        if script in EXECUTED:  # (the launcher logs its start itself)
            os.execv(sys.executable, [sys.executable, "-I", executed_path(script), *prefix, *rest])
        if (command == "__complete" or command == "completion" and rest in (["bash"], ["zsh"], ["fish"])) \
                and complete_unlogged():
            try:  # (a Tab press, or `eval "$(sandbox-ai completion bash)"` in a shell's rc file: no launcher.log, no help
                #  style - neither changes what it prints; the script of a shell cannot fail)
                return run_script(os.path.join(HERE, script), [*prefix, *rest])
            except Exception:  # noqa: BLE001 - what failed is run again below, logged as a command that fails
                pass
        if any(word in ("-h", "--help") for word in rest):  # (only a help page is laid out: nothing else loads it)
            install_help_style()
        pipe_guarded()
        return logged_command(command, rest, lambda: full_said(command, lambda: run_script(os.path.join(HERE, script),
                                                                                         [*prefix, *rest])))
    if command == "build":
        os.environ["SANDBOX_AI_PYTHON"] = sys.executable  # the extension layers are built by images.py
        if any(word in ("-h", "--help") for word in rest[:rest.index("--") if "--" in rest else len(rest)]):
            rest = ["--help"]  # (build NAME --help is build's own help: after the target the words go to podman build)
        # (its help or its version: nothing is built - no note, no Podman, no parts fetched for it)
        only_says = rest[:1] in (["-h"], ["--help"], ["-V"], ["--version"])
        if os.geteuid() == 0 and not only_says:
            # Rootless Podman keeps one image store per user: root's build is not seen by a user's start.
            who = os.environ.get("SUDO_USER")
            say("sandbox-ai build: note: built as root, the image goes into root's Podman store "
                "(/var/lib/containers/storage); starts by another user do not see it - run sandbox-ai build as "
                f"the user who starts the sandboxes{' (' + who + ')' if who and who != 'root' else ''}")
        if not only_says:
            import shutil
            if not shutil.which("podman"):  # (said with its package line, not left to the shell's "command not found")
                try:
                    module("fixes").need_tools(["podman"], "sandbox-ai build: Podman is not installed on this host; "
                                               "an image is built with it", about="sandbox-ai build",
                                               again="build again")
                except ValueError as exc:
                    say(str(exc))
                    return 1
        if not only_says:  # the proxy's HTTP/3 gateway's parts (sandbox/quic.lock), if missing
            try:
                module("quic_extras").fetch_for_command(lambda text: say(f"sandbox-ai build: {text}"))
            except Exception as exc:  # noqa: BLE001 - never a reason for a build to fail
                say(f"sandbox-ai build: note: HTTP/3 interception's parts were not fetched ({exc})")
        if build_all_wanted(rest) or build_several(rest):
            return logged_command(command, rest, lambda: build_all(rest))
        bash(os.path.join(HERE, "build_image.sh"), rest)  # (it logs what it was asked and how it ended itself)
    if command == "update":
        package = packaging()
        if "--all" in rest and not any(word in ("-h", "--help") for word in rest):
            # everything in one go (update_all.py): sandbox-ai, the catalogs' updates, the images in use, the restart
            return logged_command(command, rest, lambda: full_said(command, lambda: module("update_all").main(rest)))
        if rest[:1] == ["mode"] or any(word in UPDATE_MODE_WORDS for word in rest) and \
                not any(word in ("-h", "--help") for word in rest):
            return logged_command(command, rest, lambda: full_said(command, lambda: update_then_packages(
                module("updates").main, rest)))
        import contextlib
        installer = here().parent / "install.sh"
        checkout = (here().parent / ".git").exists()
        if rest[:1] in (["-h"], ["--help"]) or "--help" in rest:
            # the help is shown whatever this copy is; only an update itself needs an installation
            page = UPDATE_HELP
            if package or not installer.is_file():
                page += f"\n\nThis copy ({package or 'a pip installation'}): {self_update_way()}"
            elif checkout:
                page += ("\n\nThis copy was not installed by install.sh: it is a git checkout; update it with git "
                         "(git pull), then ./install.sh --from . (--check shows the newest release all the same)")
            show_help(page + "\n\nRun 'sandbox-ai --help' for all commands.")
            return 0
        if checkout and not package and "--check" in rest and "--uninstall" not in rest:
            # (only a look: what the release source has, signed by a key of this checkout's - kept as the last check,
            # which the app's check shows; the update itself is git's)
            return logged_command(command, rest, lambda: module("updates").package_main(rest))
        if checkout and not package:
            say("sandbox-ai update: this copy was not installed by install.sh: it is a git checkout; update it with "
                "git (git pull), then install it: ./install.sh --from .")
            status = checkout_updated(here().parent, rest)  # (asked on a terminal, or --yes: done right here)
            return 1 if status is None else status
        if package or not installer.is_file():
            # A package or a pip installation replaces itself with its file of the signed release.
            return logged_command(command, rest, lambda: update_then_packages(module("updates").package_main, rest))
        try:
            rest = installation_mode(rest)
        except ValueError as exc:
            say(f"sandbox-ai update: {exc}")
            status = sudo_update(rest) if "sudo sandbox-ai update" in str(exc) else None
            return 1 if status is None else status
        source = None
        with contextlib.suppress(Exception):
            source = module("updates").settings()["source"]
        if source and not any(arg == "--source" or arg.startswith("--source=") for arg in rest) \
                and "--uninstall" not in rest:
            rest = [*rest, "--source", source]  # (the release source update mode was given)
        if "--check" in rest and "--uninstall" not in rest:
            # (install.sh says it as always; what it found is kept as the last check: update mode, the app, the hint)
            return module("updates").manual_check(rest)
        if "--uninstall" not in rest:
            # The package guard's copy of the known malicious packages goes along with an update (signed, one try a
            # day at most; before install.sh takes over this process - it never fails the update).
            with contextlib.suppress(Exception):
                module("updates").sync_packages_along(rest, source_option(rest), say)
            with contextlib.suppress(Exception):
                module("dns_lists").sync_with_update(say)  # the lists you ticked (it says so; at most once a day)
        bash(installer, rest)
    if not command.strip():
        # (an agent that was never chosen - a project file, a saved board or a start record without one: said as
        # that, not as "unknown command ''"; user report 2026-11-29)
        say("sandbox-ai: no agent or command given (the first word is empty): name the agent to start (sandbox-ai "
            "AGENT, e.g. sandbox-ai claude) or a command; see sandbox-ai --help")
        return 2
    say(f"sandbox-ai: unknown command {command!r}{close_command(command)}; see sandbox-ai --help")
    return 2


def update_then_packages(update, rest):
    """UPDATE(REST) - `sandbox-ai update` of this copy, or its timer's run - and, when it went through, the package
    guard's copy of the known malicious packages along with it (updates.sync_packages_along: signed, one try a day
    at most, never a failure of the update). Not for the update mode's own commands, a --check or a --rollback:
    they fetch nothing."""
    import contextlib
    status = update(rest)
    # The timer's run (--scheduled) refreshes the copy whatever came of the update itself (a download that failed, an
    # install that waits: the daily refresh is not the update's); the others only when the update went through.
    if (status == 0 or "--scheduled" in rest) and rest[:1] != ["mode"] and \
            not {"--check", "--rollback", "--refresh-image"} & set(rest):
        with contextlib.suppress(Exception):
            module("updates").sync_packages_along(rest, source_option(rest), say)
        with contextlib.suppress(Exception):
            module("dns_lists").sync_with_update(say)  # the lists you ticked (it says so; at most once a day)
    return status


def source_option(rest):
    """The value of --source among an update's options REST (--source URL, --source=URL), or None."""
    return next((rest[index + 1] for index, word in enumerate(rest[:-1]) if word == "--source"), None) or \
        next((word.split("=", 1)[1] for word in rest if word.startswith("--source=")), None)


UPDATE_MODE_WORDS = ("--apply", "--install", "--rollback", "--scheduled", "--refresh-image")


def update_hint(command, rest):
    """notify's line on the command line (updates.cli_hint: on a terminal, at most once a day). Never an error."""
    if command in ("update", "__complete", "bridge-stub", "completion") or \
            not os.path.isfile(os.path.join(HERE, "updates.py")):
        return
    try:
        if not (sys.stderr.isatty() and sys.stdout.isatty()) or "--json" in rest:
            return  # (nothing is loaded for a program or a pipe)
        module("updates").cli_hint(command, rest)
    except Exception:  # noqa: BLE001 - never an error
        pass


def ended(exc):
    """The exit status of a command that ended with sys.exit(EXC.code): a text (sys.exit("sandbox-ai X: ...")) is
    said as an error first - red on a terminal - and is status 1, as Python would make it."""
    if isinstance(exc.code, str):
        say(exc.code)
        return 1
    return exc.code


def pipe_gone(stream=None):
    """The reader of standard output (STREAM: sys.stdout) went (sandbox-ai models | head): what is left goes nowhere -
    no traceback, the status a shell gives a program its pipe ended (128 + SIGPIPE). Standard output points at
    /dev/null first, so Python's own flush at the exit cannot fail on it again."""
    try:
        null = os.open(os.devnull, os.O_WRONLY)
        os.dup2(null, (stream or sys.stdout).fileno())
        os.close(null)
    except (OSError, ValueError):  # (no standard output to point anywhere: nothing more is written to it)
        pass
    return 141


class PipeGuard:
    """Standard output for a command run in this process when it is no terminal: a reader that went (sandbox-ai
    wizard options | head) ends the command at its next write - SystemExit(141), which no command's own `except
    OSError` catches - instead of a command saying "[Errno 32] Broken pipe" (review R4). The stream points at
    /dev/null from then on (pipe_gone), so what is still buffered and the flush at the exit go nowhere; a reader that
    goes after the command's last write is the dispatcher's (__main__: pipe_gone)."""

    def __init__(self, stream):
        self._stream = stream

    def write(self, text):
        try:
            return self._stream.write(text)
        except BrokenPipeError:
            raise SystemExit(pipe_gone(self._stream)) from None

    def flush(self):
        try:
            self._stream.flush()
        except BrokenPipeError:
            pipe_gone(self._stream)
            try:
                self._stream.flush()
            except OSError:
                pass

    def __getattr__(self, name):
        return getattr(self._stream, name)


def pipe_guarded():
    """Standard output guarded (PipeGuard) when it is a pipe or a file; a terminal's as it is."""
    try:
        if not sys.stdout.isatty() and not isinstance(sys.stdout, PipeGuard):
            sys.stdout = PipeGuard(sys.stdout)
    except (AttributeError, ValueError):  # (no standard output, or a closed one)
        pass


def standard_streams():
    """Standard input, output and error that were closed when this process began (`sandbox-ai why x >&-`, a service
    started without them) pointed at /dev/null: Python leaves sys.stdout None then - a traceback at the first print or
    the flush at the end (review 0.2.92 cli r2) - and a file opened later would take the number of one (what a program
    started writes to it would land in that file)."""
    for number, name, mode in ((0, "stdin", "r"), (1, "stdout", "w"), (2, "stderr", "w")):
        if getattr(sys, name) is not None:
            continue
        try:
            os.fstat(number)
        except OSError:
            try:
                null = os.open(os.devnull, os.O_RDWR)
                if null != number:
                    os.dup2(null, number)
                    os.close(null)
            except OSError:
                continue
        try:
            setattr(sys, name, open(number, mode, closefd=False))
        except (OSError, ValueError):
            pass


def interrupted():
    """Ctrl-C that no command took (list --watch, a slow pull ...): no KeyboardInterrupt traceback (review 0.2.92 cli
    r2) - what is buffered written, then the process ends by SIGINT, as Python's own end of one does (a shell's loop
    that runs it stops too); 130 where that cannot be."""
    import contextlib
    import signal
    with contextlib.suppress(Exception):  # (a closed or broken standard output: the end by SIGINT still comes)
        sys.stdout.flush()
    with contextlib.suppress(OSError, ValueError, AttributeError):
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        os.kill(os.getpid(), signal.SIGINT)
    return 130


def prompts_where_seen():
    """input(PROMPT) of every command of this process says PROMPT on standard error when that is a terminal (else on
    standard output when that is one, else on standard error): Python's own writes it to standard output, so a question
    of a --json command on a terminal (`checkpoint restore NAME --json | jq`) went into its answer, unseen by the human
    who was to answer it (review 0.2.92 cli r3) - as fixes.answer asks. Standard output stays the command's answer."""
    import builtins
    asked = builtins.input
    if getattr(asked, "where_seen", False):
        return

    def where_seen(prompt=""):
        if prompt:
            stream = sys.stderr
            with __import__("contextlib").suppress(AttributeError, ValueError, OSError):
                if not sys.stderr.isatty() and sys.stdout.isatty():
                    stream = sys.stdout
            print(prompt, end="", file=stream, flush=True)
        try:
            return asked()
        finally:  # (the answer's line end is the terminal's echo: what is said next starts a line of its own)
            getattr(sys.stderr, "line_ended", lambda: None)()
    where_seen.where_seen = True
    builtins.input = where_seen


if __name__ == "__main__":
    standard_streams()
    prompts_where_seen()
    try:
        try:
            code = main(sys.argv[1:])
        except SystemExit as exc:
            code = ended(exc)
        # (what is still buffered written here, where a reader gone is caught - mcp catalog | head: Python's own
        #  flush at the exit said "Exception ignored ... BrokenPipeError"; cli review R5)
        sys.stdout.flush()
    except BrokenPipeError:
        code = pipe_gone()
    except KeyboardInterrupt:
        code = interrupted()
    sys.exit(code)
