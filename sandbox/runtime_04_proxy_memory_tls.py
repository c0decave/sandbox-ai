# Part 4 of 15 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of runtime.py.
# --- the supervisor's own memory ---------------------------------------------------------------------
#
# The supervisor is PID 1 of the sandbox: if the kernel's OOM killer takes it, the whole run ends. Runs were lost
# that way with 1.2 and 2.8 GB in it. MemoryGuard looks at its own resident memory every SUPERVISOR_MEMORY_INTERVAL
# seconds, gives freed heap back to the system (malloc_trim) and, each time it passes the next step (256 MiB, then
# double), writes what it holds to supervisor-memory.jsonl in the run's control directory (the launcher's side
# reads it): its threads by name, the most numerous object types and the size of each table registered in
# MEMORY_PARTS. From SUPERVISOR_TRACE_FROM it traces allocations (tracemalloc), so the steps after that name the
# lines that keep allocating. Only sizes, counts and code locations: no data of the run.

SUPERVISOR_MEMORY_INTERVAL = 30.0
SUPERVISOR_MEMORY_STEP = 256 << 20
SUPERVISOR_TRACE_FROM = 512 << 20
SUPERVISOR_MEMORY_RECORDS = 12   # steps written per run at most
SUPERVISOR_MEMORY_FILE = "supervisor-memory.jsonl"
MEMORY_PARTS = {}  # name: () -> int, the number of entries of one of the supervisor's tables
MEMORY_SHEDDERS = {}  # name: () -> None, drops something the run can go on without (MemoryGuard, from SHED_FROM)
SUPERVISOR_SHED_FROM = 768 << 20


def memory_shedder(name, shed):
    """Register SHED (a callable) under NAME: MemoryGuard calls it once when the supervisor passes SHED_FROM."""
    MEMORY_SHEDDERS[name] = shed
    return shed


def memory_part(name, sized):
    """Register SIZED (anything with a len, or a callable giving a number) under NAME for MemoryGuard's records."""
    MEMORY_PARTS[name] = sized if callable(sized) and not hasattr(sized, "__len__") else (lambda: len(sized))
    return sized


def resident_bytes(proc=Path("/proc")):
    """This process's resident memory (VmRSS) in bytes, or None."""
    try:
        for line in (Path(proc) / "self" / "status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return None


class MemoryGuard:
    """See above. DIRECTORY: where supervisor-memory.jsonl goes (None: nowhere, only the trimming); RSS() reads the
    resident memory; TRIM() gives freed memory back; TRACE (bool) whether allocations may be traced."""

    def __init__(self, directory=None, rss=resident_bytes, trim=None, step=SUPERVISOR_MEMORY_STEP,
                 trace_from=SUPERVISOR_TRACE_FROM, records=SUPERVISOR_MEMORY_RECORDS, trace=True,
                 interval=SUPERVISOR_MEMORY_INTERVAL, parts=None, shed_from=SUPERVISOR_SHED_FROM, shedders=None):
        self.directory, self.rss, self.step, self.trace_from = directory, rss, step, trace_from
        self.records, self.trace, self.interval, self.shed_from = records, trace, interval, shed_from
        self.parts = MEMORY_PARTS if parts is None else parts
        self.shedders = MEMORY_SHEDDERS if shedders is None else shedders
        self.shed = []  # the names already called
        self.trim = trim if trim is not None else self.malloc_trim()
        self.next, self.written, self.peak = step, 0, 0

    @staticmethod
    def malloc_trim():
        try:
            function = ctypes.CDLL(None).malloc_trim
        except (OSError, AttributeError):  # not glibc (musl has none): nothing to give back this way
            return lambda: None
        function.argtypes, function.restype = [ctypes.c_size_t], ctypes.c_int
        return lambda: function(0)

    def census(self, top=15):
        """{type name: count} of the most numerous objects the garbage collector tracks."""
        import gc
        counts = {}
        for item in gc.get_objects():
            name = type(item).__name__
            counts[name] = counts.get(name, 0) + 1
        return dict(sorted(counts.items(), key=lambda pair: -pair[1])[:top])

    def snapshot(self, rss):
        threads = {}
        for thread in threading.enumerate():
            name = re.sub(r"[-_ ]?\d+(?: \(.*\))?$", "", thread.name) or "thread"
            threads[name] = threads.get(name, 0) + 1
        sizes = {}
        for name, size in list(self.parts.items()):
            with contextlib.suppress(Exception):
                sizes[name] = int(size())
        record = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "rss": rss, "peak": self.peak,
                  "threads": threads, "parts": sizes}
        with contextlib.suppress(Exception):
            record["objects"] = self.census()
        import tracemalloc
        if tracemalloc.is_tracing():
            with contextlib.suppress(Exception):
                stats = tracemalloc.take_snapshot().statistics("lineno")[:15]
                record["traced"] = [{"where": f"{stat.traceback[0].filename.rsplit('/', 1)[-1]}:"
                                              f"{stat.traceback[0].lineno}", "bytes": stat.size, "count": stat.count}
                                    for stat in stats]
        return record

    def check(self):
        """One look; the record written (or None)."""
        with contextlib.suppress(Exception):
            self.trim()
        rss = self.rss()
        if rss is None:
            return None
        self.peak = max(self.peak, rss)
        if rss >= self.shed_from:
            self.shed_memory(rss)
        if rss < self.next:
            return None
        while self.next <= rss:
            self.next *= 2
        if self.trace and rss >= self.trace_from:
            import tracemalloc
            if not tracemalloc.is_tracing():
                tracemalloc.start(1)  # from here on: the growth, not what was there before
        if self.written >= self.records:
            return None
        record = self.snapshot(rss)
        self.written += 1
        if self.directory is not None:
            with contextlib.suppress(OSError):
                with open(Path(self.directory) / SUPERVISOR_MEMORY_FILE, "a", encoding="utf-8") as stream:
                    stream.write(json.dumps(record) + "\n")
        return record

    def shed_memory(self, rss):
        """Call each shedder not called yet; one record of what was dropped."""
        names = [name for name in list(self.shedders) if name not in self.shed]
        if not names:
            return
        for name in names:
            self.shed.append(name)
            with contextlib.suppress(Exception):
                self.shedders[name]()
        import gc
        gc.collect()
        with contextlib.suppress(Exception):
            self.trim()
        if self.directory is not None:
            with contextlib.suppress(OSError):
                with open(Path(self.directory) / SUPERVISOR_MEMORY_FILE, "a", encoding="utf-8") as stream:
                    stream.write(json.dumps({"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "rss": rss,
                                             "shed": names}) + "\n")

    def run(self, stop):
        while not stop.wait(self.interval):
            with contextlib.suppress(Exception):  # the guard never ends the run
                self.check()

    def start(self, stop):
        thread = threading.Thread(target=self.run, args=(stop,), name="memory-guard", daemon=True)
        thread.start()
        return thread


def ends_with_its_agent(cfg):
    """Whether the sandbox ends with the first process in Firejail (firejail_command's SHUTDOWN): a session's guard
    (tmux_command detached) and an agent without tmux (--no-tmux: the agent itself). Firejail's default keeps a sandbox
    for as long as any process in it runs: an agent's (or its script's) background process kept a run without tmux
    from ever ending - CI's nested and services jobs timed out after the agent's script had ended, its
    `python3 -m http.server ... &` still serving (dash's `kill %1` finds no job without job control). An attached tmux
    keeps Firejail's default (its client is the first process: a detach would end the sandbox)."""
    return cfg.get("tmux") == "detached" or not cfg.get("tmux")


def firejail_command(before, nested=False, shutdown=False):
    """SHUTDOWN (ends_with_its_agent: a session's guard, an agent without tmux): the sandbox ends with its first
    process. Firejail's default keeps it for as long as any process in it runs - an agent's background process, the
    terminal's relay - and the run went on, shown as running, after its tmux session had ended.

    --deterministic-exit-code: the run's exit status is the agent's own (Firejail's first child: the guard, which
    becomes the agent). Firejail's default is the status of the last process of the sandbox to end (0.9.72
    sandbox.c, monitor_application) - an MCP bridge that Goose's exit ended with SIGTERM (its extensions get
    PR_SET_PDEATHSIG SIGTERM) made a one-shot that had answered end with 143."""
    help_text = subprocess.run(["firejail", "--help"], check=True, text=True, capture_output=True).stdout
    # (a start in the mode open - Pentest Mode's restart: the agent keeps NET_RAW alone, isolation "raw_sockets")
    raw = (RUN_ISOLATION or isolation_settings({})).get("raw_sockets") is True
    command = ["firejail", "--noprofile", "--quiet", "--caps.keep=net_raw" if raw else "--caps.drop=all",
               "--nonewprivs", NESTED_SECCOMP if nested else "--seccomp"]
    # Firejail's own filters for new namespaces and socket families, beside sandbox-ai's (own_filter).
    command += firejail_narrowing(help_text, nested, RUN_ISOLATION or isolation_settings({}),
                                  firejail_helpers_unusable())
    if sealed_firejail_folder():
        # Firejail's folder in the agent's HOME (seal_firejail_config): nothing in the sandbox reads or writes it.
        command.append(f"--blacklist={FIREJAIL_CONFIG}")
    if "--deterministic-exit-code" in help_text:
        command.append("--deterministic-exit-code")
    if shutdown and "--deterministic-shutdown" in help_text:
        command.append("--deterministic-shutdown")
    for private in (LOG_DIR, VNC_DIR, PROXY_DIR, PROXY_RUN, PUSH_CHECK_DIR, CONTROL_DIR, MCP_UPSTREAM_DIR,
                    VM_CONTROL_DIR, PACKAGES_DIR):
        if private.is_dir():
            command.append(f"--blacklist={private}")
    if DNS_LISTS_DIR.is_dir():  # the DNS blocklists, for the proxy and the DNS stub alone
        command.append(f"--blacklist={DNS_LISTS_DIR}")
    # The supervisor's sockets for the agent: reachable, not replaceable (the agent runs as the same user).
    # macOS (VM_CONTROL_DIR made): the browser socket is the supervisor's too (browser_relay), on a tmpfs.
    machine = (Path(BROWSER_SOCKET).parent,) if VM_CONTROL_DIR.is_dir() else ()
    # RELAY_DIR: the terminal relays' sockets, bound by the supervisor (SealedRelays): no process of the sandbox puts
    # another socket under their names.
    # CA_DIR: the session CA and the bundle SSL_CERT_FILE and the like name, which every tool of the sandbox (the
    # human's shell window too) trusts - made by the supervisor, never the agent's to change (security review
    # 2026-12-21, G-09).
    for shared in (MCP_RUN_DIR, HOOK_DIR, Path(RELAY_DIR), PRECHECK_DIR, CA_DIR, *machine):
        if shared.is_dir():
            command.append(f"--read-only={shared}")
    # New releases always exec directly and reject the former shell option.
    if "--shell=" in help_text:
        command.append("--shell=none")
    return ["setpriv", "--inh-caps=-all", "--ambient-caps=-all", "--", *command,
            *SUPERVISOR_PYTHON, "/sandbox/runtime.py", "--internal-guard", json.dumps(before)]


# The interpreter of the sandbox's own processes in the agent's image (the supervisor, its guard, the connection proxy,
# the privacy check, the terminals' relay): Debian's own by its path - never whatever comes first on PATH
# (/usr/local/bin/python3 of a base image of yours, sandbox-ai images new --base) - isolated (-I) and without the
# site module (-S): no .pth file, sitecustomize or usercustomize of the image's site-packages runs in them. They need
# the standard library only.
SUPERVISOR_PYTHON = ("/usr/bin/python3", "-I", "-S")


def base_env():
    return {"HOME": "/root", "USER": "root", "LOGNAME": "root", "SHELL": "/bin/bash",
            "PATH": "/usr/local/bin:/usr/bin:/bin:/usr/local/sbin:/usr/sbin:/sbin",
            "TERM": os.environ.get("TERM", "xterm-256color"), "LANG": "C.UTF-8",
            "CODEX_HOME": "/root/.codex",
            "XDG_CONFIG_HOME": "/root/.config", "XDG_DATA_HOME": "/root/.local/share",
            "XDG_CACHE_HOME": "/root/.cache"}


# The server's options, set before the session starts (after any tmux.conf, so these win):
# - escape-time 10 ms (tmux 3.5's default; 3.3 waits 500 ms after Esc, which an agent's interface feels as lag);
# - the terminal's synchronized update (DEC mode 2026) for every terminal: tmux 3.3 knows only iTerm2's older form
#   and sends none to the others, so its redraws (attach, resize, a window switch) reached the terminal in pieces.
#   The form is tmux 3.4's own "sync" feature; a terminal without the mode ignores it. The trailing "\;" is tmux's
#   escape of the terminfo "%;" (an argument ending in ";" would end the command).
# - the bell of any window reaches the attached terminal as a bell (bell-action any, visual-bell off, monitor-bell on):
#   an agent that waits for the human (Claude Code: preferredNotifChannel terminal_bell, Codex: [tui]
#   notification_method bel) rings it, and the app's terminal tab shows that (terminal.py: TerminalsPage.asks).
# - a copy reaches the attached terminal as OSC 52, which the app's terminal tab offers to put on the clipboard (Copy
#   to the clipboard / Always for this tab / Ignore): an agent's own OSC 52 passes (set-clipboard on), and so does a
#   copy an agent makes into tmux's paste buffer (Claude Code's fullscreen mode copies a mouse selection there inside
#   tmux, with no OSC 52: the user, 2026-12-27 - "the bar is gone, a selection cannot even be copied"). The hooks hand
#   such a buffer on with load-buffer -w, from a process of the server's own (run-shell): tmux reads and writes a
#   file of a hook through the client that ran the command, and the client of a `tmux load-buffer` has gone by then
#   (a third of the copies were lost). The copy it makes is named TMUX_COPY_BUFFER; a newest buffer of that name is
#   the hook's own, which it leaves (no loop).
TMUX_COPY_BUFFER = "sandbox-ai-copy"
TMUX_COPY_HOOK = ("run-shell -b 'newest=$(tmux list-buffers -F \"##{buffer_name}\" | head -n 1); "
                  f"[ \"$newest\" = {TMUX_COPY_BUFFER} ] || tmux save-buffer - | "
                  f"tmux load-buffer -w -b {TMUX_COPY_BUFFER} -'")
