# Part 1 of 2 of sandbox/starts.py: not a module. starts.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of starts.py.
def _lazy_regex():
    """LazyRegex (lazyre.py: a pattern compiled at its first use, not at import), the one copy of this process."""
    import sys
    loaded = sys.modules.get("sandbox_ai_lazyre")
    if loaded is None:
        import importlib.util
        import os
        spec = importlib.util.spec_from_file_location(
            "sandbox_ai_lazyre", os.path.join(os.path.dirname(os.path.realpath(__file__)), "lazyre.py"))
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_lazyre", loaded)
    return loaded.LazyRegex


LazyRegex = _lazy_regex()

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
STATE_ORDER = {"running": 0, "paused": 1, "orphaned": 1, "stopped": 2, "ended": 3, "damaged": 4}
HISTORY_LIMIT = 256 << 10  # bytes of one name's history; beyond, the oldest entries go
HISTORY_KEEP = 400         # entries kept when a history is trimmed
_modules = {}
_launcher_source = None  # the launcher() of the module that loaded this one (sessions.starts): one launcher for both
_sources = {}  # {name: function}: where module(NAME) takes it from (the launcher's run: its own sessions.py)


def module(name):
    """sandbox-ai's module NAME (agent_sandbox, sessions, net, mcp, textout), loaded once by path (the
    commands run with python -I: the script directory is not on sys.path). One launcher for all of them, loaded when
    the first needs it: a listing (`sandbox-ai list`, which the app asks every few seconds) loads none."""
    if name not in _modules:
        if name == "agent_sandbox" and _launcher_source is not None:
            loaded = _launcher_source()
        elif name in _sources:
            loaded = _sources[name]()
        else:
            spec = importlib.util.spec_from_file_location(f"sandbox_ai_{name}_for_starts", HERE / f"{name}.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
        if name == "agent_sandbox":
            for other in _modules.values():  # those loaded before it
                if getattr(other, "_launcher", False) is None:
                    other._launcher = loaded
        elif hasattr(loaded, "_launcher"):
            if "agent_sandbox" in _modules:
                loaded._launcher = _modules["agent_sandbox"]
            elif hasattr(loaded, "_launcher_source"):
                loaded._launcher_source = launcher
            else:
                loaded._launcher = module("agent_sandbox")
        if name != "liveness" and hasattr(loaded, "_liveness"):
            loaded._liveness = module("liveness")  # one Podman listing (cached) for all of them
        _modules[name] = loaded
    return _modules[name]


def launcher():
    return module("agent_sandbox")


def state_root():
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai"


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def valid_name(name):
    return isinstance(name, str) and re.fullmatch(module("sessions").SESSION_NAME, name) is not None


def check_name(name, option="name"):
    if not valid_name(name):
        raise ValueError(f"{option}: 1-40 characters from letters, digits, '_', '.', '-', starting with a letter or "
                         f"digit: {launcher_printable(str(name))!r}")
    if name.startswith("mcp-"):
        raise ValueError(f"{option}: names starting with mcp- belong to the MCP server sandboxes")


def sanitise(value):
    """VALUE (a folder name) made fit for a name: other characters become '-', at most 40 of them."""
    result = re.sub(r"-{2,}", "-", re.sub(r"[^A-Za-z0-9_.-]+", "-", str(value))).strip("-._")
    return result[:40].rstrip("-._") or "work"


def auto_name(agent, project, taken=None, token=None):
    """AGENT-PROJECT-xxxx, not in use (TAKEN, default: names_in_use()); PROJECT is shortened to fit 40. TOKEN: the
    function that gives the 4 random characters (default: secrets.token_hex; secrets is loaded here, 3 ms of every command)."""
    if token is None:
        import secrets
        token = secrets.token_hex
    taken = names_in_use() if taken is None else taken
    project = sanitise(project)[:max(1, 40 - len(agent) - 6)].rstrip("-._") or "w"
    for _ in range(100):
        name = f"{agent}-{project}-{token(2)}"
        if name not in taken:
            return name
    raise ValueError("no free automatic name; choose one with --name")


NAME_STYLES = ("codename", "project")  # the names of starts without --name: "name_style" in defaults.json


def default_name(agent, project, style="codename", taken=None):
    """The name of a start without --name: a codename such as brisk-otter-lantern (STYLE "codename", the default;
    codenames.py) not in TAKEN (default: names_taken()), or AGENT-PROJECT-xxxx (STYLE "project", auto_name)."""
    if style == "project":
        return auto_name(agent, project, taken)
    if style != "codename":
        raise ValueError(f"name style: one of {', '.join(NAME_STYLES)}")
    return module("codenames").free_codename(names_taken() if taken is None else taken)


def names_taken(found=None):
    """What a new codename must not be: the names and ids of what runs and what is kept (names_in_use), the
    teams' names (sandbox-ai team) and every name with a history (an ended start's, list --history)."""
    taken = set(names_in_use(found))
    try:
        teams = module("team").teams_dir()
        if teams.is_dir():
            taken.update(path.name for path in teams.iterdir())
    except OSError:
        pass
    try:
        if history_dir().is_dir():
            taken.update(path.name[:-len(".jsonl")] for path in history_dir().iterdir() if path.name.endswith(".jsonl"))
    except OSError:
        pass
    return taken


def names_in_use(found=None):
    """The names and ids of what runs and what is kept (not of ended starts)."""
    found = entries() if found is None else found
    return {value for entry in found for value in (entry.get("name"), entry.get("id"), entry.get("run")) if value}


def check_free(name, found=None, own=None):
    """Refuse NAME when another start (not OWN, an entry) runs or is kept under it, or has it as its id."""
    found = entries() if found is None else found
    for entry in found:
        if entry is own or (own is not None and entry.get("id") == own.get("id")):
            continue
        if name in (entry.get("name"), entry.get("id"), entry.get("run")):
            shown = launcher_printable(name)
            if entry["state"] == "stopped":
                # Its id or run id (renamed since: `list` shows another name): named as `list` shows it.
                listed = launcher_printable(str(entry.get("name") or name))
                which = "a kept start (stopped" if listed == shown else \
                    f"the kept start {listed} (stopped; {shown} is its run id" if name == entry.get("run") else \
                    f"the kept start {listed} (stopped; {shown} is its id, the name it was started with"
                raise ValueError(f"The name {shown} belongs to {which}); continue it with: sandbox-ai resume "
                                 f"{listed}, or remove it: sandbox-ai delete {listed}; or choose another name")
            # (renamed since, as above: the list shows it under its name now, not under this one - review 092 r3)
            listed = launcher_printable(str(entry.get("name") or name))
            whose = "" if listed == shown else \
                f" by {listed}: {shown} is its run id" if name == entry.get("run") else \
                f" by {listed}: {shown} is its id, the name it was started with"
            raise ValueError(f"The name {shown} is in use ({entry['state']} {entry['kind']}){whose}; choose another "
                             "with --name, or see: sandbox-ai list")


def history_dir():
    return state_root() / "history"


def history_path(name):
    if not valid_name(name):
        raise ValueError(f"no history for {launcher_printable(str(name))!r}: not a name")
    return history_dir() / f"{name}.jsonl"


def record(name, event, ident, run=None, **details):
    """Append EVENT (start, exit, pause, resume, stop, rebirth, rename) of the start IDENT (its start directory or
    run id) to NAME's history; True if written. Never raises: a start does not fail over its history."""
    try:
        path = history_path(name)
        entry = {"time": now(), "event": event, "name": name, "id": ident, "run": run,
                 **{key: value for key, value in details.items()
                    if value is not None or (event, key) == ("exit", "status")}}  # an exit without a status: unknown
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                return False
            os.write(fd, (json.dumps(entry) + "\n").encode())
            size = os.fstat(fd).st_size
        finally:
            os.close(fd)
        if size > HISTORY_LIMIT:
            write_history(name, history(name)[-HISTORY_KEEP:])
        return True
    except (OSError, ValueError, TypeError):
        return False


def history(name):
    """The entries of NAME's history, oldest first ([] without one); damaged lines are skipped."""
    path = history_path(name)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError:
        return []
    if not stat.S_ISREG(os.fstat(fd).st_mode):  # (before Python wraps it, which refuses a folder: class review R2C-8)
        os.close(fd)
        return []
    with os.fdopen(fd, "rb") as stream:
        data = stream.read(HISTORY_LIMIT * 2)
    found = []
    for line in data.splitlines():
        try:
            entry = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(entry, dict) and isinstance(entry.get("event"), str):
            found.append(entry)
    return found


def write_history(name, found):
    """Replace NAME's history with FOUND (entries); an empty one removes the file."""
    import tempfile
    path = history_path(name)
    if not found:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".history-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.writelines(json.dumps(entry) + "\n" for entry in found)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def move_history(old, new, ident):
    """Rename: the entries of the start IDENT go from OLD's history to NEW's (merged in time order); OLD's other
    entries (earlier starts of that name) stay. Both note the rename."""
    if valid_name(old):
        moving = [entry for entry in history(old) if entry.get("id") == ident]
        write_history(old, [entry for entry in history(old) if entry.get("id") != ident])
        if moving:
            write_history(new, sorted(history(new) + moving, key=lambda entry: str(entry.get("time"))))
        record(old, "rename", ident, to=new)
    record(new, "rename", ident, **{"from": old})


def run_event(control_dir, event, status=None, cause=None):
    """EVENT of the run whose control directory is CONTROL_DIR (its run.json says name, start and run), in its
    name's history: the launcher's start and exit. An exit is noted once per run."""
    data = read_json(Path(control_dir) / "run.json")
    if data is None or not valid_name(data.get("name")):
        return False
    run, ident = data.get("run"), data.get("start") or data.get("run")
    if event == "exit" and any(entry.get("run") == run and entry.get("event") == "exit"
                               for entry in history(data["name"])[-20:]):
        return False
    details = {"agent": data.get("agent"), "workspace": data.get("workspace")} if event == "start" else {}
    if event == "exit":
        details["status"] = status
        if isinstance(cause, dict) and cause.get("ended_by"):  # why it ended, as its launcher knew it (endcause.py)
            details["ended_by"] = str(cause["ended_by"])[:40]
        if data.get("start"):
            try:
                write_exit(data["start"], run, status, cause)
            except OSError as exc:  # (a full disk: the freeing below and the history line still come)
                LOG.warning("starts", f"{data['name']}: the end of the run {run} could not be recorded (exit.json)",
                            exc)
            prune_at_end(data["start"], run)  # the caches the run made in its kept HOME (prune_caches)
    return record(data["name"], event, ident, run, **details)


def write_exit(key, run, status, cause=None):
    """exit.json in the directory of the start KEY: which run ended when, with which status (the start's last use
    and what sandbox-ai list shows of it) and - CAUSE, its launcher's word (endcause.at_end) - by what
    ("ended_by", "evidence"; "last_commands": the agent's newest shell commands when a signal from the sandbox ended
    it)."""
    import tempfile
    try:
        directory = module("sessions").session_dir(key)
    except ValueError:
        return
    if not directory.is_dir() or directory.is_symlink():
        return
    current = read_json(directory / "session.json")
    if current is not None and isinstance(current.get("run"), str) and current["run"] != run:
        return  # the end of an earlier run, found late (net.forget_ended): the start runs again since
    fd, temporary = tempfile.mkstemp(prefix=".exit-", dir=directory)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump({"run": run, "status": status, "ended": now(),
                       **({"ended_by": str(cause.get("ended_by"))[:40],
                           "evidence": str(cause.get("evidence") or "")[:600]}
                          if isinstance(cause, dict) and cause.get("ended_by") else {}),
                       **({"last_commands": [{"at": str(entry.get("at") or "")[:40],
                                              "command": str(entry.get("command") or "")[:300]}
                                             for entry in cause["last_commands"][:10] if isinstance(entry, dict)]}
                          if isinstance(cause, dict) and isinstance(cause.get("last_commands"), list) else {})},
                      stream)
        os.replace(temporary, directory / "exit.json")
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def rewrite_json(path, changes):
    """Set CHANGES in the JSON object in PATH, replacing the file as a whole (readers never see half of it)."""
    import tempfile
    data = read_json(path)
    if data is None:
        raise ValueError(f"cannot read {path}")
    data.update(changes)
    fd, temporary = tempfile.mkstemp(prefix=".rewrite-", dir=Path(path).parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(data, stream, indent=2)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def keep_days():
    """"keep_days" of your defaults file (~/.config/sandbox-ai/defaults.json), or None: kept starts unused for
    longer expire - at every start too. The launcher checks the file at every start; here a broken value only means
    no expiry. Without it the default expiry applies (expiry_setting)."""
    days, origin = expiry_setting()
    return days if origin == "keep_days" else None


# Without keep_days in your defaults, the stopped kept starts unused for DEFAULT_KEEP_DAYS days are removed by gc and
# the daily background pass (never at a start, never a start that runs, is paused or orphaned) - once it was announced
# (EXPIRY_FILE: when, and which starts it named) and EXPIRY_GRACE days have passed since; keep_days 0 switches it off.
DEFAULT_KEEP_DAYS = 90
EXPIRY_GRACE = 14
# gc --keep-per-project N: a project's older starts go only when they were unused for this long (--min-age DAYS)
KEEP_MIN_AGE_DAYS = 14
EXPIRY_FILE = "expiry.json"
EXPIRY_OFF = "sandbox-ai defaults set keep_days 0"


def expiry_setting():
    """(days, origin) of the kept starts' expiry: (N, "keep_days") with keep_days N in your defaults, (None, "off")
    with keep_days 0, (DEFAULT_KEEP_DAYS, "default") without keep_days, (None, "invalid") for a broken value (the
    launcher refuses it at a start; here it only means no expiry)."""
    path = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "defaults.json"
    data = read_json(path)
    if data is None:
        if os.path.lexists(path):
            return None, "invalid"  # (unreadable: never a reason to remove anything)
        data = {}
    if "keep_days" not in data:
        return DEFAULT_KEEP_DAYS, "default"
    days = data["keep_days"]
    if not isinstance(days, int) or isinstance(days, bool) or days < 0:
        return None, "invalid"
    return (days, "keep_days") if days >= 1 else (None, "off")


LOG_DAYS_OFF = "sandbox-ai defaults set log_days 0"


def log_days_setting():
    """(days, origin) of the logs' age limit (statedirs.old_logs): (N, "log_days") with log_days N in your defaults,
    (None, "off") with log_days 0, (statedirs.LOG_DAYS, "default") without it, (None, "invalid") for a broken value
    (the launcher refuses it at a start; here it only means nothing is removed)."""
    path = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "defaults.json"
    data = read_json(path)
    if data is None:
        if os.path.lexists(path):
            return None, "invalid"
        data = {}
    if "log_days" not in data:
        return module("statedirs").LOG_DAYS, "default"
    days = data["log_days"]
    if not isinstance(days, int) or isinstance(days, bool) or days < 0:
        return None, "invalid"
    return (days, "log_days") if days >= 1 else (None, "off")


PRUNE_CACHES_OFF = "sandbox-ai defaults set prune_caches false"
PRUNE_CACHES_UNUSED_DAYS = 7  # the daily pass empties the caches of the kept starts unused for this long


def prune_caches_on():
    """Whether the download caches of kept HOMEs are dropped by themselves (prune_caches of your defaults, true
    without it): at the end of a start, by plain gc and by the daily pass - only those the tools fill again
    (state_classes: the "cache" tier). A broken defaults file or value counts as off: nothing is removed on a guess."""
    path = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "defaults.json"
    data = read_json(path)
    if data is None:
        return not os.path.lexists(path)
    return data.get("prune_caches", True) is True


def expire_logs(dry_run=False, now=None, shown=True):
    """The age limit of the logs: the log files nothing was written into for more than log_days days (statedirs.old_logs
    - never the log a running run writes) removed, or only listed (DRY_RUN). Without log_days (the default: 30 days)
    only from LOG_DAYS_GRACE days after it was first said to you: SHOWN - gc, its dry run, gc --usage and the app show
    their result; the daily pass in the background does not (it only records that it found such logs), a start says
    it itself (log_days_notice). state/log-days.json: "noticed" (found first), "said" (shown first). {"days",
    "origin", "off", "found" (count), "bytes", "removed" (paths), "freed", "removed_from" (the default's first day,
    ISO; None while it was not said), "errors"}."""
    statedirs = module("statedirs")
    now = time.time() if now is None else now
    days, origin = log_days_setting()
    result = {"days": days, "origin": origin, "off": LOG_DAYS_OFF, "found": 0, "bytes": 0, "removed": [], "freed": 0,
              "removed_from": None, "errors": []}
    if days is None:
        return result
    try:
        runs = registered_runs()
    except (OSError, ValueError, RuntimeError) as exc:
        result["errors"].append(f"which runs still run could not be told ({exc}): no log was removed")
        return result
    busy = [record["log_dir"] for record in runs.values() if isinstance(record.get("log_dir"), str)]
    found = statedirs.old_logs(None, days, set(runs), busy, now)
    result.update(found=len(found), bytes=sum(item["bytes"] for item in found))
    if origin == "default" and found:
        # Round 1 started the grace in the background (the daily pass): 14 days later the logs went, said to nobody.
        path = state_root() / statedirs.LOG_DAYS_FILE
        notice = read_json(path) or {}
        said = seconds(notice.get("said"))
        if seconds(notice.get("noticed")) is None or (said is None and shown):
            notice.setdefault("noticed", iso(now))
            if shown:
                notice["said"] = iso(now)
            if write_notice(path, notice) and shown:
                said = now
                LOG.info("starts", f"the default age limit of the logs ({days} days) announced; removals from "
                                   f"{iso(now + statedirs.LOG_DAYS_GRACE * 86400)} on")
        if said is None:
            return result  # not said to you yet: nothing goes
        result["removed_from"] = iso(said + statedirs.LOG_DAYS_GRACE * 86400)
        if now < said + statedirs.LOG_DAYS_GRACE * 86400:
            return result
    if dry_run or not found:
        return result
    removed = statedirs.remove_old_logs(found, days, now)
    result.update(removed=removed["removed"], freed=removed["bytes"], errors=removed["errors"])
    return result


def log_days_cutoff(now=None):
    """The time (seconds) before which a log goes by the age limit of the logs now (expire_logs: log_days set, or the
    default once its grace is over), or None (off, invalid, or the default not said or within its grace)."""
    now = time.time() if now is None else now
    days, origin = log_days_setting()
    if days is None:
        return None
    if origin == "default":
        notice = read_json(state_root() / module("statedirs").LOG_DAYS_FILE) or {}
        said = seconds(notice.get("said"))
        if said is None or now < said + module("statedirs").LOG_DAYS_GRACE * 86400:
            return None
    return now - days * 86400


def log_days_notice(when=None):
    """What a start says about the default age limit of the logs (once a day), from when a pass found logs older than
    it until its grace is over: from when gc and its daily pass remove them, and how to keep them - said here first,
    the grace starts now. None otherwise (nothing found, the grace over, log_days set or off)."""
    when = time.time() if when is None else when
    days, origin = log_days_setting()
    if origin != "default":
        return None
    path = state_root() / module("statedirs").LOG_DAYS_FILE
    notice = read_json(path)
    if notice is None or seconds(notice.get("noticed")) is None:
        return None
    grace = module("statedirs").LOG_DAYS_GRACE * 86400
    said, last = seconds(notice.get("said")), seconds(notice.get("last_said"))
    if said is not None and (when >= said + grace or (last is not None and 0 <= when - last < 86400)):
        return None
    if said is None:
        notice["said"] = iso(when)
        said = when
    notice["last_said"] = iso(when)
    if not write_notice(path, notice):
        return None
    return (f"logs older than {days} days (connection logs with their bodies, file, process and LLM traffic logs) are "
            f"removed from {shown_time(iso(said + grace))} UTC on, by sandbox-ai gc and its daily pass (the default; "
            f"no log_days in your defaults). To keep them longer: sandbox-ai defaults set log_days DAYS; never: "
            f"{LOG_DAYS_OFF}")


def seconds(value):
    """An ISO time of a record (UTC) as seconds since the epoch, or None."""
    import calendar
    try:
        return calendar.timegm(time.strptime(str(value), "%Y-%m-%dT%H:%M:%SZ"))
    except ValueError:
        return None


def iso(when):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(when))


def text(value):
    """VALUE as a string for a JSON field, or None (records are read from disk: any type may be there)."""
    return value if isinstance(value, str) else None


def read_json(path):
    """The JSON object in PATH, or None (missing, unreadable, not an object)."""
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def mode_of(record_):
    """The security mode a running sandbox records in its run.json (modes.py), or None."""
    mode = record_.get("mode") if isinstance(record_, dict) else None
    return text(mode.get("name")) if isinstance(mode, dict) else None


def pentest_of(record_):
    """Whether a running sandbox is in Pentest Mode (run.json "pentest": {"on": true}, `sandbox-ai pentest`)."""
    marked = record_.get("pentest") if isinstance(record_, dict) else None
    return isinstance(marked, dict) and marked.get("on") is True


def mode_started_of(record_):
    """The security mode a running sandbox started with (run.json "mode" -> "started": kept once `sandbox-ai mode`
    changed it while it runs; else the mode itself), or None."""
    mode = record_.get("mode") if isinstance(record_, dict) else None
    if not isinstance(mode, dict):
        return None
    started = text(mode.get("started")) or text(mode.get("name"))
    return started if started in modes_module().NAMES else None


def mode_pending_of(record_):
    """What of a running sandbox's mode still needs a restart (run.json "mode" -> "restart", after `sandbox-ai mode`
    changed it while it runs): a list of short texts, [] for none."""
    mode = record_.get("mode") if isinstance(record_, dict) else None
    pending = mode.get("restart") if isinstance(mode, dict) else None
    return [text(item) for item in pending if text(item)][:20] if isinstance(pending, list) else []


def ask_of(record_):
    """How a running sandbox's questions are answered, from its run.json: "on" (asked), "off" (refused), "allow"
    (--ask allow: every one allowed at once, nobody asked), or None (no proxy, or an older version: not recorded)."""
    ask = record_.get("ask") if isinstance(record_, dict) else None
    return ask if ask in ("on", "off", "allow") else None


def start_entries(prune=True):
    """{id: entry} of the start directories: detachable sessions and kept starts, in every state. PRUNE: remove
    the ended ones that kept no HOME on the way (only their history is left)."""
    sessions = module("sessions")
    days = keep_days()
    found, boot = {}, {}
    try:
        directories = sorted(path for path in sessions.root().iterdir() if path.is_dir() and not path.is_symlink())
    except OSError:
        return found
    for directory in directories:
        key = directory.name
        if not (directory / "session.json").exists() or not re.fullmatch(sessions.START_ID, key):
            continue
        data = read_json(directory / "session.json")
        # A start that keeps its HOME is never pruned (prune reads the record again to find that out): only the others
        # go to prune - and a record prune cannot load (a damaged one) is left to the check below.
        if prune and not (data is not None and sessions.shape_problem(data) is None and sessions.keeps_home(data)) \
                and sessions.prune(key):
            continue  # ended without a kept HOME: only its history is left
        if data is None or data.get("agent") not in AGENTS or \
                not isinstance(data.get("options"), list):  # as `session list` judges it
            found[key] = {"name": key, "id": key, "kind": "session", "agent": None, "state": "damaged",
                          "home": None, "attachable": False, "directory": str(directory)}
            continue
        seen = {}  # (status' look at why an orphaned one lost its supervisor: said below, not looked at twice)
        try:
            state = sessions.status(key, data, seen=seen)
        except (OSError, ValueError, TypeError):
            state = "damaged"
        terminal = ("ready", "")
        if state == "running" and hasattr(sessions, "terminal_state"):
            try:
                terminal = sessions.terminal_state(key, data)
            except (OSError, ValueError, TypeError):
                terminal = ("ready", "")
        ended = read_json(directory / "exit.json") or {}
        keep = sessions.keeps_home(data)
        own = sessions.own_home(data)
        used = max(value for value in (text(data.get("created")), text(data.get("started")), text(ended.get("ended")),
                                       "") if value is not None)
        expires = iso(seconds(used) + days * 86400) if days and keep and seconds(used) else None
        status = ended.get("status")
        why = None
        if state == "stopped" and (ended or (directory / sessions.STOP_RECORD).exists()
                                   or (directory / "run-facts.json").exists()):  # (endcause.END_FACTS)
            # Why its last run ended (endcause.explain: who stopped it, its launcher's word, the agent's exit).
            with contextlib.suppress(Exception):
                cause = module("endcause")
                if "time" not in boot:
                    boot["time"] = cause.boot_time()  # (once for the listing: every stopped start asked /proc/stat)
                run = data.get("run") if isinstance(data.get("run"), str) else None
                why = cause.explain(ended, stop=sessions.stop_reason(key, data), tmux=sessions.tmux_ended(key),
                                    facts=cause.read_record(directory, cause.END_FACTS, run=run) if run else None,
                                    words=cause.read_record(directory, cause.LAST_WORDS, run=run) if run else None,
                                    boot=boot["time"], look=lambda seen, where=directory: module(
                                        "lifesigns").diagnose(seen, where, platform="files"))
        orphan = None
        if state == "orphaned":  # what ended its supervisor, when, and what keeps it from happening again
            with contextlib.suppress(Exception):  # (an orphan whose cause cannot be found is listed orphaned without one: never the whole list lost)
                orphan = seen["orphaned_cause"] if "orphaned_cause" in seen else sessions.orphan_cause(key, data)
                orphan = {**orphan, "help": module("endcause").orphan_help(orphan, sessions.display(key, data))} \
                    if orphan else None
        found[key] = {"name": sessions.display(key, data), "id": key,
                      **({"orphaned_cause": orphan} if orphan else {}),
                      "kind": "run" if sessions.foreground(data) else "session", "agent": data["agent"],
                      "backend": text(data.get("backend")), "state": state,
                      # (a canary's pause: said in every list - and on a stopped start until it is answered)
                      **(paused_by(directory) if state in ("paused", "stopped", "orphaned") else {}),
                      "home": "own" if own else "kept" if keep else "discarded", "keep": keep,
                      **({"own_home": own} if own else {}),  # (a folder of yours: review 2026-12-02 r3-1)
                      "attachable": state in ("running", "orphaned") and not sessions.foreground(data)
                      and terminal[0] not in ("missing", "ended"),
                      # (a running session: whether its terminal is there yet - starting - or it runs without one)
                      **({"terminal": terminal[0]} if state == "running" else {}),
                      **({"terminal_log": terminal[1]} if terminal[0] in ("missing", "ended") else {}),
                      **({"terminal_step": terminal[1]} if terminal[0] == "starting" and terminal[1] else {}),
                      "run": text(data.get("run")) if state != "stopped" or sessions.foreground(data) else None,
                      "pid": data.get("pid") if state not in ("stopped", "orphaned") else None,
                      "started": text(data.get("started")) or text(data.get("created")),
                      "created": text(data.get("created")), "ended": text(ended.get("ended")),
                      "status": status if isinstance(status, int) and not isinstance(status, bool) else None,
                      **({"ended_by": why["ended_by"], "ended_evidence": why["evidence"],
                          "ended_help": module("endcause").help_for(why, sessions.display(key, data))} if why else {}),
                      "last_used": used or None, "expires": expires,
                      "expired": bool(expires and state == "stopped" and expires < now()),
                      "workspace": text(data.get("workspace")), "project": text(data.get("project")),
                      "mcp": mcp_names(data["options"]), "llm": llm_choice(data["options"]),
                      # ARTEX's data with it - its options run ARTEX (--artex, or its preset's), or a start of it made
                      # or used ARTEX's volume (services.ARTEX_MARK: whatever its options say now) -: its delete asks
                      # about ARTEX's data (the app, the web)
                      "artex": artex_in(data["options"]) or (directory / "artex-volume").is_file(),
                      # the browser the session predefines (its --browser, or the kind chosen at a browser start):
                      # None - the app and the web ask which browser opens now
                      "browser_preset": browser_preset(data),
                      "directory": str(directory),
                      # the app's terminal tab it was started in (sessions.launch): the app attaches it after a restart
                      "app_tab": text(data.get("app_tab")) if state != "stopped" else None}
    return found


def browser_preset(data):
    """browser.preset of a session's record DATA (its options, its "browser_chosen"), None for none or a damaged one."""
    try:
        return module("browser").preset(data.get("options"), data.get("browser_chosen"))
    except Exception:  # (a listing never fails for it)
        return None


def artex_in(options):
    """Whether a start's saved OPTIONS run ARTEX beside it: --artex (-ax), or a --preset whose options have it."""
    options = options if isinstance(options, list) else []
    for index, token in enumerate(options):
        if token in ("--artex", "-ax"):
            return True
        name = options[index + 1] if token == "--preset" and index + 1 < len(options) else \
            token.partition("=")[2] if isinstance(token, str) and token.startswith("--preset=") else None
        if isinstance(name, str) and name:
            try:
                if "--artex" in (module("presets").load(name).get("options") or []):
                    return True
            except Exception:  # noqa: BLE001 - a preset that is gone or damaged: not said (a listing never fails)
                pass
    return False


# llm.parse_models: NAME[:MODEL[,MODEL...]]
LLM_CHOICE = LazyRegex(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}(?::[\w.:/@+-]{1,200}(?:,[\w.:/@+-]{1,200}){0,49})?",
                        re.ASCII)


