# Part 23 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part), after the part
# before it, so that the names are the ones of runtime.py - and for the entry points of the sandbox's tmux windows
# (WINDOW_ENTRIES there: the agent's confinement, the shell window's exclusive terminal, the agent's exit and the
# session's end) right after part 0 alone, without the 2 MB of the other parts: in a sandbox each part is compiled from
# its source at every start (part_code), and these run at every agent's start and end. So it needs nothing of parts 1
# to 22 at load time and nothing of them in what those entry points call. Landlock is here for the agent's
# confinement, and `--untrusted` (a command of the sandbox confined by it, UNTRUSTED_ENTRIES of runtime.py) runs from
# part 0 and this part alone as well. (Moved out of parts 4 and 15 in 0.2.92, nothing changed.)

printable_text = AGENT_HELPERS.printable_text  # (part 4 has it too: the windows' entry points run without part 4)

# --- Landlock (the agent's confinement and `--untrusted`, both here) --------------------------------------------------

LANDLOCK_CREATE_RULESET, LANDLOCK_ADD_RULE, LANDLOCK_RESTRICT_SELF = 444, 445, 446  # (the same on every architecture)
LL_FS_EXECUTE, LL_FS_WRITE_FILE, LL_FS_READ_FILE, LL_FS_READ_DIR = 1 << 0, 1 << 1, 1 << 2, 1 << 3
LL_FS_REFER, LL_FS_TRUNCATE, LL_FS_IOCTL_DEV = 1 << 13, 1 << 14, 1 << 15
# The right to resolve a Unix socket's path for connecting or sending to it. Asked of the kernel itself
# (landlock_supported): the ABI version that brought it is not relied on.
LL_FS_RESOLVE_UNIX = 1 << 16
LL_FS_V1 = (1 << 13) - 1  # execute ... make_sym
LL_SCOPE_ABSTRACT_UNIX, LL_SCOPE_SIGNAL = 1 << 0, 1 << 1
# A folder on the way to a protected one (HOME, a folder above it, ~/.config ...) is listed, never what lies below its
# entries: the size of the trees beside the way does not count. Of one such folder at most UNTRUSTED_SIBLINGS entries
# are named (dot entries first, then folders, then the rest, by name) and at most UNTRUSTED_LISTED are read at all;
# what is left out gets no rule - no access (never more) - and is said.
UNTRUSTED_SIBLINGS = 10000
UNTRUSTED_LISTED = 100000


def landlock_supported(libc=None):
    """{"abi", "fs" (the access rights this kernel handles), "unix" (a Unix socket's path is one of them), "scope"
    (the scopes it has)}; an OSError when the kernel has no Landlock, or it is switched off."""
    libc = libc or ctypes.CDLL(None, use_errno=True)
    abi = libc.syscall(LANDLOCK_CREATE_RULESET, None, ctypes.c_size_t(0), 1)
    if abi < 1:
        error = ctypes.get_errno()
        raise OSError(error, f"this kernel has no Landlock ({os.strerror(error)})")
    handled = LL_FS_V1 | (LL_FS_REFER if abi >= 2 else 0) | (LL_FS_TRUNCATE if abi >= 3 else 0) | \
        (LL_FS_IOCTL_DEV if abi >= 5 else 0)
    unix = False
    if abi >= 6:  # asked: a ruleset that handles the right is made, or refused with EINVAL
        attr = struct.pack("QQQ", handled | LL_FS_RESOLVE_UNIX, 0, 0)
        probe = libc.syscall(LANDLOCK_CREATE_RULESET, ctypes.c_char_p(attr), ctypes.c_size_t(len(attr)), 0)
        if probe >= 0:
            os.close(probe)
            unix = True
    return {"abi": abi, "fs": handled | (LL_FS_RESOLVE_UNIX if unix else 0), "unix": unix,
            "scope": (LL_SCOPE_ABSTRACT_UNIX | LL_SCOPE_SIGNAL) if abi >= 6 else 0}


def untrusted_paths(protected, root="/", limit=UNTRUSTED_SIBLINGS, listed=UNTRUSTED_LISTED):
    """(paths, cut): the largest subtrees below ROOT that hold none of PROTECTED - every entry of ROOT and of each
    folder on the way to a protected path, but those - and {folder: entries of it left out, -1 when more than LISTED}.
    Landlock has no "all but": what is not named has no access. Only the folders on the way are listed, never what lies
    below their other entries; the way itself is known, not searched for. Of one folder at most LIMIT entries are
    named (dot entries, then folders, then the rest, by name), of LISTED read: the rest has no access. A link is never
    named nor followed (its target has its own place in the tree: one put where an entry is allowed gives nothing
    away)."""
    root = os.path.normpath(root)
    ancestors = set()
    for path in protected:
        while path not in ("/", ""):
            path = os.path.dirname(path)
            ancestors.add(path)

    def guarded(path):
        return any(path == item or path.startswith(item.rstrip("/") + "/") for item in protected)
    found, cut = [], {}
    pending = [] if guarded(root) else [root]
    while pending:
        directory = pending.pop()
        for path in ancestors:  # the way down: taken whether or not its folder is among the entries named
            if path != directory and os.path.dirname(path) == directory and not guarded(path):
                with contextlib.suppress(OSError):
                    if stat.S_ISDIR(os.lstat(path).st_mode):  # (a link on the way: neither named nor followed)
                        pending.append(path)
        entries, more, read = [], False, 0
        try:
            with os.scandir(directory) as listing:
                for entry in listing:
                    read += 1
                    if read > listed:  # (every entry read counts: links and the protected too)
                        more = True
                        break
                    if entry.path in ancestors or entry.path in protected:
                        continue
                    with contextlib.suppress(OSError):
                        if not entry.is_symlink():
                            entries.append((not entry.name.startswith("."), not entry.is_dir(follow_symlinks=False),
                                            entry.name, entry.path))
        except OSError:
            continue
        entries.sort()
        found.extend(entry[3] for entry in entries[:limit])
        if more or len(entries) > limit:
            cut[directory] = -1 if more else len(entries) - limit
    return sorted(found), cut


