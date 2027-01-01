# Part 1 of 3 of sandbox/sessions.py: not a module. sessions.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of sessions.py.


LOADING = threading.RLock()  # the lazily loaded helper modules below

HERE = Path(__file__).resolve().parent


def hidden_options():
    """hidden_options.py (the launcher's own options of one start: INTERNAL_OPTIONS), loaded once in this process."""
    loaded = sys.modules.get("sandbox_ai_hidden_options")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_hidden_options", HERE / "hidden_options.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_hidden_options", loaded)
    return loaded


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
_starts_source = None  # the launcher's starts.py (load_starts_module) when the launcher loaded this module for its run


def starts():
    """starts.py (names, history), sharing this module's launcher - the launcher's own for its run (_starts_source)."""
    global _starts
    if _starts is None and _starts_source is not None:
        with LOADING:
            if _starts is None:
                _starts = _starts_source()
    if _starts is None:
        spec = importlib.util.spec_from_file_location("sandbox_starts_for_sessions", HERE / "starts.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _starts is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                if _launcher is not None:
                    loaded._modules["agent_sandbox"] = _launcher
                else:  # (this module's launcher, loaded when either needs it: `session status` needs none)
                    loaded._launcher_source = launcher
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


_root_made = (None, None, None)  # (XDG_STATE_HOME, HOME, the folder they gave): a listing asks root() 5 times per session


def root():
    global _root_made
    base, home = os.environ.get("XDG_STATE_HOME"), os.environ.get("HOME")
    made = _root_made
    if made[0] == base and made[1] == home and made[2] is not None:
        return made[2]
    folder = Path(base or Path.home() / ".local/state") / "sandbox-ai" / "sessions"
    _root_made = (base, home, folder)
    return folder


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
    """The id for a new session called NAME: NAME, or NAME-xxxx when a renamed session has that directory - or a
    deleted one of that id left ARTEX's data kept (artex_kept), or any volume of ARTEX's data is named by that id
    (one without a record: its removal failed, its record was not written, another sandbox-ai state's): its volume is
    named by the id, and a new session must not take over its findings."""
    import secrets
    key = name
    kept = {entry.get("key") for entry in artex_kept().values()} | artex_volume_keys()
    while (root() / key).exists() or (root() / key).is_symlink() or key in kept or \
            re.sub(r"[^A-Za-z0-9_.-]", "-", key)[:64] in kept:
        key = f"{name}-{secrets.token_hex(2)}"
    return key


_artex_keys = None  # (when, keys): asked once for the few new_key calls of one start
_ARTEX_KEYS_ASKING = threading.Lock()  # (a start asks ahead, launcher prefetch_new_key: new_key waits for that answer)


def artex_volume_keys():
    """The keys that name a volume of ARTEX's data on this machine (services.artex_volume_names: any label, any
    state); empty without Podman, or when it does not answer (a start then checks the volume's labels: never
    another session's). A call while another asks waits for its answer."""
    with _ARTEX_KEYS_ASKING:
        return asked_artex_volume_keys()


def asked_artex_volume_keys():
    global _artex_keys
    if _artex_keys is not None and time.monotonic() - _artex_keys[0] < 10:
        return _artex_keys[1]
    keys = set()
    if shutil.which("podman"):
        try:
            services = services_module()
            names = services.artex_volume_names() or ()
            keys = {services.ARTEX_VOLUME.fullmatch(name).group("key") for name in names}
        except Exception:  # noqa: BLE001 - not told: the start's own check of the volume holds
            keys = set()
    _artex_keys = (time.monotonic(), keys)
    return keys


def volume_id():
    """A new session's "volume_id": its kept volumes carry it (services.OWNER_LABEL), so that a later session of the
    same key never takes them over."""
    import secrets
    return secrets.token_hex(8)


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
    import tempfile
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


def status(name, data, seen=None):
    """running, paused, stopped, or orphaned: its supervisor is gone (killed without its cleanup) but its Podman pod
    still runs the sandbox (lost). An orphaned session is attached to as a running one; `stop` ends its pod and
    records the end, after which it is resumed as any stopped one. SEEN (a dict): given "orphaned_cause", what was
    found of an orphaned one's (orphan_cause) - a listing says it without looking again."""
    if not alive(name, data):
        found = lost(name, data)
        state = "orphaned" if found else "stopped"
        end = orphan_end(name, data) if found else None
        if found:  # why its supervisor ended, kept the moment it is first seen (orphan_cause)
            cause = orphan_cause(name, data)
            if isinstance(seen, dict):
                seen["orphaned_cause"] = cause
            if cause and (end or cause.get("cause") != "unknown"):  # nothing known: the short line below
                end = {**(end or {}), "time": None if cause.get("when_is_first_seen") else cause["when"],
                       "why": f"{cause['words']} - {cause['evidence']}"}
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
    launcher's word in the run's directory, else the terminal's that saw it end (its exit status) or a stop's in the
    session's directory, else the sandbox's own watch's (which only saw it gone: written first, it hid the
    terminal's exit status - hotfix 0.2.90); None."""
    run = data.get("run") if isinstance(data, dict) else None
    if not isinstance(run, str) or not liveness().RUN_ID.fullmatch(run):
        return None
    found = None
    with contextlib.suppress(Exception):  # (a damaged record: the general reason is said)
        for base in starts().module("net").run_dirs():
            found = liveness().supervisor_end(base / run, run=run)
            if found:
                break
    if found and found.get("by") == "launcher":
        return found
    return liveness().supervisor_end(session_dir(name), run=run) or found


def run_end(name, data):
    """The record of the run directory of the session NAME's current run (liveness.supervisor_end), or None."""
    run = data.get("run") if isinstance(data, dict) else None
    with contextlib.suppress(Exception):  # (a run directory that cannot be read: no record, the cause is looked for elsewhere)
        for base in starts().module("net").run_dirs():
            found = liveness().supervisor_end(base / run, run=run)
            if found:
                return found
    return None


LAUNCHER_LOG_TAIL = 256 << 10  # bytes of launcher.log read from its end for a gone supervisor's lines
LAUNCHER_LOG_READ = {}  # (path, size, mtime) -> its lines of the tail read: one read for every orphan of a listing


def launcher_log_lines(log):
    """[(seconds, pid, level, text)] of the ERROR and WARNING lines in the last LAUNCHER_LOG_TAIL bytes of LOG (a
    launcher.log), read once while it stays as it is (LAUNCHER_LOG_READ); [] without one."""
    try:
        with open(log, "rb") as stream:
            info = os.fstat(stream.fileno())
            key = (str(log), info.st_size, info.st_mtime_ns)
            if key in LAUNCHER_LOG_READ:
                return LAUNCHER_LOG_READ[key]
            stream.seek(max(0, info.st_size - LAUNCHER_LOG_TAIL))
            raw = stream.read()
    except OSError:
        return []
    found = []
    for line in raw.decode(errors="replace").splitlines():
        parts = line.split(None, 4)
        if len(parts) != 5 or parts[3] not in ("ERROR", "WARNING") or not parts[2].isdigit():
            continue
        try:  # (launchlog: "%Y-%m-%d %H:%M:%S.mmm" local time)
            at = time.mktime(time.strptime(f"{parts[0]} {parts[1][:8]}", "%Y-%m-%d %H:%M:%S"))
        except (ValueError, OverflowError):
            at = None
        found.append((at, int(parts[2]), parts[3], parts[4]))
    LAUNCHER_LOG_READ.clear()  # (only the newest read is kept: a listing reads the same file for every orphan)
    LAUNCHER_LOG_READ[key] = found
    return found


def launcher_lines(pid, most=4, since=None):
    """The last MOST ERROR and WARNING lines of the process PID in launcher.log (and its rotated copy): what a
    supervisor said of itself before it ended. SINCE (seconds): only lines of that moment on (its run's start - a
    PID is used again, and an earlier run's lines are none of this one's)."""
    if not isinstance(pid, int) or isinstance(pid, bool):
        return []
    path, found = LOG.path(), []
    for log in (path.with_name(path.name + ".1"), path):
        for at, own, level, text in launcher_log_lines(log):
            if own == pid and (not isinstance(since, (int, float)) or at is None or at >= int(since) - 1):
                found.append(printable(f"{level} {text}")[:300])
    return found[-most:]


TRIM_HEAD = re.compile(rb"^\[sandbox-ai: (\d+) bytes of older output removed at [^\]\n]*\]\n")


def run_log_tail(directory, data, lines=12, limit=2000):
    """The last LINES lines of DIRECTORY's supervisor.log written by the current run of the start DATA: from where
    it ended at the run's launch on (DATA's "supervisor_log_from" of its run, launch) - it is appended to at every start and
    resume, and an earlier run's crash is none of this one's. A log trimmed since (trimmed_text: its first line says
    how much went) is read from where that offset went. Without an offset (a start before it was kept): its tail."""
    given = data.get("supervisor_log_from") if isinstance(data, dict) else None
    offset = given.get("offset") if isinstance(given, dict) and given.get("run") == data.get("run") else None
    if not isinstance(offset, int) or isinstance(offset, bool) or offset < 0:
        return log_tail(directory, lines, limit)
    try:
        with open(Path(directory) / "supervisor.log", "rb") as log:
            size = os.fstat(log.fileno()).st_size
            begin = offset
            if size < offset:  # trimmed while it ran: what was before OFFSET moved towards its start, or went
                head = TRIM_HEAD.match(log.read(200))
                begin = len(head.group(0)) + max(0, offset - int(head.group(1))) if head else size
                begin = begin if begin <= size else len(head.group(0)) if head else size
            log.seek(max(begin, size - 16384))
            text = log.read().decode(errors="replace")
    except OSError:
        return ""
    kept = [printable(line.rstrip()) for line in text.splitlines() if line.strip()][-lines:]
    return "\n".join(kept)[-limit:]


def orphan_cause(name, data, deep=False):
    """Why the supervisor of the session NAME's current run ended while its pod runs on (endcause.orphan_cause), kept
    in the session's directory (endcause.ORPHAN_CAUSE) the first time it is seen orphaned, so that every look after
    it - the app's and the web page's after a restart too - says the same. Found once per run: a cause told by a
    record of the run (endcause.orphan_final) is never looked at again; a guess, "killed" or "unknown" at most every
    endcause.ORPHAN_RECHECK seconds (a record that came later says more), from the cheap pieces only - a listing and
    status() poll (the web page every 5 s), so the kernel's journal is read with DEEP alone (`sandbox-ai why`), which
    looks again at once at one that is not final. None for a run that cannot be named."""
    run = data.get("run") if isinstance(data, dict) else None
    if not isinstance(run, str) or not liveness().RUN_ID.fullmatch(run):
        return None
    cause, directory = starts().module("endcause"), session_dir(name)
    kept = cause.read_record(directory, cause.ORPHAN_CAUSE, run=run)
    kept = kept if isinstance(kept, dict) and kept.get("cause") in cause.ORPHAN_WORDS else None
    checked = kept.get("checked") if kept else None
    if kept and (cause.orphan_final(kept) or not deep and isinstance(checked, (int, float)) and
                 0 <= time.time() - checked < cause.ORPHAN_RECHECK):
        return shown_cause(kept)
    first_seen = (kept or {}).get("first_seen") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    try:
        here = liveness().supervisor_end(directory, run=run)  # (the terminal's that started it, or a stop's)
        end = run_end(name, data)
        if here and here.get("by") == "stop":
            end, here = here, None
        facts = cause.read_record(directory, cause.END_FACTS, run=run)
        free = None
        with contextlib.suppress(OSError):
            free = shutil.disk_usage(directory).free
        found = cause.orphan_cause(
            end=end, terminal=here, words=cause.read_record(directory, cause.LAST_WORDS, run=run), facts=facts,
            boot=cause.boot_time(), look=lambda seen: cause.look_host(seen, journal=deep),
            tail=run_log_tail(directory, data, 12).splitlines(),
            launcher_lines=launcher_lines((facts or {}).get("pid") or data.get("pid"),
                                          since=(facts or {}).get("started")),
            free=free, run=run, first_seen=first_seen, life=life_signs(facts, directory, deep))
    except Exception as exc:  # noqa: BLE001 - a listing never fails for it: the general reason is said
        LOG.warning("session", f"{display(name, data)}: why its supervisor ended could not be told", exc)
        return shown_cause(kept) if kept else None
    found["first_seen"] = first_seen
    changed = not kept or found["cause"] != kept.get("cause") or found["evidence"] != kept.get("evidence")
    cause.write_record(directory, cause.ORPHAN_CAUSE, {**found, "checked": time.time()})
    if changed:
        LOG.error("session", f"{display(name, data)} runs on without its supervisor: {found['words']} - "
                             f"{found['evidence']} ({cause.orphan_when(found)})")
    return shown_cause(found)


def life_signs(facts, directory, deep=False):
    """What the run's life signs prove of how its supervisor ended (lifesigns.diagnose): its crash.log, its heartbeat
    and sandbox-ai's own kills always (files: cheap), the journals and a Mac's logs only when DEEP (`sandbox-ai why`)
    and not with SANDBOX_AI_WHY_NO_HOST_CHECKS=1 (the tests). None without the run's facts."""
    if not isinstance(facts, dict):
        return None
    checks = deep and os.environ.get("SANDBOX_AI_WHY_NO_HOST_CHECKS") != "1"
    with contextlib.suppress(Exception):  # noqa: BLE001 - the cause is told without them
        return starts().module("lifesigns").diagnose(facts, directory, platform=None if checks else "files")
    return None


def shown_cause(found):
    """The kept orphan cause FOUND as it is said (list --json, why): without when it was looked at last."""
    return {key: value for key, value in found.items() if key != "checked"}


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
        return task_words(data["agent"], data["agent_args"])
    base = list(data["agent_args"]) or list(config_args)
    # (-z TASK and --oneshot=TASK alike: what an option is named counts, with or without its value in one word)
    named = {arg.split("=", 1)[0] if arg.startswith("-") else arg for arg in base}
    one_shot = base[:1] in (["exec"], ["e"]) if data["agent"] == "codex" else \
        bool((ONE_SHOT_ARGS | ONE_SHOT_OPTIONS.get(data["agent"], set())) & named)
    if one_shot:
        return CONTINUE_ARGS[data["agent"]]
    return leading_options(data["agent"], base) + CONTINUE_ARGS[data["agent"]]


# The agents whose first task is a bare word (OpenCode's: --prompt's value) that their CLI reads as options when it
# starts with "-" (commander, clap, yargs): presets.prompt_args puts a space first since 0.2.86.
DASH_TASK_AGENTS = ("claude", "codex", "opencode", "opencode2")


def not_an_option(arg):
    """ARG starts with "-" but can be no option: its name (before "=") holds a space or a line break - a task such
    as "- fix the login" or "-fix it", kept bare by a start before 0.2.86."""
    return arg.startswith("-") and arg != "-" and re.search(r"\s", arg.split("=", 1)[0]) is not None


def task_words(agent, args):
    """ARGS with every word that is a task, not an option (not_an_option), given a space first for the agents that
    would read it as their options (DASH_TASK_AGENTS); up to a `--`, after which nothing is an option."""
    if agent not in DASH_TASK_AGENTS:
        return list(args)
    end = args.index("--") if "--" in args else len(args)
    return [" " + arg if index < end and not_an_option(arg) else arg for index, arg in enumerate(args)]


def leading_options(agent, args):
    """The options at the start of ARGS with their values, up to the first prompt or subcommand.
    Conversation-selecting options are dropped; an unknown option right before a positional
    argument is dropped too, since that argument may have been its value."""
    kept, index = [], 0
    values, sessions, prompts = VALUE_OPTIONS[agent], SESSION_OPTIONS[agent], PROMPT_OPTIONS.get(agent, set())
    while index < len(args):
        arg = args[index]
        if arg == "--" or not arg.startswith("-") or arg == "-" or not_an_option(arg):
            break  # (a task kept bare by an older start, "-fix it": never an unknown switch kept before --continue)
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
    import socket
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        if not procinfo().HAS_O_PATH:  # (no O_PATH, no /proc/self/fd - macOS: looked at, then connected to by name)
            info = os.lstat(socket_path)
            if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid():
                return False
            client.settimeout(2)
            client.connect(os.fspath(socket_path))
            return True
        fd = procinfo().open_path(socket_path, os.O_NOFOLLOW)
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


# launcher().machine_record and AUTH_TARGETS, without loading the launcher for them (a test keeps both the same): `session
# status NAME` - the app asks it before a start - loaded the launcher and runtime.py for them (~45 ms, ~12 MiB).
MACHINE_SIDE_ENV = "SANDBOX_AI_MACHINE_SIDE"
_auth_targets = {}


def machine_record(record):
    """A run (its run.json or session.json RECORD) whose sockets are in podman machine's VM (launcher.machine_record)."""
    if _launcher is not None:
        return _launcher.machine_record(record)
    return (sys.platform == "darwin" or os.environ.get(MACHINE_SIDE_ENV) == "1") and isinstance(record, dict) and \
        record.get("backend") == "podman" and not record.get("podman_url")


def auth_target(agent):
    """The HOME path of AGENT's login file (agent_sandbox.AUTH_TARGETS), or None: the launcher's once it is loaded,
    else its table read from the launcher's source (agent_sandbox.py, the small file: a literal there)."""
    if _launcher is not None:
        return _launcher.AUTH_TARGETS.get(agent)
    if "table" not in _auth_targets:
        import ast
        table = None
        with contextlib.suppress(OSError, ValueError, SyntaxError, MemoryError, RecursionError):
            source = (HERE / "agent_sandbox.py").read_text()
            start = source.index("\nAUTH_TARGETS = {") + len("\nAUTH_TARGETS = ")
            table = ast.literal_eval(source[start:source.index("\n# ", start)])
        _auth_targets["table"] = table if isinstance(table, dict) else None
    if _auth_targets["table"] is None:
        return launcher().AUTH_TARGETS.get(agent)
    return _auth_targets["table"].get(agent)


def terminal_listening(name, data):
    """The session's terminal relay still accepts connections (the sandbox runs)."""
    if machine_record(data):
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
                "podman_url": a.podman_url, "cwd": os.getcwd(), "created": now(), "volume_id": volume_id(),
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


def prune(name, locked=False, data=None):
    """Remove the session NAME if it has ended and does not keep its HOME (its history stays); True if
    removed. Under the session's lock (LOCKED: the caller holds it): a session being started (saved, no
    supervisor yet) holds it and looks stopped, so it is left alone, never removed under its starting
    supervisor. DATA: its session.json as the caller just read it (a listing: read once per look, not twice), for the
    first look without the lock; what is removed is read again under it."""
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
        if data is None:
            data = load(name)
        else:  # (as load() takes it: a session's id, a record of its shape)
            session_dir(name)
            if not isinstance(data, dict) or shape_problem(data):
                return False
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
    import tempfile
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


START_DONE = "start-done"  # in a session's folder: its terminal was ready - its start is over (agent_sandbox.START_DONE)


def start_done(directory):
    """The start of the session in DIRECTORY is over: its terminal is ready. What its supervisor says after that (a
    podman error hours into the run, a full disk at the end) is no failure of the start: its message is taken
    back, and the supervisor writes none (agent_sandbox.note_start_error)."""
    directory = Path(directory)
    (directory / START_ERROR).unlink(missing_ok=True)
    with contextlib.suppress(OSError):
        fd = os.open(directory / START_DONE, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        os.close(fd)


def start_error(directory):
    """The message that ended the last start of the session in DIRECTORY (START_ERROR, written by its supervisor
    before it said it), printable, without a traceback; None when there is none - or when its start is over
    (start_done): then a message in the file belongs to an exception of the run, not of its start."""
    if (Path(directory) / START_DONE).exists():
        return None
    try:
        text = (Path(directory) / START_ERROR).read_text(errors="replace")[:20000]
    except OSError:
        return None
    l = launcher()
    text = progress_module().scrub(text)  # (never a credential: what the start's live lines mask, progress.shown)
    text = "\n".join(l.without_traceback(l.printable(text).strip().splitlines())).strip()
    return text or None


FAILURE_WARNINGS = 5  # warnings a failed start's message shows at most (the rest: "+N more warnings in the log")
FAILURE_HEAD = "Session failed to start"
# What a start's log holds that has nothing to do with its failing (a failed start's message leaves it to the log):
# the notes, the privacy listings, the Git logins, a workspace that exists - and the progress lines.
NOT_THE_FAILURE = ("privacy:", "git-logins:", "note:", "hint:", "debug:", "warning: workspace exists already",
                   "starting the sandbox", "approved ", "prepared", "ready in ")
LOOKS_LIKE_AN_ERROR = re.compile(r"\b(?:errors?|fail(?:s|ed|ure)?|refus(?:e|es|ed)|cannot|can't|could not|denied|"
                                 r"no such|not found|invalid|fatal|unable|panic|timed out|killed)\b|"
                                 r"^[A-Za-z_.]*(?:Error|Exception):", re.IGNORECASE)


def failure_text(line):
    """A line of a start's log without the launcher's own prefix ("agent-sandbox: ", "sandbox-ai: ")."""
    for prefix in ("agent-sandbox: ", "sandbox-ai: "):
        if line.startswith(prefix):
            return line[len(prefix):].strip()
    return line.strip()


def failure_warnings(lines):
    """(shown, skipped): the warnings among LINES that matter for a failed start - each once, short, FAILURE_WARNINGS
    at most; the notes and listings of the start (NOT_THE_FAILURE) are none."""
    found = []
    for line in lines:
        text = printable(failure_text(line))  # (it may quote anyone's name: no escape reaches a terminal)
        if text.startswith("warning:") and not text.startswith(NOT_THE_FAILURE):
            text = "warning: " + text[len("warning:"):].strip()[:200]
            if text not in found:
                found.append(text)
    return found[:FAILURE_WARNINGS], max(0, len(found) - FAILURE_WARNINGS)


def failed_start(directory, status, follow=None, said=False):
    """What a start that failed says, short: the cause first (Session failed to start: CAUSE - what its supervisor
    wrote to START_ERROR, else the line of its start's output that looks most like an error), Podman's own words that
    belong to it, then the warnings of this start (failure_warnings), at last the log. The notes, the privacy
    listings and the progress of the start are in the log, not here. FOLLOW: the size of supervisor.log before the
    start (without it the end of the whole log). SAID: the "agent-sandbox:" lines (whole, as the log has them) that
    wait_ready really said as it went on - exactly those are left out here, every other follows (a warning written
    just before the failure, a line cut short, one it had not read yet)."""
    try:
        with open(directory / "supervisor.log", "rb") as log:
            log.seek(follow or 0)
            text = log.read().decode(errors="replace")
    except OSError:
        text = ""
    # Never a credential (a registry's or proxy's URL with its password): masked as the live lines are
    # (progress.shown), the lines said compared masked too.
    scrub = progress_module().scrub
    text = scrub(text)
    log_line = f"Log: {directory / 'supervisor.log'}"
    cause = start_error(directory) if status != 0 else None
    lines = launcher().without_traceback(text.splitlines())  # (the whole traceback is in launcher.log)
    if lines != text.splitlines():
        LOG.info("session", f"{Path(directory).name}: its start's output held a traceback: {LOG.tail(text[-3000:])}")
    said = {scrub(line) for line in said or ()}  # (the lines said whole as it went on, warnings too, are above already)
    unsaid = {line for line in lines if line not in said}
    warnings, skipped = failure_warnings([line for line in lines if line in unsaid])
    more = f"+{skipped} more warnings in the log" if skipped else None
    if cause:
        known = {line.strip() for line in cause.splitlines()} | {f"agent-sandbox: {line.strip()}"
                                                                  for line in cause.splitlines()}
        lines = [line for line in lines if line.strip() and line.strip() not in known]
    lines = [line for line in lines if line in unsaid]
    text = launcher().printable("\n".join(lines)[-3000:]).strip()
    tail = [*warnings, *([more] if more else []), log_line]
    if cause:
        # Podman's own words (and its programs') that belong to the cause, right after it; never what the cause says
        # again (the firewall's message is in it already), never the launcher's notes and warnings (they are below or
        # in the log).
        words = []
        for line in text.splitlines():
            if line.startswith(("agent-sandbox: ", "sandbox-ai: ", "sandbox-ai ")) or line.startswith(NOT_THE_FAILURE) \
                    or not line.strip() or line.strip() in cause or line in words:
                continue
            words.append(line)
        words = ([line for line in words if LOOKS_LIKE_AN_ERROR.search(line)] or words)[-3:]
        cause = cause.replace("its reason is above", "its words below")
        return "\n".join([f"{FAILURE_HEAD}: {cause}", *(["Podman said:", *words] if words else []), *tail])
    head = f"{FAILURE_HEAD} ({ended_how(status)})"
    if status == 0:
        # Not a failure of the start: the sandbox ran and ended well before its terminal was there - its agent ended
        # at once (and its shell window with it). The guard's record says the agent's own status, where it has one.
        ended = ended_record(directory / "tmux" / "ended") or {}
        what = (f"the agent exited with status {ended['status']} after {ended['seconds']} s"
                if ended.get("status") is not None and ended.get("seconds") is not None else "the agent ended at once")
        head = (f"Session ended at once, before its terminal was ready: {what}, and its sandbox with it (status 0); "
                f"its log: {directory / 'supervisor.log'}")
        return f"{head}\nIts last output:\n{text}" if text else f"{head}; what it said is above"
    candidates = [line for line in text.splitlines()
                  if line.strip() and not failure_text(line).startswith(NOT_THE_FAILURE)
                  and not failure_text(line).startswith("warning:")]
    errors = [line for line in candidates if LOOKS_LIKE_AN_ERROR.search(line)]
    chosen = (errors or candidates)[-5:]
    if chosen:
        # (the last line that looks like an error first: a program's last word is its reason)
        chosen = [chosen[-1], *chosen[:-1]]
        return "\n".join([f"{head}: {chosen[0]}", *chosen[1:], *tail])
    return "\n".join([f"{head}; what it said is above", *tail])


def split_failure(text):
    """The parts of a failed start's message (failed_start), for a window: {"error": its first line, "more": the lines
    that go with it (the cause's own, Podman's words), "warnings": [text, ...], "skipped": N more warnings, "log":
    the log's path}; None for a text that is not one."""
    lines = str(text).strip().splitlines()
    if not lines or not lines[0].startswith(FAILURE_HEAD):
        return None
    parts = {"error": lines[0], "more": [], "warnings": [], "skipped": 0, "log": ""}
    for line in lines[1:]:
        counted = re.fullmatch(r"\+(\d+) more warnings in the log", line)
        if line.startswith("warning: "):
            parts["warnings"].append(line[len("warning: "):])
        elif counted:
            parts["skipped"] = int(counted.group(1))
        elif line.startswith("Log: "):
            parts["log"] = line[len("Log: "):]
        else:
            parts["more"].append(line)
    parts["more"] = "\n".join(parts["more"])
    return parts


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
    relayed = set()  # the lines relay() really said, whole (failed_start leaves out exactly those)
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
                if said == progress_module().shown(text[len("agent-sandbox: "):], 1 << 20):  # (a line cut by shown,
                    relayed.add(text)  # its escapes counted, is not said whole: the message of a failure has it)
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
                                            said=relayed if told is not None and bar is None else None))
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