def llm_choice(options):
    """The LLM server OPTIONS (a start's saved options) name as --llm NAME[:MODEL[,MODEL...]] (the last one given), or
    None: the app and the web show that server's status (sandbox-ai llm status NAME) beside the start."""
    found = None
    for index, token in enumerate(options if isinstance(options, list) else []):
        if token in ("--llm", "-lm") and index + 1 < len(options) and isinstance(options[index + 1], str):
            found = options[index + 1]
        elif isinstance(token, str) and token.startswith(("--llm=", "-lm=")):
            found = token.partition("=")[2]
    return found if isinstance(found, str) and LLM_CHOICE.fullmatch(found) else None


def record_llm(record_):
    """The --llm NAME[:MODEL] a running sandbox records in its run.json (None: none, or an older version)."""
    value = record_.get("llm") if isinstance(record_, dict) else None
    return value if isinstance(value, str) and LLM_CHOICE.fullmatch(value) else None


def mcp_names(options):
    """The MCP servers OPTIONS (a start's saved options, as on a command line) name: --mcp NAME, --mcp=NAME, -M NAME."""
    names = []
    for index, token in enumerate(options if isinstance(options, list) else []):
        if token in ("--mcp", "-M") and index + 1 < len(options) and isinstance(options[index + 1], str):
            names.append(options[index + 1])
        elif isinstance(token, str) and token.startswith("--mcp="):
            names.append(token.partition("=")[2])
    return [name for name in dict.fromkeys(names) if re.fullmatch(r"[A-Za-z0-9_-]{1,32}", name)]


IMAGE_NAME = LazyRegex(r"[A-Za-z0-9][A-Za-z0-9._/:@-]{0,254}", re.ASCII)


def record_image(record_):
    """The image a running sandbox runs on, as its run.json records it (its name: localhost/claude-sandbox:latest, a
    team image, an --image of yours); None for a version that did not record it, or a damaged record."""
    value = record_.get("image") if isinstance(record_, dict) else None
    return value if isinstance(value, str) and IMAGE_NAME.fullmatch(value) else None


def record_mcp(record_):
    """The MCP servers a running sandbox records in its run.json (None for a version that did not record them)."""
    value = record_.get("mcp_servers") if isinstance(record_, dict) else None
    return [name for name in value if isinstance(name, str)] if isinstance(value, list) else None


def record_services(record_):
    """The services (--service) a running sandbox records in its run.json: [{name, image, reference, ports,
    container, unchecked, caps, files}], each checked (a damaged record leaves one out)."""
    value = record_.get("services") if isinstance(record_, dict) else None
    found = []
    for item in value if isinstance(value, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or \
                not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,23}", item["name"]):
            continue
        ports = [p for p in item.get("ports") or [] if type(p) is int and 0 < p < 65536] \
            if isinstance(item.get("ports"), list) else []
        # cap=: the capabilities of its container alone; files=: the folder of the run on this host it writes to
        caps = [cap for cap in item.get("caps") or [] if isinstance(cap, str) and re.fullmatch(r"[A-Z_]{2,32}", cap)] \
            if isinstance(item.get("caps"), list) else []
        files = item.get("files") if isinstance(item.get("files"), str) and item["files"].startswith("/") else None
        found.append({"name": item["name"], "image": text(item.get("image")), "reference": text(item.get("reference")),
                      "ports": ports, "container": text(item.get("container")), "unchecked": True, "caps": caps,
                      "files": text(files) if files else None})
    return found


def display_ends(directory):
    """How the browser of the run in DIRECTORY ended ({"ended": {"why", "count"} or None, "gone": why it is not
    started again or None}: its display's state, RUN.browser-vnc/display.json), or None when it says nothing. The app's
    view of a browser on another host reads it from this listing: a browser that ended there and was started again
    was never said (check 5, 2027-01-01)."""
    if not isinstance(directory, str) or not directory.startswith("/"):
        return None
    folder = Path(directory)
    try:
        state = module("browser").display_state(folder.with_name(folder.name + ".browser-vnc"))
    except Exception:  # noqa: BLE001 - (a damaged state, a browser.py that cannot be read: the rest is listed)
        return None
    return {"ended": state.get("ended"), "gone": state.get("gone")} if state else None