TMUX_OWN_OPTIONS = ("set-option", "-s", "escape-time", "10", ";",
                "set-option", "-sa", "terminal-overrides", ",*:Sync=\\E[?2026%?%p1%{1}%-%tl%eh%\\;", ";",
                "set-option", "-g", "bell-action", "any", ";",
                "set-option", "-g", "visual-bell", "off", ";",
                "set-option", "-gw", "monitor-bell", "on", ";",
                "set-option", "-s", "set-clipboard", "on", ";",
                "set-option", "-sa", "terminal-features", ",*:clipboard", ";",
                "set-hook", "-g", "after-load-buffer", TMUX_COPY_HOOK, ";",
                "set-hook", "-g", "after-set-buffer", TMUX_COPY_HOOK, ";")
# Marked as given (a user option of the server named by what they are: another set of them has another name), at the
# start and at the attach that gave them again: an attach gives them only to a server without this mark - one of a
# start before they were known, or before they changed -, so a setting the human made in tmux afterwards (bell-action
# none, set-clipboard off) stays theirs (0.2.90 review: every attach overwrote them). `set-option -o` refuses an option
# that is set already, and a command that fails ends the rest of its list.
TMUX_OPTIONS_MARK = "@sandbox_ai_options_" + hashlib.sha256("\0".join(TMUX_OWN_OPTIONS).encode()).hexdigest()[:12]
TMUX_OPTIONS = (*TMUX_OWN_OPTIONS, "set-option", "-s", TMUX_OPTIONS_MARK, "1", ";")
# The same options for a server that runs already, given again at every attach (sessions.tmux_options_now, through
# the shell relay; agents_live: a companion's attach): a session started before they were known (0.2.88: no Copy to
# the clipboard bar - the user, 2026-12-28) has them from its next attach on, without a restart. Taken any number of
# times they stay the same: an entry -sa would append once more is set at an index of its own (TMUX_OPTION_INDEX ...).
# Before the client attaches: tmux reads a terminal's features (clipboard) as its client attaches.
TMUX_OPTION_INDEX = 90


def tmux_options_again(options=TMUX_OWN_OPTIONS, first=TMUX_OPTION_INDEX):
    """OPTIONS with each "set-option -sa NAME ,VALUE" as "set-option -s NAME[N] VALUE", N from FIRST on."""
    words, again, index = list(options), [], first
    while words:
        if words[:2] == ["set-option", "-sa"] and len(words) >= 4:
            again += ["set-option", "-s", f"{words[2]}[{index}]", words[3].lstrip(",")]
            index += 1
            del words[:4]
        else:
            again.append(words.pop(0))
    return tuple(again)


TMUX_ATTACH_OPTIONS = ("set-option", "-so", TMUX_OPTIONS_MARK, "1", ";", *tmux_options_again())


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




COMPANION_SESSION = "agent-{agent}"  # agent_sandbox.COMPANION_TAB_SESSION, agents_live.TMUX_SESSION
# Bytes of the arguments of the guard's tmux command at most as they are (tmux takes 16 KiB in one command, its
# MAX_IMSGSIZE, less its headers; kept well below): longer, the agents' windows read their commands from the
# session's config (tmux_command).
TMUX_COMMAND_LIMIT = 12 << 10
COMPANION_NAME = LazyRegex(r"[a-z][a-z0-9]{0,31}")


def companion_lines(companions, confine=False, from_config=False):
    """[(agent, shell line)] of COMPANIONS ([[agent, command]] of the session's config, written by the launcher):
    each command (CONFINE: behind confined_agent; FROM_CONFIG too: read from the session's config there,
    confined_from_config), then - once it exits - what it said and a shell in its terminal. A damaged entry is left
    out."""
    found = []
    for item in companions or []:
        if not (isinstance(item, (list, tuple)) and len(item) == 2 and isinstance(item[0], str)
                and COMPANION_NAME.fullmatch(item[0]) and isinstance(item[1], list) and item[1]
                and all(isinstance(word, str) for word in item[1])):
            continue
        name = item[0]
        program = confined_from_config(f"companion:{name}") if confine and from_config else \
            confined_agent(item[1]) if confine else item[1]
        found.append((name, f"{shlex.join(program)}; printf '\\nagent-sandbox: {name} exited (status %s); type {name} "
                            f"to start it again, exit closes this terminal\\n' \"$?\"; exec bash"))
    return found


AGENT_QUICK_END = 60  # seconds: an agent that ended sooner (or with a failure) keeps its window and its last words


def shown_program(command):
    """The agent's program in COMMAND, for the note on its end: behind the companion prelude (/bin/sh -c SCRIPT PROGRAM
    ...: agent_sandbox.with_companion_prelude) the program after the script, not the shell."""
    if len(command) > 3 and command[:2] == ["/bin/sh", "-c"] and command[2].endswith('exec "$0" "$@"'):
        return command[3]
    return command[0] if command else "the agent"


def agent_end_note(program):
    """The shell line after the agent's command in its tmux window: an agent that failed (a status other than 0) or
    ended within AGENT_QUICK_END seconds keeps its window, with what it said last and a line on it, until Enter (or
    until the shell window is gone) - its
    window closed at once before, and the human found the sandbox's shell window instead of the agent with no word
    why (user report 2026-12-03: Claude Code refused to start, the terminal showed root@...:/work#)."""
    name = shlex.quote(os.path.basename(str(program)) or "the agent")
    text = ("\\nagent-sandbox: %s ended with status %s after %s s; what it said last is above. Enter closes this "
            "window (the shell window of the sandbox stays); the agent starts again with: sandbox-ai resume NAME "
            "--restart (on the host)\\n")
    # It waits only while the sandbox's shell window is there (the session lives on with it anyway); without it the
    # window closes at once and the session ends, as it did (the guard's account of the end says why).
    return (f'if [ "$agent_status" != 0 ] || [ $((agent_ended - agent_begun)) -lt {AGENT_QUICK_END} ]; then '
            "if tmux list-windows -F '#{window_name}' 2>/dev/null | grep -qx shell; then "
            "stty sane 2>/dev/null; "  # (an agent killed in its raw mode: Enter would be CR, never a line for read)
            f'printf "{text}" {name} "$agent_status" "$((agent_ended - agent_begun))"; '
            "while tmux list-windows -F '#{window_name}' 2>/dev/null | grep -qx shell; do "
            "read -r -t 2 _ && break; done; fi; fi")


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


def tmux_command(command, detached=False, sealed=None, companions=(), confine=False, exclusive=False):
    """tmux session: the agent in window 0, a sandboxed bash in window 1 (EXCLUSIVE: behind exclusive_window, its pty
    not the agent's to open: exclusive_tty). CONFINE: the agent's program (and each
    companion's) runs behind confined_agent, without a way to the server's socket, so that it cannot type into the
    shell window (pentest PENT-06); what the window's script runs around it is not confined.

    Detached (named sessions): the guard keeps the sandbox alive for as long as the tmux session exists, so clients
    can attach and detach - and no longer: once it is gone (the agent and the shell window ended) the guard ends the
    terminal's relay, records the end (TMUX_ENDED: the agent's exit status, how long it ran), says it in the log and
    ends, and with it the sandbox (Firejail's --deterministic-shutdown: firejail_command). The relay was left running
    before, and kept the sandbox - shown as running, its attach answering tmux's "no sessions" - alive for good.

    SEALED (take_relays: the descriptors of the relays' listening sockets, attach and shell, which the supervisor
    bound where the sandbox cannot replace them): each relay serves its descriptor, and no other process this script
    starts has either - tmux (its server, and so the agent and every command of it), its has-session, sleep and date,
    which are found on the agent's PATH. Without it (a run that is no session's) the relays bind their sockets in
    TMUX_DIR themselves, as before 0.1.117.

    COMPANIONS ([[agent, command]]: the agents --with in terminals of their own, agent_sandbox.companion_tabs): each
    in a tmux session of its own (COMPANION_SESSION; `sandbox-ai attach NAME --agent AGENT` reaches it through the
    shell relay), detached, or a window of its own in the agent's session when tmux runs in this terminal. They end
    with the sandbox (the guard waits for the agent's session alone); one that exits leaves a shell in its terminal,
    where it is started again by its name."""
    def windows(from_config):
        # (trap: Ctrl-C reaches the window's bash too, which stops after a child that died of SIGINT - the exit file
        # and the note were left out; a trapped signal is the agent's own again, and the note's wait is ended by Enter
        # alone)
        program = confined_from_config("agent") if from_config else confined_agent(command) if confine else command
        agent = ("trap : INT; agent_begun=$(date +%s); " + shlex.join(program)
                 + "; agent_status=$?; agent_ended=$(date +%s); trap - INT")
        if detached:  # the agent's exit status and when, for the guard's account of the end
            agent += f'; {shlex.join([*SUPERVISOR_PYTHON, "/sandbox/runtime.py", AGENT_EXIT_ARG])} "$agent_status" "$agent_ended" {AGENT_EXIT}'
        # (in bash: the note's wait reads with a timeout, which sh's read has not)
        agent = shlex.join(["bash", "-c", agent + "; " + agent_end_note(shown_program(command))])
        tmux = ["tmux", "-u", *TMUX_OPTIONS, "new-session", *(["-d"] if detached else []), "-s", "sandbox", "-n",
                "agent", "-c", "/work", agent, ";", "new-window", "-d", "-n", "shell", "-c", "/work",
                exclusive_shell() if exclusive else "bash"]
        for name, line in companion_lines(companions, confine, from_config):
            tmux += [";", "new-session", "-d", "-s", COMPANION_SESSION.format(agent=name), "-n", name, "-c", "/work",
                     line] if detached else [";", "new-window", "-d", "-t", "sandbox:", "-n", name, "-c", "/work", line]
        return tmux
    tmux = windows(False)
    # One tmux command carries 16 KiB at most ("command too long": the guard ended before its relay ran - codex with
    # ~50 MCP servers, four -c options each). Longer, each agent's window reads its command line from the session's
    # config (read-only for the sandbox), where the launcher wrote it: confined_from_config.
    if confine and sum(len(word.encode()) + 1 for word in tmux[1:]) > TMUX_COMMAND_LIMIT:
        tmux = windows(True)
    if not detached:
        return tmux
    attach_at, shell_at = (f"fd:{sealed[0]}", f"fd:{sealed[1]}") if sealed else (ATTACH_SOCKET, SHELL_SOCKET)
    # What closes the relays' listeners for a command ("3<&- 4<&-"), for the attach relay the shell's, for the shell
    # relay the attach's, and for the rest of the script both.
    closed = " ".join(f"{fd}<&-" for fd in sealed) if sealed else ""
    no_shell, no_attach = (f" {sealed[1]}<&-", f" {sealed[0]}<&-") if sealed else ("", "")
    # Terminals attach through a byte relay started here, inside Firejail: a
    # host-side tmux client could be told by the agent's server to run commands.
    relay = shlex.join([*SUPERVISOR_PYTHON, TERMINAL_RELAY_PATH, "--internal-attach-relay", attach_at])
    # `sandbox-ai shell`: a shell of the human is started here too, under the same rules as the window "shell".
    shells = shlex.join([*SUPERVISOR_PYTHON, TERMINAL_RELAY_PATH, "--internal-shell-relay", shell_at])
    record = shlex.join([*SUPERVISOR_PYTHON, "/sandbox/runtime.py", RECORD_END])
    # Sealed: the listeners are closed for the script itself before it runs anything more (date, tmux, sleep).
    start = f"""{relay}{no_shell} &
relay=$!
{shells}{no_attach} &
shells=$!"""
    start = f"{start}\nexec {closed}\nbegun=$(date +%s)" if sealed else f"begun=$(date +%s)\n{start}"
    return ["sh", "-c", f"""{shlex.join(tmux)}{' ' + closed if closed else ''} || exit $?
{start}
# The end is waited for, not looked for every second (a tmux and a sleep forked each time, for the life of the
# session): the server signals the channel sbx-ended when the session "sandbox" closes (or ends itself, which ends
# the waiting client too). A tmux that does not take the hook, or a hook the agent removed, still ends the guard: the
# wait stops after 30 s and the session is looked at again, and without the hook it is looked at every second.
tmux set-hook -g session-closed "if-shell -F '#{{==:#{{hook_session_name}},sandbox}}' 'wait-for -S sbx-ended'" 2>/dev/null && hooked=1
while tmux has-session -t sandbox 2>/dev/null; do if [ -n "$hooked" ]; then timeout 30 tmux wait-for sbx-ended 2>/dev/null || sleep 1; else sleep 1; fi; done
kill "$relay" 2>/dev/null
kill "$shells" 2>/dev/null
# The agent's exit file and the record for the host are in a folder the agent writes: read and written by a helper that
# never waits on a named pipe there (record_end).
read -r status seconds <<RECORD
$({record} "$begun" {AGENT_EXIT} {TMUX_ENDED} 2>/dev/null)
RECORD
case "$status$seconds" in ''|*[!0-9null]*) status=null seconds=null ;; esac
if [ "$status" = null ]; then
  echo "agent-sandbox: the terminal's tmux session has ended without the agent's exit status (tmux, or the agent's \
window, was ended); the sandbox ends" >&2
else
  echo "agent-sandbox: the agent exited with status $status after $seconds s, and the shell window closed: the \
terminal's tmux session has ended; the sandbox ends" >&2
fi
wait "$relay" 2>/dev/null
wait "$shells" 2>/dev/null
exit 0"""]


# sandbox-ai toolchain: /opt/toolchains is a folder of the run's session directory on the host, read-only here. Its
# bin/ holds one wrapper per command of the toolchains mounted below it (at the start, or by `sandbox-ai toolchain
# attach` while the sandbox runs), its env.sh their variables (toolchains.py: BIN, ENV_FILE).
TOOLCHAINS_BIN = "/opt/toolchains/bin"
TOOLCHAINS_ENV = "/opt/toolchains/env.sh"