def clear_stale_pod(name, data, earlier=True):
    """Remove the pod a stopped session left behind when its supervisor died without cleanup
    (crash, kill -9, host reboot); otherwise the restart fails because the pod name is taken.
    EARLIER false: the pod of the run just killed (stop_locked), said so.

    Only a pod labelled with this session's directory is removed: a session of the same
    name under another XDG_STATE_HOME may still be running in it."""
    a = parsed(data)
    if a.backend != "podman":
        return
    if launcher().remove_stale_pod(a, data["pod"], (session_dir(name) / "tmux").resolve(), False):  # (not reused)
        print(f"agent-sandbox: removed pod {data['pod']} " + (f"left behind by an earlier run of session {name}"
                                                             if earlier else "of the killed run"), file=sys.stderr)


def logout_note(backend="podman"):
    """Why a start made over SSH would end with its login (endcause.logout_ends_sandboxes: linger is off), else None."""
    with contextlib.suppress(Exception):  # noqa: BLE001 - a note, never a reason for a start to fail
        return starts().module("endcause").logout_ends_sandboxes(backend=backend)
    return None


LINGER_SAID = "linger-said"  # in the state root: the logout note was said (once: say_logout_note)


def say_logout_note(backend="podman"):
    """Say once (LINGER_SAID) that a logout would end this host's sessions (logout_note: linger is off, and the start
    came over SSH or from the desktop app), with its fix offered on a terminal: loginctl enable-linger (your own
    user's: no root on most systems). Never raises."""
    note = logout_note(backend)
    if not note:
        return
    marker = starts().state_root() / LINGER_SAID
    try:
        if marker.exists():
            return
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(time.strftime("%Y-%m-%dT%H:%M:%SZ\n", time.gmtime()))
    except OSError as exc:
        LOG.debug("session", "the logout note is said again next time (its mark could not be written)", exc)
    print(f"agent-sandbox: warning: {note}", file=sys.stderr)
    with contextlib.suppress(Exception):  # noqa: BLE001 - an offer, never a reason for a start to fail
        launcher().FIXES.step_offered("keep your user session, and its sandboxes, when you log out",
                                      ["loginctl", "enable-linger"])