def orphan_browser(record_):
    """The browser of the orphaned run RECORD_ (its launcher gone, its pod on: net.running's orphans) as record_browser
    gives it, while its browser's container still runs (liveness.container_live: the pod listing its verdict read -
    no Podman call of its own), else None. Check s3 of 2027-01-01: an orphaned session's browser ran on, and once its
    tab was closed the app could not open it again - its listing had no browser."""
    browser = record_browser(record_)
    if browser is None or not browser.get("container"):
        return None
    try:
        live = module("net").liveness().container_live(record_, browser["container"])
    except Exception:  # noqa: BLE001 - (a listing never fails for it: no browser said then)
        return None
    return browser if live else None


def record_browser(record_):
    """The sandbox's browser (--browser) a running sandbox records in its run.json: {kind, control, profile, vnc,
    cdp, container, tor}, checked (Tor Browser's also "inspected": false); None without one (or a damaged record)."""
    value = record_.get("browser") if isinstance(record_, dict) else None
    if not isinstance(value, dict) or value.get("kind") not in ("chromium", "firefox", "torbrowser") or \
            value.get("control") not in ("human", "agent", "both"):
        return None
    vnc = value.get("vnc")
    vnc = vnc if isinstance(vnc, str) and vnc.startswith("/") and vnc.endswith("/vnc.sock") and len(vnc) < 4096 \
        and "\n" not in vnc else None
    cdp = value.get("cdp") if value.get("cdp") == "http://127.0.0.1:9222" else None
    bidi = value.get("bidi") if value.get("bidi") == "ws://127.0.0.1:9222/session" else None  # Firefox, Tor Browser
    profile = value.get("profile") if value.get("profile") in ("fresh", "session", "dir") else "fresh"
    opens = value.get("opens") if isinstance(value.get("opens"), dict) else {}
    url = opens.get("url") if isinstance(opens.get("url"), str) and re.fullmatch(
        r"http://127\.0\.0\.1:[0-9]{1,5}/", opens.get("url")) else None
    ports = [port for port in value.get("host_ports") or [] if isinstance(port, int) and not isinstance(port, bool)
             and 0 < port < 65536][:20] if isinstance(value.get("host_ports"), list) else []
    shown = display_ends(record_.get("directory"))
    return {"kind": value["kind"], "control": value["control"], "profile": profile, "vnc": vnc, "cdp": cdp,
            "bidi": bidi, **({"display": shown} if shown else {}),
            "container": text(value.get("container")), "tor": value.get("tor") is True,
            # where 127.0.0.1 is in it: the page of the sandbox's loopback it opens on, the host's ports released
            "opens": {"page": opens["page"], "url": url} if url and opens.get("page") in ("cairn", "openhands")
            else None, "host_ports": ports,
            # Tor Browser: its connections pass the connection proxy by (browser.record)
            **({"inspected": False} if value["kind"] == "torbrowser" else {}),
            **({"live": True} if value.get("live") is True else {}),  # (added while it runs: browser start)
            # the workspaces it has mounted read-only (browser.record): where a file may be opened from. No key: a browser
            # of an older sandbox-ai, which has none (`browser open` says to start it again)
            **({"workspaces": [path for path in value["workspaces"] if isinstance(path, str) and
                               path.startswith("/") and len(path) < 4096 and not any(c in path for c in "\n\r\0")][:20],
                "workspaces_why": (text(value.get("workspaces_why")) or "")[:300] or None,
                # ... and the host folder of each (browser.record's "workspace_mounts"); none in a record of the first
                # build, which `browser open` answers with a restart of the browser
                **({"workspace_mounts": [{"host": item["host"], "sandbox": item["sandbox"]}
                                         for item in value["workspace_mounts"][:20]
                                         if isinstance(item, dict) and isinstance(item.get("host"), str)
                                         and isinstance(item.get("sandbox"), str) and item["host"].startswith("/")
                                         and item["sandbox"].startswith("/") and len(item["host"]) < 4096
                                         and len(item["sandbox"]) < 4096
                                         and not any(c in item["host"] + item["sandbox"] for c in "\n\r\0")]}
                   if isinstance(value.get("workspace_mounts"), list) else {})}
               if isinstance(value.get("workspaces"), list) else {})}


def services_text(entry):
    """What the listing says of a start's services, or ""."""
    services = entry.get("services") or []
    if not services:
        return ""
    def state(service):  # (service_state: said when it is not simply ready)
        found = service.get("state")
        if found == "exited":
            return f" exited {service.get('exit') if service.get('exit') is not None else '?'}"
        return f" {found}" if found in ("starting", "restarting", "gone") else ""
    return "services: " + ", ".join(service["name"] + "".join(f":{port}" for port in service["ports"][:3])
                                    + state(service) for service in services) + " (unchecked images)"


def mcp_entries(include_stopped=False):
    """{name: entry} of the MCP server sandboxes that ran here (their state directories)."""
    found = {}
    root = state_root() / "mcp"
    try:
        directories = sorted(path for path in root.iterdir() if path.is_dir() and not path.is_symlink())
    except OSError:
        return found
    mcp = None  # (mcp.py, 5-11 ms, only when a server has left a state directory: most hosts have none)
    for directory in directories:
        name = directory.name
        data = read_json(directory / "mcp.json")
        if data is None:
            continue
        if mcp is None:
            mcp = module("mcp")
        try:
            state = mcp.status(name)
        except (OSError, ValueError, TypeError):
            continue
        if state != "running" and not include_stopped:
            continue
        found[name] = {"name": f"mcp-{name}", "id": f"mcp-{name}", "kind": "mcp", "agent": None,
                       "backend": text(data.get("backend")), "state": state, "home": None, "attachable": False,
                       "run": None, "pid": data.get("pid") if state == "running" else None,
                       "started": text(data.get("started")), "workspace": None, "directory": str(directory),
                       "serves": [], "started_for": started_for(data),
                       # Whether its mcp.json says whom it was started for (null there: on its own); not before 0.1.78,
                       # whose servers the app shows below the start of their host started at the same time.
                       "owner_recorded": "started_for" in data}
    return found


def leftover_of(instance, server, live):
    """Why the running MCP server INSTANCE (its entry SERVER) is a leftover - started for a start that has ended, and
    none uses it (mcp.unused_reason, with LIVE: the registry of the runs that live) - else None: it serves a start, was
    started on its own, or waits for a kept start. Never an error of the listing."""
    if server.get("state") != "running":
        return None
    try:
        return module("mcp").unused_reason(instance, live)
    except Exception as exc:  # noqa: BLE001 - a listing is never refused for it
        LOG.warning("starts", f"list: whether the MCP server {instance} is a leftover could not be told", exc)
        return None


def started_for(data):
    """The start an MCP server was started for, as its mcp.json records it ({"start": its start directory's id or
    None, "run": its run id or None}; mcp.py writes it when it starts the server), or None (started on its own, or
    by a version before 0.1.78). Read from disk: anything else is None."""
    value = data.get("started_for") if isinstance(data, dict) else None
    if not isinstance(value, dict):
        return None
    found = {key: value.get(key) if isinstance(value.get(key), str) and value.get(key) else None
             for key in ("start", "run")}
    return found if any(found.values()) else None




def attach_why(entry):
    """Why the start ENTRY has no terminal to attach to, in one word for programs (None: it has one, attachable):
    "mcp" (an MCP server sandbox), "damaged", "stopped" (nothing runs), "foreground" (it runs without tmux, in
    the foreground of its own terminal or script: a task, no terminal, --no-tmux), "paused" (resume it first),
    "no-terminal" (it runs without the terminal its start should have made: "terminal_log" has its log's end),
    "ended" (its tmux session has ended - no agent any more - while its sandbox still runs: "terminal_log" too).
    The desktop app and the web interface explain each in their own words."""
    if entry.get("attachable"):
        return None
    if entry.get("kind") == "mcp":
        return "mcp"
    if entry.get("terminal") == "missing":
        return "no-terminal"  # it runs, without the terminal its start should have made (its log says why)
    if entry.get("terminal") == "ended":
        return "ended"  # its tmux session has ended (the agent and its shell window), its sandbox not (yet)
    if entry.get("state") == "damaged":
        return "damaged"
    if entry.get("state") == "orphaned":
        return "orphaned"
    if entry.get("state") not in ("running", "paused"):
        return "stopped"
    if entry.get("kind") == "run":
        return "foreground"
    return "paused" if entry.get("state") == "paused" else "foreground"


POD_NAME = LazyRegex(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
AGENTS = ("claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode")  # the launcher's AUTH_TARGETS (a test keeps both the same)
TEAM_NAME = LazyRegex(r"[a-z0-9][a-z0-9_-]{0,19}")  # team.py's TEAM_NAME
VPN_TYPES = ("wireguard", "openvpn", "tailscale", "tor")  # vpn.py's TYPES


def team_lead(team, leads):
    """The name of the start that leads team TEAM (sandbox-ai team: NAME-AGENT of its record's lead), or None (no
    record, a damaged one). LEADS caches the answers of one listing."""
    if team not in leads:
        try:
            data = module("team").load(team)
            leads[team] = f"{team}-{data['lead']}"
        except (OSError, ValueError, KeyError, TypeError):
            leads[team] = None
    return leads[team]


def grouping(entry, records, leads=None):
    """The grouping fields of ENTRY (pod, companions, helper_of, teams, lead) from its run's record in RECORDS. A
    run.json is read from disk and may be damaged: each field is checked and a bad value is left out (None, [])
    instead of failing the listing. helper_of names another run that runs now; companions are known agents; lead
    the start that leads the team ENTRY is a member of (its name NAME-AGENT; None for the lead itself). LEADS: the
    teams' leads read so far (team_lead)."""
    run = entry.get("run")
    record_ = records.get(run) if isinstance(run, str) else None
    record_ = record_ if isinstance(record_, dict) else {}
    pod = record_.get("pod")
    companions = record_.get("companions")
    companions = list(dict.fromkeys(c for c in companions if isinstance(c, str) and c in AGENTS)) \
        if isinstance(companions, list) else []
    # The agents beside the lead with a terminal of their own (sandbox-ai attach NAME --agent AGENT): those of its
    # start (run.json companion_tabs, of its companions), then those added while it runs (companions_live).
    tabs = []
    for key in ("companion_tabs", "companions_live"):
        value = record_.get(key)
        tabs += [c for c in value if isinstance(c, str) and c in AGENTS and (key != "companion_tabs" or c in companions)] \
            if isinstance(value, list) else []
    helper_of = record_.get("helper_of")
    if not (isinstance(helper_of, str) and helper_of != run and isinstance(records.get(helper_of), dict)):
        helper_of = None
    names = []
    for key in ("mcp", "mcp_running"):
        value = entry.get(key)
        names += value if isinstance(value, list) else []
    teams = sorted({n[len("team-"):] for n in names
                    if isinstance(n, str) and n.startswith("team-") and TEAM_NAME.fullmatch(n[len("team-"):])})
    leads = {} if leads is None else leads
    lead = next((found for found in (team_lead(team, leads) for team in teams if entry.get("kind") != "mcp"
                                     and str(entry.get("name")).startswith(f"{team}-"))
                 if found and found != entry.get("name")), None)
    return {"pod": pod if isinstance(pod, str) and POD_NAME.fullmatch(pod) else None, "companions": companions,
            "agent_tabs": list(dict.fromkeys(tabs)), "helper_of": helper_of, "teams": teams, "lead": lead}


def break_helper_cycles(found):
    """Drop helper_of of the entries on a circle (A helps B helps A): no front end has to follow a cycle. An entry
    that only leads into one keeps its own."""
    by_run = {entry.get("run"): entry for entry in found if isinstance(entry.get("run"), str)}
    for entry in found:
        seen, current = set(), entry.get("helper_of")
        while current is not None and current not in seen:
            if current == entry.get("run"):
                entry["cyclic"] = True
                break
            seen.add(current)
            current = (by_run.get(current) or {}).get("helper_of")
    for entry in found:
        if entry.pop("cyclic", False):
            entry["helper_of"] = None


def entries(include_all=False, prune=True):
    """Every start this registry knows, as a list of entries (dicts, see list --json): the running sandboxes,
    the start directories and the MCP servers; with INCLUDE_ALL also the MCP servers that do not run."""
    starts = start_entries(prune)
    servers = mcp_entries(include_all)
    by_pid = {entry["pid"]: entry for entry in servers.values() if entry["pid"]}
    legacy = {f"session-{key}": entry for key, entry in starts.items()}  # sessions of versions before 0.1.30
    plain = []
    orphans = {}
    records = module("net").running(orphans)
    for run, record_ in orphans.items():  # their launcher was killed; their pod runs on (liveness.py)
        if not isinstance(run, str) or not isinstance(record_, dict) or record_.get("kind") == "mcp" or \
                run.startswith("mcp-"):
            continue
        session = starts.get(text(record_.get("start")) or "") or legacy.get(run)
        if session is not None:
            session["run"], session["run_dir"] = run, record_.get("directory")
            continue
        name = record_.get("name") if valid_name(record_.get("name")) else run
        plain.append({"name": name, "id": run, "kind": "run", "agent": text(record_.get("agent")),
                      "backend": text(record_.get("backend")), "state": "orphaned",
                      "home": "own" if record_.get("own_home") else "discarded", "keep": False,
                      "mode": mode_of(record_), "mode_started": mode_started_of(record_),
                      "mode_pending": mode_pending_of(record_), "pentest": pentest_of(record_),
                      "ask": ask_of(record_), "attachable": False, "run": run, "pid": None,
                      "started": text(record_.get("started")), "workspace": text(record_.get("workspace")),
                      "mcp": record_mcp(record_) or [], "llm": record_llm(record_), "directory": None,
                      "run_dir": record_.get("directory"),
                      **({"version": text(record_.get("version"))} if text(record_.get("version")) else {})})
    for run, record_ in records.items():
        if not isinstance(run, str) or not isinstance(record_, dict):
            continue  # a damaged run.json ("run": 5): not one of ours to list
        session = starts.get(text(record_.get("start")) or "") or legacy.get(run)
        if session is not None:
            session["run"], session["run_dir"], session["mode"] = run, record_.get("directory"), mode_of(record_)
            # `sandbox-ai mode` changed it while it runs: the mode of its start, what still needs a restart
            session["mode_started"], session["mode_pending"] = mode_started_of(record_), mode_pending_of(record_)
            session["pentest"] = pentest_of(record_)
            session["ask"] = ask_of(record_)
            running_mcp = record_mcp(record_)
            if running_mcp is not None:  # what it reaches now; its options say what it starts with next time
                session["mcp_running"] = running_mcp
            if record_llm(record_):  # the server it works with now (its options may name another for its next start)
                session["llm"] = record_llm(record_)
            if text(record_.get("version")):  # the sandbox-ai that started it: its proxy and runtime until a restart
                session["version"] = text(record_.get("version"))
            if record_image(record_):  # the image its sandbox runs on (a restart takes the one of that name then)
                session["image"] = record_image(record_)
            continue
        server = by_pid.get(record_.get("pid"))
        if server is not None or record_.get("kind") == "mcp" or str(run).startswith("mcp-"):
            if server is not None:
                server["run"], server["workspace"] = run, text(record_.get("workspace"))
            continue
        name = record_.get("name") if valid_name(record_.get("name")) else run
        paused = (Path(str(record_.get("directory"))) / "paused").exists()
        plain.append({"name": name, "id": run, "kind": "run", "agent": text(record_.get("agent")),
                      "backend": text(record_.get("backend")), "state": "paused" if paused else "running",
                      **(paused_by(record_.get("directory")) if paused else {}),
                      "home": "own" if record_.get("own_home") else "discarded", "keep": False,
                      "mode": mode_of(record_), "mode_started": mode_started_of(record_),
                      "mode_pending": mode_pending_of(record_), "pentest": pentest_of(record_), "ask": ask_of(record_),
                      "attachable": False, "run": run, "pid": record_.get("pid"),
                      "started": text(record_.get("started")), "workspace": text(record_.get("workspace")),
                      "mcp": record_mcp(record_) or [], "llm": record_llm(record_), "directory": None,
                      "run_dir": record_.get("directory"),
                      **({"image": record_image(record_)} if record_image(record_) else {}),
                      **({"version": text(record_.get("version"))} if text(record_.get("version")) else {})})
    found = list(starts.values()) + plain + list(servers.values())
    for entry in found:
        entry["attach_why"] = attach_why(entry)
        if entry.get("state") == "orphaned":
            entry["orphaned_why"] = orphaned_why(entry)
    # What belongs together (the app and the web group by it): a running start's pod (Podman), the agents --with in
    # its sandbox, whose helper it is, the teams it belongs to (its team-NAME board servers) and their lead.
    leads = {}
    for entry in found:
        entry.update(grouping(entry, records, leads))
        # The kill switch of a running start (sandbox-ai net cut): its mode, and whether it has one (0.1.94 on).
        record_ = records.get(entry.get("run")) if isinstance(entry.get("run"), str) else None
        record_ = record_ if isinstance(record_, dict) else {}
        cut = record_.get("cut") if isinstance(record_.get("cut"), str) else ""
        entry["cut"] = cut if cut and all(part in ("remote", "local", "api", "all") for part in cut.split("+")) else None
        entry["killswitch"] = bool(record_.get("net_cut"))
        entry["services"] = record_services(record_)  # --service: the containers of your images beside the agent
        entry["browser"] = record_browser(record_)  # --browser: the app's Browser button opens its VNC socket
        if entry["browser"] is None and entry.get("state") == "orphaned":  # (its launcher gone, its browser on?)
            entry["browser"] = orphan_browser(orphans.get(entry.get("run")) if isinstance(entry.get("run"), str)
                                              else None)
        # What a human may add while it runs (`sandbox-ai browser start`): the app offers "Start its browser now".
        entry["components_live"] = [c for c in record_.get("components_live") or [] if c in ("browser",)] \
            if isinstance(record_.get("components_live"), list) else []
        # Behind a VPN or Tor (run.json vpn_profile, vpn_type): the app opens no link of its terminal on this host
        # unasked (it would reach it with this host's own address, past the VPN or Tor).
        profile = record_.get("vpn_profile")
        entry["vpn_profile"] = profile if isinstance(profile, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}",
                                                                                  profile) else None
        entry["vpn_type"] = record_.get("vpn_type") if record_.get("vpn_type") in VPN_TYPES and entry["vpn_profile"] \
            else None
    break_helper_cycles(found)
    # Each service's state as Podman has its container now (service_state.py: starting, ready, restarting, exited
    # with its exit status and last lines): one podman call for all, only when a running start has services.
    with contextlib.suppress(Exception):  # (a listing never fails for it: the services as recorded then)
        pairs = [(entry["services"], records.get(entry.get("run"))) for entry in found if entry.get("services")
                 and isinstance(records.get(entry.get("run")), dict)]
        if pairs:
            module("service_state").annotate(pairs)
    # Whom each MCP server serves: the starts that reach it, or will at their next start (sandbox-ai mcp attach); the
    # start it was started for (its mcp.json says so) first, if it is one of them. That one is named in "started_for"
    # (None: not recorded, or no longer listed).
    live = {**records, **{run: record_ for run, record_ in orphans.items() if run not in records}}
    for name, server in servers.items():
        users = [entry for entry in found if entry.get("kind") != "mcp"
                 and name in (entry.get("mcp") or []) + (entry.get("mcp_running") or [])]
        link = server.get("started_for") or {}
        starter = next((entry for entry in found if entry.get("kind") != "mcp" and (
            (link.get("start") and link["start"] == entry.get("id"))
            or (link.get("run") and link["run"] in (entry.get("run"), entry.get("id"))))), None)
        server["started_for"] = starter["name"] if starter is not None else None
        if starter is not None and starter in users:
            users = [starter] + [entry for entry in users if entry is not starter]
        server["serves"] = [entry["name"] for entry in users]
        server["leftover"] = leftover_of(name, server, live)
    found = sorted(found, key=lambda e: (STATE_ORDER.get(e["state"], 9), e.get("started") or "", e["name"]))
    # Where the grouped listing (list without --flat; the app and the web group alike) shows each row: below this
    # start's name, or at the top (None).
    below = parents(found)
    for index, entry in enumerate(found):
        entry["listed_under"] = found[below[index]]["name"] if index in below else None
    return found