def toolchain_env(env, there=os.path.isdir):
    """ENV for the agent's processes with the toolchains' wrappers first on PATH - the folder is on PATH from the
    start, so a toolchain attached later is found by every command started after it - and BASH_ENV naming their
    variables for each new `bash -c` (not where you set BASH_ENV yourself). The supervisor's own processes keep
    base_env(): they never run a toolchain's program. Unchanged for a sandbox without the folder."""
    if not there(TOOLCHAINS_BIN):
        return env
    path = env.get("PATH") or base_env()["PATH"]
    if TOOLCHAINS_BIN not in path.split(":"):
        env["PATH"] = f"{TOOLCHAINS_BIN}:{path}"
    env.setdefault("BASH_ENV", TOOLCHAINS_ENV)
    return env


def inner_guard(before):
    current = namespace_state()
    verify_inner(before, current)
    cfg = json.loads(SESSION_CONFIG.read_text())
    if cfg["probe"]:
        print(json.dumps({"verified": True, "firejail": current, "outer": before}), flush=True)
        return 0
    env = toolchain_env({**base_env(), **cfg["env"]})
    sealed = None
    if cfg.get("tmux") == "detached" and os.path.isdir(RELAY_DIR):
        # A session: the relays' listening sockets from the supervisor, first of all - nothing of the agent runs yet,
        # so the one process that can ask for them is this guard. Without them the session does not start (its
        # terminal could not be reached, or only under a name the sandbox can write).
        try:
            sealed = take_relays()
        except (OSError, ValueError) as exc:
            print(f"agent-sandbox: the terminal relays' sockets could not be taken over from the supervisor ({exc}); "
                  "the session does not start", file=sys.stderr)
            return 1
    # Both tmux windows start here, after verification and inside Firejail.
    cmd = tmux_command(cfg["command"], detached=cfg["tmux"] == "detached", sealed=sealed,
                       companions=cfg.get("companion_tabs") or (), confine=True,
                       exclusive=shells_exclusive(env)) if cfg.get("tmux") else cfg["command"]
    if isinstance(cfg.get("nested"), dict):  # after the check: capabilities in its own user namespace only
        enter_nested_userns(cfg["nested"].get("reserved", []))
    os.chdir("/work")
    # Last before the agent: the host folders' flags as they are in here, and sandbox-ai's own system call filter
    # on this process - the agent, its tmux and everything they start keep it. Without it nothing starts.
    isolation = isolation_settings(cfg)
    check_mounts(isolation)
    own_filter("sandbox", isolation, nested=isinstance(cfg.get("nested"), dict))
    if isinstance(cfg.get("cairn"), dict):
        start_cairn_relay(cfg["cairn"], env)
    os.execvpe(cmd[0], cmd, env)


CAIRN_RELAY = "/sandbox/cairn_relay.py"  # --cairn (cairn.agent_mounts)


def start_cairn_relay(config, env, popen=subprocess.Popen):
    """--cairn: the relay of Cairn's workers (cairn_relay.serve, under cairn_relay.supervise, which starts it again
    when it ends during the session), started here - after the checks, inside Firejail, with the agent's environment
    - so that the CLIs it runs for Cairn have exactly what the agent's own have."""
    return popen([*SUPERVISOR_PYTHON, CAIRN_RELAY, "supervise", json.dumps(config)], env=env, cwd="/work",
                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                 start_new_session=True)


# --- connection proxy ------------------------------------------------------------------------------
#
# The firewall redirects every TCP connection of the agent here (see the launcher's firewall_rules).
# The proxy runs outside Firejail as its own user (PROXY_UID), whose connections the redirect skips,
# and connects to the original destination itself, still behind the firewall. TLS is opened with a
# certificate from a CA made for this run alone, which the agent trusts; the real server is checked
# against the system's CAs. HTTP/1.1 exchanges are logged with headers and bodies (redacted and
# truncated); a Git push passes the privacy check before the server sees it.

PROXY_DIR = Path("/sandbox/proxy")        # from the launcher: proxy.json, push.json, privacy.py
PROXY_RUN = Path("/run/sandbox-proxy")    # CA key and server certificates: the proxy user's alone
# The push checker's TMPDIR: where it indexes a pushed pack (privacy.PushedPack). Hidden from the agent (firejail_command),
# who runs as the checker's user: it could otherwise change the store while the check reads it.
PUSH_CHECK_DIR = Path("/run/sandbox-push-check")
CA_DIR = Path("/run/sandbox-ca")          # the CA certificate and the CA bundle the agent trusts
PROXY_PORT = 15001
PROXY_UID = 1
SYSTEM_BUNDLES = ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt", "/etc/ssl/cert.pem")
HEAD_LIMIT = 64 << 10
ADVERT_LIMIT = 16 << 20
COMMANDS_LIMIT = 1 << 20
PUSH_CHECK_SECONDS = 600  # one push's privacy check, at most (each of its Git commands has 300 s in privacy.py)
PEEK_TIMEOUT = 1.0
IDLE_TIMEOUT = 3600
# In Pentest Mode (ProxyServerExchange.relay_idle): the kernel's own for an established TCP flow (nf_conntrack's
# tcp_timeout_established, 5 days) - a shell left quiet for an hour is not ended by the proxy (review P5, R3)
PENTEST_IDLE = 432000
ZERO_ID = LazyRegex(rb"0{40}|0{64}")
HTTP_PORTS = (80, 443)       # other protocols there are refused: they would only hide HTTP from the checks
# Empty lines before a request line, which servers skip: CRLF, and also a bare LF or CR (nginx, Node and others skip
# those too), so that none of them hides a request from the checks.
LEADING_CRLF = LazyRegex(rb"^[\r\n]+")
# The start of an HTTP request: a method in capitals, or in any case before an origin-form target (Go's net/http and
# others take "post /x" for a request; a method's case is no way past the rules, which compare it in capitals).
HTTP_START = LazyRegex(rb"[A-Z]{3,10} \S|[A-Za-z]{3,10} [/*]")
OPENSSL_CONFIG = """\
[req]
distinguished_name = dn
prompt = no
[dn]
CN = sandbox-ai
[ca]
basicConstraints = critical, CA:TRUE, pathlen:0
keyUsage = critical, keyCertSign, cRLSign
subjectKeyIdentifier = hash
[leaf]
basicConstraints = critical, CA:FALSE
keyUsage = critical, digitalSignature
extendedKeyUsage = serverAuth
subjectAltName = $ENV::SAN
authorityKeyIdentifier = keyid:always
subjectKeyIdentifier = none
"""
SECRET_HEADER = LazyRegex(r"auth|cookie|token|secret|key|passw|session|signature|credential", re.I)
SECRET_TEXT = [
    # (?=[A-Za-z0-9_-]*"\s*:): what follows the quote is a key - word characters up to the closing quote and a colon -
    # before any name is tried (what the rest of the pattern asks for anyway: every match is the same). Without it a
    # long run of word characters after a quote (base64url, a hash: no key at all) was walked once for every name it
    # could end with: 10 ms for a request with 64 KB of Codex's encrypted reasoning, 0.7 ms now.
    (LazyRegex(r'("(?=[A-Za-z0-9_-]*"\s*:)[A-Za-z0-9_-]*(?:token|secret|passw|api_?key|apikey|authorization|credential'
                r'|session|cookie|code_verifier|private|signature)[A-Za-z0-9_-]*"\s*:\s*)"(?:[^"\\]|\\.)*"', re.I),
     r'\1"[redacted]"'),
    # (?=[a-z_]*=): only a word followed by "=" is tried against the names (each of them is made of [a-z_]); without
    # it every word of a body was, 1.7 ms of a 37 KB model request.
    (LazyRegex(r"(\b(?=[a-z_]*=)(?:[a-z_]*token|secret|client_secret|password|api_?key|code|code_verifier|signature"
                r"|sig)=)[^&\s\"']+", re.I), r"\1[redacted]"),
    (LazyRegex(r"\b(Bearer|Basic|token)\s+[A-Za-z0-9._~+/=-]{8,}", re.I), r"\1 [redacted]"),
    (LazyRegex(r"(\b[a-z][a-z0-9+.-]{0,20}://[^/\s:@]{0,200}:)[^@\s/]{1,500}@", re.I), r"\1[redacted]@"),
    # (the value never takes the backslash of an escaped quote or line break after it: the text may be JSON)
    # (?<![a-z0-9_-])[a-z0-9_]*: a match begins where its run of letters, digits, "_" and "-" begins and goes to the
    # run's first "-" (every match the same: the first "-" of a run that holds a name after it is where the leftmost one
    # began). Without it the search began at every "-" of the run and read the rest of it each time: 64 KiB of dashes,
    # or of base64url, took minutes in one call of the expression engine - which holds the interpreter, so every
    # connection of the proxy waited - and a URL of 8000 dashes four seconds of each request (review 0.2.80 a).
    (LazyRegex(r"((?<![a-z0-9_-])[a-z0-9_]*--?[a-z0-9_-]*(?:token|secret|password|passwd|api-?key|apikey|credential)"
                r"[a-z0-9_-]*(?:=|\s+))[^\s\"'\\-](?:[^\s\"'\\]|\\[^nrt\"'\s])*", re.I), r"\1[redacted]"),
    (LazyRegex(r"((?:^|\s)(?:-u|--user)\s+[^\s:]{1,200}:)\S+"), r"\1[redacted]"),
    # (the token forms the privacy check of pushes blocks: privacy.BUILTIN)
    (LazyRegex(r"\b(?:hf_[A-Za-z0-9]{30,}|AIza[0-9A-Za-z_-]{35}|npm_[A-Za-z0-9]{36}|pypi-AgE[A-Za-z0-9_-]{50,}|[rs]k_live_[0-9A-Za-z]{20,}|"
                r"sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
                r"|glpat-[A-Za-z0-9_-]{16,}|xox[abpr]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}"
                r"|eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+)"), "[redacted]"),
    # A variable assigned a secret (an .env file the agent read, a command's environment): DB_PASSWORD=...,
    # AWS_SECRET_ACCESS_KEY=..., export API_KEY="..." - the names pattern above takes password= only as a whole word
    # (a form's field), and in a request's body, which is JSON, a line starts after "\n": no word boundary there
    # (nPASSWORD is a name here). The value: quoted (in JSON text: \"...\"; one whose end the text does not hold - a
    # body cut at its limit - to the text's end), or up to white space or a quote - also across `;`, `&`, `|` and `)`
    # (DB_PASSWORD=p@ss;word123 kept ";word123" before: a command line loses a little more, a secret nothing), but not
    # past `&NAME=`: a query string's next field; an escaped line break or quote of JSON text ends it, its backslash
    # stays.
    (LazyRegex(r"(\b(?=[A-Za-z0-9_]*=)[A-Za-z0-9_]*(?:token|secret|password|passwd|api_?key|apikey|access_?key"
                r"|private_?key|credentials?)[A-Za-z0-9_]*=)"
                r"""(?:"[^"]*(?:"|\Z)|'[^']*(?:'|\Z)|\\"(?:[^"\\]|\\[^"])*(?:\\"|\Z)"""
                r"""|(?:[^\s"'\\&]|&(?![A-Za-z0-9_.-]+=)|\\[^nrt"'\s])+)""", re.I),
     r"\1[redacted]"),
]
# What each of SECRET_TEXT cannot match without, as a test of a text: a text that fails it is not searched by that
# pattern (redact_text runs over the bodies of every request and answer the proxy logs, up to body_limit each, and over
# every header value: most of those hold none of these and are searched by no pattern). A quote and a colon; "="; a
# white space (\s+, which takes more than ASCII's); "://" and "@"; a "-"; "-u"; the start of one of the token forms
# (case matters there).
WHITE_SPACE = LazyRegex(r"\s")
SECRET_TEXT_NEEDS = (
    lambda text: '"' in text and ":" in text,
    lambda text: "=" in text,
    lambda text: WHITE_SPACE.search(text) is not None,
    lambda text: "://" in text and "@" in text,
    lambda text: "-" in text,
    lambda text: "-u" in text,
    lambda text: "sk-" in text or "gh" in text or "github_pat_" in text or "glpat-" in text or "xox" in text
    or "AKIA" in text or "eyJ" in text or "hf_" in text or "AIza" in text or "npm_" in text or "pypi-AgE" in text
    or "k_live_" in text,
    lambda text: "=" in text,
)


def run_openssl(args, san="DNS:sandbox-ai"):
    """Run the openssl tool; the configuration reads SAN from the environment."""
    result = subprocess.run(["openssl", *args], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                            env={"PATH": "/usr/bin:/bin", "SAN": san}, timeout=60)
    if result.returncode:
        raise RuntimeError(f"openssl {args[0]} failed: {result.stderr.strip()[-300:]}")


def create_ca(run_dir, ca_dir, bundles=SYSTEM_BUNDLES):
    """A CA for this run in RUN_DIR (with the key all server certificates share) and, for the agent,
    CA_DIR/ca.pem plus CA_DIR/bundle.pem: the system's CAs and this one. RUN_DIR/system.pem keeps the
    system's CAs for the proxy's own checks."""
    run_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    (run_dir / "certs").mkdir(mode=0o700, exist_ok=True)
    ca_dir.mkdir(mode=0o755, parents=True, exist_ok=True)
    config = run_dir / "openssl.cnf"
    config.write_text(OPENSSL_CONFIG)
    run_openssl(["req", "-x509", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                 "-keyout", str(run_dir / "ca.key"), "-out", str(run_dir / "ca.pem"), "-days", "30",
                 "-subj", "/CN=sandbox-ai session CA (this run only)", "-config", str(config), "-extensions", "ca"])
    run_openssl(["genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256",
                 "-out", str(run_dir / "leaf.key")])
    system = next((Path(path).read_bytes() for path in bundles if Path(path).is_file()), b"")
    (run_dir / "system.pem").write_bytes(system)
    certificate = (run_dir / "ca.pem").read_bytes()
    for name, content in (("ca.pem", certificate), ("bundle.pem", system.rstrip(b"\n") + b"\n" + certificate)):
        (ca_dir / name).write_bytes(content.lstrip(b"\n"))
        (ca_dir / name).chmod(0o644)


