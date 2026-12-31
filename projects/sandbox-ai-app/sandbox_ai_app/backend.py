"""What sandbox-ai-app knows about sandbox-ai, without any Qt: where it is installed, its options,
running sandboxes, sessions, logs, MCP servers, checks.

Reading is done with sandbox-ai's own modules (loaded from its installation, never copied);
every action runs the sandbox-ai command itself, so the app can do nothing the command line
cannot, and the command line's checks apply to everything the app does.
"""
from __future__ import annotations

import argparse
import calendar
import codecs
import contextlib
import functools
import gzip
import hashlib
import importlib.util
import inspect
import ipaddress
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import secrets
import selectors
import shlex
import tempfile
import unicodedata
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
import urllib.parse
import weakref
import zlib

from . import l10n
from . import applog
from . import said_fix
from .files import error_words, printable, printable_text
from .i18n import N_

# Fallbacks only, for the moments before an installation is loaded; SandboxAI reads the real values from
# sandbox-ai's own modules (the launcher's parser, approvals.ID, secret_store.NAME and LIMIT, ...).
AGENTS = ("claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode")
# A team's members: sandbox-ai's team.AGENTS - every agent since 0.1.98 (OpenHands, nanobot, Letta Code, OpenCode 2
# and Pi too; a test keeps both the same).
TEAM_AGENTS = ("claude", "codex", "opencode", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta",
               "opencode2", "pi", "omp", "vibe", "zcode")
LOGIN_AGENTS = ("claude", "codex", "opencode")  # `sandbox-ai login AGENT` of a sandbox-ai without login.AGENTS
# The agents `sandbox-ai login` takes in this release (login.py's AGENTS): DSH, Goose, nanobot and Letta Code have no
# login command, on no host - a terminal with `sandbox-ai login goose` would only fail there.
LOGIN_AGENTS_ANYWHERE = ("claude", "codex", "opencode", "hermes", "qwen", "pi")
MIN_VERSION = "0.1.21"  # the first release with approvals, secrets, images and log telemetry
PLUGINS_WAIT = 1800  # seconds `sandbox-ai plugins claude` may take (each marketplace and plugin is fetched)
TRANSFER_SECONDS = 1200  # sandbox-ai session copy|move: its dry run there (up to 180 s) and the start (up to 900 s)
NEW_FROM_SECONDS = 1600  # a new sandbox started from a session (session new-from --start)
STATE_SECONDS = 7200  # ... with its state: the archive sent over SSH and imported there (session_state.transfer)
BUNDLE_SECONDS = 3600  # sandbox-ai board export|import: with --images, image archives saved, sent and loaded
# What the app uses of sandbox-ai: a development checkout may have it before its version number says so.
REQUIRED = {"approvals": ("questions", "answer", "describe", "ID"), "secret_store": ("store", "FileStore", "NAME"),
            "images": ("images", "packages"), "logs": ("telemetry", "tool_calls"), "net": ("running",),
            "sessions": ("rows", "load", "session_dir")}
TERMINALS = (  # (program, arguments before the command)
    ("x-terminal-emulator", ["-e"]), ("gnome-terminal", ["--"]), ("konsole", ["-e"]), ("kitty", []),
    ("alacritty", ["-e"]), ("wezterm", ["start", "--"]), ("foot", []), ("xfce4-terminal", ["-x"]),
    ("tilix", ["-e"]), ("xterm", ["-e"]),
)
ONE_ARGUMENT_TERMINALS = {"tilix"}
# macOS: a terminal window of Terminal (or iTerm, SANDBOX_AI_TERMINAL=iTerm) through AppleScript. The shell command is
# the script's argument (on run argv), never part of its source: nothing in it is read as AppleScript.
MAC_TERMINALS = {
    # do script types the line into the user's login shell (zsh, fish, tcsh ...), which would read the command's
    # quotes its own way: it gets only `exec /bin/sh FILE` (mac_terminal), the command waiting in FILE.
    "Terminal": ("on run argv", 'tell application "Terminal"', "activate", "do script (item 1 of argv)", "end tell",
                 "end run"),
    "iTerm": ("on run argv", 'tell application "iTerm"', "activate",
              "create window with default profile command (\"/bin/sh -c \" & quoted form of (item 1 of argv))",
              "end tell", "end run"),
}


