#!/usr/bin/env python3
"""Detachable sandbox sessions: start, attach, pause, resume, stop.

Every interactive start is one (named automatically, or with --name/--session). A session runs the normal
launcher as a background supervisor. Inside the sandbox the guard starts a detached tmux session (windows
"agent" and "shell"), so terminals can attach and detach while the agent keeps working; closing the terminal
detaches.
State lives in $XDG_STATE_HOME/sandbox-ai/sessions/ID (ID: the session's first name; after a rename,
session.json's "name" is its name):

  session.json     agent, launcher options, name, supervisor PID, pod name
  home/            persistent sandbox HOME (--state-dir), when the session keeps it ("keep")
  tmux/            tmux socket directory, bound at /sandbox/tmux
  supervisor.log   launcher output
  paused           present while the session is frozen
  exit.json        run, exit status and end of its last run (written by the launcher)

A session that does not keep its HOME is removed once it has ended; its history stays (starts.py).
"""
import argparse
import contextlib
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import socket
import stat
import subprocess
import sys
import secrets
import tempfile
import time
from types import SimpleNamespace
import threading

LOADING = threading.RLock()  # the lazily loaded helper modules below

HERE = Path(__file__).resolve().parent


def launch_log():
    """launchlog.py, the one copy of this process (launcher.log; DEBUG lines with SANDBOX_AI_DEBUG=1)."""
    loaded = sys.modules.get("sandbox_ai_launchlog")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_launchlog", HERE / "launchlog.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        loaded = sys.modules.setdefault("sandbox_ai_launchlog", module)
    return loaded


LOG = launch_log()
PROC = Path("/proc")
READY_TIMEOUT = 120
READY_POLL, READY_PROBE_POLL = 0.05, 0.2  # seconds between two looks whether a session's terminal relay is up
DETACH_GRACE = 3   # seconds the terminal relay may take to go once the agent ended
ENDING_WAIT = 60   # seconds a supervisor may take to clean up after its agent ended
# Restarting a stopped session continues the agent's most recent conversation.
CONTINUE_ARGS = {"claude": ["--continue"], "codex": ["resume", "--last"], "opencode": ["--continue"],
                 "opencode2": ["--continue"],
                 "hermes": ["--continue"], "qwen": ["--continue"],
                 "dsh": [],  # DSH's web UI lists its own sessions (~/.dsh/sessions); a task names one
                 "goose": ["session", "--resume"],
                 "openhands": [],  # the Canvas lists its own conversations (~/.openhands); a task resumes with --resume
                 "nanobot": [],  # its terminal client's /sessions lists its own (no "the last one" option)
                 "letta": [],  # Letta Code goes on with the project's last conversation by itself
                 "pi": ["--continue"],  # the project's last session (~/.pi/agent/sessions)
                 "omp": ["--continue"],  # the project's last session (~/.omp/agent/sessions)
                 "vibe": ["--continue"],  # this terminal's last session in the folder, else the folder's newest
                 "zcode": ["--continue"]}  # the folder's last session
# Agent arguments that run one task and exit; repeating them on a restart would run it again.
ONE_SHOT_ARGS = {"-p", "--print", "exec", "e", "run", "-z", "--oneshot", "headless"}
# The same, an agent's own (Qwen Code's long form of -p; OpenCode's --prompt is no task of its own); also NAME=VALUE.
ONE_SHOT_OPTIONS = {"qwen": {"--prompt"}, "openhands": {"task"}, "nanobot": {"--message", "-m"},
                    "vibe": {"--prompt", "--prompt-file"}, "zcode": {"--prompt", "-p"}}
# Options whose value is the first task of an interactive session (a preset's prompt, presets.prompt_args): dropped
# with their value on a restart, which would give the agent that task again.
PROMPT_OPTIONS = {"opencode": {"--prompt"}, "opencode2": {"--prompt"}, "qwen": {"--prompt-interactive", "-i"},
                  "hermes": {"--query", "-q", "--query-file"}}
# Options that take a value, per agent; anything not listed counts as a switch.
VALUE_OPTIONS = {
    "claude": {"--model", "--fallback-model", "--effort", "--add-dir", "--permission-mode", "--allowedTools",
               "--allowed-tools", "--disallowedTools", "--disallowed-tools", "--append-system-prompt",
               "--system-prompt", "--mcp-config", "--settings", "--agents", "--output-format", "--input-format"},
    "codex": {"--model", "-m", "--sandbox", "-s", "--profile", "-p", "--config", "-c", "--cd", "-C",
              "--ask-for-approval", "-a", "--image", "-i", "--add-dir"},
    "opencode": {"--model", "-m", "--agent", "--log-level", "--port", "--hostname"},
    "opencode2": {"--session", "-s", "--prompt", "--server", "--log-level", "--model", "-m", "--agent", "--format",
                  "--file", "-f", "--title", "--port", "--hostname", "--cors", "--replay-limit", "--completions"},
    "hermes": {"--model", "-m", "--provider", "--reasoning", "--toolsets", "-t", "--resume", "-r", "--in",
               "--skills", "-s", "--usage-file", "--query", "-q", "--query-file", "--image"},
    "qwen": {"--model", "-m", "--approval-mode", "--resume", "-r", "--session-id", "--prompt", "-p",
             "--prompt-interactive", "-i", "--mcp-config", "--append-system-prompt", "--system-prompt",
             "--output-format", "-o", "--include-directories", "--add-dir", "--extensions", "-e", "--auth-type",
             "--openai-base-url", "--max-session-turns", "--worktree", "--output-style", "--fallback-model"},
    "dsh": {"--profile", "--patch", "--port", "--host", "--public-url", "--trusted-host", "--tls-cert", "--tls-key",
            "--session-id", "--from-default-profile"},
    "goose": {"--name", "-n", "--session-id", "--path", "--system", "--max-tool-repetitions", "--max-turns",
              "--container", "--with-extension", "--with-streamable-http-extension", "--with-builtin", "--provider",
              "--model", "--instructions", "-i", "--text", "-t", "--recipe", "--params", "--sub-recipe",
              "--output-format", "--port", "--host"},
    "openhands": {"-p", "--port", "-H", "--host", "--text"},
    "nanobot": {"--message", "-m", "--session", "-s", "--workspace", "-w", "--config", "-c", "--theme", "--port", "-p",
                "--gateway-port", "--host", "-H", "--timeout", "-t", "--home"},
    "letta": {"--model", "-m", "--agent", "-a", "--name", "-n", "--system", "-s", "--system-custom",
              "--personality", "--toolset", "--backend", "--output-format", "--input-format", "--from-agent",
              "--computer", "--skills", "--skill-sources", "--memfs-startup", "--reflection-trigger",
              "--reflection-step-count", "--conv", "--conversation", "--base-tools", "--permission-mode",
              "--tools", "--allowedTools", "--disallowedTools", "--client-message-id"},
    "pi": {"--provider", "--model", "--api-key", "--thinking", "--models", "--session", "--session-id", "--fork",
           "--session-dir", "--name", "-n", "--tools", "-t", "--exclude-tools", "-xt", "--extension", "-e", "--skill",
           "--prompt-template", "--theme", "--use-theme", "--system-prompt", "--append-system-prompt", "--tui-mode",
           "--mode", "--export"},
    "omp": {"--model", "--smol", "--slow", "--plan", "--goal", "--prewalk-into", "--plan-yolo-into", "--provider",
            "--api-key", "--system-prompt", "--system-prompt-template", "--append-system-prompt", "--profile", "--alias",
            "--cwd", "--mode", "--add-dir", "--resume", "-r", "--restore", "--session-dir", "--models", "--tools",
            "--thinking", "--service-tier", "--skills", "--hook", "--extension", "-e", "--export", "--spinner-interval",
            "--max-fps", "--motion", "--max-time", "--warn-cost", "--max-cost", "--approval-mode", "--plugin-dir",
            "--provider-session-id", "--prompt-cache-key"},
    "vibe": {"--workdir", "--prompt", "-p", "--output", "--max-turns", "--max-price", "--max-tokens", "--time-limit",
             "--prompt-file", "--system-prompt-file", "--output-dir", "--agent", "--approval-policy", "--model",
             "--thinking", "--enabled-tools", "--disabled-tools", "--worktree", "--add-dir", "--agent-socket",
             "--resume"},
    "zcode": {"--prompt", "-p", "--output-format", "--browser-use", "--browser-executable", "--browser-state", "--cwd",
              "--locale", "--resume", "--target", "--toolsearch-mode", "--total-tokens-reminder",
              "--agent-always-background", "--mode", "--surface", "--workflow-mode", "--scope", "-s",
              "--disallowed-tools"},
}
# Options that pick the conversation themselves; the restart adds its own continue arguments.
SESSION_OPTIONS = {"claude": {"--continue", "-c", "--resume", "-r", "--session-id"},
                   "codex": set(), "opencode": {"--continue", "-c", "--session", "-s"},
                   "opencode2": {"--continue", "-c", "--session", "-s", "--fork"},
                   "hermes": {"--continue", "-c", "--resume", "-r"},
                   "qwen": {"--continue", "-c", "--resume", "-r", "--session-id"}, "dsh": {"--session-id"},
                   "goose": {"--resume", "-r", "--name", "-n", "--session-id"},
                   "openhands": {"--resume", "-r"}, "nanobot": {"--session", "-s"},
                   "letta": {"--resume", "-r", "--new", "--new-agent", "--agent", "-a", "--name", "-n", "--conv",
                             "--conversation"},
                   "pi": {"--continue", "-c", "--resume", "-r", "--session", "--session-id", "--fork",
                          "--no-session"},
                   "omp": {"--continue", "-c", "--resume", "-r", "--restore", "--no-session", "--session-dir"},
                   "vibe": {"--continue", "-c", "--resume"}, "zcode": {"--continue", "-c", "--resume"}}
_launcher = None
_launcher_source = None  # starts.py's launcher() when starts.py loaded this module: one launcher for all of its modules
_starts = None


def starts():
    """starts.py (names, history), sharing this module's launcher."""
    global _starts
    if _starts is None:
        spec = importlib.util.spec_from_file_location("sandbox_starts_for_sessions", HERE / "starts.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _starts is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                loaded._modules["agent_sandbox"] = launcher()
                _starts = loaded
    return _starts


def launcher():
    global _launcher
    if _launcher is None and _launcher_source is not None:
        _launcher = _launcher_source()
    if _launcher is None:
        spec = importlib.util.spec_from_file_location("agent_sandbox_for_sessions", HERE / "agent_sandbox.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _launcher is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _launcher = loaded
    return _launcher


_liveness = None


def liveness():
    """liveness.py: whether a session's last run still runs without its supervisor (its Podman pod)."""
    global _liveness
    if _liveness is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_liveness_for_sessions", HERE / "liveness.py")
        with LOADING:
            if _liveness is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _liveness = loaded
    return _liveness


# What reading the sessions needs of the launcher, without loading it (`sandbox-ai list`, `net list` and the app's
# looks, every few seconds): the launcher's names and helpers (a test keeps both the same).
SESSION_NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}"
START_ID = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,47}"
_procinfo = None


def printable(text):
    """launcher().printable: TEXT safe for a terminal, control, bidi and other non-printable characters escaped."""
    return "".join(c if c in "\n\t" or c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256
                   else f"\\u{ord(c):04x}" for c in str(text))


def procinfo():
    """procinfo.py: the launcher's once that is loaded (one for all), else one of its own."""
    global _procinfo
    if _launcher is not None:
        return _launcher.procinfo()
    if _procinfo is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_procinfo_for_sessions", HERE / "procinfo.py")
        with LOADING:
            if _procinfo is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _procinfo = loaded
    return _procinfo


def process_cmdline(pid, start, proc):
    """launcher().process_cmdline, through the launcher once that is loaded."""
    if _launcher is not None:
        return _launcher.process_cmdline(pid, start, proc)
    return procinfo().recorded_cmdline(pid, start, proc)


def root():
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "sessions"


def session_dir(name):
    """The directory of the session whose id (its first name) is NAME."""
    if not isinstance(name, str) or not re.fullmatch(START_ID, name):
        raise ValueError(f"Invalid session name: {printable(str(name))!r}")
    return root() / name


def display(key, data):
    """The name of the session KEY: session.json's "name" (after a rename), else its id."""
    name = data.get("name") if isinstance(data, dict) else None
    return name if isinstance(name, str) and re.fullmatch(SESSION_NAME, name) else key


def resolve(name):
    """The id of the session called NAME: by its name first, then by its id; ValueError if there is none."""
    if not isinstance(name, str):
        raise ValueError("No session named None")
    by_id = None
    if root().is_dir():
        for directory in sorted(root().iterdir()):
            if directory.is_symlink() or not re.fullmatch(START_ID, directory.name):
                continue
            try:
                data = json.loads((directory / "session.json").read_text())
            except (OSError, ValueError, RecursionError):
                data = None
            if data is not None and display(directory.name, data) == name:
                return directory.name
            if directory.name == name and (directory / "session.json").exists():
                by_id = name
    if by_id is None:
        raise ValueError(f"No session named {printable(name)}")
    return by_id


def new_key(name):
    """The id for a new session called NAME: NAME, or NAME-xxxx when a renamed session has that directory."""
    key = name
    while (root() / key).exists() or (root() / key).is_symlink():
        key = f"{name}-{secrets.token_hex(2)}"
    return key