def server_certificate(run_dir, host):
    """Path of the certificate for HOST (a DNS name or an IP address), made on first use."""
    try:
        san = f"IP:{ipaddress.ip_address(host)}"
    except ValueError:
        if len(host) > 253 or not re.fullmatch(r"(?:[A-Za-z0-9_](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9_])?\.)*"
                                               r"[A-Za-z0-9_](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9_])?\.?", host):
            raise ValueError(f"not a host name: {host!r}")
        host = host.rstrip(".").lower()
        san = f"DNS:{host}"
    path = run_dir / "certs" / f"{host}.pem"
    if path.exists():
        return path
    # One openssl run per host: the connections a program opens at once to a host new to the run (a browser's six,
    # an agent's parallel requests) each made the same certificate, an openssl process apiece; the others wait for it.
    with _CERTIFICATES_LOCK:
        making = _CERTIFICATES_MADE.setdefault(str(path), threading.Lock())
    try:
        with making:
            if not path.exists():
                temporary = path.with_name(f".{host}.{threading.get_ident()}.pem")
                run_openssl(["req", "-x509", "-new", "-key", str(run_dir / "leaf.key"), "-out", str(temporary),
                             "-days", "30", "-subj", f"/CN={host[:64]}", "-config", str(run_dir / "openssl.cnf"),
                             "-extensions", "leaf", "-CA", str(run_dir / "ca.pem"), "-CAkey", str(run_dir / "ca.key")],
                            san=san)
                os.replace(temporary, path)
    finally:
        with _CERTIFICATES_LOCK:
            if _CERTIFICATES_MADE.get(str(path)) is making:
                del _CERTIFICATES_MADE[str(path)]  # (only those being made are kept: the names are endless)
    return path


_CERTIFICATES_LOCK = threading.Lock()
_CERTIFICATES_MADE = {}  # the path of a certificate being made: the lock its other callers wait at


# --- upstream certificates the system does not trust: mirrored, never reset ---------------------------------------------
#
# The proxy checks the server's certificate against the system's CAs (and the run's --upstream-ca). Where that fails
# (self-signed, expired, another name, a private CA) it no longer resets the program: it opens the server unverified
# on a second connection and completes the program's handshake with a certificate of a SECOND per-run CA that nothing in
# the sandbox trusts (MIRROR_DIR, never installed anywhere), carrying the server's own names - so the program sees the
# ordinary "certificate verify failed" it would see without the proxy, `curl -k` works (the proxy still inspects: rules,
# URL guard, secret guard, logs), and the human can lift it for a host (untrusted-certs@HOST=allow: a certificate of the
# session CA, so programs without -k work too; --upstream-ca HOST=FILE: verified for real; --no-inspect HOST).
MIRROR_DIR = "mirror"
CERTIFICATE_WHY = {10: "expired", 9: "not yet valid", 18: "self-signed", 19: "unknown issuer", 20: "unknown issuer",
                   21: "unknown issuer", 62: "hostname mismatch", 64: "hostname mismatch"}
MIRROR_NAME = LazyRegex(r"[A-Za-z0-9_*][A-Za-z0-9_*.-]{0,252}")
MIRROR_CERTIFICATES = 256  # the mirror certificates one run keeps (the least recently used go): a server picks the names


def create_mirror_ca(run_dir):
    """The mirror CA of this run in RUN_DIR/MIRROR_DIR (its key and certificate; never given to the sandbox), made once:
    what the proxy signs the certificates of servers it could not verify with. The directory."""
    mirror = Path(run_dir) / MIRROR_DIR
    if (mirror / "ca.pem").is_file() and (mirror / "ca.key").is_file():
        return mirror
    with _CERTIFICATES_LOCK:
        making = _CERTIFICATES_MADE.setdefault(str(mirror), threading.Lock())
    try:
        with making:
            if not (mirror / "ca.pem").is_file():
                mirror.mkdir(mode=0o700, parents=True, exist_ok=True)
                (mirror / "certs").mkdir(mode=0o700, exist_ok=True)
                temporary = mirror / f".ca.{threading.get_ident()}.pem"
                run_openssl(["req", "-x509", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                             "-keyout", str(mirror / "ca.key"), "-out", str(temporary), "-days", "30", "-subj",
                             "/CN=sandbox-ai mirror CA (nothing trusts it)",
                             "-config", str(Path(run_dir) / "openssl.cnf"), "-extensions", "ca"])
                os.replace(temporary, mirror / "ca.pem")
    finally:
        with _CERTIFICATES_LOCK:
            if _CERTIFICATES_MADE.get(str(mirror)) is making:
                del _CERTIFICATES_MADE[str(mirror)]
    return mirror


def mirror_certificate(run_dir, host, names=(), common_name=None, fingerprint=None):
    """Path of the mirror CA's certificate that carries the names of a server's untrusted certificate (NAMES: DNS names
    and addresses; none: its common name, else HOST) and its common name, made on first use. A certificate without names
    is keyed by FINGERPRINT (the sha256 of the server's certificate) instead of by HOST: whatever name the program asks
    for (the SNI is the program's to choose), the same certificate has one mirror, and no more than MIRROR_CERTIFICATES
    are kept (the least recently used go). Not for the program to trust: signed by a CA nothing trusts, so that a program
    that checks fails as it would on the server's own certificate."""
    mirror = create_mirror_ca(run_dir)
    sans = []
    for name in [str(n).strip() for n in names][:20] or [host]:
        try:
            sans.append(f"IP:{ipaddress.ip_address(name)}")
        except ValueError:
            if MIRROR_NAME.fullmatch(name):
                sans.append(f"DNS:{name.lower()}")
    nameless = not sans and isinstance(fingerprint, str) and bool(fingerprint)
    if nameless:  # (the certificate has no names: the mirror's follows its common name, never the name asked for)
        sans = [f"DNS:{common_name.lower()}"] if isinstance(common_name, str) and MIRROR_NAME.fullmatch(common_name) \
            else ["DNS:sandbox-ai.invalid"]
    sans = list(dict.fromkeys(sans)) or [f"DNS:{host}"]
    common = common_name if isinstance(common_name, str) and MIRROR_NAME.fullmatch(common_name) else \
        next((san[4:] for san in sans if san.startswith("DNS:")), "sandbox-ai")
    digest = hashlib.sha256(("\0".join([common, *sans]) if not nameless else f"fingerprint\0{fingerprint}\0{common}")
                            .encode()).hexdigest()[:32]
    path = mirror / "certs" / f"{digest}.pem"
    if path.exists():
        with contextlib.suppress(OSError):
            os.utime(path)  # (used now: the last to be dropped)
        return path
    with _CERTIFICATES_LOCK:
        making = _CERTIFICATES_MADE.setdefault(str(path), threading.Lock())
    try:
        with making:
            if not path.exists():
                temporary = path.with_name(f".{digest}.{threading.get_ident()}.pem")
                run_openssl(["req", "-x509", "-new", "-key", str(Path(run_dir) / "leaf.key"), "-out", str(temporary),
                             "-days", "30", "-subj", f"/CN={common[:64]}", "-config", str(Path(run_dir) / "openssl.cnf"),
                             "-extensions", "leaf", "-CA", str(mirror / "ca.pem"), "-CAkey", str(mirror / "ca.key")],
                            san=",".join(sans))
                os.replace(temporary, path)
                with _CERTIFICATES_LOCK:
                    kept = sorted((item for item in (mirror / "certs").glob("*.pem") if item != path),
                                  key=lambda item: item.stat().st_mtime if item.exists() else 0)
                    for old in kept[:max(0, len(kept) + 1 - MIRROR_CERTIFICATES)]:
                        with contextlib.suppress(OSError):
                            old.unlink()
    finally:
        with _CERTIFICATES_LOCK:
            if _CERTIFICATES_MADE.get(str(path)) is making:
                del _CERTIFICATES_MADE[str(path)]
    return path


def certificate_failure(exc):
    """Why the server's certificate did not verify (EXC: the SSLCertVerificationError of the proxy's handshake): a short
    phrase - self-signed, expired, not yet valid, hostname mismatch, unknown issuer, revoked (the proxy's own check:
    revocation_failure) - else OpenSSL's own message."""
    if getattr(exc, "revocation_why", None):
        return exc.revocation_why
    code = getattr(exc, "verify_code", None)
    if code in CERTIFICATE_WHY:
        return CERTIFICATE_WHY[code]
    message = getattr(exc, "verify_message", None) or next((arg for arg in exc.args if isinstance(arg, str) and arg), "")
    return printable_text(str(message).replace("certificate verify failed", "").strip(" :[]") or "not trusted", 200)


