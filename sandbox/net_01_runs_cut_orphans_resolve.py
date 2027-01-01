# Part 1 of 3 of sandbox/net.py: not a module. net.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of net.py.


LOADING = threading.RLock()  # the lazily loaded helper modules below

HERE = Path(__file__).resolve().parent
PROC = Path("/proc")
# Set in podman machine's VM for an MCP server's bridge (mcp_machine.MACHINE_SIDE_ENV, launcher.MACHINE_SIDE_ENV):
# the runs it reads are the Mac's.
MACHINE_SIDE_ENV = "SANDBOX_AI_MACHINE_SIDE"
# Where a login session's runtime directory lives (XDG_RUNTIME_DIR is /run/user/UID there).
USER_RUNTIME = Path("/run/user")
STOP_WAIT = 30
# A launcher registers (run.json "started") right after it starts; a process of that PID that started
# later than this after the registration is another one (records without "pid_start").
START_SLACK = 5
_launcher = None
_launcher_source = None  # starts.py's launcher() when starts.py loaded this module: one launcher for all of its modules
_textout = None


def launch_log():
    """launchlog.py, the one copy of this process (launcher.log)."""
    loaded = sys.modules.get("sandbox_ai_launchlog")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_launchlog", HERE / "launchlog.py")
        made = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(made)
        with LOADING:
            loaded = sys.modules.setdefault("sandbox_ai_launchlog", made)
    return loaded


LOG = launch_log()


def textout():
    global _textout
    if _textout is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_textout_for_net", HERE / "textout.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _textout is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _textout = loaded
    return _textout