def rename(key, name):
    """Call the session KEY NAME from now on (its id, directory and pod stay)."""
    with session_lock(key):
        data = load(key)
        data["name"] = name
        save(key, data)


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def activity_event(name, event, **details):
    """Note EVENT (pause, resume, attach, detach, shell, shell-end) of the running session NAME in its timeline
    (activity.py; DETAILS: a shell's command, its exit status; never fails)."""
    try:
        spec = importlib.util.spec_from_file_location("sandbox_ai_activity_for_sessions", HERE / "activity.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.session_event(name, event, launcher().runs_dir(), **details)
    except Exception:  # noqa: BLE001 - the session command matters more than its timeline
        return False


def load(name):
    path = session_dir(name) / "session.json"
    if not path.is_file():
        raise ValueError(f"No session named {printable(name)}")
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or shape_problem(data):  # valid JSON of another shape is as damaged as a broken file
        raise ValueError(f"the record of session {printable(name)} is damaged"
                         + (f" ({shape_problem(data)})" if isinstance(data, dict) else "") + f": {path}")
    return data


def shape_problem(data):
    """What makes the session record DATA unusable although it is a JSON object (edited by hand, damaged): resume, copy
    and report ended with a TypeError on it. None when its fields have their shapes."""
    if not isinstance(data.get("agent"), str):
        return "agent is no name"
    for key in ("options", "agent_args"):
        if key in data and not (isinstance(data[key], list) and all(isinstance(item, str) for item in data[key])):
            return f"{key} is no list of words"
    for key in ("cwd", "workspace", "name", "run", "pod", "podman_url", "backend", "project"):
        if data.get(key) is not None and not isinstance(data[key], str):
            return f"{key} is no text"
    return None


def save(name, data):
    directory = session_dir(name)
    fd, temporary = tempfile.mkstemp(prefix=".session-", dir=directory)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(data, stream, indent=2)
        os.replace(temporary, directory / "session.json")
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


# What names a start (or says whether it keeps its HOME) rather than configures its sandbox: not saved with its
# options; the switches take no value.
START_OPTIONS = ("--session", "--name", "--project-name")
START_SWITCHES = ("--keep", "--no-keep")


def split_argv(argv):
    """Launcher options without the agent, the naming options (START_OPTIONS) and agent arguments."""
    options, agent_args = list(argv[1:]), []
    if "--" in options:
        position = options.index("--")
        options, agent_args = options[:position], options[position + 1:]
    kept, skip = [], False
    for value in options:
        if skip:
            skip = False
        elif value in START_OPTIONS:
            skip = True
        elif value not in START_SWITCHES and not value.startswith(tuple(option + "=" for option in START_OPTIONS)):
            kept.append(value)
    return kept, agent_args


def drop_option(options, option):
    """OPTIONS (long forms, without "--" and agent arguments) without OPTION and its value ("--x v" or "--x=v")."""
    kept, skip = [], False
    for value in options:
        if skip:
            skip = False
        elif value == option:
            skip = True
        elif not value.startswith(option + "="):
            kept.append(value)
    return kept


def alive(name, data):
    """The supervisor PID still runs this session's launcher (not a reused PID). A start in the foreground (a
    task) is its own launcher: the recorded PID of that start time, running agent_sandbox.py."""
    cmdline = process_cmdline(data.get("pid"), data.get("pid_start"), PROC)
    if foreground(data):
        # The launcher's own file by name (not "test_agent_sandbox.py" or any path merely ending like it).
        return data.get("pid_start") is not None and any(os.path.basename(arg) == b"agent_sandbox.py"
                                                         for arg in cmdline)
    return os.fsencode(str(session_dir(name) / "tmux")) in cmdline


def foreground(data):
    """A start that runs (or last ran) in the foreground of a terminal or script: no tmux, nothing to attach."""
    return data.get("mode") == "foreground"


def status(name, data):
    """running, paused, stopped, or orphaned: its supervisor is gone (killed without its cleanup) but its Podman pod
    still runs the sandbox (lost). An orphaned session is attached to as a running one; `stop` ends its pod and
    records the end, after which it is resumed as any stopped one."""
    if not alive(name, data):
        found = lost(name, data)
        state = "orphaned" if found else "stopped"
        end = orphan_end(name, data) if found else None
        why = (liveness().end_text(end) + ", its pod still runs" if end else
               "its supervisor is gone, its pod still runs" if found else
               "its supervisor is gone; Podman did not answer whether its pod runs" if found is None else
               "its supervisor is gone (no pod of its run runs)")
    else:
        state = "paused" if (session_dir(name) / "paused").exists() else "running"
        why = f"its supervisor (PID {data.get('pid')}) runs" + (", paused" if state == "paused" else "")
    LOG.changed(("session", name), state, "session", f"{display(name, data)}: {state}: {why}")
    return state


def orphan_end(name, data):
    """The record of the end of the session NAME's supervisor in its current run (liveness.supervisor_end): its
    launcher's or its sandbox's word in the run's directory, else its terminal's in the session's directory; None."""
    run = data.get("run") if isinstance(data, dict) else None
    if not isinstance(run, str) or not liveness().RUN_ID.fullmatch(run):
        return None
    with contextlib.suppress(Exception):  # (a damaged record: the general reason is said)
        for base in starts().module("net").run_dirs():
            end = liveness().supervisor_end(base / run, run=run)
            if end:
                return end
    return liveness().supervisor_end(session_dir(name), run=run)


def lost(name, data):
    """The session's last run still runs without its supervisor: True when its Podman pod (session.json "pod") runs
    a container although the supervisor is gone, False when it does not (or the run's end was recorded: exit.json
    of that run; or no Podman pod), None when Podman does not answer. Asked only once the supervisor is gone."""
    pod = data.get("pod") if isinstance(data, dict) else None
    if data.get("backend") != "podman" or not isinstance(pod, str) or not liveness().POD_NAME.fullmatch(pod):
        return False
    if ended_run(name, data):
        return False
    url = data.get("podman_url") if isinstance(data.get("podman_url"), str) else None
    return liveness().pod_live(pod, url)


def ended_run(name, data):
    """exit.json records the end of the session's current run (its launcher, or `stop`, wrote it)."""
    try:
        ended = json.loads((session_dir(name) / "exit.json").read_text())
    except (OSError, ValueError, RecursionError):
        return False
    return isinstance(ended, dict) and ended.get("run") == current_run(name, data)


def descendants(pid):
    children = {}
    for child, (ppid, _, _) in launcher().procinfo().table(PROC).items():  # /proc; sysctl on macOS
        children.setdefault(ppid, []).append(child)
    order, queue = [], [pid]
    while queue:
        current = queue.pop(0)
        for child in sorted(children.get(current, [])):
            if mcp_supervisor(child):
                continue  # shared with other agents: never frozen or signalled with this session
            order.append(child)
            queue.append(child)
    return order


def mcp_supervisor(pid):
    """An MCP server supervisor started from this session; it serves other agents too."""
    return b"--mcp-socket-dir" in (launcher().procinfo().cmdline(pid, PROC) or [])


def signal_tree(pid, sig, include_root=True):
    """SIG to PID and its descendants (not MCP servers); without INCLUDE_ROOT to the descendants only (a
    launcher in a terminal must not stop itself: the shell would take the terminal back)."""
    # Parents first, so a stopped parent cannot fork unseen children; a
    # second pass catches anything created during the first.
    for _ in range(2 if sig == signal.SIGSTOP else 1):
        for target in [*([pid] if include_root else []), *descendants(pid)]:
            try:
                os.kill(target, sig)
            except ProcessLookupError:
                pass


def restart_args(data, config_args=(), binary=False):
    """Agent arguments for restarting a stopped session.

    The original agent arguments (from the command line, else the project configuration's
    agent_args) are kept before the continue arguments when they are options, such as
    --model sonnet or Codex's --sandbox read-only; one-shot tasks and prompts are not.
    BINARY: the project configuration sets --binary."""
    # A custom --binary is not an agent CLI; repeat its original arguments.
    if binary or any(value == "--binary" or value.startswith("--binary=") for value in data["options"]):
        return data["agent_args"] or list(config_args)
    # The first start never came up: there is no conversation to continue.
    if data.get("ready") is False:
        return data["agent_args"]
    base = list(data["agent_args"]) or list(config_args)
    # (-z TASK and --oneshot=TASK alike: what an option is named counts, with or without its value in one word)
    named = {arg.split("=", 1)[0] if arg.startswith("-") else arg for arg in base}
    one_shot = base[:1] in (["exec"], ["e"]) if data["agent"] == "codex" else \
        bool((ONE_SHOT_ARGS | ONE_SHOT_OPTIONS.get(data["agent"], set())) & named)
    if one_shot:
        return CONTINUE_ARGS[data["agent"]]
    return leading_options(data["agent"], base) + CONTINUE_ARGS[data["agent"]]


def leading_options(agent, args):
    """The options at the start of ARGS with their values, up to the first prompt or subcommand.
    Conversation-selecting options are dropped; an unknown option right before a positional
    argument is dropped too, since that argument may have been its value."""
    kept, index = [], 0
    values, sessions, prompts = VALUE_OPTIONS[agent], SESSION_OPTIONS[agent], PROMPT_OPTIONS.get(agent, set())
    while index < len(args):
        arg = args[index]
        if arg == "--" or not arg.startswith("-") or arg == "-":
            break
        name = arg.split("=", 1)[0]
        if name in prompts:
            # The first task, with its value (one that starts with "-" too: a preset's "--prompt -fix it").
            index += 1 if "=" in arg else 2
            continue
        takes_value = name in values and "=" not in arg
        has_next = index + 1 < len(args) and not args[index + 1].startswith("-")
        if name in sessions:
            # --resume [ID]: skip its optional value as well.
            index += 2 if has_next and name in ("--resume", "-r", "--session-id", "--session", "-s") else 1
            continue
        if takes_value:
            if index + 1 >= len(args):
                break
            kept += [arg, args[index + 1]]
            index += 2
            continue
        if has_next and name not in values and "=" not in arg:
            # A switch followed by a positional argument: the argument is a prompt, unless the
            # switch is an option we do not know that takes a value; keep neither to be safe.
            break
        kept.append(arg)
        index += 1
    return kept


@contextlib.contextmanager
def names_lock():
    """Exclusive, waiting lock over every start's choice of a name: the check that a name is free and the
    session.json that takes it are one step (two starts with the same --name at once: the second is refused)."""
    root().mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(root() / ".names.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def claim_name(key, name, data):
    """Save DATA as session KEY's session.json, NAME being free for it: under names_lock, checked again against
    every other start's name (a start of the same name may have saved its own since the name was first checked;
    another id of that name is fine, new_key chose this one beside it)."""
    with names_lock():
        for entry in starts().entries():
            if entry.get("id") != key and entry.get("name") == name and entry.get("state") != "damaged":
                raise ValueError(f"The name {launcher().printable(name)} was taken meanwhile; choose another")
        save(key, data)


class Locked(ValueError):
    """Another command holds the session's lock right now (it starts or stops it)."""


@contextlib.contextmanager
def session_lock(name, create=False):
    """Exclusive lock for commands that change a session's state; a second one fails at once.

    Not inherited by the supervisor (Python opens files close-on-exec), so it ends with the command."""
    directory = session_dir(name)
    if create:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    elif not directory.is_dir():
        raise ValueError(f"No session named {launcher().printable(name)}")
    fd = os.open(directory / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Locked(still_starting_text(name) or f"Session {launcher().printable(name)} is being started or "
                         "stopped by another command; try again in a moment") from None
        yield
    finally:
        os.close(fd)


def still_starting_text(name):
    """What a command refused by the lock of the session NAME is told when the holder is its start, which waits for its
    terminal (its supervisor runs, it was never ready): for as long as the start says new steps, up to
    progress.START_CAP - not "try again in a moment". None otherwise (a stop, a pause: a moment indeed)."""
    try:
        data = load(name)
        if data.get("ready") or status(name, data) != "running":
            return None
    except Exception:  # noqa: BLE001 - only the words depend on it: the refusal stays
        return None
    shown = launcher().printable(display(name, data))
    minutes = max(1, progress_module().START_CAP // 60)
    return (f"Session {shown} is still starting: the command that started it waits for its terminal (as long as it "
            f"says new steps, up to {minutes} minutes) and holds it meanwhile; try again once it is up - or end that "
            f"start in its terminal (Ctrl-C), then: sandbox-ai stop {shown}")


def attach_if_terminal(name):
    if sys.stdin.isatty() and sys.stdout.isatty():
        return attach(name)
    return 0


def own_home(data):
    """The folder of yours that is the session's HOME (a start with --state-dir, the command line's or the project
    file's), or None. Review 2026-12-02 r3-1: such a start was saved with "keep": False (it has no HOME of its own to
    keep), so a stopped one was pruned, its resume refused and a restart ended it for good - though its resumes are
    meant to use that folder. It is recorded as "own_home" now; a session saved before (keep False, the folder only
    among its options) is read the same. Only an absolute path counts."""
    if not isinstance(data, dict):
        return None
    named = data.get("own_home")
    if isinstance(named, str) and named and os.path.isabs(named):
        return named
    options = data.get("options")
    if data.get("keep") is False and isinstance(options, list):
        found = None
        for index, value in enumerate(options):
            if value == "--state-dir" and index + 1 < len(options):
                found = options[index + 1]
            elif isinstance(value, str) and value.startswith("--state-dir="):
                found = value.partition("=")[2]
        if isinstance(found, str) and found and os.path.isabs(found):
            return found
    return None


def keeps_home(data):
    """The session keeps its HOME (sessions of versions before 0.1.30 always do): its own, or - own_home - yours."""
    return data.get("keep", True) is not False or own_home(data) is not None


def home_dir(name, data):
    """The HOME folder of the session NAME (DATA: its session.json): yours (own_home), else home/ of its folder."""
    return Path(own_home(data) or session_dir(name) / "home")


def state_dir_args(name, data):
    """The --state-dir a run of the session gets: its kept HOME's folder - yours, or home/ of its own folder - and none
    for a start that discards its HOME (the launcher makes a fresh one)."""
    return ["--state-dir", str(home_dir(name, data))] if keeps_home(data) else []


# session.json "shell_relay": 1 - the sandbox has the relay of `sandbox-ai shell` (0.1.97), both relays' sockets in the
# session's tmux folder, which the sandbox can write; SEALED_RELAYS - they lie in tmux/relay, bound by the supervisor
# and read-only for every process of the sandbox (0.1.117: runtime.SealedRelays, security review SAI-14).
SEALED_RELAYS = 2
RELAY_FOLDER = "relay"


def sealed_relays(data):
    """The session of DATA (its session.json, which only the host writes) was started with its relays' sockets where
    its sandbox cannot replace them (SEALED_RELAYS)."""
    made = data.get("shell_relay") if isinstance(data, dict) else None
    return isinstance(made, int) and not isinstance(made, bool) and made >= SEALED_RELAYS


def relay_socket(directory, data, kind="attach"):
    """The socket of the KIND relay (attach, shell) of the session in DIRECTORY: tmux/relay/KIND.sock for a start with
    sealed relays (sealed_relays), tmux/KIND.sock for one started by a sandbox-ai before 0.1.117 that still runs. Which
    of the two is read from the session's record, never from what lies in the folder: a sealed session's client never
    falls back to the place its sandbox can write."""
    tmux = Path(directory) / "tmux"
    return (tmux / RELAY_FOLDER if sealed_relays(data) else tmux) / f"{kind}.sock"


def relay_inside(data, kind="attach"):
    """The same socket as the sandbox names it (macOS: the client runs in the container, through podman exec)."""
    l = launcher()
    if sealed_relays(data):
        return l.RUNTIME.RELAY_ATTACH if kind == "attach" else l.RUNTIME.RELAY_SHELL
    return l.ATTACH_SOCKET if kind == "attach" else l.SHELL_SOCKET


def relay_listening(socket_path):
    """The sandbox's terminal relay still accepts connections (the sandbox runs). The socket is checked like
    attach_client does: the directory is writable from the sandbox."""
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        fd = os.open(socket_path, os.O_PATH | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid():
                return False
            client.settimeout(2)
            client.connect(f"/proc/self/fd/{fd}")
        finally:
            os.close(fd)
        return True
    except OSError:
        return False
    finally:
        client.close()


def machine_relay_listening(data, runner=None):
    """macOS: the terminal relay in podman machine's VM accepts (runtime.py --internal-attach-probe through podman
    exec; its socket does not cross the VM's shared folders)."""
    try:
        done = (runner or subprocess.run)(launcher().machine_exec(data, ["--internal-attach-probe",
                                                                          relay_inside(data)], interactive=False),
                                          stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        LOG.debug("session", f"the terminal relay in podman machine's VM gave no answer (pod {data.get('pod')})", exc)
        return False
    return done.returncode == 0


def terminal_listening(name, data):
    """The session's terminal relay still accepts connections (the sandbox runs)."""
    if launcher().machine_record(data):
        return machine_relay_listening(data)
    return relay_listening(relay_socket(session_dir(name), data))


def begin(a, argv):
    """A kept start in the foreground (a task, no terminal, --no-tmux): its directory, HOME and session.json,
    made by the launcher that runs it right here (plan_kept_home chose a.start_key and a.state_dir)."""
    key = a.start_key
    directory = session_dir(key)
    with session_lock(key, create=True):
        if (directory / "session.json").exists():
            raise ValueError(f"The name {launcher().printable(a.start_name)} was taken meanwhile; choose another")
        for path in (directory, directory / "home"):
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
            path.chmod(0o700)
        options, agent_args = split_argv(argv)
        pid = os.getpid()
        data = {"agent": a.agent, "options": options, "agent_args": agent_args, "backend": a.backend,
                "podman_url": a.podman_url, "cwd": os.getcwd(), "created": now(),
                # A remote /work (sshfs://): its source, not the mount point of a run
                "workspace": (getattr(a, "remote_given", None) or {}).get(a.workspace, a.workspace),
                "cwd_project": getattr(a, "cwd_project", None),
                "ready": True, "name": a.start_name, "project": launcher().project_label(a), "keep": True,
                "mode": "foreground", "pid": pid, "pid_start": launcher().process_start(pid, PROC), "started": now(),
                "pid_ns": liveness().pid_namespace(),
                "run": a.run_id, "pod": launcher().pod_name(a) if a.backend == "podman" else None}
        claim_name(key, a.start_name, data)


def discard_unstarted(a):
    """The launcher's cleanup of a kept start in the foreground: if it never got as far as running (refused or
    failed before it registered), its directory goes again; it was never a start to come back to."""
    if getattr(a, "control_dir", None) is None and getattr(a, "start_key", None):
        shutil.rmtree(session_dir(a.start_key), ignore_errors=True)


def exit_status(name, data):
    """The exit status of the session's last run (exit.json, written by its launcher), or None."""
    try:
        ended = json.loads((session_dir(name) / "exit.json").read_text())
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(ended, dict) or ended.get("run") != current_run(name, data):
        return None
    status = ended.get("status")
    return status if isinstance(status, int) and not isinstance(status, bool) else None


def prune(name, locked=False):
    """Remove the session NAME if it has ended and does not keep its HOME (its history stays); True if
    removed. Under the session's lock (LOCKED: the caller holds it): a session being started (saved, no
    supervisor yet) holds it and looks stopped, so it is left alone, never removed under its starting
    supervisor."""
    def remove():
        data = load(name)
        if keeps_home(data) or status(name, data) != "stopped":
            return False
        if not alive(name, data) and (lost(name, data) is None
                                      or not liveness().same_namespace(data.get("pid_ns"))):
            return False  # Podman did not answer, or its supervisor's PIDs are not visible here: it may still run
        shutil.rmtree(session_dir(name), onerror=make_writable_and_retry)
        return True
    try:
        if locked:
            return remove()
        # A first look without the lock: what keeps its HOME or runs is not locked at all (sandbox-ai list and the
        # app look at every session often; a start, stop or pause of one at that moment would be refused as busy).
        data = load(name)
        if keeps_home(data) or status(name, data) != "stopped":
            return False
        with session_lock(name):
            return remove()
    # gone, damaged (a session.json that is no object included), or being started or stopped by another command
    except (OSError, ValueError, AttributeError, TypeError):
        return False


# tmux's last words when the session a client attaches to is gone: the terminal's relay still answered, the agent's
# tmux server had no session any more (a guard of an earlier version left the relay running after its session ended).
TMUX_GONE = re.compile(rb"(?:no sessions|can't find session\b[^\r\n]*|no server running on [^\r\n]*|"
                       rb"server exited unexpectedly|lost server)\s*\Z")
TERMINAL_SEQUENCE = re.compile(rb"\x1b\[[0-9;?]*[ -/]*[@-~]")
ENDED_LIMIT = 4096
# A start's supervisor.log is appended to at every start and resume (the supervisor's own output, one line per log
# rotation among it); a start that lives for months with its resumes grew it without end. Over SUPERVISOR_LOG_LIMIT at a
# start, it keeps its newest SUPERVISOR_LOG_KEEP bytes (from the start of a line). SANDBOX_AI_SUPERVISOR_LOG_MIB sets
# the limit in MiB (it keeps half of it), 0 never trims.
SUPERVISOR_LOG_LIMIT = 8 << 20
SUPERVISOR_LOG_KEEP = 4 << 20


def supervisor_log_limits(environ=None):
    """(limit, keep) of a start's supervisor.log: SANDBOX_AI_SUPERVISOR_LOG_MIB (0: (None, None), never trimmed), else
    SUPERVISOR_LOG_LIMIT and SUPERVISOR_LOG_KEEP; a value that is no number counts as unset."""
    value = (os.environ if environ is None else environ).get("SANDBOX_AI_SUPERVISOR_LOG_MIB", "").strip()
    if value.isdigit():
        mib = int(value)
        return (None, None) if mib == 0 else (mib << 20, mib << 19)
    return SUPERVISOR_LOG_LIMIT, SUPERVISOR_LOG_KEEP


def trimmed_text(tail, size):
    """(bytes, removed): the end of a log of SIZE bytes, TAIL (from a whole line on), after a first line that says how
    much older output was removed; REMOVED the bytes that go."""
    start = tail.find(b"\n") + 1  # from the next whole line
    kept = tail[start:] if 0 < start < len(tail) else tail
    removed = size - len(kept)
    head = (f"[sandbox-ai: {removed} bytes of older output removed at "
            f"{time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime())} UTC]\n").encode()
    return head + kept, removed


SUPERVISOR_LOG_CHECK = 60  # seconds between two looks of the running supervisor at its own log


def trim_held_log(path, keep=SUPERVISOR_LOG_KEEP, limit=SUPERVISOR_LOG_LIMIT):
    """trim_log for a log its writer holds open for appending (a running supervisor's stdout): over LIMIT bytes it is
    emptied in place and its newest lines, about KEEP bytes, written back after the line that says what was removed;
    what the writer wrote between the read and the emptying is lost (a diagnostic log). The bytes removed."""
    if limit is None:
        return 0
    try:
        fd = os.open(path, os.O_RDWR | os.O_APPEND | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        return 0
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size <= limit:
            return 0
        text, removed = trimmed_text(os.pread(fd, keep, info.st_size - keep), info.st_size)
        os.ftruncate(fd, 0)
        os.write(fd, text)  # (appending: whatever the writer added meanwhile comes before it)
        return removed
    except OSError:
        return 0
    finally:
        os.close(fd)


def watch_supervisor_log(path, stop, every=None):
    """The log PATH of the running supervisor (the launcher's own stdout and stderr, which sessions.launch opened for
    appending: SANDBOX_AI_SUPERVISOR_LOG) kept within the limits of supervisor_log_limits every EVERY seconds
    (SUPERVISOR_LOG_CHECK) until STOP is set: it was trimmed at a start and resume only, and a start that runs for
    months with a chatty agent or relay grew it without end (review r3 of 0.2.54)."""
    while not stop.wait(SUPERVISOR_LOG_CHECK if every is None else every):
        limit, keep = supervisor_log_limits()
        with contextlib.suppress(Exception):
            trim_held_log(path, keep, limit)


def trim_log(path, keep=SUPERVISOR_LOG_KEEP, limit=SUPERVISOR_LOG_LIMIT):
    """The log PATH (nobody writes it now) over LIMIT bytes keeps its newest lines, about KEEP bytes, after a first line
    that says how much older output was removed; replaced in one step. The bytes removed (0: left as it was; LIMIT None:
    never trimmed)."""
    if limit is None:
        return 0
    path = Path(path)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        return 0
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size <= limit:
            return 0
        tail = os.pread(fd, keep, info.st_size - keep)
    finally:
        os.close(fd)
    text, removed = trimmed_text(tail, info.st_size)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(text)
        os.chmod(temporary, stat.S_IMODE(info.st_mode))
        os.replace(temporary, path)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        return 0
    return removed


def tmux_gone(said):
    """SAID (the end of what an attach received) ends with tmux's word that the session it attaches to is gone."""
    text = TERMINAL_SEQUENCE.sub(b"", bytes(said or b"")[-ENDED_LIMIT:])
    return TMUX_GONE.search(text) is not None


def tmux_ended(name):
    """The end of the session NAME's tmux session in its current run, as its guard recorded it (runtime.TMUX_ENDED:
    tmux/ended; that folder is made anew for each run), else None: {"status": the agent's exit status or None,
    "seconds": how long it ran or None, "seen": "attach" when an attach found it gone (mark_ended), else None}.
    Written inside the sandbox: read without following a link, at most ENDED_LIMIT bytes, numbers only."""
    return ended_record(session_dir(name) / "tmux" / "ended")


def ended_record(path):
    """tmux_ended of the file PATH (a session's tmux/ended), else None."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except (OSError, ValueError):
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        raw = os.read(fd, ENDED_LIMIT)
    except OSError:
        return None
    finally:
        os.close(fd)
    try:
        found = json.loads(raw)
    except (ValueError, RecursionError):
        found = None
    found = found if isinstance(found, dict) else {}

    def number(value):
        return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 1 << 31 else None
    return {"status": number(found.get("status")), "seconds": number(found.get("seconds")),
            "seen": "attach" if found.get("seen") == "attach" else None}


def mark_ended(name):
    """Record (tmux/ended) that an attach found the session NAME's tmux session gone while its sandbox still runs: the
    lists show it so (terminal_state "ended") instead of running with a terminal. Never over a file that is there,
    never through a link."""
    try:
        fd = os.open(session_dir(name) / "tmux" / "ended", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except OSError:
        return
    with os.fdopen(fd, "w") as out:
        json.dump({"status": None, "seconds": None, "seen": "attach"}, out)


def ended_why(ended):
    """Why the tmux session ENDED (tmux_ended) is gone, in words."""
    if ended.get("seen") == "attach":
        return "tmux answered that it has no session"
    if ended.get("status") is None:
        return "its tmux session ended without the agent's exit status"
    after = f" after {ended['seconds']} s" if ended.get("seconds") is not None else ""
    return (f"its agent exited with status {ended['status']}{after}, and the shell window closed (the sandbox's word: the "
            "agent can write that status itself)")


def no_agent(name, data, ended):
    """What to say of the session NAME whose tmux session ENDED (tmux_ended) while its sandbox still runs."""
    shown = launcher().printable(display(name, data))
    tail = log_tail(session_dir(name))
    return (f"{shown} has no agent any more: its tmux session has ended ({ended_why(ended)}), but its sandbox has "
            f"not ended. End it: sandbox-ai stop {shown}, then continue it: sandbox-ai resume {shown}"
            + (f". The end of its log:\n{tail}" if tail else ""))


def after_attach(name, said=b""):
    """The terminal came back from the session NAME (SAID: the end of what it received): either it detached (the
    sandbox runs on; a hint how to come back, 0), or the agent ended (wait for the supervisor's cleanup; said, with
    why and the end of its log; its exit status), or tmux said that its session is gone while the sandbox runs on
    (said so, with the end of its log; 1)."""
    data = load(name)
    shown = launcher().printable(display(name, data))
    if not alive(name, data) and lost(name, data):
        print(f"agent-sandbox: detached from {shown}; it runs on without its supervisor: "
              f"{liveness().orphan_text(shown, orphan_end(name, data))}", file=sys.stderr)
        return 0
    if tmux_ended(name) is None and tmux_gone(said) and alive(name, data) and terminal_listening(name, data):
        mark_ended(name)  # its relay answered, its tmux session is gone (a guard of an earlier version)
    deadline = time.monotonic() + DETACH_GRACE
    while alive(name, data) and terminal_listening(name, data) and tmux_ended(name) is None:
        if time.monotonic() >= deadline:
            print(f"agent-sandbox: detached from {shown}; it keeps running. Back: sandbox-ai attach {shown}, "
                  f"end it: sandbox-ai stop {shown}", file=sys.stderr)
            return 0
        time.sleep(0.5)
    ended = tmux_ended(name)
    deadline = time.monotonic() + (0 if ended and ended["seen"] == "attach" else ENDING_WAIT)
    while alive(name, data) and time.monotonic() < deadline:
        time.sleep(0.2)
    if alive(name, data):
        if ended is not None:
            print(f"agent-sandbox: {no_agent(name, data, ended)}", file=sys.stderr)
            return 1
        print(f"agent-sandbox: {shown} is still cleaning up; see: sandbox-ai list", file=sys.stderr)
        return 0
    result = exit_status(name, data)
    status = result if result is not None else (ended or {}).get("status")
    tail = log_tail(session_dir(name)) if ended is None or status or (ended.get("seconds") or 0) < 10 else ""
    by = stop_reason(name, data)
    by = f"stopped by {by}" if by else None
    print(f"agent-sandbox: {shown} has ended" + (f": {ended_why(ended)}" + (f" ({by})" if by else "") if ended else
                                                 f" (exit status {result}" + (f": {by})" if by else ")")
                                                 if result is not None else f" ({by})" if by else "")
          + (f". The end of its log:\n{tail}" if tail else "")
          + (f"\nContinue it: sandbox-ai resume {shown}" if keeps_home(data) else ""), file=sys.stderr)
    prune(name)
    return result or 0


def without_retired_telemetry(options):
    """OPTIONS without a --telemetry on (-tm on, --telemetry=on), the level gone since 0.1.95."""
    out, index = [], 0
    options = list(options)
    while index < len(options):
        token = options[index]
        if token in ("--telemetry", "-tm") and index + 1 < len(options) and options[index + 1] == "on":
            index += 2
            continue
        if token in ("--telemetry=on", "-tm=on"):
            index += 1
            continue
        out.append(token)
        index += 1
    return out


def run_options(data):
    """The options a session's next run is launched with: its saved options, with the main workspace of its first
    start kept. A session records the folder that was /work because the directory it started in held a project file
    ("cwd_project"); its runs pass that first and --workspaces-as-given, so that a project file that appears later in
    the saved working directory (one the agent may have written) never takes the session over. A record from before
    (no "cwd_project") runs as it always did. A --telemetry on saved before 0.1.95 is left out: it is ignored
    anyway, and its note was said already by the start that reads the saved options (not once more by the
    supervisor, at every resume)."""
    options = without_retired_telemetry(data["options"])
    if "cwd_project" not in data or "--workspaces-as-given" in options:
        return options
    first = data.get("cwd_project")
    return [*(["--workspace", first] if isinstance(first, str) and first else []), *options, "--workspaces-as-given"]


def parsed(data):
    """Backend and Podman service of the session's running sandbox, as the launcher used them,
    including values from the project configuration."""
    return SimpleNamespace(backend=data["backend"], podman_url=data.get("podman_url"))


@contextlib.contextmanager
def in_directory(path):
    previous = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


def effective(data, last_config=None):
    """(launcher arguments, project document) of a session as the launcher will see them at its next
    start: saved options plus the trusted project configuration, resolved from the session's directory.
    LAST_CONFIG: the session's key when it starts with the project file as its last start read it (resume
    --last-config)."""
    l = launcher()
    argv = [data["agent"], *run_options(data), *(["--start-id", last_config, "--last-config"] if last_config else [])]
    try:
        with in_directory(data["cwd"]):
            a = l.parse_args(argv)
            _, document = l.load_project_config(a)
            if document:
                a = l.parse_args(l.merge_config(argv, a, document))
    except (OSError, ValueError, SystemExit) as exc:
        LOG.info("session", f"{data.get('name')}: its saved options are not read here (its start says why)",
                 exc if not isinstance(exc, SystemExit) else None)
        return None, None  # the launcher reports the problem when it starts
    return a, document


def services_wait(a):
    """How much longer a start with services (--service) may take to be ready: the agent starts once each of them
    accepts connections (their ready-timeout, 60 s each by default), plus their own start."""
    total = 0
    for value in getattr(a, "service", None) or []:
        timeout = re.search(r"(?:^|[:,])ready-timeout=([0-9]{1,3})(?:,|$)", str(value))
        total += (int(timeout.group(1)) if timeout else 60) + 30
    if getattr(a, "browser", None):  # --browser: started like a service (agent, both: ready once DevTools answer)
        total += 90 + 30
    return min(total, 3600)


_progress = None


def progress_module():
    """progress.py: the lines a start says while it prepares."""
    global _progress
    if _progress is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_progress_for_sessions", HERE / "progress.py")
        with LOADING:
            if _progress is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _progress = loaded
    return _progress


RELAYED = 300  # characters of a supervisor's line said as its start goes on (wait_ready), at most
QUIET_SECONDS = 15  # a start that says nothing for so long says that it still starts, and since when
# Past the time it was given, a start that says nothing new for so long is given up (progress.StartWatch); Tor's
# bootstrap says its percentage, and every 30 s one that stays, and tries again after 90 s without a new one.
START_IDLE = 120


def start_watch(directory, clock, cap=None):
    """progress.StartWatch of the start of the session in DIRECTORY (its supervisor.log): it goes on while its
    supervisor says new lines - steps, Tor's bootstrap percentage - and is given up after START_IDLE seconds without
    one, or CAP seconds in all (default progress.START_CAP)."""
    progress = progress_module()
    return progress.StartWatch(directory / "supervisor.log", clock, idle=START_IDLE, cap=cap or progress.START_CAP)


def start_cap(a, timeout):
    """The longest the start A may take: progress.START_CAP (20 minutes), more when its Tor may take longer by its
    profile's settings (each attempt of the bootstrap at its longest: vpn.ready_timeout), twice that with MCP servers
    behind it (each comes up behind a Tor of its own before the agent's). TIMEOUT: the time it is given at first."""
    extra = 0
    if getattr(a, "vpn", None):
        try:
            vpn = launcher().load_vpn_module()
            extra = vpn.ready_timeout(vpn.load_profile(a.vpn)) * (2 if getattr(a, "mcp", None) else 1)
        except Exception as exc:  # noqa: BLE001 - its start says what is wrong with the profile; the cap stays
            LOG.debug("session", f"the VPN {a.vpn}'s bootstrap settings were not read for the start's wait", exc)
    return max(progress_module().START_CAP, timeout + extra)


def ended_how(status):
    """A supervisor's exit status in words: "status 1", or "ended by SIGKILL" (Python's -9)."""
    if isinstance(status, int) and status < 0:
        try:
            return f"ended by {signal.Signals(-status).name}"
        except ValueError:
            return f"ended by signal {-status}"
    return f"status {status}"


START_ERROR = "start-error.txt"  # in a session's folder: the message that ended its last start, whole


def start_error(directory):
    """The message that ended the last start of the session in DIRECTORY (START_ERROR, written by its supervisor
    before it said it), printable, without a traceback; None when there is none."""
    try:
        text = (Path(directory) / START_ERROR).read_text(errors="replace")[:20000]
    except OSError:
        return None
    l = launcher()
    text = "\n".join(l.without_traceback(l.printable(text).strip().splitlines())).strip()
    return text or None


def failed_start(directory, status, follow=None, said=False):
    """What a start that failed says: its supervisor's status and its lines of this start (from FOLLOW, the size of
    supervisor.log before it; without FOLLOW the end of the whole log). SAID: its "agent-sandbox:" lines were said
    as it went on (wait_ready), so only the others follow (Podman's own words) and those that were cut short."""
    try:
        with open(directory / "supervisor.log", "rb") as log:
            log.seek(follow or 0)
            text = log.read().decode(errors="replace")
    except OSError:
        text = ""
    cause = start_error(directory) if status != 0 else None
    lines = launcher().without_traceback(text.splitlines())  # (the whole traceback is in launcher.log)
    if lines != text.splitlines():
        LOG.info("session", f"{Path(directory).name}: its start's output held a traceback: {LOG.tail(text[-3000:])}")
    if cause:
        # The cause first, whole; what else its start said that was not said yet follows apart, each line whole
        # (a warning of the secret store, a note of the Git logins) - never in pieces between the cause's lines.
        known = {line.strip() for line in cause.splitlines()} | {f"agent-sandbox: {line.strip()}"
                                                                  for line in cause.splitlines()}
        lines = [line for line in lines if line.strip() and line.strip() not in known]
    if said:
        lines = [line for line in lines
                 if not line.startswith("agent-sandbox: ") or len(line) - len("agent-sandbox: ") > RELAYED]
    text = launcher().printable("\n".join(lines)[-3000:]).strip()
    head = f"Session failed to start ({ended_how(status)})"
    if cause:
        # Podman's own words (and its programs') belong to the cause, right after it; the launcher's other notes
        # ("agent-sandbox: ...", "sandbox-ai: ...") follow apart.
        notes = [line for line in text.splitlines() if line.startswith(("agent-sandbox: ", "sandbox-ai: "))]
        words = [line for line in text.splitlines() if line not in notes]
        cause = cause.replace("its reason is above", "its words below")
        return f"{head}: {cause}" + ("\nPodman said:\n" + "\n".join(words) if words else "") + (
            "\nIts start also said:\n" + "\n".join(notes) if notes else "")
    if status == 0:
        # Not a failure of the start: the sandbox ran and ended well before its terminal was there - its agent ended
        # at once (and its shell window with it). The guard's record says the agent's own status, where it has one.
        ended = ended_record(directory / "tmux" / "ended") or {}
        what = (f"the agent exited with status {ended['status']} after {ended['seconds']} s"
                if ended.get("status") is not None and ended.get("seconds") is not None else "the agent ended at once")
        head = (f"Session ended at once, before its terminal was ready: {what}, and its sandbox with it (status 0); "
                f"its log: {directory / 'supervisor.log'}")
        return f"{head}\nIts last output:\n{text}" if text else f"{head}; what it said is above"
    if text:
        return f"{head}:\n{text}"
    return f"{head}; what it said is above (its whole log: {directory / 'supervisor.log'})"


def wait_ready(directory, process, timeout=READY_TIMEOUT, ready=None, follow=None, out=None, clock=time.monotonic,
               bar=None, steps=None, cap=None, sleep=None, data=None):
    """Until the terminal relay is there (it starts after the tmux session exists): its socket on the host, or
    READY() (macOS: a probe through podman exec). FOLLOW (the size supervisor.log had before the supervisor
    started): meanwhile, what the supervisor says of its start (its "agent-sandbox:" lines: an image pulled, the
    VPN, MCP servers starting, ...) is said here too (OUT, default standard error; never a secret: progress.scrub),
    after QUIET_SECONDS of silence that it still starts, and at the end "ready in N s". BAR (default: standard error
    is a terminal, progress.bar_wanted): a progress bar of the start's STEPS instead (progress.Bar: MCP servers, VPN,
    kits, the sandbox, its terminal), drawn again in place; plain lines in a log or a script. Past TIMEOUT it waits
    as long as the supervisor says new lines (start_watch: a start through Tor takes minutes), CAP seconds at most.
    SLEEP (default time.sleep): the pause between looks - with CLOCK, a test's own time (never time.sleep patched for
    the whole process: other threads' sleeps moved such a clock too). DATA: the session's record (relay_socket: where
    its relay's socket lies)."""
    socket_path = relay_socket(directory, data)
    sleep = sleep or time.sleep
    # A look at the socket file is a stat: every READY_POLL seconds (it was 0.2 s, ready noticed 0.1 s late on
    # average); READY() of its own (macOS: a podman exec each) as before.
    pause = READY_POLL if ready is None else READY_PROBE_POLL
    ready = ready or socket_path.exists
    begun = clock()
    deadline = begun + timeout
    told = progress_module().Progress(out=out, clock=clock) if follow is not None else None
    if bar is None:
        bar = follow is not None and out is None and progress_module().bar_wanted()
    if bar is True:
        bar = progress_module().Bar(steps, clock=clock)
    elif not bar:
        bar = None
    position, pending, quiet_since = follow or 0, b"", begun
    last_step, logged_after = [None], [QUIET_SECONDS]  # for launcher.log's "still starting": 15, 30, 60 s ...
    waiting_for = [None]  # the last step its supervisor said ("looking up 23 allowed host names…")

    def relay():
        nonlocal position, pending, quiet_since
        try:
            with open(directory / "supervisor.log", "rb") as log:
                log.seek(position)
                chunk = log.read(1 << 16)
        except OSError:
            return
        position += len(chunk)
        pending += chunk
        *lines, pending = pending.split(b"\n")
        for raw in lines:
            text = raw.decode(errors="replace").rstrip("\r")
            if text.startswith("agent-sandbox: ") and (directory / START_ERROR).exists():
                continue  # the start failed: its message is said whole, as one block (failed_start)
            if text.startswith("agent-sandbox: "):
                said = progress_module().shown(text[len("agent-sandbox: "):], RELAYED)
                last_step[0] = said
                if said.endswith("…"):  # a step (progress.Progress.step): what the start waits for now
                    waiting_for[0] = said
                with LOG.relayed():  # (the supervisor logged it itself)
                    if bar is not None:
                        bar.line(said)
                    else:
                        told.say(said)
                quiet_since = clock()
    if bar is not None:
        bar.draw()
    watch = start_watch(directory, clock, cap or max(progress_module().START_CAP, timeout))
    while not ready():
        watch.look()
        if told is not None:
            relay()
            if bar is not None:
                bar.tick()
            elif clock() - quiet_since >= QUIET_SECONDS:
                with LOG.relayed():  # (launcher.log gets it below, with what the start waits for)
                    # What it waits for: the step its supervisor said last ("looking up 23 allowed host names").
                    waits = (waiting_for[0] or "").rstrip("…").strip()
                    told.say(f"still starting ({progress_module().seconds(clock() - begun)})"
                             + (f": {waits}…" if waits else "…"))
                quiet_since = clock()
        if clock() - begun >= logged_after[0]:
            logged_after[0] *= 2
            LOG.info("session", f"{directory.name}: still starting after {int(clock() - begun)} s: waiting for its "
                                f"terminal ({socket_path.name}); its supervisor (PID {getattr(process, 'pid', None)}) "
                                f"said last: {last_step[0] or 'nothing yet'}")
        if process.poll() is not None:
            if bar is not None:
                bar.failed()
            elif told is not None:
                relay()  # (its last lines too)
            raise RuntimeError(failed_start(directory, process.returncode, follow,
                                            said=told is not None and bar is None))
        over = watch.over(clock() > deadline)
        if over:
            if bar is not None:
                bar.failed()
            LOG.warning("session", f"{directory.name}: the wait for its start ends ({over}): {watch.why(over)}")
            raise RuntimeError(f"Session did not become ready: {watch.why(over)}; see {directory / 'supervisor.log'}")
        sleep(pause)
    if told is not None:
        relay()
        if bar is not None:
            bar.ready()
        else:
            told.ready()


def start_steps(a):
    """The steps (progress.PHASES' keys) the start A goes through before its terminal: its MCP servers, its VPN,
    the kits (unless --no-default-kit and no --kit), the sandbox and its terminal."""
    if a is None:
        return None
    return [*(["mcp"] if getattr(a, "mcp", None) else []), *(["vpn"] if getattr(a, "vpn", None) else []),
            *(["kits"] if getattr(a, "kit", None) or not getattr(a, "no_default_kit", False) else []),
            "pod", "terminal"]


def clear_stale_pod(name, data):
    """Remove the pod a stopped session left behind when its supervisor died without cleanup
    (crash, kill -9, host reboot); otherwise the restart fails because the pod name is taken.

    Only a pod labelled with this session's directory is removed: a session of the same
    name under another XDG_STATE_HOME may still be running in it."""
    a = parsed(data)
    if a.backend != "podman":
        return
    if launcher().remove_stale_pod(a, data["pod"], (session_dir(name) / "tmux").resolve()):
        print(f"agent-sandbox: removed pod {data['pod']} left behind by an earlier run of session {name}",
              file=sys.stderr)


def logout_note(backend="podman"):
    """Why a start made over SSH would end with its login (endcause.logout_ends_sandboxes: linger is off), else None."""
    with contextlib.suppress(Exception):  # noqa: BLE001 - a note, never a reason for a start to fail
        return starts().module("endcause").logout_ends_sandboxes(backend=backend)
    return None


def launch(name, data, agent_args, a=None, event="rebirth", extra=(), last_config=False, kept=()):
    """Start the session's supervisor. A: the merged launcher arguments if the caller has them. EVENT: what the
    history notes (start, rebirth). EXTRA: launcher options of this run alone (released again at a resume: never
    saved into the session's options). LAST_CONFIG (resume --last-config): this run starts with the project file as
    its last start read it (agent_sandbox.last_project_config), never saved. KEPT: --take-kept or --no-take-kept
    (what you kept 'always' in the project file, taken in for this run or not), never saved."""
    directory = session_dir(name)
    if without_retired_telemetry(data.get("options") or []) != list(data.get("options") or []):
        launcher().note_telemetry_retired()  # (saved before 0.1.95: said here once; its supervisor never gets it)
    a = a or effective(data)[0]
    if a is not None:
        # pause/stop must reach the sandbox the launcher creates, wherever its settings came from.
        data.update(backend=a.backend, podman_url=a.podman_url)
    if data.get("pod") and not foreground(data):
        clear_stale_pod(name, data)  # the last run's pod, if its supervisor died without removing it
    # Every run of a session is a run of its own: a new run id (and pod), linked to the name by its history.
    # A task that is brought back comes back as a session.
    run = f"{data['agent']}-{secrets.token_hex(4)}"
    # shell_relay: its sandbox has the relay of `sandbox-ai shell` (0.1.97); on a Mac, whose sockets lie in podman
    # machine's VM, that is how a start of an older sandbox-ai is told apart (shell).
    # SEALED_RELAYS: the relays' sockets lie in tmux/relay, which the sandbox cannot write (relay_socket).
    data.update(pod=f"agent-{run}", run=run, mode="tmux", shell_relay=SEALED_RELAYS)
    # The desktop app's terminal tab this run was started in (SANDBOX_AI_APP_TAB, which the app sets in each tab it
    # opens): after a restart the app attaches a tab for it again (list --json "app_tab"). Started elsewhere: none.
    tab = os.environ.get("SANDBOX_AI_APP_TAB", "")
    if re.fullmatch(r"[A-Za-z0-9-]{8,64}", tab):
        data["app_tab"] = tab
    else:
        data.pop("app_tab", None)
    # Without agent arguments the project configuration's agent_args apply.
    # Without a kept HOME the launcher makes a fresh one and discards it at the end.
    cmd = [sys.executable, "-I", str(launcher().launcher_script()), data["agent"], *run_options(data), *extra, *kept,
           # a restart goes on with the conversation: --prompt (the first prompt of the start) is not given again
           *(["--no-first-prompt"] if event != "start" else []),
           *(["--last-config"] if last_config else []),
           *state_dir_args(name, data),
           "--tmux-socket-dir", str(directory / "tmux"),
           "--pod-name", data["pod"], "--start-id", name, *(["--", *agent_args] if agent_args else [])]
    (directory / "paused").unlink(missing_ok=True)
    (directory / "exit.json").unlink(missing_ok=True)
    (directory / START_ERROR).unlink(missing_ok=True)  # what ended its last start (failed_start)
    # The sandbox can write tmux/ and HOME: start from a fresh socket directory (a stale socket would
    # look ready at once; a directory in its place would block the start) and a private HOME again.
    shutil.rmtree(directory / "tmux", ignore_errors=True)
    (directory / "tmux").mkdir(mode=0o700, exist_ok=True)
    if keeps_home(data) and own_home(data) is None:
        unpack_home(name, data)  # never an empty HOME in place of a packed one
        (directory / "home").mkdir(mode=0o700, exist_ok=True)
        (directory / "home").chmod(0o700)
        continuable(name, data)
    limit, keep = supervisor_log_limits()
    trim_log(directory / "supervisor.log", keep, limit)  # (appended at every start and resume)
    with open(directory / "supervisor.log", "ab") as log:
        follow = log.tell()  # what the supervisor says from here on is said in this terminal too (wait_ready)
        # Own session: closing the terminal no longer ends the sandbox.
        # The message that ends a failed start is written whole to START_ERROR too (agent_sandbox.note_start_error):
        # said as one block, its cause first (failed_start).
        process = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                   start_new_session=True, cwd=data["cwd"],
                                   env={**os.environ, "SANDBOX_AI_START_ERROR": str(directory / START_ERROR),
                                        "SANDBOX_AI_SUPERVISOR_LOG": str(directory / "supervisor.log")})
    LOG.info("session", f"{display(name, data)}: {event}: its supervisor runs as PID {process.pid} (run {run}, pod "
                        f"{data['pod']}); its output: {directory / 'supervisor.log'}")
    LOG.debug("session", f"the supervisor's command: {LOG.command_line(cmd)}")
    data.update(pid=process.pid, pid_start=launcher().process_start(process.pid, PROC), started=now(),
                pid_ns=liveness().pid_namespace())  # only a process in this PID namespace judges it by its PID
    save(name, data)
    shown = display(name, data)
    starts().record(shown, event, name, run, agent=data["agent"], workspace=data.get("workspace"),
                    released_again=list(extra) or None)  # (released again for this run at a resume: keep.py)
    begun = time.monotonic()
    try:
        given = READY_TIMEOUT + services_wait(a)
        wait_ready(directory, process, timeout=given,
                   ready=(lambda: machine_relay_listening(data)) if launcher().machine_record(data) else None,
                   follow=follow, steps=start_steps(a), cap=start_cap(a, given), data=data)
    except RuntimeError as exc:
        LOG.warning("session", f"{shown}: its start failed after {time.monotonic() - begun:.0f} s (supervisor "
                               f"{'ended with exit status ' + str(process.returncode) if process.poll() is not None else 'still runs'})"
                               f"; the end of its supervisor.log: {LOG.tail(log_tail(directory))}")
        LOG.debug("session", f"{shown}: why the wait ended", exc)
        if process.poll() is not None:
            starts().record(shown, "exit", name, run, status=process.returncode)
            raise
        # Given up while its supervisor (and its sandbox) run on: said, with how to end it - not only "did not become
        # ready" while `list` shows it running.
        shown_text = launcher().printable(shown)
        raise RuntimeError(f"{exc}; {shown_text} still runs (sandbox-ai list): end it with sandbox-ai stop "
                           f"{shown_text}") from exc
    LOG.info("session", f"{shown}: its terminal is ready after {time.monotonic() - begun:.1f} s")
    note = logout_note(data.get("backend") or "podman")
    if note:
        print(f"agent-sandbox: warning: {note}", file=sys.stderr)
    watch_supervisor(name, process, run)  # reaped when it ends (never a zombie); its end is acted on
    if not data.get("ready"):
        data["ready"] = True
        save(name, data)
    print(f"agent-sandbox: {launcher().printable(shown)} is running. Detach: Ctrl-b d (or close the terminal). "
          f"Re-attach: sandbox-ai attach {launcher().printable(shown)}", file=sys.stderr)
    return 0


SUPERVISOR_GONE_BY = "supervisor-gone"  # agent_sandbox.OUTLIVED_BY: on whose behalf a gone supervisor's run is cut
REAP_STOP_WAIT = 30  # seconds the pod of a run that cannot be cut has to end at its stop
CHILD = subprocess.Popen  # (the class itself: a test may stand in for subprocess.Popen with a function)


def watch_supervisor(name, process, run):
    """The terminal that started the session NAME's supervisor PROCESS (of its run RUN) waits for its end in the
    background (reap_supervisor, a daemon thread: the attach goes on). Before, nothing waited for it: a supervisor
    that ended stayed a zombie of the terminal for days, and nobody heard of its end. Only a child process of this
    one (a subprocess.Popen) is waited for."""
    if not isinstance(process, CHILD):
        return
    threading.Thread(target=reap_supervisor, args=(name, process, run), daemon=True,
                     name=f"reap {name}").start()


def ended_by(status):
    """A process's exit STATUS (subprocess: negative for a signal) in words."""
    if isinstance(status, int) and status < 0:
        with contextlib.suppress(ValueError):
            return f"killed by {signal.Signals(-status).name}"
        return f"killed by signal {-status}"
    return f"exit status {status}"


def raw_terminal_text(text):
    """TEXT for a terminal that may be in raw mode now (an attach): each line ends with CR LF."""
    return "\r\n" + text.replace("\r\n", "\n").replace("\n", "\r\n") + "\r\n"


def reap_supervisor(name, process, run, out=None, notify=None):
    """Wait for the end of the session NAME's supervisor PROCESS (its run RUN) - reaping it - and when it ended while
    its sandbox runs on (its end not recorded, Podman lists its pod running or does not answer), fail closed: its
    network is cut through its control socket (the kill switch "all" on behalf of SUPERVISOR_GONE_BY); without one
    (its run directory gone) its pod is stopped. Recorded in the session's directory (liveness.SUPERVISOR_END: list
    and doctor say it), said in launcher.log, on this terminal (OUT, raw: CR LF) and on the desktop (NOTIFY, an
    alarm). What it found and did ({"why", "cut", "stopped", ...}), or None when the sandbox ended with it."""
    status = process.wait()
    if not isinstance(status, int):
        return None
    try:
        data = load(name)
    except (OSError, ValueError):
        return None
    if data.get("run") != run or ended_run(name, data):
        return None  # a later run of the session, or this one ended as it should (its end is recorded)
    if lost(name, data) is False:
        return None  # nothing of it runs
    live, net = liveness(), starts().module("net")
    shown = launcher().printable(display(name, data))
    how = ended_by(status)
    directory = next((base / run for base in net.run_dirs() if (base / run / "run.json").is_file()), None)
    end = live.supervisor_end(directory, run=run) if directory is not None else None  # its own word, if it said one
    cut, error, stopped, said = None, None, False, ""
    if directory is not None:
        try:
            record = {**json.loads((directory / "run.json").read_text()), "directory": str(directory)}
            cut = net.cut_label((net.cut_one(record, "all", SUPERVISOR_GONE_BY) or {}).get("cut")) or None
        except Exception as exc:  # noqa: BLE001 - whatever stops the cut: the pod is stopped instead
            error = launcher().printable(str(exc))[:300] or type(exc).__name__
    else:
        error = "its run directory is gone, and its control socket with it"
    pod = data.get("pod") if isinstance(data.get("pod"), str) else None
    if cut is None and pod:
        url = data.get("podman_url") if isinstance(data.get("podman_url"), str) else None
        stopped, said = live.stop_pod(pod, url, REAP_STOP_WAIT)
        if stopped:
            starts().write_exit(name, run, None)
            starts().record(display(name, data), "exit", name, run, status=None)
    why = f"its supervisor (PID {process.pid}) ended ({how}) while its sandbox ran on" + \
        (f": {end['why']}" if end else "")
    live.record_supervisor_end(session_dir(name), why, "terminal", run=run, status=status, pod=pod, cut=cut,
                               cut_error=None if cut else error)
    state = (f"its network is cut (kill switch {cut}): nothing leaves it" if cut else
             f"its network could not be cut ({error}), so its pod was stopped" if stopped else
             f"its network could not be cut ({error}) and its pod could not be stopped "
             f"({launcher().printable(said) or 'Podman did not answer'}): end it now: podman pod rm --force {pod}")
    advice = (f"Continue it: sandbox-ai resume {shown}" if stopped else
              f"Save your work in it, then: sandbox-ai stop {shown}, then: sandbox-ai resume {shown}")
    text = f"{shown}: its supervisor ended ({how}) while its sandbox runs on" + \
        (f" ({launcher().printable(end['why'])})" if end else "") + f"; {state}. {advice}"
    LOG.error("session", text)
    with contextlib.suppress(Exception):
        (out or (lambda line: (sys.stderr.write(line), sys.stderr.flush())))(
            raw_terminal_text(f"agent-sandbox: error: {text}"))
    with contextlib.suppress(Exception):
        (notify or (lambda title, body: lost_supervisor_alarm(shown, title, body)))(
            f"sandbox-ai: {shown} lost its supervisor", text)
    return {"why": why, "cut": cut, "cut_error": error, "stopped": stopped, "status": status}


def lost_supervisor_alarm(name, title, body):
    """A session that lost its supervisor: the desktop's alarm, and the phone channels' (sandbox-ai notify)."""
    approvals = launcher().load_approvals_module()
    if hasattr(approvals, "phone"):
        approvals.phone("alarms", "the sandbox runs on without its supervisor", run=name)
    approvals.desktop_notification(title, body, alarm=True)


def start(a, argv):
    """Entry point for every interactive start (named a.start_name) and for `--session NAME`: a stopped session
    of that name restarts, else a new one begins (in a directory of its own: KEY)."""
    if a.session is None:
        key = new_key(a.start_name)
    else:
        try:
            key = resolve(a.session)
        except ValueError:
            key = new_key(a.session)
    created = not session_dir(key).exists()
    try:
        with session_lock(key, create=True):
            try:
                result = start_locked(a, argv, key)
            except BaseException:
                if created:
                    discard_unready(key)
                raise
    except Locked as exc:
        # Another command starts (or stops) it right now - the first Start's terminal, still waiting for an image or
        # a VPN: said with what is seen there, and on a terminal the same agent's session is attached once its
        # terminal is there (attach waits for it) instead of "try again in a moment" and an exit status of 1.
        return start_while_locked(a, key, exc)
    except BaseException:
        # A start that failed before anything was saved leaves no empty, unlisted directory behind.
        if created and not (session_dir(key) / "session.json").exists():
            shutil.rmtree(session_dir(key), ignore_errors=True)
        raise
    if created and not result and getattr(a, "preset_bridge", None):
        # The bridge its preset proposes: the new session is up, before this terminal attaches to it (asked here, made
        # on the human's yes; said as a command without a terminal). Never for a session that was there already.
        launcher().propose_preset_bridge(a, load(key).get("name") or key)
    # Attached after the lock is released: stop/pause from another terminal must work meanwhile.
    return result if result else attach_if_terminal(key)


def start_while_locked(a, key, locked):
    """A start of the session KEY while another command holds its lock (LOCKED: session_lock's refusal): a session
    of the same agent that runs in tmux is attached on a terminal (attach waits until its terminal is there);
    everything else is refused with what is seen there (busy_text) - or with LOCKED's own words while nothing can be
    read of it yet."""
    try:
        data = load(key)
        state = status(key, data)
    except (OSError, ValueError):
        raise locked from None
    shown = launcher().printable(display(key, data))
    if state == "running" and data.get("agent") == a.agent and not foreground(data) and \
            sys.stdin.isatty() and sys.stdout.isatty():
        print(f"agent-sandbox: session {shown} is being started by another command: attaching to it (it keeps the "
              "options it was started with)", file=sys.stderr)
        return attach(key)
    if state == "stopped":
        raise locked from None
    raise ValueError(f"{busy_text(key, data, state, a.agent)}. Another command is starting or stopping it right now; "
                     "try again in a moment") from None


def discard_unready(key):
    """A new session whose first start failed before it ever ran (its supervisor ended before the terminal was
    ready): removed again, so that the same start can simply be repeated - with other options too - instead of a
    stopped session of that name that `--session NAME` or `resume` would start again with the options that failed
    (its history stays). A session that ran once, or still runs, stays."""
    try:
        data = load(key)
    except (OSError, ValueError):
        return False
    if data.get("ready") or status(key, data) != "stopped":
        return False
    LOG.info("session", f"{display(key, data)}: not kept, its first start failed")
    remove_session_dir(key)
    print(f"agent-sandbox: {launcher().printable(display(key, data))} was not kept: its first start failed (repeat "
          "the start once the reason is fixed)", file=sys.stderr)
    return True


def check_start_folder(name, data):
    """The folder the kept start NAME was started in (its cwd: its relative paths and project file are read from
    there) is there: else a ValueError that says which and what to do - not "[Errno 2] No such file or directory"."""
    folder = data.get("cwd")
    if not isinstance(folder, str) or Path(folder).is_dir():
        return
    shown, path = launcher().printable(display(name, data)), launcher().printable(folder)
    raise ValueError(f"{shown} was started in {path}, which is not there any more (moved or deleted?): put it back "
                     f"(or make it again, empty: mkdir -p {shlex.quote(path)}), then: sandbox-ai resume {shown}; or "
                     f"remove the start: sandbox-ai delete {shown} --yes")


def check_servers(name, data, last_config=False):
    """The MCP servers the session's saved options name (--mcp) are defined here, as its next start will look for
    them (its project file included - as its last start read it with LAST_CONFIG): else a ValueError that names the
    missing ones and how to resume without them - before anything starts, instead of a supervisor that fails with
    "Unknown MCP server" in its log."""
    a, document = effective(data, name) if last_config else effective(data)
    if a is None or not a.mcp:
        return  # the launcher reports what cannot be read
    l = launcher()
    servers = l.load_mcp_module().definitions(document)
    missing = [server for server in dict.fromkeys(a.mcp) if server not in servers]
    if not missing:
        return
    a.project_document = document
    shown = l.printable(display(name, data))
    drops = " ".join(f"--drop-option mcp={l.printable(server)}" for server in missing)
    raise ValueError(f"{shown} cannot start: its saved options name MCP servers that are not defined on this machine. "
                     f"{l.unknown_mcp_message(a, missing, servers)}. Resume it without them: sandbox-ai resume "
                     f"{shown} {drops}")


def start_locked(a, argv, key=None):
    name = key or a.session
    directory = session_dir(name)
    if (directory / "session.json").exists() and a.session is None:
        # Taken between the check of the name and now (another start of the same name).
        raise ValueError(f"The name {launcher().printable(a.start_name)} was taken meanwhile; choose another")
    if (directory / "session.json").exists():
        data = load(name)
        state = status(name, data)
        LOG.info("session", f"{display(name, data)}: start asked while it is {state}")
        if state == "orphaned":
            stop_orphaned(name, data)  # asked to start it again: its pod first (said), then as any stopped one
            data, state = load(name), status(name, load(name))
        shown = launcher().printable(display(name, data))
        terminal = terminal_state(name, data) if state == "running" else (None, "")
        if state == "running" and terminal[0] == "ended" and data.get("agent") == a.agent and not foreground(data):
            # Listed as running without an agent: its tmux session has ended (the agent and its shell window) while
            # its supervisor still runs. There is nothing to attach to and it does not end by itself - a start of
            # that name used to "attach" to it and end in "has no agent any more". Stopped (its state is kept), then
            # started again as any stopped session.
            print(f"agent-sandbox: session {shown} runs without an agent ({ended_why(tmux_ended(name) or {})}; "
                  f"{seen_text(name, data, state, terminal)}): it is stopped and started again", file=sys.stderr)
            stop_locked(name, 30, f"a new start of {display(name, data)} (it ran without an agent)")
            data = load(name)
            state = status(name, data)
            terminal = terminal_state(name, data) if state == "running" else (None, "")
        if state == "running" and data.get("agent") == a.agent and not foreground(data) and \
                terminal[0] != "missing" and sys.stdin.isatty() and sys.stdout.isatty():
            # Started again while it runs (the app's Start with the name of a running session, a second terminal):
            # its terminal is opened instead of an error and an exit status of 1 - start() attaches once the lock
            # is released. A script (no terminal) still gets the error.
            print(f"agent-sandbox: session {shown} runs already: attaching to it (it keeps the options it was "
                  "started with)", file=sys.stderr)
            return 0
        if state != "stopped":
            raise ValueError(busy_text(name, data, state, a.agent, terminal))
        if data["agent"] != a.agent:
            raise ValueError(f"Session {shown} belongs to {data['agent']}, not {a.agent}")
        options, agent_args = split_argv(argv)
        if (options and options != data["options"]) or agent_args:
            # A restart reuses the saved options and continues the last conversation.
            ignored = (options if options != data["options"] else []) + (["--", *agent_args] if agent_args else [])
            given = launcher().printable(shlex.join(ignored))
            print(f"agent-sandbox: warning: session {shown} keeps the options it was created with "
                  f"({launcher().printable(shlex.join(data['options'])) or 'none'}); ignored now: {given or 'none'}. "
                  f"Use a new session name for other options, or change its own: sandbox-ai resume {shown} "
                  "OPTIONS (it continues its conversation with them).", file=sys.stderr)
        print(f"agent-sandbox: resuming stopped session {shown} with its saved options", file=sys.stderr)
        check_start_folder(name, data)
        check_servers(name, data)
        review_home(name, data)
        document = getattr(a, "project_document", None) or {}
        return launch(name, data, restart_args(data, document.get("agent_args", []), bool(a.binary)), a)
    options, agent_args = split_argv(argv)
    # A HOME folder of yours (--state-dir, the command line's or the project file's): it is the session's HOME, kept
    # in its options as an absolute path (its resumes use it, whatever the project file says by then), and the
    # session keeps none of its own beside it (a HOME of its own would be given last, and win).
    home = getattr(a, "state_dir", None)
    if home:
        home = str(Path(os.path.normpath(Path(home).expanduser().absolute())))
        options = [*drop_option(options, "--state-dir"), "--state-dir", home]
    keep = not home and (a.session is not None or bool(getattr(a, "keep_home", False)))
    for path in (directory, *([directory / "home"] if keep else []), directory / "tmux"):
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.chmod(0o700)
    data = {"agent": a.agent, "options": options, "agent_args": agent_args, "backend": a.backend,
            "podman_url": a.podman_url, "cwd": os.getcwd(), "created": now(),
            # A remote /work (sshfs://): its source, not the mount point of a run
            "workspace": (getattr(a, "remote_given", None) or {}).get(a.workspace, a.workspace),
            "cwd_project": getattr(a, "cwd_project", None),
            "ready": False, "name": a.session if a.session is not None else a.start_name,
            "project": launcher().project_label(a), "keep": keep or bool(home), "mode": "tmux",
            # Your own HOME folder (review 2026-12-02 r3-1): the session is kept all the same, its resumes use it
            **({"own_home": home} if home else {})}
    claim_name(name, data["name"], data)  # refused if a start of the same name saved its own meanwhile
    LOG.info("session", f"{data['name']}: a new session of {a.agent} in {directory}")
    return launch(name, data, agent_args, a, event="start")


def terminal_words(terminal):
    """TERMINAL (terminal_state's pair, (None, "") for a session that does not run) in words."""
    word, detail = terminal
    return {"ready": "its terminal is there",
            "starting": "it is still starting, its terminal is not there yet" + (f" (at: {detail})" if detail else ""),
            "missing": "it has no terminal to attach to (its start made none)",
            "ended": "its tmux session has ended, its agent with it"}.get(word, "")


def seen_text(name, data, state, terminal=None):
    """What sandbox-ai saw of the session NAME (DATA: its session.json) that is STATE, in one line: whose it is, how
    it runs (in tmux or in the foreground), its supervisor's PID and that it runs, and how far its terminal is
    (TERMINAL: terminal_state's pair; read here when None). What a refused start and `session status` say - never
    only "is running"."""
    if terminal is None:
        terminal = terminal_state(name, data) if state == "running" else (None, "")
    fore = foreground(data)
    who = "launcher" if fore else "supervisor"
    pid = data.get("pid") if isinstance(data.get("pid"), int) else None
    parts = [f"a session of {launcher().printable(str(data.get('agent')))}",
             "in the foreground of its own terminal or script (no tmux)" if fore else "in tmux"]
    if state in ("running", "paused"):
        parts.append(f"its {who} (PID {pid}) runs" + (", paused" if state == "paused" else ""))
    elif state == "orphaned":
        parts.append(f"its {who} is gone, its pod still runs")
    else:
        parts.append(f"its {who} does not run")
    if state == "running" and not fore and terminal_words(terminal):
        parts.append(terminal_words(terminal))
    return ", ".join(parts)


def busy_text(name, data, state, agent, terminal=None):
    """Why a start of AGENT under the name of the session NAME, which is STATE (not stopped), is refused: what
    sandbox-ai saw there (seen_text) and what helps - attach, continue, stop it, or another name. Before, every case
    said "is running; attach with: sandbox-ai attach NAME": also for a session of another agent, and for one in
    the foreground or without a terminal, where that attach is refused too."""
    if terminal is None:
        terminal = terminal_state(name, data) if state == "running" else (None, "")
    shown = launcher().printable(display(name, data))
    saw = f" (seen: {seen_text(name, data, state, terminal)})"
    other = "start under another name (--session NAME)"
    theirs = launcher().printable(str(data.get("agent")))
    if state == "paused":
        return (f"Session {shown} is paused; continue it with: sandbox-ai resume {shown}"
                + (f" - it is a session of {theirs}, not {agent}: for {agent}, {other}" if theirs != agent else "")
                + saw)
    if state == "orphaned":
        return (f"Session {shown} is orphaned: its supervisor is gone while its pod still runs; stop it: sandbox-ai "
                f"stop {shown}, then start it again" + saw)
    if foreground(data):
        return (f"Session {shown} is {state} in the foreground of another terminal or script (a task, no terminal, "
                f"or --no-tmux): there is no terminal to attach to; it ends with its task, or stop it: sandbox-ai "
                f"stop {shown}, or {other}" + saw)
    if theirs != agent:
        return (f"Session {shown} is {state} with {theirs}, not {agent}; attach with: sandbox-ai attach {shown}, stop "
                f"it first: sandbox-ai stop {shown}, or {other}" + saw)
    if terminal[0] == "missing":
        return (f"Session {shown} is {state} without a terminal to attach to; stop it: sandbox-ai stop {shown}, then "
                f"start it again" + saw + (f". The end of its log:\n{terminal[1]}" if terminal[1] else ""))
    return (f"Session {shown} is {state}; attach with: sandbox-ai attach {shown} (this start has no terminal to "
            "attach it to)" + saw)


def details(name, data=None, probe=True):
    """What a start of the session NAME would meet, for `session status NAME --json` and the app's check before a
    start: {"name", "id", "agent", "state", "foreground", "supervisor": {"pid", "alive"}, "terminal" (terminal_state:
    ready, starting, missing, ended; None when it does not run), "terminal_log" or "terminal_step", "relay" (PROBE:
    whether its terminal relay answers a connection; None when not asked or not running in tmux), "pod", "pod_live"
    (PROBE: Podman's word, None when it gave none), "run", "started", "created", "workspace", "home" (kept, own - a folder
    of yours - or discarded), "login" (its HOME holds its agent's login file: a start of it needs no other), "attachable",
    "attach_why" (starts.attach_why's word), "ended" (why its tmux session ended, in words), "seen" (seen_text)}."""
    data = load(name) if data is None else data
    state = status(name, data)
    fore = foreground(data)
    terminal = terminal_state(name, data) if state == "running" else (None, "")
    ended = tmux_ended(name) if state == "running" and not fore else None
    pod = data.get("pod") if isinstance(data.get("pod"), str) else None
    relay = pod_live = None
    if probe and state == "running" and not fore:
        relay = terminal_listening(name, data) if terminal[0] in ("ready", "ended") else False
    if probe and pod and data.get("backend") == "podman" and state in ("running", "paused", "orphaned"):
        url = data.get("podman_url") if isinstance(data.get("podman_url"), str) else None
        with contextlib.suppress(Exception):  # (Podman's own trouble is no answer: None)
            pod_live = liveness().pod_live(pod, url)
    login = False
    target = launcher().AUTH_TARGETS.get(data.get("agent"))
    if target and keeps_home(data):
        with contextlib.suppress(OSError):
            path = home_dir(name, data) / target
            login = path.is_file() and not path.is_symlink() and path.stat().st_size > 0
    entry = {"kind": "run" if fore else "session", "state": state,
             "attachable": state in ("running", "orphaned") and not fore and terminal[0] not in ("missing", "ended"),
             **({"terminal": terminal[0]} if state == "running" else {})}
    started = data.get("started")
    return {"name": display(name, data), "id": name, "agent": data.get("agent"), "state": state, "foreground": fore,
            "supervisor": {"pid": data.get("pid") if isinstance(data.get("pid"), int) else None,
                           "alive": state in ("running", "paused")},
            "terminal": terminal[0],
            **({"terminal_log": terminal[1]} if terminal[0] in ("missing", "ended") else {}),
            **({"terminal_step": terminal[1]} if terminal[0] == "starting" and terminal[1] else {}),
            "relay": relay, "pod": pod, "pod_live": pod_live,
            "run": data.get("run") if isinstance(data.get("run"), str) else None,
            "started": started if isinstance(started, str) else None, "created": data.get("created"),
            "workspace": data.get("workspace"), "home": "own" if own_home(data) else "kept" if keeps_home(data) else "discarded", "login": login,
            "attachable": entry["attachable"], "attach_why": starts().attach_why(entry),
            "ended": ended_why(ended) if ended else None, "seen": seen_text(name, data, state, terminal)}


def show_status(name, as_json=False, out=print):
    """`sandbox-ai session status NAME [--json]`: what is there under that name right now (details)."""
    found = details(name)
    if as_json:
        out(json.dumps(found, indent=2))
        return 0
    l = launcher()
    out(f"{l.printable(found['name'])}: {found['state']} - {l.printable(found['seen'])}")
    if found["relay"] is False and found["terminal"] == "ready":
        out("  its terminal relay does not answer a connection")
    if found["pod_live"] is False and found["state"] in ("running", "paused"):
        out(f"  Podman lists no running container of its pod {l.printable(str(found['pod']))}")
    if found["ended"]:
        out(f"  {found['ended']}")
    out("  attach: " + ("sandbox-ai attach " + l.printable(found["name"]) if found["attachable"] else
                        f"no ({found['attach_why']})"))
    for key in ("terminal_log", "terminal_step"):
        if found.get(key):
            out(f"  {'the end of its log' if key == 'terminal_log' else 'at'}:\n    "
                + found[key].replace("\n", "\n    "))
    return 0


def session_options(name, drop=(), dry_run=False, as_json=False, out=print):
    """`sandbox-ai session options NAME [--drop-option OPTION[=VALUE]]...`: the saved options of the session NAME
    (long forms, as resume reads them), and with DROP the options taken out of them - kept for its later starts, as
    `resume --drop-option` keeps them, but without starting it (DRY_RUN: only said). A running session runs on with
    what it has. What its project file sets is not among them. 0, or ValueError (nothing changed)."""
    key = resolve(name)
    with session_lock(key):
        data = load(key)
        state = status(key, data)
        shown = display(key, data)
        l = launcher()
        options = l.canonical_options(list(data["options"]))
        changes, written = [], False
        if drop:
            options, changes = changed_options({**data, "name": shown}, (), drop)
            if not dry_run:
                save(key, {**data, "options": options})
                written = True
        found = {"session": shown, "state": state, "options": options, "changes": changes, "saved": written}
    if as_json:
        out(json.dumps(found, indent=2))
        return 0
    out(f"{l.printable(shown)} ({state}): saved options: "
        + (l.printable(" ".join(options)) if options else "none"))
    for line in changes:
        out(f"  {l.printable(line)}" + ("" if dry_run else ", kept for its later starts"))
    if drop and dry_run:
        out("  nothing was saved (--dry-run)")
    elif written and state in ("running", "paused"):
        out(f"  {l.printable(shown)} is {state}: it runs on with what it has; its next start has the changed options")
    return 0


def attach(name):
    data = load(name)
    state = status(name, data)
    shown = launcher().printable(display(name, data))
    if foreground(data) and state != "stopped":
        raise ValueError(f"{shown} runs without tmux (a task, no terminal, or --no-tmux): there is no terminal to "
                         f"attach to; it ends with its task, or with: sandbox-ai stop {shown}")
    if state == "orphaned":
        print(f"agent-sandbox: {shown} runs without its supervisor: its terminal is reached, but approvals, net allow "
              f"and workspace add are not; {liveness().orphan_text(shown, orphan_end(name, data))}", file=sys.stderr)
    elif state != "running":
        ended = tmux_ended(name) if state == "stopped" else None  # why its last run ended, when its guard said so
        raise ValueError(f"Session {shown} is {state}" + (f" ({ended_why(ended)})" if ended else "")
                         + f"; run: sandbox-ai resume {shown}")
    ended = tmux_ended(name)
    if ended is not None and state == "running":  # its tmux session is gone: nothing to attach to
        raise ValueError(no_agent(name, data, ended))
    # Only terminal bytes cross: the tmux client runs inside the sandbox, so
    # nothing the agent's tmux server requests can execute on the host.
    activity_event(name, "attach")
    said = bytearray()  # the end of what came (tmux's last words: "no sessions" when its session is gone)
    try:
        if launcher().machine_record(data):
            attach_machine(data)
        else:
            socket_path = relay_socket(session_dir(name), data)
            wait_for_terminal(name, data, socket_path, shown)
            launcher().attach_client(str(socket_path), said=said)
    finally:
        activity_event(name, "detach")
    return after_attach(name, bytes(said))


def wait_for_terminal(name, data, socket_path, shown, timeout=READY_TIMEOUT, clock=time.monotonic,
                      sleep=time.sleep):
    """Until SOCKET_PATH, the terminal relay of the running session NAME, is there: a session still starting (its
    image built, its MCP servers or VPN coming up) is running before its terminal is - attaching then said "relay
    not reachable: No such file or directory" although the session list said running. Waits while its supervisor
    runs, saying so once - as long as its start goes on (start_watch: a start through Tor takes minutes), TIMEOUT
    seconds at least; a supervisor that ended meanwhile is said with the end of its log."""
    if socket_path.exists():
        return
    print(f"agent-sandbox: {shown} is still starting; waiting for its terminal (as long as its start goes on)…",
          file=sys.stderr, flush=True)
    deadline = clock() + timeout
    try:
        cap = start_cap(effective(data)[0], timeout)
    except Exception:  # noqa: BLE001 - (a session whose options no longer parse: its start says why)
        cap = None
    watch = start_watch(session_dir(name), clock, cap)
    while not socket_path.exists():
        watch.look()
        if not alive(name, data):
            log = ""
            with contextlib.suppress(OSError):
                log = "\n".join((session_dir(name) / "supervisor.log").read_text(errors="replace")
                                 .strip().splitlines()[-8:])
            raise RuntimeError(f"Session {shown} ended while it started" + (f":\n{log}" if log else ""))
        over = watch.over(clock() > deadline)
        if over:
            raise RuntimeError(f"Session {shown} has no terminal after {int(watch.waited())} s: {watch.why(over)}; "
                               f"see {session_dir(name) / 'supervisor.log'}")
        sleep(READY_PROBE_POLL)


TERMINAL_PATIENCE = START_IDLE  # seconds a start without its terminal may say nothing before it counts as having none


def terminal_state(name, data, clock=time.time):
    """Whether the running session NAME (DATA: its session.json) has its terminal: ("ready", "") once its terminal
    relay is there; ("starting", "") while its start goes on - it began less than READY_TIMEOUT ago, or its supervisor
    wrote to supervisor.log within TERMINAL_PATIENCE seconds (an image built, MCP servers, a VPN coming up); else
    ("missing", TAIL): it runs without a terminal to attach to, TAIL the last lines of its supervisor.log (starting:
    the step it is at, start_step); ("ended", TAIL): its tmux session has ended - the agent and its shell window -
    while its sandbox still runs (tmux_ended). Files only
    (never Podman, never a process); on a Mac (the relay in podman machine's VM) and for a start in the foreground:
    ("ready", "")."""
    if foreground(data) or (sys.platform == "darwin" and data.get("backend") == "podman"
                            and not data.get("podman_url")):
        return "ready", ""
    directory = session_dir(name)
    if tmux_ended(name) is not None:  # its tmux session is gone, its sandbox not (yet): no agent, nothing to attach
        return "ended", log_tail(directory)
    if relay_socket(directory, data).exists():
        return "ready", ""
    now_ = clock()
    try:
        began = utc_seconds(str(data.get("started") or ""))
    except (TypeError, ValueError, OverflowError):
        began = 0
    try:
        said = (directory / "supervisor.log").stat().st_mtime
    except OSError:
        said = 0
    if now_ - began < READY_TIMEOUT or now_ - said < TERMINAL_PATIENCE:
        step = start_step(directory)
        LOG.changed(("terminal", name), ("starting", step), "session",
                    f"{display(name, data)}: still starting, no terminal yet (began {now_ - began:.0f} s ago, its "
                    f"supervisor last wrote {now_ - said:.0f} s ago)" + (f"; at: {step}" if step else ""), "DEBUG")
        return "starting", step
    tail = log_tail(directory)
    LOG.changed(("terminal", name), "missing", "session",
                f"{display(name, data)}: runs without a terminal to attach to (began {now_ - began:.0f} s ago, its "
                f"supervisor silent for {now_ - said:.0f} s); the end of its supervisor.log: {LOG.tail(tail)}",
                "WARNING")
    return "missing", tail


def start_step(directory):
    """The step a session's start is at: the last of its supervisor's progress lines (progress.PHASES) in its
    supervisor.log, without the prefix; "" when none was said yet."""
    found = ""
    for line in log_tail(directory, lines=40).splitlines():
        text = line[len("agent-sandbox: "):] if line.startswith("agent-sandbox: ") else ""
        if text and progress_module().phase_of(text):
            found = text
    return found[:200]


def utc_seconds(text):
    """Seconds since the epoch of TEXT (YYYY-MM-DDTHH:MM:SSZ, as now() writes it), else ValueError - without the
    calendar module (sandbox-ai list, which the app polls, loads nothing heavy: test_performance_cli)."""
    found = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})Z", text)  # (time.strptime loads it)
    if not found:
        raise ValueError(f"not a time: {text!r}")
    year, month, day, hour, minute, second = map(int, found.groups())
    if not (1 <= month <= 12 and 1 <= day <= 31 and hour < 24 and minute < 60 and second < 62):
        raise ValueError(f"not a time: {text!r}")
    year -= month <= 2
    era = year // 400
    of_era = year - era * 400
    of_year = (153 * (month + (-3 if month > 2 else 9)) + 2) // 5 + day - 1
    days = era * 146097 + of_era * 365 + of_era // 4 - of_era // 100 + of_year - 719468
    return days * 86400 + hour * 3600 + minute * 60 + second


def log_tail(directory, lines=8, limit=2000):
    """The last LINES lines of DIRECTORY's supervisor.log (printable, at most LIMIT characters), "" when there is none."""
    try:
        with open(directory / "supervisor.log", "rb") as log:
            log.seek(0, os.SEEK_END)
            log.seek(max(0, log.tell() - 16384))
            text = log.read().decode(errors="replace")
    except OSError:
        return ""
    kept = [launcher().printable(line.rstrip()) for line in text.splitlines() if line.strip()][-lines:]
    return "\n".join(kept)[-limit:]


def attach_machine(data, runner=None):
    """macOS: attach this terminal to the session's relay in podman machine's VM: the same dumb byte pipe as on
    Linux (runtime.attach_client), run in the container by podman exec, which carries the keys, the screen and the
    window size. Nothing of the sandbox runs on the Mac."""
    tty = sys.stdin.isatty() and sys.stdout.isatty()
    command = launcher().machine_exec(data, ["--internal-attach-client", relay_inside(data)], tty=tty)
    try:
        done = (runner or subprocess.run)(command, check=False)
    except OSError as exc:
        raise RuntimeError(f"Session terminal relay not reachable: podman exec did not run ({exc.strerror or exc})") \
            from None
    if done.returncode != 0:
        raise RuntimeError(f"Session terminal relay not reachable through podman machine (podman exec: status "
                           f"{done.returncode})")
    return 0


def shell(name, command=(), tty=None):
    """`sandbox-ai shell NAME [-- COMMAND ...]`: a shell (or COMMAND) of the human in the running session NAME, under
    exactly the rules of the agent: the sandbox's shell relay starts it inside the agent's confinement (runtime.py
    relay_shell: its user, /work, environment, firewall, proxy and CA, no capability, its mounts only). Nothing of the
    sandbox runs on the host: only bytes and the exit status cross, which is returned. TTY: a terminal there (None:
    when this one has one, stdin and stdout)."""
    data = load(name)
    state = status(name, data)
    l = launcher()
    shown = l.printable(display(name, data))
    if foreground(data) and state != "stopped":
        raise ValueError(f"{shown} runs without tmux (a task, no terminal, or --no-tmux): it has no shell relay to "
                         f"open a shell through; it ends with its task, or with: sandbox-ai stop {shown}")
    if state == "orphaned":
        print(f"agent-sandbox: {shown} runs without its supervisor: a shell is opened, but approvals, net allow and "
              f"workspace add are not reached; {liveness().orphan_text(shown, orphan_end(name, data))}",
              file=sys.stderr)
    elif state != "running":
        raise ValueError(f"Session {shown} is {state}; run: sandbox-ai resume {shown}")
    tty = (sys.stdin.isatty() and sys.stdout.isatty()) if tty is None else bool(tty)
    command = [str(word) for word in command]
    machine = l.machine_record(data)
    directory = session_dir(name) / "tmux"
    # (a Mac: the sockets are in podman machine's VM, so the session's record says whether its start made the relay;
    # a start with sealed relays always has it)
    if (not data.get("shell_relay") if machine or sealed_relays(data) else
            not os.path.lexists(directory / "shell.sock") and os.path.lexists(directory / "attach.sock")):
        raise ValueError(f"{shown} was started by a sandbox-ai before 0.1.97, whose sandbox has no shell relay: "
                         f"use its tmux window \"shell\" (sandbox-ai attach {shown}, then Ctrl-b 1), or restart it "
                         f"to get one: sandbox-ai resume {shown} --restart")
    activity_event(name, "shell", command=command)
    result = None
    try:
        if machine:
            result = shell_machine(data, command, tty)
        else:
            paused = session_dir(name) / "paused"
            result = l.shell_client(
                str(relay_socket(session_dir(name), data, "shell")), command, tty=tty,
                watch=lambda: f"agent-sandbox: {shown} is paused: this shell waits until it is resumed (sandbox-ai "
                              f"resume {shown}, in another terminal)" if paused.exists() else None)
    finally:
        activity_event(name, "shell-end", status=result)
    if result == l.RUNTIME.SHELL_NO_STATUS and not machine:
        print(f"agent-sandbox: the shell in {shown} ended without its exit status (the sandbox ended, or its shell "
              "relay went)", file=sys.stderr)
    return result


def shell_machine(data, command, tty, runner=None):
    """macOS: the shell's client (runtime.shell_client) in the container through podman exec, which carries the keys,
    the screen and the exit status: the relay's socket is in podman machine's VM. Only runtime.py's client runs
    there; what the shell runs is started by the relay, inside the sandbox's confinement. The exit status."""
    l = launcher()
    exec_command = l.machine_exec(data, ["--internal-shell-client", relay_inside(data, "shell"),
                                         "tty" if tty else "pipe",
                                         *command], tty=tty)
    try:
        done = (runner or subprocess.run)(exec_command, check=False)
    except OSError as exc:
        raise RuntimeError(f"Sandbox shell relay not reachable: podman exec did not run ({exc.strerror or exc})") \
            from None
    return done.returncode


def pod_freeze(engine, pod, freeze):
    """`podman pod pause|unpause POD` (ENGINE: its podman_url), its error output passed on; a refusal said in words -
    Podman's reason, what helps (launcher.PODMAN_HINTS: rootless Podman pauses with cgroups v2 and a user session
    only) and that nothing changed - not "Command '['podman', 'pod', 'pause', ...]' returned non-zero exit status"."""
    verb = "pause" if freeze else "unpause"
    done = subprocess.run(launcher().podman_command(engine, "pod", verb, pod), stdout=subprocess.DEVNULL,
                          stderr=subprocess.PIPE, text=True, check=False)
    if done.returncode == 0:
        return
    said = (done.stderr or "").strip()
    if said:
        print(said, file=sys.stderr)
    lines = [line.strip() for line in said.splitlines()
             if line.strip() and not launcher().PODMAN_WARNING.match(line.strip())]
    reason = launcher().printable(lines[-1]) if lines else ""
    hint = next((text for pattern, text in launcher().PODMAN_HINTS if re.search(pattern, reason.lower())), None)
    raise ValueError(f"Podman did not {verb} the pod {pod} (exit status {done.returncode})"
                     + (f": {reason}" if reason else "") + (f"\n  -> {hint}" if hint else "")
                     + f"\n  ({'it runs on, not paused' if freeze else 'it stays paused'})")


def pause(name):
    with session_lock(name):
        return pause_locked(name)


def pause_locked(name):
    data = load(name)
    state = status(name, data)
    if state != "running":
        raise ValueError(f"Session {launcher().printable(display(name, data))} is {state}, not running")
    if parsed(data).backend == "podman":
        pod_freeze(parsed(data), data["pod"], True)
    else:
        # A task's launcher holds a terminal: only what runs below it stops.
        signal_tree(data["pid"], signal.SIGSTOP, include_root=not foreground(data))
    (session_dir(name) / "paused").touch()
    activity_event(name, "pause")
    starts().record(display(name, data), "pause", name, current_run(name, data))
    print(f"agent-sandbox: session {launcher().printable(display(name, data))} paused", file=sys.stderr)
    return 0


def current_run(name, data):
    """The run id of the session's supervisor (versions before 0.1.30 did not record it)."""
    return data.get("run") if isinstance(data.get("run"), str) else f"session-{name}"


def thaw(name, data):
    if parsed(data).backend == "podman":
        pod_freeze(parsed(data), data["pod"], False)
    else:
        signal_tree(data["pid"], signal.SIGCONT, include_root=not foreground(data))
    (session_dir(name) / "paused").unlink(missing_ok=True)
    # The kill switch asked for while it was paused (sandbox-ai net cut): set now, before the resume returns.
    net = starts().module("net")
    record = net.running().get(current_run(name, data))
    if record is not None:
        net.apply_pending_cut(record["directory"])


def added_options(data, workspaces=(), mounts=(), mcp=()):
    """The session's saved options with WORKSPACES (directories), MOUNTS (SOURCE:DESTINATION[:ro|rw], read-only without
    a mode) and MCP servers
    (--mcp NAME; one it names already is not added again) added, their host paths made absolute from here (the
    session starts in its own directory). A session that named no workspace had its start directory as /work: it
    stays first, the new ones follow at /workspaces/<name>. Checked as the launcher parses them; what a start
    checks besides (policy, mode, private locations) it checks when it starts."""
    l = launcher()
    options = list(data["options"])
    if mcp:
        with in_directory(data["cwd"]):
            try:
                given = l.parse_args([data["agent"], *options])
            except SystemExit:
                raise ValueError("the session's saved options no longer parse; start anew") from None
        for name in dict.fromkeys(mcp):
            if not re.fullmatch(l.MCP_NAME, name):
                raise ValueError(f"--mcp NAME: 1-32 letters, digits, '_' or '-': {l.printable(name)!r}")
            if name not in given.mcp:
                options += ["--mcp", name]
    if workspaces:
        with in_directory(data["cwd"]):
            try:
                given = l.parse_args([data["agent"], *options])
            except SystemExit:
                raise ValueError("the session's saved options no longer parse; start anew") from None
        named = any(option in ("-w", "--workspace") or option.startswith("--workspace=")
                    or (option.startswith("-w") and not option.startswith("--")) for option in options)
        if not named:
            options += ["--workspace", ",".join(given.workspaces)]
    remote = l.load_remotefs_module()
    for value in workspaces:
        if remote.is_remote(value):
            # A remote folder (sshfs://): kept as its source; the next start mounts it on this host.
            options += ["--workspace", remote.parse(value)["source"]]
            continue
        path = Path(os.path.expanduser(value)).absolute()
        if "," in str(path):
            raise ValueError(f"{l.printable(str(path))}: a workspace path cannot hold a comma (it separates entries)")
        if not path.is_dir():
            raise ValueError(f"{l.printable(str(path))}: no such directory")
        options += ["--workspace", str(path)]
    for value in mounts:
        if remote.is_remote(value):
            source, destination, mode = remote.split_mount(value)
            options += ["--mount", f"{remote.parse(source)['source']}:{destination}:{mode}"]
            continue
        head, _, mode = value.rpartition(":")
        source_destination = head if mode in ("ro", "rw") else value
        source, separator, destination = source_destination.rpartition(":")
        if not separator or not source or not destination:
            raise ValueError(f"--mount {l.printable(value)}: SOURCE:DESTINATION[:ro|rw]")
        source = str(Path(os.path.expanduser(source)).absolute())
        # Without a mode read-only, as the app's Board makes one (a start's --mount takes SRC:DEST:ro|rw only: saved
        # without one, the session could not start any more - "Mount syntax: SRC:DEST:ro|rw" in its supervisor).
        options += ["--mount", f"{source}:{destination}:{mode if mode in ('ro', 'rw') else 'ro'}"]
    with in_directory(data["cwd"]):
        try:
            l.parse_args([data["agent"], *options])
        except SystemExit:
            raise ValueError("these options do not go with the session's own; see sandbox-ai claude --help") from None
    return options


# Options a rebirth does not change (resume NAME OPTION): the start's own (its name, HOME, tmux, pod), what only a
# new start decides (its backend and Podman service, its project file), what starts nothing, and the workspaces,
# mounts and MCP servers resume adds with options of its own (--workspace, --mount, --mcp).
REBIRTH_FIXED = ("--session", "--name", "--project-name", "--name-style", "--keep", "--no-keep", "--state-dir",
                 "--start-id", "--tmux-socket-dir", "--pod-name", "--mcp-socket-dir", "--helper-of",
                 "--mcp-approvals-dir", "--workspace-name", "--workspaces-as-given", "--tmux", "--no-tmux",
                 "--dry-run", "--probe", "--version", "--help", "--backend", "--podman-url", "--config", "--no-config",
                 "--last-config",
                 "--workspace", "--mount", "--mcp")
# ... of which --drop-option may take back these (a mount or an MCP server added earlier).
DROPPABLE = ("--mount", "--mcp")


def option_groups(options, actions):
    """OPTIONS (long forms, as canonical_options writes them) as [(action or None, option, value or None, tokens)]:
    one entry per option with its value."""
    groups, index = [], 0
    while index < len(options):
        token = options[index]
        name, equals, value = token.partition("=")
        action = actions.get(name) if token.startswith("--") else None
        if action is None or action.nargs == 0:
            groups.append((action, name if action else token, None, [token]))
            index += 1
        elif equals:
            groups.append((action, name, value, [token]))
            index += 1
        else:
            groups.append((action, name, options[index + 1] if index + 1 < len(options) else None,
                           options[index:index + 2]))
            index += 2
    return groups


def is_list(action):
    """ACTION adds to a list (repeatable: --allow-host, --env, --allow-pypi ...) rather than setting one value."""
    # (the launcher's ListOption is one too: --allow-host a,b adds a and b)
    return isinstance(action, (argparse._AppendAction, argparse._AppendConstAction))


def same_value(action, a, b):
    if a is None or b is None:
        return a == b
    if action.type is str.lower:
        return a.lower() == b.lower()
    if action.type is Path or action.option_strings[-1] in launcher().PATH_OPTIONS:
        return os.path.normpath(os.path.expanduser(a)) == os.path.normpath(os.path.expanduser(b))
    return a == b


def absolute_value(option, value):
    """VALUE of OPTION with its host path made absolute from here (the session starts in its own directory)."""
    part = launcher().PATH_OPTIONS.get(option)
    path = part(value) if part and value else None
    if not path or os.path.isabs(os.path.expanduser(path)):
        return value
    absolute = str(Path(path).absolute())
    return absolute + value[len(path):] if value.startswith(path) else value[:len(value) - len(path)] + absolute


def changed_options(data, given=(), dropped=()):
    """(options, changes) of a rebirth with other options: the session's saved options with DROPPED (OPTION or
    OPTION=VALUE: every value of OPTION, or that one) taken out, then GIVEN (launcher options) applied - a
    single-valued option (--cpus N, --gui, --memory SIZE, --mode MODE, --canaries/--no-canaries ...) replaces the one
    saved, a list option (--allow-host, --env, --allow-pypi ...) adds its value unless saved already. CHANGES: lines
    that say what changed. What the project file sets is not among the saved options (change the file). Checked as
    the launcher parses them; the checks of a start (policy, mode, private locations, trust) are check_start's."""
    l = launcher()
    printable = l.printable
    actions = l.option_actions()
    shown = printable(data.get("name") or "the start")
    groups = option_groups(l.canonical_options(list(data["options"])), actions)
    changes = []
    for spec in dict.fromkeys(dropped):
        option, equals, value = str(spec).partition("=")
        option = l.canonical_options([option if option.startswith("-") else "--" + option])[0]
        action = actions.get(option)
        if action is None:
            raise ValueError(f"--drop-option {printable(spec)}: no such option (see sandbox-ai claude --help)")
        if option in REBIRTH_FIXED and option not in DROPPABLE:
            raise ValueError(f"--drop-option {printable(spec)}: {printable(option)} is not changed by a rebirth; "
                             "start anew")
        value = value if equals else None
        if value is not None and action.nargs == 0:
            raise ValueError(f"--drop-option {printable(spec)}: {printable(option)} takes no value")
        value = absolute_value(option, value) if value is not None else None

        def matches(group):
            found, name, saved, _ = group
            if found is None or found.dest != action.dest:
                return False
            if type(action).__name__ == "_AppendConstAction":
                return name == option  # --allow-pypi among the presets: that one only
            return value is None or same_value(action, saved, value)
        kept = [group for group in groups if not matches(group)]
        if len(kept) == len(groups):
            raise ValueError(f"--drop-option {printable(spec)}: not among the saved options of {shown} (what its "
                             "project file sets stays: change the file)")
        changes += [f"dropped: {printable(' '.join(tokens))}" for group in groups if matches(group)
                    for tokens in [group[3]]]
        groups = kept
    for action, option, value, tokens in option_groups(l.canonical_options(list(given)), actions):
        if action is None:
            raise ValueError(f"{printable(option)}: not an option of the launcher (see sandbox-ai claude --help)")
        if option in REBIRTH_FIXED:
            hint = {"--keep": "a kept start keeps its HOME", "--no-keep": "delete it instead: sandbox-ai delete NAME",
                    "--workspace": "--workspace DIR of resume", "--mount": "--mount SPEC of resume",
                    "--mcp": "--mcp NAME of resume"}.get(option, "start anew for that")
            raise ValueError(f"{printable(option)} is not changed by a rebirth ({hint})")
        if action.nargs != 0 and value is None:
            raise ValueError(f"{printable(option)} needs a value")
        if value is not None:
            value = absolute_value(option, value)
            tokens = [option, value]
        if is_list(action):
            if any(found is not None and found.dest == action.dest and name == option
                   and same_value(action, saved, value) for found, name, saved, _ in groups):
                changes.append(f"kept: {printable(' '.join(tokens))} (saved already)")
                continue
            groups.append((action, option, value, tokens))
            changes.append(f"added: {printable(' '.join(tokens))}")
            continue
        before = [group for group in groups if group[0] is not None and group[0].dest == action.dest]
        groups = [group for group in groups if group not in before]
        groups.append((action, option, value, tokens))
        was = " ".join(token for group in before for token in group[3])
        changes.append(f"set: {printable(' '.join(tokens))}" + (f" (was: {printable(was)})" if was else ""))
    options = [token for group in groups for token in group[3]]
    with in_directory(data["cwd"]):
        try:
            l.parse_args([data["agent"], *options])
        except SystemExit:
            raise ValueError("these options do not go together; see sandbox-ai claude --help") from None
    return options, changes


def plan_of(name, data):
    """What a start of the session NAME with its options as they are now lacks, as the launcher says it (`AGENT
    OPTIONS --fix-plan`: fixes.plan_json - a dry run, nothing made), or None when it says none (a refusal without a
    fix, an older answer: the start itself says what is wrong)."""
    directory = session_dir(name)
    cmd = [sys.executable, "-I", str(launcher().launcher_script()), data["agent"], *run_options(data),
           *state_dir_args(name, data), "--start-id", name, "--fix-plan"]
    try:
        result = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, cwd=data["cwd"],
                                timeout=READY_TIMEOUT)
        plan = json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError, RecursionError) as exc:
        LOG.info("session", f"{display(name, data)}: its fix plan was not read: {exc}")
        return None
    return plan if isinstance(plan, dict) and isinstance(plan.get("fixes"), list) else None


def fix_first(name, data, terminal=None, read=None, run_command=None):
    """Before the stopped session NAME starts again (resume): what its start lacks - its image removed, an MCP
    server or a toolchain gone since - asked about on this terminal and made (fixes.py: your fix_questions), as a new
    start does: its supervisor has no terminal and could only refuse it with the commands. Declined: ValueError with
    those commands (nothing is started). Without a terminal nothing is asked: the supervisor says what is missing.
    READ, RUN_COMMAND: the answers and how a fix's command runs (tests)."""
    fixes = launcher().FIXES
    if not (fixes.on_terminal() if terminal is None else terminal):
        return []
    plan = plan_of(name, data)
    # (a change of the start's own options - a way to start - is the session's options' to make: not here)
    items = [item for item in (plan or {}).get("fixes") or [] if isinstance(item, dict) and not item.get("options")]
    if not any(item.get("needed") for item in items):
        return []
    shown = launcher().printable(display(name, data))
    return fixes.resolve(f"{shown} lacks what its start needs; nothing was started", items,
                         mode=plan.get("mode") or "medium", questions=plan.get("questions") or "all", terminal=True,
                         read=read, printable=launcher().printable, about=f"the session {shown}",
                         again=f"resume it again (sandbox-ai resume {shown})", flag=None,
                         **({"run_command": run_command} if run_command else {}))


def check_start(name, data, lookup=False, last_config=False, take_kept=None):
    """The checks of a new start for the session's options as they are now: the launcher with --dry-run, as the
    supervisor will start (its project file and whether it is trusted, the administrator's policy, the security
    mode, private locations, devices, the network). LOOKUP (a restart, before the running session is stopped): the
    names the start cannot work without are looked up too, as the start looks them up (agent_sandbox
    check_required_lookup). Nothing is started or written; ValueError with what the launcher said when it would
    refuse."""
    directory = session_dir(name)
    cmd = [sys.executable, "-I", str(launcher().launcher_script()), data["agent"], *run_options(data),
           *(["--last-config"] if last_config else []), *kept_words(take_kept),
           *state_dir_args(name, data),
           "--tmux-socket-dir", str(directory / "tmux"), "--start-id", name, "--dry-run"]
    env = {**os.environ, launcher().DRY_RUN_LOOKUP: "1"} if lookup else None
    try:
        result = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, cwd=data["cwd"],
                                timeout=READY_TIMEOUT, env=env)
    except subprocess.TimeoutExpired:
        raise ValueError("the checks of the start took too long; nothing was changed") from None
    if result.returncode != 0:
        said = [line for line in launcher().without_traceback(result.stderr.splitlines()) if line.strip()]
        # The refusal is the launcher's last message (its first line "agent-sandbox: ...", its lines below indented):
        # whole, never its last six lines only.
        first = max((index for index, line in enumerate(said) if line.startswith("agent-sandbox: ")), default=0)
        said = said[first:][-12:]
        raise ValueError("a start with these options would be refused, so nothing was changed:\n  "
                         + "\n  ".join(launcher().printable(line) for line in said or ["(no reason given)"]))


RESTART_RESERVE = 256 << 20  # bytes a restart needs on each file system it writes (its pod, its logs, its records)
RESTART_FILES = 2000         # and inodes


def restart_paths(name, data):
    """The folders a new start of the session NAME writes in: its own folder, the run directories and Podman's run
    directory (XDG_RUNTIME_DIR, a tmpfs mostly), sandbox-ai's state (logs, MCP servers) and Podman's image store."""
    paths = [str(session_dir(name))]
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        paths.append(runtime)
    paths.append(str(Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai"))
    if parsed(data).backend == "podman":
        with contextlib.suppress(OSError, subprocess.SubprocessError, ValueError):
            found = subprocess.run(launcher().podman_command(parsed(data), "info", "--format", "{{.Store.GraphRoot}}"),
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False)
            root = (found.stdout or "").strip().splitlines()[-1:] if found.returncode == 0 else []
            if root and os.path.isabs(root[0]):
                paths.append(root[0])
    return paths


def space_problem_for_restart(name, data):
    """A ValueError when a file system a new start of the session NAME writes in (restart_paths) has less than
    RESTART_RESERVE bytes or RESTART_FILES inodes left: the start would fail there (Podman: "no space left on
    device") after the running one was stopped. Each such file system with its path, type, free bytes and inodes."""
    short = starts().module("statedirs").space_short(restart_paths(name, data), RESTART_RESERVE, RESTART_FILES)
    if short:
        raise ValueError("a new start would not find room: " + "; ".join(text for _, text in short) + " (a start "
                         f"needs {RESTART_RESERVE >> 20} MiB and {RESTART_FILES} inodes on each). Free space - "
                         "sandbox-ai gc --check shows what can go - then restart it")


def concurrently(*calls):
    """CALLS (functions without arguments) each begun in a thread of its own at once; the function returned waits for
    them all and gives [None or the exception each raised] in the order of CALLS (an exception that is not an
    Exception, such as KeyboardInterrupt, is raised there). Nothing is left running when it has returned."""
    outcome = [None] * len(calls)

    def run(index, call):
        try:
            call()
        except BaseException as exc:  # noqa: BLE001 - given back where the answers are taken
            outcome[index] = exc
    threads = [threading.Thread(target=run, args=(index, call), daemon=True) for index, call in enumerate(calls)]
    for thread in threads:
        thread.start()

    def answers():
        for thread in threads:
            thread.join()
        for exc in outcome:
            if exc is not None and not isinstance(exc, Exception):
                raise exc
        return list(outcome)
    return answers


def check_restart(name, workspaces=(), mounts=(), mcp=(), options=(), dropped=(), last_config=False, take_kept=None):
    """Before the running session NAME is stopped to start it again (resume --restart, mcp attach --restart), the
    checks of that new start: its MCP servers defined (check_servers), the launcher's own checks of its options
    (check_start: an image that is not there, a server's folder, the policy), room on the file systems it writes
    (space_problem_for_restart). A ValueError says why it is not restarted; the session runs on as it was. Before,
    the session was stopped first and the start then failed - it had ended for a server that could not be added."""
    data = load(name)
    shown = launcher().printable(display(name, data))
    if not keeps_home(data):
        # Review 2026-12-02 r3-1: the restart would stop it, and resume then refuses a session whose HOME was
        # discarded (it is pruned at once): said now, while it still runs.
        raise ValueError(f"{shown} was not restarted (it runs on as it was): it keeps no HOME (--no-keep), so it "
                         "could not be started again once stopped")
    changed = dict(data)
    try:
        if workspaces or mounts or mcp:
            changed["options"] = added_options(changed, workspaces, mounts, mcp)
        if options or dropped:
            changed["options"] = changed_options({**changed, "name": display(name, data)}, list(options),
                                                 list(dropped))[0]
        once = {"last_config": True} if last_config else {}  # (--last-config: this start only)
        starting = {**once, "take_kept": take_kept} if take_kept is not None else once  # (the start's checks only)
        # The three checks are independent (the launcher's dry run is a process of its own and takes seconds, the
        # room check asks Podman): begun together, their answers taken in the order they were made in - the first
        # refusal (servers, start, room) is the one said.
        later = concurrently(lambda: check_start(name, changed, lookup=True, **starting),  # (and the names it cannot
                             lambda: space_problem_for_restart(name, data))            # work without, looked up now)
        try:
            check_servers(name, changed, **once)
        finally:
            finished = later()  # (joined also when the servers are refused: nothing is left running)
        for problem in finished:
            if problem is not None:
                raise problem
    except ValueError as exc:
        LOG.info("session", f"{display(name, data)}: not restarted, its new start would fail", exc)
        raise ValueError(f"{shown} was not restarted (it runs on as it was): {exc}") from None


def restart_failed(name, why, exc):
    """The ValueError said when the session NAME was stopped to start it again (WHY: "to start it again with the MCP
    server radare2") and that start failed (EXC): what happened, Podman's own words, how to continue."""
    data = load(name)
    shown = launcher().printable(display(name, data))
    text = launcher().printable(str(exc)).strip()
    full = "no space left on device" in text.lower()
    # Kept with the session (its list entry, its next attach): it was stopped on purpose, and why it did not come back.
    record_stop(name, data, f"a restart {why}, whose new start failed: {text.splitlines()[-1][:300] if text else '?'}")
    # The first line says what the human must know first: it is stopped, kept, and how to continue (with the options
    # it had: a failed start keeps them, resume_locked); then why.
    return ValueError(f"{shown} is stopped, its HOME and conversation kept: it was stopped {why}, and that start "
                      f"failed. Start it again as it was with: sandbox-ai resume {shown} (once the cause below is "
                      "fixed)\n" + (f"Why: {text}" if text else "Why: its start said nothing")
                      + (" (a file system it writes is full: sandbox-ai gc --check shows what can go)" if full else ""))


def kept_words(take_kept):
    """The launcher words for the answer TAKE_KEPT to what you kept 'always' in the project file (--take-kept,
    --no-take-kept, or none: asked of nobody)."""
    return ["--take-kept"] if take_kept is True else ["--no-take-kept"] if take_kept is False else []


def kept_start(name, data, last_config=False):
    """(a, document, options) of the next start of the session NAME as far as what you kept 'always' is concerned:
    its launcher arguments, the project file it reads (None where it reads none or refuses it), its options."""
    l = launcher()
    argv = [data["agent"], *run_options(data), *(["--start-id", name, "--last-config"] if last_config else [])]
    with in_directory(data["cwd"]):
        a = l.parse_args(argv)
        try:
            _, document = l.load_project_config(a)
        except ValueError:
            document = None  # (a file it refuses: its start says so, with what was kept - project_way_out)
        return a, document, argv[1:]


def kept_lacking(name, data, last_config=False):
    """What the next start of the session NAME lacks of what you kept 'always' in the project file (agent_sandbox
    kept_unapplied: {"why", "path", "items", "state"}), or None: it reads that file as it is, nothing is lacking, or
    --take-kept / --no-take-kept answer it already (saved options)."""
    try:
        a, document, options = kept_start(name, data, last_config)
        if a.take_kept or a.no_take_kept:
            return None
        return launcher().kept_unapplied(a, options, document)
    except (OSError, ValueError, SystemExit, KeyError, TypeError, AttributeError) as exc:
        LOG.info("session", f"{data.get('name')}: what it lacks of what you kept is not read here", exc
                 if not isinstance(exc, SystemExit) else None)
        return None


def kept_listing(name, data, last_config=False):
    """What was kept 'always' for the project of the session NAME and whether its next start has it (kept_always.listing):
    {"start", "project", "file", "items": [{"id", "kind", "value", "source", "option", "applied", "offered", "why"}]}."""
    l = launcher()
    a, document, options = kept_start(name, data, last_config)
    return {"start": data.get("name") or name,
            **l.load_kept_module().listing(l.launcher_namespace(), a, l.kept_unapplied(a, options, document))}


def kept_answer(name, data, choice=None, last_config=False, out=print, read=None, tty=None):
    """True (take in), False (start without) or None (not asked: nothing is lacking, or no terminal to ask on - its
    start then says what is lacking and how to take it in) for the next start of the session NAME: CHOICE (--take-kept,
    --no-take-kept) first, else one question on a terminal (TTY/READ for tests)."""
    if choice is not None:
        return choice
    found = kept_lacking(name, data, last_config)
    if found is None:
        return None
    asking = keep_module().terminal() if tty is None else tty
    if not asking and read is None:
        return None
    kept = launcher().load_kept_module()
    for line in kept.note(launcher().launcher_namespace(), found):
        out(f"agent-sandbox: {line}")
    try:
        answer = str((read or input)("Take them in for this start? [Y/n] ")).strip().lower()
    except EOFError:
        answer = "n"
    return answer in ("", "y", "yes")


def resume(name, workspaces=(), mounts=(), mcp=(), options=(), dropped=(), again=None, last_config=False,
           checked=False, take_kept=None):
    """Thaw or restart the session NAME; with WORKSPACES, MOUNTS or MCP servers a stopped session starts with them
    added, with OPTIONS (launcher options) and DROPPED (--drop-option) its saved options changed (changed_options);
    kept for its later starts. AGAIN: what its last run released for the run, released again for this run (True,
    False, a list of ids, None: your again_at_resume - keep.again_at_resume). LAST_CONFIG: this start with the project
    file as its last start read it (a file changed since - by its agent? - is not read; launch). CHECKED: the checks
    of this very start (check_restart) were made a moment ago, before the running one was stopped: its dry run is not
    made again (the supervisor makes every check of its start itself)."""
    with session_lock(name):
        result, restarted = resume_locked(name, workspaces, mounts, mcp, options, dropped, again,
                                          **({"last_config": True} if last_config else {}),
                                          **({"checked": True} if checked else {}),
                                          **({"take_kept": take_kept} if take_kept is not None else {}))
    return attach_if_terminal(name) if restarted and not result else result


def add_mcp(name, servers):
    """Add the MCP SERVERS to the saved options of session NAME (--mcp, kept for its later starts) without starting
    it: the options it starts with from now on."""
    with session_lock(name):
        data = load(name)
        data["options"] = added_options(data, mcp=servers)
        save(name, data)
        return list(data["options"])


def resume_locked(name, workspaces=(), mounts=(), mcp=(), options=(), dropped=(), again=None, last_config=False,
                  checked=False, take_kept=None):
    data = load(name)
    state = status(name, data)
    shown = launcher().printable(display(name, data))
    if (workspaces or mounts or mcp or options or dropped) and state in ("paused", "running"):
        raise ValueError(f"{shown} is {state}: a workspace, mount, MCP server or other option is added at a start; "
                         "add --restart (the agent continues its conversation)")
    once = {"last_config": True} if last_config else {}  # (--last-config: this start only, never saved)
    if last_config and state in ("paused", "running"):
        raise ValueError(f"{shown} is {state}: it runs with the project file its start read; --last-config is for its "
                         "next start - add --restart to start it again with it now")
    if state == "paused":
        thaw(name, data)
        activity_event(name, "resume")
        starts().record(display(name, data), "resume", name, current_run(name, data))
        print(f"agent-sandbox: session {shown} resumed", file=sys.stderr)
        return 0, False
    if state == "running":
        print(f"agent-sandbox: session {shown} is already running", file=sys.stderr)
        return 0, False
    if state == "orphaned":
        print(f"agent-sandbox: {shown} still runs without its supervisor; ending its pod first, then it starts again",
              file=sys.stderr)
        stop_orphaned(name, data)
        data = load(name)
    if not keeps_home(data):
        prune(name, locked=True)  # resume holds the session's lock
        raise ValueError(f"{shown} has ended and its HOME was discarded (it was started with --no-keep); "
                         "start anew")
    check_keep_policy(shown)
    check_start_folder(name, data)
    before = list(data["options"])
    if workspaces or mounts or mcp:
        data["options"] = added_options(data, workspaces, mounts, mcp)
    changes = []
    if options or dropped:
        data["options"], changes = changed_options({**data, "name": display(name, data)}, options, dropped)
        try:
            if not checked:  # (a restart made them before it stopped the session: check_restart)
                check_start(name, data, **once)  # the checks of a new start, before anything is saved or started
        except ValueError:
            data["options"] = before
            raise
    try:
        check_servers(name, data, **once)
    except ValueError:
        data["options"] = before
        raise
    review_home(name, data)
    fix_first(name, data)
    if data.get("ready") is False and isinstance(data.get("agent"), str):  # (its agent never ran here: agents swap)
        print(f"agent-sandbox: starting stopped session {shown} with {data['agent']} for the first time",
              file=sys.stderr)
    else:
        print(f"agent-sandbox: restarting stopped session {shown}; the agent continues its last conversation",
              file=sys.stderr)
    for path in workspaces:
        print(f"agent-sandbox: added: {launcher().printable(str(Path(os.path.expanduser(path)).absolute()))} at "
              f"/workspaces/{launcher().printable(Path(os.path.expanduser(path)).absolute().name)} (a repeated name "
              "gets -2, -3 ...)", file=sys.stderr)
    for server in dict.fromkeys(mcp):
        print(f"agent-sandbox: added: the MCP server {launcher().printable(server)} (--mcp), kept for its later "
              "starts", file=sys.stderr)
    for line in changes:
        print(f"agent-sandbox: {line}" + ("" if line.startswith("kept:") else ", kept for its later starts"),
              file=sys.stderr)
    a, document = effective(data, name) if last_config else effective(data)
    args = restart_args(data, (document or {}).get("agent_args", []), bool(a and a.binary))
    # What its last run released for the run (not saved at the stop): offered again for this run alone, never
    # silently (keep.again_at_resume) - start options of this run, never saved into its options.
    extra = keep_module().again_at_resume(
        name, data, launcher().printable(display(name, data)), choice=again,
        mode=getattr(a, "mode", None) if a is not None else None,
        out=lambda line: print(f"agent-sandbox: {line}", file=sys.stderr))
    kept = kept_words(kept_answer(name, data, take_kept, last_config,
                                  out=lambda line: print(line, file=sys.stderr)))  # (what you kept 'always': asked)
    try:
        return launch(name, data, args, a, extra=extra, **({"kept": kept} if kept else {}), **once), True
    except BaseException:
        if data["options"] != before:  # refused or failed: the session keeps the options it had
            data["options"] = before
            save(name, data)
        raise


# --- the session's agent swapped (sandbox-ai agents swap NAME AGENT) ---------------------------------------------------
#
# The user 2026-11-29: "(haupt-) agenten austauschen, macht dann sicher neustart des projektes notwendig, aber wenn man
# mal claude durch codex ersetzen will". Everything of the session but its agent stays - its name, workspaces, mounts,
# network rules, MCP servers, services, approvals, its other saved options - and it starts again with AGENT. The HOME is
# the agent's own: the one it had is parked in the session's folder (SWAPPED_HOMES/OLD: the HOME, its manifest and
# review, what of the saved options and agent arguments was that agent's), the new agent gets the HOME it had when it
# was this session's agent before, or a fresh one (its login copied in by the start, as at any start). Swapping back
# brings the old agent's HOME and conversation back.
SWAPPED_HOMES = "homes"
SWAPPED_STATE = "swapped.json"  # in SWAPPED_HOMES/AGENT: {"agent_args", "ready", "options"} of that agent
HOME_FILES = ("home-manifest.json", "home-review.json")  # home_review.MANIFEST, REVIEW: the HOME's own records
# The saved options that are an agent's own, not the session's (they mean nothing to another agent or are refused
# for it): parked with its HOME and given back when it is the session's agent again.
# Review 2026-12-02 r3-5: also its login and config files (--auth-file: prepare_home copied Claude's credential JSON to
# Codex's auth path; --auth-from-session: the login of a session of the old agent; --local-config: OpenCode only).
OWN_OPTION_DESTS = ("model", "effort", "show_thinking", "binary", "image_variant", "import_codex_auth", "auth_file",
                    "auth_from_session", "local_config")


def swap_split(data, agent):
    """(options, own): the saved options of DATA for a start with AGENT instead of its agent - the old agent's own
    (OWN_OPTION_DESTS, its --AGENT-enable, an --image that does not hold AGENT) taken out into OWN, AGENT itself out
    of --with."""
    l = launcher()
    old = data["agent"]
    actions = l.option_actions()
    kept, own = [], []
    held = {f"{old}_enable"}
    for action, option, value, tokens in option_groups(l.canonical_options(list(data["options"])), actions):
        dest = getattr(action, "dest", None)
        if dest in OWN_OPTION_DESTS or dest in held:
            own += tokens
            continue
        if dest == "image" and value is not None and agent not in (l.team_image_agents(value) or []):
            own += tokens  # (its own image, or one without AGENT: the start picks AGENT's)
            continue
        if dest == "companions" and value is not None:
            names = [n.strip() for n in value.split(",") if n.strip() and n.strip() != agent]
            if names:
                kept += [option, ",".join(names)]
            continue
        if dest == "llm_for" and value is not None and value.partition("=")[0] == agent:
            continue  # (where AGENT's model runs beside the lead: as the lead it uses the run's own --llm)
        kept += tokens
    return kept, own


def swap_plan(name, agent):
    """What `agents swap NAME AGENT` would do: {"name", "from", "to", "state", "options", "own" (the old agent's own
    options, parked), "back" (AGENT's HOME is parked here: it comes back), "agent_args", "ready"}; ValueError for one
    that cannot be swapped."""
    data = load(name)
    shown = launcher().printable(display(name, data))
    title = launcher().AGENT_TITLES.get(agent, agent)
    if agent not in launcher().AUTH_TARGETS:
        raise ValueError(f"no agent {launcher().printable(agent)}; one of {', '.join(sorted(launcher().AUTH_TARGETS))}")
    if agent == data["agent"]:
        raise ValueError(f"{title} is the agent of {shown} already")
    if own_home(data):
        raise ValueError(f"{shown} runs on your own HOME folder ({launcher().printable(own_home(data))}): a swap parks "
                         f"the session's HOME and gives {title} another, and your folder is never moved; start a new "
                         f"session with {title} (and the same --state-dir if it should use that folder)")
    if not keeps_home(data):
        raise ValueError(f"{shown} keeps no HOME (--no-keep): nothing of it is kept to start {title} with; start "
                         "anew with it")
    state = status(name, data)
    if foreground(data):
        raise ValueError(f"{shown} runs in its own terminal (not as a session): end it there, then swap its agent")
    options, own = swap_split(data, agent)
    parked = session_dir(name) / SWAPPED_HOMES / agent
    saved = {}
    with contextlib.suppress(OSError, ValueError, RecursionError):
        saved = json.loads((parked / SWAPPED_STATE).read_text())
    saved = saved if isinstance(saved, dict) else {}
    back = (parked / "home").is_dir() and not (parked / "home").is_symlink()
    given = [str(word) for word in saved.get("options") or [] if isinstance(word, str)] if back else []
    args = [str(word) for word in saved.get("agent_args") or [] if isinstance(word, str)] if back else []
    return {"name": display(name, data), "id": name, "from": data["agent"], "to": agent, "state": state,
            "options": [*options, *given], "own": own, "back": back, "agent_args": args,
            "ready": bool(saved.get("ready")) if back else False}


def swap_text(plan):
    """What a swap does, said before it is done (the question, the dry run)."""
    l = launcher()
    old, new = (l.AGENT_TITLES.get(plan[key], plan[key]) for key in ("from", "to"))
    restart = "it is stopped and started again" if plan["state"] in ("running", "paused", "orphaned") else \
        "it starts"
    home = (f"{new} gets back the HOME and conversation it had in this session" if plan["back"] else
            f"{new} gets a HOME of its own (its login copied in, as at any start)")
    own = f"; {old}'s own options ({l.printable(' '.join(plan['own']))}) are kept for it" if plan["own"] else ""
    return (f"{l.printable(plan['name'])}: {new} takes {old}'s place - {restart} with {new}, everything else of it "
            f"kept (workspaces, mounts, network rules, MCP servers, services, approvals, its name); {home}; {old}'s "
            f"HOME is kept beside it (swapping back brings it back: sandbox-ai agents swap "
            f"{l.printable(plan['name'])} {plan['from']}); the companions' conversations go with the parked "
            f"HOME{own}")


def park_home(name, data, agent):
    """The session's HOME (and its manifest and review) moved to SWAPPED_HOMES/AGENT, with AGENT's own state (its
    agent arguments, whether its conversation began, OWN options: set by the caller)."""
    directory = session_dir(name)
    parked = directory / SWAPPED_HOMES / agent
    (directory / SWAPPED_HOMES).mkdir(mode=0o700, exist_ok=True)
    if parked.exists() or parked.is_symlink():
        shutil.rmtree(parked) if parked.is_dir() and not parked.is_symlink() else parked.unlink()
    parked.mkdir(mode=0o700)
    if (directory / "home").is_dir() and not (directory / "home").is_symlink():
        os.replace(directory / "home", parked / "home")
    for file in HOME_FILES:
        if (directory / file).is_file():
            os.replace(directory / file, parked / file)
    return parked


def unpark_home(name, agent):
    """AGENT's parked HOME (park_home) back as the session's; a fresh one where none is parked."""
    directory = session_dir(name)
    parked = directory / SWAPPED_HOMES / agent
    if (parked / "home").is_dir() and not (parked / "home").is_symlink():
        os.replace(parked / "home", directory / "home")
        for file in HOME_FILES:
            if (parked / file).is_file():
                os.replace(parked / file, directory / file)
        shutil.rmtree(parked, ignore_errors=True)
    (directory / "home").mkdir(mode=0o700, exist_ok=True)


def swap_hint(why, agent):
    """What helps when the project file blocks a swap (check_start: "... is for OLD (the project file's "agent"), and
    this start runs AGENT"): the file is made for the old agent, so the new one is refused with it. '' for any other
    refusal."""
    if "the project file's \"agent\"" not in why:
        return ""
    return (f". What helps for a swap: set \"agent\" to \"{agent}\" in the project file (its settings then hold for "
            f"{agent}, no longer for the agent it names now), or start the session anew with --no-config (resume "
            "does not change it; none of the file's settings then)")


def swap_checks(name, agent, plan=None):
    """The checks of a swap to AGENT, as swap makes them before anything is stopped or moved: the MCP servers its
    saved options name (check_servers), the launcher's own checks of the start with AGENT as its agent (check_start:
    its project file and whether it is trusted, the policy, the security mode ...), room for the new start
    (space_problem_for_restart). ValueError with why the session keeps its agent; nothing is stopped, moved or written
    - the dry run (`agents swap --dry-run`, the app's question) makes them too: review 2026-12-02 r3-2 (it promised a
    swap that --yes then refused). The plan (swap_plan), which it makes when none is given."""
    plan = plan or swap_plan(name, agent)
    data = load(name)
    shown = launcher().printable(display(name, data))
    changed = {**data, "agent": agent, "options": plan["options"], "agent_args": plan["agent_args"]}
    try:
        check_servers(name, changed)
        check_start(name, changed, lookup=True)
        space_problem_for_restart(name, data)
    except ValueError as exc:
        LOG.info("session", f"{display(name, data)}: its agent not swapped to {agent}: its new start would fail", exc)
        raise ValueError(f"{shown} keeps {data['agent']} (nothing was changed): {exc}"
                         + swap_hint(str(exc), agent)) from None
    return plan


def restore_parked_home(name, agent, old, back):
    """A swap to AGENT failed after park_home moved the HOME of OLD (the session's agent) away: what the session got
    for AGENT is taken away again - its own HOME parked again where it came from (BACK: it had one), a fresh one
    removed - and OLD's HOME, manifest and review are put back as they were. Never raises (a failure of its own is
    logged: what was moved is findable under homes/OLD)."""
    directory = session_dir(name)
    parked_old = directory / SWAPPED_HOMES / old
    home = directory / "home"
    try:
        if (parked_old / "home").is_dir() and not (parked_old / "home").is_symlink():
            if home.is_dir() and not home.is_symlink():
                if back:
                    place = directory / SWAPPED_HOMES / agent
                    place.mkdir(mode=0o700, parents=True, exist_ok=True)
                    if not (place / "home").exists():
                        os.replace(home, place / "home")
                        for file in HOME_FILES:
                            if (directory / file).is_file():
                                os.replace(directory / file, place / file)
                else:
                    shutil.rmtree(home, ignore_errors=True)  # (a fresh one: the new agent never ran in it)
            os.replace(parked_old / "home", home)
        for file in HOME_FILES:
            if (parked_old / file).is_file():
                os.replace(parked_old / file, directory / file)
        (parked_old / SWAPPED_STATE).unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            parked_old.rmdir()
    except OSError as exc:
        LOG.info("session", f"the HOME of {old} could not be put back after a failed swap of {name}: it is in "
                            f"{parked_old}", exc)


def swap(name, agent, out=None):
    """`sandbox-ai agents swap NAME AGENT` (asked first by the caller): the session's agent replaced by AGENT (the
    comment above). Its new start is checked before anything is stopped or moved (a refusal leaves it as it was);
    a running one is stopped, the HOMEs swapped, and it starts with AGENT. The result of its start (resume)."""
    say = out or (lambda line: print(f"agent-sandbox: {line}", file=sys.stderr))
    plan = swap_checks(name, agent)
    data = load(name)
    shown = launcher().printable(display(name, data))
    if plan["state"] in ("running", "paused", "orphaned"):
        say(f"{shown}: stopping it to start it again with {agent}")
        starts().keep_module().remember_running(display(name, data))
        stop(name, by=f"sandbox-ai agents swap {display(name, data)} {agent} (its agent replaced)")
    with session_lock(name):
        data = load(name)
        old = data["agent"]
        unpack_home(name, data)  # (packed by gc --pack: whole again before it is parked)
        parked = park_home(name, data, old)
        try:
            state = {"agent_args": list(data.get("agent_args") or []), "ready": data.get("ready") is not False,
                     "options": plan["own"]}
            (parked / SWAPPED_STATE).write_text(json.dumps(state, indent=2) + "\n")
            unpark_home(name, agent)
            data.update(agent=agent, options=plan["options"], agent_args=plan["agent_args"], ready=plan["ready"])
            save(name, data)
        except BaseException:
            # Review 2026-12-02 r3-8: a failure after the old HOME was moved away (no space left for swapped.json or
            # the saved record) left it stranded in homes/ and the session on an empty one: put back, as it was.
            restore_parked_home(name, agent, old, plan["back"])
            raise
    activity_event(name, "agent-swap", note=f"{old} -> {agent}")
    LOG.info("session", f"{display(name, data)}: its agent swapped: {old} -> {agent} (its HOME parked in "
                        f"{parked}, {agent}'s {'back' if plan['back'] else 'new'})")
    say(f"{shown}: {old} is parked with its HOME; {agent} starts" + (" with the HOME and conversation it had" if
                                                                       plan["back"] else " with a HOME of its own"))
    try:
        return resume(name)
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"{shown} now has {agent} as its agent, but its start failed: {launcher().printable(str(exc))}"
                         f"\nStart it again: sandbox-ai resume {shown}; or swap back: sandbox-ai agents swap {shown} "
                         f"{old}") from None


def homepack():
    """homepack.py (a HOME gc --pack packed into an archive), loaded once."""
    loaded = sys.modules.get("sandbox_ai_homepack")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_homepack", HERE / "homepack.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_homepack", loaded)
    return loaded


def unpack_home(name, data):
    """Before a kept HOME is used again (a start, resume, --review-home, --restore-home; the caller holds the start's
    lock): a HOME `sandbox-ai gc --pack` packed is unpacked (said), what an interrupted pack or unpack left is
    tidied. ValueError: it could not be unpacked (the archive stays as it was). The record of what was unpacked,
    else None. Never of your own HOME folder (own_home): sandbox-ai packs and moves the HOMEs it made itself."""
    if not keeps_home(data) or own_home(data):
        return None
    packs, directory = homepack(), session_dir(name)
    shown = launcher().printable(display(name, data))
    try:
        found = packs.packed(directory)
        if found is None:
            packs.tidy(directory)
            if packs.state(directory) == "both":
                print(f"agent-sandbox: warning: {shown} has a HOME and also a packed one beside it "
                      f"({directory / packs.META}); the HOME is used, the packed one is left as it is",
                      file=sys.stderr)
            return None
        print(f"agent-sandbox: unpacking the HOME of {shown} (packed by sandbox-ai gc --pack, "
              f"{launcher().printable(found['archive'])}) ...", file=sys.stderr)
        started = time.monotonic()
        found = packs.unpack(directory)
    except (packs.PackError, OSError) as exc:
        raise ValueError(f"the HOME of {shown} is packed and could not be unpacked: {exc}") from None
    LOG.info("session", f"{display(name, data)}: its packed HOME unpacked ({found.get('entries')} entries, "
                        f"{time.monotonic() - started:.1f} s)")
    return found


def storage():
    """storage.py (transcripts gc --compact-transcripts compressed in place), loaded once."""
    loaded = sys.modules.get("sandbox_ai_storage")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_storage", HERE / "storage.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_storage", loaded)
    return loaded


def continuable(name, data):
    """Before the agent continues its last conversation: where only a compacted transcript is left as the newest of
    a conversation (sandbox-ai gc --compact-transcripts never takes the newest; one removed by hand), it is put back
    as it was (storage.ensure_continuable), said. Never fails the start."""
    try:
        restored = storage().ensure_continuable(session_dir(name) / "home")
    except OSError as exc:
        LOG.info("session", f"{display(name, data)}: its compacted transcripts were not looked at: {exc}")
        return []
    for relative in restored:
        print(f"agent-sandbox: {launcher().printable(display(name, data))}: the newest transcript of its conversation "
              f"was compacted; put back as it was: {launcher().printable(relative)}", file=sys.stderr)
    return restored


def home_review():
    spec = importlib.util.spec_from_file_location("sandbox_home_review_for_sessions", HERE / "home_review.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def review_home(name, data):
    """Before a kept HOME starts again: name what changed in its start files since its last start (compared with
    the manifest its launcher recorded then), keep that review for --review-home, and in a terminal let the user
    stop here. Raises ValueError when the user says no. Not for your own HOME folder (own_home): no manifest of it is
    kept in the session's folder."""
    if not keeps_home(data) or own_home(data):
        return None
    unpack_home(name, data)  # (packed by gc --pack: whole again before it is compared and started)
    reviews = home_review()
    review = reviews.compare(session_dir(name) / "home", session_dir(name), with_diffs=True)
    if review is None:
        return None  # started before 0.1.30: no manifest yet (the coming start records one)
    reviews.save_review(session_dir(name), review)
    shown = launcher().printable(display(name, data))
    lines = reviews.notice(review, display(name, data), launcher().printable)
    for line in lines:
        print(f"agent-sandbox: {line}", file=sys.stderr)
    # Not complete (more files than checked) asks too: what was not checked may have changed.
    if (review["changes"] or not review["complete"]) and sys.stdin.isatty() and sys.stdout.isatty():
        try:
            answer = input(f"agent-sandbox: start {shown} anyway? [Y/n] ").strip().lower()
        except EOFError:
            answer = "n"
        if answer in ("n", "no", "nein"):
            raise ValueError(f"{shown} was not started; see the changes with: sandbox-ai resume {shown} "
                             "--review-home")
    return review


def review(name, as_json=False, out=print):
    """What changed in the start files of the HOME of NAME: since its last start (stopped: what the next resume
    will name), or what its latest start found (running or paused)."""
    data = load(name)
    shown = display(name, data)
    if not keeps_home(data) or own_home(data):
        raise ValueError(f"{launcher().printable(shown)} keeps no HOME of its own (" + (
            "its HOME is your own folder" if own_home(data) else "--no-keep") + "): there is nothing to review")
    state = status(name, data)
    if state == "stopped" and homepack().packed(session_dir(name)):
        with session_lock(name):
            unpack_home(name, data)
    reviews = home_review()
    if state == "stopped":
        found = reviews.compare(session_dir(name) / "home", session_dir(name), with_diffs=True)
    else:
        found = reviews.saved_review(session_dir(name))
    if as_json:
        out(json.dumps({"name": shown, "id": name, "state": state, "pending": state == "stopped", "review": found},
                       indent=2))
        return 0
    if state != "stopped":
        out(f"{launcher().printable(shown)} is {state}; what its latest start found:")
    reviews.report(found, shown, launcher().printable, out)
    return 0


def restore_home(name, paths=(), yes=False, as_json=False, out=print, ask=None):
    """sandbox-ai resume NAME --restore-home: put back, in the stopped start's HOME, the text its changed start files
    had at its last start, as its manifest kept it (home_review.restorable: small text files, no keys or tokens;
    links never followed). PATHS: only these. Asked file by file in a terminal (ASK(question) -> answer), or every
    one with YES. Starts nothing."""
    with session_lock(name):
        data = load(name)
        shown = display(name, data)
        printable = launcher().printable
        if not keeps_home(data) or own_home(data):
            raise ValueError(f"{printable(shown)} keeps no HOME of its own (" + (
                "its HOME is your own folder" if own_home(data) else "--no-keep") + "): there is nothing to restore")
        state = status(name, data)
        if state != "stopped":
            raise ValueError(f"{printable(shown)} is {state}: its agent could write the files again meanwhile; stop it "
                             f"first (sandbox-ai stop {printable(shown)})")
        unpack_home(name, data)
        reviews = home_review()
        home, directory = session_dir(name) / "home", session_dir(name)
        manifest = reviews.load(directory)
        if manifest is None:
            raise ValueError(f"{printable(shown)}: no record of its HOME yet (it is made at every start from version "
                             "0.1.30 on): nothing to restore")
        found = reviews.restorable(reviews.compare(home, directory, with_diffs=True), manifest)
        if paths:
            known = {item["path"] for item in found}
            unknown = [path for path in paths if path not in known]
            if unknown:
                raise ValueError(f"not among the changes of its HOME: {', '.join(printable(p) for p in unknown)} "
                                 f"(see sandbox-ai resume {printable(shown)} --review-home)")
            found = [item for item in found if item["path"] in paths]
        if not yes and any(item["data"] is not None for item in found) and not (
                ask is not None or (sys.stdin.isatty() and sys.stdout.isatty() and not as_json)):
            raise ValueError("--restore-home asks file by file in a terminal; elsewhere add --yes (and --path PATH "
                             "for only some files)")
        ask = ask or (lambda question: input(question))
        folders = {path: entry.get("mode") for path, entry in manifest["files"].items()
                   if isinstance(entry, dict) and entry.get("type") == "dir" and isinstance(entry.get("mode"), int)}
        restored, skipped = [], []
        for item in found:
            path = item["path"]
            if item["data"] is None:
                skipped.append({"path": path, "change": item["change"], "reason": item["why"]})
                continue
            if not yes:
                current = reviews.read_regular(home / path, reviews.TEXT_LIMIT + 1)
                now = current[0].decode("utf-8", "replace") if current else ""
                diff = reviews.differences(now, item["data"].decode("utf-8"), path) or ""
                out(f"== {item['change']} {reviews.shown_path(path, printable)}: back to its text at the last start")
                for line in diff.splitlines()[2:]:
                    out(printable(line))
                try:
                    answer = ask(f"agent-sandbox: put back {reviews.shown_path(path, printable)}? [y/N] ").strip().lower()
                except EOFError:
                    answer = "n"
                if answer not in ("y", "yes", "j", "ja"):
                    skipped.append({"path": path, "change": item["change"], "reason": "not put back (your answer)"})
                    continue
            try:
                reviews.put_back(home, path, item["data"], item["mode"], folders)
            except (OSError, ValueError) as exc:
                reason = (f"a link or no folder on the way: not followed ({exc.strerror})"
                          if isinstance(exc, OSError) and exc.strerror else str(exc))
                skipped.append({"path": path, "change": item["change"], "reason": reason})
                continue
            restored.append(path)
        if restored:
            starts().record(shown, "restore-home", name, current_run(name, data), paths=restored[:50])
        if as_json:
            out(json.dumps({"name": shown, "id": name, "restored": restored, "skipped": skipped}, indent=2))
            return 0
        for path in restored:
            out(f"put back: {reviews.shown_path(path, printable)}")
        for entry in skipped:
            out(f"left as it is: {reviews.shown_path(entry['path'], printable)} ({printable(entry['reason'])})")
        if not found:
            out(f"{printable(shown)}: nothing changed in the watched files of its HOME since its last start")
        return 0


def check_keep_policy(shown):
    """Refuse to bring back a kept HOME when the administrator's policy forbids kept HOMEs (forbid_keep)."""
    policy = launcher().load_policy()
    if policy.get("forbid_keep") is True:
        raise ValueError(f"{shown} has a kept HOME, and the administrator's policy forbids using one (forbid_keep in "
                         f"{launcher().POLICY_FILE}); start anew (its HOME is discarded then), or remove it: "
                         f"sandbox-ai delete {shown} --yes")


def stop(name, timeout=30, by=None):
    """Stop the session NAME; BY: what stopped it and why, said at its end (record_stop; default: sandbox-ai stop)."""
    with session_lock(name):
        return stop_locked(name, timeout, by)


STOP_RECORD = "stopped.json"  # in the session's directory: what stopped its current run, and why (record_stop)


def record_stop(name, data, by):
    """Record (STOP_RECORD) that the current run of the session NAME is stopped by BY ("sandbox-ai stop", "sandbox-ai
    mcp attach radare2 web --restart (to start it again with the MCP server radare2)"): its end is said with it - a
    terminal attached to it said only "has ended (exit status 143)" (user report 2026-11-20). Never raises."""
    with contextlib.suppress(OSError, ValueError):
        directory = session_dir(name)
        temporary = directory / f".{STOP_RECORD}.{os.getpid()}"
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump({"run": current_run(name, data), "by": launcher().printable(str(by))[:600],
                       "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, stream)
        os.replace(temporary, directory / STOP_RECORD)


def stop_reason(name, data):
    """What stopped the current run of the session NAME (record_stop), else None."""
    try:
        with open(session_dir(name) / STOP_RECORD, "rb") as stream:
            found = json.loads(stream.read(4096))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(found, dict) or found.get("run") != current_run(name, data) or not isinstance(found.get("by"), str):
        return None
    return launcher().printable(found["by"])[:600]


def stop_locked(name, timeout, by=None):
    data = load(name)
    state = status(name, data)
    shown = launcher().printable(display(name, data))
    if state == "stopped":
        print(f"agent-sandbox: session {shown} is not running", file=sys.stderr)
        return 0
    record_stop(name, data, by or f"sandbox-ai stop {display(name, data)}")
    if state == "orphaned":
        return stop_orphaned(name, data, timeout)
    if state == "paused":
        thaw(name, data)
    activity_event(name, "stop")
    starts().record(display(name, data), "stop", name, current_run(name, data))
    # The supervisor forwards SIGTERM and runs the normal cleanup, including
    # pod removal and the Claude credential write-back. State stays on disk.
    # It may end by itself between the look above and the signal: then there is nothing left to stop.
    LOG.info("session", f"{shown}: stop: SIGTERM to its supervisor (PID {data.get('pid')}; it was {state})")
    begun = time.monotonic()
    with contextlib.suppress(ProcessLookupError):
        os.kill(data["pid"], signal.SIGTERM)
    deadline = time.monotonic() + timeout
    delays = launcher().RUNTIME.poll_delays(0.01, 0.2)  # (ended in a moment: noticed in a moment)
    while alive(name, data) and time.monotonic() < deadline:
        time.sleep(next(delays))
    if alive(name, data):
        LOG.warning("session", f"{shown}: its supervisor did not end within {timeout} s of SIGTERM: killed, its pod "
                               "removed here")
        with contextlib.suppress(ProcessLookupError):
            os.kill(data["pid"], signal.SIGKILL)
        time.sleep(0.5)
        try:
            clear_stale_pod(name, data)  # only this session's own, labelled pod
        except (ValueError, subprocess.CalledProcessError) as exc:
            LOG.warning("session", f"{shown}: its pod could not be removed", exc)
            print(f"agent-sandbox: {exc}", file=sys.stderr)
        else:  # (a pod that stays: its agent may run on, and uses its servers)
            starts().end_unused_servers(current_run(name, data))  # (killed: its cleanup did not end its servers)
    LOG.info("session", f"{shown}: stopped after {time.monotonic() - begun:.1f} s")
    print(f"agent-sandbox: session {shown} stopped; state kept in {session_dir(name)}", file=sys.stderr)
    return 0


def stop_orphaned(name, data, timeout=30):
    """End the session NAME whose supervisor is gone while its Podman pod runs on: stop the pod (its supervisor in
    the sandbox gets SIGTERM and ends the agent, as at any stop; after TIMEOUT seconds Podman kills it), remove it,
    record the end (exit.json, history) so that resume works, and remove the run directory left behind. Only the
    pod this session's directory labelled (a session's) or recorded (a task's) is touched."""
    shown = launcher().printable(display(name, data))
    pod, run = data["pod"], current_run(name, data)
    url = parsed(data).podman_url
    found = liveness().pods(url, fresh=True)
    LOG.info("session", f"{shown}: stop of an orphaned session (its pod {pod})")
    if found is None:
        raise ValueError(f"Podman does not answer: {shown} cannot be stopped now (its pod is {pod})")
    labels = (found.get(pod) or {}).get("labels") or {}
    owner = str((session_dir(name) / "tmux").resolve())
    if pod in found and not foreground(data) and labels.get(launcher().SESSION_LABEL) != owner:
        print(f"agent-sandbox: warning: the Podman pod {pod} does not carry {shown}'s label (another state directory's, "
              "or an older version's); stopping it as you asked", file=sys.stderr)
    activity_event(name, "stop")
    starts().record(display(name, data), "stop", name, run)
    print(f"agent-sandbox: {shown} runs without its supervisor; stopping its pod {pod} (up to {timeout:g} s)",
          file=sys.stderr)
    stopped, said = liveness().stop_pod(pod, url, timeout)
    if not stopped:
        raise ValueError(f"{shown}: its pod {pod} could not be stopped ({launcher().printable(said) or 'it still runs'});"
                         f" try: podman pod stop {pod} && podman pod rm {pod}")
    starts().write_exit(name, run, None)
    starts().record(display(name, data), "exit", name, run, status=None)
    (session_dir(name) / "paused").unlink(missing_ok=True)
    left = launcher().runs_dir() / run  # its launcher's run directory, if a killed launcher left it
    if left.is_dir() and not left.is_symlink():
        liveness().discard(left)
    starts().end_unused_servers(run)  # (its launcher is gone: its cleanup did not end its servers)
    print(f"agent-sandbox: session {shown} stopped; state kept in {session_dir(name)}"
          + (f"; continue it with: sandbox-ai resume {shown}" if keeps_home(data) else ""), file=sys.stderr)
    return 0


def transfer_running(name):
    """Whether a copy, move or duplicate of the session NAME runs now (transfer_guard.busy)."""
    with contextlib.suppress(Exception):  # noqa: BLE001 - not told: not busy
        return bool(session_state().module("transfer_guard").busy(session_dir(name)))
    return False


def delete(name, yes=False):
    with session_lock(name):
        return delete_locked(name, yes)


def delete_locked(name, yes):
    data = load(name)
    shown = launcher().printable(display(name, data))
    if status(name, data) != "stopped":
        raise ValueError(f"Stop session {shown} before deleting it")
    if lost(name, data) is None:  # "stopped" only because Podman did not say: its pod may still use this HOME
        raise ValueError(f"Podman does not answer: whether {shown} still runs in its pod cannot be told, so it is "
                         "not deleted; try again once Podman answers (or stop it first)")
    if transfer_running(name):
        raise ValueError(f"A copy, move or duplicate of {shown} runs and reads its HOME: wait for it (or cancel it) "
                         "before deleting it")
    if not yes:
        raise ValueError(f"Deleting removes {session_dir(name)}"
                         + (f", but not its HOME: that is your own folder ({launcher().printable(own_home(data))})"
                            if own_home(data) else " including its HOME") + "; repeat with --yes")
    home = home_dir(name, data)
    remove_session_dir(name)
    if not own_home(data):
        forget_canaries(home)  # (your own folder stays as it is, its canaries' record with it)
    forget_own_memory(data)
    forget_service_volumes(name)
    starts().end_unused_servers()  # (the servers that were started for it and that nobody else uses)
    starts().record(display(name, data), "delete", name)
    print(f"agent-sandbox: session {shown} deleted", file=sys.stderr)
    return 0


def forget_service_volumes(key):
    """The data a start's services kept (--service ...,keep=yes: Podman volumes labelled with its key) goes with it."""
    if not shutil.which("podman"):
        return []
    try:
        spec = importlib.util.spec_from_file_location("sandbox_services_for_sessions", HERE / "services.py")
        services = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(services)
        removed = services.forget_volumes(key)
    except Exception:  # noqa: BLE001 - the start is deleted in any case; a volume left is podman volume rm's
        return []
    for volume in removed:
        print(f"agent-sandbox: removed the data volume {volume} of its services", file=sys.stderr)
    return removed


def forget_own_memory(data):
    """The agent memory a duplicate of its own (session.json "memory_scope": it works in its original's folder, its memory
    is kept beside the project's) goes with the session; the project's memory stays."""
    scope, workspace = data.get("memory_scope"), data.get("workspace")
    if not (isinstance(scope, str) and isinstance(workspace, str) and os.path.isabs(workspace)):
        return
    try:
        spec = importlib.util.spec_from_file_location("sandbox_kits_for_sessions", HERE / "kits.py")
        kits = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(kits)
        folder = kits.memory_store(workspace, data.get("agent") or "claude", scope).parent
        if folder.parent == kits.state_root() / "memory" and not folder.is_symlink():
            shutil.rmtree(folder, onerror=make_writable_and_retry)
    except (OSError, ImportError, AttributeError, ValueError):
        pass  # nothing kept, or no such memory in this version


def forget_canaries(home):
    """The record of a kept HOME's canary files (canary.py keeps it outside the HOME) goes with the HOME."""
    try:
        spec = importlib.util.spec_from_file_location("sandbox_canary_for_sessions", HERE / "canary.py")
        canary = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(canary)
        canary.home_state(home).unlink(missing_ok=True)
    except (OSError, ImportError, AttributeError):
        pass  # nothing recorded, or no canaries in this version


def remove_session_dir(name):
    """The directory of the session NAME removed with what is in it (read-only folders made writable); a tree deeper
    than Python's recursion limit - the agent can leave one in its HOME - is removed without recursion."""
    try:
        shutil.rmtree(session_dir(name), onerror=make_writable_and_retry)
    except RecursionError:
        homepack().rmtree_deep(session_dir(name))


def make_writable_and_retry(function, path, _):
    """rmtree helper: the agent may have left read-only directories (e.g. Go's module cache)."""
    parent = os.path.dirname(path)
    for target in (parent, path):
        try:
            if not os.path.islink(target):
                os.chmod(target, 0o700)
        except OSError:
            pass
    function(path)


def listing():
    """Every session as a dict: name, agent, backend, status, workspace, created and started (its last start, or
    None) - a damaged one (its session.json not read) with "?" and "-"."""
    result = []
    if root().is_dir():
        for directory in sorted(root().iterdir()):
            try:
                if prune(directory.name):
                    continue
            except ValueError:
                pass  # not a session's id: shown as damaged below if it holds a session.json
            try:
                data = json.loads((directory / "session.json").read_text())
                started = data.get("started")
                result.append({"name": display(directory.name, data), "agent": data["agent"],
                               "backend": data["backend"], "status": status(directory.name, data),
                               "workspace": data["workspace"], "created": data["created"],
                               "started": started if isinstance(started, str) else None})
            except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
                if (directory / "session.json").exists():
                    LOG.changed(("session damaged", directory.name), True, "session",
                                f"{directory.name}: listed as damaged: its session.json is not read", "WARNING")
                    LOG.debug("session", f"{directory.name}: why", exc)
                    result.append({"name": directory.name, "agent": "?", "backend": "?", "status": "damaged",
                                   "workspace": "-", "created": "-", "started": None})
    return result


def rows():
    """[name, agent, backend, status, workspace, created] of every session (listing(); the app reads these)."""
    return [[entry["name"], entry["agent"], entry["backend"], entry["status"], entry["workspace"], entry["created"]]
            for entry in listing()]


SESSION_ORDER = {"running": 0, "paused": 1, "orphaned": 1, "stopped": 2, "damaged": 3}


def list_sessions(out=print, trunc=True):
    """`sandbox-ai session list`: a table as `docker ps` lays one out - running sessions first, the newest first;
    STARTED and CREATED as how long ago, the workspace with ~ for your HOME, cut to the terminal's width from the
    left (TRUNC False: whole, wrapped); the status coloured on a terminal only."""
    spec = importlib.util.spec_from_file_location("sandbox_ai_textout_for_sessions", HERE / "textout.py")
    t = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(t)
    found = sorted(listing(), key=lambda e: (SESSION_ORDER.get(str(e["status"]).split()[0] if e["status"] else "", 9),
                                             -(t.utc_seconds(e["started"] or e["created"]) or 0), str(e["name"])))
    colours = {"running": "ok", "paused": "warn", "orphaned": "bad", "damaged": "bad"}
    # The workspace last: it is the longest.
    t.table(["NAME", "AGENT", "STATUS", "STARTED", "CREATED", "BACKEND", "WORKSPACE"],
            [[printable(e["name"]), printable(str(e["agent"])),
              t.style(e["status"], colours.get(e["status"].split()[0] if e["status"] else "", "muted")),
              t.ago(e["started"]), t.ago(e["created"]), printable(str(e["backend"])),
              printable(t.home_short(str(e["workspace"])))] for e in found],
            out, indent=0, truncate="left" if trunc else None,
            empty="No sessions. Start one with: sandbox-ai AGENT --session NAME (sandbox-ai list shows every start)")
    return 0


# -- a session to another host: its configuration copied there, started again --

_hosts = None


def hosts():
    """hosts.py (sandbox-ai hosts: SSH to the other machines)."""
    global _hosts
    if _hosts is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_hosts_for_sessions", HERE / "hosts.py")
        with LOADING:
            if _hosts is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _hosts = loaded
    return _hosts


def other_host(host):
    """HOST as `session copy|move NAME HOST` takes it: a host of sandbox-ai hosts, never this machine (hosts.run takes
    "local" for it: the session would be imported on itself - a move would stop the original after it - and the
    state a copy leaves out, logins and caches, would be lost by --replace). ValueError otherwise."""
    if host in (None, "", hosts().LOCAL):
        raise ValueError("HOST is another host of sandbox-ai hosts (sandbox-ai hosts list), not this machine: a "
                         "second session here is: sandbox-ai session duplicate NAME NEW")
    return host


def parse_maps(maps):
    """[(local prefix, remote prefix)] of --map LOCAL=REMOTE (absolute paths), the longest prefix first."""
    pairs = []
    for value in maps:
        local, equals, remote = str(value).partition("=")
        if not equals or not local.startswith("/") or not remote.startswith("/"):
            raise ValueError(f"--map takes LOCAL=REMOTE, both absolute paths: {launcher().printable(value)}")
        pairs.append((local.rstrip("/") or "/", remote.rstrip("/") or "/"))
    return sorted(pairs, key=lambda pair: len(pair[0]), reverse=True)


def mapped(path, maps):
    for local, remote in maps:
        if path == local or path.startswith(local.rstrip("/") + "/"):
            return remote + path[len(local):] if local != "/" else remote.rstrip("/") + path
    return path


def path_getters():
    """{option: VALUE -> the host path in it} of the options whose value names a folder or file of this machine: the
    launcher's PATH_OPTIONS (--workspace's list of folders is split: value_paths), -w, --workspace-name NAME=DIR and
    a preset's folder (--preset-value KEY=/PATH), an MCP server's (--mcp-mount), the browser's profile folder
    (--browser-profile DIR; fresh and session are none). (--workspace-ro is a switch: it names
    no folder.)"""
    getters = dict(launcher().PATH_OPTIONS)
    getters.update({"-w": str, "--workspace-name": lambda v: v.partition("=")[2],
                    "--preset-value": lambda v: v.partition("=")[2] if v.partition("=")[2].startswith("/") else "",
                    "--mcp-mount": mcp_mount_host,
                    "--browser-profile": lambda v: "" if v in ("", "fresh", "session") else v})
    return getters


def mcp_mount_host(value):
    """The host folder of --mcp-mount NAME:TARGET=HOST[:ro|rw]; "" for a word (default, exchange, empty, workspace, or
    @word: no folder of this machine)."""
    host = value.partition("=")[2]
    host = host[:-3] if host.endswith((":ro", ":rw")) else host
    return "" if host.lstrip("@") in ("default", "exchange", "empty", "workspace") else host


WORKSPACE_LISTS = ("--workspace", "-w")  # DIR[,DIR...]


def value_paths(name, value, getters):
    """The host paths in VALUE of option NAME: every folder of a --workspace list, else the one its getter finds."""
    if name in WORKSPACE_LISTS:
        return [part for part in value.split(",") if part]
    try:
        part = getters[name](value)
    except (TypeError, ValueError, IndexError):
        return []
    return [str(part)] if part else []


def mapped_value(name, value, maps, getters):
    """VALUE of option NAME with each host path in it moved by MAPS (the rest of the value as it is)."""
    if name in WORKSPACE_LISTS:
        return ",".join(mapped(part, maps) if part else part for part in value.split(","))
    paths = value_paths(name, value, getters)
    if not paths:
        return value
    part = paths[0]
    if name == "--mcp-mount":  # NAME:TARGET=HOST[:ro|rw]: only what follows the first "="
        head, equals, tail = value.partition("=")
        return head + equals + mapped(part, maps) + tail[len(part):]
    if value.startswith(part):
        return mapped(part, maps) + value[len(part):]
    if value.endswith(part):
        return value[:len(value) - len(part)] + mapped(part, maps)
    return value.replace(part, mapped(part, maps), 1)


def option_values(options, getters):
    """[(index of the value in OPTIONS, option, value, attached)] of the options of GETTERS: VALUE is the next word
    (ATTACHED False) or what follows OPTION= (True)."""
    found, pending = [], None
    for index, value in enumerate(map(str, options)):
        if pending is not None:
            found.append((index, pending, value, False))
            pending = None
        elif value in getters:
            pending = value
        elif "=" in value and value.split("=", 1)[0] in getters:
            name, inner = value.split("=", 1)
            found.append((index, name, inner, True))
    return found


def map_options(options, maps):
    """OPTIONS with every host path of their path options (path_getters: each folder of a --workspace list too)
    moved by MAPS."""
    getters = path_getters()
    result = [str(value) for value in options]
    for index, name, value, attached in option_values(result, getters):
        moved = mapped_value(name, value, maps, getters)
        result[index] = f"{name}={moved}" if attached else moved
    return result


def option_paths(options):
    """The absolute host paths the launcher OPTIONS name (path_getters: each folder of a --workspace list), in their
    order, each once: what a copy to another host may need moved (--map)."""
    getters, found = path_getters(), []
    for _, name, value, _ in option_values(options, getters):
        for part in value_paths(name, value, getters):
            part = part.rstrip("/") or part
            if part.startswith("/") and "\n" not in part and part not in found:
                found.append(part)
    return found


def plan_json(name, maps=()):
    """`session plan NAME --json`: what a copy of NAME to another host would start with ({"agent", "options",
    "agent_args", "paths", "problems"}) - for the app and the web, which never change directory in their own
    process to read it."""
    agent, options, agent_args, problems = transfer_plan(name, maps)
    return {"agent": agent, "options": options, "agent_args": agent_args, "paths": option_paths(options),
            "problems": [str(p) for p in problems]}


def transfer_plan(name, maps=(), send_rules=None):
    """(agent, options, agent arguments, problems) a copy of session NAME starts with on another host: its saved
    options with what its trusted project file added (the copy passes --no-config: the other host's file of that
    folder, if any, is not read - exactly this configuration starts), host paths moved by MAPS, and the agent's own
    options of its first start (not a task or prompt: that is not run again). PROBLEMS: what cannot go along.
    SEND_RULES(rules): the path the project's own ruleset was kept at on the other host (receive_rules: sent over
    SSH), given there as --rules; without it (an export), that ruleset is a problem."""
    data = load(name)
    l = launcher()
    argv = [data["agent"], *run_options(data)]
    problems, document = [], None
    try:
        with in_directory(data["cwd"]):
            a = l.parse_args(argv)
            _, document = l.load_project_config(a)
            if document:
                argv = l.merge_config(argv, a, document)
    except (OSError, ValueError, SystemExit) as exc:
        problems.append(f"the session's configuration cannot be read here: {exc}")
    if isinstance(document, dict) and document.get("mcp_servers"):
        names = ", ".join(sorted(map(str, document["mcp_servers"])))
        problems.append(f"the project defines its own MCP servers ({names}) in its .sandbox-ai.json: trust that "
                        "file on the other host and start the project there, or register the servers there "
                        "(sandbox-ai mcp add)")
    sent = []
    if isinstance(document, dict) and document.get("rules") and send_rules is not None and not problems:
        # (sent only to a copy that can go: nothing is sent for one that is refused anyway)
        try:
            sent = ["--rules", send_rules(document["rules"])]
        except ValueError as exc:
            problems.append(f"the project's own ruleset (.sandbox-ai.json \"rules\") could not be copied there: {exc}")
    elif isinstance(document, dict) and document.get("rules"):
        problems.append("the project's own ruleset (.sandbox-ai.json \"rules\") holds only on this machine: give it "
                        "there as a file (--rules FILE)")
    options, agent_args = split_argv(argv)
    options = [value for value in l.canonical_options(options) if value not in ("--no-config",)]
    # A HOME folder of yours (--state-dir) is this machine's and is not copied (as no session's HOME is): the copy
    # keeps a HOME of its own there.
    options = drop_option(options, "--state-dir")
    return data["agent"], map_options(options, parse_maps(maps)) + sent, leading_options(data["agent"],
                                                                                  data.get("agent_args") or []), problems


def receive_rules(host, rules, run, out=print):
    """The path on HOST of the ruleset RULES, sent over SSH (`sandbox-ai rules receive --json` there, the ruleset on
    standard input; RUN: hosts.run's form): kept there as a file of that user's, for --rules (user report 2026-11-29:
    the project's ruleset held only on this machine). ValueError with the reason (an older sandbox-ai there)."""
    text = json.dumps(rules, indent=2, sort_keys=True) + "\n"
    status, stdout, stderr = run(host, ["rules", "receive", "--json"], input=text, timeout=60)
    try:
        path = json.loads(stdout).get("path") if status == 0 else None
    except (ValueError, RecursionError, AttributeError):
        path = None
    if not isinstance(path, str) or not path.startswith("/"):
        said = (stderr or stdout or "").strip()
        if "invalid choice: 'receive'" in said:
            raise ValueError(f"the sandbox-ai on {launcher().printable(host)} is too old for it (sandbox-ai rules "
                             f"receive, 0.2.53): update it (sandbox-ai hosts update {launcher().printable(host)})")
        raise ValueError(launcher().printable(said[-300:]) or f"exit status {status}")
    out(f"sandbox-ai session copy: the project's ruleset was copied to {launcher().printable(host)} "
        f"({launcher().printable(path)}): the copy gets it as --rules")
    return path


ABSENT = ()  # remote_session: the host said it has no session of that name


def remote_session(host, name, run):
    """The saved options of session NAME on HOST (`sandbox-ai session plan NAME --json` there); ABSENT when the
    host says it has none of that name; None when that could not be told (SSH failed, an older sandbox-ai there has
    no `session plan`, an answer that cannot be read) - then a session of that name may well be there."""
    status, stdout, stderr = run(host, ["session", "plan", name, "--json"], timeout=60)
    if status != 0:
        return ABSENT if "No session named" in (stderr or "") + (stdout or "") else None
    try:
        plan = json.loads(stdout)
    except (TypeError, ValueError, RecursionError):
        return None
    if not isinstance(plan, dict) or not isinstance(plan.get("options"), list):
        return None
    return [str(value) for value in plan["options"]]


def uses_host_login(agent, options):
    """A start with OPTIONS gets the login of the host it runs on (the launcher's auth_mode auto or copy): not with
    --no-auth, --auth-file, --local-config, --llm ... (those bring their own, or need none)."""
    l = launcher()
    try:
        a = l.parse_args([agent, *options])
        return l.auth_mode(a) in ("auto", "copy") and not a.local_config
    except (SystemExit, ValueError, OSError, KeyError, AttributeError):
        return False


def login_warning(host, agent, run):
    """What `sandbox-ai login --status` on HOST says of AGENT's login when it is missing or expired there (the
    sandboxes of HOST get its own login: logins are not copied), as a warning with the way to log in there; else
    None (logged in, or not known: an older sandbox-ai there, SSH failed)."""
    status, stdout, _ = run(host, ["login", "--status"], timeout=60)
    if status != 0:
        return None
    line = next((line for line in (stdout or "").splitlines() if line.split()[:1] == [agent]), "")
    problem = "no" if "no login" in line else "an expired" if "expired" in line else None
    if problem is None:
        return None
    shown = launcher().printable(host)
    return (f"{shown} has {problem} {launcher().printable(agent)} login for its sandboxes (logins are not copied): log "
            f"in there once, in a terminal: sandbox-ai hosts run {shown} login {launcher().printable(agent)} (kept for "
            "all its sandboxes); else the agent asks for a login in the session")


def check_warnings(stderr):
    """The launcher's own warnings in what the dry run on the other host said (the start goes on with them)."""
    return [launcher().printable(line.split("warning:", 1)[1].strip())
            for line in (stderr or "").splitlines() if "warning:" in line][:12]


def copy_to_host(name, host, new_name=None, maps=(), move=False, start=True, run=None, out=print, replace=False,
                 progress=None):
    """Session NAME to HOST (a host of sandbox-ai hosts): its configuration checked there (a dry run with exactly
    those options), then started there as a session of its own (NEW_NAME, else the same name); MOVE stops this
    one afterwards (its HOME stays here until it is deleted). A session of that name there already would be resumed
    with its own options instead: refused, unless REPLACE (it is deleted there first, its HOME there too). A start
    there that fails leaves no session there (a new try starts afresh, with the folders as mapped then). Logins and
    the session's HOME are not copied: the other host uses its own (sandbox-ai login there). PROGRESS:
    transfer_progress.Progress (checking, starting, done). The exit status."""
    progress = progress or session_state().module("transfer_progress").Progress("none")
    progress.steps = ["checking", "starting"] if start else ["checking"]
    status = 1
    try:
        status = copy_to_host_steps(name, host, new_name, maps, move, start, run, out, replace, progress)
    finally:
        progress.finish(status == 0)
    return status


def copy_to_host_steps(name, host, new_name, maps, move, start, run, out, replace, progress):
    other_host(host)
    run = run or hosts().run
    printable = launcher().printable
    shown = printable(display(name, load(name)))
    target = new_name or display(name, load(name))
    there = printable(host)
    if not re.fullmatch(launcher().SESSION_NAME, str(target)):
        raise ValueError(f"not a session name: {printable(target)}")
    progress.phase("checking", f"checking it on {there}")
    agent, options, agent_args, problems = transfer_plan(name, maps, lambda rules: receive_rules(host, rules, run,
                                                                                              out))
    if problems:
        for problem in problems:
            out(f"sandbox-ai session copy: {problem}")
        return 1
    existing = remote_session(host, target, run)
    there_already = isinstance(existing, list)
    if existing is None:
        out(f"sandbox-ai session copy: warning: whether {there} has a session {printable(target)} already could not "
            "be told (an older sandbox-ai there, or SSH failed); one there would be resumed with its own options, and "
            "it is never deleted by this copy")
    if there_already and not replace:
        out(f"sandbox-ai session copy: {there} has a session {printable(target)} already; a start of that name would "
            f"resume it with its own saved options ({printable(shlex.join(existing)) or 'none'}), not these. Choose "
            "another name there (--as NAME), or replace it (--replace: it is deleted there first, its HOME there too)")
        return 1
    check = [agent, "--dry-run", "--no-config", *options]
    status, stdout, stderr = run(host, check, timeout=180)
    if status in (124, 127, 255):  # (hosts.run: SSH failed, no ssh, no answer - nothing was checked there)
        out(f"sandbox-ai session copy: {there} " + ("did not answer the check within 180 s" if status == 124 else
                                                     f"was not reached over SSH (exit status {status})")
            + ": nothing was copied")
        for line in (stderr or stdout or "").strip().splitlines()[-6:]:
            out(f"  {printable(line)}")
        out(f"  check the connection: sandbox-ai hosts test {there}")
        return 1
    if status != 0:
        out(f"sandbox-ai session copy: {shown} cannot start on {there} as it is:")
        for line in (stderr or stdout or "").strip().splitlines()[-12:]:
            out(f"  {printable(line)}")
        out("  (folders of this machine that lie elsewhere there: --map LOCAL=REMOTE)")
        return 1
    login = login_warning(host, agent, run) if uses_host_login(agent, options) else None
    for warning in ([login] if login else []) + check_warnings(stderr):
        out(f"sandbox-ai session copy: warning: {warning}")
    if not start:
        out(f"sandbox-ai session copy: {shown} can start on {there} (checked, not started)"
            + (f"; its session {printable(target)} there is replaced (--replace)" if there_already else ""))
        return 0
    if replace and existing is not ABSENT:
        status, stdout, stderr = run(host, ["session", "delete", target, "--yes"], timeout=120)
        if status != 0 and not (existing is None and "No session named" in (stderr or "") + (stdout or "")):
            out(f"sandbox-ai session copy: the session {printable(target)} on {there} could not be replaced "
                f"(exit {status}; a running one is stopped first: sandbox-ai hosts run {there} stop "
                f"{printable(target)}):")
            for line in (stderr or stdout or "").strip().splitlines()[-6:]:
                out(f"  {printable(line)}")
            return 1
        out(f"sandbox-ai session copy: the session {printable(target)} on {there} was deleted (--replace)")
    command = [agent, "--session", target, "--no-config", *options, *(["--", *agent_args] if agent_args else [])]
    progress.phase("starting", f"starting it on {there}")
    status, stdout, stderr = run(host, command, timeout=900)
    if status != 0:
        out(f"sandbox-ai session copy: the start on {there} failed (exit {status}):")
        for line in (stderr or stdout or "").strip().splitlines()[-12:]:
            out(f"  {printable(line)}")
        # Only a session this copy made: the host said before that it had none of that name (one it could not say
        # anything about may be an older session of its own, which a delete would take with its HOME).
        if status not in (124, 255) and (existing is ABSENT or replace):
            # What an older sandbox-ai there kept of a start that failed: removed, so that the next try starts
            # afresh with its options (one that ran, or runs, is refused by delete and stays).
            removed, _, _ = run(host, ["session", "delete", target, "--yes"], timeout=120)
            if removed == 0:
                out(f"sandbox-ai session copy: the half-made session {printable(target)} on {there} was removed; "
                    "a new try starts afresh")
        return status or 1
    out(f"sandbox-ai session copy: {shown} runs on {launcher().printable(host)} as {launcher().printable(target)} "
        f"(attach: sandbox-ai hosts run {launcher().printable(host)} -- session attach {launcher().printable(target)})")
    if move:
        stop(name)
        out(f"sandbox-ai session copy: {shown} stopped here; its HOME stays until: sandbox-ai session delete {shown}")
    return 0


class LauncherVersion(argparse._VersionAction):
    """-V/--version: sandbox-ai's version, from the launcher, which is loaded only when it is asked for (a listing
    loads none)."""

    @property
    def version(self):
        return f"sandbox-ai {launcher().__version__}"

    @version.setter
    def version(self, value):
        pass


def help_style(prog):
    """The layout of this command's help, the one of every command with subcommands (helpstyle.py)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


def session_inspect():
    """session_inspect.py (session memory, files, export), loaded once."""
    loaded = sys.modules.get("sandbox_ai_session_inspect")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_session_inspect", HERE / "session_inspect.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_session_inspect", loaded)
    return loaded


def session_parts():
    """session_parts.py (what a running start's sandbox has now, part by part), loaded once."""
    loaded = sys.modules.get("sandbox_ai_session_parts")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_session_parts", HERE / "session_parts.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_session_parts", loaded)
    return loaded


def session_state():
    """session_state.py (a session's state exported, imported, duplicated, copied or moved), loaded once."""
    loaded = sys.modules.get("sandbox_ai_session_state")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_session_state", HERE / "session_state.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_session_state", loaded)
    return loaded


def session_new():
    """session_new.py (a new sandbox, or a preset, from a session's settings), loaded once."""
    loaded = sys.modules.get("sandbox_ai_session_new")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_session_new", HERE / "session_new.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_session_new", loaded)
    return loaded


def cli(argv):
    p = argparse.ArgumentParser(prog="sandbox-ai session", formatter_class=help_style,
                                description="Manage named sandbox sessions (the older form of sandbox-ai list, attach, "
                                            "pause, resume, stop and delete), copy, move or duplicate one with its "
                                            "state (to another host, or here), export it into an archive and import "
                                            "one, make a new sandbox or a preset of yours from a session's "
                                            "settings, and read a start's agent memory and session files. "
                                            "Start one with: sandbox-ai AGENT --session NAME [options]")
    p.add_argument("-V", "--version", action=LauncherVersion)
    commands = p.add_subparsers(dest="command", required=True)
    listed = commands.add_parser("list", help="Show sessions and their status")
    listed.add_argument("--no-trunc", "--wide", dest="no_trunc", action="store_true",
                        help="nothing shortened: a long workspace wraps instead of being cut to the terminal's width "
                             "with …")
    for command, text in [("attach", "Attach this terminal (detach again with Ctrl-b d)"),
                          ("pause", "Freeze every process of a running session"),
                          ("resume", "Thaw a paused session, or restart a stopped one"),
                          ("stop", "Stop a session; its state is kept"), ("delete", "Remove a stopped session")]:
        sub = commands.add_parser(command, help=text)
        sub.add_argument("name")
        if command == "delete":
            sub.add_argument("-y", "--yes", action="store_true", help="Confirm removal of the session's HOME")
        if command == "resume":
            add_again_options(sub)
            add_kept_options(sub)
    for command, text in [("copy", "A session with its state to another host (sandbox-ai hosts), continued there"),
                          ("move", "As copy, then stop the session here (its HOME stays until it is deleted)")]:
        sub = commands.add_parser(command, help=text, description=(
            "Take the session with its state - its configuration, HOME and the agent's session files (the agent "
            "continues its conversation there), its memory, checkpoints and network approvals (granted again only "
            "with --grant-approvals) - to a host of sandbox-ai hosts over SSH, check it there (sandbox-ai session "
            "import, a dry run first) and start it there. A running session is paused for the snapshot; "
            + ("a move stops it here once it runs there." if command == "move" else "a copy thaws it right after.")
            + " Logins and keys only with --include-secrets (asked). --config-only: only its configuration, "
              "started afresh there (as before 0.1.193)."))
        sub.add_argument("name")
        sub.add_argument("host", help="a host of sandbox-ai hosts")
        sub.add_argument("--as", dest="new_name", metavar="NAME", help="the session's name there (default: the same)")
        sub.add_argument("--map", action="append", default=[], metavar="LOCAL=REMOTE",
                         help="a folder of this machine that lies elsewhere there (repeatable)")
        sub.add_argument("--check", action="store_true", help="only check that it can start there")
        sub.add_argument("--replace", action="store_true",
                         help="a session of that name there is deleted first (its HOME there too); without, it is "
                              "refused")
        sub.add_argument("--config-only", action="store_true",
                         help="only its configuration, started afresh there: no HOME, memory, checkpoints or "
                              "approvals (the agent begins a new conversation)")
        sub.add_argument("--via-file", action="store_true",
                         help="write the state into an archive on this machine first, then send it (the room for it is "
                              "measured first; the session stays paused only while it is written). Default: the state "
                              "is packed and sent in one pass, nothing is kept here")
        session_state().add_state_options(sub)
    shown = commands.add_parser("status", help="What is there under a name now: its agent, state, supervisor, "
                                               "terminal")
    shown.add_argument("name")
    shown.add_argument("--json", action="store_true", help="as JSON (for scripts and the desktop app)")
    plan = commands.add_parser("plan", help="What a copy of a session to another host starts with (JSON)")
    plan.add_argument("name")
    plan.add_argument("--map", action="append", default=[], metavar="LOCAL=REMOTE", help="a folder of this machine that lies elsewhere there: LOCAL=REMOTE (repeatable)")
    plan.add_argument("--json", action="store_true", help="(the only output there is)")
    saved = commands.add_parser("options", help="A session's saved options; --drop-option takes one out without "
                                                "starting it", description=(
        "The options a session starts with (in their long forms; what its project file sets is not among them). "
        "--drop-option OPTION[=VALUE] takes every value of a list option out (--allow-host), or the one VALUE "
        "(--drop-option allow-host=example.org), a flag or a preset (--allow-pypi), or sends a single-valued one "
        "back to its default - kept for its later starts, as sandbox-ai resume NAME --drop-option does, but the "
        "session is not started (a running one runs on with what it has). --dry-run only says what would change."))
    saved.add_argument("name")
    saved.add_argument("--drop-option", action="append", default=[], metavar="OPTION[=VALUE]",
                       help="take an option out of its saved options (repeatable)")
    saved.add_argument("--dry-run", action="store_true", help="say what would change; save nothing")
    saved.add_argument("--json", action="store_true", help="as JSON (for scripts and the desktop app)")
    session_inspect().add_parsers(commands)  # memory, files, export: read only (session_inspect.py)
    session_parts().add_parser(commands)  # parts: what a running start's sandbox has now (session_parts.py)
    session_state().add_parsers(commands)  # import, duplicate (session_state.py)
    session_new().add_parsers(commands)  # new-from, preset: a new sandbox or a preset from a session's settings
    a = p.parse_args(argv)
    here = sys.modules.get(__name__) or SimpleNamespace(**globals())  # (loaded by path in tests: not registered)
    if a.command == "export":
        return session_state().run_export(here, a)
    if a.command == "import":
        return session_state().run_import(here, a)
    if a.command == "duplicate":
        return session_state().run_duplicate(here, a)
    if a.command == "new-from":
        return session_new().run_new_from(here, a)
    if a.command == "preset":
        return session_new().run_preset(here, a)
    if a.command in ("memory", "files"):
        return session_inspect().run(a)
    if a.command == "parts":
        return session_parts().run(a)
    if a.command == "list":
        return list_sessions(trunc=not a.no_trunc)
    if a.command == "plan":
        print(json.dumps(plan_json(resolve(a.name), a.map), indent=2))
        return 0
    if a.command == "status":
        return show_status(resolve(a.name), a.json)
    if a.command == "options":
        return session_options(a.name, a.drop_option, a.dry_run, a.json)
    if a.command in ("copy", "move"):
        if a.config_only:
            state_only = [option for option, given in (("--with-workspace", a.with_workspace),
                                                       ("--no-checkpoints", a.no_checkpoints),
                                                       ("--include-caches", a.include_caches),
                                                       ("--via-file", a.via_file),
                                                       ("--include-secrets", a.include_secrets),
                                                       ("--grant-approvals", a.grant_approvals)) if given]
            if state_only:
                raise ValueError(f"--config-only copies no state: not with {', '.join(state_only)}")
            return copy_to_host(resolve(a.name), a.host, a.new_name, a.map, move=a.command == "move",
                                start=not a.check, replace=a.replace, progress=session_state().progress_of(a))
        return session_state().transfer(here, a.name, a.host, a.new_name, a.map, move=a.command == "move",
                                        check=a.check, replace=a.replace, include_secrets=a.include_secrets,
                                        with_workspace=a.with_workspace, checkpoints=not a.no_checkpoints,
                                        grant=a.grant_approvals, yes=a.yes, include_caches=a.include_caches,
                                        via_file=a.via_file, progress=session_state().progress_of(a))
    key = resolve(a.name)
    if a.command == "delete":
        return delete(key, a.yes)
    if a.command == "stop":  # what it got during its run, into its project file: asked or as your keep_at_stop says
        keep_module().at_stop(key)
    if a.command == "resume":
        choice = kept_choice(a)
        return resume(key, again=again_choice(a), **({"take_kept": choice} if choice is not None else {}))
    return {"attach": attach, "pause": pause, "stop": stop}[a.command](key)


def add_again_options(sub):
    """--again, --again-only ID, --no-again of a resume (sandbox-ai resume, session resume)."""
    sub.add_argument("--again", action="store_true",
                     help="release again for this run what its last run released for the run and the stop did not "
                          "save (hosts, names, addresses, ports), without the question")
    sub.add_argument("--again-only", action="append", default=[], metavar="ID",
                     help="release again only this item (its id from sandbox-ai keep NAME --last-run; repeatable); "
                          "the others are forgotten")
    sub.add_argument("--no-again", action="store_true",
                     help="release none of them again, and forget them")


def add_kept_options(sub):
    """--take-kept, --no-take-kept of a resume: what you kept 'always' in the project file that this start does not read."""
    sub.add_argument("--take-kept", action="store_true",
                     help="take in what you kept 'always' for the project (net allow --keep, Allow always) that this "
                          "start does not read - one started with --no-config or another --config, or --last-config "
                          "-, for this start only; without it a terminal is asked, a script is told what is lacking")
    sub.add_argument("--no-take-kept", action="store_true", help="start without it and without asking")


def kept_choice(a):
    """What --take-kept and --no-take-kept say (True, False, None: asked): ValueError for both."""
    if a.take_kept and a.no_take_kept:
        raise ValueError("--take-kept and --no-take-kept: one of them")
    return True if a.take_kept else False if a.no_take_kept else None


def again_choice(a):
    """What --again, --again-only and --no-again say (keep.again_at_resume's CHOICE)."""
    given = [flag for flag, on in (("--again", a.again), ("--again-only", bool(a.again_only)),
                                   ("--no-again", a.no_again)) if on]
    if len(given) > 1:
        raise ValueError(f"{' and '.join(given)}: one of them")
    return True if a.again else list(a.again_only) if a.again_only else False if a.no_again else None


def keep_module():
    """keep.py, loaded by path (what a start got during its run, saved into its project file at its stop)."""
    spec = importlib.util.spec_from_file_location("sandbox_keep_for_sessions", HERE / "keep.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


if __name__ == "__main__":
    try:
        sys.exit(cli(sys.argv[1:]))
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"sandbox-ai session: {exc}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt as exc:
        # A transfer ended by SIGTERM or SIGHUP (the app's Cancel, a closed terminal; transfer_guard.Interrupted) has
        # cleaned up: its pause is undone, its partial files and its connection are gone.
        ended = type(exc).__name__ == "Interrupted"
        print(f"sandbox-ai session: {exc if ended and str(exc) else 'interrupted'}: what it made is removed, the "
              "session is thawed", file=sys.stderr)
        sys.exit(143 if ended else 130)