def mac_terminal(script, iterm=False, directory=None):
    """argv of osascript that opens a terminal window of Terminal (ITERM: iTerm) running the shell command SCRIPT.
    Terminal types its line into the login shell: SCRIPT goes into a private file (DIRECTORY: a new one of mkdtemp,
    0700) that /bin/sh runs and removes; the line typed holds only that file's path."""
    lines = MAC_TERMINALS["iTerm" if iterm else "Terminal"]
    if not iterm:
        folder = Path(directory or tempfile.mkdtemp(prefix="sandbox-ai-terminal-"))
        path = folder / "run.sh"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write('rm -f -- "$0"; rmdir -- "${0%/*}" 2>/dev/null\n' + script + "\n")
        script = f"exec /bin/sh {shlex.quote(str(path))}"
    return ["/usr/bin/osascript", *(part for line in lines for part in ("-e", line)), "--", script]
# Option groups of the launcher, in the order the app shows them.
GROUPS = {
    "Workspace": ["--workspace", "--workspace-ro", "--hide", "--mount", "--state-dir", "--copy", "--name", "--name-style",
                  "--project-name", "--keep", "--no-keep", "--no-checkpoint", "--checkpoint-every",
                  "--checkpoint-mounts"],
    "Network": ["--ask", "--ask-timeout", "--profile", "--allow-host", "--allow-domain", "--allow-shared-wildcard",
                "--allow-http", "--allow-pypi", "--allow-github", "--allow-gitlab",
                "--allow-kernel-org", "--allow-duckduckgo", "--allow-npm", "--allow-tcp", "--allow-udp", "--allow",
                "--allow-host-port",
                "--frontier", "--no-provider-defaults", "--dns", "--nameserver", "--egress-all-allow", "--offline",
                "--network", "--ip", "--ip6", "--subnet", "--subnet6", "--vpn", "--vpn-check", "--vpn-bypass-host-ports", "--vpn-bypass-tcp", "--llm", "--llm-via", "--llm-translate", "--use-case", "--llm-models", "--llm-param", "--llm-tools", "--no-llm-profile", "--llm-for", "--llm-traffic", "--llm-traffic-limit"],
    "Proxy & privacy": ["--mode", "--mode-at-least", "--no-proxy", "--no-inspect", "--upstream-ca", "--rules", "--privacy-check", "--privacy-rules",
                        "--privacy-writes", "--address-by-name", "--canaries", "--no-canaries", "--allow-package", "--package-registry", "--no-package-guard", "--decide", "--pentest-profile", "--pentest-all", "--pentest-scope", "--pentest-rate", "--pentest-window", "--dns-lists", "--no-dns-lists",
                        "--allow-send",
                        "--telemetry", "--redact-activity", "--no-redact-activity",
                        "--log-dir", "--log-debug", "--budget"],
    "Git": ["--identity", "--git-identity", "--git-token-env", "--git-token-file", "--git-token-secret", "--git-logins",
            "--token-proxy", "--git-credentials"],
    "Agent": ["--model", "--effort", "--show-thinking", "--preset", "--preset-value", "--dangerously-skip-permissions", "--mcp", "--mcp-limits", "--mcp-mount", "--mcp-env", "--mcp-service", "--claude-connectors", "--service", "--helper", "--ssh-key", "--with", "--no-companion-tabs", "--kit", "--kit-dir", "--skip-kit", "--no-default-kit",
              "--no-memory", "--no-plugins", "--intro", "--no-intro", "--instructions", "--prompt", "--local-config", "--env", "--secret-env",
              "--api-key", "--publish",
              "--hermes-enable", "--qwen-enable", "--goose-enable", "--openhands-enable", "--nanobot-enable", "--letta-enable",
              "--opencode2-enable",
              "--pi-enable", "--omp-enable", "--vibe-enable", "--zcode-enable"],
    "Login": ["--copy-auth", "--no-auth", "--auth-file", "--auth-from-session", "--auth-setup-token",
              "--login", "--import-codex-auth"],
    "Display & terminal": ["--gui", "--gui-vnc", "--gui-screen", "--gui-wayland", "--browser", "--browser-control",
                           "--browser-profile", "--browser-tor-security", "--audio", "--tmux", "--no-tmux"],
    "Cairn": ["--cairn", "--cairn-workers", "--cairn-origin", "--cairn-goal", "--cairn-hint", "--cairn-board"],
    "ARTEX": ["--artex", "--artex-data", "--artex-port"],
    "Hardware": ["--device", "--gpu"],
    "Limits": ["--memory", "--swap", "--cpus", "--pids", "--tmp-size"],
    "Engine": ["--backend", "--image", "--image-variant", "--nested-containers", "--podman-url", "--binary", "--runtime", "--config", "--no-config", "--probe",
               "--toolchain", "--toolchain-offline"],
}
PATH_OPTIONS = {"--workspace", "--state-dir", "--privacy-rules", "--rules", "--log-dir", "--git-credentials", "--local-config",
                "--auth-file", "--import-codex-auth", "--gui-vnc", "--kit-dir", "--config", "--runtime", "--device"}