def launcher():
    global _launcher
    if _launcher is None and _launcher_source is not None:
        _launcher = _launcher_source()
    if _launcher is None:
        spec = importlib.util.spec_from_file_location("agent_sandbox_for_net", HERE / "agent_sandbox.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _launcher is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _launcher = loaded
    return _launcher


_procinfo = None


def procinfo():
    """procinfo.py (start times, command lines, owners of processes): the launcher's once that is loaded, else one of
    its own - `net list`, `list` and the app's looks at the running sandboxes load no launcher for it."""
    global _procinfo
    if _launcher is not None:
        return _launcher.procinfo()
    if _procinfo is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_procinfo_for_net", HERE / "procinfo.py")
        with LOADING:
            if _procinfo is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _procinfo = loaded
    return _procinfo


def process_start(pid):
    """launcher().process_start(PID), without loading the launcher for it (a test keeps both the same)."""
    return _launcher.process_start(pid) if _launcher is not None else procinfo().start_time(pid)


def printable(text):
    """launcher().printable, without loading the launcher for it (a test keeps both the same): TEXT safe for a
    terminal, control, bidi and other non-printable characters escaped."""
    return "".join(c if c in "\n\t" or c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256
                   else f"\\u{ord(c):04x}" for c in str(text))


_liveness = None


def liveness():
    """liveness.py: whether a run whose launcher is gone has ended, and what is left of it."""
    global _liveness
    if _liveness is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_liveness_for_net", HERE / "liveness.py")
        with LOADING:
            if _liveness is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _liveness = loaded
    return _liveness


def alive(pid, start=None):
    """PID still runs, and, when its START time was recorded (run.json's pid_start), it is still that process:
    a PID reused by another process after the run ended no longer passes for the run. Unknown either way (no
    /proc, a record of an older version) counts as alive: a live run's directory must never be removed."""
    if os.environ.get(MACHINE_SIDE_ENV) == "1":
        return True  # (in podman machine's VM, for an MCP server's bridge: the Mac's processes are not seen - unknown)
    try:
        pid = int(pid)
        if pid <= 0:
            # No process's own number (a damaged record): 0 and -1 would ask about a whole process group or every
            # process, and never about the run - unknown, as a value that is no number.
            return True
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except (PermissionError, ValueError, TypeError, OverflowError):  # (a number beyond a PID: OverflowError)
        return True
    if zombie(pid):
        return False  # ended, only not reaped yet (the terminal of 0.1.93 that started it never did): signal 0 passes
    if isinstance(start, int) and not isinstance(start, bool):
        now = process_start(int(pid))
        if now is not None and now != start:
            return False
    return True


def zombie(pid):
    """PID has ended and waits to be reaped (state Z in PROC/PID/stat); False where that cannot be read (macOS)."""
    try:
        text = (PROC / str(int(pid)) / "stat").read_text(errors="replace")
    except (OSError, ValueError):
        return False
    fields = text.rpartition(")")[2].split()  # (the command's name may hold spaces and parentheses)
    return bool(fields) and fields[0] == "Z"


def ours(path):
    """PATH is a directory of this user's."""
    try:
        info = os.stat(path)
    except OSError:
        return False
    return stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()


def own_runs_dir():
    """launcher().runs_dir(), without loading the launcher: `sandbox-ai approvals`, `list` and the app read the run
    directories often, and the launcher's load was half of such a command (a test keeps both the same)."""
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    base = Path(runtime) / "sandbox-ai" if runtime and Path(runtime).is_dir() else \
        Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai"
    return base / "runs"


def run_dirs():
    """Every place a run of this user may have registered, also one started with another XDG_RUNTIME_DIR
    (or none): launcher().runs_dir() first, then $XDG_RUNTIME_DIR/sandbox-ai/runs, /run/user/UID/sandbox-ai/runs
    and the state directory's runs; each real directory once."""
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "runs"
    candidates = [own_runs_dir()]
    if os.environ.get("XDG_RUNTIME_DIR"):
        candidates.append(Path(os.environ["XDG_RUNTIME_DIR"]) / "sandbox-ai" / "runs")
    user = USER_RUNTIME / str(os.getuid())
    if ours(user) and not user.is_symlink():
        candidates.append(user / "sandbox-ai" / "runs")
    candidates.append(state)
    found, seen = [], set()
    for directory in candidates:
        real = os.path.realpath(directory)
        if real not in seen and ours(directory):
            seen.add(real)
            found.append(directory)
    return found


def unreadable_fresh(entry, now=None, within=600):
    """Whether the run.json in the run directory ENTRY is there but cannot be read now, and was written lately: a
    start registering writes it as it goes (a half file), and nothing says yet that this is no run - unlike a damaged
    file nobody writes any more. A clock set back (a stamp in the future) counts as lately."""
    path = entry / "run.json"
    try:
        stamps = [path.stat().st_mtime, entry.stat().st_mtime]
    except OSError:
        return False
    return (time.time() if now is None else now) - max(stamps) < within


def running(orphans=None, unjudged=None):
    """{run: record} of the sandboxes registered whose launcher still runs (the first of a name wins). A run whose
    launcher is gone is removed only when it has ended for certain (liveness.verdict: where this process sees the
    launcher's processes, and with Podman once no container of its pod runs): its end is recorded, its pod and its
    directories go. One whose pod still runs a container ("orphaned": the launcher was killed without its cleanup)
    is kept, and put into ORPHANS (a dict, when given) with "orphaned": True; one this process cannot judge (inside
    a sandbox, Podman not answering) is kept and left out - put into UNJUDGED (a dict, when given: for a caller that
    must not end what such a run may use) with "unknown": True, as is a run.json that cannot be read now but was
    written lately ("unreadable": True; its directory's name is the run)."""
    runs = {}
    for directory in run_dirs():
        try:
            entries = sorted(directory.iterdir())
        except OSError:
            continue
        for entry in entries:
            try:
                record = json.loads((entry / "run.json").read_text())
            except (OSError, ValueError, RecursionError) as exc:  # (damaged: nested beyond what Python reads)
                if unjudged is not None and not isinstance(exc, (FileNotFoundError, NotADirectoryError)) \
                        and unreadable_fresh(entry):
                    unjudged.setdefault(entry.name, {"run": entry.name, "directory": str(entry), "unreadable": True})
                continue
            if not isinstance(record, dict):
                continue
            if not alive(record.get("pid"), record.get("pid_start")):
                verdict = liveness().verdict(record)
                if verdict == "dead":
                    forget_ended(entry, record)
                elif verdict == "orphaned" and orphans is not None:
                    orphans.setdefault(record.get("run", entry.name), {**record, "directory": str(entry),
                                                                       "orphaned": True})
                elif verdict == "unknown" and unjudged is not None:
                    unjudged.setdefault(record.get("run", entry.name), {**record, "directory": str(entry),
                                                                        "unknown": True})
                continue
            record["directory"] = str(entry)
            cut = cut_state(entry)
            if cut:  # the kill switch holds (sandbox-ai net cut): net list, list and the app show it
                record["cut"] = cut
            runs.setdefault(record.get("run", entry.name), record)
    return runs


def forget_ended(directory, record):
    """The run in DIRECTORY (RECORD: its run.json) ended without its launcher's cleanup (the launcher was killed):
    its end goes into its name's history and its start's exit.json (once), its pod goes if Podman still lists it
    with nothing running (on a Mac Cairn's relay volume too), then its directory and the folders beside it. One command at a time (a lock on the
    directory): the app lists the runs often, several commands at once, and each that found the run recorded its end
    before one of them removed the directory (two ends of one run in its history); one that finds the lock held, or
    the directory gone once it holds it, leaves the cleanup to the other."""
    try:
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    except OSError:
        return  # gone meanwhile: cleaned up by another command
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return  # another command is at it
        try:
            now = json.loads(Path(directory, "run.json").read_text())
        except (OSError, ValueError, RecursionError):
            return  # it was done while this one waited
        if not isinstance(now, dict) or any(now.get(key) != record.get(key) for key in ("run", "pid", "pid_start")):
            return  # registered anew meanwhile (a start of that name): never this one's end
        with contextlib.suppress(Exception):  # the record is read from disk: whatever it holds, the cleanup goes on
            launcher().load_starts_module().run_event(directory, "exit")
        with contextlib.suppress(Exception):
            liveness().remove_ended_pod(record)
        with contextlib.suppress(Exception):
            liveness().remove_ended_volumes(record)  # (macOS: Cairn's relay, a volume in podman machine's VM)
        with contextlib.suppress(Exception):  # what its run released for the run: kept with its session first (R2-1)
            keep_module().remember_left(directory)
        liveness().discard(directory)
    finally:
        os.close(fd)


_sessions = None
_starts = None


def sessions_module():
    global _sessions
    if _sessions is None:
        spec = importlib.util.spec_from_file_location("sandbox_sessions_for_net", HERE / "sessions.py")
        with LOADING:
            if _sessions is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _sessions = loaded
    return _sessions


def starts_module():
    global _starts
    if _starts is None:
        spec = importlib.util.spec_from_file_location("sandbox_starts_for_net", HERE / "starts.py")
        with LOADING:
            if _starts is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _starts = loaded
    return _starts


def label(run, record):
    """The name `sandbox-ai list` (ps) shows for the running RUN (RECORD: its run.json): the current name of its
    start (session.json, renamed perhaps), else the name its run.json says, else RUN itself (an MCP server: mcp-NAME).
    As starts.entries names it, also for a session of a version before 0.1.30 (run session-KEY)."""
    start = record.get("start") if isinstance(record.get("start"), str) else None
    if start is None and isinstance(run, str) and run.startswith("session-"):
        start = run[len("session-"):]
    if start:
        try:
            sessions = sessions_module()
            return sessions.display(start, sessions.load(start))
        except (OSError, ValueError, TypeError, AttributeError):
            pass
    name = record.get("name")
    return name if isinstance(name, str) and name else run


def who(record, run=None):
    """"RUN (NAME)": the run's id and the name of its start as `sandbox-ai list` shows it (RUN alone when they are
    the same) - what every message about a credential given to a run names."""
    run = record.get("run") or run or "?"
    name = label(run, record)
    return f"{printable(run)} ({printable(str(name))})" if name and name != run else printable(run)


def shown_login(entry):
    """A Git login given during the run as it is listed: {url, user} - and "in_sandbox": True for one whose token is
    in the sandbox's session directory (readable by the agent); never the token."""
    return {"url": entry["url"], "user": entry.get("user"),
            **({"in_sandbox": True} if entry.get("where") == "sandbox" else {})}


def given_credentials(record):
    """{"git": [{url, user[, in_sandbox]}], "api_keys": [{name, host, port, placeholder, secret}]} the run was given during the run
    (`net allow --git-token-*`/`--api-key`, `git-logins give`, `secrets give`): names, never a token or a key."""
    return {"git": [shown_login(entry) for entry in git_logins(record)],
            "api_keys": [{"name": entry["name"], "host": entry.get("host"), "port": entry.get("port"),
                          "placeholder": entry.get("placeholder"), "secret": entry.get("secret")}
                         for entry in added_api_keys(record)]}


def given_variables(record):
    """[{"name", "secret"}] of the variables the run was given while it runs (`secrets give --env`) that are still given
    to its new shells (a revoked one is gone): names, never a value - what `net show` lists beside its Git logins and API
    keys (Approvals > Allowed now takes them back with `secrets revoke`). [] where they cannot be read."""
    try:
        return [{"name": entry["name"], "secret": entry.get("secret")} for entry in secret_env_module().shown(record)
                if isinstance(entry.get("name"), str) and not entry.get("revoked")]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def list_given(run, kind, out=print, as_json=False, prog="net"):
    """`git-logins list --run RUN` (KIND "git") and `secrets list --run RUN` (KIND "api_keys"): what the running RUN
    was given during the run, by name (never a token or a key)."""
    try:
        record = choose(running(), run, command=f"{prog} list")
        found = given_credentials(record)[kind]
        # (secrets list --run: the variables given while it runs too - names, never a value)
        variables = secret_env_module().shown(record) if kind == "api_keys" else []
        if as_json:
            out(json.dumps({"run": record.get("run"), "name": label(record.get("run"), record), kind: found,
                            **({"variables": variables} if kind == "api_keys" else {})}, indent=2))
            return 0
        t, name = textout(), who(record, run)
        if kind == "git":
            t.section(f"{name}: Git logins given during the run", out,
                      note="sandbox-ai git-logins give / revoke; its proxy logs in on the wire, no token is in the "
                           "sandbox (TOKEN \"in the sandbox\": given so, the agent can read it)")
            t.table(["SERVER", "USER", "TOKEN"], [[printable(e["url"]), printable(str(e.get("user") or "")),
                                                    "in the sandbox" if e.get("in_sandbox") else "with the proxy"]
                                                   for e in found],
                    out, empty=f"none (give one: sandbox-ai git-logins give {printable(str(record.get('run')))} URL "
                               "--secret NAME)")
        else:
            t.section(f"{name}: API keys given during the run", out,
                      note="sandbox-ai secrets give / revoke; the proxy puts each in on the wire, the agent sends "
                           "the placeholder")
            t.table(["VARIABLE", "HOST", "SECRET", "PLACEHOLDER"],
                    [[printable(str(e["name"])), printable(str(e.get("host") or "")),
                      printable(str(e.get("secret") or "-")), printable(str(e.get("placeholder") or ""))]
                     for e in found], out,
                    empty=f"none (give one: sandbox-ai secrets give {printable(str(record.get('run')))} NAME "
                          "--api-key HOST)")
            t.section(f"{name}: variables given during the run", out,
                      note="sandbox-ai secrets give --env / revoke; for new shells (/opt/toolchains/env.sh), never "
                           "the agent's own environment; the value is never shown")
            t.table(["VARIABLE", "SECRET", "NEW SHELLS"],
                    [[printable(e["name"]), printable(str(e.get("secret") or "-")),
                      "no (revoked)" if e["revoked"] else "yes"] for e in variables], out,
                    empty=f"none (give one: sandbox-ai secrets give {printable(str(record.get('run')))} NAME --env)")
        return 0
    except (ValueError, OSError) as exc:
        print(f"sandbox-ai {prog}: {exc}", file=sys.stderr)
        return 1


def labels(runs):
    """{run: what to call it}: its name as `sandbox-ai list` shows it, with "(run RUN)" when that name is not unique
    among RUNS."""
    named = {run: label(run, record) for run, record in runs.items()}
    counts = {}
    for name in named.values():
        counts[name] = counts.get(name, 0) + 1
    return {run: name if counts[name] == 1 or name == run else f"{name} (run {run})" for run, name in named.items()}


def added_hosts(record):
    """How many names the run was given since its start: allowed with `net allow` or by an answered question (its
    names.json), and the wildcards added (wildcards.json); files of its run directory only, the run is not asked."""
    names = remembered(record)
    try:
        added = json.loads(wildcards_file(record).read_text())
    except (OSError, ValueError, RecursionError):
        added = []
    return len(names) + len([w for w in added if isinstance(w, str)] if isinstance(added, list) else [])


APPROVAL_ID = re.compile(r"[0-9]{1,12}-[0-9]{1,10}-[0-9]{1,10}")  # approvals.ID: a question's file name


def waiting_questions(record):
    """How many of the run's questions wait for an answer (its approvals directory: QUESTION.json without .answer
    or .done beside it, and not one nobody waits for any more: timed out, still answerable - its .state)."""
    try:
        files = list((Path(record["directory"]) / "approvals").glob("*.json"))
    except (OSError, KeyError, TypeError):
        return 0
    return len([path for path in files if APPROVAL_ID.fullmatch(path.stem) and not path.with_suffix(".done").exists()
                and not path.with_suffix(".answer").exists() and not timed_out(path)])


def timed_out(path):
    """True when nobody waits for the open question PATH any more (its .state says "timeout"; approvals.question_state)."""
    try:
        return '"timeout"' in path.with_suffix(".state").read_text()[:4096]
    except OSError:
        return False


LIST_HEADERS = ["NAME", "AGENT", "MODE", "PROFILE", "VPN", "APPROVALS", "ADDED", "STARTED"]


def mode_text(record, long=False):
    """The security mode of the running sandbox RECORD as the lists say it: its name, with "(was MODE)" once
    `sandbox-ai mode` changed it while it runs (LONG: and what of it still needs a restart)."""
    mode = record.get("mode") if isinstance(record.get("mode"), dict) else {}
    name, started = mode.get("name"), mode.get("started")
    said = printable(str(name or "-"))
    if isinstance(started, str) and started and started != name:
        said += f" (was {printable(started)}" + (" at the start" if long else "") + ")"
    pending = [str(item) for item in mode.get("restart") or [] if isinstance(item, str)] \
        if long and isinstance(mode.get("restart"), list) else []
    if pending:
        said += "; a restart still sets: " + "; ".join(printable(item) for item in pending[:8])
    return said


def list_row(record, shown, colour, cut_column=False, wide=False):
    """One row of `net list` for a running sandbox (RECORD: its run.json; SHOWN: its name as `sandbox-ai list` shows
    it): what it may reach, in short."""
    t = textout()
    mode = record.get("mode") if isinstance(record.get("mode"), dict) else {}
    profiles = record.get("profiles")  # (runs of sandbox-ai 0.1.98 on)
    profile = (", ".join(printable(str(p)) for p in profiles) or "provider") if isinstance(profiles, list) else "-"
    if record.get("offline"):
        profile = "offline"
    vpn = record.get("vpn_profile")
    vpn = (printable(vpn) + (" (tor)" if record.get("vpn_type") == "tor" else "")) if isinstance(vpn, str) else "-"
    ask, waiting = record.get("ask"), waiting_questions(record)
    approvals = "no proxy" if record.get("proxy") is False else \
        {"on": "on", "off": "off", "allow": "allow all"}.get(ask, "-" if ask is None else printable(str(ask)))
    if waiting:
        approvals += f", {waiting} waiting"
    added = added_hosts(record)
    cut = record.get("cut")
    return [printable(str(shown)), printable(str(record.get("agent") or ("mcp" if record.get("kind") == "mcp" else "-"))),
            mode_text(record), profile, vpn,
            t.style(approvals, "bad" if ask == "allow" else "warn", colour) if ask == "allow" or waiting else approvals,
            f"{added} host{'s' if added != 1 else ''}" if added else "-",
            *([t.style(cut, "bad", colour) if cut else "-"] if cut_column else []),
            t.ago(record.get("started")),
            *([printable(str(record.get("run") or "-")), printable(t.home_short(record.get("workspace") or "-"))]
              if wide else [])]


def list_table(runs, out=print, wide=False, colour=None):
    """`sandbox-ai net list`: the running sandboxes, the newest first, one line each with what it may reach - its
    mode, profiles, VPN, approvals and the questions waiting, the hosts added since its start, CUT while a kill switch
    holds somewhere (`net show RUN` has the details); WIDE: its run id and workspace too. Colour on a terminal only."""
    t = textout()
    colour = t.colour_enabled() if colour is None else colour
    cut = any(r.get("cut") for r in runs.values())  # the column only while a kill switch holds somewhere
    names = labels(runs)
    ordered = sorted(runs.items(), key=lambda item: (-(t.utc_seconds(item[1].get("started")) or 0), str(item[0])))
    headers = LIST_HEADERS[:7] + (["CUT"] if cut else []) + LIST_HEADERS[7:] + (["RUN", "WORKSPACE"] if wide else [])
    rows = [list_row({"run": run, **record}, names[run], colour, cut, wide) for run, record in ordered]
    if not wide:  # (a narrow terminal: what says nothing, then AGENT, ADDED, PROFILE, VPN left out - net show has them)
        dropped = [headers.index(name) for name in ("AGENT", "ADDED", "PROFILE", "VPN")]
        headers, rows = t.fit_columns(headers, rows, dropped, last=13, blank_first=True)
    t.table(headers, rows, out, indent=0, colour=colour,
            empty="No sandbox is running. Start one: sandbox-ai claude (or another agent)")


def running_names(runs):
    """"running: A, B" (the names `sandbox-ai list` shows), or "nothing runs"."""
    shown = [printable(str(name)) for name in labels(runs).values()]
    return f"running: {', '.join(shown)}" if shown else "nothing runs"


class NotRunning(ValueError):
    """A command for a running sandbox named one that does not run. ENTRY: what `sandbox-ai list` knows of that name
    (a stopped kept start, an MCP server that does not run; starts.entries), None when it knows nothing of it."""

    def __init__(self, message, entry=None, restart=None, renamed=None):
        super().__init__(message)
        self.entry = entry
        self.renamed = renamed  # (RENAMED: the name the start has now, when NAME was its name before)
        # RESTART: the words (after sandbox-ai) that start it again, where that is what the command needs - for
        # programs (launcher.live_refusal: code "restart" with them), which offer the start as a button.
        if restart:
            self.code, self.restart = "restart", [str(word) for word in restart]


# What a command for a running sandbox says to do instead when the start it names is stopped (a kept start: sandbox-ai
# resume starts it again); {name} is its name. The phrase follows "NAME is stopped: ".
STOPPED_HINTS = {
    "workspace add": "start it with the folder: sandbox-ai resume {name} --workspace DIR",
    "workspace remove": "start it again first: sandbox-ai resume {name}",
    "workspace list": "its workspaces are listed while it runs; it starts again with: sandbox-ai resume {name}",
    "net allow": "start it first (sandbox-ai resume {name}), then: sandbox-ai net allow {name} ... (with --keep it "
                 "goes into its project file for every later start too)",
    "net revoke": "what was allowed during its run ended with it: nothing to take back",
    "net show": "what was allowed during its run ended with it; start it again with: sandbox-ai resume {name}",
    "net untaint": "its taint ended with its run: nothing to take back",
    "net resume-writes": "a pause of its writes ended with its run",
    "net stop": "nothing to stop",
    "git-logins give": "start it first (sandbox-ai resume {name}), then: sandbox-ai git-logins give {name} URL ... (with "
                       "--keep it goes into its project file for every later start too)",
    "git-logins revoke": "a Git login given during its run ended with it",
    "git-logins list": "what it was given during its run ended with it; start it again with: sandbox-ai resume {name}",
    "secrets give": "start it first (sandbox-ai resume {name}), then: sandbox-ai secrets give {name} NAME --api-key "
                    "HOST (with --keep it goes into its project file for every later start too)",
    "secrets revoke": "an API key given during its run ended with it",
    "secrets list": "what it was given during its run ended with it; start it again with: sandbox-ai resume {name}",
    "net peek": "its setting ended with its run (at a start: the agent on, ARTEX off)",
    "net cut": "a stopped start reaches nothing; its network is as its options say when it starts again",
    "limits": "start it first (sandbox-ai resume {name}), then: sandbox-ai limits {name} --memory|--cpus|--pids ...",
    "devices add": "start it first (sandbox-ai resume {name}), then: sandbox-ai devices add {name} DEVICE",
    "devices remove": "what was added during its run ended with it: nothing to take away",
    "devices list": "its devices are listed while it runs; it starts again with: sandbox-ai resume {name}",
    "canaries resume": "only a running sandbox a canary paused waits to continue",
    "approvals history": "the questions of a run are kept while it runs; what happened during its last run: "
                         "sandbox-ai activity {name}",
}


# The commands for a running sandbox that go on once a stopped start they name runs again (STOPPED_HINTS: "start it
# first, then ..."): on a terminal the start is offered right there (resumed), and programs get the words that start
# it (NotRunning.code "restart", .restart: launcher.live_refusal). Never a command that only looks, or one that has
# its own way with a stopped start (workspace add: kept for its next start).
RESUME_FOR = frozenset(key for key, hint in STOPPED_HINTS.items() if "start it first" in hint) | {
    "publish-logins give", "mode",  # ("mode": a change of the mode, mode_cmd.running - audit r3, R13)
    "net show",  # (audit r4, Q6: its refusal named the resume and never asked)
    # (round 9: what is listed while it runs - its refusal named the resume and never asked, as net show's did)
    "workspace list", "git-logins list", "secrets list", "devices list"}


def resume_for(command):
    """COMMAND goes on once a stopped start it names runs again: one of RESUME_FOR, or one STOPPED_HINTS does not
    know (its refusal is the general "start it again first": usage, rules reload, rules show - audit r4, Q6)."""
    return command in RESUME_FOR or (command is not None and command not in STOPPED_HINTS
                                     and command not in LOOKS_ONLY)


LOOKS_ONLY = frozenset(("mode show",))  # (looking at a stopped start's mode starts nothing: mode_cmd.running)
RESUME_SECONDS = 90  # how long a start that was resumed for a command may take to appear among the running ones


def resumable(entry, command):
    """ENTRY (starts.entries) is a kept start that is stopped and COMMAND one that goes on once it runs again."""
    return (isinstance(entry, dict) and entry.get("state") == "stopped" and entry.get("kind") != "mcp"
            and isinstance(entry.get("name"), str) and resume_for(command))


def resumed(error, command, terminal=None, read=None, run_command=None, again=None, sleep=time.sleep):
    """The record of the start a NotRunning ERROR names, started again for COMMAND: on a terminal, for a stopped kept
    start (resumable), asked once ("... start it again now and go on? [Y/n]"), then `sandbox-ai resume NAME` (without
    attaching: this command goes on, its terminal is `sandbox-ai attach NAME`) and its record once it runs. None:
    nothing to resume, no terminal, declined, or the start failed (said by the resume; the refusal stands).
    TERMINAL, READ, RUN_COMMAND, AGAIN (running()), SLEEP: for tests."""
    entry = getattr(error, "entry", None)
    if not resumable(entry, command):
        return None
    name = entry["name"]
    if not fixes_module().resume_offered(name, "stopped", f"go on with {command}", read=read, terminal=terminal,
                                         run_command=run_command):
        return None
    return appearing(name, RESUME_SECONDS, again, sleep)


# How long a command waits for a start that `sandbox-ai list` shows running while its run is not among the running
# ones yet: it was just started or resumed (`resume` returns when its terminal is there; the run registers a moment
# later). Live audit r6, G9: the app's "Resume and go on" sent `net show` right after the resume, which said "does not
# run now (running; see sandbox-ai list)" - and worked seconds later.
STARTING_SECONDS = 20


def appearing(name, seconds, again=None, sleep=time.sleep):
    """The record of the start NAME once exactly one of the running sandboxes is its run (AGAIN: running()), looked
    for every half second; None when SECONDS passed without it."""
    deadline = time.monotonic() + seconds
    while True:
        runs = (again or running)()
        found = [record for run, record in runs.items() if name in (label(run, record), record.get("start"))]
        if len(found) == 1:
            return found[0]
        if time.monotonic() >= deadline:
            return None
        sleep(0.5)


_fixes_module = None


def fixes_module():
    """fixes.py: its terminal question and how a fix's command runs."""
    global _fixes_module
    if _fixes_module is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("sandbox_ai_fixes_for_net", HERE / "fixes.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _fixes_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _fixes_module = loaded
    return _fixes_module


# Commands that would widen what a run may reach, see or do. On an orphaned run (its supervisor on the host is gone,
# its pod runs on) they are refused - fail closed: nothing would supervise what they give, and nobody be asked.
WIDENING = frozenset(("net allow", "net untaint", "net resume-writes", "net cut off", "workspace add",
                      "approvals allow", "git-logins give", "secrets give", "devices add", "limits", "canaries resume",
                      "rules reload"))


def orphaned_text(entry, command=None):
    """What a COMMAND for a running sandbox says of the orphaned start ENTRY (starts.entries): why it runs without its
    supervisor - its end as recorded (starts.orphaned_why: when, why, whether its network was cut) - and what to do
    (stop, then resume); a command that widens access (WIDENING) is refused as such."""
    what = printable(str(entry.get("name") or "NAME"))
    why = entry.get("orphaned_why") if isinstance(entry.get("orphaned_why"), str) else None
    if not why:
        try:
            why = starts_module().orphaned_why(entry)
        except Exception:  # noqa: BLE001 - the general reason: what to do is said all the same
            why = liveness().orphan_text(entry.get("name") or "NAME")
    why = printable(why)
    if command in WIDENING:
        return (f"{what} is orphaned: nothing supervises it, so {command} is refused (fail closed: nothing would hold "
                f"what it gives); {why}")
    return f"{what} is orphaned: {printable(command or 'this command')} needs its supervisor, which is gone; {why}"


def not_running(name, runs, command=None):
    """The NotRunning for NAME, which names none of the running RUNS: what it is (a stopped kept start, an MCP server
    that does not run, a start whose HOME was discarded, nothing), what COMMAND ("workspace add", "net allow", ...:
    STOPPED_HINTS) can do instead, and for an unknown name the running ones by the names `sandbox-ai list` shows."""
    shown = printable(str(name))  # (this module's printable: the launcher's, without loading it)
    entry, last = None, None
    try:
        starts = starts_module()
        found = starts.entries(True, prune=False)
        for key in ("name", "id", "run"):
            matches = [e for e in found if e.get(key) == name]
            if len(matches) == 1:
                entry = matches[0]
                break
        if entry is None and starts.valid_name(name):
            last = (starts.history(name) or [None])[-1]
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ImportError):
        entry = None  # the registry unreadable: only the message's details are lost (it says "no start named")
    if entry is not None:
        what = printable(str(entry.get("name") or name))
        state = entry.get("state")
        if entry.get("kind") == "mcp":
            return NotRunning(f"{what} is an MCP server sandbox that does not run now: it starts with the agents that "
                              "use it (sandbox-ai mcp list)", entry)
        if state == "damaged":
            return NotRunning(f"{what} is damaged (see sandbox-ai list): repair or delete it", entry)
        if state == "stopped":
            hint = STOPPED_HINTS.get(command, "start it again first: sandbox-ai resume {name}")
            return NotRunning(f"{what} is stopped: " + hint.format(name=what), entry,
                              restart=["resume", entry["name"]] if resumable(entry, command) else None)
        if state == "orphaned":
            return NotRunning(orphaned_text(entry, command), entry)
        return NotRunning(f"{what} does not run now ({printable(str(state))}; see sandbox-ai list)", entry)
    if isinstance(last, dict) and last.get("event") == "rename" and isinstance(last.get("to"), str):
        return NotRunning(f"{shown} was renamed: it is {printable(last['to'])} now; {running_names(runs)} (see "
                          "sandbox-ai list)", renamed=last["to"])
    if isinstance(last, dict):
        return NotRunning(f"{shown} has ended and its HOME was discarded: nothing of it runs or is kept (see "
                          f"sandbox-ai list --history {shown}); {running_names(runs)}")
    return NotRunning(f"no start named {shown}; {running_names(runs)} (see sandbox-ai list)")


def choose(runs, name, cwd=None, command=None, again=None, sleep=time.sleep, terminal=None, read=None):
    """The record of the running sandbox NAME (of RUNS: running()), or of the only one (for CWD) when NAME is None.
    NAME is what `sandbox-ai list` (ps) shows: the name of its start (also after a rename), its start's id, or its run
    id. A name of none of them raises NotRunning, which says what NAME is and what COMMAND can do instead
    (not_running); one several running sandboxes share names them by their run ids. NAME None while several run and
    none for CWD: on a terminal asked which one (picked; TERMINAL, READ: for tests), else refused with their names."""
    if name is not None:  # (printable: this module's, the launcher's without loading it)
        if name in runs:
            return runs[name]
        named = [record for run, record in runs.items()
                 if name in (label(run, record), record.get("start"))]
        if len(named) == 1:
            return named[0]
        if named:
            raise ValueError(f"several running sandboxes are named {printable(name)}; name one by its run id: "
                             f"{', '.join(printable(str(r.get('run', '?'))) for r in named)}")
        error = not_running(name, runs, command)
        follow = [record for run, record in runs.items()
                  if error.renamed is not None and error.renamed in (label(run, record), record.get("start"))]
        if len(follow) == 1:  # (renamed since: the command goes on with the start under its new name - round 9)
            print(f"sandbox-ai: {printable(name)} was renamed: it is {printable(error.renamed)} now", file=sys.stderr)
            return follow[0]
        entry = getattr(error, "entry", None)
        if isinstance(entry, dict) and entry.get("state") == "running" and entry.get("kind") != "mcp":
            # (it starts: its run is there in a moment - waited for, bounded, never "does not run now (running)")
            found = appearing(str(entry.get("name") or name), STARTING_SECONDS, again, sleep)
            if found is not None:
                return found
            raise NotRunning(f"{printable(str(entry.get('name') or name))} was started, but its sandbox is not among "
                             f"the running ones yet (waited {STARTING_SECONDS} s): it may still start - look at it "
                             "with sandbox-ai list, then do this again", entry)
        started = resumed(error, command)  # (a stopped start, on a terminal: started again after a yes - the command goes on)
        if started is not None:
            return started
        raise error
    if len(runs) == 1:
        return next(iter(runs.values()))
    cwd = str(Path(cwd or os.getcwd()).resolve())
    here = [record for record in runs.values() if record.get("workspace") == cwd]
    if len(here) == 1:
        return here[0]
    if not runs:
        raise ValueError("no sandbox is running")
    chosen = picked(runs, command, terminal, read)
    if chosen is not None:
        return chosen
    raise ValueError(f"several sandboxes run; name one: {', '.join(printable(str(n)) for n in labels(runs).values())}")


def picked(runs, command=None, terminal=None, read=None):
    """The record of one of the running RUNS, chosen on a terminal for COMMAND (choose: no name given, several run):
    listed A-Z by the names `sandbox-ai list` shows, asked once - its number, Enter for none. None without a terminal
    (or in a copy's run), for none, or an answer that is no number of the list (dead-end round R15: "several
    sandboxes run; name one" was the command to type again with a name)."""
    fixes = fixes_module()
    if fixes.in_copy() or not (fixes.on_terminal() if terminal is None else terminal):
        return None
    shown = sorted(labels(runs).items(), key=lambda pair: (str(pair[1]).lower(), str(pair[0])))
    print("sandbox-ai: several sandboxes run:", file=sys.stderr)
    for number, (_run, title) in enumerate(shown, 1):
        print(f"  {number}) {printable(str(title))}", file=sys.stderr)
    reply = fixes.answer(f"which one{f' for {printable(command)}' if command else ''}? [1-{len(shown)}, Enter: none]",
                         read)
    if not reply or not reply.isdigit() or not 1 <= int(reply) <= len(shown):
        return None
    return runs[shown[int(reply) - 1][0]]


# --- the kill switch: sandbox-ai net cut ---------------------------------------------------------------------------

CUT_MODES = ("remote", "local", "api", "all")  # as runtime.CUT_MODES (a test keeps both the same); and "off"
CUT_TEXT = {"remote": "the internet is cut: only the local network and the host's ports it may reach stay reachable",
            "local": "the local network and the host's ports are cut: only the internet it may reach stays reachable",
            "api": "only its model API stays reachable",
            "all": "everything is cut, its model API too",
            "off": "the cut is lifted: it reaches again what it may reach"}
CUT_FILE = "cut.json"  # in the run's directory (outside the sandbox): the cuts its supervisor confirmed
CUT_PENDING = "cut-pending.json"  # in the run's directory: cuts asked for while it was paused, set as it resumes
CUT_SECONDS = 20  # one run's answer to a cut, at most (its firewall change included): an emergency must not wait long
CUT_VERSION = "0.1.94"
CUT_PENDING_LIMIT = 64  # requests kept for a paused run
# A run whose supervisor does not listen yet (it starts: an MCP server, helper or team member joining a cut run) has no
# CUT_READY in its directory: a cut for it waits in CUT_STARTING, which its supervisor sets before the agent runs
# (runtime.starting_cuts, which also says why one of the two always sees the other's file).
CUT_READY = "cut.ready"
CUT_STARTING = "cut-starting.json"


def cut_label(value):
    """VALUE (a mode, or modes joined with "+" as the supervisor names cuts that hold together) if it names a cut,
    else None."""
    parts = str(value).split("+") if isinstance(value, str) else []
    return value if parts and all(part in CUT_MODES for part in parts) else None


def cut_state(directory):
    """The kill switch of the run in DIRECTORY as its supervisor confirmed it last (cut_label: "api", "api+remote"),
    or None."""
    return cut_label(cut_record(directory).get("mode"))


def cut_record(directory):
    """{"mode", "cuts": {by: mode}} of the run in DIRECTORY (CUT_FILE), {} when there is none. One there whose words
    cannot be read - a full disk let it be made but not written whole (write_cut_state) - is the strongest cut, "all":
    a kill switch is never read as off because its record was cut short."""
    try:
        with open(Path(directory) / CUT_FILE, "rb") as stream:
            found = json.loads(stream.read(65536))
    except (ValueError, RecursionError):
        return {"mode": "all", "cuts": {}}
    except OSError:
        return {}
    if not isinstance(found, dict):
        return {}
    cuts = found.get("cuts") if isinstance(found.get("cuts"), dict) else {}
    return {"mode": cut_label(found.get("mode")),
            "cuts": {by: mode for by, mode in cuts.items() if isinstance(by, str) and mode in CUT_MODES}}


def write_json(directory, name, value):
    """VALUE as JSON into DIRECTORY/NAME, replaced at once (None: the file goes)."""
    import tempfile
    target = Path(directory) / name
    if value is None:
        with contextlib.suppress(FileNotFoundError):
            target.unlink()
        return
    fd, temporary = tempfile.mkstemp(prefix=f".{name}.", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(json.dumps(value))
        os.replace(temporary, target)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def write_cut_state(directory, answer):
    """Keep the cuts the supervisor's ANSWER names ("cut", "cuts") as the run's kill switch (CUT_FILE; none: the file
    goes), for net list, sandbox-ai list and the app."""
    mode = cut_label(answer.get("cut")) if isinstance(answer, dict) else None
    cuts = answer.get("cuts") if isinstance(answer, dict) and isinstance(answer.get("cuts"), dict) else {}
    value = {"mode": mode, "cuts": cuts, "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())} if mode else None
    try:
        write_json(directory, CUT_FILE, value)
    except OSError as exc:
        if value is None or exc.errno not in (28, 122):  # (ENOSPC, EDQUOT)
            raise
        # A full disk: the cut holds in the sandbox, but the MCP servers given the internet read it from this file -
        # it is made in place with what fits (cut_record: one that cannot be read is the strongest cut), said once.
        mark_in_place(Path(directory) / CUT_FILE, json.dumps(value).encode())
        print(f"agent-sandbox: warning: the disk is full - the kill switch {mode} holds, but its record "
              f"({Path(directory) / CUT_FILE}) could not be written whole: until it can, its MCP servers given the "
              "internet are cut fully (sandbox-ai gc --check shows what can be freed)", file=sys.stderr)


def mark_in_place(path, content):
    """CONTENT written into PATH itself (made, or emptied first - its old blocks freed), as much of it as fits; never
    raises: what could not be written leaves a file that reads as damaged."""
    with contextlib.suppress(OSError):
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
                     | getattr(os, "O_CLOEXEC", 0), 0o600)
        try:
            os.write(fd, content)
        finally:
            os.close(fd)


def team_servers(record):
    return {name for name in record.get("mcp_servers") or [] if isinstance(name, str) and name.startswith("team-")}


def mcp_server_of(run, record):
    """The MCP server whose sandbox the run RUN (RECORD) is, or None."""
    if record.get("kind") != "mcp" and not str(run).startswith("mcp-"):
        return None
    name = record.get("mcp_name")
    return name if isinstance(name, str) else str(run)[len("mcp-"):] if str(run).startswith("mcp-") else None


def related_runs(runs, record):
    """[(run, record)] of RUNS that act for RECORD's run in sandboxes of their own, with supervisors of their own: the
    MCP servers it reaches, its helpers (and theirs), the other members of the teams it works in, and theirs in turn;
    each once, never the run itself. An MCP server several runs reach is among them: each one's cut holds there."""
    found, todo, done = {}, [record], set()
    while todo:
        current = todo.pop()
        key = current.get("run")
        if key in done:
            continue
        done.add(key)
        servers = {name for name in current.get("mcp_servers") or [] if isinstance(name, str)}
        # A server it reaches in an instance with limits of its own (--mcp-limits): that instance's sandbox, NAME.HASH.
        instances = current.get("mcp_instances") if isinstance(current.get("mcp_instances"), dict) else {}
        servers = {name for name in servers if not isinstance(instances.get(name), str)} | \
            {value for value in instances.values() if isinstance(value, str)}
        teams = team_servers(current)
        for run, other in runs.items():
            if run in found or run == record.get("run") or not isinstance(other, dict):
                continue
            if mcp_server_of(run, other) in servers or (key and other.get("helper_of") == key) or \
                    (teams and teams & team_servers(other)):
                found[run] = other
                todo.append(other)
    return list(found.items())


def run_paused(record):
    """The run RECORD is paused: its run's marker (sandbox-ai pause of a run, a canary), or its session's."""
    if (Path(record["directory"]) / "paused").exists():
        return True
    start = record.get("start") if isinstance(record.get("start"), str) else None
    if start:
        with contextlib.suppress(Exception):  # an unreadable session: as its run says
            return (sessions_module().session_dir(start) / "paused").exists()
    return False


@contextlib.contextmanager
def cut_lock(directory):
    """The kill switch's requests to the run in DIRECTORY one after the other (cut_one, apply_pending_cut)."""
    fd = os.open(Path(directory) / "cut.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


class Pending(Exception):
    """A cut asked for a paused run: kept (CUT_PENDING), set as it resumes (apply_pending_cut); or for a run that
    starts: kept (CUT_STARTING), set by its supervisor before the agent runs."""


def keep_request(directory, name, request):
    """REQUEST added to the list in DIRECTORY/NAME (at most CUT_PENDING_LIMIT, the newest kept); under cut_lock."""
    try:
        waiting = json.loads((Path(directory) / name).read_text())
    except (OSError, ValueError, RecursionError):
        waiting = []
    waiting = (waiting if isinstance(waiting, list) else [])[-(CUT_PENDING_LIMIT - 1):] + [request]
    write_json(directory, name, waiting)


def cut_one(record, mode, by, clear=False, timeout=CUT_SECONDS):
    """Ask the supervisor of the running RECORD for the kill switch MODE (CUT_MODES or "off") on behalf of BY (a run's
    name, or a list: the runs whose cut it is). "off" takes back only BY's cut (CLEAR: every one). The supervisor's
    answer, kept in the run's directory (CUT_FILE). A paused run keeps the request for its resume (Pending); a run of
    a sandbox-ai before 0.1.94 has none: refused, with what to do."""
    name = printable(str(label(record.get("run"), record)))
    older = (f"{name} was started by a sandbox-ai older than {CUT_VERSION}, which has no kill switch: stop it "
             f"(sandbox-ai stop {name}) or start it again with {CUT_VERSION} or newer")
    if not record.get("net_cut"):
        raise ValueError(older)
    request = {"op": "cut", "mode": mode, "by": by, **({"clear": True} if clear else {})}
    # Under the run's cut lock, which its resume takes to set the waiting cuts (apply_pending_cut): a run seen paused
    # here is still paused when its request is kept, or its resume has set what waited and this one is asked now -
    # never kept for a resume that has passed already, and never sent before what waited for the resume.
    with cut_lock(record["directory"]):
        if run_paused(record):
            keep_request(record["directory"], CUT_PENDING, request)
            raise Pending(f"{name} is paused: nothing leaves it now; the kill switch {mode} is set as it resumes, "
                          "before its sandbox-ai resume returns")
        ready = Path(record["directory"]) / CUT_READY
        if not ready.exists():
            # Kept first, looked again after: the supervisor writes CUT_READY first and reads CUT_STARTING after,
            # so either it sets this request before its agent runs, or it listens now and is asked below.
            keep_request(record["directory"], CUT_STARTING, request)
            if not ready.exists():
                raise Pending(f"{name} is starting: the kill switch {mode} is set before its agent runs (or it does "
                              "not start)")
        try:
            answer = ask(record["directory"], request, timeout=timeout)
        except ValueError as exc:
            if "op must be allow or revoke" in str(exc):  # a supervisor that knows no "cut"
                raise ValueError(older) from None
            raise
        cuts = answer.get("cuts") if isinstance(answer.get("cuts"), dict) else {}
        names = [by] if isinstance(by, str) else list(by)
        if (mode == "off" and (any(n in cuts for n in names) or clear and cuts)) or \
                (mode != "off" and any(cuts.get(n) != mode for n in names)):
            raise ValueError(f"{name}: its supervisor did not confirm the kill switch {mode}")
        write_cut_state(record["directory"], answer)
    return answer


PENDING_RETRY_SECONDS = 1.0  # before the second try of a cut that waited for a resume (round 9: never only a line)


def apply_pending_cut(directory):
    """The cuts asked for while the run in DIRECTORY was paused (CUT_PENDING), set now that it runs again (sandbox-ai
    resume calls this right after the thaw, before it returns). [(request, error or None)]."""
    try:
        with cut_lock(directory):  # a cut asked for meanwhile waits (cut_one), then goes straight to the supervisor
            return apply_pending_locked(directory)
    except FileNotFoundError:  # the run has ended: nothing to set
        return []
    except OSError as exc:
        if exc.errno not in (28, 122):  # (ENOSPC, EDQUOT)
            raise
        # No room for the lock file (a full tmpfs run folder, inodes out): no cut_one can take it either - the cuts
        # kept are set without it, never lost, and the resume or the stop that thawed goes on (disk-full audit)
        return apply_pending_locked(directory)


def apply_pending_locked(directory):
    path = Path(directory) / CUT_PENDING
    try:
        waiting = json.loads(path.read_text())
        record = json.loads((Path(directory) / "run.json").read_text())
    except (OSError, ValueError, RecursionError):
        return []
    record = {**record, "directory": str(directory)} if isinstance(record, dict) else {"directory": str(directory)}
    done = []
    for request in waiting if isinstance(waiting, list) else []:
        if not isinstance(request, dict):
            continue
        for attempt in (1, 2):  # (a supervisor just thawed may not answer at once: once more, before it is said)
            try:
                answer = ask(directory, {**request, "op": "cut"})
                write_cut_state(directory, answer)
                done.append((request, None))
                break
            except (ValueError, OSError) as exc:
                if attempt == 2:
                    done.append((request, str(exc)))
                else:
                    time.sleep(PENDING_RETRY_SECONDS)
    if all(error is None for _, error in done):
        with contextlib.suppress(FileNotFoundError):
            path.unlink()
    for request, error in done:
        if error:
            print(f"sandbox-ai: the kill switch {printable(str(request.get('mode')))} asked for while it was paused "
                  f"could not be set: {printable(error)}; set it again: sandbox-ai net cut "
                  f"{printable(str(record.get('run', '')))} {printable(str(request.get('mode')))}", file=sys.stderr)
    return done


def joined_cuts(run, directory=None):
    """{by: mode}: the cuts of the running runs that the run RUN (registered now, its supervisor not started yet)
    acts for: their own cuts (by themselves) that their MCP servers, helpers and team would hold. What the launcher
    hands the new supervisor, which sets them before the agent runs; also kept as the new run's CUT_FILE. Cheap when
    nothing is cut (no CUT_FILE anywhere)."""
    def any_cut():
        for base in run_dirs():
            try:
                entries = list(base.iterdir())
            except OSError:
                continue
            if any(entry.name != run and (entry / CUT_FILE).exists() for entry in entries):
                return True
        return False
    if not any_cut():
        return {}
    runs = running()
    found = {}
    for other, record in runs.items():
        if other == run:
            continue
        mode = cut_record(record["directory"]).get("cuts", {}).get(other)
        if mode and run in {r for r, _ in related_runs(runs, record)}:
            found[other] = mode
    if found and directory is not None:
        modes = sorted(set(found.values()))
        write_json(directory, CUT_FILE, {"mode": "all" if "all" in modes else "+".join(
            m for m in CUT_MODES if m in modes), "cuts": found})
    return found


def propagate_cut(record, runs=None):
    """The running RECORD's own cut (the one it holds by itself) for the runs that act for it now, as they joined
    later (sandbox-ai mcp attach --live): each one holds it as well. [(run, error or None)]."""
    runs = running() if runs is None else runs
    key = record.get("run")
    mode = cut_record(record["directory"]).get("cuts", {}).get(key)
    if not mode:
        return []
    done = []
    for run, other in related_runs(runs, record):
        if cut_record(other["directory"]).get("cuts", {}).get(key) == mode:
            continue
        try:
            cut_one(other, mode, key)
            done.append((run, None))
        except Pending:  # set as it resumes
            done.append((run, None))
        except (ValueError, OSError) as exc:
            done.append((run, str(exc)))
    return done


def cut_runs(runs, record, mode, out=print, alone=False, every=False, as_json=False):
    """The kill switch MODE for the running RECORD on its own behalf and, unless ALONE, for the runs that act for it
    (related_runs) on its behalf too; with EVERY for each of RUNS (and each one's on its behalf: a shared server holds
    every run's cut). Each run keeps every requester's cut and holds them together, so "off" for one run leaves a
    server cut that another run's cut still holds (said). All at once (an emergency waits for no run one after the
    other); each one's result said. 0 when every one confirmed it (a paused run's cut waits for its resume: said)."""
    wanted = {}  # run: [names on whose behalf]
    parents = {}
    sources = list(runs.items()) if every else [(record.get("run"), record)]
    for source, entry in sources:
        wanted.setdefault(source, []).append(source)
        if alone:
            continue
        for run, _ in related_runs(runs, entry):
            wanted.setdefault(run, []).append(source)
            if not every:
                parents.setdefault(run, source)
    targets = [(run, runs[run], parents.get(run)) for run in wanted if run in runs]
    results, answers, pending, threads = [], [], [], []

    def one(index, run, entry):
        try:
            answers[index] = cut_one(entry, mode, sorted(set(wanted[run])), clear=every and mode == "off")
        except Pending as exc:
            pending[index] = str(exc)
        except (ValueError, OSError) as exc:
            results[index] = getattr(exc, "strerror", None) or str(exc)

    def ask_all(first):
        for items in (results, answers, pending):
            items.extend([None] * (len(targets) - first))
        started = [threading.Thread(target=one, args=(index, run, entry), daemon=True)
                   for index, (run, entry, _) in enumerate(targets) if index >= first]
        threads.extend(started)
        for thread in started:
            thread.start()
        for thread in started:
            thread.join(CUT_SECONDS + 30)
    ask_all(0)
    if mode != "off" and not alone and targets:
        # A run registered after RUNS was read (an MCP server, helper or team member starting now) read the cuts
        # (joined_cuts) perhaps before these were confirmed: looked for once more now that they are, and cut too.
        fresh, first, late = running(), len(targets), set()
        for source, entry in sources:
            for run, other in related_runs(fresh, fresh.get(source, entry)):
                if run not in wanted:
                    late.add(run)
                    targets.append((run, other, None if every else source))
                if run in late:
                    wanted.setdefault(run, []).append(source)
        if len(targets) > first:
            ask_all(first)
    names = labels({run: entry for run, entry, _ in targets})
    failed = [index for index, (error, thread) in enumerate(zip(results, threads))
              if error is not None or thread.is_alive()]

    def holds(index):
        answer = answers[index] or {}
        return cut_label(answer.get("cut")), {by: m for by, m in (answer.get("cuts") or {}).items()}
    # Each run's result in launcher.log (said on standard output only, or as JSON for the app).
    for index, (run, entry, parent) in enumerate(targets):
        shown = f"{names.get(run, run)} (run {run}" + (f", acting for {names.get(parent, parent)})" if parent else ")")
        if index in failed:
            LOG.warning("net", f"kill switch {mode} for {shown} NOT {'lifted' if mode == 'off' else 'set'}: "
                               f"{results[index] or 'no answer in time'}")
        elif pending[index] is not None:
            LOG.info("net", f"kill switch {mode} for {shown}: waiting: {pending[index]}")
        else:
            LOG.info("net", f"kill switch {mode} for {shown}: confirmed by its supervisor; it holds now: "
                            f"{holds(index)[0] or 'none'}")
    if not targets:
        LOG.info("net", f"kill switch {mode}: no sandbox is running")
    if as_json:
        out(json.dumps({"mode": mode, "runs": [
            {"run": run, "name": names.get(run), "for": parent, "ok": index not in failed,
             "pending": pending[index] is not None,
             "cut": None if index in failed else holds(index)[0], "cuts": holds(index)[1],
             "error": (results[index] or "no answer in time") if index in failed else pending[index]}
            for index, (run, entry, parent) in enumerate(targets)]}, indent=2))
        return 1 if failed else 0
    if not targets:
        out("no sandbox is running")
        return 0
    holding = []  # (the starts whose own cut still holds where this one was lifted: their lift asked once below)
    for index, (run, entry, parent) in enumerate(targets):
        shown = printable(str(names.get(run, run)))
        why = f" (it acts for {printable(str(names.get(parent, parent)))})" if parent else ""
        if index in failed:
            out(f"{shown}: NOT {'lifted' if mode == 'off' else 'cut'}{why}: {printable(results[index] or 'no answer in time')}")
            continue
        if pending[index] is not None:
            out(f"{shown}{why}: {printable(pending[index])}")
            continue
        now, cuts = holds(index)
        others = sorted(by for by in cuts if by not in wanted[run])
        if mode == "off" and now:
            out(f"{shown}: still cut ({now}){why}: the cut of {', '.join(printable(o) for o in others)} holds there "
                f"too; lift it with: sandbox-ai net cut {printable(others[0]) if others else shown} off")
            holding += [str(other) for other in others if str(other) not in holding]
        elif mode == "off":
            out(f"{shown}: kill switch off{why}: {CUT_TEXT['off']}")
        elif now != mode:
            out(f"{shown}: kill switch {mode}{why}; with the cut of {', '.join(printable(o) for o in others)} it holds "
                f"{now}: only what every cut keeps stays reachable")
        else:
            out(f"{shown}: kill switch {mode}{why}: {CUT_TEXT[mode]}")
    if mode != "off" and len(failed) < len(targets) and not (isinstance(record, dict) and record.get("orphaned")):
        undo = "--all-runs" if every else printable(str(names.get(record.get("run"), record.get("run"))))
        out(f"undo: sandbox-ai net cut {undo} off")
    for other in holding:  # (lifting another start's cut widens what it reaches: the human's choice, No first - R15)
        if fixes_module().choice_asked(f"lift the cut of {printable(other)} as well (sandbox-ai net cut "
                                       f"{printable(other)} off)"):
            fixes_module().run_one(["sandbox-ai", "net", "cut", other, "off"], True)
    stopped = stop_uncut([(names.get(run, run), entry) for index, (run, entry, _) in enumerate(targets)
                          if index in failed and NO_KILL_SWITCH in str(results[index] or "")]) if mode != "off" else 0
    return 1 if failed and stopped < len(failed) else 0


NO_KILL_SWITCH = "no kill switch"  # (cut_one's refusal of an older run, the supervisor's set_cut: started again)


def stop_uncut(named, run_command=None):
    """The runs of NAMED ([(name, record)]) a cut could not reach as they have no kill switch (an older sandbox-ai):
    on a terminal asked once - No first, it ends the agent - and stopped right here (`sandbox-ai stop NAME`: what their
    refusal named; round 9). How many were stopped."""
    stopped = 0
    for name, record in named:
        shown = printable(str(name))
        if not fixes_module().choice_asked(f"{shown} has no kill switch: stop it now instead (sandbox-ai stop "
                                           f"{shown})"):
            continue
        if (run_command or fixes_module().run_one)(["sandbox-ai", "stop", str(name)], True)[0] == 0:
            stopped += 1
    return stopped


# --- the kill switch for an orphaned run: its supervisor on the host is gone, its pod runs on --------------------------

ORPHAN_STOP_WAIT = 10  # seconds an orphaned run's pod has to end when the kill switch cannot reach its sandbox


def orphan_record(entry):
    """The orphaned start ENTRY (starts.entries) as the record the kill switch, net show and usage act on: its
    run.json with "directory" while its run directory is there (the sandbox's own supervisor still listens on its
    control socket), else what its start's directory knows (run, pod, Podman); "orphaned": True, "orphaned_why",
    "orphan" ({name, id, session}). None for any other entry (an MCP server's sandbox is not one)."""
    if not isinstance(entry, dict) or entry.get("state") != "orphaned" or entry.get("kind") == "mcp":
        return None
    run = entry.get("run") if isinstance(entry.get("run"), str) else None
    record = None
    if isinstance(entry.get("run_dir"), str) and entry["run_dir"]:
        try:
            found = json.loads((Path(entry["run_dir"]) / "run.json").read_text())
        except (OSError, ValueError, RecursionError):
            found = None
        if isinstance(found, dict) and found.get("run", run) == run:
            record = {**found, "directory": entry["run_dir"]}
    session = bool(entry.get("directory"))  # a start of its own (a session, a task): its directory outlives the run
    if record is None:
        data = {}
        if session:
            with contextlib.suppress(Exception):  # an unreadable start: only its pod's name (agent-RUN) is guessed
                data = sessions_module().load(entry["id"])
        record = {"run": run, "name": entry.get("name"), "backend": data.get("backend") or entry.get("backend"),
                  "pod": data.get("pod"), "podman_url": data.get("podman_url"), "directory": None}
    record.setdefault("run", run)
    why = entry.get("orphaned_why") if isinstance(entry.get("orphaned_why"), str) else None
    if not why:
        try:
            why = starts_module().orphaned_why(entry)
        except Exception:  # noqa: BLE001 - the general reason
            why = liveness().orphan_text(entry.get("name") or "NAME")
    return {**record, "orphaned": True, "orphaned_why": why,
            "orphan": {"name": entry.get("name") or run, "id": entry.get("id") or run, "session": session}}


def orphaned_runs():
    """{run: orphan_record} of the runs whose launcher is gone while their pod runs on and whose run directory is
    kept (running's ORPHANS; no MCP server's): what only reads (approvals list, usage) shows them, marked."""
    found = {}
    running(found)
    result = {}
    for run, record in found.items():
        if not isinstance(run, str) or record.get("kind") == "mcp" or run.startswith("mcp-"):
            continue
        start = record.get("start") if isinstance(record.get("start"), str) else None
        directory = None
        if start:
            with contextlib.suppress(Exception):  # (no such start: the run's own record says why)
                directory = str(sessions_module().session_dir(start))
        made = orphan_record({"name": label(run, record), "id": start or run, "run": run, "state": "orphaned",
                              "run_dir": record["directory"], "directory": directory})
        if made is not None:
            result[run] = made
    return result


def orphan_targets():
    """orphan_record of every orphaned start sandbox-ai list knows (net cut --all-runs: the emergency stop reaches them
    too); [] when they cannot be listed (said in launcher.log)."""
    try:
        found = starts_module().entries(prune=False)
    except Exception as exc:  # noqa: BLE001 - the running runs are cut all the same
        LOG.warning("net", "kill switch: the orphaned starts could not be listed", exc)
        return []
    return [record for record in map(orphan_record, found) if record is not None]


def cut_orphan(record, mode, wait=ORPHAN_STOP_WAIT):
    """The kill switch MODE for the orphaned run RECORD (orphan_record), on its own behalf: asked of the supervisor in
    its sandbox through its control socket as for any run, and kept when it confirms; when it does not (no run
    directory, no socket, no answer, a run without a kill switch, paused or starting), its pod is stopped instead -
    fail closed - recorded in launcher.log and in its start's history. {"cut", "cuts", "stopped", "why", "pod"}.
    ValueError when neither is confirmed, and for "off" (nothing would hold the network it gives back)."""
    orphan = record.get("orphan") or {}
    name, run = str(orphan.get("name") or record.get("run")), record.get("run")
    if mode == "off":
        raise ValueError(orphaned_text({"name": name, "orphaned_why": record.get("orphaned_why")}, "net cut off"))
    if record.get("directory") and not (Path(record["directory"]) / "control.sock").exists():
        why = "the sandbox does not answer: its control socket is gone"
    elif record.get("directory"):
        try:
            answer = cut_one(record, mode, [run])
            LOG.warning("net", f"kill switch {mode} for the orphaned {name} (run {run}): confirmed by the supervisor in "
                               f"its sandbox; it holds now: {cut_label(answer.get('cut')) or 'none'}")
            return {"cut": cut_label(answer.get("cut")), "cuts": answer.get("cuts") or {}, "stopped": False}
        except (Pending, ValueError, OSError) as exc:
            why = getattr(exc, "strerror", None) or str(exc)
    else:
        why = "its run directory is gone, and its control socket with it"
    pod = liveness().pod_of(record)
    if pod is None:
        raise ValueError(f"the kill switch could not reach it ({why}), and it names no pod to stop")
    url = record.get("podman_url") if isinstance(record.get("podman_url"), str) else None
    LOG.warning("net", f"kill switch {mode} for the orphaned {name} (run {run}): not confirmed ({why}); stopping its "
                       f"pod {pod}")
    stopped, said = liveness().stop_pod(pod, url, wait)
    if not stopped:
        LOG.error("net", f"kill switch {mode} for the orphaned {name} (run {run}): NOT cut ({why}) and its pod {pod} "
                         f"could not be stopped ({said or 'it still runs'})")
        if liveness().disk_full(said):  # (never a podman line that fails the same way: the full disk, its fix)
            raise ValueError(f"the kill switch could not reach it ({why}); "
                             + liveness().stop_refused(name, pod, said))
        raise ValueError(f"the kill switch could not reach it ({why}) and its pod {pod} could not be stopped "
                         f"({printable(said) or 'it still runs'}): end it now: podman pod rm --force {pod}")
    starts = starts_module()
    with contextlib.suppress(Exception):  # (its history: what list --history says; never fails the stop)
        starts.record(name, "stop", orphan.get("id") or run, run, by="kill switch", why=f"net cut {mode}: {why}"[:300])
    if record.get("directory"):
        with contextlib.suppress(Exception):
            running()  # it has ended: its end is recorded and its run directory goes (forget_ended)
    elif orphan.get("session"):
        with contextlib.suppress(Exception):
            starts.write_exit(orphan["id"], run, None)
            starts.record(name, "exit", orphan["id"], run, status=None)
    LOG.warning("net", f"kill switch {mode} for the orphaned {name} (run {run}): its pod {pod} was stopped")
    return {"cut": None, "cuts": {}, "stopped": True, "why": why, "pod": pod}


def cut_orphans(records, mode):
    """cut_orphan for each of RECORDS at once (an emergency waits for none of them one after the other): [its result
    as net cut --json says it ({"run", "name", "for", "ok", "pending", "cut", "cuts", "error", "orphaned",
    "stopped"}), with "said": its line]."""
    results = [None] * len(records)

    def entry(record):
        name = str((record.get("orphan") or {}).get("name") or record.get("run"))
        return {"run": record.get("run"), "name": name, "for": None, "ok": False, "pending": False, "orphaned": True,
                "stopped": False, "cut": None, "cuts": {}, "error": None}

    def one(index, record):
        found = entry(record)
        shown = printable(found["name"])
        try:
            done = cut_orphan(record, mode)
        except (ValueError, OSError) as exc:
            error = getattr(exc, "strerror", None) or str(exc)
            results[index] = {**found, "error": error,
                              "said": f"{shown}: NOT {'lifted' if mode == 'off' else 'cut'}: {printable(error)}"}
            return
        if done["stopped"]:
            resume = f" Continue it: sandbox-ai resume {shown}" if (record.get("orphan") or {}).get("session") else ""
            results[index] = {**found, "ok": True, "stopped": True,
                              "said": f"{shown}: the kill switch could not reach it ({printable(done['why'])}), so its "
                                      f"pod {printable(done['pod'])} was stopped: nothing of it runs now.{resume}"}
            return
        now = done["cut"]
        holds = f"; with the other cuts there it holds {now}" if now and now != mode else ""
        results[index] = {**found, "ok": True, "cut": now, "cuts": done["cuts"],
                          "said": f"{shown}: kill switch {mode}{holds}: {CUT_TEXT[mode]}. It is orphaned: "
                                  f"{printable(str(record.get('orphaned_why') or ''))}"}
    threads = [threading.Thread(target=one, args=(index, record), daemon=True) for index, record in enumerate(records)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(CUT_SECONDS + ORPHAN_STOP_WAIT + 4 * liveness().PODMAN_TIMEOUT + 30)
    return [result if result is not None else
            {**entry(record), "error": "no answer in time",
             "said": f"{printable(entry(record)['name'])}: NOT cut: no answer in time"}
            for result, record in zip(results, records)]


def cut_with_orphans(runs, record, mode, orphans, out=print, alone=False, every=False, as_json=False):
    """The kill switch MODE for RUNS (cut_runs: with EVERY each one, else RECORD's related runs unless ALONE - RECORD
    being an orphan, which is not among RUNS) and for ORPHANS (orphan_record; or a function that gives them: looked
    for once RUNS are cut, an emergency waits for nothing): one report, as cut_runs gives it."""
    said, status = [], 0
    others = bool(runs) if every else bool(not alone and record is not None and related_runs(runs, record))
    if others:
        status = cut_runs(runs, record, mode, said.append if as_json else out, alone=alone, every=every,
                          as_json=as_json)
    orphans = orphans() if callable(orphans) else orphans
    results = cut_orphans(orphans, mode) if orphans else []
    if as_json:
        report = json.loads("\n".join(said)) if said else {"mode": mode, "runs": []}
        report["runs"] = list(report.get("runs") or []) + [
            {key: value for key, value in result.items() if key != "said"} for result in results]
        out(json.dumps(report, indent=2))
    else:
        for result in results:
            out(result["said"])
        if not others and not results:
            out("no sandbox is running")
    return 1 if status or any(not result["ok"] for result in results) else 0


def resolve(hosts):
    """{host: sorted addresses} for TCP/443 from this machine's resolver."""
    import socket
    result = {}
    for host in hosts:
        try:
            result[host] = sorted({info[4][0] for info in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)})
        except OSError as exc:
            raise ValueError(f"cannot resolve {host}: {exc}") from None
        if not result[host]:
            raise ValueError(f"{host} has no address")
    return result


def vpn_resolver(record):
    """For a run started with --vpn: a resolver NAME -> [addresses] through the VPN's own resolvers (in its running
    container), else None: a name allowed during such a run is never looked up past the VPN."""
    if not (isinstance(record, dict) and record.get("vpn_container")):
        return None
    return launcher().load_vpn_module().resolver_for_run(record)


def tor_record(record):
    """Whether the run RECORD (run.json) is behind a Tor profile: its "vpn_type", or for a run of an older version its
    profile's type (a profile that cannot be read counts as Tor: nothing is opened past it on a guess)."""
    if not isinstance(record, dict) or not record.get("vpn_profile"):
        return False
    if record.get("vpn_type"):
        return record["vpn_type"] == "tor"
    try:
        return launcher().load_vpn_module().load_profile(record["vpn_profile"]).get("type") == "tor"
    except (OSError, ValueError, AttributeError):
        return True


def resolve_with(one):
    """resolve() with ONE (name -> [addresses]) instead of this machine's resolver."""
    def resolve_all(hosts):
        result = {}
        for host in hosts:
            try:
                result[host] = one(host)
            except OSError as exc:
                raise ValueError(f"cannot resolve {host}: {exc}") from None
            if not result[host]:
                raise ValueError(f"{host} has no address")
        return result
    return resolve_all


def public_resolver(resolve_all, notes, apexes=()):
    """RESOLVE_ALL (hosts -> {host: addresses}) keeping only each name's public addresses, as an answered lookup
    opens them (approvals.public_addresses: no loopback, private, link-local or NAT64 address); ValueError for a name
    with none - but a domain's apex (APEXES: released with the names below it) is then left unpinned. NOTES gets what
    was left out."""
    def resolve_public(hosts):
        found = {}
        for host, addresses in resolve_all(hosts).items():
            if host in apexes and not [a for a in addresses if approvals_module().public_addresses_of(a)]:
                notes.append(f"{host}: not opened (not public): {', '.join(addresses) or 'no address'}")
                continue
            public = approvals_module().public_addresses(host, addresses)
            if len(public) < len(addresses):
                notes.append(f"{host}: not opened (not public): "
                             + ", ".join(address for address in addresses if address not in public))
            found[host] = public
        return found
    return resolve_public


def request_for(args, op, resolver=resolve, own=(), opened=False):
    """(request for the supervisor, {host: addresses} for /etc/hosts) from the command line. OWN: the run's own
    networks (run_own), never opened for a name. OPENED: the run is in the mode open or Pentest Mode (open_run): an
    --allow-tcp NAME may point into link-local networks and to the metadata services too (followed_targets)."""
    l = launcher()
    for value in getattr(args, "allow_domain", None) or []:
        l.domain_of(value)  # as the start refuses it, naming --allow-domain (expand_domains left it out)
    wildcards = sorted({h for h in args.allow_host if h.startswith("*.")})
    confirmed = set(getattr(args, "shared_confirmed", None) or ())
    shared = []
    for wildcard in wildcards:
        try:
            # A revoke only narrows: no confirmation. An allow below a shared service: only what the human confirmed.
            l.RUNTIME.wildcard_suffix(wildcard, shared_ok=op != "allow" or wildcard in confirmed)
        except l.RUNTIME.SharedWildcardError as exc:
            raise ValueError(f"--allow-host {wildcard}: {exc} (on a terminal net allow asks; --yes answers yes for "
                             "scripts)") from None
        except ValueError as exc:
            raise ValueError(f"--allow-host {wildcard}: {exc}") from None
        if op == "allow" and l.RUNTIME.shared_wildcard(wildcard):
            shared.append(wildcard)
    hosts = list(dict.fromkeys([h for h in args.allow_host if not h.startswith("*.")]
                               + [h for preset in args.presets for h in l.PRESETS[preset]]))
    for host in hosts:
        # As the start checks it (ASCII labels only: a name in another script is given in its xn-- form), so that
        # --keep never writes a name every later start refuses.
        if len(host) > 253 or not all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", part)
                                      for part in host.split(".")):
            raise ValueError(f"invalid host name: {host!r} (a name outside ASCII in its xn-- form)")
    for value in args.allow:
        if "%" in value:
            raise ValueError(f"--allow does not accept an IPv6 scope ID: {value!r}")
        ipaddress.ip_network(value, strict=False)
    tcp, tcp_names = tcp_given(args.allow_tcp)
    if op == "allow":  # (named, it is opened: what it hands the sandbox is said - launcher.metadata_warnings)
        for line in l.metadata_warnings(tcp, args.allow):
            print(f"sandbox-ai net: WARNING: {line}", file=sys.stderr)
    # An address given as a host (--allow-host 192.0.2.7): its HTTPS, as at the start - never looked up, pinned or
    # followed as a name (the supervisor refused it: "follow_names: not a host name"); main says 443 alone is open.
    literal = [h for h in hosts if re.fullmatch(r"[0-9.]+", h) and len(h.split(".")) == 4
               and all(part.isdigit() and int(part) < 256 for part in h.split("."))]
    hosts = [h for h in hosts if h not in literal]
    names = resolver(hosts) if op == "allow" and hosts else {}
    https = sorted({address for addresses in names.values() for address in addresses}
                   | set(l.host_networks(hosts)) | set(literal))
    request = {"op": op, "nets": list(args.allow), "https": https, "tcp": [[a, p] for a, p in tcp]}
    udp = l.udp_targets(argparse.Namespace(allow_udp=list(getattr(args, "allow_udp", None) or [])))
    if udp:  # (through the run's UDP relay, recorded: runtime_17)
        request["udp"] = [[a, p] for a, p in udp]
    # The names the human gave follow their addresses (runtime NameFollow): --allow-host NAME on HTTPS (private ones
    # too), --allow-tcp NAME:PORT on its port - resolved here, pinned, each address it may point to opened now.
    given = [h for h in args.allow_host if not h.startswith("*.") and h not in getattr(args, "domain_hosts", ())
             and h not in literal]
    if getattr(args, "public_only", False):
        # The agent's name (a release from a question, an answered lookup): followed to public addresses only, as a
        # pinned name is - never "a name you gave", which follows into the LAN (r4 M1: DNS rebinding).
        given = []
    if given:
        request["follow_names"] = list(dict.fromkeys(h.lower().rstrip(".") for h in given))
    if tcp_names:
        request["follow_tcp"] = {}
        for name, port in tcp_names:
            request["follow_tcp"].setdefault(name, []).append(port)
        if op == "allow":
            pins = followed_targets(tcp_names, resolver(sorted(request["follow_tcp"])), own, opened=opened)
            request["tcp"] += [[a, port] for name, port in tcp_names for a in pins[name]
                               if [a, port] not in request["tcp"]]
            names = {**names, **{name: found for name, found in pins.items() if name not in names}}
    ports = sorted(set(getattr(args, "allow_host_port", None) or []))
    if ports:
        request["host_ports"] = ports
    servers = list(dict.fromkeys(getattr(args, "nameserver", []))) or \
        (list(l.DEFAULT_NAMESERVERS) if getattr(args, "dns", False) else [])
    for server in servers:
        if "%" in server:
            raise ValueError(f"--nameserver does not accept an IPv6 scope ID: {server!r}")
        try:
            ipaddress.ip_address(server)
        except ValueError:
            raise ValueError(f"--nameserver {server}: an IP address") from None
    if servers:
        request["dns"] = servers
    if wildcards:
        request["wildcards"] = wildcards  # not for the network change: control op "wildcards" (see change_wildcards)
    if shared:
        request["shared_wildcards"] = shared  # their risk confirmed (the control op's "shared")
    return request, names, hosts


def tcp_given(values):
    """--allow-tcp VALUES as ([(address, port)], [(name, port)]): NAME:PORT apart (the launcher's split_tcp_names);
    ValueError, naming --allow-tcp, for anything else."""
    l = launcher()
    given = argparse.Namespace(allow_tcp=list(values or []))
    names = l.split_tcp_names(given)
    return l.tcp_targets(given), names


def run_own(record):
    """The run RECORD's own networks (follow_refusal's OWN, as its supervisor has them): its config.json's follow.own
    (--subnet, --subnet6) and this computer's interface addresses and route gateways (runtime.own_routes: pasta's)."""
    try:
        config = json.loads((Path(record["session_dir"]) / "config.json").read_text())
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        config = {}
    given = config.get("follow") if isinstance(config, dict) and isinstance(config.get("follow"), dict) else {}
    found = []
    for value in given.get("own") if isinstance(given.get("own"), list) else []:
        with contextlib.suppress(ValueError, TypeError):
            found.append(ipaddress.ip_network(str(value), strict=False))
    return [*found, *launcher().RUNTIME.own_routes()]


def followed_targets(tcp_names, found, own=(), opened=False):
    """{name: [addresses]} of --allow-tcp NAME:PORT (TCP_NAMES) that may be opened: FOUND ({name: addresses}, the
    resolver's) without what a name never opens (runtime.follow_refusal; the human gave the name, so a private one is
    fine; OPENED - the mode open, Pentest Mode -: link-local and the metadata services too) and the run's OWN networks
    (run_own; review L6). ValueError for a name left with none, saying why."""
    l, result = launcher(), {}
    for name in dict.fromkeys(name for name, _ in tcp_names):
        addresses = [str(a) for a in found.get(name) or []]
        refused = {a: l.RUNTIME.follow_refusal(ipaddress.ip_address(a), True, own, open_=opened) for a in addresses}
        result[name] = [a for a in addresses if not refused[a]]
        if not result[name]:
            why = "; ".join(f"{a}: {refused[a]}" for a in addresses) or "no address"
            raise ValueError(f"--allow-tcp {name}: nothing it points to can be opened ({why})")
    return result

def tls_request(args, record):
    """The TLS part of an allow or revoke request: {"no_inspect": [hosts], "upstream_ca": {host: PEM} (allow) or [hosts]
    (revoke)}, only what was given. The CA files are read here, on the host, so that a file that is none stops the
    command before anything changes; the run must have the connection proxy. ValueError says why not."""
    l = launcher()
    hosts = [l.RUNTIME.tls_host(host) for host in dict.fromkeys(getattr(args, "no_inspect", None) or [])]
    given = list(getattr(args, "upstream_ca", None) or [])
    if not hosts and not given:
        return {}
    if isinstance(record.get("proxy"), dict) and record["proxy"].get("enabled") is False:
        raise ValueError(f"{who(record, args.run)} runs without the connection proxy (--no-proxy): there is no TLS to "
                         "open, pass or verify")
    request = {}
    if hosts:
        request["no_inspect"] = hosts
    if given and args.command == "allow":
        request["upstream_ca"] = {}
        for value in given:
            host, path = l.RUNTIME.upstream_ca_item(value)
            request["upstream_ca"][host] = l.RUNTIME.read_upstream_ca(path)
    elif given:  # (taking one back names the host; the file is not read)
        request["upstream_ca"] = [l.RUNTIME.tls_host(value.partition("=")[0], "--upstream-ca") for value in given]
    return request


def upstream_names(args, host):
    """The file(s) --upstream-ca gave for HOST, as the human typed them (for the answer)."""
    return ", ".join(launcher().printable(path) for value in args.upstream_ca
                     for found, path in [launcher().RUNTIME.upstream_ca_item(value)] if found == host) or "its CA"


def wildcards_file(record):
    """The wildcards added during the run (run directory, outside the sandbox): approvals.watch reads them."""
    return Path(record["directory"]) / "wildcards.json"


def shared_file(record):
    """The wildcards below a shared service whose risk you confirmed with `sandbox-ai net allow` (run directory,
    outside the sandbox; written from your command, not from the supervisor's answer): net show --keep keeps only
    those."""
    return Path(record["directory"]) / "shared-wildcards.json"


def confirmed_shared(record):
    """Every wildcard below a shared service whose risk you confirmed for the run: at the start (run.json
    shared_wildcards) and with `sandbox-ai net allow` since."""
    found = [w for w in (record.get("shared_wildcards") or {}) if isinstance(w, str)]
    try:
        added = json.loads(shared_file(record).read_text())
    except (OSError, ValueError, RecursionError, KeyError):
        added = []
    found += [w for w in added if isinstance(w, str)] if isinstance(added, list) else []
    return sorted(set(found))


def shared_of(wildcards):
    """{"*.DOMAIN": the shared suffix} of those of WILDCARDS below a shared service (marked as a risk)."""
    found = {}
    for wildcard in wildcards:
        with contextlib.suppress(ValueError):
            shared = launcher().RUNTIME.shared_wildcard(wildcard)
            if shared:
                found[wildcard] = shared
    return found


def confirm_shared(args, ask=None):
    """The wildcards below a shared service of an allow (--allow-host '*.DOMAIN') not confirmed by
    --allow-shared-wildcard: confirmed by --yes, or by your yes to "allow anyway? [y/N]" on a terminal (ASK: the
    question, for tests). What stays unconfirmed is refused by request_for, naming --allow-shared-wildcard."""
    for wildcard in dict.fromkeys(h for h in args.allow_host if h.startswith("*.")):
        if wildcard in args.shared_confirmed:
            continue
        try:
            risk = launcher().RUNTIME.shared_wildcard_risk(wildcard)
        except ValueError:
            risk = None
        if not risk:
            continue
        if getattr(args, "yes", False):
            args.shared_confirmed.add(wildcard)
            continue
        question = ask
        if question is None and sys.stdin.isatty() and sys.stderr.isatty():
            def question(text):
                print(f"sandbox-ai net: {launcher().printable(text)}", file=sys.stderr)
                try:
                    return input("sandbox-ai net: allow anyway? [y/N] ").strip().lower() in ("y", "yes")
                except EOFError:
                    return False
        if question is not None and question(f"--allow-host {wildcard}: {risk}"):
            args.shared_confirmed.add(wildcard)


def run_wildcards(record):
    """Every *.DOMAIN of the run: the start's (run.json allow_wildcards) and those added since."""
    found = [w for w in record.get("allow_wildcards") or [] if isinstance(w, str)]
    try:
        added = json.loads(wildcards_file(record).read_text())
    except (OSError, ValueError, RecursionError):
        added = []
    found += [w for w in added if isinstance(w, str)] if isinstance(added, list) else []
    return sorted(set(found))


def real_dns(record):
    """The run RECORD resolves past the sandbox's DNS stub (started with --dns or --nameserver): its resolv.conf names
    real nameservers. A name below a wildcard then opens only as its connection proves it (address_by_name)."""
    try:
        resolv = (Path(record["session_dir"]) / "resolv.conf").read_text()
    except (OSError, KeyError, TypeError):
        resolv = ""
    return "nameserver 127.0.0.1" not in resolv


def change_wildcards(record, op, wildcards, apply=True, shared=(), options=None):
    """Add (allow) or take back (revoke) WILDCARDS during the run: the supervisor's DNS stub holds the lookups below
    them, the launcher answers those on the host. Only for a run that asks questions. SHARED: those below a shared
    service whose risk you confirmed (refused where the administrator's policy forbids them, as the supervisor
    refuses them in a strict mode). APPLY False only checks (before anything of the command changes). OPTIONS: the
    start options of the whole command, for the restart a run that cannot take them while it runs is offered."""
    import tempfile
    l = launcher()
    started = set(record.get("allow_wildcards") or [])
    if op == "allow":
        try:
            config = json.loads((Path(record["session_dir"]) / "config.json").read_text())
        except (OSError, ValueError, KeyError, RecursionError):
            config = {}
        config = config if isinstance(config, dict) else {}
        if not config.get("ask"):
            said = ("--allow-host *.DOMAIN (and --allow-domain) needs a sandbox that asks (not one started with --ask "
                    "off or --no-proxy): a name below it is opened as its lookup is answered, and nobody answers it "
                    "there; name the hosts one by one (--allow-host NAME)")
            if isinstance(record.get("proxy"), dict) and record["proxy"].get("enabled") is False:
                raise ValueError(said)  # (without the proxy nothing asks: the names one by one are the way)
            # (--ask off: the restart that asks - with the wildcard - asked on a terminal, a button in the app and the
            # web; dead-end round R06)
            raise restart_refusal("--allow-host *.DOMAIN (and --allow-domain) cannot be added to this sandbox while "
                                  "it runs: it was started with --ask off, and a name below it is opened as its "
                                  "lookup is answered; it needs a restart with --ask on (or name the hosts one by "
                                  "one)", record,
                                  ["--ask", "on", *(options if options is not None else [
                                      word for wildcard in wildcards for word in ("--allow-host", wildcard)])])
        if real_dns(record) and config.get("address_by_name") not in ("follow", "verified"):
            # (the start's own rule, agent_sandbox.wildcard_with_dns: with address_by_name verified the proxy opens
            # a name below it as its connection proves it; a run of a sandbox-ai before 0.2.25 has no such setting)
            # (the restart that gives it - with address_by_name verified and the wildcard - asked on a terminal, a
            # button in the app and the web: restart_refusal; dead-end round R06)
            raise restart_refusal("--allow-host *.DOMAIN (and --allow-domain) cannot be added to this sandbox while "
                                  "it runs: it was started with real DNS (--dns or --nameserver) and address_by_name "
                                  "ask, so nothing would open the addresses of the names below it; it needs a restart "
                                  "with --address-by-name verified (or name the hosts one by one)", record,
                                  ["--address-by-name", "verified", *(options if options is not None else [
                                      word for wildcard in wildcards for word in ("--allow-host", wildcard)])])
        policy = l.load_policy()
        ceiling = argparse.Namespace(policy={k: policy[k] for k in ("allow_within", "allow_hosts") if k in policy})
        outside = [w for w in wildcards if not l.within_ceiling(ceiling, host=w)]
        if outside:
            raise ValueError(f"{', '.join(outside)} is not among the hosts the administrator's policy allows "
                             "(allow_hosts)")
        if shared and (policy.get("forbid_shared_wildcards") is True or
                       "--allow-shared-wildcard" in (policy.get("forbid") or [])):
            raise ValueError(f"{', '.join(shared)}: a wildcard below a shared service, which the administrator's "
                             "policy forbids (forbid_shared_wildcards); give the hosts by name instead")
    else:
        fixed = sorted(set(wildcards) & started)
        if fixed:
            # (with the restart without it where the start's own options gave it - dead-end round R25: before, only
            # "it stays until the run ends")
            raise started_refusal(f"{', '.join(fixed)} was given at the start: it stays until the run ends", record,
                                  "wildcard", fixed)
        unknown = sorted(set(wildcards) - set(run_wildcards(record)))
        if unknown:
            raise ValueError(f"{', '.join(unknown)} was not allowed during this run")
    if not apply:
        return None
    # The supervisor's answer and the file written from it, as one step under the run's lock: two commands at once
    # (allow and revoke) must not write their answers in the other order, nor share a temporary file.
    with hosts_lock(record):
        answer = ask(record["directory"], {"op": "wildcards", "add" if op == "allow" else "remove": wildcards,
                                           **({"shared": list(shared)} if shared else {})})
        now = sorted(f"*.{suffix}" for suffix in answer.get("wildcards", []))
        if shared:  # your confirmation, recorded from your command (not from the supervisor's answer)
            confirmed = sorted(set(confirmed_shared({"directory": record["directory"]})) | set(shared))
            write_json_atomic(shared_file(record), confirmed)
        target = wildcards_file(record)
        fd, temporary = tempfile.mkstemp(prefix=".wildcards.", suffix=".tmp", dir=target.parent)
        try:
            with os.fdopen(fd, "w") as stream:
                stream.write(json.dumps(now))
            os.replace(temporary, target)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            raise
    return now


def write_json_atomic(target, value):
    """VALUE as JSON into TARGET, replaced in one step (a temporary file of its own beside it)."""
    import tempfile
    fd, temporary = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(json.dumps(value))
        os.replace(temporary, target)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


# Longer than a firewall change may take in the sandbox (runtime.NFT_SECONDS, 30 s): a change the supervisor
# applies late must not leave this command believing it failed, with names.json never written.
ASK_SECONDS = 45