# list --folders: what each folder is, as the desktop app's Files page names them (backend.file_roots): a running
# start's workspace and HOME, a session's (one that does not run, its HOME kept) workspace and HOME.
FOLDER_KINDS = ("run", "run-home", "session", "session-home")


def session_workspaces(data, shared=None):
    """The host folders a kept start whose session.json is DATA mounts as workspaces at its next start: its workspace,
    then those of its options (workspaces.next_start_targets: the launcher's own reading of them; SHARED: what it
    keeps between the sessions of one listing). Its workspace alone when the options cannot be read (an older or
    damaged record, a folder gone)."""
    found = [data.get("workspace")]
    options = data.get("options")
    if isinstance(options, list) and isinstance(data.get("cwd"), str) and isinstance(data.get("agent"), str):
        try:
            found += [host for host, _inside in module("workspaces").next_start_targets(data, options, shared)]
        except Exception:  # noqa: BLE001 - what can be read: its workspace
            pass
    return [path for path in found if isinstance(path, str) and path]


AGENT_HOME = "/root"  # the agent's HOME in its sandbox (agent_sandbox.py: Podman and Bubblewrap alike)


def folders(records=None, starts=None):
    """The host folders of the starts on this host: of each running start (not an MCP server's sandbox) its
    workspaces - the start's and those added since (workspaces.listing) - and its HOME; of each start that does not
    run but keeps its options and HOME (a session) its workspaces and HOME. [{"kind": FOLDER_KINDS, "name": the name
    list shows, "id": the start's id (a running start without one: its run), "path": the folder, links resolved,
    "sandbox": where the agent of a running start has it (/work, /workspaces/NAME, its HOME /root) - not for a start that
    does not run}],
    each folder once and only one that is there (a folder of a stopped start may be gone); a folder several starts
    share (one project of two sessions, a lead and its helper) stays under the first one's name, with the ids of the
    others in "also" - without it the others had no workspace in the app's "Open in the file manager". What the desktop app's
    Files page offers - read over SSH (sandbox-ai hosts run) for a host of sandbox-ai hosts: one call per host.
    Read only: nothing is pruned, nothing asked of Podman."""
    records = module("net").running() if records is None else records
    starts = start_entries(prune=False) if starts is None else starts
    legacy = {f"session-{key}": entry for key, entry in starts.items()}  # sessions of versions before 0.1.30
    found, seen, covered = [], {}, set()
    shared = {}  # the launcher's parsers, for this listing (session_workspaces)

    def add(kind, name, ident, path, inside=None):
        if not isinstance(path, str) or not path or "\0" in path:
            return
        try:
            real = os.path.realpath(os.path.expanduser(path))
            there = os.path.isdir(real)
        except (OSError, ValueError):
            return
        if not there:
            return
        if real in seen:
            first = seen[real]
            if ident != first["id"] and ident not in first.setdefault("also", []):
                first["also"].append(ident)  # (another start of the same folder: the app finds it there too)
            return
        seen[real] = {"kind": kind, "name": name, "id": ident, "path": real,
                      **({"sandbox": inside} if isinstance(inside, str) and inside.startswith("/") else {})}
        found.append(seen[real])
    for run, record_ in records.items():
        if not isinstance(run, str) or not isinstance(record_, dict) or record_.get("kind") == "mcp" or \
                run.startswith("mcp-"):
            continue
        start = starts.get(text(record_.get("start")) or "") or legacy.get(run)
        if start is not None:
            covered.add(start["id"])
            name, ident = start["name"], start["id"]
        else:
            name, ident = (record_.get("name") if valid_name(record_.get("name")) else run), run
        try:
            listed_ = module("workspaces").listing(record_)
        except Exception:  # noqa: BLE001 - an older or damaged record: the start's workspace
            listed_ = [{"host": record_.get("workspace"), "kind": "dir"}]
        for workspace in listed_:
            if isinstance(workspace, dict) and workspace.get("kind", "dir") == "dir":
                add("run", name, ident, workspace.get("host"), workspace.get("sandbox") or "/work")
        add("session-home" if start is not None else "run-home", name, ident, record_.get("agent_home"), AGENT_HOME)
        if start is not None and start.get("directory"):
            add("session-home", name, ident, str(Path(start["directory"]) / "home"))
    for key, entry in starts.items():
        if key in covered or entry.get("state") == "damaged" or not entry.get("directory"):
            continue
        data = read_json(Path(entry["directory"]) / "session.json")
        if not isinstance(data, dict):
            continue
        for workspace in session_workspaces(data, shared):
            add("session", entry["name"], key, workspace)
        add("session-home", entry["name"], key, str(Path(entry["directory"]) / "home"))
    return found


def show_folders(found, out=print, as_json=False):
    if as_json:
        out(json.dumps(found, indent=2))
        return
    if not found:
        out("No folders: nothing runs or is kept here.")
        return
    printable, t = launcher_printable, module("textout")
    t.table(["NAME", "KIND", "FOLDER"], [[printable(entry["name"]), entry["kind"], printable(t.home_short(entry["path"]))]
                                         for entry in found], out, indent=0, truncate="middle")  # (--json: whole)


def orphaned_why(entry):
    """Why the orphaned start ENTRY runs without its supervisor and what to do, in one text: the record of its
    supervisor's end (liveness.supervisor_end: its launcher's, its sandbox's or its terminal's word - when, why,
    whether its network was cut) from its run directory, else from its start's directory; else the general reason."""
    live = module("liveness")
    run = entry.get("run") if isinstance(entry.get("run"), str) else None
    end = live.supervisor_end(entry.get("run_dir"), run=run) if entry.get("run_dir") else None
    here = live.supervisor_end(entry["directory"], run=run) if entry.get("directory") and run else None
    if here and not (end and end.get("by") == "launcher"):  # (the terminal's exit status over the sandbox's word)
        end = here
    return live.orphan_text(entry.get("name") or "NAME", end, entry.get("orphaned_cause"))


def parents(found):
    """{index: index} of the rows of FOUND (entries, in their order) that the grouped listing shows below another
    one: an MCP server below the first start it serves ("serves": the start it was started for comes first), a start
    below its lead ("helper_of": the lead's run; "lead": a team's lead, by name). One level deep, as in the app and the web: a row goes below the
    top of its chain (a lead's helper's MCP server below the lead); rows that name each other round in a circle stay
    at the top. Rows without such a link (an MCP server no listed start uses, older records) stay at the top."""
    refs = {}
    for index, entry in enumerate(found):
        if entry.get("kind") != "mcp":
            for ref in (entry.get("name"), entry.get("id"), entry.get("run")):
                if isinstance(ref, str) and ref:
                    refs.setdefault(ref, index)
    direct = {}
    for index, entry in enumerate(found):
        named = entry.get("serves") if entry.get("kind") == "mcp" else [entry.get("helper_of"), entry.get("lead")]
        for ref in named if isinstance(named, list) else []:
            parent = refs.get(ref) if isinstance(ref, str) else None
            if parent is not None and parent != index:
                direct[index] = parent
                break
    top = {}
    for index in direct:
        seen, at = {index}, index
        while at in direct:
            at = direct[at]
            if at in seen:
                at = index  # a circle: it stands on its own
                break
            seen.add(at)
        if at != index:
            top[index] = at
    return top


STARTING_SECONDS = 60  # how long a command for a running start waits for its run to register (registered_run)


def registered_run(entry, wait=None, sleep=time.sleep, waiting=None):
    """(record, entry): the run of the running start ENTRY (net.running(): its run.json, with "directory") and the
    entry as found last. A kept start is "running" from the moment its launcher begins (sessions.begin: session.json
    with its PID and run), but its run is registered only once the launcher has prepared - its MCP servers started (an
    image pulled or built first), its kits, its checkpoint (launcher.register_run): a command for it waits for that,
    up to WAIT seconds (STARTING_SECONDS), for as long as the start runs (GitHub CI 2026-12-20, 2026-12-26: `mcp
    change` in that window said "its run is not found (has it ended?)"). WAITING: called once when it waits. record
    None: not registered - the entry's state says whether it is still starting ("running") or has ended meanwhile."""
    deadline = time.monotonic() + (STARTING_SECONDS if wait is None else wait)
    while True:
        run = entry.get("run")
        record = module("net").running().get(run) if isinstance(run, str) else None
        if record is not None or entry.get("state") != "running" or time.monotonic() >= deadline:
            return record, entry
        if waiting is not None:
            waiting, _ = None, waiting()
        sleep(0.5)
        try:
            entry = find(entry["name"])
        except ValueError:  # (gone from the registry meanwhile: ended without a kept start)
            return None, {**entry, "state": "ended"}
        if entry.get("state") != "running":
            return None, entry


def still_starting(shown):
    """The words of a refusal for the start SHOWN whose run registered_run waited for in vain (code "starting")."""
    return (f"{shown} is still starting: its sandbox is not up yet (waited {STARTING_SECONDS} s) - try again once it "
            "runs (sandbox-ai list)")


def waiting_note(shown):
    """registered_run's WAITING for a command on a terminal: one line on standard error that it waits, and why."""
    return lambda: print(f"sandbox-ai: {shown} is still starting: waiting for its sandbox (up to {STARTING_SECONDS} "
                         "s)…", file=sys.stderr)


def find(name, found=None):
    """The entry NAME stands for: a start's name, else its id or the id of its run."""
    found = entries(True) if found is None else found
    # (sessions.printable is the launcher's printable, without loading the launcher - 40 ms - for a lookup)
    printable = module("sessions").printable
    shown = printable(str(name))
    for key in ("name", "id", "run"):
        matches = [entry for entry in found if entry.get(key) == name]
        if len(matches) > 1:
            raise ValueError(f"several starts are named {shown}; name one by its run id: "
                             + ", ".join(printable(str(e.get("run") or e["id"])) for e in matches))
        if matches:
            return matches[0]
    raise ValueError(f"nothing named {shown} runs or is kept (see: sandbox-ai list)")


AWAKE_SECONDS = 90  # how long a stopped start that was started again for a command may take to run


def find_awake(name, about="this command", found=None, stopped=False, wait=None, sleep=time.sleep, **asking):
    """find(NAME) for a command that needs the sandbox's answer (ABOUT: the command, in words): an agent's start that
    is paused is offered to be resumed right there - asked once on a terminal, or with the command's --fix
    (fixes.resume_offered) - and found again as it is then. STOPPED: a stopped kept start is offered so too, for a
    command whose only way on is that it runs (kits attach), and waited for (WAIT seconds). Declined or nobody to
    ask: the entry as it is - the caller's refusal says the line (dead-end audit r4, Q6, Q7: every command for a
    running sandbox finds it so; tests/test_cli_direct_fix_r4.py scans for the sites). ASKING: resume_offered's
    own (tests)."""
    entry = find(name, found)
    state = entry.get("state")
    if entry.get("kind") == "mcp" or not isinstance(entry.get("name"), str) or not (
            state == "paused" or stopped and state == "stopped" and entry.get("directory")):
        return entry
    if not module("fixes").resume_offered(entry["name"], state, f"go on with {about}",
                                          directory=entry.get("directory"), **asking):
        return entry
    deadline = time.monotonic() + (AWAKE_SECONDS if wait is None else wait)
    while True:
        entry = find(entry["name"])
        if entry.get("state") == "running" or state == "paused" or time.monotonic() >= deadline:
            return entry
        sleep(0.5)


def rename_trail(name, found=None):
    """(the name a start that was called NAME has now, whether it is kept or runs under it) when NAME's history ends
    in a rename, else None. The chain is followed for that start only (its id): another start that took one of its
    names is never it (class review R2C-6)."""
    events = history(name) if valid_name(name) else []
    if not events or events[-1].get("event") != "rename" or not isinstance(events[-1].get("to"), str):
        return None
    ident, seen = events[-1].get("id"), {name}
    found = entries(True) if found is None else found
    while True:
        name = events[-1]["to"] if events else name
        if any(entry.get("name") == name and entry.get("id") == ident for entry in found):
            return name, True
        if name in seen or not valid_name(name):
            return name, False
        seen.add(name)
        events = [event for event in history(name) if event.get("event") == "rename" and event.get("id") == ident
                  and isinstance(event.get("to"), str)]
        if not events:
            return name, False


def renamed_since(name, found=None):
    """The name a start that was called NAME has now (renamed once or more, its history says), else None."""
    trail = rename_trail(name, found)
    return trail[0] if trail and trail[1] else None


def rename(old, new=None, out=print):
    """Give the start OLD the name NEW (None: a fresh codename, codenames.py): its start directory and its running
    run's record say so, and its history moves along. The run id stays (sockets, logs, approvals)."""
    if new is not None:
        check_name(new, "rename NEW")
    found = entries(True)
    entry = find(old, found)
    if new is None:
        new = module("codenames").free_codename(names_taken(found))
    printable = launcher_printable
    if entry["kind"] == "mcp":
        raise ValueError("MCP servers keep the name of their definition")
    if entry["state"] == "damaged":
        # (as resume, attach and delete say it: `sandbox-ai delete` refuses a damaged one too)
        folder = entry.get("directory") or str(module("sessions").session_dir(entry["id"]))
        if damaged_end_asked(printable(entry["id"]), folder, "rename"):  # (only its removal is left - round R03)
            return module("sessions").delete_damaged(entry["id"], True)
        raise ValueError(f"{printable(entry['id'])} is damaged (see {printable(str(folder))}/session.json); repair "
                         f"that file, or remove it: sandbox-ai delete {printable(entry['id'])} --damaged --yes")
    if new == entry["name"]:
        out(f"{printable(new)}: already its name")
        return 0
    check_free(new, found, own=entry)
    if entry["directory"] and entry["kind"] != "mcp":
        module("sessions").rename(entry["id"], new)
    if entry.get("run_dir"):
        try:
            rewrite_json(Path(entry["run_dir"]) / "run.json", {"name": new})
        except (OSError, ValueError):
            pass  # ended meanwhile: nothing runs under the old name any more
    move_history(entry["name"], new, entry["id"])
    out(f"{printable(entry['name'])} is now {printable(new)}")
    return 0