def certificate_facts(der):
    """What a log and a question say of the certificate DER (bytes): {"subject", "issuer", "not_before", "not_after",
    "sha256", "names": [DNS names and addresses], "common_name"}; the fields openssl could not read are left out."""
    import ssl
    facts = {"sha256": hashlib.sha256(der).hexdigest()}
    try:
        result = subprocess.run(["openssl", "x509", "-inform", "DER", "-noout", "-subject", "-issuer", "-startdate",
                                 "-enddate", "-ext", "subjectAltName", "-nameopt", "RFC2253"], input=der,
                                capture_output=True, env={"PATH": "/usr/bin:/bin"}, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return facts
    text = result.stdout.decode("utf-8", "replace")
    for line in text.splitlines():
        key, equals, value = line.partition("=")
        if equals and key in ("subject", "issuer"):
            facts[key] = printable_text(value.strip(), 300)
        elif equals and key in ("notBefore", "notAfter"):
            with contextlib.suppress(ValueError):
                facts["not_before" if key == "notBefore" else "not_after"] = time.strftime(
                    "%Y-%m-%dT%H:%M:%SZ", time.gmtime(ssl.cert_time_to_seconds(value.strip())))
    names = [n for n in re.findall(r"(?:DNS:|IP Address:)([^,\s]+)", text) if MIRROR_NAME.fullmatch(n) or ":" in n]
    common = re.search(r"(?:^|,)CN=([^,]+)", facts.get("subject", ""))
    if common:
        facts["common_name"] = common[1]
    if names:
        facts["names"] = names[:20]
    return facts


# --- revocation: a certificate the system trusts that its CA withdrew --------------------------------------------------
#
# Python's ssl checks no revocation: a revoked certificate that is otherwise valid would get a session-CA certificate, and
# the program could not see it. The proxy asks the CA (RevocationCheck): the OCSP responder of the certificate's Authority
# Information Access (the request made and the response verified by `openssl ocsp`), else the CRL of its distribution points
# (verified by `openssl verify -crl_check`). It fetches only the URLs the certificate names (http and https, bounded in time
# and size, never a private address for a public server, never through the agent's allow-list and never seen by it), and
# every fetch is a record "revocation-fetch" in the connection log. A revoked certificate is mirrored like an untrusted one
# (every program fails with its own certificate error and decides); an unknown status (nobody answers, no URL) passes like
# a browser's soft-fail and is recorded, unless the human chose hard-fail (--decide revocation@HOST=hard) or the certificate
# is must-staple (the proxy cannot see a stapled response, so an unknown status cannot be accepted).
REVOCATION_FETCH_SECONDS = 5            # one fetch of a responder or a CRL server, at most
REVOCATION_SECONDS = 12                 # all the fetches for one certificate, at most
REVOCATION_OCSP_LIMIT = 64 << 10        # bytes of an OCSP response (and of an issuer's certificate)
REVOCATION_CRL_LIMIT = 8 << 20          # bytes of a CRL
REVOCATION_CERTIFICATES = 1024          # certificates whose status is kept (the least recently asked go first)
REVOCATION_CRLS = 16                    # CRLs kept (by URL)
REVOCATION_MAX_AGE = 24 * 3600          # the longest a status is kept, whatever its response says
REVOCATION_UNKNOWN_SECONDS = 300        # an unknown status (nobody answered) is not asked again for that long
REVOCATION_URLS = 3                     # URLs of one kind tried per certificate
REVOCATION_REDIRECTS = 3
CERTIFICATE_URI = LazyRegex(r"(?:(OCSP|CA Issuers) - )?URI:(\S+)")
CERTIFICATE_SIGNATURE = LazyRegex(r"^\s*Signature Algorithm: (\S+)", re.M)
CERTIFICATE_KEY = LazyRegex(r"Public Key Algorithm: (\S+)(?:\s+(?:RSA )?Public-Key: \((\d+) bit\))?")
OCSP_STATUS = LazyRegex(r"^leaf\.pem: (good|revoked|unknown)\s*$", re.M)
WEAK_CIPHER = LazyRegex(r"RC4|3DES|DES-CBC|NULL|EXPORT|MD5|anon", re.I)
# What a target whose TLS is old gets on the proxy's second handshake (ProxyServer.legacy_settings): TLS 1.0 on, every
# cipher with authentication (SECLEVEL 0: short keys, SHA-1), legacy renegotiation (SSL_OP_LEGACY_SERVER_CONNECT: the
# ssl module names it from Python 3.12 on). Never for the model provider, an --llm endpoint, a host the proxy holds a key for.
LEGACY_CIPHERS = "ALL:!aNULL:!eNULL:@SECLEVEL=0"
OP_LEGACY_SERVER_CONNECT = 0x4
# The verify codes of a certificate refused for its strength alone (EE key, CA key too small; CA digest too weak):
# the legacy handshake takes them for a target.
WEAK_KEY_CODES = (66, 67, 68)
LEGACY_TARGETS = 1024  # (address, port, name) of targets the legacy handshake reached, which a run remembers


class RevocationUnknown(Exception):
    """A revocation answer that could not be had: its text says why (nobody was asked, nobody answered, or the answer is not
    to be believed)."""


def certificate_details(der):
    """What the proxy reads of the certificate DER (bytes) beyond certificate_facts, with one run of openssl: {"ocsp": [URLs],
    "crl": [URLs], "issuers": [URLs], "must_staple": bool, "signature": "ecdsa-with-SHA256", "key": "EC 256 bit", "weak":
    ["SHA-1 signature", ...]}. What openssl could not read is left out: a certificate it cannot read has none of it."""
    details = {"ocsp": [], "crl": [], "issuers": [], "must_staple": False, "weak": []}
    try:
        result = subprocess.run(["openssl", "x509", "-inform", "DER", "-noout", "-text", "-certopt", "no_sigdump"], input=der,
                                capture_output=True, env={"PATH": "/usr/bin:/bin"}, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return details
    section = ""
    for line in result.stdout.decode("utf-8", "replace").splitlines():
        text, indent = line.strip(), len(line) - len(line.lstrip())
        if indent == 12 and text.endswith(":"):
            section = text
        elif indent > 12 and section.startswith("Authority Information Access"):
            found = CERTIFICATE_URI.search(text)
            if found and found[1] in ("OCSP", "CA Issuers") and found[2].startswith(("http://", "https://")):
                details["ocsp" if found[1] == "OCSP" else "issuers"].append(printable_text(found[2], 1000))
        elif indent > 12 and section.startswith("X509v3 CRL Distribution Points"):
            found = CERTIFICATE_URI.search(text)
            if found and found[2].startswith(("http://", "https://")):
                details["crl"].append(printable_text(found[2], 1000))
        elif indent > 12 and section.startswith("TLS Feature") and text.startswith("status_request"):
            details["must_staple"] = True
    signature = CERTIFICATE_SIGNATURE.search(result.stdout.decode("utf-8", "replace"))
    if signature:
        details["signature"] = signature[1]
        weak = signature[1].lower()
        if "sha1" in weak:
            details["weak"].append("SHA-1 signature")
        elif "md5" in weak or "md2" in weak or "md4" in weak:
            details["weak"].append("MD5 signature" if "md5" in weak else "MD2 or MD4 signature")
    key = CERTIFICATE_KEY.search(result.stdout.decode("utf-8", "replace"))
    if key:
        name = {"rsaEncryption": "RSA", "id-ecPublicKey": "EC", "dsaEncryption": "DSA", "ED25519": "Ed25519",
                "ED448": "Ed448"}.get(key[1], key[1])
        bits = int(key[2]) if key[2] else None
        details["key"] = f"{name} {bits} bit" if bits else name
        if bits and ((name in ("RSA", "DSA") and bits < 2048) or (name == "EC" and bits < 224)):
            details["weak"].append(f"{name} {bits}-bit key")
    return details


def revocation_address(ip, allow_private):
    """IP (an ipaddress object, the address a URL of a certificate names) may be fetched: a public address (public_address:
    global, no NAT64 translation of another), or - ALLOW_PRIVATE, the server whose certificate it is lives on a private
    address too - a private one; never a link-local one (the cloud metadata service's 169.254.169.254, in any notation) and
    never a NAT64 translation, which a translator turns into any address of the LAN or of this host."""
    ip = getattr(ip, "ipv4_mapped", None) or ip
    if ip.is_link_local or (ip.version == 6 and any(ip in net for net in NAT64)):
        return False
    return allow_private or public_address(ip)


def revocation_fetch(url, body=None, content_type=None, limit=None, allow_private=False, context=None, connect=None,
                     deadline=None):
    """The bytes the server of URL (http or https) answers - a POST of BODY (CONTENT_TYPE), else a GET - at most LIMIT of
    them (REVOCATION_OCSP_LIMIT), by the DEADLINE (monotonic; REVOCATION_FETCH_SECONDS from now) and through at most
    REVOCATION_REDIRECTS redirects. A private, loopback or link-local address is refused unless ALLOW_PRIVATE (the server
    whose certificate this is lives there too): the certificate of a public server never sends the proxy into the network
    behind it. CONTEXT: the TLS context of an https URL (the system's CAs); CONNECT: how a socket is made (tests). Anything
    that goes wrong is a RevocationUnknown with the reason."""
    import http.client
    import ssl
    limit = REVOCATION_OCSP_LIMIT if limit is None else limit
    deadline = deadline if deadline is not None else time.monotonic() + REVOCATION_FETCH_SECONDS
    connect = connect or socket.create_connection
    sock = None

    def cut():
        # The deadline, for all of the fetch: each read waits no longer than what is left of it, but a server that
        # sends a byte at a time (its answer's head, its TLS handshake) never meets that - it held the connection's
        # thread, and every connection to the server whose certificate was asked about, for as long as it sent (review
        # 0.2.80 a). The connection is shut down (the plain socket's: SSLSocket's own would unwrap first).
        with contextlib.suppress(OSError, ValueError, TypeError):
            socket.socket.shutdown(sock, socket.SHUT_RDWR)
    late = threading.Timer(max(0.0, deadline - time.monotonic()), cut)
    late.daemon = True
    late.start()
    try:
        for _ in range(REVOCATION_REDIRECTS + 1):
            parts = urllib.parse.urlsplit(url)
            if parts.scheme not in ("http", "https") or not parts.hostname:
                raise RevocationUnknown(f"{printable_text(url, 120)} is not an http or https URL")
            secure = parts.scheme == "https"
            port = parts.port or (443 if secure else 80)
            try:
                found = [ipaddress.ip_address(parts.hostname)]
            except ValueError:
                found = [ipaddress.ip_address(item[4][0].split("%")[0])
                         for item in socket.getaddrinfo(parts.hostname, port, type=socket.SOCK_STREAM)]
            usable = [ip for ip in found if revocation_address(ip, allow_private)]
            if not usable:
                raise RevocationUnknown(f"{printable_text(parts.hostname, 120)} is a private address, which the certificate "
                                        "of a public server may not send the proxy to (a link-local address, the cloud "
                                        "metadata service's, and a NAT64 translation of another are never fetched)")
            left = deadline - time.monotonic()
            if left <= 0:
                raise RevocationUnknown("timed out")
            sock = connect((str(usable[0]), port), timeout=left)
            if secure:
                sock = (context or ssl.create_default_context()).wrap_socket(sock, server_hostname=parts.hostname)
            connection = http.client.HTTPConnection(parts.hostname, port, timeout=left)
            connection.sock = sock
            path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
            headers = {"User-Agent": "sandbox-ai", "Accept": "*/*", "Connection": "close"}
            if body is not None:
                headers["Content-Type"] = content_type or "application/octet-stream"
            connection.request("POST" if body is not None else "GET", path, body, headers)
            response = connection.getresponse()
            if response.status in (301, 302, 303, 307, 308) and response.getheader("Location"):
                url = urllib.parse.urljoin(url, response.getheader("Location"))
                sock.close()
                sock = None
                continue
            if response.status != 200:
                raise RevocationUnknown(f"HTTP {response.status}")
            length = response.getheader("Content-Length")
            if length and length.isdigit() and int(length) > limit:
                raise RevocationUnknown(f"the answer is larger than {limit >> 10} KiB")
            chunks, size = [], 0
            while True:
                if response.isclosed():  # (all of its Content-Length read: newer Pythons close it, and its socket)
                    return b"".join(chunks)
                left = deadline - time.monotonic()
                if left <= 0:
                    raise RevocationUnknown("timed out")
                sock.settimeout(left)
                chunk = response.read1(65536)
                if not chunk:
                    if time.monotonic() >= deadline:  # (the end is the deadline's own cut, not the answer's)
                        raise RevocationUnknown("timed out")
                    return b"".join(chunks)
                size += len(chunk)
                if size > limit:
                    raise RevocationUnknown(f"the answer is larger than {limit >> 10} KiB")
                chunks.append(chunk)
        raise RevocationUnknown("too many redirects")
    except RevocationUnknown:
        raise
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise RevocationUnknown(printable_text(f"{type(exc).__name__}: {exc}" if not isinstance(exc, TimeoutError)
                                               and time.monotonic() < deadline else "timed out", 160)) from None
    finally:
        late.cancel()
        if sock is not None:
            with contextlib.suppress(OSError):
                sock.close()


class RevocationCheck:
    """Whether the CA withdrew a certificate: status(DER of the certificate, DER of its issuer) is {"status": "good" |
    "revoked" | "unknown", "method": "ocsp" | "crl", "url", "reason" and "revoked_at" (revoked), "next_update", "why"
    (unknown), "must_staple"}. Answers are kept per certificate (sha256) until the response's next update, at most
    REVOCATION_MAX_AGE; an unknown status for REVOCATION_UNKNOWN_SECONDS (a dead responder is not asked at every connection);
    a CRL is kept by URL until its next update. DIRECTORY holds the working files (the proxy's own, never the agent's).
    FETCH(url, body=, content_type=, limit=, allow_private=, deadline=) is revocation_fetch (tests give another); LOG(record)
    gets one record per fetch."""

    def __init__(self, directory, fetch=None, log=None, context=None, clock=time.time):
        self.directory, self.fetch, self.log, self.context, self.clock = Path(directory), fetch, log, context, clock
        self.lock, self.cache, self.crls, self.busy, self.known = threading.Lock(), {}, {}, {}, {}

    def details(self, der):
        """certificate_details of DER, kept (the least recently used go beyond REVOCATION_CERTIFICATES)."""
        key = hashlib.sha256(der).hexdigest()
        with self.lock:
            found = self.known.pop(key, None)
        if found is None:
            found = certificate_details(der)
        with self.lock:
            self.known[key] = found
            while len(self.known) > REVOCATION_CERTIFICATES:
                self.known.pop(next(iter(self.known)))
        return found

    def status(self, der, issuer=None, private=False, tag=None):
        """The status of the certificate DER, its ISSUER's certificate (DER; None: fetched from the certificate's CA Issuers
        URL). PRIVATE: the server is on a private address, so the certificate's URLs may be too. TAG: fields added to each
        record of a fetch (the host, the connection)."""
        key = hashlib.sha256(der).hexdigest()
        with self.lock:
            hit = self.cache.get(key)
            if hit is not None and hit[0] > self.clock():
                self.cache[key] = self.cache.pop(key)
                return {**hit[1], "cached": True}
            gate = self.busy.setdefault(key, threading.Lock())
        try:
            with gate:
                with self.lock:
                    hit = self.cache.get(key)
                if hit is not None and hit[0] > self.clock():
                    return {**hit[1], "cached": True}
                result = self.asked(der, issuer, private, tag or {})
                result["must_staple"] = self.details(der)["must_staple"]
                now = self.clock()
                until = now + (REVOCATION_UNKNOWN_SECONDS if result["status"] == "unknown" else REVOCATION_MAX_AGE)
                if result["status"] != "unknown" and result.get("_until"):
                    until = min(until, result["_until"])
                result.pop("_until", None)
                with self.lock:
                    self.cache[key] = (until, result)
                    while len(self.cache) > REVOCATION_CERTIFICATES:
                        self.cache.pop(next(iter(self.cache)))
                return result
        finally:
            with self.lock:
                if self.busy.get(key) is gate:
                    del self.busy[key]

    def asked(self, der, issuer, private, tag):
        """The answer of the CA for the certificate DER (not kept): OCSP first, then the CRL."""
        import ssl
        details = self.details(der)
        deadline = time.monotonic() + REVOCATION_SECONDS
        notes = []
        if not details["ocsp"] and not details["crl"]:
            return {"status": "unknown", "why": "no OCSP responder or CRL distribution point in the certificate"}
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.directory) as work:
            work = Path(work)
            (work / "leaf.pem").write_text(ssl.DER_cert_to_PEM_cert(der))
            if issuer is None:
                issuer = self.issuer_of(details, private, deadline, tag, notes, work)
            if issuer is None:  # (Python before 3.10 gives no chain: a CA the proxy trusts that issued it directly)
                issuer = self.trusted_issuer(der)
            if issuer is None:
                return {"status": "unknown", "why": "; ".join(notes) or "the issuer's certificate is not known"}
            (work / "issuer.pem").write_text(ssl.DER_cert_to_PEM_cert(issuer))
            for method, urls in (("ocsp", details["ocsp"]), ("crl", details["crl"])):
                for url in urls[:REVOCATION_URLS]:
                    try:
                        result = (self.ocsp if method == "ocsp" else self.crl)(url, work, private, deadline, tag)
                    except RevocationUnknown as exc:
                        notes.append(f"{method.upper()} {printable_text(url, 100)}: {exc}")
                        continue
                    if result["status"] != "unknown":
                        return {"method": method, "url": url, **result}
                    notes.append(f"{method.upper()} {printable_text(url, 100)}: {result['why']}")
        return {"status": "unknown", "why": "; ".join(notes)[:600] or "nobody answered"}

    def fetched(self, kind, url, tag, started, size=None, error=None):
        """One record of a fetch in the connection log."""
        if self.log:
            self.log({"event": "revocation-fetch", "method": kind, "url": url, "status": "ok" if error is None else "failed",
                      "ms": int((time.monotonic() - started) * 1000), **({"bytes": size} if size is not None else {}),
                      **({"error": error} if error else {}), **tag})

    def get(self, kind, url, tag, private, deadline, **options):
        """The bytes of URL, logged (fetch is this check's or revocation_fetch)."""
        started = time.monotonic()
        try:
            data = (self.fetch or revocation_fetch)(url, allow_private=private, deadline=min(
                deadline, time.monotonic() + REVOCATION_FETCH_SECONDS), context=self.context, **options)
        except RevocationUnknown as exc:
            self.fetched(kind, url, tag, started, error=str(exc))
            raise
        self.fetched(kind, url, tag, started, size=len(data))
        return data

    def openssl(self, args, work, data=None):
        """(exit code, output) of `openssl ARGS` in the directory WORK."""
        try:
            result = subprocess.run(["openssl", *args], cwd=work, input=data, capture_output=True, timeout=30,
                                    env={"PATH": "/usr/bin:/bin"})
        except (OSError, subprocess.SubprocessError) as exc:
            raise RevocationUnknown(f"openssl: {exc}") from None
        return result.returncode, (result.stdout + result.stderr).decode("utf-8", "replace")

    def trusted_issuer(self, der):
        """The DER of the CA among those the proxy trusts (its context's) whose name is the issuer of the certificate DER,
        or None: where Python gives no verified chain (before 3.10) and the certificate names no CA Issuers URL. Its
        signature is not checked here - the OCSP or CRL answer is checked against it, so a wrong one says nothing."""
        wanted = self.names(der)[0]
        if wanted is None or self.context is None:
            return None
        with contextlib.suppress(Exception):
            for ca in self.context.get_ca_certs(binary_form=True):
                if self.names(ca)[1] == wanted:
                    return ca
        return None

    @staticmethod
    def names(der):
        """(issuer, subject) of the certificate DER as their DER bytes (compared as they are), or (None, None)."""
        def end_of(pos):  # the element whose tag is at POS: (where its content starts, where it ends)
            length, pos = der[pos + 1], pos + 2
            if length & 0x80:
                count = length & 0x7F
                if not 0 < count <= 4:
                    raise ValueError("length")
                length, pos = int.from_bytes(der[pos:pos + count], "big"), pos + count
            if pos + length > len(der):
                raise ValueError("short")
            return pos, pos + length
        try:
            pos = end_of(end_of(0)[0])[0]   # Certificate -> TBSCertificate's content
            if der[pos] == 0xA0:            # [0] version
                pos = end_of(pos)[1]
            pos = end_of(pos)[1]            # serial
            pos = end_of(pos)[1]            # signature algorithm
            after = end_of(pos)[1]
            issuer, pos = der[pos:after], after
            pos = end_of(pos)[1]            # validity
            return issuer, der[pos:end_of(pos)[1]]
        except (IndexError, ValueError):
            return None, None

    def issuer_of(self, details, private, deadline, tag, notes, work):
        """The DER of the issuer's certificate from the certificate's CA Issuers URL (DER or PEM), or None: the one
        that signed WORK/leaf.pem (issued). The URL is plain http and nobody verified this chain (a resumed session,
        Python before 3.10): an answer taken as it came made whoever answers there the issuer - a CA of the same
        name with their own key, whose OCSP answer then verified against it ("good" for a certificate its CA
        withdrew, "revoked" for any; review 0.2.80 a)."""
        import ssl
        for url in details["issuers"][:REVOCATION_URLS]:
            try:
                data = self.get("issuer", url, tag, private, deadline, limit=REVOCATION_OCSP_LIMIT)
            except RevocationUnknown as exc:
                notes.append(f"CA Issuers {printable_text(url, 100)}: {exc}")
                continue
            found = None
            if data.startswith(b"-----BEGIN"):
                with contextlib.suppress(ValueError):
                    found = ssl.PEM_cert_to_DER_cert(data.decode("ascii", "replace"))
            elif data[:1] == b"\x30":
                found = data
            if found is not None and self.issued(found, work):
                return found
            notes.append(f"CA Issuers {printable_text(url, 100)}: " + (
                "the certificate there did not issue this one" if found is not None else "the answer is no certificate"))
        return None

    def issued(self, issuer, work):
        """True where the certificate ISSUER (DER) signed WORK/leaf.pem: `openssl verify` with ISSUER as the one trust
        anchor (-trusted: no CA file, directory or store of the system's beside it), whatever the date."""
        import ssl
        try:
            (work / "candidate.pem").write_text(ssl.DER_cert_to_PEM_cert(issuer))
            code, _ = self.openssl(["verify", "-partial_chain", "-no_check_time", "-trusted", "candidate.pem", "leaf.pem"],
                                   work)
        except (OSError, ValueError, RevocationUnknown):
            return False
        return code == 0

    @staticmethod
    def seconds(text):
        """The time of an openssl date ("Dec 12 16:49:33 2026 GMT") as seconds, or None."""
        import ssl
        try:
            return ssl.cert_time_to_seconds(text.strip())
        except (ValueError, OverflowError):
            return None

    @staticmethod
    def iso(seconds):
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds)) if seconds is not None else None

    def ocsp(self, url, work, private, deadline, tag):
        """The OCSP answer of the responder at URL for work/leaf.pem (issuer: work/issuer.pem): the request is made by
        openssl, the response fetched and verified by it against the issuer alone (the responder's own certificate must
        be the issuer's or one it signed). A response that cannot be verified is unknown, never good."""
        code, text = self.openssl(["ocsp", "-issuer", "issuer.pem", "-cert", "leaf.pem", "-no_nonce", "-reqout", "req.der"],
                                  work)
        if code or not (work / "req.der").is_file():
            raise RevocationUnknown("the OCSP request could not be made")
        data = self.get("ocsp", url, tag, private, deadline, body=(work / "req.der").read_bytes(),
                        content_type="application/ocsp-request", limit=REVOCATION_OCSP_LIMIT)
        (work / "resp.der").write_bytes(data)
        code, text = self.openssl(["ocsp", "-respin", "resp.der", "-issuer", "issuer.pem", "-cert", "leaf.pem", "-CAfile",
                                   "issuer.pem", "-partial_chain"], work)
        if "Response verify OK" not in text:
            reason = next((line.strip() for line in text.splitlines() if "rror" in line or "ailure" in line), "")
            return {"status": "unknown", "why": "the OCSP response is not verifiable" + (f" ({printable_text(reason, 120)})"
                                                                                       if reason else "")}
        found = OCSP_STATUS.search(text)
        if not found or found[1] == "unknown":
            return {"status": "unknown", "why": "the responder does not know the certificate"}

        def field(name):
            seen = re.search(rf"^\s*{name}: (.+?)\s*$", text, re.M)
            return seen[1] if seen else None
        later, at = self.seconds(field("Next Update") or ""), self.seconds(field("Revocation Time") or "")
        result = {"status": found[1], "next_update": self.iso(later), "_until": later}
        if found[1] == "revoked":
            result.update({"reason": field("Reason") or "unspecified", "revoked_at": self.iso(at)})
        return result

    def crl(self, url, work, private, deadline, tag):
        """The CRL of URL for work/leaf.pem: fetched (kept by URL until its next update), then `openssl verify -crl_check`
        against the issuer alone - the CRL's signature, its issuer and the certificate's serial in it."""
        now = self.clock()
        with self.lock:
            kept = self.crls.get(url)
        if kept is None or kept[0] <= now:
            data = self.get("crl", url, tag, private, deadline, limit=REVOCATION_CRL_LIMIT)
            form = "DER" if data[:1] == b"\x30" else "PEM"
            (work / "crl.in").write_bytes(data)
            code, text = self.openssl(["crl", "-inform", form, "-in", "crl.in", "-noout", "-nextupdate"], work)
            later = self.seconds(text.partition("nextUpdate=")[2]) if code == 0 else None
            if code or later is None:
                return {"status": "unknown", "why": "the answer is no CRL (or has no next update)"}
            if later <= now:
                return {"status": "unknown", "why": f"the CRL is out of date (its next update was {self.iso(later)})"}
            self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            kept = (min(later, now + REVOCATION_MAX_AGE), self.directory / f"crl-{hashlib.sha256(url.encode()).hexdigest()[:24]}.pem",
                    later)
            code, text = self.openssl(["crl", "-inform", form, "-in", "crl.in", "-outform", "PEM", "-out", str(kept[1])], work)
            if code:
                return {"status": "unknown", "why": "the answer is no CRL"}
            with self.lock:
                self.crls[url] = kept
                while len(self.crls) > REVOCATION_CRLS:
                    old = self.crls.pop(next(iter(self.crls)))
                    with contextlib.suppress(OSError):
                        old[1].unlink()
        code, text = self.openssl(["verify", "-crl_check", "-partial_chain", "-no_check_time", "-CAfile", "issuer.pem",
                                   "-CRLfile", str(kept[1]), "leaf.pem"], work)
        later = {"next_update": self.iso(kept[2]), "_until": kept[2]}
        if code == 0:
            return {"status": "good", **later}
        if "error 23 " in text:
            return {"status": "revoked", **later, **self.crl_entry(kept[1], work)}
        found = re.search(r"error \d+ at \d+ depth lookup: (.+)", text)
        return {"status": "unknown", "why": f"the CRL cannot be used ({printable_text(found[1] if found else text.strip(), 120)})"}

    def crl_entry(self, path, work):
        """{"reason", "revoked_at"} of the certificate work/leaf.pem in the CRL at PATH (what openssl prints of its entry)."""
        code, text = self.openssl(["x509", "-in", "leaf.pem", "-noout", "-serial"], work)
        serial = text.partition("serial=")[2].strip()
        code, listing = self.openssl(["crl", "-in", str(path), "-noout", "-text"], work)
        try:
            wanted = int(serial, 16)
        except ValueError:
            return {"reason": "unspecified", "revoked_at": None}
        for block in listing.split("Serial Number: ")[1:]:
            head, _, rest = block.partition("\n")
            try:
                if int(head.strip(), 16) != wanted:
                    continue
            except ValueError:
                continue
            entry = rest.split("Serial Number: ")[0].split("Signature Algorithm:")[0]
            date = re.search(r"Revocation Date: (.+)", entry)
            reason = re.search(r"CRL Reason Code: *\n\s*(.+)", entry)
            words = reason[1].strip().split() if reason else []
            return {"reason": (words[0].lower() + "".join(word.capitalize() for word in words[1:])) if words else "unspecified",
                    "revoked_at": self.iso(self.seconds(date[1])) if date else None}
        return {"reason": "unspecified", "revoked_at": None}