# Options the app sets itself (it starts sessions and dry runs on its own).
# --yes: the start's own risk question answered unseen - the app asks itself (ask_first "shared-wildcard") and passes
# what was confirmed as --allow-shared-wildcard, never --yes.
# --fix, --fix-only, --fix-plan: what a start lacks - the app reads the plan and asks itself (prerequisites.py).
# --take-kept, --no-take-kept: what you kept 'always' that a restart or resume does not read - the app asks itself
# (stop_keep.py) and passes the answer.
HIDDEN = {"--session", "--dry-run", "--help", "--version", "--yes", "--fix", "--fix-only", "--fix-plan", "--take-kept",
          "--no-take-kept"}
# A hidden launcher option the app adds to its own starts on this machine (SandboxAI.as_given).
AS_GIVEN = "--workspaces-as-given"
REDACT_OPTION = "--redact-activity"  # a start with the records redacted (the setting redact_activity)
REDACT_SINCE = (0, 2, 76)  # the release whose launcher takes it
# Which answers of a restart's questions (stop_keep.again_words: "again" --again, --again-only, --no-again; "kept"
# --take-kept, --no-take-kept) which command takes since which release (bug class B2: sent to an older host, its
# parser refuses the restart). RESTART_ANSWERS_SINCE: mode and mcp's kept, agents add|swap's both - set by the lead at
# the merge (sandbox-ai's hosts.RESTART_ANSWERS_SINCE marks a copy that takes them all).
RESTART_ANSWERS_SINCE = (0, 2, 89)
ANSWERS_SINCE = {"mode": {"again": (0, 2, 55), "kept": RESTART_ANSWERS_SINCE},
                 "mcp": {"again": (0, 2, 55), "kept": RESTART_ANSWERS_SINCE},
                 "agents": {"again": RESTART_ANSWERS_SINCE, "kept": RESTART_ANSWERS_SINCE}}
SCOPES = ("once", "run", "always")
REMOTE_QUESTION_WAIT = 30  # seconds a host may take to list its open questions (over SSH)
# The options of `approvals allow|deny` newer sandbox-ai versions brought: sent to another host only where its --help lists them.
ANSWER_OPTIONS = ("--no-open", "--name", "--domain", "--address", "--yes", "--all-of-kind", "--host", "--keep", "--all",
                  "--run", "--only", "--json", "--private")