def act(command, name, out=print, wait=None, yes=False, review=False, as_json=False, workspaces=(), mounts=(),
        restart=False, mcp=(), options=(), dropped=(), restore=False, paths=(), again=None, last_config=False,
        take_kept=None, artex_data=None, damaged=False):
    """attach, pause, resume, stop or delete the start NAME, whatever kind it is. DAMAGED (delete --damaged): a
    start whose session.json cannot be read is removed with its directory (sessions.delete_damaged). REVIEW (resume): show what
    changed in its kept HOME instead, AS_JSON for programs; RESTORE: put back what the HOME's manifest kept of the
    changed files (PATHS: only these; YES: without asking). WORKSPACES, MOUNTS, MCP servers (resume): added at its
    start, OPTIONS (launcher options) and DROPPED (--drop-option) change its saved options; RESTART: a running one is
    stopped first. LAST_CONFIG (resume --last-config): it starts with the project file as its last start read it.
    TAKE_KEPT (resume --take-kept / --no-take-kept): True takes in what you kept 'always' in the project file that
    this start does not read, False starts without it, None asks (on a terminal) or says it."""
    changing = bool(workspaces or mounts or mcp or restart or options or dropped)
    printable = launcher_printable
    try:
        entry = find(name)
    except ValueError as exc:
        LOG.info("starts", f"{command} {name}: no start of that name", exc)
        pod = stray_pod(name) if command == "stop" else None
        if pod is not None:
            return stop_stray_pod(pod, module("net").STOP_WAIT if wait is None else wait, out)
        trail = rename_trail(name)
        if trail is not None and trail[1]:
            if not as_json and renamed_asked(printable(name), printable(trail[0]), command):
                return act(command, trail[0], out=out, wait=wait, yes=yes, review=review, as_json=as_json,
                           workspaces=workspaces, mounts=mounts, restart=restart, mcp=mcp, options=options,
                           dropped=dropped, restore=restore, paths=paths, again=again, last_config=last_config,
                           take_kept=take_kept, artex_data=artex_data, damaged=damaged)
            raise ValueError(f"{printable(name)} was renamed to {printable(trail[0])}: sandbox-ai {command} "
                             f"{printable(trail[0])}") from None
        if trail is not None:
            raise ValueError(f"{printable(name)} was renamed to {printable(trail[0])}, which is no longer kept (see: "
                             f"sandbox-ai list --history {printable(trail[0])})") from None
        if command == "resume" and valid_name(name) and history(name):
            raise ValueError(f"{printable(name)} has ended and its HOME was discarded; see: sandbox-ai list "
                             f"--history {printable(name)}") from None
        raise
    shown = printable(entry["name"])
    LOG.info("starts", f"{command} asked for {entry['name']} ({entry['kind']}, {entry['state']})"
                       + ("; with changes: " + LOG.command_line([*workspaces, *mounts, *mcp, *options, *dropped])
                          if changing else "") + (" (restart)" if restart else ""))
    if entry["kind"] == "mcp":
        if command == "stop":
            return module("mcp").stop(entry["id"][len("mcp-"):])
        if command == "resume" and entry["state"] != "running":
            # (one that does not run is started right here, asked once - dead-end round R22: it was "it starts with
            # the agents that use it" and nothing to do)
            started = module("fixes").step_offered(f"{shown} is an MCP server sandbox that does not run: start it",
                                                   ["sandbox-ai", "mcp", "start", entry["id"][len("mcp-"):]])
            if started is not None:
                return started
        raise ValueError(f"{shown} is an MCP server sandbox: it starts with the agents that use it (--mcp) and "
                         f"ends with: sandbox-ai stop {shown}")
    if entry["state"] == "damaged":
        if command == "delete" and damaged:
            return module("sessions").delete_damaged(entry["id"], yes)
        if not as_json and damaged_end_asked(shown, entry["directory"], command):
            return module("sessions").delete_damaged(entry["id"], True)
        raise ValueError(f"{shown} is damaged (see {entry['directory']}/session.json); remove that directory with: "
                         f"sandbox-ai delete {shown} --damaged --yes")
    if damaged:
        raise ValueError(f"{shown} is not damaged: --damaged is for a start whose session.json cannot be read "
                         f"(sandbox-ai delete {shown} --yes removes this one)")
    if entry.get("directory"):  # a session: its start directory
        sessions = module("sessions")
        key = entry["id"]
        if command == "delete":  # (ARTEX_DATA: keep or delete its ARTEX data; else asked on a terminal, else kept)
            return sessions.delete(key, yes, artex_data) if artex_data else sessions.delete(key, yes)
        if review:
            return sessions.review(key, as_json, out)
        if restore:
            return sessions.restore_home(key, list(paths), yes, as_json, out)
        if command == "stop":
            return sessions.stop(key) if wait is None else sessions.stop(key, wait)
        if command == "resume" and (changing or last_config) and not restart and not as_json and \
                entry["state"] in ("running", "paused") and module("fixes").choice_asked(
                    f"{shown} is {entry['state']}: what you give is taken at a start - restart it with it now (the "
                    "agent continues its conversation; what runs in it now ends)"):
            # (asked on a terminal, No first, instead of "add --restart" - dead-end round R03)
            return act(command, name, out=out, wait=wait, yes=yes, as_json=as_json, workspaces=workspaces,
                       mounts=mounts, restart=True, mcp=mcp, options=options, dropped=dropped, again=again,
                       last_config=last_config, take_kept=take_kept)
        if command == "resume" and changing:
            if restart and entry["state"] in ("running", "paused", "orphaned"):
                # Its new start checked before it is stopped (options, MCP servers and their images, room on the
                # disks): a start that would fail leaves it running as it was.
                once = {"last_config": True} if last_config else {}  # (resume --last-config: this start only)
                # (one a canary paused: asked first, with the canary named - never --fix's yes; fixes.canary_gate)
                canary = sessions.canary_gate(key, "stop it and start it again")
                # what you kept 'always' that its start does not read: asked now, while it still runs
                take_kept = sessions.kept_answer(key, sessions.load(key), take_kept, last_config, out=out)
                sessions.check_restart(key, list(workspaces), list(mounts), list(mcp), list(options), list(dropped),
                                       **once, **({"take_kept": take_kept} if take_kept is not None else {}))
                why = "to start it again" + (f" with the MCP server{'s' if len(mcp) > 1 else ''} {', '.join(mcp)}"
                                             if mcp else "")
                out(f"{shown}: stopping it {why}")
                # (what it released for the run: kept with the session, offered again at the start below)
                keep_module().remember_running(entry["name"])
                sessions.stop(key, by=f"sandbox-ai resume {entry['name']} --restart ({why})", canary=canary)
                try:
                    return sessions.resume(key, list(workspaces), list(mounts), list(mcp), list(options),
                                           list(dropped), again, checked=True, **once, **({"canary": True} if canary else {}),
                                           **({"take_kept": take_kept} if take_kept is not None else {}))
                except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
                    LOG.warning("starts", f"resume {entry['name']} --restart: stopped, and its new start failed", exc)
                    raise sessions.restart_failed(key, why, exc) from None
            return sessions.resume(key, list(workspaces), list(mounts), list(mcp), list(options), list(dropped),
                                   again, **({"last_config": True} if last_config else {}),
                                   **({"take_kept": take_kept} if take_kept is not None else {}))
        if command == "resume":
            return sessions.resume(key, again=again, **({"last_config": True} if last_config else {}),
                                   **({"take_kept": take_kept} if take_kept is not None else {}))
        return {"attach": sessions.attach, "pause": sessions.pause}[command](key)
    if entry["state"] == "orphaned":
        if command == "stop" or orphan_end_asked(shown, command):
            return stop_orphaned_run(entry, module("net").STOP_WAIT if wait is None else wait, out)
        raise ValueError(f"{shown} runs without its launcher (that ended unexpectedly; its Podman pod runs on): end it "
                         f"with: sandbox-ai stop {shown}")
    if changing:
        raise ValueError(f"{shown} keeps nothing to start again with (a run without a kept start): end it and start "
                         "anew with " + ("--mcp " + " --mcp ".join(mcp) if mcp and not (workspaces or mounts)
                                         else "the workspace"))
    record_ = module("net").running().get(entry["run"])
    if record_ is None:
        raise ValueError(f"{shown} has ended meanwhile")
    if review or restore:
        raise ValueError(f"{shown} keeps no HOME: there is nothing to {'review' if review else 'restore'}")
    if command == "attach":
        raise ValueError(f"{shown} runs without tmux (a task, no terminal, or --no-tmux): there is no terminal "
                         f"to attach to; it ends with its task, or with: sandbox-ai stop {shown}")
    if command == "delete":
        raise ValueError(f"{shown} keeps nothing to delete; its HOME goes when it ends (sandbox-ai stop {shown})")
    if command == "stop":
        if (Path(record_["directory"]) / "paused").exists():
            pause_run(entry, record_, False, ending=True)  # frozen processes could not end
        result = module("net").stop(record_, module("net").STOP_WAIT if wait is None else wait, out)
        record(entry["name"], "stop", entry["id"], entry["run"])
        return result
    return pause_run(entry, record_, command == "pause")


RENAMED_UNASKED = ("resume", "attach", "shell")  # (a yes by default, and --fix's: they change nothing that runs)


def renamed_asked(shown, new, command, read=None, terminal=None):
    """A COMMAND for the start SHOWN, which was renamed to NEW (kept under it): on a terminal asked once - "COMMAND NEW
    now? [Y/n]", No first for one that ends or changes what runs (stop, pause, delete ...) - and done on NEW right
    there, instead of only the line to copy; with --fix (resume, attach, shell: fixes.assumed) without asking. True:
    do it on NEW."""
    fixes = module("fixes")
    if command in RENAMED_UNASKED and fixes.assumed():
        fixes.say(f"{shown} was renamed to {new}: {command} {new} (--fix)")
        return True
    if not (fixes.on_terminal() if terminal is None else terminal):
        return False
    if command in RENAMED_UNASKED:
        return fixes.answer(f"{shown} was renamed to {new}: {command} {new} now? [Y/n]", read) in fixes.YES[:5]
    return fixes.answer(f"{shown} was renamed to {new}: {command} {new} now? [y/N]", read) in fixes.YES[1:5]


def damaged_end_asked(shown, directory, command, read=None, terminal=None):
    """A COMMAND for the start SHOWN whose session.json cannot be read (in DIRECTORY): nothing can start or reach it,
    only its removal is left - on a terminal asked once (No first: its HOME goes with it), instead of only the line to
    copy. True: remove it now (sessions.delete_damaged)."""
    fixes = module("fixes")
    if not (fixes.on_terminal() if terminal is None else terminal):
        return False
    return fixes.answer(f"{shown} is damaged ({launcher_printable(str(directory))}/session.json cannot be read): "
                        f"{command} cannot use it. Remove it with its directory now? [y/N]", read) in fixes.YES[1:5]


def orphan_end_asked(shown, command, read=None, terminal=None):
    """A COMMAND (attach, pause, shell, resume) for the orphaned run SHOWN, which keeps no start to begin again: its
    launcher is gone, so nothing but ending it is left - on a terminal asked once (No first: its pod and what runs
    in it end), instead of only the line to copy. True: end it now (dead-end audit r2, C22)."""
    fixes = module("fixes")
    if not (fixes.on_terminal() if terminal is None else terminal):
        return False
    return fixes.answer(f"{shown} runs without its launcher (that ended unexpectedly; its Podman pod runs on): "
                        f"{command} cannot reach it. End it now (its pod is stopped)? [y/N]", read) in fixes.YES[1:5]


def shell(name, command=(), tty=None, out=print):
    """`sandbox-ai shell NAME [-- COMMAND ...]`: a shell of the human (or COMMAND) in the running start NAME, under the
    agent's own rules (sessions.shell); its exit status. Only a start in tmux has the relay it goes through: the
    same starts as attach."""
    printable = launcher_printable
    try:
        entry = find(name)
    except ValueError:
        current = renamed_since(name)
        if current is not None:
            if renamed_asked(printable(name), printable(current), "shell"):
                return shell(current, command, tty, out)
            raise ValueError(f"{printable(name)} was renamed to {printable(current)}: sandbox-ai shell "
                             f"{printable(current)}") from None
        raise
    shown = printable(entry["name"])
    if entry["kind"] == "mcp":
        raise ValueError(f"{shown} is an MCP server sandbox: no shell is opened in it (it runs only its server); "
                         "open one in an agent's start that uses it")
    if entry["state"] == "damaged":
        if damaged_end_asked(shown, entry["directory"], "shell"):  # (as act asks it - dead-end round R03)
            return module("sessions").delete_damaged(entry["id"], True)
        raise ValueError(f"{shown} is damaged (see {entry['directory']}/session.json); remove it with: sandbox-ai "
                         f"delete {shown} --damaged --yes")
    if entry.get("directory"):
        return module("sessions").shell(entry["id"], list(command), tty)
    if entry["state"] == "orphaned":
        if orphan_end_asked(shown, "shell"):
            return stop_orphaned_run(entry, module("net").STOP_WAIT, out)
        raise ValueError(f"{shown} runs without its launcher (that ended unexpectedly; its Podman pod runs on): end it "
                         f"with: sandbox-ai stop {shown}")
    raise ValueError(f"{shown} runs without tmux (a task, no terminal, or --no-tmux): it has no shell relay to open a "
                     f"shell through; it ends with its task, or with: sandbox-ai stop {shown}")
STOP_ALL_STATES = ("running", "paused", "orphaned")


def keep_module():
    """keep.py (what a start got during its run, saved into its project file at its stop), with this module and its
    net: the launcher is loaded once."""
    keep = module("keep")
    here = sys.modules.get(__name__)
    if here is not None and getattr(here, "find", None) is find:
        keep._modules.setdefault("starts", here)
    keep._modules.setdefault("net", module("net"))
    return keep


STOP_ALL_PARALLEL = 4  # stop --all: at most this many stops at once


def stop_all(out=print, wait=None, yes=False, ask=None, inside=None, keep=None):
    """`sandbox-ai stop --all`: every start of this user on this host that runs, is paused or runs on without its
    launcher (orphaned) - sessions, runs and tasks in the foreground; not the MCP servers, which the starts that use
    them share - stopped side by side (at most STOP_ALL_PARALLEL at once; what each says in the order of the list),
    each as `stop NAME` stops it (the same cleanup); what each got during its run is asked about first, one after
    the other. Asked first with the list
    unless YES (no terminal to ask on: refused without --yes); refused inside a sandbox (INSIDE: liveness's
    inside_sandbox; it would see none of the host's and must not end them). 0 when every one ended, else 1."""
    printable = launcher_printable
    if module("liveness").inside_sandbox() if inside is None else inside:
        raise ValueError("--all is refused inside a sandbox: run it on the host, where the starts run")
    targets = [entry for entry in entries() if entry.get("kind") != "mcp" and entry.get("state") in STOP_ALL_STATES]
    if not targets:
        LOG.info("starts", "stop --all: nothing to stop (no start runs)")
        out("nothing to stop: no start runs")
        return 0
    listing = ", ".join(f"{printable(e['name'])} ({e['state']})" for e in targets)
    LOG.info("starts", f"stop --all: {len(targets)} to stop: {listing}")
    if not yes:
        if ask is None and not (sys.stdin.isatty() and sys.stdout.isatty()):
            raise ValueError(f"this stops {len(targets)}: {listing}; confirm with --yes")
        answer = (ask or input)(f"Stop these {len(targets)} starts: {listing}? [y/N] ")
        if str(answer).strip().lower() not in ("y", "yes"):
            LOG.info("starts", "stop --all: not confirmed; nothing stopped")
            out("nothing stopped")
            return 1
    # What each got during its run, into its project file: asked first, one after the other (a question on this
    # terminal each); then the stops side by side (0.2.92: one after the other made you wait for each), at most
    # STOP_ALL_PARALLEL at once, each one's lines said in the order of the list.
    # (what each question asks about is said at once, before it: held back with the stops' lines, the question came
    # without its list - review 092 sessions r1)
    asked = {}
    for entry in targets:
        if entry.get("state") == "orphaned":  # (an orphaned run's supervisor is gone: nothing to read)
            continue
        try:
            keep_module().at_stop(entry["name"], decision=keep, out=out)
        except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as exc:
            asked[entry["name"]] = ([], exc)  # (refused: that one is not stopped, said in its place)

    def stop_one(entry):
        lines, refused = asked.get(entry["name"], ([], None))
        lines = list(lines)
        if refused is not None:
            return lines, refused
        try:
            status = act("stop", entry["name"], lines.append, wait=wait)
        except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as exc:
            return lines, exc
        if status not in (None, 0):  # (its stop said it did not end - a launcher still there after --wait: never
            # "stopped N of N" and exit status 0 while it runs on, review 092 sessions r1)
            return lines, RuntimeError(f"it did not end (its stop ended with exit status {status})")
        return lines, None
    import concurrent.futures
    failed, full = [], []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(STOP_ALL_PARALLEL, len(targets))),
                                               thread_name_prefix="sandbox-ai-stop-all") as pool:
        running = [pool.submit(stop_one, entry) for entry in targets]
        for number, (entry, future) in enumerate(zip(targets, running), 1):
            shown = printable(entry["name"])
            out(f"stopping {shown} ({number}/{len(targets)})")
            lines, exc = future.result()
            for line in lines:
                out(line)
            if exc is not None:
                failed.append(shown)
                LOG.warning("starts", f"stop --all: {shown} was not stopped", exc)
                if module("liveness").disk_full(str(exc)) and full:  # (a full disk: its words and fix said once)
                    print(f"sandbox-ai stop: {shown}: not stopped - the disk is full (see above)", file=sys.stderr)
                else:
                    print(f"sandbox-ai stop: {shown}: {printable(str(exc))}", file=sys.stderr)
                if module("liveness").disk_full(str(exc)):
                    full.append(shown)
    LOG.log("WARNING" if failed else "INFO", "starts", f"stop --all: stopped {len(targets) - len(failed)} of "
                                                     f"{len(targets)}" + (f"; not stopped: {', '.join(failed)}"
                                                                          if failed else ""))
    out(f"stopped {len(targets) - len(failed)} of {len(targets)}" + (f"; not stopped: {', '.join(failed)}"
                                                                     if failed else ""))
    return 1 if failed else 0