def landlock_restrict(read, write, support=None, libc=None, only=None, scope=True):
    """Restrict this process and everything it starts, for good: the paths READ to read and execute, the paths WRITE to
    change as well; nothing else of the file system; SUPPORT's scopes. ONLY: of the access rights the kernel handles
    just these (the rest is not restricted at all: agent_window_confine); SCOPE false: none of the scopes (signals,
    abstract sockets) but the ptrace scope every domain has. An OSError when the kernel refuses any step (then nothing
    may be run as if confined)."""
    libc = libc or ctypes.CDLL(None, use_errno=True)
    support = support or landlock_supported(libc)
    handled = support["fs"] if only is None else support["fs"] & only
    scopes = support["scope"] if scope else 0

    def call(number, *arguments):
        result = libc.syscall(number, *arguments)
        if result < 0:
            error = ctypes.get_errno()
            raise OSError(error, f"Landlock: {os.strerror(error)}")
        return result
    attr = struct.pack("QQQ", handled, 0, scopes)
    # (a kernel before the scopes knows only the first two fields: the size says how much is given)
    size = len(attr) if scopes else 8
    ruleset = call(LANDLOCK_CREATE_RULESET, ctypes.c_char_p(attr), ctypes.c_size_t(size), 0)
    try:
        reading = handled & (LL_FS_EXECUTE | LL_FS_READ_FILE | LL_FS_READ_DIR | LL_FS_RESOLVE_UNIX)
        of_files = handled & (LL_FS_EXECUTE | LL_FS_WRITE_FILE | LL_FS_READ_FILE | LL_FS_TRUNCATE | LL_FS_IOCTL_DEV
                              | LL_FS_RESOLVE_UNIX)
        for paths, access in ((read, reading), (write, handled)):
            for path in paths:
                try:
                    fd = os.open(path, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
                except OSError:
                    continue  # (gone meanwhile, or not there in this sandbox: no rule, no access)
                try:
                    allowed = access if stat.S_ISDIR(os.fstat(fd).st_mode) else access & of_files
                    if allowed:
                        rule = struct.pack("=Qi", allowed, fd)
                        call(LANDLOCK_ADD_RULE, ruleset, 1, ctypes.c_char_p(rule), 0)  # 1: a path beneath
                finally:
                    os.close(fd)
        if libc.prctl(38, 1, 0, 0, 0) != 0:  # PR_SET_NO_NEW_PRIVS: Landlock asks for it
            error = ctypes.get_errno()
            raise OSError(error, f"no_new_privs: {os.strerror(error)}")
        call(LANDLOCK_RESTRICT_SELF, ruleset, 0)
    finally:
        os.close(ruleset)
    return support


# --- the session's end, for the host (the guard and the agent's window) ---------------------------------------

# A session's end, for the host (in TMUX_DIR, the session's tmux/ folder there): AGENT_EXIT, written by the agent's
# tmux window when the agent exits ("STATUS SECONDS-SINCE-THE-EPOCH"), and TMUX_ENDED, written by the guard once the
# tmux session is gone ({"status": the agent's exit status or null, "seconds": how long the agent ran or null}).
# Written inside the sandbox: the host reads them as the sandbox's word (sessions.tmux_ended), never as more.
AGENT_EXIT = f"{TMUX_DIR}/agent-exit"
TMUX_ENDED = f"{TMUX_DIR}/ended"
RECORD_END = "--internal-record-end"
AGENT_EXIT_ARG = "--internal-agent-exit"
AGENT_EXIT_FORM = LazyRegex(rb"([0-9]{1,10}) ([0-9]{1,12})[ \t\r\n]*")
AGENT_EXIT_LIMIT = 64  # bytes of the agent's exit file read


def read_agent_exit(path):
    """(status, seconds since the epoch) of the agent's exit file PATH, or None. The folder is the agent's to write
    (security check 2026-12-13, R2): a named pipe there is not opened for reading (the guard waited for a writer for ever
    and the sandbox never ended: O_NONBLOCK, regular files only), a link is not followed, at most AGENT_EXIT_LIMIT bytes
    are read, and only "NUMBER NUMBER" counts. What it says is still the agent's word: any status can be written there."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0))
    except (OSError, ValueError):
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        data = os.read(fd, AGENT_EXIT_LIMIT + 1)
    except OSError:
        return None
    finally:
        os.close(fd)
    found = AGENT_EXIT_FORM.fullmatch(data) if len(data) <= AGENT_EXIT_LIMIT else None
    return (int(found.group(1)), int(found.group(2))) if found else None


def replace_file(path, content):
    """CONTENT (text) as the file PATH, whatever the agent left there (a named pipe, a file it holds open, a link): written
    to a file of its own made here (O_EXCL, never opened by name twice) and renamed over PATH, which a rename replaces
    without opening it. False when that cannot be (a folder there)."""
    directory = os.path.dirname(path) or "."
    for number in range(100):
        temporary = os.path.join(directory, f".{os.path.basename(path)}.{os.getpid()}.{number}.{os.urandom(4).hex()}")
        try:
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            break
        except FileExistsError:
            continue
        except OSError:
            return False
    else:
        return False
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(content)
        os.replace(temporary, path)
        return True
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        return False


def write_agent_exit(status, at, path=AGENT_EXIT):
    """--internal-agent-exit STATUS AT [PATH]: the agent's window says how the agent ended (read_agent_exit reads it) - by
    replace_file, so that a named pipe left there by the agent does not hold the window's script for ever."""
    if not re.fullmatch(r"[0-9]{1,10}", str(status)) or not re.fullmatch(r"[0-9]{1,12}", str(at)):
        return 2
    return 0 if replace_file(path, f"{status} {at}") else 1


def record_end(begun, exit_path=AGENT_EXIT, ended_path=TMUX_ENDED, out=None):
    """--internal-record-end BEGUN [EXIT [ENDED]]: the guard's account of the end for the host - the agent's exit status and
    how long it ran (read_agent_exit; BEGUN: when the session began, seconds since the epoch) - written as TMUX_ENDED
    (replace_file) and printed as "STATUS SECONDS" ("null null" without one) for the guard's note."""
    found = read_agent_exit(exit_path) if re.fullmatch(r"[0-9]{1,12}", str(begun)) else None
    status, seconds = (found[0], found[1] - int(begun)) if found and found[1] >= int(begun) else (None, None)
    document = json.dumps({"status": status, "seconds": seconds}) + "\n"
    replace_file(ended_path, document)
    print(f"{'null' if status is None else status} {'null' if seconds is None else seconds}", file=out or sys.stdout)
    return 0


# --- the human's shell window: its terminal not the agent's to open ---------------------------------------------

EXCLUSIVE_TTY = "--internal-exclusive-tty"


def exclusive_shell():
    """The command line of the human's shell window when its pty is made exclusive (shells_exclusive): bash behind
    exclusive_window."""
    return shlex.join([*SUPERVISOR_PYTHON, "/sandbox/runtime.py", EXCLUSIVE_TTY, "--", "bash"])


def exclusive_window(arguments, execute=None, ioctl=fcntl.ioctl, out=None):
    """--internal-exclusive-tty [--] COMMAND ...: TIOCEXCL on the terminal this window runs on (standard input), then
    COMMAND in this process's place. Never a refusal to start: a window whose terminal cannot be made exclusive says so
    on it, and runs. 127 / 126 when COMMAND cannot be started, 2 for no command."""
    out = out or sys.stderr
    arguments = list(arguments)
    if arguments[:1] == ["--"]:
        arguments.pop(0)
    if not arguments:
        print(f"agent-sandbox: no command; usage: {EXCLUSIVE_TTY} [--] COMMAND [ARGUMENT]...", file=out)
        return 2
    try:
        tty = os.isatty(0)
    except OSError:
        tty = False
    if tty and not exclusive_tty(0, ioctl):
        print("agent-sandbox: this window's terminal could not be made exclusive: the agent may open it", file=out)
    try:
        (execute or os.execvp)(arguments[0], arguments)
    except OSError as exc:
        print(f"agent-sandbox: {printable_text(arguments[0], 200)}: {exc.strerror or exc}", file=out)
        return 127 if isinstance(exc, FileNotFoundError) else 126
    return 0


# --- the agent's window: the shell window beside it is not its to address (pentest PENT-06) -----------------------
#
# The agent's tmux window and the human's shell window are two windows of one tmux server, and the agent runs as the
# user of that server: `tmux send-keys -t sandbox:shell ...` typed commands into the human's shell. A second server
# would only move the socket - one user, one mount namespace, nothing in the sandbox can tell the agent's processes
# from the human's - but Landlock can, for the agent's program alone: the window's script runs it as
#
#     python3 -I -S /sandbox/runtime.py --internal-confine-agent -- COMMAND ...
#
# which restricts the process for good (and so the agent and all it starts) in one thing: it cannot resolve the path
# of the tmux server's socket (Landlock's right for a Unix socket's path, a recent Linux: ABI 9), nor link or move it out
# of its folder. Everything else is as before: no file, no other socket, no signal, no scope but the ptrace scope
# every Landlock domain has (it cannot read /proc/PID/{environ,fd,mem} of the human's shell, the server and the
# relays). The agent's `tmux` then finds no server of the sandbox: TMUX and TMUX_PANE are dropped and TMUX_TMPDIR names
# a folder of its own (its own tmux servers work, in /tmp), as the untrusted commands have it. The script around the
# agent (its end note, the exit file, a restart) and the relays' shells are not confined: they use the server.
# What holds, and what does not (review 0.2.80 B, security check 2026-12-13 F3/F4):
# - the tmux socket, the relays' sockets and /proc/PID/{fd,environ,mem} of the processes outside the agent's domain
#   (Landlock: tested on Linux 7.3 - a confined process gets EACCES on all of them; an unconfined one, one on a kernel
#   without the right, opens them). The relays are not dumpable as well (not_dumpable: no /proc/PID/fd of theirs for a
#   process of the same user, confined or not), so the pipes they hold to the supervisor are not written into.
# - the ptys: NOT covered by Landlock. Every pty of the sandbox is in one devpts instance with one user, so the agent can
#   open /dev/pts/N of the human's shells, read what is typed there and paint into it. TIOCEXCL (exclusive_tty) closes
#   a second open for a process without CAP_SYS_ADMIN - but the kernel applies it to the command's own open of
#   /dev/tty too (tested), so git's login prompt, sudo and a pinentry would fail in an exclusive shell. It is set on the
#   attach client's pty (tmux's client alone: every key passes through it) always, and on the shell window's and
#   `sandbox-ai shell`'s when SANDBOX_AI_EXCLUSIVE_SHELL=1 (--env of the start). Not built: a devpts instance of its own
#   for the agent's tree (a mount namespace made by a privileged helper before Firejail drops the capabilities, the
#   tmux server's windows for the human in the other instance) - it needs a live Podman or Bubblewrap to be tried.
# A kernel without the right (the macOS machine's, an older Linux) cannot do it: the agent starts as before and
# says so in its window. tmux in this terminal (no session; its socket in /tmp, where the agent makes sockets of its
# own after this) is left out for the same reason, and said.
AGENT_CONFINE = "--internal-confine-agent"
AGENT_TMUX_TMPDIR = "/tmp/.sandbox-ai-agent-tmux"
AGENT_UNIX_ONLY = LL_FS_RESOLVE_UNIX | LL_FS_REFER
AGENT_SCRATCH = ("/tmp", "/var/tmp", "/dev/shm")
TMUX_SOCKET_FOLDER = LazyRegex(r"tmux-[0-9]+")
AGENT_TMUX_DROPPED = ("TMUX", "TMUX_PANE")


def tmux_socket_of(environ):
    """The path of the tmux server's socket that ENVIRON (a window's) names - TMUX is "SOCKET,PID,SESSION" - or None."""
    path = str((environ or {}).get("TMUX") or "").split(",", 1)[0]
    return path if path.startswith("/") else None


def agent_hidden(environ):
    """(paths, why): what the agent's program may not resolve - the folder tmux-UID of the server's socket in ENVIRON
    (the real place, as Landlock holds places), else the socket, and the terminals' relays beside it - and why there is
    nothing to hide, where that is worth a word (a window without a tmux server: nothing, no word)."""
    socket_path = tmux_socket_of(environ)
    if not socket_path:
        return [], None
    real = os.path.realpath(socket_path)
    folder = os.path.dirname(real)
    hidden = folder if TMUX_SOCKET_FOLDER.fullmatch(os.path.basename(folder)) else real
    if any(hidden == path or hidden.startswith(path + "/") for path in AGENT_SCRATCH):
        return [], "tmux's socket lies where the agent makes sockets of its own (tmux in this terminal, no session)"
    # The terminals' relays (`sandbox-ai attach` and `shell`: RELAY_DIR and, before 0.1.117, two sockets of the folder
    # itself) take any process of the sandbox's connection and run its tmux client and its commands in the guard, outside
    # this confinement: a confined agent that asked the shell relay for `tmux send-keys -t sandbox:shell ...`, or typed
    # the tmux prefix into the attach relay, reached the shell window all the same (review 0.2.78 B). They are the
    # human's: the human's clients reach them from outside (the session's folder on the host).
    base = os.path.dirname(hidden)
    found = [hidden]
    for path in (f"{base}/relay", f"{base}/attach.sock", f"{base}/shell.sock", RELAY_DIR, ATTACH_SOCKET, SHELL_SOCKET):
        if os.path.lexists(path):
            real_path = os.path.realpath(path)
            if not any(real_path == item or real_path.startswith(item + "/") for item in found):
                found.append(real_path)
    return found, None


def agent_environment(environ):
    """ENVIRON for the confined agent: no TMUX, TMUX_PANE (the server it cannot reach), TMUX_TMPDIR a folder of its own
    (made here; dropped where it cannot be)."""
    kept = {name: value for name, value in environ.items() if name not in AGENT_TMUX_DROPPED}
    try:
        os.makedirs(AGENT_TMUX_TMPDIR, mode=0o700, exist_ok=True)
        kept["TMUX_TMPDIR"] = AGENT_TMUX_TMPDIR
    except OSError:
        kept.pop("TMUX_TMPDIR", None)
    return kept


def confined_agent(command):
    """COMMAND (the agent's program and its arguments) behind agent_window_confine, as a tmux window starts it."""
    return [*SUPERVISOR_PYTHON, "/sandbox/runtime.py", AGENT_CONFINE, "--", *command]


AGENT_FROM_CONFIG = "--from-config"


def confined_from_config(key):
    """The command KEY ("agent", or "companion:NAME") of the session's config (SESSION_CONFIG: the host writes it,
    read-only for the sandbox) behind agent_window_confine, as a tmux window starts it whose command line is longer
    than one tmux command carries (tmux_command)."""
    return [*SUPERVISOR_PYTHON, "/sandbox/runtime.py", AGENT_CONFINE, AGENT_FROM_CONFIG, str(SESSION_CONFIG), key]


def config_command(path, key):
    """The command KEY names in the session's config PATH: "agent" its command, "companion:NAME" that companion's
    (companion_tabs); ValueError (or OSError) when there is none."""
    with open(path, "rb") as stream:
        cfg = json.loads(stream.read(16 << 20))
    command = None
    if isinstance(cfg, dict) and key == "agent":
        command = cfg.get("command")
    elif isinstance(cfg, dict) and key.startswith("companion:"):
        command = next((item[1] for item in cfg.get("companion_tabs") or []
                        if isinstance(item, list) and len(item) == 2 and item[0] == key[len("companion:"):]), None)
    if not (isinstance(command, list) and command and all(isinstance(word, str) for word in command)):
        raise ValueError(f"the session's config {path} has no command {key}")
    return command


def agent_window_confine(arguments, environ=None, execute=None, out=None, libc=None):
    """--internal-confine-agent [--] COMMAND ... (or --from-config CONFIG KEY: config_command): COMMAND in this
    process's place, without a way to the tmux server's socket (above). A kernel that cannot, or a socket in the agent's scratch folders: COMMAND as it is, with one line
    on why; never a refusal to start. 127 / 126 when COMMAND cannot be started, 2 for no command."""
    environ = dict(os.environ if environ is None else environ)
    out = out or sys.stderr
    arguments = list(arguments)
    if arguments[:1] == ["--"]:
        arguments.pop(0)
    elif arguments[:1] == [AGENT_FROM_CONFIG] and len(arguments) == 3:  # (confined_from_config)
        try:
            arguments = config_command(arguments[1], arguments[2])
        except (OSError, ValueError, RecursionError) as exc:
            print(f"agent-sandbox: the agent's command was not found: {printable_text(str(exc), 300)}", file=out)
            return 2
    if not arguments:
        print("agent-sandbox: no command; usage: --internal-confine-agent [--] COMMAND [ARGUMENT]... or "
              f"{AGENT_FROM_CONFIG} CONFIG KEY", file=out)
        return 2
    hidden, why = agent_hidden(environ)
    try:
        if hidden:
            support = landlock_supported(libc)
            if not support["unix"]:
                raise OSError(0, f"this kernel's Landlock (ABI {support['abi']}) has no right for a Unix socket's path")
            paths, _ = untrusted_paths(set(hidden))
            landlock_restrict([], paths, support, libc, only=AGENT_UNIX_ONLY, scope=False)
            environ = agent_environment(environ)
            why = None
    except OSError as exc:
        why = str(exc.strerror or exc) if exc.errno else str(exc)
        # Unconfined, its tmux still names no server of the sandbox (security review 2026-12-21, G-01): a hint, not a
        # wall - the socket's path can be named - but a plain `tmux send-keys` no longer reaches the shell window.
        environ = agent_environment(environ)
    if why:
        print(f"agent-sandbox: the shell window can be addressed by the agent's tmux: {why}", file=out)
    try:
        (execute or os.execvpe)(arguments[0], arguments, environ)
    except OSError as exc:
        print(f"agent-sandbox: {printable_text(arguments[0], 200)}: {exc.strerror or exc}", file=out)
        return 127 if isinstance(exc, FileNotFoundError) else 126
    return 0


# --- untrusted: a command of the sandbox without the agent's own (security review SAI-18, SAI-21) -------------------
#
# The agent and every command it runs are one user in one sandbox: a test suite, a build script or a package's
# install script reads the agent's login (~/.codex/auth.json, ~/.claude), its transcripts and settings, the run's
# configuration, and reaches the agent's terminal (tmux), its hooks and its MCP relays as the agent itself does.
# File modes do not part one user from itself, and sandbox-ai cannot give the agent's tools another user: the agents
# start their commands themselves. What the kernel offers without any privilege is Landlock: a process restricts
# itself and all it starts, for good.
#
#     python3 -I /sandbox/runtime.py --untrusted [--write PATH]... [--env NAME]... [--] COMMAND [ARGUMENT]...
#
# runs COMMAND with
# - no access to the agent's state and the credentials below HOME (UNTRUSTED_HOME) nor to /sandbox (the run's
#   configuration, its Git logins, the terminal's folder) and the supervisor's folders in /run (hooks, MCP relays);
# - the rest of the file system to read, and to write only the workspaces (/work, /workspaces), /tmp, /var/tmp,
#   /dev and what --write names: HOME is read-only for it (what the agent's own shell reads at its next start -
#   .bashrc, .gitconfig, ~/.local/bin - cannot be changed by it);
# - no way to the processes outside it: it cannot read their memory, environment or descriptors (/proc/PID/environ of
#   the agent) nor trace them (Landlock's ptrace scope), and - Linux 6.12 - cannot signal them or reach their abstract
#   Unix sockets;
# - where the kernel has it (Landlock's access right for a Unix socket's path): no connection to a Unix socket in a
#   folder it has no access to - tmux's (keys typed into the agent, its screen read), the hooks', the MCP relays';
# - an environment without the run's secrets (the launcher's secret_names and every name that looks like a key,
#   token or password; --env NAME keeps one) and without TMUX.
# The network is the sandbox's own (the firewall, the proxy): unchanged. Landlock missing (a kernel before 5.13, or
# switched off): the command is not run - never unconfined. Nor where, once restricted, it could still read the
# environment of the parent or of the sandbox's first process (untrusted_process_isolation: the ptrace scope is asked of
# the kernel, not assumed). What the kernel cannot do is said in one line.
#
# This is the executor; that every command of an agent goes through it is not enforced here (the agent decides what
# it starts). docs/reviews/security-review-fixes-A.md says what is missing for that.

# Below HOME: the agents' state (logins, transcripts, settings, skills), sandbox-ai's own, and where credentials lie.
UNTRUSTED_HOME = (
    ".claude", ".claude.json", ".claude.json.backup", ".codex", ".config/opencode", ".local/share/opencode",
    ".opencode", ".hermes", ".qwen", ".gemini", ".config/goose", ".local/share/goose", ".local/state/goose",
    ".openhands", ".nanobot", ".letta", ".pi", ".omp", ".vibe", ".zcode", ".dsh", ".agents", ".cairn", ".config/sandbox-ai",
    ".ssh", ".gnupg", ".git-credentials", ".config/git/credentials", ".netrc", ".npmrc", ".yarnrc.yml", ".pypirc",
    ".config/gh", ".config/hub", ".config/glab-cli", ".aws", ".azure", ".config/gcloud", ".kube", ".docker",
    ".cargo/credentials", ".cargo/credentials.toml", ".local/share/keyrings", ".password-store", ".config/op",
    ".bash_history", ".zsh_history", ".python_history", ".node_repl_history", ".lesshst")
UNTRUSTED_SYSTEM = ("/sandbox", "/run/sandbox-hooks", "/run/sandbox-mcp", "/run/sandbox-proxy",
                    "/run/sandbox-control", "/run/sandbox-privacy")
UNTRUSTED_WRITABLE = ("/work", "/workspaces", "/tmp", "/var/tmp", "/dev", "/proc")
UNTRUSTED_SECRET_NAME = LazyRegex(r"(?i)api_?key|token|secret|passw|credential|auth|cookie|session_?key")
UNTRUSTED_DROPPED = ("TMUX", "TMUX_PANE", "TMUX_TMPDIR")
# Below HOME, whatever else is called like a secret (pentest PENT-01: ~/key.pem and ~/api-key.txt were readable, the
# fixed list above names only where tools put credentials): the names of UNTRUSTED_SECRET_FILE, searched for when the
# command starts - to UNTRUSTED_SECRET_DEPTH levels below HOME, UNTRUSTED_SECRET_SCAN entries at most, shallow ones
# first, and not inside the trees of toolchains and caches (UNTRUSTED_SECRET_SKIP: packages, not a person's files; a
# folder of such a name is itself checked). A file or folder that matches gets no access, as the paths above; a link
# of such a name protects its target in HOME as well. What this does not do, and the docs say so: a file of another
# name (notes.txt with a password in it), one deeper, or made after the command started. A folder given with --write
# is the human's word and stays open with what is in it. It is by names because Landlock holds places, never patterns,
# and because HOME is where the agents' tools keep what they need: a list of the folders a build may read would break
# with the next toolchain.
UNTRUSTED_SECRET_FILE = LazyRegex(
    r"(?i)secret|token|passw|credential|cookie|oauth|api[_-]?key|private[_-]?key|(?:^|[^a-z0-9])(?:keys?|auth)"
    r"(?:[^a-z0-9]|$)|^id_(?!.*\.pub$)|\.(?:pem|key|p12|pfx|jks|keystore|kdbx?|ppk|p8|env|tfvars|tfstate)$"
    r"|^\.env(?:\.|$)|^\.(?:pgpass|my\.cnf|mylogin\.cnf|htpasswd|vault-token|boto|s3cfg|dockercfg)$")
UNTRUSTED_SECRET_DEPTH = 4
UNTRUSTED_SECRET_SCAN = 20000
UNTRUSTED_SECRET_SKIP = frozenset((
    ".cache", "node_modules", ".git", ".cargo", ".rustup", ".npm", ".nvm", ".pnpm-store", ".pyenv", ".conda", ".gradle",
    ".m2", ".ivy2", ".sbt", ".bun", ".deno", ".venv", "venv", "site-packages", "__pycache__", "target", "go",
    ".nix-profile"))


def secret_looking_name(name):
    """Is NAME (a file's or folder's, not a path) called like a secret: UNTRUSTED_SECRET_FILE."""
    return bool(UNTRUSTED_SECRET_FILE.search(name))


def untrusted_secret_files(home, depth=None, scan=None):
    """(paths, complete): the files and folders below HOME whose names look like secrets (secret_looking_name), to DEPTH
    levels (UNTRUSTED_SECRET_DEPTH) and SCAN entries (UNTRUSTED_SECRET_SCAN) at most, shallow ones first; a folder
    that matches is named, not entered, and the trees of UNTRUSTED_SECRET_SKIP are not entered. The target of a link
    of such a name, where it lies in HOME. COMPLETE is false when the search stopped at its limit. Links are never
    followed otherwise; the paths are real ones (Landlock holds places)."""
    depth = UNTRUSTED_SECRET_DEPTH if depth is None else depth
    scan = UNTRUSTED_SECRET_SCAN if scan is None else scan
    top = os.path.realpath(home or "/root")
    found, seen = set(), 0
    level = [top]
    for _ in range(depth):
        following = []
        for directory in level:
            try:
                with os.scandir(directory) as listing:
                    for entry in listing:
                        seen += 1
                        if seen > scan:
                            return sorted(found), False
                        if secret_looking_name(entry.name):
                            if entry.is_symlink():
                                target = os.path.realpath(entry.path)
                                if target.startswith(top + "/"):
                                    found.add(target)
                            else:
                                found.add(entry.path)
                        elif entry.name not in UNTRUSTED_SECRET_SKIP and entry.is_dir(follow_symlinks=False):
                            following.append(entry.path)
            except OSError:
                continue
        level = following
    return sorted(found), True


def untrusted_secret_note(complete, scan=None):
    """One line when the search for secret-named files stopped at its limit (not complete); else None."""
    if complete:
        return None
    return (f"sandbox-ai untrusted: HOME holds more than {UNTRUSTED_SECRET_SCAN if scan is None else scan} entries - "
            "the search for files called like a secret (key, token, password ...) stopped there; what is deeper or "
            "later in it is not looked at")


def untrusted_protected(home):
    """The absolute paths an untrusted command gets no access to: the agents' and the credentials' below HOME, the
    run's own folders."""
    home = os.path.normpath(home or "/root")
    named = {os.path.normpath(os.path.join(home, name)) for name in UNTRUSTED_HOME} | set(UNTRUSTED_SYSTEM)
    # Landlock holds folders, not names: one reached through a link (/home -> /var/home, ~/.claude -> elsewhere) is
    # protected where it really is, else its real place would be named beside the link and readable.
    return named | {os.path.realpath(path) for path in named}


def untrusted_environment(environ, secret_names=(), keep=()):
    """ENVIRON without the run's secrets: the launcher's SECRET_NAMES, every name that looks like a key, a token or
    a password, and tmux's; KEEP names stay."""
    keep = set(keep)
    return {name: value for name, value in environ.items()
            if name in keep or not (name in secret_names or name in UNTRUSTED_DROPPED
                                    or UNTRUSTED_SECRET_NAME.search(name))}


def untrusted_plan(home, write=(), root="/", secrets=()):
    """(read, write, cut): the paths an untrusted command may read, those it may change too (UNTRUSTED_WRITABLE and
    WRITE, never inside a protected folder), and the crowded folders on the way with what of them is left out. SECRETS
    (untrusted_secret_files) are protected like the fixed paths - but not where WRITE, the human's word, holds or lies
    in them."""
    protected = untrusted_protected(home)
    writable = []
    for path in (*UNTRUSTED_WRITABLE, *write):
        path = os.path.realpath(path)
        inside = [guarded for guarded in protected if path == guarded or path.startswith(guarded + "/")
                  or guarded.startswith(path.rstrip("/") + "/")]
        if inside:
            raise ValueError(f"--write {path}: it holds, or lies in, what an untrusted command gets no access to "
                             f"({sorted(inside)[0]})")
        writable.append(path)
    protected = protected | {path for path in secrets if not any(
        path == own or path.startswith(own.rstrip("/") + "/") or own.startswith(path + "/") for own in writable)}
    read, cut = untrusted_paths(protected, root)
    return read, writable, cut


def untrusted_cut_note(cut):
    """The entries of crowded folders on the way that the command cannot read (CUT of untrusted_paths), in one line;
    None when there are none."""
    if not cut:
        return None
    said = [f"{'more than ' + str(UNTRUSTED_LISTED - UNTRUSTED_SIBLINGS) if count < 0 else count} in "
            f"{printable_text(folder, 200)}"
            for folder, count in sorted(cut.items())[:5]]
    return (f"sandbox-ai untrusted: entries of crowded folders on the way to the protected ones are not readable for "
            f"the command (at most {UNTRUSTED_SIBLINGS} of one folder are allowed; dot entries and folders first): "
            f"{'; '.join(said)}{' ...' if len(cut) > 5 else ''}")


def untrusted_process_isolation(pids=None, opener=os.open, closer=os.close):
    """The PIDS (default: the parent's and the sandbox's first) of the processes outside this one whose environment it
    can still read - empty where the confinement holds. Run right after the restriction: that no command reads the
    agent's environment, memory or descriptors is Landlock's ptrace scope (security check 2026-12-13, X1), whose
    guarantee a kernel may not give; asked of the kernel, not assumed from its version. A process that is not there
    is no finding."""
    found = []
    for pid in (os.getppid(), 1) if pids is None else pids:
        try:
            fd = opener(f"/proc/{pid}/environ", os.O_RDONLY | os.O_CLOEXEC)
        except OSError:
            continue
        closer(fd)
        found.append(pid)
    return found


def untrusted_note(support):
    """What this kernel's Landlock cannot keep an untrusted command from, in one line; None when it has everything."""
    missing = []
    if not support["unix"]:
        missing.append("the Unix sockets of the agent's terminal (tmux), its hooks and its MCP relays")
    if not support["scope"]:
        missing.append("signals to the agent's processes")
    if not missing:
        return None
    return (f"sandbox-ai untrusted: this kernel's Landlock (ABI {support['abi']}) does not keep the command from "
            f"{' nor from '.join(missing)}; the agent's files and processes' memory are out of its reach")


def untrusted(arguments, environ=None, execute=None, out=None, config=None):
    """--untrusted [--write PATH]... [--env NAME]... [--check] [--] COMMAND ...: COMMAND confined (above), in this
    process's place; --check instead says what would hold, as JSON. 126 when it cannot be confined, 2 for a wrong
    call."""
    environ = dict(os.environ if environ is None else environ)
    out = out or sys.stderr
    write, keep, check = [], [], False
    arguments = list(arguments)
    while arguments and arguments[0].startswith("--"):
        option = arguments.pop(0)
        if option == "--":
            break
        if option == "--check":
            check = True
        elif option in ("--write", "--env") and arguments:
            (write if option == "--write" else keep).append(arguments.pop(0))
        else:
            print(f"sandbox-ai untrusted: unknown option {printable_text(option, 80)}; usage: --untrusted "
                  "[--write PATH]... [--env NAME]... [--] COMMAND [ARGUMENT]...", file=out)
            return 2
    if not arguments and not check:
        print("sandbox-ai untrusted: no command; usage: --untrusted [--write PATH]... [--env NAME]... [--] COMMAND "
              "[ARGUMENT]...", file=out)
        return 2
    try:
        support = landlock_supported()
        secrets, searched = untrusted_secret_files(environ.get("HOME") or "/root")
        read, writable, cut = untrusted_plan(environ.get("HOME") or "/root", write, secrets=secrets)
    except (OSError, ValueError) as exc:
        print(f"sandbox-ai untrusted: not run - the command cannot be confined: {exc}", file=out)
        return 126
    secret_names = ()
    with contextlib.suppress(OSError, ValueError, RecursionError, AttributeError):
        secret_names = tuple(json.loads(Path(config or SESSION_CONFIG).read_text()).get("secret_names") or ())
    with contextlib.suppress(OSError, ValueError, RecursionError, AttributeError, TypeError):  # (given while it runs)
        secret_names += tuple(name for name in json.loads((Path(config).parent / LIVE_SECRET_NAMES.name if config
                                                           else LIVE_SECRET_NAMES).read_text()).get("names") or ()
                              if isinstance(name, str))
    kept = untrusted_environment(environ, secret_names, keep)
    if check:
        print(json.dumps({"landlock": support["abi"], "unix_sockets": support["unix"],
                          "signals": bool(support["scope"]), "write": writable,
                          "protected": sorted(untrusted_protected(environ.get("HOME") or "/root")),
                          "secret_named": secrets[:200], "secret_search_complete": searched,
                          "unreadable": {folder: count for folder, count in sorted(cut.items())},
                          "environment_dropped": sorted(set(environ) - set(kept))}), file=sys.stdout)
        return 0
    try:
        landlock_restrict(read, writable, support)
    except OSError as exc:
        print(f"sandbox-ai untrusted: not run - the command cannot be confined: {exc}", file=out)
        return 126
    readable = untrusted_process_isolation()  # (this process is confined already: it is never run on if this fails)
    if readable:
        print("sandbox-ai untrusted: not run - the command cannot be confined: this kernel's Landlock (ABI "
              f"{support['abi']}) does not keep it from reading the environment of the processes outside it "
              f"(pid {', '.join(map(str, readable))}), the agent's logins and keys among it", file=out)
        return 126
    for note in (untrusted_note(support), untrusted_cut_note(cut), untrusted_secret_note(searched)):
        if note:
            print(note, file=out)
    try:
        (execute or os.execvpe)(arguments[0], arguments, kept)
    except OSError as exc:
        print(f"sandbox-ai untrusted: {printable_text(arguments[0], 200)}: {exc.strerror or exc}", file=out)
        return 127 if isinstance(exc, FileNotFoundError) else 126
    return 0