# The decisions per kind that "Block everything new" sets for a sandbox (approvals kinds RUN KIND=deny ...) and "Ask
# again" takes back: the kinds a decision can cover whole (young-packages, new-packages, pushes). The URL guard's kinds
# have values of their own and stay as they are.
BLOCK_KINDS = ("young-packages", "new-packages", "pushes")
# What an allow of every open question leaves to the human (approvals allow --all): a page to open, a canary's alarm.
LEFT_KINDS = ("browser", "canary")
WATCH_SECONDS = 25  # seconds one `approvals watch` waits on a host for a change of its questions (its own most)
# The Files page's folders of a host's sandboxes (host_file_roots: `sandbox-ai list --folders --json` there): how long
# the host has to answer, what each entry is (as file_roots names this machine's), how many are taken.
HOST_FOLDERS_WAIT = 20
HOST_FOLDER_KINDS = ("run", "run-home", "session", "session-home")
HOST_FOLDERS_LIMIT = 500
# How long a host's `COMMAND --help` is kept when its sandbox-ai version is not known (kept per version otherwise; an
# update there drops it, and an option it lacks is asked once more before anything is refused: require_options).
NET_OPTIONS_SECONDS = 120
BASE_NET_OPTIONS = frozenset({"--allow-host", "--allow-tcp", "--allow"})  # what every sandbox-ai since 0.1.70 takes
RECENT_PROJECTS = 12  # projects the app's own list keeps
RECENT_FOLDERS = 10  # recent project folders the wizard offers
MASTER_TRUSTED = 30  # seconds a host's shared SSH connection that carried a command is used without `ssh -O check`
PODS_CACHE_SECONDS = 10  # how long the app keeps a Podman listing (sandbox-ai's own: 2 s); forget_pods() drops it
KIT_NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"  # kits.KIT_NAME
AGENT_PART = re.compile(r"[a-z0-9]{2,12}:[a-z-]{3,16}:[^\x00-\x1f\x7f]{1,500}")  # an id of sandbox-ai kits host-list
SKILL_NAME = r"[a-z0-9][a-z0-9-]{0,63}"  # a new skill's name, as Claude wants it
DRAIN = 2  # seconds call() still reads the output of a command it ended at its timeout
CANCELLED = -2  # the exit status call() gives a command cancelled inside watching() (as Task.run says it)
CUT = -3  # the exit status call() gives a command that printed more than its LIMIT (the read of a sandbox's folder)
CANCEL_POLL = 0.1  # seconds between two looks at a watching() call's cancel
KIT_ACTIONS = {"show", "new", "add-skill", "new-skill", "add-plugin", "add-marketplace", "remove-skill",
               "remove-plugin", "add-hook", "remove-hook", "delete", "enable-plugin", "disable-plugin",
               "remove-marketplace", "import-marketplace"}
# What came with sandbox-ai 0.1.78 (with `plugins marketplaces` and `plugins --marketplaces-only`): the kit actions
# below, and the plugins and marketplaces of the default kit changed by `sandbox-ai kits` (webui's KIT_NEW_ACTIONS and
# KIT_DEFAULT_ACTIONS). Another host is asked first (require_marketplaces) and an older one told to update.
KIT_NEW_ACTIONS = {"enable-plugin", "disable-plugin", "remove-marketplace", "import-marketplace"}
KIT_DEFAULT_ACTIONS = {"add-plugin", "remove-plugin", "enable-plugin", "disable-plugin", "add-marketplace",
                       "remove-marketplace", "import-marketplace"}


class Unavailable(RuntimeError):
    """sandbox-ai is not installed where the app can find it."""


def forbidden_of(policy):
    """{option: forbidden value or None (any use)} of POLICY's "forbid" list."""
    found = {}
    for entry in (policy or {}).get("forbid", []):
        option, equals, value = str(entry).partition("=")
        found.setdefault(option, set()).add(value if equals else None)
    return found



def holds_sandbox_ai(path):
    """Whether the folder PATH is a sandbox-ai checkout or installation: agent_sandbox.py and main.py, there or in its
    sandbox/ folder (what $SANDBOX_AI_HOME and the setting sandbox_ai_home must name)."""
    try:
        home = Path(str(path)).expanduser()
        return any((candidate / "agent_sandbox.py").is_file() and (candidate / "main.py").is_file()
                   for candidate in (home / "sandbox", home))
    except (OSError, ValueError, RuntimeError):
        return False