def stray_pod(name):
    """The running Podman pod NAME names (agent-RUN, or RUN) that no start knows (its launcher is gone, and an older
    version removed its run directory: gc names these), or None. Only sandbox-ai's own (liveness.OWN_POD names, or
    its labels, as gc judges them): a pod of yours that is merely named agent-... is never stopped and removed."""
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", name):
        return None
    liveness = module("liveness")
    pod = name if name.startswith("agent-") else f"agent-{name}"
    info = (liveness.pods(fresh=True) or {}).get(pod)
    if not info or not info["live"]:
        return None
    own = liveness.OWN_POD.fullmatch(pod) or liveness.RUN_LABEL in info["labels"] or \
        liveness.SESSION_LABEL in info["labels"]
    return pod if own else None


def stop_stray_pod(pod, wait, out=print):
    """End the running pod POD that no start knows, as asked by its name: stop it, then remove it."""
    printable = launcher_printable
    print(f"sandbox-ai: warning: no start knows {printable(pod)} (its launcher is gone); stopping and removing the "
          "Podman pod as you asked", file=sys.stderr)
    stopped, said = module("liveness").stop_pod(pod, None, wait)
    if not stopped:
        raise ValueError(module("liveness").stop_refused(printable(pod), printable(pod), said))
    out(f"{printable(pod)}: stopped")
    return 0


def end_unused_servers(run=None, dry_run=False):
    """The MCP servers nobody uses any more (mcp.stop_unused): after the run RUN was ended from outside (its launcher
    was gone: no cleanup of its own ran) those it reached or was the owner of, else (gc) all of them; DRY_RUN lists
    them. [{"instance", "why", "stopped"}]; never an error of the caller."""
    try:
        return module("mcp").stop_unused(ending=run, reached=[], dry_run=dry_run,
                                         out=lambda line: print(line, file=sys.stderr))
    except Exception as exc:  # noqa: BLE001 - what is left is gc's
        LOG.warning("starts", "the MCP servers nobody uses any more could not be looked at", exc)
        return []


def stop_orphaned_run(entry, wait, out=print):
    """End the run ENTRY (no kept start) whose launcher is gone while its Podman pod runs on: stop and remove the pod,
    then record the end and remove the run's directory (net.running does, now that it has ended)."""
    shown = launcher_printable(entry["name"])
    orphans = {}
    module("net").running(orphans)
    record_ = orphans.get(entry["run"])
    if record_ is None:
        raise ValueError(f"{shown} has ended meanwhile")
    liveness = module("liveness")
    pod = liveness.pod_of(record_)
    url = text(record_.get("podman_url"))
    record(entry["name"], "stop", entry["id"], entry["run"])
    out(f"{shown}: its launcher is gone; stopping its pod {pod} (up to {wait:g} s)")
    stopped, said = liveness.stop_pod(pod, url, wait)
    if not stopped:
        raise ValueError(liveness.stop_refused(shown, pod, said))
    module("net").running()  # ended now: its end is recorded and its directory goes (net.forget_ended)
    end_unused_servers(entry["run"])  # (its launcher is gone: its cleanup did not end its servers)
    out(f"{shown}: stopped")
    return 0


def pause_run(entry, record_, freeze, ending=False, canary=False):
    """Freeze (FREEZE) or thaw a run that has no start directory: its pod with Podman, the processes below its
    launcher with bwrap (the launcher stays: it may hold a terminal). The launcher is checked first. A thaw of a
    run a canary paused is the human's answer alone (fixes.canary_gate; CANARY: given already) - but for ENDING,
    the thaw of a stop."""
    shown = launcher_printable(entry["name"])
    pid, _ = module("net").launcher_process(record_)
    marker = Path(record_["directory"]) / "paused"
    if freeze == marker.exists():
        print(f"sandbox-ai: {shown} is {'paused' if freeze else 'running'} already", file=sys.stderr)
        return 0
    if not freeze and not ending:
        module("fixes").canary_gate(record_["directory"], shown, answered=canary)
    elif not freeze:
        module("fixes").canary_keep(record_["directory"])  # (its end is no answer to a canary)
    if record_.get("backend") == "podman":
        pod = record_.get("pod")
        if not isinstance(pod, str) or not re.fullmatch(r"agent-[A-Za-z0-9_.-]{1,80}", pod):
            raise ValueError(f"{shown} was started by an older version that did not record its pod; it cannot be "
                             "paused (stop it, or wait for it)")
        engine = SimpleNamespace(podman_url=text(record_.get("podman_url")))
        module("sessions").pod_freeze(engine, pod, freeze)
    else:
        module("sessions").signal_tree(pid, signal.SIGSTOP if freeze else signal.SIGCONT, include_root=False)
    if freeze:
        marker.touch()
    else:
        marker.unlink(missing_ok=True)
        if not ending:
            module("fixes").canary_clear(record_["directory"])  # (the gate let it through: the human answered)
        # The kill switch asked for while it was paused: set now, before this returns (sandbox-ai net cut).
        module("net").apply_pending_cut(record_["directory"])
    record(entry["name"], "pause" if freeze else "resume", entry["id"], entry["run"])
    print(f"sandbox-ai: {shown} {'paused' if freeze else 'resumed'}", file=sys.stderr)
    return 0


def paused_by(directory):
    """Who paused the start whose paused file is in DIRECTORY, for its row in every listing (list --json, the web
    interface, the app): {"paused_by": "canary", "canary": what it met} when a canary did (resuming it is the
    human's explicit answer: fixes.canary_gate), {} for the human's own pause."""
    fixes = module("fixes")
    if not fixes.paused_by_canary(directory):
        return {}
    return {"paused_by": "canary", "canary": fixes.canary_said(directory)}


def canary_resume(record_):
    """`sandbox-ai canaries resume RUN`, the human's explicit answer to a canary's pause: the run of RECORD_ (net's
    record) runs on right now when a canary paused it - its kept start's thaw (sessions.resume) or its own
    (pause_run), each through fixes.canary_gate with the answer given. True: thawed here. False: no canary's pause
    is on it (a question may still wait: the supervisor is asked to continue, as ever)."""
    fixes, sessions = module("fixes"), module("sessions")
    start = record_.get("start") if isinstance(record_.get("start"), str) else None
    if start:
        with contextlib.suppress(ValueError, OSError):
            if fixes.paused_by_canary(sessions.session_dir(start)):
                with sessions.session_lock(start):
                    if sessions.status(start, sessions.load(start)) != "paused":
                        return False  # (ended meanwhile: nothing to continue, and nothing is started)
                    sessions.resume_locked(start, canary=True)
                return True
    if fixes.paused_by_canary(record_.get("directory")):
        entry = find(str(record_.get("run")))
        pause_run(entry, record_, False, canary=True)
        return True
    return False


def canary_ended(name):
    """`sandbox-ai canaries resume NAME` for a kept start that ended while a canary's pause was on it (its
    supervisor was killed; the marker stays, and fixes.canary_gate refuses its next start): the human's explicit
    answer takes the pause off it - through the gate, with the answer given. True: taken off (its resume starts it
    again). False: no such start, it runs, or no canary's pause is on it."""
    try:
        entry = find(name)
    except ValueError:
        return False
    directory = entry.get("directory")
    if entry.get("kind") == "mcp" or entry.get("state") != "stopped" or not directory:
        return False
    if not module("fixes").canary_gate(directory, launcher_printable(entry["name"]), answered=True):
        return False
    with module("sessions").session_lock(entry["id"]):
        (Path(directory) / "paused").unlink(missing_ok=True)
        module("fixes").canary_clear(directory)
    record(entry["name"], "resume", entry["id"], None, note="a canary's pause taken off after it ended")
    return True


def log_projects():
    """{log folder name: workspace} of the workspaces the starts and the histories name (each one's default log folder,
    as the launcher names it): which project an old log folder was for."""
    found = set()
    with contextlib.suppress(OSError, ValueError):
        found |= {entry.get("workspace") for entry in start_entries(prune=False).values()}
    try:
        files = sorted(history_dir().glob("*.jsonl"))
    except OSError:
        files = []
    for path in files:
        name = path.name[:-len(".jsonl")]
        if valid_name(name) and not path.is_symlink():
            found |= {entry.get("workspace") for entry in history(name)}
    activity = module("activity")
    return {activity.default_log_dir(Path(workspace)).name: workspace for workspace in found
            if isinstance(workspace, str) and workspace.startswith("/")}


def old_log_folders(days, busy=None):
    """The log folders nothing was written into for more than DAYS days (statedirs.old_log_folders), never one a
    registered run logs into (BUSY: those folders, else asked), each with the project it was for where a start or a
    history names it ("project", and "project_gone": that folder is no more)."""
    busy = registered_log_dirs() if busy is None else busy
    found = module("statedirs").old_log_folders(None, days, busy)
    if found:
        projects = log_projects()
        for item in found:
            project = projects.get(item["name"])
            if project:
                item["project"], item["project_gone"] = project, not os.path.isdir(project)
    return found


def registered_log_dirs():
    """The log folders the registered runs (registered_runs: alive or not) log into."""
    return [record["log_dir"] for record in registered_runs().values() if isinstance(record.get("log_dir"), str)]


def gc(days=None, dry_run=False, expired_only=False, compact=True, caches=False, images=False, logs_days=None,
       kinds=(), transcripts_days=None, homes=(), compact_days=None, only=False, rules=True, models=False,
       keep_per_project=None, min_age=KEEP_MIN_AGE_DAYS, only_ids=None):
    """Remove what is no longer needed: sessions that ended without keeping their HOME (leftovers of a supervisor
    that died); with DAYS (else keep_days) also the stopped kept starts unused for more than DAYS days, and the
    histories of names no start uses whose last entry is that old; and the Podman pods of sandbox-ai's that nothing
    runs in any more and no start uses (leftovers of launchers that were killed, a reboot). EXPIRED_ONLY: only those
    kept starts (what a new start does with keep_days). DRY_RUN: say what would go, remove nothing. Pods that still
    run a container are never removed: those no start knows are named ("orphaned_pods"). COMPACT: the logs of runs
    that ended compressed and large shared logs split (compact_logs: "compacted"), the logs older than log_days removed
    (expire_logs: "log_days"); CACHES: the download caches of the
    stopped kept starts' HOMEs emptied ("caches"); IMAGES: the images of sandbox-ai's that a rebuild left without a
    name removed ("images"); LOGS_DAYS: the log folders nothing was written into for more than that many days
    removed, never one a registered run logs into ("log_folders"). KINDS ("build", "toolchains", "transcripts" -
    those older than TRANSCRIPTS_DAYS): that of the stopped kept HOMEs removed ("home_items", clear_home_kinds);
    HOMES (names or ids): the caches and KINDS of these starts only. COMPACT_DAYS: the transcripts older than that
    compacted in place ("transcripts", compact_transcripts - also of a running start). ONLY: nothing but what CACHES,
    KINDS, COMPACT_DAYS, IMAGES and LOGS_DAYS name (no leftovers, no expiry, no log compression: what a storage
    check's plan runs); LOGS_DAYS with HOMES: the log files of those starts' project folders (project_logs). RULES:
    the automatic storage rules applied too (apply_rules: "rules"; not with ONLY or EXPIRED_ONLY). MODELS: the
    downloaded models (Hugging Face ...) of those HOMEs too, with CACHES. KEEP_PER_PROJECT: of each project's kept
    starts (by workspace) only the newest that many stay - the older stopped ones unused for MIN_AGE days go with
    their HOME ("pruned"; ONLY_IDS: only among these ids - the starts a person was shown and agreed to). Without CACHES (and not with ONLY) the download caches of every stopped kept start are
    emptied when prune_caches is on (the default; "caches")."""
    origin = "older-than" if days is not None else "keep_days" if keep_days() is not None else None
    days = days if days is not None else keep_days()
    # 0 days (--older-than 0) is every stopped kept start, not "no expiry"
    cutoff = time.time() - days * 86400 if days is not None else None
    sessions = module("sessions")
    result = {"days": days, "dry_run": dry_run, "removed": [], "leftovers": [], "histories": [], "damaged": [],
              "skipped": [], "pods": [], "orphaned_pods": [], "lends": [], "cairn_volumes": [], "service_volumes": [], "artex_data_kept": [],
              "artex_data_bytes": 0, "artex_data_sized": True,
              "servers": [],
              "compacted": None,
              "caches": [], "images": [], "images_kept": {}, "log_folders": [], "expiring": [], "rootfs": [],
              "mcp_logs": None, "expiry": {"days": days, "origin": origin}, "home_items": [], "log_days": None,
              "checkpoints": [], "transcripts": [], "project_logs": [], "rules": None, "only": only, "pruned": []}
    if only:
        return gc_only(result, dry_run, caches, images, logs_days, kinds, transcripts_days, homes, compact_days,
                       models, keep_per_project, min_age, only_ids)
    if not expired_only:
        for key, entry in start_entries(prune=False).items():
            if entry["state"] == "damaged":
                result["damaged"].append(entry["directory"])
            elif not entry["keep"] and entry["state"] == "stopped":
                result["leftovers"].append(entry["name"])
                if not dry_run:
                    sessions.prune(key)
    found = entries(True, prune=not dry_run)
    room = None if dry_run else podman_room(result)  # (a full disk: room made once, said once - not per pod)
    if not expired_only:
        leftover_pods(found, result, dry_run, room)
        leftover_lends(result, dry_run, room)
        leftover_servers(result, dry_run)
        leftover_cairn_volumes(result, dry_run, room)
        leftover_service_volumes(result, dry_run, room)
        leftover_remote_mounts(result, dry_run)
    for entry in found:
        if cutoff is None or entry["kind"] == "mcp" or entry["state"] != "stopped" or not entry.get("keep"):
            continue
        used = seconds(entry.get("last_used"))
        if used is None or used > cutoff:
            continue
        if not dry_run:
            try:
                sessions.delete(entry["id"], yes=True, artex_data="keep", stopped_only=True)
            except (OSError, ValueError) as exc:  # busy (another command holds it), or gone meanwhile
                result["skipped"].append({"name": entry["name"], "reason": str(exc)})
                continue
        result["removed"].append({key: entry.get(key) for key in ("name", "id", "agent", "last_used", "workspace")})
    if days is None and not expired_only:  # no --older-than, no keep_days: the default expiry (or keep_days 0: none)
        apply_default_expiry(found, result, dry_run)
    if keep_per_project is not None and not expired_only:
        gone = {entry["id"] for entry in result["removed"]}
        result["pruned"] = prune_projects([entry for entry in found if entry["id"] not in gone], keep_per_project,
                                          min_age, dry_run, result["skipped"], only_ids)
    if cutoff is not None and not expired_only:
        removed = {entry["id"] for entry in result["removed"]}
        in_use = names_in_use([entry for entry in found if entry["id"] not in removed])
        try:
            files = sorted(history_dir().glob("*.jsonl"))
        except OSError:
            files = []
        for path in files:
            name = path.name[:-len(".jsonl")]
            if not valid_name(name) or name in in_use or path.is_symlink():
                continue
            newest = max((seconds(entry.get("time")) or 0 for entry in history(name)), default=0)
            if newest < cutoff:
                result["histories"].append(name)
                if not dry_run:
                    path.unlink(missing_ok=True)
    if expired_only:
        return result
    removed = {entry["id"] for entry in result["removed"]}
    if rules:
        result["rules"] = apply_rules([entry for entry in found if entry["id"] not in removed], dry_run)
    if compact_days is not None:
        result["transcripts"] = compact_transcripts(
            chosen_homes([entry for entry in found if entry["id"] not in removed], homes), compact_days, dry_run,
            result["skipped"])
    removed |= {entry["id"] for entry in result["pruned"]}
    if caches:
        result["caches"] = clear_caches(chosen_homes([entry for entry in found if entry["id"] not in removed], homes),
                                        dry_run, models)
    elif not homes:  # plain gc: the caches the tools fill again, of every stopped kept start (prune_caches)
        result["caches"] = prune_caches_auto([entry for entry in found if entry["id"] not in removed], dry_run)
    if kinds:
        result["home_items"] = clear_home_kinds(
            chosen_homes([entry for entry in found if entry["id"] not in removed], homes), kinds, transcripts_days,
            dry_run, result["skipped"])
    if images:
        collect_images(result, images, dry_run)
    if logs_days is not None:
        collect_logs(result, chosen_homes([entry for entry in found if entry["id"] not in removed], homes)
                     if homes else None, logs_days, dry_run)
    result["rootfs"] = remove_unused_rootfs(dry_run, result["skipped"])
    # The workspace checkpoints beyond their limits (checkpoint_days, checkpoint_count, checkpoint_gb), never the
    # start checkpoint of a run that runs now; then the content no checkpoint holds.
    live = [entry["run"] for entry in found if entry.get("state") in ("running", "paused", "orphaned")
            and isinstance(entry.get("run"), str)]
    try:
        result["checkpoints"] = [item for item in module("checkpoints").prune_all(dry_run, live)
                                 if item.get("removed") or item.get("error")]
    except (OSError, ValueError) as exc:
        result["skipped"].append({"name": "checkpoints", "reason": str(exc)})
    if compact:
        result["compacted"] = compact_logs(dry_run)
        result["mcp_logs"] = module("statedirs").compact_mcp(dry_run=dry_run)
        result["log_days"] = expire_logs(dry_run)
        result["mcp_archives"] = module("statedirs").prune_build_archives(dry_run)
    result["podman_leftovers"] = podman_leftovers_step(dry_run, result["skipped"])
    if room is not None and room.tried and "disk_full" in result:
        result["disk_full"]["still_full"] = any(disk_full_kept(result).values())  # (starts_02)
    return result