UPSTREAM_CA_LIMIT = 256 << 10   # bytes of a CA file --upstream-ca reads
UPSTREAM_CA_ITEMS = 64          # hosts given a CA (or passed unopened) during one run, each
CA_CERTIFICATE = LazyRegex(r"-----BEGIN CERTIFICATE-----[A-Za-z0-9+/=\s]{1,16384}?-----END CERTIFICATE-----")


def tls_host(value, what="--no-inspect"):
    """VALUE as the host of --no-inspect and --upstream-ca: a host name or *.DOMAIN, lower case (an address too); ValueError
    says what it takes."""
    text = str(value or "").strip().lower().rstrip(".")
    name = text[2:] if text.startswith("*.") else text
    try:
        decide_host(name)
    except ValueError:
        raise ValueError(f"{what} expects a host name or *.DOMAIN: {printable_text(value, 80)}") from None
    return text


def upstream_ca_item(value):
    """(HOST, FILE) of the --upstream-ca VALUE "HOST=FILE": HOST a name or *.DOMAIN (lower case), FILE the CA's path (the
    file is read by read_upstream_ca). ValueError says what it takes."""
    host, equals, path = str(value or "").partition("=")
    if not equals or not path.strip():
        raise ValueError(f"--upstream-ca takes HOST=FILE (HOST a name or *.DOMAIN, FILE a PEM file of the CA that signed "
                         f"its certificate), not {printable_text(value, 80)}")
    return tls_host(host, "--upstream-ca"), path.strip()


def read_upstream_ca(path):
    """The CA certificates of the PEM file PATH (yours, on this host), as one PEM text: only the certificates are kept of the
    file (a key in it is never read on), checked as OpenSSL loads them. ValueError says why it is none."""
    import ssl
    target = Path(os.path.expanduser(str(path)))
    try:
        if not target.is_file():
            raise ValueError(f"--upstream-ca: {printable_text(path, 200)} is not a file")
        if target.stat().st_size > UPSTREAM_CA_LIMIT:
            raise ValueError(f"--upstream-ca: {printable_text(path, 200)} is larger than {UPSTREAM_CA_LIMIT >> 10} KiB")
        text = target.read_text(encoding="ascii", errors="replace")
    except OSError as exc:
        raise ValueError(f"--upstream-ca: {printable_text(path, 200)} cannot be read ({exc.strerror or exc})") from None
    found = CA_CERTIFICATE.findall(text)
    if not found or len(found) > 32:
        raise ValueError(f"--upstream-ca: {printable_text(path, 200)} holds no CA certificate in PEM form (1 to 32 "
                         "-----BEGIN CERTIFICATE----- blocks)")
    pem = "\n".join(block.strip() for block in found) + "\n"
    try:
        ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).load_verify_locations(cadata=pem)
    except ssl.SSLError as exc:
        raise ValueError(f"--upstream-ca: {printable_text(path, 200)} is no certificate OpenSSL reads ({exc})") from None
    return pem


HOST_NAME = LazyRegex(r"(?=.{1,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)*"
                       r"[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?")


def question_name(name):
    """NAME as a question may show it: a plain host name (letters, digits, - and _, IDNs as punycode),
    lower case; None for anything else (control characters, spaces, unicode: what could mislead)."""
    if not isinstance(name, str):
        return None
    name = name.rstrip(".").lower()
    return name if HOST_NAME.fullmatch(name) else None


printable_text = AGENT_HELPERS.printable_text  # TEXT with everything but printable ASCII percent-escaped


def client_hello_sni(data):
    """("tls", name or None) for a complete TLS ClientHello at the start of DATA, ("partial", None) while
    more is needed, ("other", None) for anything else."""
    if len(data) < 5:
        return ("partial", None) if data and data[0] == 0x16 else ("other", None)
    if data[0] != 0x16 or data[1] != 3:
        return "other", None
    length = struct.unpack("!H", data[3:5])[0]
    if len(data) < 5 + length:
        return "partial", None
    try:
        body = data[5:5 + length]
        if body[0] != 1:
            return "tls", None
        pos = 4 + 2 + 32
        pos += 1 + body[pos]                                   # session id
        pos += 2 + struct.unpack("!H", body[pos:pos + 2])[0]   # cipher suites
        pos += 1 + body[pos]                                   # compression methods
        end = pos + 2 + struct.unpack("!H", body[pos:pos + 2])[0]
        pos += 2
        while pos + 4 <= end:
            kind, size = struct.unpack("!HH", body[pos:pos + 4])
            pos += 4
            if kind == 0:  # server_name: list length, type 0 (host_name), name length, name
                # Exactly one host_name that fills its list and its extension, as OpenSSL takes it - what a server
                # reads. A name length past the extension read on into the next one, and a first entry of another
                # type was taken for the name where a server that skips it reads the host_name behind it (the user's
                # security check 2026-12-13, P3): such a list names no server here.
                listed, entry, name_length = struct.unpack("!HBH", body[pos:pos + 5])
                if entry != 0 or not name_length or listed != name_length + 3 or size != listed + 2 or pos + size > end:
                    return "tls", None
                return "tls", body[pos + 5:pos + 5 + name_length].decode("ascii")
            pos += size
    except (IndexError, struct.error, UnicodeDecodeError):
        pass
    return "tls", None


def first_bytes_state(data):
    """"complete" once DATA shows what a client speaks; "more" while it is only the start of a TLS
    record, of an HTTP method or of an SSH banner (a client that sends those piece by piece is waited
    for, never waved through as something else)."""
    data = LEADING_CRLF.sub(b"", data)  # servers skip empty lines before a request line (RFC 9112 2.2)
    if not data:
        return "more"
    if data[0] == 0x16:
        return "more" if client_hello_sni(data)[0] == "partial" else "complete"
    if len(data) < 4 and b"SSH-".startswith(data):
        return "more"
    if re.fullmatch(rb"[A-Za-z]{1,10} ?", data):  # a method (in any case), and its space, without a target yet
        return "more"
    return "complete"