def locate(which=shutil.which, run=subprocess.run, forbidden=None, package=None):
    """The directory with sandbox-ai's modules (agent_sandbox.py and main.py).

    With $SANDBOX_AI_HOME set, only there: the sandbox-ai command on $PATH is not even looked up. Otherwise the
    sandbox_ai beside this app's package (PACKAGE, default PACKAGE_DIR) when there is one - the PyPI package
    sandbox-ai-app installs both into one place, and the command line of the same installation is the one this app
    was released with, whatever other sandbox-ai comes first on $PATH. Otherwise
    the installation behind the sandbox-ai command (install.sh: its `current` link is kept, not resolved,
    so an update is picked up at the next start; pip or pipx: the package as the command's own Python finds
    it), or the package sandbox_ai importable here. Before the command's Python is run to find its package,
    the command and that interpreter are checked against FORBIDDEN (default: preload_trees(), the folders
    sandboxes can or could write): one lying there is refused (UnsafeInstallation), never run."""
    if os.environ.get("SANDBOX_AI_HOME"):
        home = Path(os.environ["SANDBOX_AI_HOME"]).expanduser()
        for candidate in (home / "sandbox", home):
            if (candidate / "agent_sandbox.py").is_file() and (candidate / "main.py").is_file():
                return candidate
        raise Unavailable(f"SANDBOX_AI_HOME={home} holds no sandbox-ai (agent_sandbox.py and main.py, there or "
                          "in its sandbox/ folder)")
    beside = Path(PACKAGE_DIR if package is None else package).parent / "sandbox_ai"
    if (beside / "agent_sandbox.py").is_file() and (beside / "main.py").is_file():
        return beside
    candidates = []
    command = which("sandbox-ai")
    if command:
        interpreter = script_interpreter(command)
        try:
            check_outside([command] + ([interpreter] if interpreter else []),
                          preload_trees() if forbidden is None else forbidden)
        except InsideSandbox as exc:
            raise UnsafeInstallation(f"The sandbox-ai command found on PATH, {command}, was not run: {exc.path} "
                                     f"lies in {exc.root}, which a sandbox can write or could write in an earlier "
                                     "run. Install sandbox-ai outside sandbox folders, or set SANDBOX_AI_HOME to a "
                                     "checkout you trust.") from None
        path = Path(command)
        for _ in range(8):  # one link at a time: install.sh links bin/sandbox-ai to DATA/current/sandbox-ai
            candidates += [path.parent / "sandbox", path.parent]
            if not path.is_symlink():
                break
            path = Path(os.path.normpath(path.parent / os.readlink(path)))
        candidates += [path.parent / "sandbox", path.parent]
        if interpreter:
            found = package_of(interpreter, run)
            if found:
                candidates.append(Path(found))
    spec = importlib.util.find_spec("sandbox_ai")
    if spec and spec.submodule_search_locations:
        candidates += [Path(p) for p in spec.submodule_search_locations]
    for candidate in candidates:
        if (candidate / "agent_sandbox.py").is_file() and (candidate / "main.py").is_file():
            return candidate
    raise Unavailable("sandbox-ai was not found: install it (install.sh, pip or pipx) or set SANDBOX_AI_HOME")


def script_interpreter(command):
    """The Python of a console script (pip, pipx: '#!/path/to/venv/bin/python'), or None."""
    try:
        with open(command, "rb") as stream:
            first = stream.readline(512)
    except OSError:
        return None
    if not first.startswith(b"#!"):
        return None
    words = first[2:].decode("utf-8", "replace").split()
    if words and Path(words[0]).name.startswith("python") and Path(words[0]).is_file():
        return words[0]
    return None