def podman_room(result):
    """gc's Podman removals (leftover pods, volumes; images) on a possibly full disk: at the first "no space left"
    room is made once without Podman (make_room_for_podman: RESULT["disk_full"]) and that removal tried again;
    still full, the rest is not tried (statedirs.PodmanRoom)."""
    def remove(_found):
        room = make_room_for_podman(result, False)
        result["disk_full"] = {**room, "still_full": True}
        return {"removed": room["items"], "bytes": room["freed"]}
    return module("statedirs").PodmanRoom(leftovers=lambda: [], remove=remove)


def podman_leftovers_step(dry_run, skipped):
    """gc's step: the leftovers of Podman builds and pulls that ended (statedirs.podman_leftovers: one's own in
    $TMPDIR and /var/tmp, not written for 6 hours, never while a build or pull runs) removed - often gigabytes.
    {"found", "bytes", "removed", "freed", "errors"}."""
    statedirs = module("statedirs")
    try:
        found = statedirs.podman_leftovers()
    except (OSError, ValueError, RuntimeError) as exc:
        skipped.append({"name": "podman leftovers", "reason": str(exc)})
        return {"found": 0, "bytes": 0, "removed": [], "freed": 0, "errors": []}
    result = {"found": len(found), "bytes": sum(item["bytes"] for item in found), "removed": [], "freed": 0,
              "errors": []}
    if found and not dry_run:
        gone = statedirs.remove_podman_leftovers(found)
        result.update(removed=gone["removed"], freed=gone["bytes"], errors=gone["errors"])
    return result


def gc_only(result, dry_run, caches, images, logs_days, kinds, transcripts_days, homes, compact_days, models=False,
            keep_per_project=None, min_age=None, only_ids=None):
    """gc --only: what CACHES (MODELS), KINDS, COMPACT_DAYS, IMAGES, LOGS_DAYS and KEEP_PER_PROJECT name and nothing
    else (the storage check's plan runs one at a time), of the starts HOMES names (all without)."""
    found = entries(True, prune=False)
    chosen = chosen_homes([entry for entry in found if entry.get("kind") != "mcp"], homes)
    if keep_per_project is not None:
        result["pruned"] = prune_projects(found, keep_per_project, min_age, dry_run, result["skipped"], only_ids)
        gone = {entry["id"] for entry in result["pruned"]}
        chosen = [entry for entry in chosen if entry["id"] not in gone]
    if compact_days is not None:
        result["transcripts"] = compact_transcripts(chosen, compact_days, dry_run, result["skipped"])
    if caches:
        result["caches"] = clear_caches(chosen, dry_run, models)
    if kinds:
        result["home_items"] = clear_home_kinds(chosen, kinds, transcripts_days, dry_run, result["skipped"])
    if images:
        collect_images(result, images, dry_run)
    if logs_days is not None:
        collect_logs(result, chosen if homes else None, logs_days, dry_run)
    return result


def collect_images(result, images, dry_run):
    """gc --images[=LEVEL]: the Podman images of that level removed (DRY_RUN: listed) into RESULT. A full disk
    (Podman cannot even write its image list): room made without Podman first (make_room_for_podman), then the
    images tried once more ("disk_full": what was freed, whether it is still full)."""
    statedirs = module("statedirs")
    result["image_level"] = "unnamed" if images is True else images
    if result["image_level"] == "unnamed":
        dangling = statedirs.dangling_images() or []
        result["images"] = [image["id"] for image in dangling]
        result["image_plan"] = [{"group": "sandbox_unnamed", **image, "names": []} for image in dangling]
        remove = statedirs.remove_images
    else:
        result["image_plan"] = image_plan(result["image_level"])
        result["images"] = [ref for image in result["image_plan"] for ref in (image["names"] or [image["id"]])]
        remove = statedirs.remove_image_refs
    if dry_run or not result["images"]:
        return
    wanted = list(result["images"])
    result["images"], result["images_kept"] = remove(wanted)
    if not any(statedirs.disk_full(why) for why in result["images_kept"].values()):
        return
    if "disk_full" in result:  # (room was made already for the pods or volumes before: not twice)
        return
    room = make_room_for_podman(result, dry_run)
    again = [ref for ref in wanted if ref in result["images_kept"]]
    removed, kept = remove(again) if room.get("freed") else ([], result["images_kept"])
    result["images"] = [*result["images"], *removed]
    result["images_kept"] = kept
    result["disk_full"] = {**room, "still_full": any(statedirs.disk_full(why) for why in kept.values())}


def podman_storage():
    """Where Podman keeps its images here (rootless: $XDG_DATA_HOME/containers/storage; root: /var/lib/...), or None
    where it is not on this machine (macOS: in Podman's machine)."""
    if sys.platform == "darwin":
        return None
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return Path("/var/lib/containers/storage")
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "containers" / "storage"


def make_room_for_podman(result, dry_run):
    """A full disk that keeps Podman from removing images: freed first what needs no Podman - the leftovers of Podman
    builds and pulls that ended (statedirs.podman_leftovers), the old build archives, the download caches of the
    stopped kept starts (what plain gc empties with prune_caches on; the tools fetch them again). {"freed", "items", "where", "free"}."""
    statedirs = module("statedirs")
    items = []
    try:
        gone = statedirs.remove_podman_leftovers(statedirs.podman_leftovers())
        if gone["removed"]:
            items.append({"what": f"{len(gone['removed'])} leftover(s) of Podman builds and pulls that ended",
                          "bytes": gone["bytes"]})
        result.setdefault("skipped", []).extend({"name": "podman leftovers", "reason": error}
                                                for error in gone["errors"][:5])
    except (OSError, ValueError, RuntimeError) as exc:
        result.setdefault("skipped", []).append({"name": "podman leftovers", "reason": str(exc)})
    try:
        archives = statedirs.prune_build_archives(dry_run)
        if archives.get("removed"):
            items.append({"what": f"{len(archives['removed'])} old build archive(s)", "bytes": archives["freed"]})
    except (OSError, ValueError, RuntimeError) as exc:
        result.setdefault("skipped", []).append({"name": "build archives", "reason": str(exc)})
    if not result.get("caches"):
        try:
            caches = prune_caches_auto(entries(True, prune=False), dry_run)  # (prune_caches off: kept)
            if caches:
                result["caches"] = caches
                items.append({"what": f"the download caches of {len({item['name'] for item in caches})} stopped "
                                      "start(s)", "bytes": sum(item["bytes"] for item in caches)})
        except (OSError, ValueError, RuntimeError) as exc:
            result.setdefault("skipped", []).append({"name": "caches", "reason": str(exc)})
    where = podman_storage()
    found = statedirs.space(where) if where is not None and where.exists() else None
    return {"freed": sum(item["bytes"] for item in items), "items": items,
            "where": str(where) if found else None, "free": found["free"] if found else None}


def collect_logs(result, chosen, days, dry_run):
    """gc --logs-older-than DAYS into RESULT: the log folders not written for that long ("log_folders"); with CHOSEN
    (--home) the log files of those starts' project folders instead ("project_logs", project_logs)."""
    if chosen is None:
        result["log_folders"] = remove_old_log_folders(days, dry_run, result["skipped"])
        return
    for entry in chosen:
        try:
            logs = project_logs(entry, days, dry_run)
        except (OSError, ValueError, RuntimeError) as exc:
            result["skipped"].append({"name": entry["name"], "reason": f"its logs: {exc}"})
            continue
        if logs["files"] or logs["removed"]:
            result["project_logs"].append({"name": entry["name"], **logs})


SHA256_TEXT = LazyRegex(r"[0-9a-f]{64}")


def rootfs_in_use():
    """Every SHA-256 your MCP servers' definitions (mcp.json), sandbox-ai's own and the teams' name, and the state of
    every MCP server sandbox (state/mcp/NAME/*.json) - the root file systems in use -, or None when one of them cannot
    be read (then none is unused)."""
    found = set()
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "mcp.json"
    try:
        if os.path.lexists(config):
            content = config.read_text()
            json.loads(content)
            found |= set(SHA256_TEXT.findall(content))
        for path in sorted((state_root() / "mcp").glob("*/*.json")):
            found |= set(SHA256_TEXT.findall(path.read_text(errors="replace")))
        mcp = module("mcp")
        found |= set(SHA256_TEXT.findall(json.dumps([mcp.BUILTIN, mcp.team_definitions()], default=str)))
    except (OSError, ValueError, RecursionError, TypeError, AttributeError):
        return None
    return found


def remove_unused_rootfs(dry_run=False, skipped=None):
    """The MCP root file systems (data/mcp-rootfs/SHA256) no server uses (statedirs.unused_rootfs against
    rootfs_in_use) removed - each is unpacked again from its checked archive when a server needs it -, or listed
    (DRY_RUN): [{"sha256", "path", "bytes"}]."""
    referenced = rootfs_in_use()
    if referenced is None:
        if skipped is not None:
            skipped.append({"name": "mcp-rootfs", "reason": "which MCP servers there are could not be read: no root "
                                                           "file system was removed"})
        return []
    found = module("statedirs").unused_rootfs(referenced)
    if dry_run:
        return found
    removed = []
    for item in found:
        try:
            module("mcp_rootfs").remove(item["path"])
        except OSError as exc:
            if skipped is not None:
                skipped.append({"name": f"mcp-rootfs/{item['sha256'][:12]}", "reason": str(exc)})
            continue
        removed.append(item)
        LOG.info("starts", f"gc: removed the MCP root file system {item['path']} (no server uses it)")
    return removed


def expiring_by_default(found, when=None):
    """The entries of FOUND the default expiry is for: stopped kept starts (never one that runs, is paused or
    orphaned, never an MCP server) last used more than DEFAULT_KEEP_DAYS days ago (one whose last use is unknown never
    is)."""
    when = time.time() if when is None else when
    cutoff = when - DEFAULT_KEEP_DAYS * 86400
    return [entry for entry in found if entry.get("kind") != "mcp" and entry.get("state") == "stopped"
            and entry.get("keep") and (seconds(entry.get("last_used")) or when) <= cutoff]


def write_notice(path, data):
    """EXPIRY_FILE as DATA, replaced in one step; False when it could not be written."""
    import tempfile
    temporary = None
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".expiry-", dir=path.parent)
        with os.fdopen(fd, "w") as stream:
            json.dump(data, stream)
        os.replace(temporary, path)
        return True
    except OSError:
        if temporary is not None:  # (a full disk: no half-written copy left for each gc and poll to add to)
            with contextlib.suppress(OSError):
                os.unlink(temporary)
        return False


def expiry_noticed(candidates, when=None, shown=True):
    """When the default expiry was first said to you (seconds) - its removals wait EXPIRY_GRACE days after that -, or
    None. The first time it has CANDIDATES, EXPIRY_FILE is written (naming them); SHOWN: what calls this shows it to
    you now (gc, gc --usage and the app show their result; the daily pass in the background does not, a start says it
    itself: expiry_notice), so the grace starts now if it has not."""
    when = time.time() if when is None else when
    path = state_root() / EXPIRY_FILE
    notice = read_json(path) or {}
    said = seconds(notice.get("said"))
    if said is not None or (not candidates and seconds(notice.get("noticed")) is None):
        return said
    if seconds(notice.get("noticed")) is None:
        notice = {"noticed": iso(when), "days": DEFAULT_KEEP_DAYS, "grace_days": EXPIRY_GRACE,
                  "names": [entry.get("name") for entry in candidates][:50]}
    if shown:
        notice["said"] = notice["last_said"] = iso(when)
    if not write_notice(path, notice):
        return None  # not recorded: not announced, so nothing is removed
    if shown:
        LOG.info("starts", f"the default expiry of kept starts ({DEFAULT_KEEP_DAYS} days unused) announced; removals "
                           f"from {iso(when + EXPIRY_GRACE * 86400)} on: "
                           f"{', '.join(map(str, notice.get('names') or []))}")
        return when
    return None


def apply_default_expiry(found, result, dry_run=False, when=None, shown=True):
    """Without keep_days in your defaults: the stopped kept starts of FOUND unused for DEFAULT_KEEP_DAYS days
    (expiring_by_default) removed with their HOME (into RESULT["removed"]) once the expiry was said to you and its
    grace is over; those still within it into RESULT["expiring"] with the time they go ("removed_from": None until
    it was said: SHOWN, see expiry_noticed). RESULT["expiry"] says how it is set ({"days", "origin", "noticed",
    "removed_from", "off": the command that switches it off})."""
    when = time.time() if when is None else when
    days, origin = expiry_setting()
    result.setdefault("expiring", [])
    result["expiry"] = {"days": days, "origin": origin, "off": EXPIRY_OFF}
    if origin != "default":
        return result
    candidates = expiring_by_default(found, when)
    noticed = expiry_noticed(candidates, when, shown)
    start = noticed + EXPIRY_GRACE * 86400 if noticed is not None else None
    result["expiry"].update(noticed=iso(noticed) if noticed is not None else None,
                            removed_from=iso(start) if start is not None else None)
    for entry in candidates:
        item = {key: entry.get(key) for key in ("name", "id", "agent", "last_used", "workspace")}
        if start is None or when < start:
            result["expiring"].append({**item, "removed_from": iso(start) if start is not None else None})
            continue
        if not dry_run:
            try:
                module("sessions").delete(entry["id"], yes=True, artex_data="keep", stopped_only=True)
            except (OSError, ValueError) as exc:  # busy (another command holds it), or gone meanwhile
                result.setdefault("skipped", []).append({"name": entry["name"], "reason": str(exc)})
                continue
            LOG.info("starts", f"removed the kept start {entry['name']}: unused for more than {DEFAULT_KEEP_DAYS} days "
                               f"(the default expiry; {EXPIRY_OFF} keeps them)")
        result["removed"].append({**item, "expiry": "default"})
    return result


def expire_by_default(dry_run=False):
    """The daily pass's share of gc: the default expiry of kept starts (apply_default_expiry) alone - in the
    background, so it starts no grace: what it finds first waits until a start, gc or the app said it."""
    return apply_default_expiry(entries(True, prune=False), {"removed": [], "skipped": []}, dry_run, shown=False)