def start_supervisor(name, data, run, cmd, env, log):
    """Start the session NAME's supervisor CMD (its run RUN) with ENV, its output to LOG (supervisor.log, open), in a
    session of its own (closing the terminal does not end it) and - where a systemd manager answers - in a scope unit
    of its own (liveness.unit_manager: sandbox-ai-supervisor-RUN.scope, recorded in DATA "unit"), so that the end of
    the unit it was started from (the app's, a terminal window's, an SSH login's, the web service's) does not end
    it. Where that scope cannot be made it is started as before, and nothing is said. (process, where its words
    begin in LOG: wait_ready's FOLLOW)."""
    live = liveness()
    data.pop("unit", None)
    data.pop("unit_manager", None)
    if live.host_platform().startswith("linux"):
        starter = starts().module("endcause").own_cgroup()  # (the cgroup of what started it: its run's facts)
        env = {**env, **({live.STARTER_ENV: starter} if starter else {})}
    manager = live.unit_manager(env)
    unit = live.supervisor_unit(run) if manager and live.scope_works(manager) else None
    follow = log.tell()  # what the supervisor says from here on is said in this terminal too (wait_ready)
    if unit is not None:
        scoped = [*live.scope_prefix(run, manager, f"sandbox-ai session {name} (run {run})"), *cmd]
        process = subprocess.Popen(scoped, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True,
                                   cwd=data["cwd"], env={**env, live.UNIT_ENV: unit})
        if live.scope_started(process, scoped, log.name, follow):
            data.update(unit=unit, unit_manager=manager)
            return process, follow
        LOG.info("session", f"{name}: its supervisor's own unit {unit} could not be made (supervisor.log says why): "
                            "started as before")
        follow = log.tell()
    process = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True,
                               cwd=data["cwd"], env=env)
    return process, follow