def original_destination(sock):
    """(address, port) the agent connected to before the redirect."""
    if sock.family == socket.AF_INET6:
        raw = sock.getsockopt(socket.IPPROTO_IPV6, 80, 28)  # IP6T_SO_ORIGINAL_DST
        return str(ipaddress.IPv6Address(raw[8:24])), struct.unpack("!H", raw[2:4])[0]
    raw = sock.getsockopt(socket.SOL_IP, 80, 16)  # SO_ORIGINAL_DST
    return socket.inet_ntoa(raw[4:8]), struct.unpack("!H", raw[2:4])[0]


# The loopback addresses at which the sandbox reaches the host's ports (pasta's forwards, the relay): only these.
# Another 127.x address is the sandbox's own, where the agent can listen itself.
HOST_LOOPBACK = ("127.0.0.1", "::1")


def hold_unserved_loopback(ports):
    """[socket]: for each host port forwarded at the start, [::1]:PORT taken here when pasta does not serve it there
    (a host without IPv6 gives pasta none). Otherwise the agent could listen at [::1]:PORT itself, and the proxy,
    which counts ::1 as the host's (HOST_LOOPBACK), would hand that port's Git login to it. Held, never listening,
    until the run ends: a connection there is refused."""
    held = []
    for port in ports:
        sock = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
        try:
            sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            sock.bind(("::1", int(port)))
        except OSError:  # pasta serves it (EADDRINUSE), or there is no IPv6 loopback at all: nothing to hold
            sock.close()
            continue
        held.append(sock)
    return held


def allowed_destination(allow, address, port):
    """True if the firewall lets the proxy reach ADDRESS:PORT (ALLOW from the launcher's proxy.json), and the kill
    switch (its "cut", see cut_allows) does too. A destination the human allowed "once" is not in this list
    (once_allowed)."""
    if not cut_allows(allow.get("cut"), address, port):
        return False
    ip = ipaddress.ip_address(address)
    if ip.is_loopback:
        return str(ip) in HOST_LOOPBACK and port in allow.get("loopback", [])
    if str(ip) in (allow.get("hidden") or ()):
        # This host itself (launcher.host_hidden: the Mac's loopback in podman machine, a gateway to the host): neither
        # everything nor a range reaches it, only a pair the human named - as the firewall holds it.
        return any(ip == ipaddress.ip_address(a) and port == p for a, p in allow.get("tcp", []))
    if allow.get("all"):
        return True
    if any(ip in ipaddress.ip_network(net, strict=False) for net in allow.get("nets", [])):
        return True
    if port == 443 and any(ip in ipaddress.ip_network(net, strict=False) for net in allow.get("https", [])):
        return True
    return any(ip == ipaddress.ip_address(a) and port == p for a, p in allow.get("tcp", []))


def once_allowed(answer, allow, address, port):
    """True for the connection whose own question got ANSWER "allow", scope "once", while the supervisor holds
    ADDRESS:PORT open for it (ALLOW's "once": RuntimeNetwork.allow_once) and the kill switch lets it pass.

    Security review SAI-15: "once" used to put the address and port into the proxy's allow-list for ONCE_SECONDS, and
    every other connection of the sandbox to it passed in that time without a question - another process's, another
    TLS name on the same address. Now only a connection that waited for the question passes on its answer; any other
    finds the destination not allowed and asks for itself. (Without the proxy, --no-proxy, the firewall's rule is
    all there is: the address and port are open to the sandbox for those seconds, as the question's help says.)"""
    if not isinstance(answer, dict) or answer.get("decision") != "allow" or answer.get("scope") != "once":
        return False
    if not cut_allows(allow.get("cut"), address, port):
        return False
    try:
        ip = ipaddress.ip_address(address)
        return any(ip == ipaddress.ip_address(a) and port == p for a, p in allow.get("once", []))
    except (ValueError, TypeError):
        return False


def by_name_allowed(allow, address, port, name):
    """True while ALLOW (the proxy's allow-list) holds ADDRESS:PORT open for connections that name NAME: opened because
    NAME, released for the run, proved to be served there (RuntimeNetwork.allow_by_name) - and the kill switch lets it
    pass. Such a connection must still prove NAME itself (its certificate, its Host header): ProxyServer.handle."""
    if not isinstance(name, str) or not cut_allows(allow.get("cut"), address, port):
        return False
    try:
        ip = ipaddress.ip_address(address)
        return any(ip == ipaddress.ip_address(entry[0]) and port == entry[1] and name in entry[2]
                   for entry in allow.get("by_name", []) if isinstance(entry, list) and len(entry) == 3)
    except (ValueError, TypeError):
        return False


# Dial first, the proxy's side (runtime.PROBE_CHAIN): the SYN of a client's connection to what an address range or an
# address and port let through waits in the firewall until the proxy dialed the destination itself.
# The answer must be in the firewall before a connect scan's second SYN (CI 15 of 0.2.84: a look every 200 ms let
# nmap -sT see a closed port filtered). nmap's timeout falls to its min_rtt_timeout (100 ms; 50 ms with -T5) once a
# port answered at once: one known open (its connection reaches the proxy: arrived), closed or unreachable (an answer
# of the last PROBE_SECONDS: a dial that recent). It then closes the first socket and connects once more - the kernel's
# own SYN retransmit after 1 s never comes. So a look every 20 ms while a scan may be on (PROBE_BUSY after a dial or
# such a connection, which wakes the look at once), every 200 ms else: each look walks the kernel's whole table of
# connections (about 1 ms on a large host), whatever few the sandbox has.
PROBE_LOOK = 0.02     # seconds between two looks at the sockets that wait for a dial (/proc/net/tcp, tcp6): busy
PROBE_IDLE_LOOK = 0.2  # ... and while nothing was dialed for PROBE_BUSY
PROBE_BUSY = 60.0     # (longer than a closed or unreachable answer is kept: runtime.PROBE_SECONDS)
PROBE_TIMEOUT = 5.0   # a dial without an answer this long: filtered (the client's SYN stays dropped, as a firewall's)
PROBE_AT_ONCE = 256   # dials at once (non-blocking: one thread, a poll)
PROBE_KEEP = 10.0     # an open dial waits this long for the connection it was made for (its client's next SYN)
PROBE_KEPT = 512      # open dials kept at once
PROBE_FAILURES = {errno.ECONNREFUSED: "closed", errno.EHOSTUNREACH: "unreachable", errno.ENETUNREACH: "unreachable",
                  errno.EHOSTDOWN: "unreachable", errno.ENETDOWN: "unreachable"}


class SynProbe:
    """Dial first, the connection proxy's side (review of ARTEX r2, finding 1: a connect scan saw every port of an
    allowed address open). The sandbox's sockets waiting in SYN_SENT for what the firewall holds for a dial (wanted: an
    address range, an address and port, every destination, an answer "once", a name proven there - not HTTPS of an
    allowed name) are dialed from here, without blocking, PROBE_AT_ONCE at a time; REPORT(kind, details) tells the
    supervisor the answer ("probed": open, closed, unreachable; ProbeResults puts it into the firewall), which the
    client's next SYN gets. An open dial is kept PROBE_KEEP seconds and is the connection the proxy then uses (take):
    the destination sees one connection, not a dial and then another. A dial without an answer is "filtered": nothing
    is reported, the SYN stays dropped. Each answer holds PROBE_SECONDS (the proxy's own dial corrects an open one:
    correct). One record per dial in the connection log (SERVER.log). PROC: where /proc is; OWN: the users whose
    sockets are the proxy's own (never dialed for). Neither /proc/net/tcp nor tcp6 readable: REPORT("probe-off") once
    and the supervisor lets every such SYN through to the proxy, as before dial first."""

    def __init__(self, server, report, proc=Path("/proc"), clock=time.monotonic, own=(PROXY_UID,)):
        self.server, self.report, self.proc, self.clock, self.own = server, report, Path(proc), clock, set(own)
        self.lock = threading.Lock()
        # KNOWN {(address, port): (state, until)}: answered, not dialed again before UNTIL; FLIGHT {(address, port):
        # (socket, started)}: dialing; KEPT {(address, port): [(socket, since)]}: open, for the connections that follow.
        self.known, self.flight, self.kept, self.poller, self.fds, self.off = {}, {}, {}, select.poll(), {}, False
        self.busy_until, self.woken = float("-inf"), threading.Event()  # (the fast looks: pace, arrived)
        self.looked = False  # (the tables were read once: whether they can be is known - "probe-off" otherwise)
        # NAMED: --llm's server (dial_first_named): passes the firewall at once, never dialed, never said closed.
        self.named = set(dial_first_named((getattr(server, "config", None) or {}).get("llm")))

    def waiting(self):
        """{(address, port)} the sandbox's TCP sockets wait for in SYN_SENT, not the proxy's own (OWN), outside its
        loopback (the redirect leaves that alone); None when neither table can be read."""
        found, read = set(), False
        for name in ("tcp", "tcp6"):
            try:
                lines = (self.proc / "net" / name).read_text().splitlines()[1:]
            except OSError:
                continue
            read = True
            for line in lines:
                if " 02 " not in line:  # (the state's column alone has it: most lines are skipped unsplit)
                    continue
                fields = line.split()
                if len(fields) < 8 or fields[3] != "02":  # (SYN_SENT)
                    continue
                try:
                    if int(fields[7]) in self.own:
                        continue
                    address, port = Attribution.endpoint(fields[2])
                    ip = ipaddress.ip_address(address)
                except (ValueError, IndexError):
                    continue
                if not (ip.is_loopback or ip.is_unspecified or ip.is_multicast):
                    found.add((address, port))
        return found if read else None

    @staticmethod
    def wanted(address, port, allow):
        """Whether the firewall holds a SYN to ADDRESS:PORT for a dial (runtime.gate_lines) by ALLOW (the proxy's
        allow-list): allowed (an address range, an address and port, everything), "once", or by a proven name - not
        HTTPS of an allowed name, which goes to the proxy at once."""
        try:
            ip = ipaddress.ip_address(address)
            if port == 443 and any(ip in ipaddress.ip_network(net, strict=False) for net in allow.get("https", [])):
                return False
            if allowed_destination(allow, address, port):
                return True
            if str(ip) in (allow.get("hidden") or ()) and (allow.get("all") or any(
                    ip in ipaddress.ip_network(net, strict=False) for net in allow.get("nets", []))):
                return True  # (this host itself, which the firewall holds for a dial: refused there, a closed port)
            pairs = [*allow.get("once", []), *(entry[:2] for entry in allow.get("by_name", []) if isinstance(entry, list))]
            return any(ip == ipaddress.ip_address(str(a)) and port == int(p) for a, p in pairs)
        except (ValueError, TypeError):
            return False

    @staticmethod
    def may_want(allow):
        """Whether ALLOW (the proxy's allow-list) holds anything wanted could be True for: everything, an address range,
        an address and port, an answer "once" or an address opened by name. Without any of them the firewall holds no SYN
        for a dial (an allowed name's HTTPS goes to the proxy at once), and a look need not read the socket tables."""
        return bool(allow.get("all") or allow.get("nets") or allow.get("tcp") or allow.get("once") or
                    allow.get("by_name"))

    def pace(self):
        """Seconds to the next look: PROBE_LOOK while a scan may be on (PROBE_BUSY), else PROBE_IDLE_LOOK."""
        return PROBE_LOOK if self.clock() < self.busy_until else PROBE_IDLE_LOOK

    def arrived(self, address, port):
        """A connection to ADDRESS:PORT reached the proxy: one the firewall let through at once (an open answer) is a
        port of a scan that answered fast - its other ports' SYNs wait now. Looked for at once, then every
        PROBE_LOOK."""
        try:
            if ipaddress.ip_address(address).is_loopback or not self.wanted(address, port, self.server.allow()):
                return
        except ValueError:
            return
        self.busy_until = self.clock() + PROBE_BUSY
        self.woken.set()

    def look(self):
        """One look: drop what expired, dial what waits and nobody dialed yet. False once dial first cannot work."""
        now = self.clock()
        stale = []
        with self.lock:
            self.known = {key: entry for key, entry in self.known.items() if entry[1] > now}
            for key in list(self.kept):
                fresh = [(sock, since) for sock, since in self.kept[key] if now - since < PROBE_KEEP]
                stale += [sock for sock, since in self.kept[key] if now - since >= PROBE_KEEP]
                if fresh:
                    self.kept[key] = fresh
                else:
                    del self.kept[key]
        for sock in stale:  # (nobody came for it: ended cleanly, a FIN)
            self.close(sock)
        allow = self.server.allow()
        if self.looked and not self.may_want(allow):
            return True  # (nothing is held for a dial: the tables are not read - a look costs ms of the kernel's time)
        waiting = self.waiting()
        if waiting is None:
            if not self.off:
                self.off = True
                self.report("probe-off", {"why": "the proxy cannot read /proc/net/tcp"})
            return False
        self.looked = True
        for key in sorted(waiting):
            if len(self.flight) >= PROBE_AT_ONCE:
                break
            with self.lock:
                if key in self.known or key in self.flight:
                    continue
            if key not in self.named and self.wanted(*key, allow):
                self.busy_until = now + PROBE_BUSY
                self.dial(key)
        return True

    def dial(self, key):
        """Start the dial of KEY (address, port), without waiting."""
        address, port = key
        sock = socket.socket(socket.AF_INET6 if ":" in address else socket.AF_INET, socket.SOCK_STREAM)
        sock.setblocking(False)
        code = sock.connect_ex((address, port))
        if code in (errno.EINPROGRESS, errno.EAGAIN, errno.EALREADY):
            with self.lock:
                self.flight[key] = (sock, self.clock())
            self.fds[sock.fileno()] = key
            self.poller.register(sock, select.POLLOUT)
            return
        self.finish(key, code, sock, self.clock())

    def settle(self, wait=None):
        """Wait up to WAIT seconds (pace) for the dials under way - without any, for a connection that arrived; finish
        those that answered and those past PROBE_TIMEOUT."""
        wait = self.pace() if wait is None else wait
        if not self.fds:
            self.woken.wait(wait)
            self.woken.clear()
        else:
            for fd, _ in self.poller.poll(wait * 1000):
                key = self.fds.get(fd)
                entry = self.flight.get(key) if key is not None else None
                if entry is not None:
                    self.finish(key, entry[0].getsockopt(socket.SOL_SOCKET, socket.SO_ERROR), entry[0], entry[1])
        now = self.clock()
        for key, (sock, started) in list(self.flight.items()):
            if now - started >= PROBE_TIMEOUT:
                self.finish(key, errno.ETIMEDOUT, sock, started)

    def finish(self, key, code, sock, started):
        """KEY's dial ended with CODE (0: open, an errno): kept or closed, known, reported, recorded once."""
        address, port = key
        with self.lock:
            self.flight.pop(key, None)
        if self.fds.pop(sock.fileno(), None) is not None:
            with contextlib.suppress(KeyError, ValueError, OSError):
                self.poller.unregister(sock)
        state = "open" if code == 0 else PROBE_FAILURES.get(code, "filtered")
        now = self.clock()
        kept = False
        with self.lock:
            self.known[key] = (state, now + PROBE_SECONDS[state])
            if state == "open" and sum(len(entries) for entries in self.kept.values()) < PROBE_KEPT:
                self.kept.setdefault(key, []).append((sock, now))
                kept = True
        if not kept:
            self.close(sock)
        if state != "filtered":
            self.report("probed", {"address": address, "port": port, "state": state})
        destination = f"[{address}]:{port}" if ":" in address else f"{address}:{port}"
        record = {"destination": destination, "stage": "probe", "ms": int((now - started) * 1000)}
        with contextlib.suppress(Exception):  # (a record is never worth the dial's thread)
            if state == "open":
                self.server.log({**record, "event": "probe", "state": "open"})
            else:
                failure = OSError(code, os.strerror(code)) if code != errno.ETIMEDOUT else socket.timeout()
                self.server.log({**record, "event": "error", "error": f"probe: {state} ({failure})",
                                 **upstream_failure(failure)})

    def take(self, address, port):
        """The open dial kept for ADDRESS:PORT (blocking again, as a connection the proxy made), or None: none kept, or
        the destination closed it meanwhile."""
        key = (str(address), int(port))
        while True:
            with self.lock:
                entries = self.kept.get(key)
                if not entries:
                    return None
                sock, _ = entries.pop(0)
                if not entries:
                    del self.kept[key]
            try:
                if sock.recv(1, socket.MSG_PEEK | socket.MSG_DONTWAIT) == b"":
                    self.close(sock)  # (closed by the destination: the next one, or a dial of the proxy's own)
                    continue
            except (BlockingIOError, InterruptedError):
                pass
            except OSError:
                self.close(sock)
                continue
            sock.settimeout(30)
            return sock

    def correct(self, address, port, state="closed"):
        """The proxy's own dial to ADDRESS:PORT found STATE (a closed port, where dial first had found it open): known
        and reported so, the client's next SYN gets it."""
        key = (str(address), int(port))
        if key in self.named:
            return
        with self.lock:
            if self.known.get(key, (None,))[0] == state:
                return
            self.known[key] = (state, self.clock() + PROBE_SECONDS[state])
        self.report("probed", {"address": key[0], "port": key[1], "state": state})

    @staticmethod
    def close(sock):
        with contextlib.suppress(OSError):
            sock.shutdown(socket.SHUT_WR)
        with contextlib.suppress(OSError):
            sock.close()

    def run(self, stop):
        """Look and dial until STOP is set (a look that fails is made again) or dial first cannot work."""
        while not stop.is_set():
            try:
                if not self.look():
                    return
                self.settle()
            except Exception:  # noqa: BLE001 - the next look tries again; the client's SYN comes again meanwhile
                time.sleep(PROBE_IDLE_LOOK)