def expiry_notice(when=None):
    """What a start says about the default expiry (once a day) from when it was found until its grace is over: which
    kept starts go from when, and how to keep them - said here first, the grace starts now. None otherwise (nothing
    found, the grace over, or keep_days set)."""
    when = time.time() if when is None else when
    if expiry_setting()[1] != "default":
        return None
    path = state_root() / EXPIRY_FILE
    notice = read_json(path)
    if notice is None or seconds(notice.get("noticed")) is None:
        return None
    said, last = seconds(notice.get("said")), seconds(notice.get("last_said"))
    if said is not None and (when >= said + EXPIRY_GRACE * 86400 or (last is not None and when - last < 86400)):
        return None
    if said is None:
        notice["said"] = iso(when)
        said = when
    notice["last_said"] = iso(when)
    if not write_notice(path, notice):
        return None
    start = said + EXPIRY_GRACE * 86400
    names = [str(name) for name in notice.get("names") or [] if isinstance(name, str)]
    shown = launcher_printable(", ".join(names[:8]) + (f" and {len(names) - 8} more" if len(names) > 8 else ""))
    return (f"kept starts unused for more than {DEFAULT_KEEP_DAYS} days are removed with their HOME from "
            f"{shown_time(iso(start))} UTC on, by sandbox-ai gc and its daily pass (the default; no keep_days in your "
            f"defaults){': ' + shown if shown else ''}. To keep them: resume them, or switch it off with: {EXPIRY_OFF}")


def modes_module():
    """modes.py: the launcher's once that is loaded, else one of its own (loaded by path: a table and small checks) -
    a listing of runs that record their mode loads no launcher for its names."""
    return _modules["agent_sandbox"].MODES if "agent_sandbox" in _modules else module("modes")


def launcher_printable(value):
    """Text as the launcher prints it, without loading the launcher for it (sessions.printable)."""
    return module("sessions").printable(value)


def remove_old_log_folders(days, dry_run=False, skipped=None):
    """gc --logs-older-than DAYS: the log folders nothing was written into for that long (old_log_folders) removed -
    each checked once more against the registered runs right before it goes (statedirs.remove_log_folder) -, or only
    listed (DRY_RUN). Those that could not be told or removed go into SKIPPED."""
    try:
        found = old_log_folders(days)
    except (OSError, ValueError, RuntimeError) as exc:
        if skipped is not None:
            skipped.append({"name": "logs", "reason": f"which runs still run could not be told ({exc}): no log "
                                                     "folder was removed"})
        return []
    if dry_run:
        return found
    removed = []
    for item in found:
        try:
            gone = module("statedirs").remove_log_folder(item["path"], busy=registered_log_dirs)
        except OSError as exc:
            gone = False
            if skipped is not None:
                skipped.append({"name": item["name"], "reason": str(exc)})
        if gone:
            removed.append(item)
            LOG.info("starts", f"gc: removed the log folder {item['path']} (last written {item['last_written']})")
    return removed


def registered_runs():
    """{run: run.json} of every run registered in a run directory, alive or not (net.running first removes those that
    ended for certain): a run whose state cannot be told counts as running."""
    found = {}
    orphans = {}
    module("net").running(orphans)
    for directory in module("net").run_dirs():
        with contextlib.suppress(OSError):
            for path in directory.glob("*/run.json"):
                data = read_json(path)
                if data is not None and isinstance(data.get("run"), str):
                    found[data["run"]] = data
    return found


def compact_logs(dry_run=False, budget=None):
    """The compaction of the log directories (statedirs.compact): the logs of runs that ended compressed, the shared
    logs over their limit split - never those of a registered run, nor a shared log of a directory one logs into -
    and the per-directory limits of the runs' logs applied (the launcher's rotate_connection_logs and
    rotate_traffic_logs, the compressed ones counted). {"compressed", "split", "dropped", "bytes", "saved", "errors",
    "unfinished"}."""
    statedirs = module("statedirs")
    try:
        runs = registered_runs()
    except (OSError, ValueError, RuntimeError) as exc:
        return {"compressed": [], "split": [], "dropped": [], "bytes": 0, "saved": 0, "unfinished": False,
                "errors": [f"which runs still run could not be told ({exc}): nothing was compressed"]}
    busy = [record["log_dir"] for record in runs.values() if isinstance(record.get("log_dir"), str)]

    def caps(folder):  # (never the logs of a run that runs: bounded by its own in-run limits)
        return launcher().rotate_connection_logs(folder, live=set(runs)) + \
            launcher().rotate_traffic_logs(folder, live=set(runs))
    result = statedirs.compact(None, set(runs), busy, dry_run, budget, caps=caps)
    result["bytes"] = sum(item["bytes"] for item in result["compressed"] + result["split"])
    return result


def clear_caches(found, dry_run=False, models=False):
    """The download caches (statedirs.CACHES; with MODELS the downloaded models too) of the stopped kept starts of
    FOUND emptied, each under its start's lock (a start being resumed is left alone): [{"name", "path", "bytes"}].
    A start on a folder of yours (--state-dir) is not one of them: its HOME is not sandbox-ai's to clean."""
    statedirs, sessions = module("statedirs"), module("sessions")
    cleared = []
    for entry in found:
        if entry.get("kind") == "mcp" or entry.get("state") != "stopped" or not entry.get("keep") \
                or entry.get("home") == "own":
            continue
        try:
            with sessions.session_lock(entry["id"]):
                data = sessions.load(entry["id"])
                if sessions.status(entry["id"], data) != "stopped" or pod_unknown(sessions, entry["id"], data) \
                        or sessions.transfer_running(entry["id"]):  # (a copy may be reading the caches: left alone)
                    continue
                home = sessions.session_dir(entry["id"]) / "home"
                cleared += [{"name": entry["name"], "path": item["path"], "bytes": item["bytes"]}
                            for item in statedirs.clear_caches([home], dry_run, models)]
        except (OSError, ValueError):  # busy (another command holds it), or gone meanwhile
            continue
    return cleared


def pod_unknown(sessions, key, data):
    """Whether the start KEY (DATA: its session.json) that looks stopped may still run: its supervisor is gone and
    Podman does not answer, so whether its pod still uses the HOME cannot be told (sessions.delete refuses it the
    same way) - nothing of its HOME is removed on that guess."""
    try:
        return sessions.lost(key, data) is None
    except (OSError, ValueError, TypeError, AttributeError):
        return True


def prune_caches_auto(found, dry_run=False, unused_days=None):
    """What plain gc and the daily pass do with prune_caches on: the download caches of the stopped kept starts of
    FOUND emptied (clear_caches) - those unused for UNUSED_DAYS days or more (all without). [] with prune_caches
    off."""
    if not prune_caches_on():
        return []
    cutoff = time.time() - unused_days * 86400 if unused_days is not None else None
    chosen = [entry for entry in found if cutoff is None or (seconds(entry.get("last_used")) or cutoff + 1) <= cutoff]
    return clear_caches(chosen, dry_run)


def prune_at_end(key, run):
    """A start's end (run_event "exit"): the download caches the run made in its kept HOME dropped (prune_caches, on
    by default) - the tools fetch them again when the start is resumed. Only the HOME sandbox-ai keeps itself (not a
    --state-dir of yours), only when no later run of the start began, under the start's lock (busy: left for gc and
    the daily pass). The names and sizes dropped; [] when nothing was or it is off. Never fails the end."""
    try:
        if not prune_caches_on():
            return []
        sessions, statedirs = module("sessions"), module("statedirs")
        directory = sessions.session_dir(key)
        data = read_json(directory / "session.json")
        if data is None or not sessions.keeps_home(data) or sessions.own_home(data) or directory.is_symlink():
            return []
        if isinstance(data.get("run"), str) and data["run"] != run:
            return []  # a later run of the start began: its HOME is in use
        home = directory / "home"
        if not home.is_dir() or home.is_symlink():
            return []
        with sessions.session_lock(key):
            if sessions.transfer_running(key):  # (a copy or move reads the HOME: left for gc and the daily pass)
                return []
            # (a resume may have begun and ended its own locked step since the read above: the start is read again)
            data = read_json(directory / "session.json")
            if data is None or not sessions.keeps_home(data) or sessions.own_home(data) \
                    or (isinstance(data.get("run"), str) and data["run"] != run) or home.is_symlink():
                return []
            dropped = statedirs.clear_caches([home])
        if dropped:
            LOG.info("starts", f"end of {data.get('name') or key}: dropped "
                               f"{statedirs.human(sum(item['bytes'] for item in dropped))} of download caches from "
                               f"its HOME ({', '.join(item['path'] for item in dropped[:6])}); the tools fetch them "
                               f"again; to keep them: {PRUNE_CACHES_OFF}")
        return dropped
    except Exception as exc:  # noqa: BLE001 - a convenience: the end of a start never fails for it
        if isinstance(exc, getattr(module("sessions"), "Locked", ())):
            # (sandbox-ai stop holds the lock while its supervisor ends: gc and the daily pass drop them later)
            LOG.info("starts", f"end of {key}: its lock is held (a stop, a resume ...): the caches are left for gc and "
                               "the daily pass")
        else:
            LOG.warning("starts", "the caches of an ended start were not dropped", exc)
        return []


def images_wanted():
    """The image names the kept starts use (each start directory's session.json, any state): its agent's image, its
    --image, the team image with --with. Never fails: what cannot be read names nothing."""
    sessions = module("sessions")
    wanted = set()
    try:
        directories = [path for path in sessions.root().iterdir() if path.is_dir() and not path.is_symlink()]
    except OSError:
        return wanted
    for directory in directories:
        data = read_json(directory / "session.json") or {}
        options = data.get("options") if isinstance(data.get("options"), list) else []
        if isinstance(data.get("agent"), str) and re.fullmatch(r"[a-z0-9-]{1,40}", data["agent"]):
            wanted.add(f"localhost/{data['agent']}-sandbox:latest")
        withs = []
        for index, option in enumerate(options):
            if not isinstance(option, str):
                continue
            value = option.partition("=")[2] if option.startswith("--image=") else \
                options[index + 1] if option == "--image" and index + 1 < len(options) else None
            if isinstance(value, str) and value:
                name = value if "/" in value.split(":", 1)[0] or "." in value.split("/", 1)[0] \
                    else f"localhost/{value}"
                wanted.add(name if ":" in name.rsplit("/", 1)[-1] or "@" in name else f"{name}:latest")
            if option == "--with" or option.startswith("--with="):
                withs.append(option.partition("=")[2] if "=" in option else
                             options[index + 1] if index + 1 < len(options) else "")
        if withs:  # the team image with the layers of its agents (team_image.py), else the base
            try:
                wanted.add(module("team_image").image([data.get("agent"), *withs]))
            except (ValueError, TypeError):
                wanted.add("localhost/team-sandbox:latest")
    return wanted


def image_plan(level, groups=None):
    """What gc --images=LEVEL would remove (statedirs.IMAGE_LEVELS): [{"group", "id", "names", "bytes"}] the biggest
    first. GROUPS: statedirs.image_groups' answer (else asked now)."""
    statedirs = module("statedirs")
    groups = groups if groups is not None else statedirs.image_groups(images_wanted())
    if not groups:
        return []
    found = [{"group": group, **image} for group in statedirs.IMAGE_LEVELS[level]
             for image in groups["groups"][group]["images"]]
    return sorted(found, key=lambda image: -image["bytes"])


def show_image_plan(plan, verb, out=print, colour=None):
    """Podman images gc --images=LEVEL removes (or would), as a table with the total."""
    statedirs, t = module("statedirs"), module("textout")
    size, printable = statedirs.human, launcher_printable
    out(f"{verb} {len(plan)} Podman image(s) ({size(sum(image['bytes'] for image in plan))}):")
    t.grid(["SIZE", "IMAGE", "WHAT"], [[size(image["bytes"]), printable(", ".join(image["names"]) or image["id"]),
                                        statedirs.IMAGE_GROUPS[image["group"]][0]] for image in plan[:50]],
           right={0}, out=out, colour=colour,
           footer=[size(sum(image["bytes"] for image in plan)), f"{len(plan)} image(s)", "Total"]
           if len(plan) > 1 else None)
    if len(plan) > 50:
        out(f"  ... and {len(plan) - 50} more (--json lists all)")


def chosen_homes(found, names=()):
    """The entries of FOUND that NAMES (names or ids) name, all of them without NAMES. ValueError: a name that is
    none of them."""
    if not names:
        return list(found)
    chosen = []
    for name in names:
        matches = [entry for entry in found if name in (entry.get("name"), entry.get("id"))]
        if not matches:
            raise ValueError(f"--home {launcher_printable(str(name))}: no stopped start keeps a HOME of that name "
                             "here (see: sandbox-ai list)")
        chosen += [entry for entry in matches if entry not in chosen]
    return chosen


def stopped_kept(entry):
    return entry.get("kind") != "mcp" and entry.get("state") == "stopped" and entry.get("keep")


def project_overflow(found, keep, min_age_days=KEEP_MIN_AGE_DAYS, now=None):
    """The kept starts of FOUND that gc --keep-per-project KEEP would remove: of each project (its workspace) the
    starts beyond the newest KEEP - counted by last use, the ones that run, are paused or orphaned among them -
    that are stopped, keep a HOME of their own (not your --state-dir folder) and were unused for MIN_AGE_DAYS days
    or more. Never an MCP server, a start without a project or without a last use. Each entry with "rank" (1 =
    newest of its project) and "of" (the project's kept starts)."""
    now = time.time() if now is None else now
    cutoff = now - min_age_days * 86400
    projects = {}
    for entry in found:
        if entry.get("kind") == "mcp" or not entry.get("keep") or entry.get("home") == "own" \
                or not entry.get("workspace") or not isinstance(entry.get("id"), str):
            continue
        projects.setdefault(entry["workspace"], []).append(entry)
    chosen = []
    for members in projects.values():
        members.sort(key=lambda entry: now if entry.get("state") != "stopped" else seconds(entry.get("last_used")) or 0,
                     reverse=True)
        for rank, entry in enumerate(members, 1):
            used = seconds(entry.get("last_used"))
            if rank > keep and stopped_kept(entry) and used is not None and used <= cutoff:
                chosen.append({**entry, "rank": rank, "of": len(members)})
    return sorted(chosen, key=lambda entry: (entry["workspace"], entry["rank"]))


def prune_projects(found, keep, min_age_days=KEEP_MIN_AGE_DAYS, dry_run=False, skipped=None, only_ids=None):
    """gc --keep-per-project: project_overflow's starts removed with their HOME (DRY_RUN: listed), each under its
    start's lock and only while it is stopped. ONLY_IDS: only those of them with these ids (the list a person was shown
    and agreed to: a start that ended since, and shifted the others' ranks, takes none of them along unasked). [{"name", "id", "agent", "last_used", "workspace", "rank", "of",
    "bytes"}] of what went (would go); a start busy meanwhile is named in SKIPPED."""
    statedirs, sessions = module("statedirs"), module("sessions")
    scan, gone = statedirs.Scan(), []
    for entry in project_overflow(found, keep, min_age_days):
        if only_ids is not None and entry["id"] not in only_ids:
            continue
        item = {key: entry.get(key) for key in ("name", "id", "agent", "last_used", "workspace", "rank", "of")}
        item["bytes"] = 0
        with contextlib.suppress(OSError, ValueError):
            item["bytes"] = scan.size(sessions.session_dir(entry["id"]))
        if not dry_run:
            try:
                sessions.delete(entry["id"], yes=True, artex_data="keep", stopped_only=True)
            except (OSError, ValueError) as exc:  # busy (another command holds it), or gone meanwhile
                if skipped is not None:
                    skipped.append({"name": entry["name"], "reason": str(exc)})
                continue
            LOG.info("starts", f"gc --keep-per-project {keep}: removed the kept start {entry['name']} "
                               f"({statedirs.human(item['bytes'])}; last used {entry.get('last_used')})")
        gone.append(item)
    return gone


def clear_home_kinds(found, kinds, days=None, dry_run=False, skipped=None):
    """KINDS (statedirs.home_removable: "build", "toolchains", "transcripts" older than DAYS days) of the HOMEs of
    the stopped kept starts of FOUND removed, each under its start's lock and only while it is stopped (one being
    started meanwhile, or packed, is left alone; into SKIPPED with why): [{"name", "id", "kind", "what", "path",
    "bytes", "files"}] of what went (DRY_RUN: would go)."""
    statedirs, sessions = module("statedirs"), module("sessions")
    done, scan = [], statedirs.Scan()
    for entry in found:
        if not stopped_kept(entry):
            continue
        try:
            with sessions.session_lock(entry["id"]):
                data = sessions.load(entry["id"])
                if sessions.status(entry["id"], data) != "stopped" or pod_unknown(sessions, entry["id"], data):
                    continue
                home = sessions.session_dir(entry["id"]) / "home"
                if sessions.transfer_running(entry["id"]):
                    if skipped is not None:
                        skipped.append({"name": entry["name"], "reason": "a copy or move of it reads its HOME now"})
                    continue
                if sessions.homepack().packed(home.parent):
                    if skipped is not None:
                        skipped.append({"name": entry["name"], "reason": "its HOME is packed (gc --pack): nothing "
                                                                         "of it was removed"})
                    continue
                items = statedirs.home_removable(scan, home, kinds, days)
                if not dry_run:
                    items = statedirs.remove_home_items(home, items, days)
                done += [{"name": entry["name"], "id": entry["id"], **item} for item in items]
        except (OSError, ValueError) as exc:  # busy (another command holds it), or gone meanwhile
            if skipped is not None:
                skipped.append({"name": entry["name"], "reason": str(exc)})
    return done