def package_of(interpreter, run=subprocess.run):
    """Where INTERPRETER finds the package sandbox_ai (a pipx or other virtual environment), or None."""
    script = ("import importlib.util; s = importlib.util.find_spec('sandbox_ai'); "
              "print(list(s.submodule_search_locations)[0] if s and s.submodule_search_locations else '')")
    try:
        result = run([interpreter, "-I", "-c", script], capture_output=True, text=True, timeout=20,
                     stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    found = result.stdout.strip()
    return found if result.returncode == 0 and found else None


class UnsafeInstallation(Unavailable):
    """The sandbox-ai found lies in a folder a sandbox can write: not run."""


class TooOld(RuntimeError):
    """The installed sandbox-ai lacks what the app needs."""


class FoldersScan:
    """One scan of this machine's start folders (starts.folders: it reads every start's options, ~1.7 ms each - 340 ms at
    200 starts), shared by every start whose folders are asked for meanwhile. Kept KEPT seconds; forget() (the list of
    starts changed, an action ran) drops it. Never forgotten under the GUI thread's feet: a scan under way is not
    waited for - the generation tells it that what it read may be out of date, and the next asker scans again."""
    KEPT = 8

    def __init__(self, kept=None):
        self.kept = self.KEPT if kept is None else kept
        self.scanning = threading.Lock()  # (one scan at a time: a second asker waits for it and takes its result)
        self.listed, self.at, self.generation, self.read_generation = None, 0.0, 0, -1

    def forget(self):
        self.generation += 1

    def listing(self, read):
        """What READ() (the scan) returns - the one kept when it is fresh and nothing was forgotten since."""
        def fresh():
            return self.listed is not None and self.read_generation == self.generation \
                and time.monotonic() - self.at < self.kept
        if fresh():
            return self.listed
        with self.scanning:
            if fresh():  # (the asker before us scanned meanwhile)
                return self.listed
            generation = self.generation
            listed = read()
            self.listed, self.at, self.read_generation = listed, time.monotonic(), generation
            return listed


class OlderSandboxAI(ValueError):
    """The sandbox-ai of a host does not know a command (an older one): its host's name."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host


class LlmTunnel:
    """A tunnel made for one start (SandboxAI.open_llm_tunnel): the process that holds it, its port on the host."""

    def __init__(self, sai, process):
        self.sai, self.process, self.port, self.ident = sai, process, None, ""

    def close(self):
        """End it (SIGTERM to its group: its command closes ssh and its record), reaped; harmless twice."""
        process = self.process
        if process is None:
            return
        self.process = None
        with contextlib.suppress(OSError, ProcessLookupError):
            os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(OSError, ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(timeout=3)
        for stream in (process.stdout, process.stderr):
            with contextlib.suppress(OSError, ValueError):
                if stream is not None:  # (an ARTEX console's tunnel has no stdout: DEVNULL)
                    stream.close()
        with self.sai._signal_lock:
            self.sai._processes.discard(process)


# -- the rest of this module is in parts (BACKEND_PARTS, beside it) --
# backend.py was one file of 12300 lines; since 0.2.83 its code is in backend_NN_*.py. Each part runs in THIS module's
# namespace, in order, as if its text stood here: every name is still backend.NAME, and a test's
# monkeypatch.setattr(backend, "NAME", ...) reaches the code that moved (a module of its own would read its own globals).
# SandboxAI is the class of the three mixins of the first parts.

BACKEND_PARTS = (
    "backend_01_core.py",
    "backend_02_projects_hosts.py",
    "backend_03_features.py",
    "backend_04_helpers.py",
    "backend_05_arguments.py",
)


def _run_part(file):
    """Run the part FILE in this module's namespace. Its bytecode is cached like an import's (__pycache__)."""
    from importlib.machinery import SourceFileLoader
    path = str(Path(__file__).resolve().with_name(file))
    exec(SourceFileLoader(file[:-3], path).get_code(file[:-3]), globals())


for _part in BACKEND_PARTS[:3]:
    _run_part(_part)


class SandboxAI(SandboxAICore, SandboxAIProjects, SandboxAIFeatures):
    """One sandbox-ai installation (its methods are in the three mixins, backend_01 to backend_03)."""


for _part in BACKEND_PARTS[3:]:
    _run_part(_part)