# (responses/compact: the Responses API's compaction - Codex's remote compaction -, a model call that says its usage)
MODEL_PATHS = LazyRegex(r"/(?:v1/messages|v1/responses|v1/chat/completions|v1/completions|backend-api/codex/responses|"
                         r"responses/compact|responses|chat/completions)(?:\?|$)")
USAGE_KEYS = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens",
              "prompt_tokens", "completion_tokens", "total_tokens", "reasoning_tokens", "cached_tokens",
              "ephemeral_1h_input_tokens")


def is_model_request(path):
    """True for the paths of model APIs (Anthropic, OpenAI and compatible ones)."""
    return bool(MODEL_PATHS.search(path or ""))


def credential_headers(headers):
    """Lower-case names of the credential headers a request carried (their values are never logged)."""
    return sorted({name.lower() for name, _ in headers if SECRET_HEADER.search(name)})


class LineBuffer:
    """A stream's line kept back until its line break comes: its pieces in a list, each new payload searched for a line
    break alone. Joining the line kept back with every piece and splitting all of it again was quadratic in the line's
    length (one long data: line in 16 KiB records: gigabytes copied in the proxy's connection thread; review B12)."""
    __slots__ = ("pieces", "size")

    def __init__(self, data=b""):
        self.pieces, self.size = ([bytes(data)] if data else []), len(data)

    def __len__(self):
        return self.size

    def lines(self, payload):
        """The whole lines PAYLOAD ends (without their line break), the first with what was kept back; what follows
        the last line break is kept."""
        if b"\n" not in payload:
            if payload:
                self.pieces.append(bytes(payload))
                self.size += len(payload)
            return []
        found = payload.split(b"\n")
        if self.pieces:
            found[0] = b"".join(self.pieces) + found[0]
        rest = found.pop()
        self.pieces, self.size = ([rest] if rest else []), len(rest)
        return found

    def take(self):
        """What is kept back, given away."""
        data = b"".join(self.pieces)
        self.pieces, self.size = [], 0
        return data

    def trim(self, keep):
        """Only the last KEEP bytes kept: the oldest pieces dropped, the oldest one left cut at its front."""
        while self.pieces and self.size - len(self.pieces[0]) >= keep:
            self.size -= len(self.pieces.pop(0))
        if self.size > keep:
            self.pieces[0] = self.pieces[0][self.size - keep:]
            self.size = keep


class UsageScanner:
    """Model and token usage from a model API's answer, streamed (server-sent events) or not, read from all
    of it (not only the logged part); the largest value of each counter wins (streams repeat them)."""
    LIMIT = 8 << 20

    def __init__(self):
        self.model, self.usage, self.pending, self.seen = None, {}, LineBuffer(), 0
        self.cost = None  # what the provider says the request cost (OpenRouter's usage.cost, Melious' billing_cost)

    def _cost(self, value):
        if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < 1e6:
            self.cost = max(self.cost or 0.0, float(value))

    def _take(self, value):
        if isinstance(value, dict):
            if isinstance(value.get("model"), str) and not self.model:
                self.model = value["model"][:100]
            usage = value.get("usage")
            self._cost(value.get("billing_cost"))
            if isinstance(usage, dict):
                self._cost(usage.get("cost"))
                details = usage.get("cost_details")
                upstream = details.get("upstream_inference_cost") if isinstance(details, dict) else None
                if usage.get("is_byok") is True and isinstance(upstream, (int, float)) and \
                        not isinstance(upstream, bool) and 0 <= upstream < 1e6:
                    # OpenRouter on your own provider key (BYOK): cost is OpenRouter's fee, the provider behind it
                    # charged cost_details.upstream_inference_cost: both are spent
                    own = usage.get("cost")
                    own = own if isinstance(own, (int, float)) and not isinstance(own, bool) and 0 <= own < 1e6 else 0
                    self._cost(float(own) + float(upstream))
                for key in USAGE_KEYS:
                    number = usage.get(key)
                    if isinstance(number, int) and not isinstance(number, bool) and number >= 0:
                        self.usage[key] = max(self.usage.get(key, 0), number)
                for detail in ("input_tokens_details", "output_tokens_details", "prompt_tokens_details",
                               "completion_tokens_details", "cache_creation"):
                    if isinstance(usage.get(detail), dict):
                        self._take({"usage": usage[detail]})
            for nested in value.values():
                if isinstance(nested, dict):
                    self._take(nested)

    def feed(self, data):
        self.seen += len(data)
        late = self.seen > self.LIMIT  # past it only the lines with "usage" (the stream's last counts) are read
        lines = self.pending.lines(data)
        if late and len(self.pending) > self.LIMIT:
            self.pending = LineBuffer()  # one line that long holds no usage worth reading
        for line in lines:
            line = line.strip()
            if late and (b'"usage"' not in line or len(line) > self.LIMIT):
                continue
            if line.startswith(b"data:"):
                line = line[5:].strip()
            if line.startswith(b"{") and (b'"usage"' in line or b'"model"' in line[:200]):
                with contextlib.suppress(ValueError, RecursionError):
                    self._take(json.loads(line))

    def result(self):
        rest = self.pending.take()
        if rest.strip().startswith(b"{"):
            with contextlib.suppress(ValueError, RecursionError):
                self._take(json.loads(rest))
        if not self.usage:
            return None
        return {"model": self.model, "usage": dict(self.usage), **({"cost": self.cost} if self.cost is not None else {})}


class WebSocketUsage:
    """The model requests of a WebSocket the proxy relays - the Responses API over a WebSocket, Codex's default (one
    connection for many turns: each a response.create of the client answered by the server's events up to
    response.completed, which says its usage): the server's frames (RFC 6455) read as they pass, each message that
    says a response's usage counted once (METER.record, as an HTTP request's answer is; the response's id keeps a
    repeated one from counting twice). feed() gets the server's bytes and returns True once a turn paid per token used
    up a budget: the relay ends the connection then, between two turns - the next handshake is refused before it goes
    out. Never raises; a frame it cannot read (compressed: the proxy takes the offer off a metered handshake) is
    passed over."""
    LIMIT = 8 << 20   # bytes of one message kept whole; of a longer one its start and its end (where the usage is)
    START, TAIL = 4096, 1 << 20
    SEEN = 256        # the response ids kept against counting one twice
    KEPT = re.compile(rb'"(id|model)"\s*:\s*"([^"\\]{1,200})"')

    def __init__(self, meter, origin, billing, api, llm_target=None):
        self.meter, self.origin, self.billing, self.api, self.llm_target = meter, origin, billing, api, llm_target
        self.head, self.left, self.mask, self.offset = b"", None, None, 0
        self.control = self.fin = self.skip = False
        self.message, self.start, self.tail = None, b"", None
        self.seen, self.count, self.broken = collections.OrderedDict(), 0, False

    def feed(self, data):
        if self.broken or not data:
            return False
        try:
            return self.frames(bytes(data))
        except Exception:  # noqa: BLE001 - the count never fails the connection: past a fault it reads no more
            self.broken = True
            return False

    def frames(self, data):
        stop = False
        while data:
            if self.left is None:  # a frame's head: 2 bytes, the length's 2 or 8, the mask's 4
                self.head += data
                data = b""
                if len(self.head) < 2:
                    break
                first, second = self.head[0], self.head[1]
                size = second & 0x7F
                need = 2 + (2 if size == 126 else 8 if size == 127 else 0) + (4 if second & 0x80 else 0)
                if len(self.head) < need:
                    break
                if size >= 126:
                    size = int.from_bytes(self.head[2:4] if size == 126 else self.head[2:10], "big")
                self.mask = self.head[need - 4:need] if second & 0x80 else None
                data, self.head = self.head[need:], b""
                self.begin(first, size)
                if size:
                    continue
            else:
                piece, data = data[:self.left], data[self.left:]
                self.take(piece)
                self.left -= len(piece)
                if self.left:
                    continue
            self.left = None
            if not self.control and self.fin and self.message is not None:
                stop = self.finish() or stop
        return stop

    def begin(self, first, size):
        self.fin, opcode, self.left, self.offset = bool(first & 0x80), first & 0x0F, size, 0
        self.control = opcode >= 8
        if opcode in (1, 2):  # a text or binary message begins (a continuation, 0, goes on with it)
            self.message, self.start, self.tail, self.skip = bytearray(), b"", None, bool(first & 0x70)
        elif opcode and not self.control:
            self.message = None  # (an opcode RFC 6455 does not know: nothing read of it)

    def take(self, piece):
        if self.control or self.message is None or self.skip:
            return
        if self.mask:  # (a server's frames are never masked; a client's are)
            turn = self.offset % 4
            key = (self.mask[turn:] + self.mask[:turn]) * (len(piece) // 4 + 1)
            piece = (int.from_bytes(piece, "big") ^ int.from_bytes(key[:len(piece)], "big")).to_bytes(len(piece), "big")
            self.offset += len(piece)
        if self.tail is not None:
            self.tail += piece
            if len(self.tail) > 2 * self.TAIL:
                del self.tail[:-self.TAIL]
            return
        self.message += piece
        if len(self.message) > self.LIMIT:  # (from here on only its start and its end are kept)
            self.start, self.tail = bytes(self.message[:self.START]), bytearray(self.message[-self.TAIL:])
            self.message = bytearray()

    def document(self):
        """The message as JSON: whole, or - one longer than LIMIT - its response's id and model from its start and
        the last usage from its end."""
        if self.tail is None:
            return json.loads(bytes(self.message))
        tail = bytes(self.tail).decode("utf-8", "replace")
        at = tail.rfind('"usage"')
        if at < 0:
            return None
        colon = tail.index(":", at) + 1
        while colon < len(tail) and tail[colon] in " \t\r\n":
            colon += 1
        usage, _ = json.JSONDecoder().raw_decode(tail, colon)
        found = {}
        for name, value in self.KEPT.findall(self.start):
            found.setdefault(name.decode(), value.decode("utf-8", "replace"))
        return {"response": {**found, "usage": usage}}

    def finish(self):
        try:
            document = None if self.skip else self.document()
        except (ValueError, RecursionError):
            document = None
        finally:
            self.message, self.start, self.tail = None, b"", None
        if not isinstance(document, dict):
            return False
        scanner = UsageScanner()
        scanner._take(document)
        found = scanner.result()
        if not found:
            return False
        response = document.get("response") if isinstance(document.get("response"), dict) else document
        ident = response.get("id") if isinstance(response.get("id"), str) else None
        if ident is not None:
            if ident in self.seen:
                return False
            self.seen[ident] = True
            while len(self.seen) > self.SEEN:
                self.seen.popitem(last=False)
        model = found.get("model")
        target = self.llm_target
        self.meter.record(spend_provider(self.origin, model, getattr(self.meter, "prices", None), target), model,
                          self.billing, self.api, found.get("usage"), target.get("name") if target else None,
                          reported=spend_reported(found, self.origin, target))
        self.count += 1
        return self.billing == "api" and self.meter.refusal(self.billing) is not None