def launch_env(directory, event, data, extra=()):
    """The environment of a start's supervisor (launch): where it writes what ended a failed start and its log, that
    it is a restart, and what its resume released again (keep.again_at_resume, never saved): the words EXTRA (net
    show names their source "again", the app says where to untick them) and the agent's names among them (DATA's
    "again_approved", taken out: resolved public only, r4 M2)."""
    again_approved = data.pop("again_approved", None)
    return {**os.environ, "SANDBOX_AI_START_ERROR": str(directory / START_ERROR),
            **({"SANDBOX_AI_AGAIN_APPROVED": json.dumps(again_approved)} if again_approved else {}),
            **({"SANDBOX_AI_AGAIN_WORDS": json.dumps([str(word) for word in extra])} if extra else {}),
            **({"SANDBOX_AI_RESUMED_START": "1"} if event != "start" else {}),
            "SANDBOX_AI_SUPERVISOR_LOG": str(directory / "supervisor.log")}


def launch(name, data, agent_args, a=None, event="rebirth", extra=(), last_config=False, kept=()):
    """Start the session's supervisor. A: the merged launcher arguments if the caller has them. EVENT: what the
    history notes (start, rebirth). EXTRA: launcher options of this run alone (released again at a resume: never
    saved into the session's options). LAST_CONFIG (resume --last-config): this run starts with the project file as
    its last start read it (agent_sandbox.last_project_config), never saved. KEPT: --take-kept or --no-take-kept
    (what you kept 'always' in the project file, taken in for this run or not), never saved."""
    import secrets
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
    env = launch_env(directory, event, data, extra)
    cmd = [sys.executable, "-I", str(launcher().launcher_script()), data["agent"], *run_options(data), *extra, *kept,
           # a restart goes on with the conversation: --prompt (the first prompt of the start) is not given again
           *(["--no-first-prompt"] if event != "start" else []),
           *(["--last-config"] if last_config else []),
           *state_dir_args(name, data),
           "--tmux-socket-dir", str(directory / "tmux"),
           "--pod-name", data["pod"], "--start-id", name, *(["--", *agent_args] if agent_args else [])]
    launcher().FIXES.canary_keep(directory)  # (a canary's pause nobody answered: its mark outlives this file)
    (directory / "paused").unlink(missing_ok=True)
    (directory / "exit.json").unlink(missing_ok=True)
    # A gone supervisor's records of the run before: written once (O_EXCL), the first of a session's directory
    # kept every later run's from being written at all (hotfix 0.2.90)
    (directory / liveness().SUPERVISOR_END).unlink(missing_ok=True)
    (directory / starts().module("endcause").ORPHAN_CAUSE).unlink(missing_ok=True)
    (directory / START_ERROR).unlink(missing_ok=True)  # what ended its last start (failed_start)
    (directory / START_DONE).unlink(missing_ok=True)  # (this start is not over yet)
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
        # The message that ends a failed start is written whole to START_ERROR too (agent_sandbox.note_start_error):
        # said as one block, its cause first (failed_start).
        process, follow = start_supervisor(name, data, run, cmd, env, log)
    LOG.info("session", f"{display(name, data)}: {event}: its supervisor runs as PID {process.pid} (run {run}, pod "
                        f"{data['pod']}" + (f", unit {data['unit']}" if data.get("unit") else "") +
                        f"); its output: {directory / 'supervisor.log'}")
    LOG.debug("session", f"the supervisor's command: {LOG.command_line(cmd)}")
    data.update(pid=process.pid, pid_start=launcher().process_start(process.pid, PROC), started=now(),
                pid_ns=liveness().pid_namespace(),  # only a process in this PID namespace judges it by its PID
                # where this run's output begins in supervisor.log (run_log_tail: an earlier run's lines are not its)
                supervisor_log_from={"run": run, "offset": follow})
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
    start_done(directory)  # (from here on a message of its supervisor is no failure of the start: why, failed_start)
    LOG.info("session", f"{shown}: its terminal is ready after {time.monotonic() - begun:.1f} s")
    say_logout_note(data.get("backend") or "podman")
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
        # What its run released for the run, kept with the session now: a pod stopped below takes its folder (R2-1).
        with contextlib.suppress(Exception):  # noqa: BLE001 - the cut or the stop goes first, whatever this does
            starts().keep_module().remember_left(directory)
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
    # Looked at again right before it is written: a resume launched the next run meanwhile (and cleared the records
    # of this one) - this run's record would be taken for the next one's; a stop's record of this run wins over it
    # (liveness.record_supervisor_end; not under the session's lock: the start that watches it may hold it).
    with contextlib.suppress(OSError, ValueError):
        if load(name).get("run") != run:
            return None
    live.record_supervisor_end(session_dir(name), why, "terminal", run=run, status=status, pod=pod, cut=cut,
                               cut_error=None if cut else error)
    state = (f"its network is cut (kill switch {cut}): nothing leaves it" if cut else
             f"its network could not be cut ({error}), so its pod was stopped" if stopped else
             f"its network could not be cut ({error}) and its pod could not be stopped - the disk is full (Podman "
             "cannot write its state): free space first (sandbox-ai gc --check shows what can be freed)"
             if live.disk_full(said) else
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
